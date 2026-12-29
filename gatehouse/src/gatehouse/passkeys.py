"""Passkeys: the approved and the waiting ones, and the checks on an answer (CONTRACT.md 3.5).

`front` reads the approved passkeys and can't write them: only the owner's tool turns a waiting
passkey into an approved one (GH-R31). Installation makes both files, a running program never does.
Both are read afresh each time, so an approval or a removal works at once.

Error texts are fixed. They never hold an address, a code or anything a visitor sent.
"""

from __future__ import annotations

import base64
import contextlib
import datetime
import hashlib
import hmac
import ipaddress
import json
import os
import re
import secrets
import stat
import time
from collections import deque
from collections.abc import Callable, Collection, Mapping
from dataclasses import asdict, dataclass, field
from pathlib import Path

from cryptography.exceptions import InvalidSignature, UnsupportedAlgorithm
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec, ed25519, padding, rsa
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    PublicFormat,
    load_der_public_key,
)

from .cbor import decode, decode_prefix
from .front_events import FrontEventLogger
from .refusals import check_origin
from .sessions import new_token
from .whitelist import (
    USER_ID_RE,
    UnsafeFileError,
    WhitelistError,
    ensure_not_writable,
    lstat_regular,
    read_checked,
    strict_json,
)

__all__ = [
    "ApprovedPasskey",
    "ApprovedPasskeyStore",
    "ChallengeInvalidError",
    "PasskeyInvalidError",
    "PasskeyManager",
    "PasskeyRecordsError",
    "TooManyBeginsError",
    "WaitingPasskey",
    "WaitingPasskeyStore",
    "approved_document",
    "format_utc",
    "parse_approved",
    "parse_utc",
    "replace_file",
]

MAX_RECORD_BYTES = 1024 * 1024
MAX_CREDENTIAL_ID_BYTES = 1023
WAITING_SECONDS = 86400
CHALLENGE_SECONDS = 120
TIMEOUT_MS = 120000
MAX_BEGINS = 20
BEGINS_WINDOW_S = 600
MIN_RSA_BITS = 2048
MAX_RSA_BITS = 8192  # beyond this, one check of a signature takes too long

ES256, EDDSA, RS256 = -7, -8, -257
ALGORITHMS = (ES256, EDDSA, RS256)
SIGN_ACTIONS = frozenset({"signin", "issue", "renew", "replace"})

_USER_PRESENT, _USER_VERIFIED, _ATTACHED, _EXTENSIONS = 0x01, 0x04, 0x40, 0x80

_BASE64URL_RE = re.compile(r"^[A-Za-z0-9_-]+\Z")
_TOKEN_RE = re.compile(r"^[A-Za-z0-9_-]{43}\Z")
_CODE_RE = re.compile(r"^[0-9]{6}\Z")
_UTC_RE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z\Z")
# Also keeps control characters off the owner's terminal: a scope may hold anything otherwise.
_ADDRESS_RE = re.compile(r"^[0-9A-Fa-f:.]{2,45}(?:%[A-Za-z0-9_.-]{1,15})?\Z")

PublicKey = ec.EllipticCurvePublicKey | ed25519.Ed25519PublicKey | rsa.RSAPublicKey


class PasskeyRecordsError(Exception):
    """The approved or the waiting passkeys are missing, unsafe or damaged. `front` refuses."""


class ChallengeInvalidError(Exception):
    """No open challenge, too old, or not made for this."""


class PasskeyInvalidError(Exception):
    """The answer failed a check."""


class TooManyBeginsError(Exception):
    """This ticket or session has had its begins for now."""


# --- Small forms ---------------------------------------------------------------------------------


def _b64encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _b64decode(value: object) -> bytes:
    """Base64url without padding, in its one canonical spelling. Raises ValueError."""
    if not isinstance(value, str) or _BASE64URL_RE.fullmatch(value) is None:
        raise ValueError("not base64url")
    data = base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))
    if _b64encode(data) != value:  # else one credential id could be written in several ways
        raise ValueError("not base64url")
    return data


def format_utc(seconds: float) -> str:
    moment = datetime.datetime.fromtimestamp(seconds, datetime.UTC)
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_utc(value: object) -> float:
    if not isinstance(value, str) or _UTC_RE.fullmatch(value) is None:
        raise ValueError("not a UTC time")
    return datetime.datetime.fromisoformat(value).timestamp()


# --- Public keys ---------------------------------------------------------------------------------


def _check_key(alg: int, key: object) -> PublicKey:
    """Only the three algorithms, each with its own kind of key. Raises ValueError."""
    fits = (
        (alg == ES256 and isinstance(key, ec.EllipticCurvePublicKey)
         and isinstance(key.curve, ec.SECP256R1))
        or (alg == EDDSA and isinstance(key, ed25519.Ed25519PublicKey))
        or (alg == RS256 and isinstance(key, rsa.RSAPublicKey)
            and MIN_RSA_BITS <= key.key_size <= MAX_RSA_BITS)
    )  # fmt: skip
    if not fits:
        raise ValueError("key doesn't fit its algorithm")
    return key  # type: ignore[return-value]


def _spki(key: PublicKey) -> bytes:
    return key.public_bytes(Encoding.DER, PublicFormat.SubjectPublicKeyInfo)


def _load_key(alg: int, encoded: object) -> PublicKey:
    data = _b64decode(encoded)
    try:
        key = _check_key(alg, load_der_public_key(data))
    except UnsupportedAlgorithm:
        raise ValueError("unknown kind of key") from None
    if _spki(key) != data:
        raise ValueError("key isn't in its plain form")
    return key


def _key_from_cose(cose: object) -> tuple[int, PublicKey]:
    """Algorithm and key of a COSE key that has exactly the fields it needs. Raises ValueError."""
    if not isinstance(cose, dict) or type(cose.get(1)) is not int or type(cose.get(3)) is not int:
        raise ValueError("not a COSE key")
    kind, alg = cose[1], cose[3]
    labels = {(2, ES256): {-1, -2, -3}, (1, EDDSA): {-1, -2}, (3, RS256): {-1, -2}}
    if cose.keys() - {1, 3} != labels.get((kind, alg)):
        raise ValueError("unknown algorithm, or other fields than it has")

    key: PublicKey
    if alg == RS256:
        n, e = _cose_bytes(cose[-1], MAX_RSA_BITS // 8), _cose_bytes(cose[-2], 8)
        key = rsa.RSAPublicNumbers(int.from_bytes(e, "big"), int.from_bytes(n, "big")).public_key()
        return alg, _check_key(alg, key)
    if type(cose[-1]) is not int or cose[-1] != (1 if alg == ES256 else 6):
        raise ValueError("another curve")
    x = _cose_bytes(cose[-2], 32)
    if alg == EDDSA:
        key = ed25519.Ed25519PublicKey.from_public_bytes(x)
    else:
        # From numbers, so that a point that isn't on the curve is refused.
        y = _cose_bytes(cose[-3], 32)
        if len(x) != 32 or len(y) != 32:
            raise ValueError("size of a coordinate")
        key = ec.EllipticCurvePublicNumbers(
            int.from_bytes(x, "big"), int.from_bytes(y, "big"), ec.SECP256R1()
        ).public_key()
    return alg, _check_key(alg, key)


def _cose_bytes(value: object, max_length: int) -> bytes:
    if not isinstance(value, bytes) or len(value) > max_length:
        raise ValueError("field of a COSE key")
    return value


def _verify_signature(key: PublicKey, signature: bytes, data: bytes) -> None:
    if isinstance(key, ec.EllipticCurvePublicKey):
        key.verify(signature, data, ec.ECDSA(hashes.SHA256()))
    elif isinstance(key, ed25519.Ed25519PublicKey):
        key.verify(signature, data)
    else:
        key.verify(signature, data, padding.PKCS1v15(), hashes.SHA256())


# --- The records ---------------------------------------------------------------------------------


@dataclass(frozen=True)
class ApprovedPasskey:
    user_id: str
    credential_id: str = field(repr=False)
    user_handle: str = field(repr=False)
    alg: int
    public_key_spki: str = field(repr=False)
    approved_at: str

    def public_key(self) -> PublicKey:
        return _load_key(self.alg, self.public_key_spki)


@dataclass(frozen=True)
class WaitingPasskey:
    credential_id: str = field(repr=False)
    user_handle: str = field(repr=False)
    alg: int
    public_key_spki: str = field(repr=False)
    code: str = field(repr=False)
    device_address: str = field(repr=False)
    created_at: str
    expires_at: str

    def expired(self, now: float) -> bool:
        return now >= parse_utc(self.expires_at)


_APPROVED_FIELDS = frozenset(ApprovedPasskey.__dataclass_fields__)
_WAITING_FIELDS = frozenset(WaitingPasskey.__dataclass_fields__)


def _check_passkey(entry: dict[str, object]) -> None:
    """The fields that both kinds have. Raises ValueError."""
    if len(_b64decode(entry["credential_id"])) > MAX_CREDENTIAL_ID_BYTES:
        raise ValueError("credential id")
    if len(_b64decode(entry["user_handle"])) != 32:
        raise ValueError("user handle")
    if type(entry["alg"]) is not int or entry["alg"] not in ALGORITHMS:
        raise ValueError("algorithm")
    _load_key(entry["alg"], entry["public_key_spki"])


def _document(data: bytes, name: str) -> object:
    document = strict_json(data)
    if (
        not isinstance(document, dict)
        or document.keys() != {"version", name}
        or type(document["version"]) is not int
        or document["version"] != 1
    ):
        raise ValueError("top of the file")
    return document[name]


def _entry(raw: object, fields: Collection[str]) -> dict[str, object]:
    if not isinstance(raw, dict) or raw.keys() != fields:
        raise ValueError("fields of an entry")
    return raw


def parse_approved(data: bytes) -> tuple[ApprovedPasskey, ...]:
    """One fault anywhere makes the whole file invalid."""
    try:
        raw = _document(data, "passkeys")
        if not isinstance(raw, list):
            raise ValueError("not a list")
        records = []
        for item in raw:
            entry = _entry(item, _APPROVED_FIELDS)
            if not isinstance(entry["user_id"], str) or not USER_ID_RE.fullmatch(entry["user_id"]):
                raise ValueError("user id")
            _check_passkey(entry)
            parse_utc(entry["approved_at"])
            records.append(ApprovedPasskey(**entry))  # type: ignore[arg-type]
        if len({record.credential_id for record in records}) != len(records):
            raise ValueError("repeated credential id")
    except ValueError:
        raise PasskeyRecordsError("the approved passkeys are damaged") from None
    return tuple(records)


def _parse_waiting(data: bytes) -> dict[str, WaitingPasskey]:
    try:
        raw = _document(data, "waiting")
        if not isinstance(raw, dict):
            raise ValueError("not an object")
        records = {}
        for user_id, item in raw.items():
            entry = _entry(item, _WAITING_FIELDS)
            if USER_ID_RE.fullmatch(user_id) is None:
                raise ValueError("user id")
            _check_passkey(entry)
            code, address = entry["code"], entry["device_address"]
            if not isinstance(code, str) or _CODE_RE.fullmatch(code) is None:
                raise ValueError("code")
            if not isinstance(address, str) or _ADDRESS_RE.fullmatch(address) is None:
                raise ValueError("address")
            ipaddress.ip_address(address)
            life = parse_utc(entry["expires_at"]) - parse_utc(entry["created_at"])
            if not 0 < life <= WAITING_SECONDS:
                raise ValueError("times")
            records[user_id] = WaitingPasskey(**entry)  # type: ignore[arg-type]
    except ValueError:
        raise PasskeyRecordsError("the waiting passkeys are damaged") from None
    return records


def approved_document(records: Collection[ApprovedPasskey]) -> dict[str, object]:
    return {"version": 1, "passkeys": [asdict(record) for record in records]}


def replace_file(path: Path, document: object, *, mode: int | None = None) -> None:
    """Replace a record file in one step, so that a crash leaves the old one or the new one.

    The owner and the group stay, and without `mode` the mode too: the owner's tool may run as
    root, and `front` still has to read the file afterwards.
    """
    data = json.dumps(document, separators=(",", ":")).encode("ascii")
    if len(data) > MAX_RECORD_BYTES:  # it would never load again
        raise PasskeyRecordsError("the records would be too large")
    temporary = path.parent / f".{path.name}.{secrets.token_hex(8)}"
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC
    try:
        old = lstat_regular(path)
        try:
            with os.fdopen(os.open(temporary, flags, 0o600), "wb") as handle:
                new = os.fstat(handle.fileno())
                if (new.st_uid, new.st_gid) != (old.st_uid, old.st_gid):
                    os.fchown(handle.fileno(), old.st_uid, old.st_gid)
                os.fchmod(handle.fileno(), stat.S_IMODE(old.st_mode) if mode is None else mode)
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, path)
        except BaseException:
            with contextlib.suppress(OSError):
                os.unlink(temporary)
            raise
        folder = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
        try:
            os.fsync(folder)
        finally:
            os.close(folder)
    except (OSError, UnsafeFileError):
        raise PasskeyRecordsError("the records can't be saved") from None


class ApprovedPasskeyStore:
    """The owner's file. If the running account could change it, it counts as damaged."""

    def __init__(self, path: str | os.PathLike[str]) -> None:
        self._path = Path(path)

    def load(self) -> tuple[ApprovedPasskey, ...]:
        try:
            st = lstat_regular(self._path)
            ensure_not_writable(self._path, st)
            data = read_checked(self._path, st, MAX_RECORD_BYTES)
        except (UnsafeFileError, WhitelistError):
            raise PasskeyRecordsError("the approved passkeys are missing or unsafe") from None
        return parse_approved(data)


class WaitingPasskeyStore:
    """`front`'s own file: at most one waiting passkey for each person."""

    def __init__(self, path: str | os.PathLike[str]) -> None:
        self._path = Path(path)

    def load(self) -> dict[str, WaitingPasskey]:
        """Those that lapsed are still in it."""
        try:
            st = lstat_regular(self._path)
            if stat.S_IMODE(st.st_mode) & 0o022:
                raise UnsafeFileError("file is open to other accounts")
            data = read_checked(self._path, st, MAX_RECORD_BYTES)
        except UnsafeFileError:
            raise PasskeyRecordsError("the waiting passkeys are missing or unsafe") from None
        return _parse_waiting(data)

    def put(self, user_id: str, passkey: WaitingPasskey, now: float) -> None:
        """Replaces this person's earlier one. Drops everyone's that lapsed."""
        kept = {key: item for key, item in self.load().items() if not item.expired(now)}
        kept[user_id] = passkey
        self._save(kept)

    def remove(self, user_id: str, credential_id: str) -> None:
        """Take out this very passkey. A newer one of the same person stays."""
        records = self.load()
        if user_id in records and records[user_id].credential_id == credential_id:
            del records[user_id]
            self._save(records)

    def _save(self, records: Mapping[str, WaitingPasskey]) -> None:
        waiting = {user_id: asdict(item) for user_id, item in records.items()}
        replace_file(self._path, {"version": 1, "waiting": waiting}, mode=0o600)


# --- The ceremonies ------------------------------------------------------------------------------


@dataclass(frozen=True)
class _Challenge:
    ceremony_id: str = field(repr=False)
    challenge: str = field(repr=False)
    user_id: str
    action: str
    device_source: str
    created_at: float
    user_handle: str | None = field(repr=False, default=None)


@dataclass(frozen=True)
class _AuthenticatorData:
    flags: int
    rest: bytes = field(repr=False)


class PasskeyManager:
    """Makes the challenges and checks the answers. `owner_handle` is a ticket or session id.

    Plain synchronous code for `front`'s one event loop: nothing can come between two checks.
    """

    def __init__(
        self,
        approved: ApprovedPasskeyStore,
        waiting: WaitingPasskeyStore,
        events: FrontEventLogger,
        *,
        rp_id: str,
        confirm_origin: str,
        clock: Callable[[], float] = time.monotonic,
        wall_clock: Callable[[], float] = time.time,
    ) -> None:
        host = check_origin(confirm_origin).removeprefix("https://").partition(":")[0]
        if host != rp_id and not host.endswith(f".{rp_id}"):
            raise ValueError("the relying-party id doesn't fit the confirm origin")
        self._approved = approved
        self._waiting = waiting
        self._events = events
        self._rp_id = rp_id
        self._rp_id_hash = hashlib.sha256(rp_id.encode("ascii")).digest()
        self._origin = confirm_origin
        self._clock = clock
        self._wall_clock = wall_clock
        self._challenges: dict[str, _Challenge] = {}  # by owner handle, so one open at most
        self._begins: dict[str, deque[float]] = {}

    def check_records(self) -> None:
        """Raise PasskeyRecordsError unless both files load. For FrontHooks.record_checks."""
        self._approved.load()
        self._waiting.load()

    # Begin

    def begin_authentication(
        self, owner_handle: str, user_id: str, action: str, device_source: str
    ) -> dict[str, object]:
        """The same answer for a person with and without passkeys."""
        if action not in SIGN_ACTIONS:
            raise ValueError("unknown action")
        self._approved.load()
        opened = self._open(owner_handle, user_id, action, device_source)
        return {
            "ceremony_id": opened.ceremony_id,
            "public_key": {
                "challenge": opened.challenge,
                "rpId": self._rp_id,
                "timeout": TIMEOUT_MS,
                "userVerification": "required",
                "allowCredentials": [],
            },
        }

    def begin_registration(
        self, ticket_id: str, user_id: str, display_name: str, device_source: str
    ) -> dict[str, object]:
        self.check_records()
        handle = new_token()
        opened = self._open(ticket_id, user_id, "register", device_source, handle)
        return {
            "ceremony_id": opened.ceremony_id,
            "public_key": {
                "rp": {"id": self._rp_id, "name": "Gatehouse"},
                "user": {"id": handle, "name": display_name, "displayName": display_name},
                "challenge": opened.challenge,
                "pubKeyCredParams": [{"type": "public-key", "alg": alg} for alg in ALGORITHMS],
                "timeout": TIMEOUT_MS,
                "excludeCredentials": [],
                "authenticatorSelection": {
                    "residentKey": "required",
                    "requireResidentKey": True,
                    "userVerification": "required",
                },
                "attestation": "none",
            },
        }

    def _open(
        self,
        owner_handle: str,
        user_id: str,
        action: str,
        device_source: str,
        user_handle: str | None = None,
    ) -> _Challenge:
        now = self._clock()
        self._prune(now)
        begins = self._begins.setdefault(owner_handle, deque())
        if len(begins) >= MAX_BEGINS:
            raise TooManyBeginsError
        begins.append(now)
        opened = _Challenge(
            new_token(), new_token(), user_id, action, device_source, now, user_handle
        )
        self._challenges[owner_handle] = opened
        return opened

    def _prune(self, now: float) -> None:
        for handle, begins in list(self._begins.items()):
            while begins and now - begins[0] >= BEGINS_WINDOW_S:
                begins.popleft()
            if not begins:
                del self._begins[handle]
        for handle, item in list(self._challenges.items()):
            if now - item.created_at >= CHALLENGE_SECONDS:
                del self._challenges[handle]

    # Finish

    def discard(self, owner_handle: str) -> None:
        """Use up the open challenge, for a finish whose body is no good."""
        self._challenges.pop(owner_handle, None)

    def finish_authentication(
        self,
        owner_handle: str,
        expected_actions: Collection[str],
        user_id: str,
        device_source: str,
        ceremony_id: object,
        credential: object,
    ) -> str:
        """The action that was confirmed: the one recorded at its begin."""
        opened = self._use_up(owner_handle, expected_actions, user_id, device_source, ceremony_id)
        try:
            self._check_assertion(opened, credential)
        except (ValueError, InvalidSignature, UnsupportedAlgorithm):
            raise PasskeyInvalidError("the passkey's answer failed a check") from None
        return opened.action

    def finish_registration(
        self,
        ticket_id: str,
        user_id: str,
        device_source: str,
        device_address: str,
        ceremony_id: object,
        credential: object,
    ) -> dict[str, str]:
        """Store the new passkey as waiting for the owner. Returns `code` and `expires`."""
        opened = self._use_up(ticket_id, {"register"}, user_id, device_source, ceremony_id)
        assert opened.user_handle is not None  # noqa: S101 - set for every `register`
        try:
            credential_id, alg, key = self._check_attestation(opened, credential)
        except (ValueError, UnsupportedAlgorithm):  # CborError is a ValueError
            raise PasskeyInvalidError("the new passkey failed a check") from None
        if any(record.credential_id == credential_id for record in self._approved.load()):
            raise PasskeyInvalidError("the credential id is held already")
        now = int(self._wall_clock())
        waiting = WaitingPasskey(
            credential_id=credential_id,
            user_handle=opened.user_handle,
            alg=alg,
            public_key_spki=_b64encode(_spki(key)),
            code=f"{secrets.randbelow(1_000_000):06d}",
            device_address=device_address,
            created_at=format_utc(now),
            expires_at=format_utc(now + WAITING_SECONDS),
        )
        self._waiting.put(user_id, waiting, now)
        self._events.emit("passkey_waiting", user=user_id, source=device_source)
        return {"code": waiting.code, "expires": waiting.expires_at}

    def _use_up(
        self,
        owner_handle: str,
        actions: Collection[str],
        user_id: str,
        device_source: str,
        ceremony_id: object,
    ) -> _Challenge:
        opened = self._challenges.pop(owner_handle, None)  # first, so that it works once only
        if (
            opened is None
            or self._clock() - opened.created_at >= CHALLENGE_SECONDS
            or not isinstance(ceremony_id, str)
            or _TOKEN_RE.fullmatch(ceremony_id) is None
            or not hmac.compare_digest(ceremony_id, opened.ceremony_id)
            or opened.action not in actions
            or opened.user_id != user_id
            or opened.device_source != device_source
        ):
            raise ChallengeInvalidError("no such open challenge")
        return opened

    # The checks of section 3.5. Each raises ValueError.

    def _check_assertion(self, opened: _Challenge, credential: object) -> None:
        credential_id, _raw_id, response = self._credential(credential)
        client_data = _b64decode(response.get("clientDataJSON"))
        self._client_data(client_data, "webauthn.get", opened.challenge)
        raw_data = _b64decode(response.get("authenticatorData"))
        self._authenticator_data(raw_data)
        signature = _b64decode(response.get("signature"))
        record = next(
            (
                record
                for record in self._approved.load()
                if record.credential_id == credential_id and record.user_id == opened.user_id
            ),
            None,
        )
        if record is None:
            raise ValueError("not an approved passkey of this person")
        user_handle = response.get("userHandle")
        if user_handle is not None and _b64decode(user_handle) != _b64decode(record.user_handle):
            raise ValueError("another user handle")
        signed = raw_data + hashlib.sha256(client_data).digest()
        _verify_signature(record.public_key(), signature, signed)

    def _check_attestation(
        self, opened: _Challenge, credential: object
    ) -> tuple[str, int, PublicKey]:
        credential_id, raw_id, response = self._credential(credential)
        client_data = _b64decode(response.get("clientDataJSON"))
        self._client_data(client_data, "webauthn.create", opened.challenge)
        attestation = decode(_b64decode(response.get("attestationObject")))
        # Who made the authenticator doesn't matter, so `fmt` and `attStmt` aren't looked at.
        if not isinstance(attestation, dict) or not isinstance(attestation.get("authData"), bytes):
            raise ValueError("no authenticator data")
        data = self._authenticator_data(attestation["authData"])
        if not data.flags & _ATTACHED:
            raise ValueError("no credential data")
        # AAGUID, length of the id, the id, the key, and extensions if their flag is set.
        length = int.from_bytes(data.rest[16:18], "big")
        attached, after = data.rest[18 : 18 + length], data.rest[18 + length :]
        if len(data.rest) < 18 or len(attached) != length or attached != raw_id:
            raise ValueError("another credential id is attached")
        cose, used = decode_prefix(after)
        extensions = after[used:]
        if data.flags & _EXTENSIONS:
            if not isinstance(decode(extensions), dict):
                raise ValueError("malformed extensions")
        elif extensions:
            raise ValueError("bytes after the key")
        return credential_id, *_key_from_cose(cose)

    @staticmethod
    def _credential(credential: object) -> tuple[str, bytes, dict[str, object]]:
        """Id, raw id and response. Other standard fields may be there and are ignored."""
        if not isinstance(credential, dict) or not isinstance(credential.get("response"), dict):
            raise ValueError("not a credential")
        raw_id = _b64decode(credential.get("rawId"))
        if credential.get("type") != "public-key" or credential.get("id") != credential["rawId"]:
            raise ValueError("type or id")
        if len(raw_id) > MAX_CREDENTIAL_ID_BYTES:
            raise ValueError("credential id is too long")
        return credential["rawId"], raw_id, credential["response"]

    def _client_data(self, raw: bytes, kind: str, challenge: str) -> None:
        data = strict_json(raw)
        if not isinstance(data, dict) or data.get("type") != kind:
            raise ValueError("another kind of client data")
        # Decoded, so that both sides of the comparison are bytes.
        if not hmac.compare_digest(_b64decode(data.get("challenge")), _b64decode(challenge)):
            raise ValueError("another challenge")
        if data.get("origin") != self._origin:
            raise ValueError("another origin")
        if data.get("crossOrigin", False) is not False or "topOrigin" in data:
            raise ValueError("made inside another page")

    def _authenticator_data(self, raw: bytes) -> _AuthenticatorData:
        """32 bytes of hash, a byte of flags, 4 of counter. The counter isn't checked."""
        if len(raw) < 37 or not hmac.compare_digest(raw[:32], self._rp_id_hash):
            raise ValueError("another relying party")
        flags = raw[32]
        if not flags & _USER_PRESENT or not flags & _USER_VERIFIED:
            raise ValueError("the person wasn't there, or wasn't checked")
        return _AuthenticatorData(flags, raw[37:])
