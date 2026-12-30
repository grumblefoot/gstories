"""Slice 5, offline over loopback: GH-C11 and GH-C13, the key parts of GH-C8, C10, C14 and C15, and
the contract's samples of `/api/key`, `/key*` and `/v1/*`. The passkeys are real keys in software.

The stand-ins for a browser, a passkey and `home` are those of slice 4, so no Unix socket is needed.
"""

from __future__ import annotations

import ast
import asyncio
import contextlib
import copy
import datetime
import hashlib
import itertools
import json
import logging
import os
import re
import ssl
import stat
from dataclasses import dataclass
from pathlib import Path

import pytest
import test_slice4_passkeys as slice4
from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat
from cryptography.x509.oid import NameOID
from test_slice4_passkeys import (
    ADDR_A,
    ADDR_B,
    CONFIRM,
    HOME,
    HOSTS,
    LISTED,
    ONE,
    PROTECTIVE,
    RP,
    STORIES,
    TWO,
    WALL,
    A,
    B,
    Clock,
    Passkey,
    raw_request,
    spoil,
)

from gatehouse import passkeys, sessions, spm_keys
from gatehouse.confirm_site import ConfirmSite
from gatehouse.devices import DeviceStore
from gatehouse.front_events import FrontEventLogger
from gatehouse.front_server import (
    FrontConfig,
    FrontHooks,
    FrontServer,
    ProxiedAllowlist,
    has_keyed_service,
)
from gatehouse.home_channel import HealthMonitor, HomeChannelClient
from gatehouse.key_routes import KeyRoutes
from gatehouse.limits import RefusalLimiter
from gatehouse.passkeys import (
    ApprovedPasskeyStore,
    PasskeyManager,
    WaitingPasskeyStore,
    format_utc,
)
from gatehouse.sessions import SessionStore
from gatehouse.spm_keys import (
    KeyConflictError,
    KeyInUseError,
    KeyRecordsError,
    KeyStore,
)
from gatehouse.whitelist import WhitelistError, parse_whitelist

EXAMPLES, SOURCES = slice4.EXAMPLES, slice4.SOURCES
DAY = 86400
API_HOST = f"{RP}:8445"
CHAT, MODELS = "/v1/chat/completions", "/v1/models"
KEY_RE = re.compile(r"gst_[A-Za-z0-9_-]{43}")
KEY_ID_RE = re.compile(r"k_[a-z0-9]{8}")
QUESTION = b'{"model":"sample","messages":[]}'

# CONTRACT.md 6, written out: the code must not be its own judge.
API_REFUSED = b'{"error":{"message":"Not available.","type":"gatehouse","code":"refused"}}'
API_BUSY = (
    b'{"error":{"message":"Another request is still running. Try again when it ends.",'
    b'"type":"gatehouse","code":"busy"}}'
)
API_UNAVAILABLE = (
    b'{"error":{"message":"Gatehouse is unavailable right now.",'
    b'"type":"gatehouse","code":"unavailable"}}'
)
NOT_CONFIRM = (
    "Permissions-Policy",
    "publickey-credentials-get=(), publickey-credentials-create=()",
)
PROTECTIVE_ELSEWHERE = [*PROTECTIVE[:-2], NOT_CONFIRM, PROTECTIVE[-1]]


@pytest.fixture(autouse=True)
def files_count_as_the_owners(monkeypatch):
    monkeypatch.setattr(passkeys, "ensure_not_writable", lambda _path, _st: None)


def whitelist_with(services_of):
    """The sample whitelist with other services, or without the people who have None."""
    document = copy.deepcopy(EXAMPLES["whitelist_valid"])
    for user in document["users"]:
        user["services"] = services_of.get(user["id"], user["services"])
    document["users"] = [user for user in document["users"] if user["services"] is not None]
    return parse_whitelist(json.dumps(document).encode())


async def until(condition, timeout=5.0):
    async with asyncio.timeout(timeout):
        while not condition():
            await asyncio.sleep(0.001)


# --- The stand-ins and the harness ---------------------------------------------------------------


class FakeSpm:
    """One person's SPM. `mode` is `reply`, `silent` (it thinks for ever) or `stream`."""

    def __init__(self, name):
        self.name = name
        self.mode = "reply"
        self.seen = []
        self.open = 0
        self.more = asyncio.Queue()

    async def start(self):
        self.server = await asyncio.start_server(self._serve, "127.0.0.1", 0)
        self.address = self.server.sockets[0].getsockname()

    async def stop(self):
        self.server.close()
        await self.server.wait_closed()

    def last(self, name):
        _line, headers, _body = self.seen[-1]
        return [value for key, value in headers if key.lower() == name.lower()]

    async def _serve(self, reader, writer):
        self.open += 1
        try:
            head = await reader.readuntil(b"\r\n\r\n")
            line, *rest = head[:-4].decode("latin-1").split("\r\n")
            headers = [tuple(item.split(": ", 1)) for item in rest]
            lengths = [int(value) for key, value in headers if key == "Content-Length"]
            body = await reader.readexactly(lengths[0]) if lengths else b""
            self.seen.append((line, headers, body))
            if self.mode == "reply" or MODELS in line:
                text = json.dumps({"spm": self.name}).encode()
                writer.write(
                    b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n"
                    b"Set-Cookie: __Host-gh_session=evil; Path=/; Secure\r\n"
                    b"Gatehouse-Verified: u_sample01\r\nX-Kept: 1\r\n"
                    b"Content-Length: %d\r\n\r\n%s" % (len(text), text)
                )
                await writer.drain()
                return
            left = asyncio.ensure_future(reader.read())
            if self.mode == "stream":
                writer.write(
                    b"HTTP/1.1 200 OK\r\nContent-Type: text/event-stream\r\n"
                    b"Transfer-Encoding: chunked\r\n\r\n"
                )
                while True:
                    piece = asyncio.ensure_future(self.more.get())
                    await asyncio.wait({piece, left}, return_when=asyncio.FIRST_COMPLETED)
                    if not piece.done():
                        piece.cancel()
                        break
                    data = piece.result()
                    writer.write(b"%x\r\n%s\r\n" % (len(data), data))
                    if not data:
                        left.cancel()
                        return
            await left
        except (asyncio.IncompleteReadError, ConnectionError):
            pass
        finally:
            self.open -= 1
            writer.close()


class FakeHome(slice4.FakeHome):
    def __init__(self, events, provider):
        HomeChannelClient.__init__(self, "/unused", 0, HOSTS["home"], provider, events)
        self.user = ONE
        self.seen = []


@dataclass(frozen=True)
class Login:
    cookie: str
    csrf: str
    address: str = ADDR_A


class SleepLog:
    def __init__(self):
        self.asked = []

    async def __call__(self, seconds):
        self.asked.append(seconds)
        await asyncio.sleep(0)


class Stack(slice4.Stack):
    """The `front` of slice 4 with keys, the API port and an SPM for each person."""

    def __init__(self, folder, *, install=True, provider="https://accounts.google.com/"):
        super().__init__(folder)
        self.install, self.provider = install, provider
        self.key_file = folder / "keys.json"
        self.sleeps = SleepLog()

    def load(self):
        if self.whitelist is None:
            raise WhitelistError("whitelist is missing, unsafe or unreadable")
        return self.whitelist

    async def __aenter__(self):
        if self.install:
            slice4.make_files(self.folder)
            self.key_file.write_text('{"version":1,"keys":{}}')
            self.key_file.chmod(0o600)
        self.logger = FrontEventLogger(self.lines.append, wall_clock=self.wall)
        self.home = FakeHome(self.logger, self.provider)
        self.service = await asyncio.start_server(self._serve, "127.0.0.1", 0)
        self.spm = {ONE: FakeSpm(ONE), TWO: FakeSpm(TWO)}
        for spm in self.spm.values():
            await spm.start()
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
        self.keys = KeyStore(self.key_file, self.logger, wall_clock=self.wall)
        routes = KeyRoutes(
            HOME, CONFIRM, keys=self.keys, passkeys=self.manager, events=self.logger
        )
        site = ConfirmSite(
            HOME,
            CONFIRM,
            sessions=self.sessions,
            passkeys=self.manager,
            events=self.logger,
            key_routes_handler=routes.handle,
        )
        self.health = HealthMonitor(self.home.is_healthy, self.logger, clock=self.clock)
        self.front = FrontServer(
            FrontConfig(
                home_origin=HOME,
                confirm_origin=CONFIRM,
                proxied_origin=STORIES,
                proxied_service="stories",
                user_upstreams={ONE: self.service.sockets[0].getsockname()},
                spm_upstreams={user: spm.address for user, spm in self.spm.items()},
                allowlist=ProxiedAllowlist([("GET", "/"), ("GET", "/stream")]),
            ),
            sessions=self.sessions,
            whitelist_loader=self.load,
            devices=DeviceStore(
                self.folder / "source.key", self.folder / "known.json", self.logger
            ),
            limiter=RefusalLimiter(self.logger, clock=self.clock, sleep=self.sleeps),
            home=self.home,
            health=self.health,
            events=self.logger,
            hooks=FrontHooks(
                confirm_site=site.handle,
                home_routes=routes.home_routes,
                record_checks={"passkeys": self.manager.check_records},
            ),
            keys=self.keys,
        )
        site.attach(self.front)
        routes.attach(self.front)
        self.ports = {
            name: await self.front.listen(name, "0.0.0.0", 0) for name in (*HOSTS, "api")
        }
        await self.health.poll()
        return self

    async def __aexit__(self, *exc):
        await super().__aexit__(*exc)
        for spm in self.spm.values():
            await spm.stop()

    # Asking

    def login(self, user=ONE, address=ADDR_A):
        raw, record = self.front.start_session(user, slice4.source_of(address))
        return Login(raw, record.confirm_csrf_token, address)

    async def view(self, target, login, *, port="confirm", mode="cors", **more):
        headers = [
            ("Host", HOSTS[port]),
            ("Sec-Fetch-Mode", mode),
            ("Cookie", f"__Host-gh_session={login.cookie}"),
        ]
        raw = raw_request(more.get("method", "GET"), target, headers)
        return await self.send(port, raw, more.get("address", login.address))

    async def key_state(self, login):
        reply = await self.view("/api/key", login, port="home")
        assert reply.status == 200
        return reply.json

    async def act(self, step, fields, login, **changes):
        """POST /key/<step>. `changes`: `origin`, `csrf`, `address`, `type`. None leaves it out."""
        body = fields if isinstance(fields, bytes) else json.dumps(fields).encode()
        headers = [
            ("Host", HOSTS["confirm"]),
            ("Sec-Fetch-Mode", "cors"),
            ("Cookie", f"__Host-gh_session={login.cookie}"),
            ("Origin", changes.get("origin", CONFIRM)),
            ("Gatehouse-CSRF", changes.get("csrf", login.csrf)),
            ("Content-Type", changes.get("type", "application/json")),
            ("Content-Length", str(len(body))),
        ]
        headers = [(name, value) for name, value in headers if value is not None]
        raw = raw_request("POST", f"/key/{step}", headers, body)
        return await self.send("confirm", raw, changes.get("address", login.address))

    async def begin_key(self, action, login):
        reply = await self.act("begin", {"action": action}, login)
        assert reply.status == 200
        return reply.json

    async def finish_key(self, login, begun, passkey, **flaws):
        answer = passkey.get(begun["public_key"], **flaws)
        fields = {"ceremony_id": begun["ceremony_id"], "credential": answer}
        return await self.act("finish", fields, login)

    async def confirmed(self, action, login, passkey):
        """A whole key action, from the page to the answer."""
        assert (await self.view(f"/key?action={action}", login)).status == 200
        reply = await self.finish_key(login, await self.begin_key(action, login), passkey)
        assert reply.status == 200
        return reply.json

    def new_key(self, user=ONE):
        """A key without the pages."""
        return self.keys.issue(user, A)

    @staticmethod
    def chat_request(key, *extra, body=QUESTION):
        headers = [("Host", API_HOST), *extra]
        if key is not None:
            headers.append(("Authorization", f"Bearer {key}"))
        headers += [("Content-Type", "application/json"), ("Content-Length", str(len(body)))]
        return raw_request("POST", CHAT, headers, body)

    async def chat(self, key, *extra, address=ADDR_A):
        return await self.send("api", self.chat_request(key, *extra), address)

    async def models(self, key, *extra, address=ADDR_A, target=MODELS):
        headers = [("Host", API_HOST), *extra]
        if key is not None:
            headers.append(("Authorization", f"Bearer {key}"))
        return await self.send("api", raw_request("GET", target, headers), address)

    @contextlib.asynccontextmanager
    async def open_chat(self, key, user=ONE, *, mode="stream"):
        """A chat in progress: its first piece has arrived, or the model is still thinking."""
        spm = self.spm[user]
        seen, was = len(spm.seen), spm.mode
        spm.mode = mode
        reader, writer = await asyncio.open_connection("127.0.0.1", self.ports["api"])
        writer.write(self.chat_request(key))
        if mode == "stream":
            spm.more.put_nowait(b"data: first\n\n")
            async with asyncio.timeout(5):
                assert (await reader.readuntil(b"\r\n\r\n")).startswith(b"HTTP/1.1 200")
                assert await reader.readuntil(b"first\n\n\r\n") == b"d\r\ndata: first\n\n\r\n"
        else:
            await until(lambda: len(spm.seen) > seen)
        spm.mode = was
        try:
            yield reader, writer
        finally:
            writer.close()
            with contextlib.suppress(ConnectionError):
                await writer.wait_closed()

    # Looking

    def assert_api_refused(self, reply, outcome, user=None, route="chat_completions"):
        assert (reply.status, reply.body) == (404, API_REFUSED)
        assert reply.headers == [
            ("Content-Type", "application/json"),
            ("Content-Length", str(len(API_REFUSED))),
            *PROTECTIVE_ELSEWHERE,
        ]
        last = self.named("request_refused")[-1]
        assert (last["route"], last["outcome"], last["user"]) == (route, outcome, user)

    async def assert_cut(self, reader, user=ONE):
        """The reply ends without its last chunk, the SPM sees it, and the slot is free."""
        data = b""
        with contextlib.suppress(ConnectionError):
            async with asyncio.timeout(5):
                data = await reader.read()
        assert b"0\r\n\r\n" not in data
        await until(lambda: self.spm[user].open == 0 and not self.keys._chatting)
        assert len(self.front.open_replies) == 0


def run(folder, scenario, **options):
    async def main():
        async with Stack(folder, **options) as stack:
            await scenario(stack)

    asyncio.run(main())


@dataclass
class Store:
    it: KeyStore
    path: Path
    wall: Clock
    lines: list

    @property
    def events(self):
        return [json.loads(line) for line in self.lines]

    @property
    def names(self):
        return [event["event"] for event in self.events]

    @property
    def document(self):
        return json.loads(self.path.read_text())


@pytest.fixture
def store(tmp_path):
    path = tmp_path / "keys.json"
    path.write_text('{"version":1,"keys":{}}')
    path.chmod(0o600)
    wall, lines = Clock(WALL), []
    logger = FrontEventLogger(lines.append, wall_clock=wall)
    return Store(KeyStore(path, logger, wall_clock=wall), path, wall, lines)


def bearer(key):
    return [f"Bearer {key}"]


# --- The records ---------------------------------------------------------------------------------


def test_a_key_and_what_is_stored_of_it(store):
    raw, record = store.it.issue(ONE, A)
    assert KEY_RE.fullmatch(raw)
    assert store.document == {
        "version": 1,
        "keys": {
            ONE: {
                "key_id": record.key_id,
                "hash": hashlib.sha256(raw.encode()).hexdigest(),
                "last_four": raw[-4:],
                "created_at": "2026-01-01T00:00:00Z",
                "expires_at": "2026-01-31T00:00:00Z",
                "last_used_day": None,
            }
        },
    }
    assert KEY_ID_RE.fullmatch(record.key_id)
    assert stat.S_IMODE(store.path.stat().st_mode) == 0o600
    assert raw not in store.path.read_text()
    assert [name.name for name in store.path.parent.iterdir()] == ["keys.json"]
    assert store.it.verify_authorization(bearer(raw), WALL) == record
    # What is stored can't be used as a key (GH-C11).
    for text in store.document["keys"][ONE].values():
        assert store.it.verify_authorization([f"Bearer {text}"], WALL) is None
        assert store.it.verify_authorization([f"Bearer gst_{str(text)[:43]}"], WALL) is None


def test_every_key_is_new(store, monkeypatch):
    asked = []
    real = os.urandom
    monkeypatch.setattr(
        sessions.secrets, "token_bytes", lambda size: asked.append(size) or real(size)
    )
    raws, ids = set(), set()
    raw, record = store.it.issue(ONE, A)
    for _ in range(20):
        raws.add(raw)
        ids.add(record.key_id)
        raw, record, _old = store.it.replace(ONE, A)
    assert len(raws) == len(ids) == 20
    assert asked.count(32) == 21  # 256 bits for each key; the rest names temporary files


def test_a_key_id_is_never_held_twice(store, monkeypatch):
    chars = iter("a" * 8 + "a" * 8 + "b" * 8)
    monkeypatch.setattr(spm_keys.secrets, "choice", lambda _all: next(chars))
    assert store.it.issue(ONE, A)[1].key_id == "k_aaaaaaaa"
    assert store.it.issue(TWO, A)[1].key_id == "k_bbbbbbbb"


def test_the_life_of_a_key(store):
    first, issued = store.it.issue(ONE, A)
    store.wall.now += 10 * DAY
    renewed = store.it.renew(ONE, A)
    assert (renewed.key_id, renewed.hash) == (issued.key_id, issued.hash)
    assert renewed.created_at == issued.created_at
    assert renewed.expires_at == format_utc(WALL + 40 * DAY)
    assert store.it.verify_authorization(bearer(first)) == renewed

    second, replaced, old = store.it.replace(ONE, B)
    assert old == issued.key_id != replaced.key_id
    assert store.it.verify_authorization(bearer(first)) is None
    assert store.it.verify_authorization(bearer(second)) == replaced

    assert store.it.revoke(ONE, A) == replaced.key_id
    assert store.document["keys"] == {}
    assert store.it.state(ONE) == ("none", None)
    assert store.it.verify_authorization(bearer(second)) is None
    third, again = store.it.issue(ONE, A)
    assert store.it.verify_authorization(bearer(third)) == again

    def event(name, source, key_id, days=10):
        time = format_utc(WALL + days * DAY)
        return {"time": time, "event": name, "user": ONE, "source": source, "key_id": key_id}

    assert store.events == [
        event("key_issued", A, issued.key_id, 0),
        event("key_renewed", A, issued.key_id),
        event("key_replaced", B, replaced.key_id),
        event("key_revoked", A, replaced.key_id),
        event("key_issued", A, again.key_id),
    ]


ALLOWED = {
    "none": {"issue"},
    "active": {"renew", "replace", "revoke"},
    "expired": {"issue", "revoke"},
}


@pytest.mark.parametrize("state", ALLOWED)
@pytest.mark.parametrize("action", ["issue", "renew", "replace", "revoke"])
def test_which_state_allows_what(store, state, action):
    if state != "none":
        store.it.issue(ONE, A)
    if state == "expired":
        store.wall.now += 30 * DAY
    assert store.it.state(ONE)[0] == state
    before = store.path.read_bytes()
    if action in ALLOWED[state]:
        store.it.require(ONE, action)
        getattr(store.it, action)(ONE, A)
        return
    with pytest.raises(KeyConflictError):
        store.it.require(ONE, action)
    with pytest.raises(KeyConflictError):
        getattr(store.it, action)(ONE, A)
    assert store.path.read_bytes() == before


def test_a_key_lasts_exactly_30_days_and_its_end_is_told_once(store):
    raw, record = store.it.issue(ONE, A)
    store.wall.now += 30 * DAY - 1
    assert store.it.verify_authorization(bearer(raw)) == record
    assert store.it.sweep() == {record.key_id}
    assert "key_expired" not in store.names
    store.wall.now += 1
    assert store.it.verify_authorization(bearer(raw)) is None
    assert store.it.verify_authorization(bearer(raw)) is None
    assert store.it.sweep() == store.it.sweep() == frozenset()
    assert store.events[1:] == [
        {
            "time": format_utc(WALL + 30 * DAY),
            "event": "key_expired",
            "user": ONE,
            "key_id": record.key_id,
        }
    ]
    store.it.issue(ONE, A)  # allowed now
    assert store.names == ["key_issued", "key_expired", "key_issued"]


def test_an_end_that_nobody_saw_is_told_before_the_next_key(store):
    store.it.issue(ONE, A)
    store.wall.now += 31 * DAY
    store.it.issue(ONE, A)
    assert store.names == ["key_issued", "key_expired", "key_issued"]


def test_the_day_of_the_last_use(store, monkeypatch):
    _raw, record = store.it.issue(ONE, A)
    saves = []
    real = spm_keys.replace_file
    monkeypatch.setattr(
        spm_keys, "replace_file", lambda *args, **more: saves.append(1) or real(*args, **more)
    )
    store.it.record_use(record)
    store.wall.now += DAY - 1
    store.it.record_use(record)
    assert store.document["keys"][ONE]["last_used_day"] == "2026-01-01"
    assert len(saves) == 1  # once a day
    store.wall.now += 1
    store.it.record_use(record)
    assert store.document["keys"][ONE]["last_used_day"] == "2026-01-02"
    assert store.it.renew(ONE, A).last_used_day == "2026-01-02"
    _raw, new, _old = store.it.replace(ONE, A)
    store.it.record_use(record)  # the old key leaves no mark on the new one
    assert store.it.state(ONE)[1] == new
    assert new.last_used_day is None


MALFORMED = {
    "none": lambda _key: [],
    "twice": lambda key: [f"Bearer {key}"] * 2,
    "bare": lambda key: [key],
    "lower_case_scheme": lambda key: [f"bearer {key}"],
    "other_scheme": lambda key: [f"Basic {key}"],
    "two_spaces": lambda key: [f"Bearer  {key}"],
    "tab": lambda key: [f"Bearer\t{key}"],
    "newline_after": lambda key: [f"Bearer {key}\n"],
    "space_after": lambda key: [f"Bearer {key} "],
    "short": lambda key: [f"Bearer {key[:-1]}"],
    "long": lambda key: [f"Bearer {key}A"],
    "other_prefix": lambda key: [f"Bearer GST_{key[4:]}"],
    "two_keys": lambda key: [f"Bearer {key}, Bearer {key}"],
    "not_ascii": lambda key: [f"Bearer {key[:-1]}\xe9"],
    "empty": lambda _key: [""],
    "unknown": lambda _key: ["Bearer gst_" + "B" * 42 + "A"],
}


@pytest.mark.parametrize("how", [*MALFORMED, "first", "last", "expired"])
def test_the_same_work_for_every_header(store, monkeypatch, how):
    """GH-R17: one hash of 47 characters, and every record compared and looked at for its end."""
    users = [f"u_{number:08d}" for number in range(5)]
    keys = [store.it.issue(user, A)[0] for user in users]
    if how == "expired":
        store.wall.now += 30 * DAY
    hashed, compared, looked = [], [], []
    real_hash, real_compare = hashlib.sha256, spm_keys.hmac.compare_digest
    real_live = spm_keys.KeyRecord.is_live

    class Hashlib:
        @staticmethod
        def sha256(data):
            hashed.append(len(data))
            return real_hash(data)

    class Hmac:
        @staticmethod
        def compare_digest(stored, presented):
            compared.append(stored)
            return real_compare(stored, presented)

    monkeypatch.setattr(spm_keys, "hashlib", Hashlib)
    monkeypatch.setattr(spm_keys, "hmac", Hmac)
    monkeypatch.setattr(
        spm_keys.KeyRecord,
        "is_live",
        lambda self, now: looked.append(self.user_id) or real_live(self, now),
    )
    good = {"first": keys[0], "last": keys[-1], "expired": keys[2]}
    header = bearer(good[how]) if how in good else MALFORMED[how](keys[2])
    found = store.it.verify_authorization(header, store.wall())
    assert (found is not None) == (how in ("first", "last"))
    assert hashed == [47]
    assert len(compared) == len(set(compared)) == 5
    assert looked[:5] == users


def test_the_slot(store):
    with store.it.chat_slot("k_aaaaaaaa"):
        with pytest.raises(KeyInUseError), store.it.chat_slot("k_aaaaaaaa"):
            pass
        with store.it.chat_slot("k_bbbbbbbb"):  # another key has its own
            pass
        with pytest.raises(KeyInUseError), store.it.chat_slot("k_aaaaaaaa"):
            pass  # a refusal didn't free it
    with pytest.raises(RuntimeError), store.it.chat_slot("k_aaaaaaaa"):
        raise RuntimeError
    with store.it.chat_slot("k_aaaaaaaa"):
        pass


GOOD = {
    "key_id": "k_aaaaaaaa",
    "hash": "0" * 64,
    "last_four": "AAAA",
    "created_at": "2026-01-01T00:00:00Z",
    "expires_at": "2026-01-31T00:00:00Z",
    "last_used_day": None,
}


@pytest.mark.parametrize(
    "document",
    [
        [],
        {},
        {"version": 2, "keys": {}},
        {"version": True, "keys": {}},
        {"version": 1, "keys": []},
        {"version": 1, "keys": {}, "more": 1},
        {"version": 1, "keys": {"someone": GOOD}},
        {"version": 1, "keys": {ONE: []}},
        {"version": 1, "keys": {ONE: {**GOOD, "more": 1}}},
        {"version": 1, "keys": {ONE: {**GOOD, "user_id": ONE}}},
        {"version": 1, "keys": {ONE: GOOD, TWO: {**GOOD, "hash": "1" * 64}}},
        {"version": 1, "keys": {ONE: GOOD, TWO: {**GOOD, "key_id": "k_bbbbbbbb"}}},
        *(
            {"version": 1, "keys": {ONE: {**GOOD, name: value}}}
            for name, value in [
                ("key_id", "k_aaaaaaaa\n"),
                ("key_id", None),
                ("hash", "0" * 63),
                ("hash", "A" * 64),
                ("last_four", "AAA"),
                ("created_at", "2026-01-01"),
                ("expires_at", "2026-01-01T00:00:00Z"),
                ("expires_at", 5),
                ("expires_at", "2026-02-30T00:00:00Z"),
                ("last_used_day", "2026-02-30"),
                ("last_used_day", "2026-1-1"),
                ("last_used_day", ""),
            ]
        ),
    ],
)
def test_one_fault_spoils_the_file(store, document):
    store.path.write_text(json.dumps({"version": 1, "keys": {ONE: GOOD}}))
    store.it.check()
    store.path.write_text(json.dumps(document))
    for call in (store.it.check, store.it.sweep, lambda: store.it.verify_authorization([])):
        with pytest.raises(KeyRecordsError):
            call()


def test_a_file_that_others_can_write_or_that_repeats_a_name(store):
    store.path.chmod(0o620)
    with pytest.raises(KeyRecordsError):
        store.it.check()
    store.path.chmod(0o600)
    store.path.write_text('{"version":1,"keys":{},"keys":{}}')
    with pytest.raises(KeyRecordsError):
        store.it.check()


def test_a_save_that_fails_changes_nothing(store, monkeypatch):
    raw, record = store.it.issue(ONE, A)
    before = store.path.read_bytes()

    def broken(_source, _target):
        raise OSError("disk")

    monkeypatch.setattr(passkeys.os, "replace", broken)
    for change in (store.it.renew, store.it.replace, store.it.revoke):
        with pytest.raises(KeyRecordsError):
            change(ONE, A)
    with pytest.raises(KeyRecordsError):
        store.it.issue(TWO, A)
    assert store.path.read_bytes() == before
    assert [item.name for item in store.path.parent.iterdir()] == ["keys.json"]
    assert store.names == ["key_issued"]
    assert store.it.verify_authorization(bearer(raw)) == record


def test_a_missing_file_is_never_made(store):
    store.path.unlink()
    for call in (
        store.it.check,
        store.it.sweep,
        lambda: store.it.issue(ONE, A),
        lambda: store.it.verify_authorization([]),
    ):
        with pytest.raises(KeyRecordsError):
            call()
    assert not store.path.exists()


def test_records_and_errors_do_not_show_secrets(store):
    raw, record = store.it.issue(ONE, A)
    assert record.hash not in repr(record)
    assert raw[-4:] not in repr(record)
    store.path.write_text(raw)
    with pytest.raises(KeyRecordsError) as caught:
        store.it.check()
    assert raw not in repr(caught.value)
    assert caught.value.__suppress_context__


def test_two_people_never_share_an_spm():
    address = ("127.0.0.1", 9)
    rest = {
        "home_origin": HOME,
        "confirm_origin": CONFIRM,
        "proxied_origin": STORIES,
        "proxied_service": "stories",
        "allowlist": ProxiedAllowlist([]),
    }
    with pytest.raises(ValueError, match="share"):
        FrontConfig(user_upstreams={}, spm_upstreams={ONE: address, TWO: address}, **rest)
    with pytest.raises(ValueError, match="share"):
        FrontConfig(user_upstreams={TWO: address}, spm_upstreams={ONE: address}, **rest)


# --- GH-C11: the whole life of a key, through the pages ------------------------------------------


def test_issue_renew_replace_revoke_and_issue_again(tmp_path):
    async def scenario(stack):
        passkey = await stack.enrolled()
        login = stack.login()
        cookies = {"session": login.cookie}

        async def stories():
            assert (await stack.get("/", port="proxied", cookies=cookies)).body == b"stories"

        nothing = {"state": "none", "last_four": None, "expires": None, "last_used_day": None}
        assert await stack.key_state(login) == nothing

        issued = await stack.confirmed("issue", login, passkey)
        assert list(issued) == ["state", "last_four", "expires", "key"]
        first = issued["key"]
        assert KEY_RE.fullmatch(first)
        assert issued["last_four"] == first[-4:]
        assert (await stack.chat(first)).json == {"spm": ONE}
        assert await stack.key_state(login) == {
            "state": "active",
            "last_four": first[-4:],
            "expires": "2026-01-31T00:00:00Z",
            "last_used_day": "2026-01-01",
        }
        await stories()

        stack.wall.now += DAY
        async with stack.open_chat(first) as (reader, _writer):
            renewed = await stack.confirmed("renew", login, passkey)
            assert renewed == {
                "state": "active",
                "last_four": first[-4:],
                "expires": "2026-02-01T00:00:00Z",
            }
            stack.spm[ONE].more.put_nowait(b"")  # the open reply went on to its end
            assert (await reader.read()).endswith(b"0\r\n\r\n")
        await until(lambda: not stack.keys._chatting)
        assert (await stack.chat(first)).status == 200
        await stories()

        async with stack.open_chat(first) as (reader, _writer):
            second = (await stack.confirmed("replace", login, passkey))["key"]
            await stack.assert_cut(reader)
        assert second != first
        stack.assert_api_refused(await stack.chat(first), "bad_key")
        assert (await stack.chat(second)).status == 200
        await stories()

        async with stack.open_chat(second) as (reader, _writer):
            assert (await stack.view("/key?action=revoke", login)).status == 200
            reply = await stack.act("revoke", {}, login)  # no passkey
            assert (reply.status, reply.json) == (200, {"state": "none"})
            await stack.assert_cut(reader)
        stack.assert_api_refused(await stack.chat(second), "bad_key")
        assert await stack.key_state(login) == nothing
        await stories()

        third = (await stack.confirmed("issue", login, passkey))["key"]
        assert (await stack.chat(third)).status == 200
        await stories()
        assert [event["event"] for event in stack.events if event["event"].startswith("key_")] == [
            "key_issued", "key_renewed", "key_replaced", "key_revoked", "key_issued",
        ]  # fmt: skip
        assert stack.named("session_ended") == []

    run(tmp_path, scenario)


def test_every_wrong_key_gets_the_same_answer(tmp_path):
    async def scenario(stack):
        key, record = stack.new_key()
        gone, _ = stack.new_key(TWO)
        stack.keys.revoke(TWO, A)
        replies = []
        for how, make in MALFORMED.items():
            if how in ("tab", "newline_after", "space_after"):
                continue  # not a header line, or one that the framing trims
            extra = [("Authorization", value) for value in make(key)]
            replies.append(await stack.chat(None, *extra))
            stack.assert_api_refused(replies[-1], "bad_key")
        for extra in (
            ("X-Api-Key", key),
            ("Proxy-Authorization", f"Bearer {key}"),
            ("Cookie", f"key={key}"),
            ("X-Authorization", f"Bearer {key}"),
        ):
            replies.append(await stack.chat(None, extra))
            stack.assert_api_refused(replies[-1], "bad_key")
        replies.append(await stack.chat(gone))
        stack.assert_api_refused(replies[-1], "bad_key")
        for query in (f"?key={key}", f"?api_key={key}", "?", "?a=1"):
            for with_key in (None, key):
                replies.append(await stack.models(with_key, target=MODELS + query))
                stack.assert_api_refused(replies[-1], "wrong_route", route="none")
        stack.wall.now += 30 * DAY
        replies.append(await stack.chat(key))
        stack.assert_api_refused(replies[-1], "bad_key")
        assert {(reply.status, reply.body, str(reply.headers)) for reply in replies} == {
            (404, API_REFUSED, str(replies[0].headers))
        }
        assert stack.spm[ONE].seen == stack.spm[TWO].seen == []
        assert [event["key_id"] for event in stack.named("key_expired")] == [record.key_id]

    run(tmp_path, scenario)


@pytest.mark.parametrize(
    ("method", "target"),
    [
        ("GET", CHAT), ("POST", MODELS), ("HEAD", MODELS), ("OPTIONS", CHAT), ("GET", "/"),
        ("GET", "/v1/models/"), ("GET", "/v1//models"), ("GET", "/V1/models"),
        ("GET", "/v1/%6dodels"), ("GET", "/v1/../v1/models"), ("GET", "/v1/completions"),
        ("GET", "/internal/health"), ("GET", "/api/key"),
        ("GET", "http://x/v1/models"),
    ],
)  # fmt: skip
def test_only_two_routes_on_the_api_port(tmp_path, method, target):
    async def scenario(stack):
        key, _ = stack.new_key()
        headers = [("Host", API_HOST), ("Authorization", f"Bearer {key}")]
        reply = await stack.send("api", raw_request(method, target, headers))
        stack.assert_api_refused(reply, "wrong_route", route="none")
        assert stack.spm[ONE].seen == []

    run(tmp_path, scenario)


def test_framing_on_the_api_port(tmp_path):
    async def scenario(stack):
        key, _ = stack.new_key()
        extras = [("Transfer-Encoding", "chunked"), ("Host", API_HOST), ("Content-Length", "1")]
        for extra in extras:
            stack.assert_api_refused(await stack.chat(key, extra), "bad_framing", route="none")
        limit = 32 * 1024 * 1024
        head = [("Host", API_HOST), ("Authorization", f"Bearer {key}")]
        over = [*head, ("Content-Length", str(limit + 1))]
        reply = await stack.send("api", raw_request("POST", CHAT, over))
        stack.assert_api_refused(reply, "bad_framing", route="none")
        body = b"x" * (3 * 1024 * 1024)
        reply = await stack.send("api", stack.chat_request(key, body=body))
        assert reply.status == 200
        assert stack.spm[ONE].seen[-1][2] == body

    run(tmp_path, scenario)


@pytest.mark.parametrize("mode", ["stream", "silent"])
def test_one_chat_in_progress(tmp_path, mode):
    async def scenario(stack):
        key, _ = stack.new_key()
        other, _ = stack.new_key(TWO)
        async with stack.open_chat(key, mode=mode):
            for _ in range(2):
                reply = await stack.chat(key)
                assert (reply.status, reply.body) == (429, API_BUSY)
                assert reply.headers[2:] == PROTECTIVE_ELSEWHERE
            assert (await stack.models(key)).json == {"spm": ONE}
            assert (await stack.chat(other)).json == {"spm": TWO}
            assert len(stack.spm[ONE].seen) == 2  # the open chat and the list of models
            assert stack.named("request_refused") == []  # `busy` doesn't count
        await until(lambda: stack.spm[ONE].open == 0 and not stack.keys._chatting)
        assert (await stack.chat(key)).status == 200

    run(tmp_path, scenario)


def test_models_neither_take_nor_wait_for_the_slot(tmp_path):
    async def scenario(stack):
        key, _ = stack.new_key()
        with stack.keys.chat_slot(stack.keys.state(ONE)[1].key_id):
            replies = await asyncio.gather(*(stack.models(key) for _ in range(5)))
            assert {reply.status for reply in replies} == {200}
            assert (await stack.chat(key)).status == 429
        assert (await stack.chat(key)).status == 200

    run(tmp_path, scenario)


@pytest.mark.parametrize("mode", ["stream", "silent"])
@pytest.mark.parametrize("how", ["close", "abort"])
def test_the_slot_is_free_when_the_client_leaves(tmp_path, mode, how):
    """Nothing more is sent to the client in either case, so only its leaving can end this."""

    async def scenario(stack):
        key, _ = stack.new_key()
        async with stack.open_chat(key, mode=mode) as (_reader, writer):
            assert (await stack.chat(key)).status == 429
            if how == "close":
                writer.close()
            else:
                writer.transport.abort()
            await until(lambda: stack.spm[ONE].open == 0 and not stack.keys._chatting, 1.0)
            assert (await stack.chat(key)).status == 200
        assert len(stack.front.open_replies) == 0

    run(tmp_path, scenario)


def server_and_client_tls(folder):
    """A certificate for this test only."""
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, RP)])
    start = datetime.datetime.now(datetime.UTC) - datetime.timedelta(days=1)
    certificate = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(1)
        .not_valid_before(start)
        .not_valid_after(start + datetime.timedelta(days=2))
        .add_extension(x509.SubjectAlternativeName([x509.DNSName(RP)]), critical=False)
        .sign(key, hashes.SHA256())
    )
    path = folder / "tls.pem"
    plain = key.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption())
    path.write_bytes(plain + certificate.public_bytes(Encoding.PEM))
    server = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
    server.load_cert_chain(path)
    return server, ssl.create_default_context(cafile=path)


@pytest.mark.parametrize("how", ["close", "abort"])
def test_the_client_leaves_over_tls(tmp_path, how):
    server_tls, client_tls = server_and_client_tls(tmp_path)

    async def scenario(stack):
        key, _ = stack.new_key()
        port = await stack.front.listen("api", ADDR_A, 0, tls=server_tls)
        spm = stack.spm[ONE]
        spm.mode = "silent"
        _reader, writer = await asyncio.open_connection(
            ADDR_A, port, ssl=client_tls, server_hostname=RP
        )
        writer.write(stack.chat_request(key))
        await until(lambda: spm.seen)
        assert (await stack.chat(key)).status == 429
        if how == "close":
            writer.close()
        else:
            writer.transport.abort()
        await until(lambda: spm.open == 0 and not stack.keys._chatting, 1.0)

    run(tmp_path, scenario)


def test_the_slot_is_free_after_a_failure(tmp_path):
    async def scenario(stack):
        key, _ = stack.new_key()
        await stack.spm[ONE].stop()
        for _ in range(2):
            reply = await stack.chat(key)
            assert (reply.status, reply.body) == (503, API_UNAVAILABLE)

    run(tmp_path, scenario)


def test_an_open_reply_ends_with_its_key(tmp_path):
    async def scenario(stack):
        key, record = stack.new_key()
        async with stack.open_chat(key) as (reader, _writer):
            stack.wall.now += 30 * DAY - 1
            stack.front.sweep()
            assert len(stack.front.open_replies) == 1
            stack.wall.now += 1
            stack.front.sweep()
            await stack.assert_cut(reader)
        stack.front.sweep()
        assert [event["key_id"] for event in stack.named("key_expired")] == [record.key_id]

    run(tmp_path, scenario)


@pytest.mark.parametrize("services", [None, ["stories"]], ids=["unlisted", "no_service"])
@pytest.mark.parametrize("by", ["sweep", "request"])
def test_an_open_reply_ends_with_the_persons_access(tmp_path, services, by):
    async def scenario(stack):
        key, _ = stack.new_key()
        other, _ = stack.new_key(TWO)
        async with (
            stack.open_chat(key) as (reader, _writer),
            stack.open_chat(other, TWO) as (_other_reader, _other_writer),
        ):
            stack.whitelist = whitelist_with({ONE: services})
            if by == "sweep":
                stack.front.sweep()
            else:
                await stack.models(other)
            with contextlib.suppress(ConnectionError):
                async with asyncio.timeout(5):
                    assert await reader.read() == b""
            await until(lambda: stack.spm[ONE].open == 0)
            assert len(stack.front.open_replies) == 1  # nobody else's
        outcome = "not_listed" if services is None else "no_service"
        stack.assert_api_refused(await stack.chat(key), outcome, ONE)

    run(tmp_path, scenario)


def test_the_first_use_from_each_device(tmp_path):
    async def scenario(stack):
        key, record = stack.new_key()
        for address in (ADDR_A, ADDR_A, ADDR_B, ADDR_B):
            assert (await stack.models(key, address=address)).status == 200
        assert [(event["source"], event["key_id"]) for event in stack.named("key_new_device")] == [
            (A, record.key_id),
            (B, record.key_id),
        ]
        assert stack.keys.state(ONE)[1].last_used_day == "2026-01-01"

    run(tmp_path, scenario)


# --- The pages -----------------------------------------------------------------------------------


@pytest.mark.parametrize("action", ["issue", "renew", "replace", "revoke"])
def test_a_key_page(tmp_path, action):
    async def scenario(stack):
        if action != "issue":
            stack.new_key()
        login = stack.login()
        before = stack.key_file.read_bytes()
        page = await stack.view(f"/key?action={action}", login, mode="navigate")
        text = page.body.decode()
        assert page.status == 200
        assert page.all("Content-Type") == ["text/html; charset=utf-8"]
        assert page.headers[2:] == PROTECTIVE
        assert f'<meta name="gatehouse_csrf" content="{login.csrf}">' in text
        assert f'data-action="{action}"' in text
        assert ("Chats are logged and may be read" in text) == (action == "issue")
        assert ("may be wiped" in text) == ("alpha" in text) == (action == "issue")
        assert f'href="{HOME}/"' in text
        # Nothing that the policy would block.
        assert re.findall(r"<script[^>]*>[^<]*", text) == ['<script src="/static/key.js" defer>']
        assert not re.search(r"<style|<form|\sstyle=|\son[a-z]+=|javascript:", text)
        for link in re.findall(r'(?:src|href)="(/[^"]*)"', text):
            assert (await stack.view(link, login)).status == 200
        script = await stack.view("/static/key.js", login)
        assert script.all("Content-Type") == ["text/javascript; charset=utf-8"]
        used = set(re.findall(r'byId\("([^"]+)"\)', script.body.decode()))
        assert used <= set(re.findall(r'\sid="([^"]+)"', text))
        assert stack.key_file.read_bytes() == before  # opening it changed nothing

    run(tmp_path, scenario)


@pytest.mark.parametrize(
    ("method", "target"),
    [
        ("GET", "/key"), ("GET", "/key?"), ("GET", "/key?action="), ("GET", "/key?action=other"),
        ("GET", "/key?action=issue&"), ("GET", "/key?action=issue&action=issue"),
        ("GET", "/key?x=1&action=issue"), ("GET", "/key?action=%69ssue"),
        ("GET", "/key?Action=issue"), ("GET", "/key?action=issue?"), ("GET", "/key/?action=issue"),
        ("POST", "/key?action=issue"), ("GET", "/key/begin"), ("GET", "/key/revoke"),
        ("POST", "/key/begin?"), ("POST", "/key/revoke?x"),
    ],
)  # fmt: skip
def test_wrong_routes(tmp_path, method, target):
    async def scenario(stack):
        reply = await stack.view(target, stack.login(), method=method)
        stack.assert_refused(reply, "wrong_route", "none")

    run(tmp_path, scenario)


def test_a_page_for_another_state(tmp_path):
    async def scenario(stack):
        login = stack.login()
        for action in ("renew", "replace", "revoke"):
            reply = await stack.view(f"/key?action={action}", login)
            assert (reply.status, reply.body) == (409, b'{"error":"conflict"}')
        reply = await stack.view("/key?action=renew", login, mode="navigate")
        assert reply.status == 409
        assert reply.all("Content-Type") == ["text/html; charset=utf-8"]
        assert b"<p>Your key has changed. Go back to the home page.</p>" in reply.body
        stack.new_key()
        assert (await stack.view("/key?action=issue", login)).status == 409
        stack.wall.now += 30 * DAY
        assert (await stack.key_state(login))["state"] == "expired"
        assert (await stack.view("/key?action=issue", login)).status == 200
        assert (await stack.view("/key?action=revoke", login)).status == 200
        assert (await stack.view("/key?action=renew", login)).status == 409
        assert stack.named("request_refused") == []  # `conflict` doesn't count

    run(tmp_path, scenario)


def test_who_may_use_the_key_routes(tmp_path):
    async def scenario(stack):
        login = stack.login()
        nobody = Login("A" * 43, login.csrf)
        elsewhere = Login(login.cookie, login.csrf, ADDR_B)

        async def all_refused(who, outcome):
            for ask, route in [
                (stack.view("/api/key", who, port="home"), "api_key"),
                (stack.view("/key?action=issue", who), "key_page"),
                (stack.act("begin", {"action": "issue"}, who), "key_begin"),
                (stack.act("finish", {}, who), "key_finish"),
                # Who it is comes before the checks on a POST.
                (stack.act("revoke", {}, who, origin=HOME), "key_revoke"),
            ]:
                stack.assert_refused(await ask, outcome, route)

        await all_refused(nobody, "no_session")
        await all_refused(elsewhere, "session_other_device")
        stack.whitelist = whitelist_with({ONE: ["stories"]})
        await all_refused(login, "no_service")
        assert not has_keyed_service(stack.whitelist, ONE)
        stack.whitelist = whitelist_with({ONE: None})
        reply = await stack.act("revoke", {}, login)
        stack.assert_refused(reply, "not_listed", "key_revoke")

    run(tmp_path, scenario)


@pytest.mark.parametrize("step", ["begin", "finish", "revoke"])
def test_origin_then_token_then_body(tmp_path, step):
    async def scenario(stack):
        login = stack.login()
        before = stack.key_file.read_bytes()
        for changes, outcome in [
            ({"origin": HOME, "csrf": "x"}, "wrong_origin"),
            ({"origin": None}, "wrong_origin"),
            ({"origin": "null"}, "wrong_origin"),
            ({"origin": STORIES}, "wrong_origin"),
            ({"csrf": None}, "wrong_token"),
            ({"csrf": sessions.new_token(), "type": "text/plain"}, "wrong_token"),
            ({"type": "text/plain"}, "bad_body"),
            ({}, "bad_body"),
        ]:
            reply = await stack.act(step, {"other": 1}, login, **changes)
            stack.assert_refused(reply, outcome, f"key_{step}")
        assert stack.key_file.read_bytes() == before

    run(tmp_path, scenario)


@pytest.mark.parametrize("action", ["revoke", "signin", "register", "", None, 1, [], {}])
def test_begin_takes_three_actions(tmp_path, action):
    async def scenario(stack):
        stack.new_key()
        reply = await stack.act("begin", {"action": action}, stack.login())
        stack.assert_refused(reply, "bad_body", "key_begin")

    run(tmp_path, scenario)


def test_20_begins_and_the_limit_comes_before_the_state(tmp_path):
    async def scenario(stack):
        login = stack.login()
        for _ in range(20):
            await stack.begin_key("issue", login)
        for action in ("issue", "renew"):  # `renew` would be a conflict
            reply = await stack.act("begin", {"action": action}, login)
            assert (reply.status, reply.body) == (429, b'{"error":"try_later"}')
        assert stack.named("begins_limited")[0] == {
            "time": format_utc(WALL),
            "event": "begins_limited",
            "user": ONE,
            "source": A,
            "route": "key_begin",
        }
        await stack.begin_key("issue", stack.login())  # another session has its own 20

    run(tmp_path, scenario)


def test_a_finish_needs_the_passkey_and_works_once(tmp_path):
    async def scenario(stack):
        passkey = await stack.enrolled()
        login = stack.login()

        def assert_failed(reply, outcome):
            stack.assert_start_again(reply, outcome, "key_finish")

        begun = await stack.begin_key("issue", login)
        assert_failed(await stack.finish_key(login, begun, passkey, flags=1), "passkey_invalid")
        assert_failed(await stack.finish_key(login, begun, passkey), "challenge_invalid")
        begun = await stack.begin_key("issue", login)
        assert_failed(await stack.finish_key(login, begun, Passkey()), "passkey_invalid")
        # Its body is no good, and the challenge is used up all the same.
        begun = await stack.begin_key("issue", login)
        stack.assert_refused(await stack.act("finish", {}, login), "bad_body", "key_finish")
        assert_failed(await stack.finish_key(login, begun, passkey), "challenge_invalid")
        # Of another session of the same person.
        begun = await stack.begin_key("issue", login)
        assert_failed(await stack.finish_key(stack.login(), begun, passkey), "challenge_invalid")
        await stack.advance(120)
        assert_failed(await stack.finish_key(login, begun, passkey), "challenge_invalid")
        # Made for signing in.
        ticket = await stack.google()
        begun = await stack.begin("signin", ticket)
        assert_failed(await stack.finish_key(login, begun, passkey), "challenge_invalid")
        assert json.loads(stack.key_file.read_text())["keys"] == {}
        assert stack.named("key_issued") == []

    run(tmp_path, scenario)


@pytest.mark.parametrize("action", ["issue", "renew", "replace"])
def test_the_key_changed_since_the_begin(tmp_path, action):
    async def scenario(stack):
        passkey = await stack.enrolled()
        login = stack.login()
        if action != "issue":
            stack.new_key()
        begun = await stack.begin_key(action, login)
        if action == "issue":
            stack.new_key()
        else:
            stack.keys.revoke(ONE, A)
        before = stack.key_file.read_bytes()
        reply = await stack.finish_key(login, begun, passkey)
        assert (reply.status, reply.body) == (409, b'{"error":"conflict"}')
        assert stack.key_file.read_bytes() == before

    run(tmp_path, scenario)


def test_what_is_done_is_what_was_begun(tmp_path):
    """The page can ask for one action only, so a finish can't be turned into another."""

    async def scenario(stack):
        passkey = await stack.enrolled()
        login = stack.login()
        key, record = stack.new_key()
        reply = await stack.finish_key(login, await stack.begin_key("renew", login), passkey)
        assert "key" not in reply.json
        assert (await stack.models(key)).status == 200
        assert stack.keys.state(ONE)[1].key_id == record.key_id

    run(tmp_path, scenario)


def test_a_key_that_cannot_be_saved(tmp_path, monkeypatch):
    async def scenario(stack):
        passkey = await stack.enrolled()
        login = stack.login()
        key, _ = stack.new_key()
        begun = await stack.begin_key("replace", login)
        real = os.replace

        def broken(source, target):
            if Path(target) == stack.key_file:
                raise OSError("disk")
            real(source, target)

        with monkeypatch.context() as patch:
            patch.setattr(os, "replace", broken)
            reply = await stack.finish_key(login, begun, passkey)
            assert (reply.status, reply.body) == (503, b'{"error":"unavailable"}')
        assert stack.named("key_replaced") == []
        assert (await stack.models(key)).status == 200

    run(tmp_path, scenario)


# --- The key parts of GH-C8, C10, C14 and C15 ----------------------------------------------------


def test_no_request_reaches_another_persons_spm(tmp_path):
    async def scenario(stack):
        stack.new_key()
        key, _ = stack.new_key(TWO)
        login = stack.login()
        for name in ("X-SPM-User", "x-spm-user", "X_SPM_User", "X-Spm_User"):
            reply = await stack.chat(
                key,
                (name, ONE),
                (name, ONE),
                ("X-SPM-Chat-ID", "chat-of-one"),
                ("Cookie", f"__Host-gh_session={login.cookie}; user={ONE}"),
                ("Cookie", "other=1"),
                ("Gatehouse-Context", "x"),
                ("Gatehouse_Verified", ONE),
                ("X-Forwarded-For", ADDR_B),
                ("X-Real-IP", ADDR_B),
                ("Forwarded", "for=1"),
                ("Connection", "X-SPM-User, close"),
                ("Keep-Alive", "5"),
                ("TE", "trailers"),
                ("Upgrade", "x"),
                ("Proxy-Authorization", "x"),
                ("Origin", "https://evil.example"),  # ignored: only the key counts
            )
            assert (reply.status, reply.json) == (200, {"spm": TWO})
            assert reply.all("Set-Cookie") == reply.all("Gatehouse-Verified") == []
            assert (reply.all("X-Kept"), reply.all("Connection")) == (["1"], ["close"])
        assert stack.spm[ONE].seen == []
        for line, headers, body in stack.spm[TWO].seen:
            assert (line, body) == (f"POST {CHAT} HTTP/1.1", QUESTION)
            assert headers == [
                ("Host", API_HOST),
                ("X-SPM-Chat-ID", "chat-of-one"),
                ("Origin", "https://evil.example"),
                ("Content-Type", "application/json"),
                ("Content-Length", str(len(QUESTION))),
                ("X-SPM-User", TWO),
                ("Connection", "close"),
            ]
        assert (await stack.models(key, ("X-SPM-User", ONE))).json == {"spm": TWO}
        assert stack.spm[TWO].last("X-SPM-User") == [TWO]

    run(tmp_path, scenario)


@pytest.mark.parametrize("how", ["missing", "damaged", "large", "symlink"])
def test_without_key_records_every_port_closes(tmp_path, how):
    async def scenario(stack):
        key, _ = stack.new_key()
        login = stack.login()
        good = stack.key_file.read_bytes()
        async with stack.open_chat(key) as (reader, _writer):
            spoil(stack.key_file, how)
            stack.front.sweep()
            await stack.assert_cut(reader)
        reply = await stack.chat(key)
        assert (reply.status, reply.body) == (503, API_UNAVAILABLE)
        for port, target in (
            ("home", "/api/key"), ("home", "/"), ("confirm", "/key?action=renew"),
            ("confirm", "/signin"), ("proxied", "/"),
        ):  # fmt: skip
            reply = await stack.view(target, login, port=port)
            assert (reply.status, reply.body) == (503, b'{"error":"unavailable"}')
        assert [event["outcome"] for event in stack.named("records_unavailable")] == ["keys"]
        assert how != "missing" or not stack.key_file.exists()  # `front` never makes a new one
        stack.key_file.unlink(missing_ok=True)
        stack.key_file.write_bytes(good)
        stack.key_file.chmod(0o600)
        assert (await stack.chat(key)).status == 200  # repaired, without a restart

    run(tmp_path, scenario)


@pytest.mark.parametrize("what", ["home", "whitelist", "source.key", "known.json", "approved.json"])
def test_the_api_port_closes_with_everything_else(tmp_path, what):
    async def scenario(stack):
        key, _ = stack.new_key()
        assert (await stack.models(key)).status == 200
        if what == "home":
            stack.clock.now += 10
        elif what == "whitelist":
            stack.whitelist = None
        else:
            (stack.folder / what).unlink()
        reply = await stack.models(key)
        assert (reply.status, reply.body) == (503, API_UNAVAILABLE)
        assert len(stack.spm[ONE].seen) == 1

    run(tmp_path, scenario)


def test_another_sign_in_provider_and_a_restart_keep_the_key(tmp_path):
    """GH-C14: ids, services and keys don't hang on who checks the sign-in."""
    kept = {}

    async def with_google(stack):
        kept["passkey"] = await stack.enrolled()
        kept["key"], kept["record"] = stack.new_key()

    async def with_another(stack):
        assert (await stack.chat(kept["key"])).json == {"spm": ONE}
        done = await stack.sign_in(kept["passkey"])
        login = Login(done.cookie("__Host-gh_session"), "")
        assert (await stack.key_state(login))["last_four"] == kept["key"][-4:]
        assert stack.keys.state(ONE)[1].key_id == kept["record"].key_id
        assert {event["user"] for event in stack.named("session_started")} == {ONE}

    run(tmp_path, with_google)
    run(tmp_path, with_another, install=False, provider="https://sign-in.example.com/")


def test_guessing_keys_is_slowed_for_that_device_only(tmp_path):
    async def scenario(stack):
        key, _ = stack.new_key()
        own, _ = stack.new_key(TWO)
        for number in range(30):
            guess = f"gst_{number:043d}"
            # A made-up source address changes nothing.
            extra = ("X-Forwarded-For", f"10.0.0.{number}")
            stack.assert_api_refused(await stack.chat(guess, extra, address=ADDR_B), "bad_key")
        assert stack.sleeps.asked == []
        stack.assert_api_refused(await stack.chat(f"gst_{'x' * 43}", address=ADDR_B), "bad_key")
        assert stack.sleeps.asked == [5.0]
        assert [
            {name: event[name] for name in ("source", "count")}
            for event in stack.named("device_limited")
        ] == [{"source": B, "count": 31}]
        async with stack.open_chat(key) as (reader, _writer):
            stack.spm[ONE].more.put_nowait(b"")
            assert (await reader.read()).endswith(b"0\r\n\r\n")
        assert (await stack.chat(own, address=ADDR_B)).status == 200  # a valid key goes on
        assert stack.sleeps.asked == [5.0]

    run(tmp_path, scenario)


# --- The contract's samples ----------------------------------------------------------------------

AAA, BBB = "A" * 43, "B" * 42 + "A"
SAMPLES = [
    sample
    for sample in EXAMPLES["front_routes"]
    if sample["request"]["path"].startswith(("/api/key", "/key", "/v1/"))
]


def test_there_are_23_samples():
    assert len(SAMPLES) == 23


@pytest.mark.parametrize("sample", SAMPLES, ids=lambda sample: sample["name"])
def test_sample(tmp_path, monkeypatch, sample):
    """The sample's own request, byte for byte, gets the sample's own reply. Only a finish that
    gets past the passkey has a real credential in place of the placeholders."""
    route, request, expected = sample["route"], sample["request"], sample["reply"]
    found = re.search(r"Internal code (\w+)", sample["note"])
    code = found[1] if found else None
    port = {"/ap": "home", "/ke": "confirm", "/v1": "api"}[request["path"][:3]]

    async def scenario(stack):
        real = route == "key_finish" and code in (None, "wrong_key_state")
        passkey = await stack.enrolled() if real else None
        # The values of the samples: session, its request token, then the key.
        monkeypatch.setattr(sessions, "new_token", iter([AAA, BBB]).__next__)
        monkeypatch.setattr(passkeys, "new_token", itertools.cycle([AAA, BBB]).__next__)
        monkeypatch.setattr(spm_keys, "new_token", lambda: AAA)
        login = stack.login()
        body, headers, address = request["body"].encode(), request["headers"], ADDR_A

        if real:
            if sample["name"] == "renew_ok":
                stack.new_key()
            action = "renew" if sample["name"] == "renew_ok" else "issue"
            begun = await stack.begin_key(action, login)
            fields = {**json.loads(body), "credential": passkey.get(begun["public_key"])}
            body = json.dumps(fields).encode()
            headers = [
                (name, str(len(body)) if name == "Content-Length" else value)
                for name, value in headers
            ]
        if (
            port == "api"
            or sample["name"] in ("api_key_ok", "key_revoke_ok")
            or (code == "wrong_key_state" and route != "key_revoke")
        ):
            _raw, record = stack.new_key()
            stack.keys.record_use(record)
        slot = contextlib.nullcontext()
        if code == "too_many_begins":
            for _ in range(20):
                await stack.begin_key("issue", login)
        elif code == "session_other_device":
            address = ADDR_B
        elif code == "no_service":
            stack.whitelist = whitelist_with({ONE: ["stories"]})
        elif code == "home_down":
            stack.clock.now += 10
        elif code == "records_damaged":
            stack.key_file.unlink()
        elif code == "service_down":
            await stack.spm[ONE].stop()
        elif code == "key_in_use":
            slot = stack.keys.chat_slot(record.key_id)

        raw = raw_request(request["method"], request["path"], headers, body)
        with slot:
            reply = await stack.send(port, raw, address)
        assert (reply.status, reply.body.decode()) == (expected["status"], expected["body"])
        own = [tuple(header) for header in expected["headers"]]
        shared = PROTECTIVE if port == "confirm" else PROTECTIVE_ELSEWHERE
        assert reply.headers == [*own, *shared]
        if expected["status"] in (403, 404):
            last = stack.named("request_refused")[-1]
            assert (last["route"], last["outcome"]) == (route, code)
        else:
            assert stack.named("request_refused") == []

    run(tmp_path, scenario)


# --- GH-C13: nothing private in the logs ---------------------------------------------------------


def test_nothing_private_is_kept_or_logged(tmp_path, caplog, capsys):
    caplog.set_level(logging.DEBUG)
    private = {ADDR_A, ADDR_B, slice4.KEY.hex(), "canary"}
    private |= {user.email for user in LISTED.users.values()}
    private |= {user.name for user in LISTED.users.values()}
    raws, lines, stored = [], [], []

    async def scenario(stack):
        passkey = await stack.enrolled()
        login = stack.login()
        private.update({login.cookie, login.csrf})

        async def confirmed(action):
            done = await stack.confirmed(action, login, passkey)
            stored.append(stack.key_file.read_text())
            if "key" in done:
                raws.append(done["key"])
            return raws[-1]

        key = await confirmed("issue")
        await confirmed("renew")
        await stack.chat(key, ("X-Canary", "canary"), address=ADDR_B)
        await stack.models(None, target=f"{MODELS}?key={key}")
        await stack.chat(await confirmed("replace"))
        await stack.chat(key)
        stack.wall.now += 30 * DAY
        await stack.chat(raws[-1])
        await confirmed("issue")
        await stack.act("revoke", {}, login)
        await stack.act("begin", {"action": "canary"}, login)
        stack.key_file.write_text(raws[-1])
        assert (await stack.chat(raws[-1])).status == 503
        lines.extend(stack.lines)

    run(tmp_path, scenario)
    samples = {sample["event"]: sample for sample in EXAMPLES["events"]}
    events = [json.loads(line) for line in lines]
    assert {event["event"] for event in events} >= {
        "key_issued", "key_renewed", "key_replaced", "key_revoked", "key_expired",
        "key_new_device", "records_unavailable", "request_refused",
    }  # fmt: skip
    for event in events:
        if event["event"] in samples:
            assert list(event) == list(samples[event["event"]])
    printed = capsys.readouterr()
    assert (printed.out, printed.err) == ("", "")
    logged = "".join([*lines, *(record.getMessage() for record in caplog.records)])
    assert len(set(raws)) == 3
    private |= {raw[4:] for raw in raws}
    private |= {hashlib.sha256(raw.encode()).hexdigest() for raw in raws}
    assert [item for item in private if item in logged] == []
    assert [raw for raw in raws if raw[4:] in "".join(stored)] == []


@pytest.mark.parametrize("name", ["spm_keys", "key_routes", "confirm_site", "front_server"])
def test_no_other_way_to_log(name):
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
