"""Slice 4, offline over loopback: GH-C19 and GH-C13, and the contract's samples of `/signin/*` and
`/register/*`. Two devices are two loopback addresses. The passkeys are real keys in software.

`home` is a stand-in below HomeChannelClient's own checks, so no Unix socket is needed. The one
thing replaced in `front` is `ensure_not_writable`, as the tests own the files they make. Tests of
that check itself put it back.
"""

from __future__ import annotations

import ast
import asyncio
import base64
import contextlib
import functools
import hashlib
import hmac
import itertools
import json
import logging
import os
import re
import stat
import struct
from dataclasses import dataclass, replace
from pathlib import Path
from types import SimpleNamespace

import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec, ed25519, padding, rsa
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from gatehouse import home_channel, passkey_admin, passkeys, sessions, whitelist
from gatehouse.cbor import MAX_CBOR_BYTES, CborError, decode, decode_prefix
from gatehouse.confirm_site import ConfirmSite
from gatehouse.devices import DeviceStore
from gatehouse.front_events import FrontEventLogger
from gatehouse.front_server import FrontConfig, FrontHooks, FrontServer, ProxiedAllowlist
from gatehouse.home_channel import HealthMonitor, HomeChannelClient
from gatehouse.limits import RefusalLimiter
from gatehouse.passkey_admin import (
    PasskeyAdminError,
    approve_passkey,
    list_approved,
    list_waiting,
    remove_passkey,
)
from gatehouse.passkeys import (
    ApprovedPasskey,
    ApprovedPasskeyStore,
    ChallengeInvalidError,
    PasskeyInvalidError,
    PasskeyManager,
    PasskeyRecordsError,
    TooManyBeginsError,
    WaitingPasskey,
    WaitingPasskeyStore,
    approved_document,
    format_utc,
    parse_approved,
    parse_utc,
    replace_file,
)
from gatehouse.refusals import json_response
from gatehouse.sessions import SessionStore, new_token
from gatehouse.whitelist import parse_whitelist

GATEHOUSE = Path(__file__).resolve().parents[1]
SOURCES = GATEHOUSE / "src" / "gatehouse"
EXAMPLES = json.loads((GATEHOUSE / "contract" / "examples.json").read_text("utf-8"))

RP = "gatehouse.example.com"
HOME = f"https://{RP}:8443"
CONFIRM = f"https://{RP}:8444"
STORIES = f"https://{RP}:8446"
HOSTS = {"home": f"{RP}:8443", "confirm": f"{RP}:8444", "proxied": f"{RP}:8446"}
ONE, TWO = "u_sample01", "u_sample02"
ADDR_A, ADDR_B = "127.0.0.1", "127.0.0.2"
KEY = bytes(range(32))
WALL = 1_767_225_600.0  # 2026-01-01T00:00:00Z
TOKEN_RE = re.compile(r"[A-Za-z0-9_-]{43}")
REFUSED, START_AGAIN = b'{"error":"refused"}', b'{"error":"start_again"}'

# CONTRACT.md 4.4, written out: the code must not be its own judge.
PROTECTIVE = [
    (
        "Content-Security-Policy",
        "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
        "connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
    ),
    ("Cross-Origin-Opener-Policy", "same-origin"),
    ("Cross-Origin-Resource-Policy", "same-origin"),
    ("Referrer-Policy", "no-referrer"),
    ("Cache-Control", "no-store"),
    ("X-Content-Type-Options", "nosniff"),
    ("Strict-Transport-Security", "max-age=31536000"),
    (
        "Permissions-Policy",
        "publickey-credentials-get=(self), publickey-credentials-create=(self)",
    ),
    ("Connection", "close"),
]


def source_of(address):
    return hmac.new(KEY, address.encode(), hashlib.sha256).hexdigest()


A, B = source_of(ADDR_A), source_of(ADDR_B)
LISTED = parse_whitelist(json.dumps(EXAMPLES["whitelist_valid"]).encode())


@pytest.fixture(autouse=True)
def files_count_as_the_owners(monkeypatch):
    monkeypatch.setattr(passkeys, "ensure_not_writable", lambda _path, _st: None)


# --- A passkey in software -----------------------------------------------------------------------


def b64(data):
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def unb64(text):
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def cbor(value):
    """Just enough of an encoder, independent of the decoder under test."""

    def head(major, number):
        if number < 24:
            return bytes([major << 5 | number])
        size = next(size for size in range(4) if number < 1 << (8 << size))
        return bytes([major << 5 | 24 + size]) + number.to_bytes(1 << size, "big")

    if value is None or isinstance(value, bool):
        return {False: b"\xf4", True: b"\xf5", None: b"\xf6"}[value]
    if isinstance(value, int):
        return head(0, value) if value >= 0 else head(1, -1 - value)
    if isinstance(value, bytes):
        return head(2, len(value)) + value
    if isinstance(value, str):
        return head(3, len(value.encode())) + value.encode()
    if isinstance(value, list):
        return head(4, len(value)) + b"".join(map(cbor, value))
    return head(5, len(value)) + b"".join(cbor(k) + cbor(v) for k, v in value.items())


@functools.cache
def private_key(alg, number=0):
    del number  # only tells one key from another
    if alg == -7:
        return ec.generate_private_key(ec.SECP256R1())
    if alg == -8:
        return ed25519.Ed25519PrivateKey.generate()
    return rsa.generate_private_key(65537, 2048)


def cose_of(alg, key):
    public = key.public_key()
    if alg == -8:
        raw = public.public_bytes(Encoding.Raw, PublicFormat.Raw)
        return {1: 1, 3: -8, -1: 6, -2: raw}
    numbers = public.public_numbers()
    if alg == -7:
        x, y = numbers.x.to_bytes(32, "big"), numbers.y.to_bytes(32, "big")
        return {1: 2, 3: -7, -1: 1, -2: x, -3: y}
    n = numbers.n.to_bytes((numbers.n.bit_length() + 7) // 8, "big")
    return {1: 3, 3: -257, -1: n, -2: numbers.e.to_bytes(3, "big")}


def spki_of(key):
    return b64(key.public_key().public_bytes(Encoding.DER, PublicFormat.SubjectPublicKeyInfo))


def client_data(kind, options, changes):
    data = {
        "type": kind,
        "challenge": options["challenge"],
        "origin": CONFIRM,
        "crossOrigin": False,
        **changes,
    }
    return json.dumps(data).encode()


def authenticator_data(rp_id, flags, rest=b""):
    return hashlib.sha256(rp_id.encode()).digest() + struct.pack(">BI", flags, 0) + rest


class Passkey:
    def __init__(self, alg=-7, number=0):
        self.alg = alg
        self.key = private_key(alg, number)
        self.raw_id = os.urandom(32)
        self.handle = None

    @property
    def id(self):
        return b64(self.raw_id)

    def create(
        self, options, *, client=None, rp_id=RP, flags=0x45, cose=None, attached=None, **more
    ):
        """What a browser returns for creation options, or a wrong form of it."""
        self.handle = options["user"]["id"]
        inner = self.raw_id if attached is None else attached
        key = cbor(cose_of(self.alg, self.key) if cose is None else cose)
        rest = bytes(16) + struct.pack(">H", len(inner)) + inner + key + more.get("tail", b"")
        attestation = {
            "fmt": more.get("fmt", "none"),
            "attStmt": more.get("statement", {}),
            "authData": more.get("auth", authenticator_data(rp_id, flags, rest)),
        }
        return {
            "id": self.id,
            "rawId": self.id,
            "type": "public-key",
            "response": {
                "clientDataJSON": b64(client_data("webauthn.create", options, client or {})),
                "attestationObject": b64(cbor(attestation)),
                "transports": ["internal"],
            },
            "authenticatorAttachment": "platform",
            "clientExtensionResults": {},
        }

    def sign(self, data):
        if self.alg == -7:
            return self.key.sign(data, ec.ECDSA(hashes.SHA256()))
        if self.alg == -8:
            return self.key.sign(data)
        return self.key.sign(data, padding.PKCS1v15(), hashes.SHA256())

    def get(self, options, *, client=None, rp_id=RP, flags=0x05):
        """What a browser returns for request options. Whatever is wrong in it is signed too."""
        data = client_data("webauthn.get", options, client or {})
        auth = authenticator_data(rp_id, flags)
        return {
            "id": self.id,
            "rawId": self.id,
            "type": "public-key",
            "response": {
                "clientDataJSON": b64(data),
                "authenticatorData": b64(auth),
                "signature": b64(self.sign(auth + hashlib.sha256(data).digest())),
                "userHandle": self.handle,
            },
            "clientExtensionResults": {},
        }


def changed(credential, **fields):
    """The same credential with other fields: of the response first, else of the credential."""
    outer = {key: value for key, value in fields.items() if key in ("id", "rawId", "type")}
    inner = {key: value for key, value in fields.items() if key not in outer}
    return {**credential, **outer, "response": {**credential["response"], **inner}}


# --- `front` on loopback -------------------------------------------------------------------------


class Clock:
    def __init__(self, now):
        self.now = now

    def __call__(self):
        return self.now


class FakeHome(HomeChannelClient):
    """Answers in place of the socket. `front` still builds the request and checks the reply."""

    def __init__(self, events):
        super().__init__("/unused", 0, HOSTS["home"], home_channel.PROVIDER_PREFIX, events)
        self.user = ONE
        self.seen = []

    async def _exchange(self, request, _timeout_s):
        path = request.split(b" ")[1].decode().partition("?")[0]
        headers, body = [], b""
        if path == "/internal/health":
            headers, body = [("Content-Type", "application/json")], b'{"ok":true}'
        else:
            self.seen.append(request)
        if path == "/auth/callback":
            headers = [("Gatehouse-Verified", self.user)]
        elif path == "/api/me":
            headers, body = [("Content-Type", "application/json")], b'{"name":"x","services":[]}'
        lines = ["HTTP/1.1 200 OK", *(f"{name}: {value}" for name, value in headers)]
        return "\r\n".join([*lines, f"Content-Length: {len(body)}", "", ""]).encode() + body


@dataclass
class Reply:
    status: int
    headers: list
    body: bytes

    def all(self, name):
        return [value for key, value in self.headers if key.lower() == name.lower()]

    @property
    def json(self):
        return json.loads(self.body)

    def cookie(self, name):
        """The value set for this cookie, None if it isn't set."""
        lines = [line for line in self.all("Set-Cookie") if line.startswith(f"{name}=")]
        return lines[0].partition("=")[2].partition(";")[0] if lines else None


def raw_request(method, target, headers, body=b""):
    lines = [f"{method} {target} HTTP/1.1", *(f"{name}: {value}" for name, value in headers)]
    return "\r\n".join([*lines, "", ""]).encode("latin-1") + body


@dataclass(frozen=True)
class Ticket:
    cookie: str
    csrf: str
    address: str = ADDR_A


def make_files(folder):
    """What installation makes."""
    files = {
        "source.key": KEY.hex(),
        "known.json": '{"version":1,"devices":{}}',
        "approved.json": '{"version":1,"passkeys":[]}',
        "waiting.json": '{"version":1,"waiting":{}}',
    }
    for name, text in files.items():
        (folder / name).write_text(text)
        (folder / name).chmod(0o600)


class Stack:
    def __init__(self, folder, key_routes=None):
        self.folder, self.key_routes = folder, key_routes
        self.approved, self.waiting = folder / "approved.json", folder / "waiting.json"
        self.audit = []
        self.lines = []
        self.clock, self.wall = Clock(1000.0), Clock(WALL)
        self.whitelist = LISTED

    async def __aenter__(self):
        make_files(self.folder)
        self.logger = FrontEventLogger(self.lines.append, wall_clock=self.wall)
        self.home = FakeHome(self.logger)
        self.service = await asyncio.start_server(self._serve, "127.0.0.1", 0)
        self.sessions = SessionStore(self.logger, clock=self.clock)
        self.manager = PasskeyManager(
            ApprovedPasskeyStore(self.approved),
            WaitingPasskeyStore(self.waiting),
            self.logger,
            rp_id=RP,
            confirm_origin=CONFIRM,
            clock=self.clock,
            wall_clock=self.wall,
        )
        site = ConfirmSite(
            HOME,
            CONFIRM,
            sessions=self.sessions,
            passkeys=self.manager,
            events=self.logger,
            key_routes_handler=self.key_routes,
        )
        self.health = HealthMonitor(self.home.is_healthy, self.logger, clock=self.clock)
        self.front = FrontServer(
            FrontConfig(
                home_origin=HOME,
                confirm_origin=CONFIRM,
                proxied_origin=STORIES,
                proxied_service="stories",
                user_upstreams={ONE: self.service.sockets[0].getsockname()},
                allowlist=ProxiedAllowlist([("GET", "/"), ("GET", "/stream")]),
            ),
            sessions=self.sessions,
            whitelist_loader=lambda: self.whitelist,
            devices=DeviceStore(
                self.folder / "source.key", self.folder / "known.json", self.logger
            ),
            limiter=RefusalLimiter(self.logger, clock=self.clock, sleep=self._no_sleep),
            home=self.home,
            health=self.health,
            events=self.logger,
            hooks=FrontHooks(
                confirm_site=site.handle,
                record_checks={"passkeys": self.manager.check_records},
            ),
        )
        site.attach(self.front)
        self.ports = {name: await self.front.listen(name, "0.0.0.0", 0) for name in HOSTS}
        await self.health.poll()
        return self

    async def __aexit__(self, *_exc):
        await self.front.stop()
        self.service.close()
        await self.service.wait_closed()

    @staticmethod
    async def _no_sleep(_seconds):
        await asyncio.sleep(0)

    @staticmethod
    async def _serve(reader, writer):
        """One person's instance. `/stream` stays open."""
        with contextlib.suppress(asyncio.IncompleteReadError, ConnectionError):
            head = await reader.readuntil(b"\r\n\r\n")
            writer.write(b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\n\r\nstories")
            await writer.drain()
            if b"/stream" in head:
                await reader.read()
        writer.close()

    async def advance(self, seconds):
        self.clock.now += seconds
        self.wall.now += seconds
        await self.health.poll()

    # Asking

    async def send(self, port, raw, address=ADDR_A):
        reader, writer = await asyncio.open_connection(
            "127.0.0.1", self.ports[port], local_addr=(address, 0)
        )
        try:
            async with asyncio.timeout(10):
                writer.write(raw)
                data = await reader.read()
        finally:
            writer.close()
            with contextlib.suppress(ConnectionError):
                await writer.wait_closed()
        head, _, body = data.partition(b"\r\n\r\n")
        line, *rest = head.decode("latin-1").split("\r\n")
        headers = [tuple(item.split(": ", 1)) for item in rest]
        return Reply(int(line.split(" ")[1]), headers, body)

    async def get(self, target, *, port="confirm", cookies=None, address=ADDR_A, method="GET"):
        headers = [("Host", HOSTS[port]), ("Sec-Fetch-Mode", "cors")]
        if cookies:
            pairs = "; ".join(f"__Host-gh_{name}={value}" for name, value in cookies.items())
            headers.append(("Cookie", pairs))
        return await self.send(port, raw_request(method, target, headers), address)

    async def post(self, target, fields, ticket, *, session=None, port="confirm", **changes):
        """`changes`: other values for `origin`, `csrf` or `address`. None leaves a header out."""
        body = fields if isinstance(fields, bytes) else json.dumps(fields).encode()
        cookie = f"__Host-gh_ticket={ticket.cookie}"
        if session is not None:
            cookie += f"; __Host-gh_session={session}"
        headers = [
            ("Host", HOSTS[port]),
            ("Sec-Fetch-Mode", "cors"),
            ("Cookie", cookie),
            ("Origin", changes.get("origin", CONFIRM)),
            ("Gatehouse-CSRF", changes.get("csrf", ticket.csrf)),
            ("Content-Type", "application/json"),
            ("Content-Length", str(len(body))),
        ]
        headers = [(name, value) for name, value in headers if value is not None]
        address = changes.get("address", ticket.address)
        return await self.send(port, raw_request("POST", target, headers, body), address)

    async def google(self, user=ONE, address=ADDR_A):
        """Google sign-in as `home` tells it, up to the page that carries the request token."""
        self.home.user = user
        reply = await self.get("/auth/callback?state=x&code=y", port="home", address=address)
        assert (reply.status, reply.all("Location")) == (303, [f"{CONFIRM}/signin"])
        cookie = reply.cookie("__Host-gh_ticket")
        page = await self.get("/signin", cookies={"ticket": cookie}, address=address)
        assert page.status == 200
        csrf = re.search(rb'<meta name="gatehouse_csrf" content="([^"]*)">', page.body)
        return Ticket(cookie, csrf[1].decode(), address)

    async def begin(self, kind, ticket):
        reply = await self.post(f"/{kind}/begin", {}, ticket)
        assert reply.status == 200
        return reply.json

    async def finish(self, kind, ticket, begun, credential, **more):
        fields = {"ceremony_id": begun["ceremony_id"], "credential": credential}
        return await self.post(f"/{kind}/finish", fields, ticket, **more)

    async def register(self, passkey, user=ONE, address=ADDR_A):
        ticket = await self.google(user, address)
        begun = await self.begin("register", ticket)
        credential = passkey.create(begun["public_key"])
        reply = await self.finish("register", ticket, begun, credential)
        assert reply.status == 200
        return reply.json["code"]

    def approve(self, code, user=ONE, address=ADDR_A):
        return approve_passkey(
            self.waiting,
            self.approved,
            user,
            code=code,
            device_address=address,
            audit_write=self.audit.append,
            now_wall=self.wall(),
        )

    async def enrolled(self, passkey=None, user=ONE, address=ADDR_A):
        """A passkey that was registered and approved."""
        passkey = passkey or Passkey()
        self.approve(await self.register(passkey, user, address), user, address)
        return passkey

    async def sign_in(self, passkey, user=ONE, address=ADDR_A, **more):
        ticket = await self.google(user, address)
        begun = await self.begin("signin", ticket)
        return await self.finish(
            "signin", ticket, begun, passkey.get(begun["public_key"]), **more
        )

    # Looking

    @property
    def events(self):
        return [json.loads(line) for line in self.lines]

    def named(self, name):
        return [event for event in self.events if event["event"] == name]

    def assert_start_again(self, reply, outcome, route="signin_finish", user=ONE, source=A):
        assert (reply.status, reply.body) == (403, START_AGAIN)
        assert reply.all("Set-Cookie") == []
        fields = {
            "time": format_utc(self.wall()),
            "user": user,
            "source": source,
            "route": route,
            "outcome": outcome,
        }
        assert self.events[-2:] == [
            {"event": "request_refused", **fields},
            {"event": "passkey_failed", **fields},
        ]

    def assert_refused(self, reply, outcome, route=None):
        assert (reply.status, reply.body) == (404, REFUSED)
        assert reply.all("Set-Cookie") == []
        last = self.named("request_refused")[-1]
        assert last["outcome"] == outcome
        assert route is None or last["route"] == route

    async def assert_nobody_in(self, cookies, address=ADDR_A):
        for port, target in (("home", "/api/me"), ("home", "/api/session"), ("proxied", "/")):
            reply = await self.get(target, port=port, cookies=cookies, address=address)
            assert (reply.status, reply.body) == (404, REFUSED)


def run(folder, scenario, **options):
    async def main():
        async with Stack(folder, **options) as stack:
            await scenario(stack)

    asyncio.run(main())


ALGORITHMS = pytest.mark.parametrize("alg", [-7, -8, -257], ids=["ES256", "EdDSA", "RS256"])


# --- GH-C19: the whole way -----------------------------------------------------------------------


@ALGORITHMS
def test_register_approve_and_sign_in(tmp_path, alg):
    async def scenario(stack):
        passkey = Passkey(alg)
        ticket = await stack.google()
        begun = await stack.begin("register", ticket)
        reply = await stack.finish(
            "register", ticket, begun, passkey.create(begun["public_key"])
        )
        assert reply.status == 200
        assert reply.json.keys() == {"code", "expires"}
        assert reply.cookie("__Host-gh_session") is None  # no session starts
        assert reply.cookie("__Host-gh_ticket") == ""
        assert stack.named("session_started") == []
        assert (await stack.get("/signin", cookies={"ticket": ticket.cookie})).status == 404
        assert stack.named("passkey_waiting") == [
            {"time": format_utc(WALL), "event": "passkey_waiting", "user": ONE, "source": A}
        ]

        # Waiting isn't approved.
        stack.assert_start_again(await stack.sign_in(passkey), "passkey_invalid")

        stack.approve(reply.json["code"])
        seen = len(stack.home.seen)
        ticket = await stack.google()
        begun = await stack.begin("signin", ticket)
        done = await stack.finish("signin", ticket, begun, passkey.get(begun["public_key"]))
        assert (done.status, done.json) == (200, {"next": f"{HOME}/"})
        assert done.cookie("__Host-gh_ticket") == ""
        assert len(stack.home.seen) == seen + 1  # the callback: `home` saw nothing of the rest

        session = {"session": done.cookie("__Host-gh_session")}
        assert (await stack.get("/api/me", port="home", cookies=session)).status == 200
        assert (await stack.get("/api/session", port="home", cookies=session)).status == 200
        assert (await stack.get("/", port="proxied", cookies=session)).body == b"stories"
        assert len(stack.named("session_started")) == len(stack.named("session_new_device")) == 1
        # The ticket is used up.
        gone = await stack.post("/signin/begin", {}, ticket)
        stack.assert_refused(gone, "no_ticket", "signin_begin")

    run(tmp_path, scenario)


def test_google_alone_opens_nothing(tmp_path):
    async def scenario(stack):
        ticket = await stack.google()
        await stack.assert_nobody_in({"ticket": ticket.cookie})
        await stack.assert_nobody_in({"session": ticket.cookie})
        assert stack.named("session_started") == []

    run(tmp_path, scenario)


def signed_by_another(passkey, options):
    other = Passkey(passkey.alg, number=1)
    other.raw_id, other.handle = passkey.raw_id, passkey.handle
    return other.get(options)


def leave_out(fields, name):
    return {key: value for key, value in fields.items() if key != name}


def flipped(text):
    data = bytearray(unb64(text))
    data[-1] ^= 1
    return b64(bytes(data))


BAD_ANSWERS = {
    "home_origin": lambda p, o: p.get(o, client={"origin": HOME}),
    "sillytavern_origin": lambda p, o: p.get(o, client={"origin": STORIES}),
    "origin_without_port": lambda p, o: p.get(o, client={"origin": f"https://{RP}"}),
    "origin_with_slash": lambda p, o: p.get(o, client={"origin": f"{CONFIRM}/"}),
    "no_origin": lambda p, o: p.get(o, client={"origin": None}),
    "cross_origin": lambda p, o: p.get(o, client={"crossOrigin": True}),
    "cross_origin_null": lambda p, o: p.get(o, client={"crossOrigin": None}),
    "top_origin": lambda p, o: p.get(o, client={"topOrigin": CONFIRM}),
    "wrong_type": lambda p, o: p.get(o, client={"type": "webauthn.create"}),
    "another_challenge": lambda p, o: p.get(o, client={"challenge": new_token()}),
    "no_challenge": lambda p, o: p.get(o, client={"challenge": None}),
    "wrong_rp_id": lambda p, o: p.get(o, rp_id="example.com"),
    "not_verified": lambda p, o: p.get(o, flags=0x01),
    "not_present": lambda p, o: p.get(o, flags=0x04),
    "no_flags": lambda p, o: p.get(o, flags=0),
    "signed_by_another": signed_by_another,
    "damaged_signature": lambda p, o: changed(
        c := p.get(o), signature=flipped(c["response"]["signature"])
    ),
    "unsigned_change": lambda p, o: changed(
        p.get(o), authenticatorData=b64(authenticator_data(RP, 0x1D))
    ),
    "short_authenticator_data": lambda p, o: changed(
        p.get(o), authenticatorData=b64(authenticator_data(RP, 5)[:36])
    ),
    "no_signature": lambda p, o: changed(p.get(o), signature=None),
    "empty_signature": lambda p, o: changed(p.get(o), signature=""),
    "another_user_handle": lambda p, o: changed(p.get(o), userHandle=new_token()),
    "empty_user_handle": lambda p, o: changed(p.get(o), userHandle=""),
    "id_differs": lambda p, o: changed(p.get(o), id=new_token()),
    "unknown_id": lambda p, o: changed(p.get(o), id="AAAA", rawId="AAAA"),
    "padded_id": lambda p, o: changed(p.get(o), id=f"{p.id}=", rawId=f"{p.id}="),
    "another_credential_type": lambda p, o: changed(p.get(o), type="password"),
    "client_data_not_json": lambda p, o: changed(p.get(o), clientDataJSON=b64(b"{")),
    "client_data_repeats_a_key": lambda p, o: changed(
        p.get(o), clientDataJSON=b64(b'{"type":"webauthn.get","type":"webauthn.get"}')
    ),
    "no_response": lambda p, o: {**p.get(o), "response": None},
    "not_an_object": lambda _p, _o: "credential",
}


@pytest.mark.parametrize("bad", BAD_ANSWERS.values(), ids=BAD_ANSWERS)
def test_bad_answer_is_refused_and_uses_up_the_challenge(tmp_path, bad):
    async def scenario(stack):
        passkey = await stack.enrolled()
        ticket = await stack.google()
        begun = await stack.begin("signin", ticket)
        reply = await stack.finish("signin", ticket, begun, bad(passkey, begun["public_key"]))
        stack.assert_start_again(reply, "passkey_invalid")

        # Even the right answer is too late for this challenge.
        good = passkey.get(begun["public_key"])
        reply = await stack.finish("signin", ticket, begun, good)
        stack.assert_start_again(reply, "challenge_invalid")
        assert stack.named("session_started") == []

        # The ticket is still there, and nothing but the change was in the way.
        begun = await stack.begin("signin", ticket)
        reply = await stack.finish("signin", ticket, begun, passkey.get(begun["public_key"]))
        assert reply.status == 200

    run(tmp_path, scenario)


@ALGORITHMS
@pytest.mark.parametrize("bad", ["signed_by_another", "damaged_signature", "unsigned_change"])
def test_bad_signature_of_each_kind(tmp_path, alg, bad):
    async def scenario(stack):
        passkey = await stack.enrolled(Passkey(alg))
        ticket = await stack.google()
        begun = await stack.begin("signin", ticket)
        reply = await stack.finish(
            "signin", ticket, begun, BAD_ANSWERS[bad](passkey, begun["public_key"])
        )
        stack.assert_start_again(reply, "passkey_invalid")

    run(tmp_path, scenario)


def test_what_may_be_left_out_or_added(tmp_path):
    async def scenario(stack):
        passkey = await stack.enrolled()
        without = [
            lambda c: changed(c, userHandle=None),
            lambda c: {**c, "response": leave_out(c["response"], "userHandle")},
            lambda c: {**changed(c, attestationObject="ignored"), "authenticatorAttachment": 1},
        ]
        for change in without:
            ticket = await stack.google()
            begun = await stack.begin("signin", ticket)
            answer = change(passkey.get(begun["public_key"], client={"future": [1]}, flags=0x1D))
            assert (await stack.finish("signin", ticket, begun, answer)).status == 200

    run(tmp_path, scenario)


def test_an_answer_lasts_under_120_seconds(tmp_path):
    async def scenario(stack):
        passkey = await stack.enrolled()
        for seconds, status in ((119.5, 200), (120, 403), (121, 403)):
            ticket = await stack.google()
            begun = await stack.begin("signin", ticket)
            await stack.advance(seconds)
            answer = passkey.get(begun["public_key"])
            reply = await stack.finish("signin", ticket, begun, answer)
            assert reply.status == status
        stack.assert_start_again(reply, "challenge_invalid")

        ticket = await stack.google()
        begun = await stack.begin("register", ticket)
        await stack.advance(120)
        reply = await stack.finish(
            "register", ticket, begun, Passkey().create(begun["public_key"])
        )
        stack.assert_start_again(reply, "challenge_invalid", "register_finish")

    run(tmp_path, scenario)


def test_an_answer_for_another_action(tmp_path):
    async def scenario(stack):
        passkey = await stack.enrolled()
        ticket = await stack.google()
        begun = await stack.begin("register", ticket)
        reply = await stack.finish("signin", ticket, begun, passkey.get(begun["public_key"]))
        stack.assert_start_again(reply, "challenge_invalid")

        begun = await stack.begin("signin", ticket)
        options = {**begun["public_key"], "user": {"id": new_token()}}
        reply = await stack.finish("register", ticket, begun, Passkey().create(options))
        stack.assert_start_again(reply, "challenge_invalid", "register_finish")

        # A challenge for a key action (slice 5) doesn't sign anyone in either.
        ticket_id = ticket_id_of(stack, ticket)
        begun = stack.manager.begin_authentication(ticket_id, ONE, "issue", A)
        reply = await stack.finish("signin", ticket, begun, passkey.get(begun["public_key"]))
        stack.assert_start_again(reply, "challenge_invalid")
        assert stack.named("session_started") == []

    run(tmp_path, scenario)


def ticket_id_of(stack, ticket):
    source = source_of(ticket.address)
    return stack.sessions.check_ticket(ticket.cookie, source, LISTED).ticket_id


def test_a_new_begin_replaces_the_open_challenge(tmp_path):
    async def scenario(stack):
        passkey = await stack.enrolled()
        ticket = await stack.google()
        old = await stack.begin("signin", ticket)
        new = await stack.begin("signin", ticket)
        reply = await stack.finish("signin", ticket, old, passkey.get(old["public_key"]))
        stack.assert_start_again(reply, "challenge_invalid")
        # That used up the new one as well.
        reply = await stack.finish("signin", ticket, new, passkey.get(new["public_key"]))
        stack.assert_start_again(reply, "challenge_invalid")

    run(tmp_path, scenario)


def test_an_answer_of_another_person(tmp_path):
    async def scenario(stack):
        one = await stack.enrolled(Passkey(number=0), ONE)
        two = await stack.enrolled(Passkey(number=1), TWO)
        ticket = await stack.google(ONE)
        # Two's own passkey on One's ticket, with and without the handle that gives it away.
        for handle in (two.handle, None, one.handle):
            begun = await stack.begin("signin", ticket)
            answer = changed(two.get(begun["public_key"]), userHandle=handle)
            reply = await stack.finish("signin", ticket, begun, answer)
            stack.assert_start_again(reply, "passkey_invalid")
        # One's tap for One's challenge, handed in on Two's ticket.
        ones, twos = await stack.begin("signin", ticket), await stack.google(TWO)
        await stack.begin("signin", twos)
        reply = await stack.finish("signin", twos, ones, one.get(ones["public_key"]))
        stack.assert_start_again(reply, "challenge_invalid", user=TWO)
        assert stack.named("session_started") == []

    run(tmp_path, scenario)


POST_ROUTES = ["/signin/begin", "/signin/finish", "/register/begin", "/register/finish"]


@pytest.mark.parametrize("path", POST_ROUTES)
def test_origin_then_token_then_body(tmp_path, path):
    async def scenario(stack):
        ticket = await stack.google()
        other = await stack.google()
        for origin in (HOME, STORIES, "null", None):
            reply = await stack.post(path, b"no", ticket, origin=origin, csrf="no")
            stack.assert_refused(reply, "wrong_origin", path[1:].replace("/", "_"))
        for csrf in (other.csrf, "no", None):
            stack.assert_refused(await stack.post(path, b"no", ticket, csrf=csrf), "wrong_token")
        full = {"ceremony_id": "x", "credential": {}}
        bad = [b"no", [], {"more": 1}, {**full, "more": 1}, {"credential": {}}]
        bad += [full] if path.endswith("begin") else [{}]
        for body in bad:
            stack.assert_refused(await stack.post(path, body, ticket), "bad_body")

    run(tmp_path, scenario)


@pytest.mark.parametrize("kind", ["signin", "register"])
def test_which_failures_use_the_challenge_up(tmp_path, kind):
    """Any finish past ticket, origin and token does (CONTRACT.md 3.5), a bad body included."""

    async def scenario(stack):
        passkey = await stack.enrolled()

        async def left_after(body, **changes):
            ticket = await stack.google()
            begun = await stack.begin(kind, ticket)
            reply = await stack.post(f"/{kind}/finish", body, ticket, **changes)
            assert reply.status == 404
            options = begun["public_key"]
            answer = passkey.get(options) if kind == "signin" else Passkey().create(options)
            return (await stack.finish(kind, ticket, begun, answer)).status == 200

        assert await left_after(b"{}", origin=HOME)
        assert await left_after(b"{}", csrf=new_token())
        assert not await left_after(b"{}")

    run(tmp_path, scenario)


# --- GH-C19: a hostile `home` --------------------------------------------------------------------


def test_hostile_home_gets_no_session_and_no_tap(tmp_path):
    async def scenario(stack):
        victim = await stack.enrolled()
        # `home` says that Google verified the victim, on the attacker's device.
        theirs = await stack.google(ONE, ADDR_B)
        await stack.assert_nobody_in({"ticket": theirs.cookie}, ADDR_B)

        # The attacker's challenge, tapped by the victim on a page that `home` controls.
        for origin in (HOME, STORIES, "https://attacker.example"):
            begun = await stack.begin("signin", theirs)
            tap = victim.get(begun["public_key"], client={"origin": origin})
            reply = await stack.finish("signin", theirs, begun, tap)
            stack.assert_start_again(reply, "passkey_invalid", source=B)

        # The victim's good tap on the confirm page, handed in from the attacker's device.
        ours = await stack.google()
        begun = await stack.begin("signin", ours)
        tap = victim.get(begun["public_key"])
        await stack.begin("signin", theirs)
        reply = await stack.finish("signin", theirs, begun, tap)
        stack.assert_start_again(reply, "challenge_invalid", source=B)
        reply = await stack.finish("signin", ours, begun, tap, address=ADDR_B)
        stack.assert_refused(reply, "ticket_other_device", "signin_finish")
        assert stack.named("ticket_wrong_device")[-1]["source"] == B
        assert stack.named("session_started") == []

        # It is still good where it was made. The session is of no use elsewhere.
        done = await stack.finish("signin", ours, begun, tap)
        assert done.status == 200
        await stack.assert_nobody_in({"session": done.cookie("__Host-gh_session")}, ADDR_B)

    run(tmp_path, scenario)


def test_hostile_home_cannot_get_its_own_passkey_in(tmp_path):
    async def scenario(stack):
        victim = await stack.enrolled()
        before = stack.approved.read_bytes()
        attacker = Passkey(number=1)
        code = await stack.register(attacker, ONE, ADDR_B)
        assert stack.approved.read_bytes() == before
        reply = await stack.sign_in(attacker, ONE, ADDR_B)
        stack.assert_start_again(reply, "passkey_invalid", source=B)

        # The owner sees the attacker's device, and stops even with the right code.
        [entry] = list_waiting(stack.waiting, stack.wall())
        assert (entry.user_id, entry.code, entry.device_address) == (ONE, code, ADDR_B)
        with pytest.raises(PasskeyAdminError, match="another device"):
            stack.approve(code, ONE, ADDR_A)
        assert stack.approved.read_bytes() == before
        assert (await stack.sign_in(victim)).status == 200

    run(tmp_path, scenario)


def test_an_attackers_passkey_does_not_inherit_the_victims_code(tmp_path, monkeypatch):
    codes = iter([111111, 222222])
    monkeypatch.setattr(passkeys.secrets, "randbelow", lambda _limit: next(codes))

    async def scenario(stack):
        code = await stack.register(Passkey(), ONE, ADDR_A)
        await stack.register(Passkey(number=1), ONE, ADDR_B)
        with pytest.raises(PasskeyAdminError, match="code is wrong"):
            stack.approve(code)

    run(tmp_path, scenario)


def test_begin_does_not_show_who_has_a_passkey(tmp_path):
    async def scenario(stack):
        await stack.enrolled()

        async def shape(user):
            reply = await stack.post("/signin/begin", {}, await stack.google(user))
            return reply.status, reply.headers, TOKEN_RE.sub("token", reply.body.decode())

        assert await shape(ONE) == await shape(TWO)

    run(tmp_path, scenario)


def test_no_request_can_approve(tmp_path):
    async def scenario(stack):
        code = await stack.register(Passkey())
        ticket = await stack.google()
        raw, session = stack.front.start_session(ONE, A)
        before = stack.approved.read_bytes(), stack.waiting.read_bytes()
        words = ["approve", "approved", "waiting", "passkeys", "admin", "owner"]
        places = ["", "/signin", "/register", "/api", "/internal", "/static", "/key"]
        fields = {"user": ONE, "code": code, "device": ADDR_A}
        for place, word in itertools.product(places, words):
            for port, origin in (("home", HOME), ("confirm", CONFIRM)):
                reply = await stack.post(
                    f"{place}/{word}", fields, ticket, session=raw, port=port, origin=origin,
                    csrf=session.csrf_token if port == "home" else ticket.csrf,
                )  # fmt: skip
                stack.assert_refused(reply, "wrong_route", "none")
        assert (stack.approved.read_bytes(), stack.waiting.read_bytes()) == before

    run(tmp_path, scenario)
    # Nothing that `front` runs so much as imports the owner's tool.
    for path in SOURCES.glob("*.py"):
        if path.name != "passkey_admin.py":
            assert "passkey_admin" not in path.read_text("utf-8")


# --- New passkeys --------------------------------------------------------------------------------


def es256_cose(**changes):
    names = {"kty": 1, "alg": 3, "crv": -1, "x": -2, "y": -3, "extra": -4}
    return {**cose_of(-7, private_key(-7)), **{names[key]: item for key, item in changes.items()}}


def small_rsa():
    return cose_of(-257, small_rsa_key())


@functools.cache
def small_rsa_key():
    return rsa.generate_private_key(65537, 1024)  # noqa: S505 - it has to be refused


BAD_PASSKEYS = {
    "home_origin": lambda p, o: p.create(o, client={"origin": HOME}),
    "sillytavern_origin": lambda p, o: p.create(o, client={"origin": STORIES}),
    "cross_origin": lambda p, o: p.create(o, client={"crossOrigin": True}),
    "top_origin": lambda p, o: p.create(o, client={"topOrigin": HOME}),
    "wrong_type": lambda p, o: p.create(o, client={"type": "webauthn.get"}),
    "another_challenge": lambda p, o: p.create(o, client={"challenge": new_token()}),
    "wrong_rp_id": lambda p, o: p.create(o, rp_id="example.com"),
    "not_verified": lambda p, o: p.create(o, flags=0x41),
    "not_present": lambda p, o: p.create(o, flags=0x44),
    "nothing_attached": lambda p, o: p.create(o, flags=0x05),
    "another_id_attached": lambda p, o: p.create(o, attached=b"other"),
    "id_differs": lambda p, o: changed(p.create(o), id="AAAA"),
    "another_credential_type": lambda p, o: changed(p.create(o), type="password"),
    "bytes_after_the_key": lambda p, o: p.create(o, tail=b"\x00"),
    "extensions_not_flagged": lambda p, o: p.create(o, tail=cbor({})),
    "extensions_missing": lambda p, o: p.create(o, flags=0xC5),
    "extensions_not_a_map": lambda p, o: p.create(o, flags=0xC5, tail=cbor([])),
    "data_ends_early": lambda p, o: p.create(o, auth=authenticator_data(RP, 0x45, bytes(17))),
    "id_ends_early": lambda p, o: p.create(
        o, auth=authenticator_data(RP, 0x45, bytes(16) + b"\x00\x20" + p.raw_id[:9])
    ),
    "no_key": lambda p, o: p.create(
        o, auth=authenticator_data(RP, 0x45, bytes(16) + b"\x00\x20" + p.raw_id)
    ),
    "auth_data_is_text": lambda p, o: p.create(o, auth="text"),
    "attestation_not_cbor": lambda p, o: changed(p.create(o), attestationObject=b64(b"\xff")),
    "attestation_not_a_map": lambda p, o: changed(p.create(o), attestationObject=b64(b"\x01")),
    "attestation_too_large": lambda p, o: p.create(o, statement={"x": bytes(MAX_CBOR_BYTES)}),
    "no_attestation": lambda p, o: changed(p.create(o), attestationObject=None),
    "unknown_algorithm": lambda p, o: p.create(o, cose=es256_cose(alg=-35)),
    "algorithm_of_another_key": lambda p, o: p.create(o, cose=es256_cose(alg=-257)),
    "kind_of_another_key": lambda p, o: p.create(o, cose=es256_cose(kty=1)),
    "another_curve": lambda p, o: p.create(o, cose=es256_cose(crv=2)),
    "point_not_on_the_curve": lambda p, o: p.create(o, cose=es256_cose(y=bytes(32))),
    "short_coordinate": lambda p, o: p.create(o, cose=es256_cose(x=b"\x01")),
    "coordinate_is_a_sign": lambda p, o: p.create(o, cose=es256_cose(y=True)),
    "extra_field_in_the_key": lambda p, o: p.create(o, cose=es256_cose(extra=b"private")),
    "key_not_a_map": lambda p, o: p.create(o, cose=[]),
    "ed25519_short": lambda p, o: p.create(o, cose={1: 1, 3: -8, -1: 6, -2: bytes(31)}),
    "ed448": lambda p, o: p.create(o, cose={1: 1, 3: -8, -1: 7, -2: bytes(57)}),
    "rsa_1024": lambda p, o: p.create(o, cose=small_rsa()),
    "rsa_exponent_1": lambda p, o: p.create(
        o, cose={**cose_of(-257, private_key(-257)), -2: b"\x01"}
    ),
}


@pytest.mark.parametrize("bad", BAD_PASSKEYS.values(), ids=BAD_PASSKEYS)
def test_bad_new_passkey(tmp_path, bad):
    async def scenario(stack):
        before = stack.waiting.read_bytes()
        ticket = await stack.google()
        begun = await stack.begin("register", ticket)
        reply = await stack.finish(
            "register", ticket, begun, bad(Passkey(), begun["public_key"])
        )
        stack.assert_start_again(reply, "passkey_invalid", "register_finish")
        assert stack.waiting.read_bytes() == before
        assert stack.named("passkey_waiting") == []
        # Used up, but the ticket still works.
        good = Passkey()
        reply = await stack.finish("register", ticket, begun, good.create(begun["public_key"]))
        stack.assert_start_again(reply, "challenge_invalid", "register_finish")
        begun = await stack.begin("register", ticket)
        reply = await stack.finish("register", ticket, begun, good.create(begun["public_key"]))
        assert reply.status == 200

    run(tmp_path, scenario)


def test_length_of_a_credential_id(tmp_path):
    async def scenario(stack):
        for length, status in ((1, 200), (1023, 200), (1024, 403)):
            passkey = Passkey()
            passkey.raw_id = bytes(length)
            ticket = await stack.google()
            begun = await stack.begin("register", ticket)
            reply = await stack.finish(
                "register", ticket, begun, passkey.create(begun["public_key"])
            )
            assert reply.status == status

    run(tmp_path, scenario)


def test_attestation_and_extensions_are_ignored(tmp_path):
    async def scenario(stack):
        passkey = Passkey()
        ticket = await stack.google()
        begun = await stack.begin("register", ticket)
        credential = passkey.create(
            begun["public_key"],
            fmt="packed",
            statement={"alg": -7, "sig": b"nonsense", "x5c": [b"nonsense"]},
            flags=0xC5,
            tail=cbor({"credProtect": 2}),
        )
        reply = await stack.finish("register", ticket, begun, credential)
        stack.approve(reply.json["code"])
        assert (await stack.sign_in(passkey)).status == 200

    run(tmp_path, scenario)


def test_a_credential_id_is_held_once_over_all_people(tmp_path):
    async def scenario(stack):
        passkey = await stack.enrolled()
        thief = Passkey(number=1)
        thief.raw_id = passkey.raw_id
        for user in (ONE, TWO):
            ticket = await stack.google(user)
            begun = await stack.begin("register", ticket)
            reply = await stack.finish(
                "register", ticket, begun, thief.create(begun["public_key"])
            )
            stack.assert_start_again(reply, "passkey_invalid", "register_finish", user)

    run(tmp_path, scenario)


def test_what_is_stored_as_waiting(tmp_path):
    async def scenario(stack):
        passkey = Passkey()
        code = await stack.register(passkey, address=ADDR_B)
        assert json.loads(stack.waiting.read_bytes()) == {
            "version": 1,
            "waiting": {
                ONE: {
                    "credential_id": passkey.id,
                    "user_handle": passkey.handle,
                    "alg": -7,
                    "public_key_spki": spki_of(passkey.key),
                    "code": code,
                    "device_address": ADDR_B,
                    "created_at": "2026-01-01T00:00:00Z",
                    "expires_at": "2026-01-02T00:00:00Z",
                }
            },
        }
        assert re.fullmatch(r"[0-9]{6}", code)
        assert stat.S_IMODE(stack.waiting.stat().st_mode) == 0o600
        assert not list(stack.folder.glob(".*"))  # no temporary file is left
        # One for each person: a new one replaces it, another person's stays.
        await stack.register(Passkey(number=1), TWO)
        newer = Passkey(-8)
        await stack.register(newer)
        waiting = WaitingPasskeyStore(stack.waiting).load()
        assert waiting.keys() == {ONE, TWO}
        assert waiting[ONE].credential_id == newer.id

    run(tmp_path, scenario)


def test_the_code_is_random_and_keeps_its_zeros(tmp_path, monkeypatch):
    limits = []
    monkeypatch.setattr(passkeys.secrets, "randbelow", lambda limit: limits.append(limit) or 42)

    async def scenario(stack):
        assert await stack.register(Passkey()) == "000042"
        assert limits == [1_000_000]

    run(tmp_path, scenario)


def test_each_begin_makes_new_values(tmp_path):
    async def scenario(stack):
        ticket = await stack.google()
        values = []
        for _ in range(3):
            begun = await stack.begin("register", ticket)
            options = begun["public_key"]
            values += [begun["ceremony_id"], options["challenge"], options["user"]["id"]]
            begun = await stack.begin("signin", ticket)
            values += [begun["ceremony_id"], begun["public_key"]["challenge"]]
        assert len(set(values)) == len(values) == 15
        assert all(TOKEN_RE.fullmatch(value) for value in values)

    run(tmp_path, scenario)


# --- The limit on begins -------------------------------------------------------------------------


@pytest.mark.parametrize("last", ["signin", "register"])
def test_20_begins_for_each_ticket(tmp_path, last):
    async def scenario(stack):
        ticket = await stack.google()
        for number in range(20):  # both kinds count together
            await stack.begin(("signin", "register")[number % 2], ticket)
        reply = await stack.post(f"/{last}/begin", {}, ticket)
        assert (reply.status, reply.body) == (429, b'{"error":"try_later"}')
        assert stack.events[-1] == {
            "time": format_utc(WALL),
            "event": "begins_limited",
            "user": ONE,
            "source": A,
            "route": f"{last}_begin",
        }
        assert stack.named("request_refused") == []  # it isn't a refusal that counts
        await stack.begin(last, await stack.google())  # another ticket has its own

    run(tmp_path, scenario)


@pytest.fixture
def manager(tmp_path):
    make_files(tmp_path)
    clock = Clock(1000.0)
    made = PasskeyManager(
        ApprovedPasskeyStore(tmp_path / "approved.json"),
        WaitingPasskeyStore(tmp_path / "waiting.json"),
        FrontEventLogger([].append),
        rp_id=RP,
        confirm_origin=CONFIRM,
        clock=clock,
        wall_clock=lambda: WALL,
    )
    return SimpleNamespace(it=made, clock=clock, folder=tmp_path)


def test_the_begin_window_slides(manager):
    for _ in range(20):
        manager.it.begin_authentication("owner", ONE, "signin", A)
        manager.clock.now += 10
    manager.clock.now = 1599.9
    with pytest.raises(TooManyBeginsError):
        manager.it.begin_authentication("owner", ONE, "signin", A)
    manager.clock.now = 1600.0  # the first is 600 seconds old, and a refused one didn't count
    manager.it.begin_authentication("owner", ONE, "signin", A)
    with pytest.raises(TooManyBeginsError):
        manager.it.begin_authentication("owner", ONE, "signin", A)


def approve_directly(folder, *passkey_owners):
    records = [
        ApprovedPasskey(user, passkey.id, passkey.handle, passkey.alg, spki_of(passkey.key), when)
        for user, passkey in passkey_owners
        for when in [format_utc(WALL)]
    ]
    replace_file(folder / "approved.json", approved_document(records))


def test_a_challenge_is_bound_to_all_that_was_recorded(manager):
    passkey = Passkey()
    passkey.handle = new_token()
    approve_directly(manager.folder, (ONE, passkey))

    def finish(owner="owner", actions=("issue", "renew"), user=ONE, source=A, ceremony=None):
        begun = manager.it.begin_authentication("owner", ONE, "issue", A)
        answer = passkey.get(begun["public_key"])
        return manager.it.finish_authentication(
            owner, actions, user, source, ceremony or begun["ceremony_id"], answer
        )

    assert finish() == "issue"  # the action recorded at the begin
    wrong = [
        {"owner": "other"},
        {"actions": ("signin",)},
        {"user": TWO},
        {"source": B},
        {"ceremony": new_token()},
        {"ceremony": "é" * 43},
        {"ceremony": 7},
    ]
    for change in wrong:
        with pytest.raises(ChallengeInvalidError):
            finish(**change)
    with pytest.raises(ValueError, match="unknown action"):
        manager.it.begin_authentication("owner", ONE, "register", A)


def test_what_the_manager_forgets(manager):
    for number in range(50):
        manager.it.begin_authentication(f"owner{number}", ONE, "signin", A)
    manager.clock.now += 600
    manager.it.begin_authentication("owner", ONE, "signin", A)
    assert len(manager.it._challenges) == len(manager.it._begins) == 1


def test_the_relying_party_fits_the_origin(tmp_path):
    def make(rp_id, origin):
        PasskeyManager(None, None, None, rp_id=rp_id, confirm_origin=origin)

    make(RP, CONFIRM)
    make("example.com", CONFIRM)
    for rp_id, origin in ((RP, "https://evil.example:8444"), ("ample.com", CONFIRM), (RP, "x")):
        with pytest.raises(ValueError):
            make(rp_id, origin)


# --- The owner's tool ----------------------------------------------------------------------------


def test_what_the_owner_may_not_approve(tmp_path):
    async def scenario(stack):
        code = await stack.register(Passkey())
        wrong_code = f"{(int(code) + 1) % 1_000_000:06d}"
        before = stack.approved.read_bytes(), stack.waiting.read_bytes()
        for args, text in (
            ((wrong_code,), "code is wrong"),
            (("",), "code is wrong"),
            (("é",), "code is wrong"),
            ((code, ONE, ADDR_B), "another device"),
            ((code, ONE, f"{ADDR_A} "), "another device"),
            ((code, TWO), "no passkey is waiting"),
        ):
            with pytest.raises(PasskeyAdminError, match=text):
                stack.approve(*args)
        stack.wall.now += 86400
        with pytest.raises(PasskeyAdminError, match="lapsed"):
            stack.approve(code)
        assert list_waiting(stack.waiting, stack.wall()) == []
        assert (stack.approved.read_bytes(), stack.waiting.read_bytes()) == before
        assert stack.audit == []

        stack.wall.now -= 1  # one second before
        stack.approve(code)
        assert json.loads(stack.waiting.read_bytes())["waiting"] == {}
        assert stack.audit == [
            '{"time":"2026-01-01T23:59:59Z","event":"passkey_approved","user":"u_sample01"}\n'
        ]
        with pytest.raises(PasskeyAdminError, match="no passkey is waiting"):
            stack.approve(code)  # a code works once

    run(tmp_path, scenario)


def test_five_approved_passkeys_at_most(tmp_path):
    async def scenario(stack):
        owned = [await stack.enrolled(Passkey(number=number % 2)) for number in range(5)]
        await stack.enrolled(Passkey(number=1), TWO)  # another person's don't count
        sixth = Passkey()
        code = await stack.register(sixth)  # registering is always allowed
        with pytest.raises(PasskeyAdminError, match="5 approved"):
            stack.approve(code)
        stack.assert_start_again(await stack.sign_in(sixth), "passkey_invalid")
        remove_passkey(stack.approved, ONE, owned[0].id)
        stack.approve(code)
        assert (await stack.sign_in(sixth)).status == 200

    run(tmp_path, scenario)


def test_approving_an_id_that_is_held_already(tmp_path):
    async def scenario(stack):
        first, second = Passkey(), Passkey(number=1)
        second.raw_id = first.raw_id
        codes = await stack.register(first, ONE), await stack.register(second, TWO)
        stack.approve(codes[0], ONE)
        with pytest.raises(PasskeyAdminError, match="approved already"):
            stack.approve(codes[1], TWO)

    run(tmp_path, scenario)


def test_approval_and_removal_work_at_once(tmp_path):
    async def scenario(stack):
        passkey = Passkey()
        code = await stack.register(passkey)
        ticket = await stack.google()

        async def attempt(between=lambda: None):
            begun = await stack.begin("signin", ticket)
            between()
            return await stack.finish("signin", ticket, begun, passkey.get(begun["public_key"]))

        def remove():
            remove_passkey(
                stack.approved, ONE, passkey.id, audit_write=stack.audit.append, now_wall=WALL
            )

        stack.assert_start_again(await attempt(), "passkey_invalid")
        # Even between a begin and its finish, both ways.
        assert (await attempt(lambda: stack.approve(code))).status == 200
        ticket = await stack.google()
        stack.assert_start_again(await attempt(remove), "passkey_invalid")
        stack.assert_start_again(await attempt(), "passkey_invalid")
        assert json.loads(stack.audit[-1]) == {
            "time": format_utc(WALL),
            "event": "passkey_removed",
            "user": ONE,
        }

    run(tmp_path, scenario)


def test_remove_only_what_is_named(tmp_path):
    make_files(tmp_path)
    path = tmp_path / "approved.json"
    path.chmod(0o644)
    one, two = Passkey(), Passkey(number=1)
    one.handle = two.handle = new_token()
    approve_directly(tmp_path, (ONE, one), (TWO, two))
    for user, credential in ((TWO, one.id), (ONE, "AAAA")):
        with pytest.raises(PasskeyAdminError, match="no such"):
            remove_passkey(path, user, credential)
    remove_passkey(path, ONE, one.id)
    assert [record.user_id for record in list_approved(path)] == [TWO]
    assert stat.S_IMODE(path.stat().st_mode) == 0o644  # `front` can still read it


def test_command_line(tmp_path, monkeypatch, capsys):
    make_files(tmp_path)
    monkeypatch.setattr(passkey_admin, "time", SimpleNamespace(time=lambda: WALL + 60))
    waiting, approved = tmp_path / "waiting.json", tmp_path / "approved.json"
    audit = tmp_path / "audit.jsonl"
    passkey = Passkey()
    WaitingPasskeyStore(waiting).put(
        ONE,
        WaitingPasskey(
            passkey.id, new_token(), -7, spki_of(passkey.key), "012345", ADDR_A,
            format_utc(WALL), format_utc(WALL + 86400),
        ),
        WALL,
    )  # fmt: skip

    def tool(*args):
        status = passkey_admin.main([str(arg) for arg in args])
        printed = capsys.readouterr()
        assert printed.err == ""
        return status, printed.out

    files = ("--approved", approved, "--audit", audit, "--user", ONE)
    listing = f"{ONE}  code 012345  device {ADDR_A}  until 2026-01-02T00:00:00Z\n"
    assert tool("list-waiting", "--waiting", waiting) == (0, listing)
    assert tool("list-approved", "--approved", approved) == (0, "No passkey is approved.\n")

    approve = ("approve", "--waiting", waiting, *files)
    for code, device in (("999999", ADDR_A), ("012345", ADDR_B)):
        status, text = tool(*approve, "--code", code, "--device", device)
        assert (status, text.partition(":")[0]) == (1, "Stopped")
    assert audit.read_text() == ""
    assert tool(*approve, "--code", "012345", "--device", ADDR_A)[0] == 0
    assert tool("list-waiting", "--waiting", waiting) == (0, "No passkey is waiting.\n")
    status, text = tool("list-approved", "--approved", approved)
    assert (status, text) == (0, f"{ONE}  approved 2026-01-01T00:01:00Z  {passkey.id}\n")

    remove = ("remove", *files, f"--credential={passkey.id}")
    assert tool(*remove)[0] == 0
    assert tool(*remove)[0] == 1
    assert tool("list-approved", "--approved", approved) == (0, "No passkey is approved.\n")
    assert [json.loads(line) for line in audit.read_text().splitlines()] == [
        {"time": "2026-01-01T00:01:00Z", "event": f"passkey_{done}", "user": ONE}
        for done in ("approved", "removed")
    ]
    assert stat.S_IMODE(audit.stat().st_mode) == 0o600

    # Faults: a file that isn't there, and no place for the audit line.
    assert tool("list-waiting", "--waiting", tmp_path / "none")[0] == 1
    assert not (tmp_path / "none").exists()
    before = approved.read_bytes()
    no_audit = ("--approved", approved, "--audit", tmp_path, "--user", ONE)
    assert tool("remove", *no_audit, "--credential=AAAA")[0] == 1
    assert approved.read_bytes() == before
    with pytest.raises(SystemExit):
        passkey_admin.main(["approve", "--user", "nobody"])


def test_an_approval_is_recorded_even_if_the_waiting_list_stays(tmp_path, monkeypatch):
    async def scenario(stack):
        code = await stack.register(Passkey())

        def broken(*_args):
            raise PasskeyRecordsError("the records can't be saved")

        monkeypatch.setattr(WaitingPasskeyStore, "remove", broken)
        with pytest.raises(PasskeyAdminError, match="IS approved"):
            stack.approve(code)
        assert len(list_approved(stack.approved)) == len(stack.audit) == 1

    run(tmp_path, scenario)


# --- The records ---------------------------------------------------------------------------------


def approved_entry(**changes):
    entry = {
        "user_id": ONE,
        "credential_id": "AAAA",
        "user_handle": "A" * 43,
        "alg": -7,
        "public_key_spki": spki_of(private_key(-7)),
        "approved_at": "2026-01-01T00:00:00Z",
    }
    return {**entry, **changes}


def p384_spki():
    return spki_of(ec.generate_private_key(ec.SECP384R1()))


BAD_APPROVED = {
    "user_id": lambda: approved_entry(user_id="u_Sample01"),
    "user_id_with_newline": lambda: approved_entry(user_id=f"{ONE}\n"),
    "empty_credential_id": lambda: approved_entry(credential_id=""),
    "padded_credential_id": lambda: approved_entry(credential_id="AA=="),
    "another_spelling_of_an_id": lambda: approved_entry(credential_id="AB"),
    "long_credential_id": lambda: approved_entry(credential_id=b64(bytes(1024))),
    "short_handle": lambda: approved_entry(user_handle="AAAA"),
    "unknown_algorithm": lambda: approved_entry(alg=-35),
    "algorithm_is_text": lambda: approved_entry(alg="-7"),
    "algorithm_of_another_key": lambda: approved_entry(alg=-8),
    "another_curve": lambda: approved_entry(public_key_spki=p384_spki()),
    "small_rsa": lambda: approved_entry(alg=-257, public_key_spki=spki_of(small_rsa_key())),
    "not_a_key": lambda: approved_entry(public_key_spki="AAAA"),
    "time": lambda: approved_entry(approved_at="2026-02-30T00:00:00Z"),
    "extra_field": lambda: approved_entry(note="x"),
    "missing_field": lambda: leave_out(approved_entry(), "alg"),
    "not_an_object": lambda: [],
}


@pytest.mark.parametrize("bad", BAD_APPROVED.values(), ids=BAD_APPROVED)
def test_one_bad_approved_entry_spoils_the_file(bad):
    good = approved_entry(credential_id="BBBB")
    assert len(parse_approved(json.dumps({"version": 1, "passkeys": [good]}).encode())) == 1
    with pytest.raises(PasskeyRecordsError):
        parse_approved(json.dumps({"version": 1, "passkeys": [good, bad()]}).encode())


def test_approved_ids_are_unique_over_all_people():
    entries = [approved_entry(), approved_entry(user_id=TWO)]
    with pytest.raises(PasskeyRecordsError):
        parse_approved(json.dumps({"version": 1, "passkeys": entries}).encode())


@pytest.mark.parametrize(
    "text",
    [
        "",
        "[]",
        '{"version":2,"passkeys":[]}',
        '{"version":true,"passkeys":[]}',
        '{"version":1,"passkeys":{}}',
        '{"version":1}',
        '{"version":1,"passkeys":[],"passkeys":[]}',
        '{"version":1,"passkeys":[],"more":1}',
    ],
)
def test_bad_top_of_the_approved_file(text):
    with pytest.raises(PasskeyRecordsError):
        parse_approved(text.encode())


@pytest.mark.parametrize(
    "change",
    [
        {"code": "12345"},
        {"code": "１２３４５６"},
        {"code": 123456},
        {"device_address": "attacker"},
        {"device_address": "1.2.3.4\x1b[2J"},
        {"expires_at": "2026-01-02T00:00:01Z"},
        {"expires_at": "2026-01-01T00:00:00Z"},
        {"more": 1},
        {"alg": -8},
    ],
)
def test_bad_waiting_entry(tmp_path, change):
    make_files(tmp_path)
    path = tmp_path / "waiting.json"
    entry = approved_entry()
    del entry["user_id"], entry["approved_at"]
    entry |= {"code": "123456", "device_address": "::1"}
    entry |= {"created_at": "2026-01-01T00:00:00Z", "expires_at": "2026-01-02T00:00:00Z"}
    path.write_text(json.dumps({"version": 1, "waiting": {ONE: entry}}))
    assert WaitingPasskeyStore(path).load().keys() == {ONE}
    path.write_text(json.dumps({"version": 1, "waiting": {ONE: {**entry, **change}}}))
    with pytest.raises(PasskeyRecordsError):
        WaitingPasskeyStore(path).load()


def spoil(path, how):
    if how == "missing":
        path.unlink()
    elif how == "damaged":
        path.write_text("{")
    elif how == "large":
        path.write_text(path.read_text() + " " * 1024 * 1024)
    elif how == "symlink":
        path.rename(path.with_suffix(".real"))
        path.symlink_to(path.with_suffix(".real"))


@pytest.mark.parametrize("name", ["approved", "waiting"])
@pytest.mark.parametrize("how", ["missing", "damaged", "large", "symlink"])
def test_missing_or_damaged_records_close_every_port(tmp_path, name, how):
    async def scenario(stack):
        ticket = await stack.google()
        path = getattr(stack, name)
        good = path.read_bytes()
        spoil(path, how)
        for target in POST_ROUTES:
            reply = await stack.post(target, {}, ticket)
            assert (reply.status, reply.body) == (503, b'{"error":"unavailable"}')
        assert (await stack.get("/", port="proxied")).status == 503
        assert stack.named("records_unavailable") == [
            {"time": format_utc(WALL), "event": "records_unavailable", "outcome": "passkeys"}
        ]
        assert how != "missing" or not path.exists()  # `front` never makes a new one

        path.unlink(missing_ok=True)
        path.write_bytes(good)
        path.chmod(0o600)
        await stack.begin("signin", ticket)  # repaired, without a restart

    run(tmp_path, scenario)


def test_front_refuses_an_approved_file_that_it_could_write(tmp_path, monkeypatch):
    """GH-R31, with the real check: the tests own this file, as a wrong installation would."""
    monkeypatch.setattr(passkeys, "ensure_not_writable", whitelist.ensure_not_writable)

    async def scenario(stack):
        with pytest.raises(PasskeyRecordsError):
            ApprovedPasskeyStore(stack.approved).load()
        assert (await stack.get("/signin")).status == 503
        assert stack.named("records_unavailable")[0]["outcome"] == "passkeys"

    run(tmp_path, scenario)


def test_waiting_file_open_to_others(tmp_path):
    make_files(tmp_path)
    (tmp_path / "waiting.json").chmod(0o620)
    with pytest.raises(PasskeyRecordsError):
        WaitingPasskeyStore(tmp_path / "waiting.json").load()


def test_a_save_that_fails_leaves_the_old_file(tmp_path, monkeypatch):
    async def scenario(stack):
        ticket = await stack.google()
        begun = await stack.begin("register", ticket)
        before = stack.waiting.read_bytes()
        real = os.replace

        def broken(source, target):
            if Path(target) == stack.waiting:
                raise OSError("disk")
            real(source, target)

        monkeypatch.setattr(passkeys.os, "replace", broken)
        reply = await stack.finish(
            "register", ticket, begun, Passkey().create(begun["public_key"])
        )
        assert reply.status == 503
        assert stack.waiting.read_bytes() == before
        assert not list(stack.folder.glob(".*"))
        assert stack.named("passkey_waiting") == []

    run(tmp_path, scenario)


def test_lapsed_waiting_passkeys_go_with_the_next_one(tmp_path):
    async def scenario(stack):
        await stack.register(Passkey(), TWO)
        await stack.advance(86400)
        await stack.register(Passkey(number=1), ONE)
        assert WaitingPasskeyStore(stack.waiting).load().keys() == {ONE}

    run(tmp_path, scenario)


def test_utc_times():
    assert format_utc(WALL) == "2026-01-01T00:00:00Z"
    assert parse_utc("2026-01-01T00:00:00Z") == WALL
    for bad in ("2026-01-01T00:00:00+00:00", "2026-01-01T00:00:00Z\n", "2026-13-01T00:00:00Z", 1):
        with pytest.raises(ValueError):
            parse_utc(bad)


# --- CBOR ----------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "value",
    [0, 23, 24, 255, 256, 65536, 2**32, 2**64 - 1, -1, -257, -(2**64), b"", b"x" * 300, "", "é",
     [], [1, [2, b"3"]], {}, {1: 2, -1: b"x", "a": [None, True, False], b"k": {}}],
)  # fmt: skip
def test_cbor_values(value):
    encoded = cbor(value)
    assert decode(encoded) == value
    assert decode_prefix(encoded + b"rest") == (value, len(encoded))


@pytest.mark.parametrize(
    "data",
    [
        "",  # nothing
        "18", "1900", "41", "6261", "81", "a101",  # ends early
        "9bffffffffffffffff", "bbffffffffffffffff", "5bffffffffffffffff",  # huge lengths
        "1c", "1d", "1e", "5f4100ff", "7f6100ff", "9fff", "bfff", "ff",  # indefinite or reserved
        "c000", "d81800",  # tags
        "f7", "e0", "f820", "f93c00", "fa3f800000", "fb3ff0000000000000",  # undefined, floats
        "61ff", "62c080", "63eda080",  # not UTF-8
        "a201000100", "a2616100616100",  # a key twice
        "a20100180100",  # the same key, spelled longer
        "a1f500", "a1f600", "a18000", "a1a000",  # keys of other kinds
        "0000",  # more than one item
    ],
)  # fmt: skip
def test_cbor_that_is_refused(data):
    with pytest.raises(CborError):
        decode(bytes.fromhex(data))


def test_cbor_limits():
    assert decode(b"\x81" * 7 + b"\x01") == [[[[[[[1]]]]]]]
    for data in (b"\x81" * 8 + b"\x01", b"\xa1\x01" * 8 + b"\x01", b"\x81" * MAX_CBOR_BYTES):
        with pytest.raises(CborError, match="nested"):
            decode(data)
    full = cbor(bytes(MAX_CBOR_BYTES - 3))
    assert len(full) == MAX_CBOR_BYTES
    decode(full)
    for call in (decode, decode_prefix):
        with pytest.raises(CborError, match="too large"):
            call(full + b"\x00")


# --- The confirm site ----------------------------------------------------------------------------


def test_the_page_and_its_files(tmp_path):
    async def scenario(stack):
        ticket = await stack.google()
        page = await stack.get("/signin", cookies={"ticket": ticket.cookie})
        text = page.body.decode()
        assert page.all("Content-Type") == ["text/html; charset=utf-8"]
        assert page.headers[2:] == PROTECTIVE
        assert "Use my passkey" in text
        assert "Set up a passkey on this device" in text
        # Nothing that the policy would block.
        assert re.findall(r"<script[^>]*>[^<]*", text) == [
            '<script src="/static/confirm.js" defer>'
        ]
        assert not re.search(r"<style|\sstyle=|\son[a-z]+=|javascript:", text)

        links = re.findall(r'(?:src|href)="(/[^"]*)"', text)
        assert sorted(links) == ["/static/confirm.css", "/static/confirm.js", "/static/icon.svg"]
        types = {
            "css": "text/css; charset=utf-8",
            "js": "text/javascript; charset=utf-8",
            "svg": "image/svg+xml",
        }
        for link in links:
            reply = await stack.get(link)  # open to anyone
            assert reply.status == 200
            assert reply.all("Content-Type") == [types[link.rpartition(".")[2]]]
            assert reply.all("Content-Length") == [str(len(reply.body))]
            assert reply.headers[2:] == PROTECTIVE
        assert stack.named("request_refused") == []

    run(tmp_path, scenario)


def test_wrong_routes(tmp_path):
    async def scenario(stack):
        ticket = await stack.google()
        cookies = {"ticket": ticket.cookie}
        targets = ["/", "/signin?", "/signin?x=1", "/signin/", "/Signin", "//signin", "/%73ignin"]
        targets += ["/signin/begin", "/register/finish", "/api/session"]
        targets += ["/key", "/key?action=issue"]
        targets += ["/static/", "/static/Confirm.js", "/static/confirm.js?x", "/static/../signin"]
        targets += [f"/static/{'a' * 62}.js"]
        for target in targets:
            reply = await stack.get(target, cookies=cookies)
            stack.assert_refused(reply, "wrong_route", "none")
        stack.assert_refused(await stack.get("/static/app.js"), "wrong_route", "confirm_static")
        for method in ("HEAD", "OPTIONS", "PUT"):
            await stack.get("/signin", cookies=cookies, method=method)
            assert stack.named("request_refused")[-1]["outcome"] == "wrong_route"
        stack.assert_refused(await stack.post("/signin", {}, ticket), "wrong_route", "none")

    run(tmp_path, scenario)


def test_who_may_open_the_page(tmp_path):
    async def scenario(stack):
        ticket = await stack.google()
        cookies = {"ticket": ticket.cookie}
        stack.assert_refused(await stack.get("/signin"), "no_ticket", "signin_page")
        reply = await stack.get("/signin", cookies=cookies, address=ADDR_B)
        stack.assert_refused(reply, "ticket_other_device", "signin_page")
        await stack.advance(599)
        assert (await stack.get("/signin", cookies=cookies)).status == 200
        await stack.advance(1)
        stack.assert_refused(await stack.get("/signin", cookies=cookies), "no_ticket")

        cookies = {"ticket": (await stack.google()).cookie}
        stack.whitelist = replace(LISTED, users={TWO: LISTED.users[TWO]})
        stack.assert_refused(await stack.get("/signin", cookies=cookies), "not_listed")
        stack.whitelist = LISTED  # listed again, but the ticket is gone for good
        stack.assert_refused(await stack.get("/signin", cookies=cookies), "no_ticket")

    run(tmp_path, scenario)


def test_a_session_from_another_device_alerts_on_static_files(tmp_path):
    async def scenario(stack):
        raw, _session = stack.front.start_session(ONE, A)
        reply = await stack.get("/static/icon.svg", cookies={"session": raw}, address=ADDR_B)
        assert reply.status == 200
        assert stack.named("session_wrong_device")[-1]["source"] == B

    run(tmp_path, scenario)


def test_sign_in_replaces_this_browsers_session_and_cuts_its_replies(tmp_path):
    async def scenario(stack):
        passkey = await stack.enrolled()
        old = (await stack.sign_in(passkey)).cookie("__Host-gh_session")
        reader, writer = await asyncio.open_connection("127.0.0.1", stack.ports["proxied"])
        headers = [("Host", HOSTS["proxied"]), ("Cookie", f"__Host-gh_session={old}")]
        writer.write(raw_request("GET", "/stream", headers))
        await reader.readuntil(b"stories")
        assert len(stack.front.open_replies) == 1

        # A failed finish leaves the old session alone.
        ticket = await stack.google()
        begun = await stack.begin("signin", ticket)
        bad = passkey.get(begun["public_key"], flags=0)
        await stack.finish("signin", ticket, begun, bad, session=old)
        assert stack.named("session_ended") == []

        done = await stack.sign_in(passkey, session=old)
        assert done.status == 200
        with contextlib.suppress(ConnectionError):
            async with asyncio.timeout(5):
                assert await reader.read() == b""
        writer.close()
        with contextlib.suppress(ConnectionError):
            await writer.wait_closed()
        assert len(stack.front.open_replies) == 0
        assert [event["outcome"] for event in stack.named("session_ended")] == ["replaced"]
        await stack.assert_nobody_in({"session": old})
        new = {"session": done.cookie("__Host-gh_session")}
        assert (await stack.get("/api/session", port="home", cookies=new)).status == 200
        assert len(stack.named("session_new_device")) == 1  # known by now

    run(tmp_path, scenario)


def test_a_session_that_cannot_start_leaves_the_ticket(tmp_path, monkeypatch):
    async def scenario(stack):
        passkey = await stack.enrolled()
        ticket = await stack.google()
        begun = await stack.begin("signin", ticket)
        real = os.replace

        def broken(source, target):
            if Path(target).name == "known.json":
                raise OSError("disk")
            real(source, target)

        with monkeypatch.context() as patch:
            patch.setattr(os, "replace", broken)
            reply = await stack.finish("signin", ticket, begun, passkey.get(begun["public_key"]))
        assert reply.status == 503
        assert reply.all("Set-Cookie") == []
        assert stack.named("session_started") == []
        begun = await stack.begin("signin", ticket)
        reply = await stack.finish("signin", ticket, begun, passkey.get(begun["public_key"]))
        assert reply.status == 200

    run(tmp_path, scenario)


def test_the_hook_for_the_key_routes(tmp_path):
    seen = []

    async def key_routes(exchange):
        exchange.route = "key_page"
        seen.append((exchange.head.method, exchange.head.target))
        return json_response(200, {}, "confirm")

    async def scenario(stack):
        for target in ("/key?action=issue", "/key/begin", "/key/finish", "/key/revoke"):
            assert (await stack.get(target)).status == 200
        assert (await stack.get("/key/other")).status == 404
        assert seen == [
            ("GET", "/key?action=issue"),
            ("GET", "/key/begin"),
            ("GET", "/key/finish"),
            ("GET", "/key/revoke"),
        ]

    run(tmp_path, scenario, key_routes=key_routes)


# --- The contract's samples ----------------------------------------------------------------------

AAA, BBB, CCC = "A" * 43, "B" * 42 + "A", "C" * 42 + "A"
SAMPLES = [
    sample
    for sample in EXAMPLES["front_routes"]
    if sample["request"]["path"].startswith(("/signin", "/register"))
]


def test_there_are_16_samples():
    assert len(SAMPLES) == 16


@pytest.mark.parametrize("sample", SAMPLES, ids=lambda sample: sample["name"])
def test_sample_of_the_confirm_site(tmp_path, monkeypatch, sample):
    """The sample's own request, byte for byte, gets the sample's own reply. Only a finish that
    has to succeed gets a real credential in place of the placeholders."""
    route, request, expected = sample["route"], sample["request"], sample["reply"]
    kind, step = route.split("_")
    case = sample["name"].removeprefix(f"{route}_")
    code = re.search(r"Internal code (\w+)", sample["note"])

    async def scenario(stack):
        passkey = await stack.enrolled() if case == "ok" and kind == "signin" else Passkey()
        # The values of the samples: ticket and its token, then session and its token.
        monkeypatch.setattr(sessions, "new_token", iter([AAA, CCC, BBB, AAA]).__next__)
        made = [AAA, BBB] if kind == "signin" else [AAA, AAA, BBB]  # `user.id` first
        monkeypatch.setattr(passkeys, "new_token", itertools.cycle(made).__next__)
        monkeypatch.setattr(passkeys.secrets, "randbelow", lambda _limit: 0)
        stack.sessions.create_ticket(ONE, A)
        ticket = Ticket(AAA, CCC)

        body, headers, address = request["body"].encode(), request["headers"], ADDR_A
        assert dict(headers)["Content-Length"] == str(len(body))
        if step == "finish":
            begun = await stack.begin(kind, ticket)
            if case == "ok":
                options = begun["public_key"]
                answer = passkey.get(options) if kind == "signin" else passkey.create(options)
                fields = {**json.loads(body), "credential": answer}
                body = json.dumps(fields).encode()
                headers = [
                    (name, str(len(body)) if name == "Content-Length" else value)
                    for name, value in headers
                ]
        if case == "try_later":
            for _ in range(20):
                await stack.begin(kind, ticket)
        elif code and code[1] == "ticket_other_device":
            address = ADDR_B
        elif code and code[1] == "home_down":
            stack.clock.now += 10
        elif code and code[1] == "records_damaged":
            stack.approved.unlink()
        elif code and code[1] == "challenge_invalid":
            await stack.advance(121)

        raw = raw_request(request["method"], request["path"], headers, body)
        reply = await stack.send("confirm", raw, address)
        assert (reply.status, reply.body.decode()) == (expected["status"], expected["body"])
        own = [tuple(header) for header in expected["headers"]]
        assert reply.headers == [*own, *PROTECTIVE]
        if case in ("refused", "start_again"):
            last = stack.named("request_refused")[-1]
            assert (last["route"], last["outcome"]) == (route, code[1])

    run(tmp_path, scenario)


def test_events_have_the_fields_of_the_samples(tmp_path):
    async def scenario(stack):
        passkey = Passkey()
        await stack.register(passkey)
        await stack.sign_in(passkey)
        ticket = await stack.google()
        for _ in range(21):
            await stack.post("/signin/begin", {}, ticket)
        samples = {sample["event"]: sample for sample in EXAMPLES["events"]}
        for name in ("passkey_waiting", "passkey_failed", "begins_limited", "request_refused"):
            [event] = stack.named(name)
            assert list(event) == list(samples[name])

    run(tmp_path, scenario)


# --- GH-C13: nothing private in the logs ---------------------------------------------------------


def test_nothing_private_is_logged(tmp_path, monkeypatch, caplog, capsys):
    caplog.set_level(logging.DEBUG)
    monkeypatch.setattr(passkeys.secrets, "randbelow", lambda _limit: 493817)
    private = {"493817", ADDR_A, ADDR_B, KEY.hex()}
    private |= {user.email for user in LISTED.users.values()}
    private |= {user.name for user in LISTED.users.values()}
    lines = []

    def note(value):
        """Every text in a message is private, but for those that anyone knows."""
        if isinstance(value, dict):
            for item in value.values():
                note(item)
        elif isinstance(value, str) and len(value) >= 20 and value not in (RP, f"{HOME}/"):
            private.add(value)

    async def scenario(stack):
        passkey = Passkey()

        async def step(kind, address=ADDR_A, *, bad=False):
            ticket = await stack.google(ONE, address)
            begun = await stack.begin(kind, ticket)
            options = begun["public_key"]
            flags = {"flags": 0} if bad else {}
            make = passkey.get if kind == "signin" else passkey.create
            answer = make(options, **flags)
            reply = await stack.finish(kind, ticket, begun, answer)
            note({"cookie": ticket.cookie, "csrf": ticket.csrf, "begun": begun, "answer": answer})
            note({"session": reply.cookie("__Host-gh_session")})
            return ticket, begun, answer, reply

        await step("register", bad=True)
        *_rest, registered = await step("register", ADDR_B)
        assert registered.json["code"] == "493817"
        stack.approve("493817", address=ADDR_B)
        await step("signin", bad=True)
        ticket, begun, answer, done = await step("signin")
        assert done.status == 200
        await stack.finish("signin", ticket, begun, answer)
        await stack.get(f"/signin?canary-{'q' * 20}", cookies={"ticket": ticket.cookie})
        private.add("canary")
        await stack.get("/api/me", port="home", cookies={"session": ticket.csrf}, address=ADDR_B)
        ticket = await stack.google()
        for _ in range(21):
            await stack.post("/register/begin", {}, ticket)
        await stack.post("/signin/finish", {"ceremony_id": "493817"}, ticket)
        note({"cookie": ticket.cookie, "csrf": ticket.csrf})
        stack.approved.write_text("{")
        assert (await stack.get("/signin")).status == 503
        lines.extend([*stack.lines, *stack.audit])

    run(tmp_path, scenario)
    seen = {json.loads(line)["event"] for line in lines}
    assert seen >= {
        "passkey_waiting", "passkey_failed", "begins_limited", "request_refused",
        "session_started", "session_new_device", "records_unavailable", "passkey_approved",
    }  # fmt: skip
    printed = capsys.readouterr()
    assert (printed.out, printed.err) == ("", "")
    logged = "".join([*lines, *(record.getMessage() for record in caplog.records)])
    assert len(private) > 40
    assert [item for item in private if item in logged] == []


def test_records_do_not_show_their_secrets(tmp_path):
    async def scenario(stack):
        code = await stack.register(Passkey())
        ticket = await stack.google()
        begun = await stack.begin("register", ticket)
        [waiting] = WaitingPasskeyStore(stack.waiting).load().values()
        [entry] = list_waiting(stack.waiting, stack.wall())
        approved = stack.approve(code)
        shown = repr([waiting, entry, approved, stack.manager._challenges])
        secrets = [code, ADDR_A, waiting.credential_id, waiting.user_handle]
        secrets += [waiting.public_key_spki, begun["ceremony_id"]]
        secrets += [begun["public_key"]["challenge"], begun["public_key"]["user"]["id"]]
        assert [item for item in secrets if item in shown] == []

    run(tmp_path, scenario)


def test_errors_never_repeat_the_input(manager):
    begun = manager.it.begin_registration("owner", ONE, "Name", A)
    credential = Passkey().create(begun["public_key"], client={"origin": "https://canary.example"})
    with pytest.raises(PasskeyInvalidError) as caught:
        manager.it.finish_registration("owner", ONE, A, ADDR_A, begun["ceremony_id"], credential)
    assert "canary" not in repr(caught.value)
    assert caught.value.__suppress_context__


@pytest.mark.parametrize("name", ["cbor", "passkeys", "confirm_site", "front_server"])
def test_front_modules_have_no_other_way_to_log(name):
    tree = ast.parse((SOURCES / f"{name}.py").read_text("utf-8"))
    names = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
    imported = {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.Import | ast.ImportFrom)
        for alias in node.names
    }
    assert "print" not in names
    assert not imported & {"logging", "warnings", "traceback", "sys", "syslog"}
