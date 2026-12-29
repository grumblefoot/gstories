"""SPM keys: the records, their life, and the check of a key (CONTRACT.md 3.4, 3.6 and 3.7).

A key itself is returned once, to the person who made it, and is stored only as a SHA-256 hash.
Installation makes the empty file, a running program never does. It is read afresh each time.

Plain synchronous code for `front`'s one event loop: nothing can come between a check and a change.
Error texts are fixed and never hold a key.
"""

from __future__ import annotations

import contextlib
import datetime
import hashlib
import hmac
import os
import re
import secrets
import stat
import string
import time
from collections.abc import Callable, Iterator
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path
from types import MappingProxyType

from .events import SOURCE_RE
from .front_events import KEY_ID_RE, FrontEventLogger
from .passkeys import (
    MAX_RECORD_BYTES,
    PasskeyRecordsError,
    format_utc,
    parse_utc,
    replace_file,
)
from .sessions import new_token
from .whitelist import USER_ID_RE, UnsafeFileError, lstat_regular, read_checked, strict_json

__all__ = [
    "KEY_ACTIONS",
    "KeyConflictError",
    "KeyInUseError",
    "KeyRecord",
    "KeyRecordsError",
    "KeyStore",
]

KEY_SECONDS = 30 * 86400
KEY_PREFIX = "gst_"

# Each action, and the states of a key that allow it.
KEY_ACTIONS = MappingProxyType(
    {
        "issue": frozenset({"none", "expired"}),
        "renew": frozenset({"active"}),
        "replace": frozenset({"active"}),
        "revoke": frozenset({"active", "expired"}),
    }
)

_AUTHORIZATION_RE = re.compile(r"^Bearer (gst_[A-Za-z0-9_-]{43})\Z")
_HASH_RE = re.compile(r"^[0-9a-f]{64}\Z")
_LAST_FOUR_RE = re.compile(r"^[A-Za-z0-9_-]{4}\Z")
_DAY_RE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}\Z")
_KEY_ID_CHARS = string.ascii_lowercase + string.digits
# Hashed in place of what isn't a key. As long as a key, and not one itself.
_NOT_A_KEY = "-" * 47


class KeyRecordsError(Exception):
    """The key records are missing, unsafe or damaged, or can't be saved. `front` refuses."""


class KeyConflictError(Exception):
    """The state of the person's key doesn't allow this action."""


class KeyInUseError(Exception):
    """A chat is in progress on this key."""


@dataclass(frozen=True)
class KeyRecord:
    user_id: str
    key_id: str
    hash: str = field(repr=False)
    last_four: str = field(repr=False)
    created_at: str
    expires_at: str
    last_used_day: str | None

    def is_live(self, now: float) -> bool:
        return now < parse_utc(self.expires_at)


_FIELDS = frozenset(KeyRecord.__dataclass_fields__) - {"user_id"}


def _day(now: float) -> str:
    return datetime.datetime.fromtimestamp(now, datetime.UTC).strftime("%Y-%m-%d")


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode("ascii")).hexdigest()


def _matches(pattern: re.Pattern[str], value: object) -> bool:
    return isinstance(value, str) and pattern.fullmatch(value) is not None


def _parse_record(user_id: str, raw: object) -> KeyRecord:
    if USER_ID_RE.fullmatch(user_id) is None or not isinstance(raw, dict) or raw.keys() != _FIELDS:
        raise ValueError("fields of a record")
    record = KeyRecord(user_id=user_id, **raw)
    if (
        not _matches(KEY_ID_RE, record.key_id)
        or not _matches(_HASH_RE, record.hash)
        or not _matches(_LAST_FOUR_RE, record.last_four)
        or parse_utc(record.expires_at) <= parse_utc(record.created_at)
    ):
        raise ValueError("a value of a record")
    if record.last_used_day is not None:
        if not _matches(_DAY_RE, record.last_used_day):
            raise ValueError("a day")
        datetime.date.fromisoformat(record.last_used_day)
    return record


def _parse(data: bytes) -> dict[str, KeyRecord]:
    """By user id. One fault anywhere makes the whole file invalid."""
    try:
        document = strict_json(data)
        if (
            not isinstance(document, dict)
            or document.keys() != {"version", "keys"}
            or type(document["version"]) is not int
            or document["version"] != 1
            or not isinstance(document["keys"], dict)
        ):
            raise ValueError("top of the file")
        records = {
            user_id: _parse_record(user_id, raw) for user_id, raw in document["keys"].items()
        }
        for name in ("key_id", "hash"):
            if len({getattr(record, name) for record in records.values()}) != len(records):
                raise ValueError("two people with one key")
    except ValueError:
        raise KeyRecordsError("the key records are damaged") from None
    return records


class KeyStore:
    def __init__(
        self,
        path: str | os.PathLike[str],
        events: FrontEventLogger,
        *,
        wall_clock: Callable[[], float] = time.time,
    ) -> None:
        self._path = Path(path)
        self._events = events
        self._wall_clock = wall_clock
        self._reported: set[str] = set()  # ids of expired keys that had their event
        self._chatting: set[str] = set()  # ids of keys with a chat in progress

    def check(self) -> None:
        """Raise KeyRecordsError unless the file loads."""
        self._load()

    # The life of a key

    def state(self, user_id: str) -> tuple[str, KeyRecord | None]:
        """`none`, `active` or `expired`, and the record if there is one."""
        return self._state(self._load(), user_id, self._wall_clock())

    def require(self, user_id: str, action: str) -> None:
        """Raise KeyConflictError unless this action is possible now."""
        self._begin(user_id, action, self._wall_clock())

    def issue(self, user_id: str, source: str) -> tuple[str, KeyRecord]:
        """The new key, which nobody can see again, and its record."""
        raw, record, _old = self._new_key("issue", "key_issued", user_id, source)
        return raw, record

    def renew(self, user_id: str, source: str) -> KeyRecord:
        """The same key for another 30 days."""
        now = self._wall_clock()
        records, old = self._begin(user_id, "renew", now, source)
        assert old is not None  # noqa: S101 - an active key has a record
        record = replace(old, expires_at=format_utc(int(now) + KEY_SECONDS))
        self._save({**records, user_id: record})
        self._events.emit("key_renewed", user=user_id, source=source, key_id=record.key_id)
        return record

    def replace(self, user_id: str, source: str) -> tuple[str, KeyRecord, str]:
        """The new key, its record, and the id of the old key, whose replies have to be cut."""
        raw, record, old = self._new_key("replace", "key_replaced", user_id, source)
        assert old is not None  # noqa: S101 - an active key has a record
        return raw, record, old.key_id

    def revoke(self, user_id: str, source: str) -> str:
        """The id of the key that is no more, whose replies have to be cut."""
        records, old = self._begin(user_id, "revoke", self._wall_clock(), source)
        assert old is not None  # noqa: S101 - `none` can't be revoked
        self._save({key: item for key, item in records.items() if key != user_id})
        self._events.emit("key_revoked", user=user_id, source=source, key_id=old.key_id)
        return old.key_id

    def sweep(self) -> frozenset[str]:
        """Report the keys that ran out. Returns the ids of all that still work."""
        now = self._wall_clock()
        records = self._load().values()
        self._reported &= {record.key_id for record in records}
        for record in records:
            self._report_if_expired(record, now)
        return frozenset(record.key_id for record in records if record.is_live(now))

    # Using a key

    def verify_authorization(
        self, auth_headers: list[str], now_wall: float | None = None
    ) -> KeyRecord | None:
        """The record of the valid key in the request's one `Authorization` header, or None.

        The work is the same whatever was sent (GH-R17): one hash of 47 characters, then every
        record is compared in constant time and has its expiry read, with no way out early.
        """
        now = self._wall_clock() if now_wall is None else now_wall
        records = self._load()
        match = _AUTHORIZATION_RE.fullmatch(auth_headers[0]) if len(auth_headers) == 1 else None
        presented = _hash(match[1] if match else _NOT_A_KEY)
        found = None
        found_live = False
        for record in records.values():
            same = hmac.compare_digest(record.hash, presented)
            live = record.is_live(now)
            if same:
                found, found_live = record, live
        if match is None or found is None:
            return None
        if not found_live:
            self._report_if_expired(found, now)
            return None
        return found

    def record_use(self, record: KeyRecord) -> None:
        """Remember the day of the last use. Writes the file once a day at most."""
        today = _day(self._wall_clock())
        records = self._load()
        current = records.get(record.user_id)
        if current is None or current.key_id != record.key_id or current.last_used_day == today:
            return
        self._save({**records, record.user_id: replace(current, last_used_day=today)})

    @contextlib.contextmanager
    def chat_slot(self, key_id: str) -> Iterator[None]:
        """The one chat in progress of this key (GH-R19). Free again however the block ends."""
        if key_id in self._chatting:
            raise KeyInUseError("a chat is in progress on this key")
        self._chatting.add(key_id)
        try:
            yield
        finally:
            self._chatting.discard(key_id)

    # Inside

    @staticmethod
    def _state(
        records: dict[str, KeyRecord], user_id: str, now: float
    ) -> tuple[str, KeyRecord | None]:
        record = records.get(user_id)
        if record is None:
            return "none", None
        return ("active" if record.is_live(now) else "expired"), record

    def _begin(
        self, user_id: str, action: str, now: float, source: str | None = None
    ) -> tuple[dict[str, KeyRecord], KeyRecord | None]:
        """All records and this person's. Whatever an event would reject has to fail here, before
        anything is saved."""
        if USER_ID_RE.fullmatch(user_id) is None:
            raise ValueError("invalid user")
        if source is not None and SOURCE_RE.fullmatch(source) is None:
            raise ValueError("invalid source")
        records = self._load()
        state, record = self._state(records, user_id, now)
        if state not in KEY_ACTIONS[action]:
            raise KeyConflictError("the key's state doesn't allow this")
        return records, record

    def _new_key(
        self, action: str, event: str, user_id: str, source: str
    ) -> tuple[str, KeyRecord, KeyRecord | None]:
        now = self._wall_clock()
        records, old = self._begin(user_id, action, now, source)
        if old is not None:
            self._report_if_expired(old, now)  # its record is about to go
        raw = KEY_PREFIX + new_token()
        record = KeyRecord(
            user_id=user_id,
            key_id=self._new_key_id({item.key_id for item in records.values()}),
            hash=_hash(raw),
            last_four=raw[-4:],
            created_at=format_utc(int(now)),
            expires_at=format_utc(int(now) + KEY_SECONDS),
            last_used_day=None,
        )
        self._save({**records, user_id: record})
        self._events.emit(event, user=user_id, source=source, key_id=record.key_id)
        return raw, record, old

    @staticmethod
    def _new_key_id(taken: set[str]) -> str:
        while True:
            key_id = "k_" + "".join(secrets.choice(_KEY_ID_CHARS) for _ in range(8))
            if key_id not in taken:
                return key_id

    def _report_if_expired(self, record: KeyRecord, now: float) -> None:
        if not record.is_live(now) and record.key_id not in self._reported:
            self._reported.add(record.key_id)
            self._events.emit("key_expired", user=record.user_id, key_id=record.key_id)

    def _load(self) -> dict[str, KeyRecord]:
        try:
            st = lstat_regular(self._path)
            if stat.S_IMODE(st.st_mode) & 0o022:
                raise UnsafeFileError("file is open to other accounts")
            data = read_checked(self._path, st, MAX_RECORD_BYTES)
        except UnsafeFileError:
            raise KeyRecordsError("the key records are missing or unsafe") from None
        return _parse(data)

    def _save(self, records: dict[str, KeyRecord]) -> None:
        keys = {}
        for user_id, record in records.items():
            keys[user_id] = asdict(record)
            del keys[user_id]["user_id"]
        try:
            replace_file(self._path, {"version": 1, "keys": keys}, mode=0o600)
        except PasskeyRecordsError:
            raise KeyRecordsError("the key records can't be saved") from None
