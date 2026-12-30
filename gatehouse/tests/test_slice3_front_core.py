"""Slice 3, offline over loopback: GH-C4, C8, C9, C10, C13 and C15 (without keys), and the
contract's sample replies of `home`. Two devices are two loopback addresses."""

from __future__ import annotations

import asyncio
import base64
import contextlib
import copy
import hashlib
import hmac
import json
import logging
import os
import re
import socket
from dataclasses import dataclass
from pathlib import Path

import pytest

from gatehouse import home_channel
from gatehouse.devices import DeviceRecordsError, DeviceStore
from gatehouse.framing import (
    BodyReader,
    ClientGoneError,
    ConnectionLimiter,
    FramingError,
    StalledError,
    read_request,
)
from gatehouse.front_events import FrontEventLogger
from gatehouse.front_server import (
    AnswerError,
    FrontConfig,
    FrontHooks,
    FrontServer,
    FrontTimeouts,
    ProxiedAllowlist,
    expire_attempt_cookie,
)
from gatehouse.home_channel import (
    HealthMonitor,
    HomeChannelClient,
    HomeUnavailableError,
    InvalidHomeReplyError,
    check_provider_prefix,
    validate_home_reply,
)
from gatehouse.limits import DropConnection, RefusalLimiter
from gatehouse.refusals import json_response
from gatehouse.sessions import SessionStore, new_token
from gatehouse.whitelist import WhitelistError, parse_whitelist

GATEHOUSE = Path(__file__).resolve().parents[1]
EXAMPLES = json.loads((GATEHOUSE / "contract" / "examples.json").read_text("utf-8"))
STFRONT_ALLOWLIST = GATEHOUSE.parent / "amdserver" / "e7" / "stfront_allowlist.json"

HOME = "https://gatehouse.example.com:8443"
CONFIRM = "https://gatehouse.example.com:8444"
STORIES = "https://gatehouse.example.com:8446"
HOME_HOST = "gatehouse.example.com:8443"
STORIES_HOST = "gatehouse.example.com:8446"
ONE, TWO = "u_sample01", "u_sample02"
ADDR_A, ADDR_B = "127.0.0.1", "127.0.0.2"
KEY = bytes(range(32))
KEY_HEX = KEY.hex()
WALL_START = 1_767_225_600.0
PHRASE = "CANARY the owl sings at noon"
PAGE = b"<!doctype html><title>Gatehouse</title>"
ATTEMPT = "A" * 42 + "Q"
ATTEMPT_LINE = (
    f"__Host-gh_attempt={ATTEMPT}; Path=/; Max-Age=600; Secure; HttpOnly; SameSite=Lax"
)
GOOGLE_CLIENT_ID = "client-sample.apps.googleusercontent.com"
GOOGLE = (
    "https://accounts.google.com/o/oauth2/v2/auth"
    "?response_type=code"
    f"&client_id={GOOGLE_CLIENT_ID}"
    "&redirect_uri=https%3A%2F%2Fgatehouse.example.com%3A8443%2Fauth%2Fcallback"
    "&scope=openid+email+profile"
    "&state=BBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBA"
    "&nonce=CCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCA"
    "&code_challenge=DDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDA"
    "&code_challenge_method=S256"
    "&prompt=select_account"
)
PROTECTIVE = {
    "Content-Security-Policy",
    "Cross-Origin-Opener-Policy",
    "Cross-Origin-Resource-Policy",
    "Referrer-Policy",
    "Cache-Control",
    "X-Content-Type-Options",
    "Strict-Transport-Security",
    "Permissions-Policy",
}


def source_of(address):
    return hmac.new(KEY, address.encode(), hashlib.sha256).hexdigest()


A, B = source_of(ADDR_A), source_of(ADDR_B)


def whitelist_of(*user_ids, services=("stories",)):
    user = EXAMPLES["whitelist_valid"]["users"][0]
    document = copy.deepcopy(EXAMPLES["whitelist_valid"])
    document["services"] = [
        {"id": "stories", "name": "Stories", "kind": "proxied", "url": STORIES + "/"},
        {"id": "other", "name": "Other", "kind": "link", "url": "https://example.com/"},
    ]
    document["users"] = [
        {
            **user,
            "id": user_id,
            "email": f"canary.{user_id.replace('_', '')}@example.com",
            "name": PHRASE,
            "services": list(services),
        }
        for user_id in user_ids
    ]
    return parse_whitelist(json.dumps(document).encode())


BOTH = whitelist_of(ONE, TWO)


# --- The stand-ins and the harness ---------------------------------------------------------------


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


class Sleeper:
    """A sleep that the test ends itself."""

    def __init__(self):
        self.asked = []
        self.waiting = 0
        self.gate = asyncio.Event()

    async def __call__(self, seconds):
        self.asked.append(seconds)
        self.waiting += 1
        try:
            await self.gate.wait()
        finally:
            self.waiting -= 1


async def until(condition, timeout=5.0):
    async with asyncio.timeout(timeout):
        while not condition():
            await asyncio.sleep(0.001)


def http_reply(status, headers=(), body=b"", *, length=True):
    lines = [f"HTTP/1.1 {status} Sample", *(f"{name}: {value}" for name, value in headers)]
    if length:
        lines.append(f"Content-Length: {len(body)}")
    return "\r\n".join([*lines, "", ""]).encode() + body


@dataclass
class Seen:
    line: str
    headers: list
    body: bytes = b""

    def all(self, name):
        return [value for key, value in self.headers if key.lower() == name.lower()]

    @property
    def names(self):
        return {key.lower() for key, _ in self.headers}


async def read_seen(reader):
    head = await reader.readuntil(b"\r\n\r\n")
    line, *rest = head[:-4].decode("latin-1").split("\r\n")
    seen = Seen(line, [tuple(item.split(": ", 1)) for item in rest])
    lengths = seen.all("Content-Length")
    if lengths:
        seen.body = await reader.readexactly(int(lengths[0]))
    return seen


class FakeHome:
    def __init__(self, path):
        self.path = path
        self.seen = []
        self.healthy = True
        self.user = ONE
        self.replies = {}  # path without query: raw bytes, None to close, or "hang"
        self.server = None

    async def start(self):
        self.server = await asyncio.start_unix_server(self._serve, self.path)

    async def stop(self):
        if self.server is not None:
            self.server.close()
            await self.server.wait_closed()
            self.server = None

    def visits(self):
        return [seen for seen in self.seen if "/internal/health" not in seen.line]

    def context(self):
        raw = self.visits()[-1].all("Gatehouse-Context")[0]
        assert "=" not in raw
        return json.loads(base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4)))

    async def _serve(self, reader, writer):
        try:
            seen = await read_seen(reader)
            self.seen.append(seen)
            path = seen.line.split(" ")[1].partition("?")[0]
            reply = self.replies[path] if path in self.replies else self._reply(path)
            if reply == "hang":
                await reader.read()
            elif reply is not None:
                writer.write(reply)
                await writer.drain()
        except (asyncio.IncompleteReadError, ConnectionError):
            pass
        finally:
            writer.close()

    def _reply(self, path):
        as_json = [("Content-Type", "application/json")]
        if path == "/internal/health":
            return http_reply(200, as_json, b'{"ok":true}') if self.healthy else http_reply(503)
        if path == "/":
            headers = [("Content-Type", "text/html; charset=utf-8"), ("X-Extra", "1")]
            return http_reply(200, headers, PAGE)
        if path == "/static/app.css":
            return http_reply(200, [("Content-Type", "text/css; charset=utf-8")], b"body{}")
        if path == "/api/me":
            return http_reply(200, as_json, b'{"name":"x","services":[]}')
        if path == "/auth/start":
            return http_reply(303, [("Location", GOOGLE), ("Set-Cookie", ATTEMPT_LINE)])
        if path == "/auth/callback":
            return http_reply(200, [("Gatehouse-Verified", self.user)])
        return http_reply(404)


class FakeService:
    """One person's instance. Paths under /stream stay open until the test lets go."""

    def __init__(self):
        self.seen = []
        self.reply = http_reply(200, [("Content-Type", "text/plain")], b"hello")
        self.gone = 0
        self.more = asyncio.Queue()

    async def start(self):
        self.server = await asyncio.start_server(self._serve, "127.0.0.1", 0)
        self.address = self.server.sockets[0].getsockname()

    async def stop(self):
        self.server.close()
        await self.server.wait_closed()

    async def _serve(self, reader, writer):
        try:
            seen = await read_seen(reader)
            self.seen.append(seen)
            if "/stream" not in seen.line:
                writer.write(self.reply)
                await writer.drain()
                return
            headers = [
                ("Content-Type", "text/event-stream"),
                ("Transfer-Encoding", "chunked"),
                ("Connection", "keep-alive"),
                ("Gatehouse-Verified", ONE),
                ("Set-Cookie", "__Host-gh_session=evil; Path=/; Secure"),
                ("Set-Cookie", "__HOST-GH_ticket=evil; Path=/; Secure"),
                ("set-cookie", "=__Host-gh_session=evil; Path=/; Secure"),
                ("Set-Cookie", "session-1=kept; Path=/"),
            ]
            writer.write(http_reply(200, headers, length=False))
            left = asyncio.ensure_future(reader.read())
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
                    break
        except (asyncio.IncompleteReadError, ConnectionError):
            pass
        finally:
            self.gone += 1
            writer.close()


@dataclass
class Reply:
    status: int
    headers: list
    body: bytes
    raw: bytes

    def all(self, name):
        return [value for key, value in self.headers if key.lower() == name.lower()]


def parse_reply(raw):
    if not raw:
        return None
    head, _, body = raw.partition(b"\r\n\r\n")
    line, *rest = head.decode("latin-1").split("\r\n")
    headers = [tuple(item.split(": ", 1)) for item in rest]
    return Reply(int(line.split(" ")[1]), headers, body, raw)


def raw_request(method, target, headers, body=b""):
    lines = [f"{method} {target} HTTP/1.1", *(f"{name}: {value}" for name, value in headers)]
    return "\r\n".join([*lines, "", ""]).encode("latin-1") + body


class Stack:
    """A whole `front` on loopback, with a stand-in `home` and an instance for each person."""

    def __init__(self, folder, **options):
        self.folder = folder
        self.options = options
        self.clock = Clock()
        self.lines, self.raw = [], []
        self.whitelist = BOTH

    def load(self):
        if self.whitelist is None:
            raise WhitelistError("whitelist is missing, unsafe or unreadable")
        return self.whitelist

    async def __aenter__(self):
        self.key_path, self.known_path = make_records(self.folder)
        self.sleeper = Sleeper()
        self.logger = FrontEventLogger(self.lines.append, wall_clock=lambda: WALL_START)
        self.home = FakeHome(str(self.folder / "home.sock"))
        self.one, self.two = FakeService(), FakeService()
        for server in (self.home, self.one, self.two):
            await server.start()
        self.store = SessionStore(self.logger, clock=self.clock)
        self.devices = DeviceStore(self.key_path, self.known_path, self.logger)
        self.limiter = RefusalLimiter(self.logger, clock=self.clock, sleep=self.sleeper)
        self.client = HomeChannelClient(
            self.home.path,
            self.options.get("home_uid", os.getuid()),
            HOME_HOST,
            home_channel.PROVIDER_PREFIX,
            self.logger,
            google_client_id=GOOGLE_CLIENT_ID,
            reply_timeout_s=self.options.get("home_timeout", 5.0),
        )
        self.health = HealthMonitor(
            self.client.is_healthy, self.logger, clock=self.clock, sleep=self.sleeper
        )
        config = FrontConfig(
            home_origin=HOME,
            confirm_origin=CONFIRM,
            proxied_origin=STORIES,
            proxied_service="stories",
            user_upstreams={ONE: self.one.address, TWO: self.two.address},
            allowlist=ProxiedAllowlist(
                [("GET", "/"), ("GET", "/stream"), ("POST", "/api/chats/save")],
                ["/scripts/"],
            ),
            timeouts=self.options.get("timeouts", FrontTimeouts()),
            max_connections_per_source=self.options.get("max_connections_per_source", 8),
        )
        self.front = FrontServer(
            config,
            sessions=self.store,
            whitelist_loader=self.load,
            devices=self.devices,
            limiter=self.limiter,
            home=self.client,
            health=self.health,
            events=self.logger,
            hooks=self.options.get("hooks"),
            sleep=self.sleeper,
        )
        self.ports = {
            name: await self.front.listen(name, "0.0.0.0", 0) for name in ("home", "proxied")
        }
        if self.options.get("poll", True):
            await self.health.poll()
        return self

    async def __aexit__(self, *_exc):
        await self.front.stop()
        for server in (self.home, self.one, self.two):
            await server.stop()

    # Asking

    async def send(self, port, raw, address=ADDR_A):
        """Send bytes as they are, and read until `front` closes. None if it never answered."""
        reader, writer = await asyncio.open_connection(
            "127.0.0.1", self.ports[port], local_addr=(address, 0)
        )
        data = b""
        try:
            async with asyncio.timeout(10):
                writer.write(raw)
                while chunk := await reader.read(65536):
                    data += chunk
        except ConnectionError:
            pass
        finally:
            writer.close()
            with contextlib.suppress(ConnectionError):
                await writer.wait_closed()
        self.raw.append(data)
        return parse_reply(data)

    async def ask(
        self, target, *extra, port="home", method="GET", cookie=None, body=b"", address=ADDR_A
    ):
        headers = [("Host", HOME_HOST if port == "home" else STORIES_HOST), *extra]
        if cookie is not None:
            headers.append(("Cookie", f"__Host-gh_session={cookie}"))
        if body:
            headers.append(("Content-Length", str(len(body))))
        return await self.send(port, raw_request(method, target, headers, body), address)

    async def navigate(self, target, *extra, address=ADDR_A):
        fetch = [("Sec-Fetch-Mode", "navigate"), ("Sec-Fetch-Site", "same-origin")]
        return await self.ask(target, *fetch, *extra, address=address)

    @contextlib.asynccontextmanager
    async def stream(self, cookie, service, address=ADDR_A):
        """An open streaming reply, of which the first piece has arrived."""
        reader, writer = await asyncio.open_connection(
            "127.0.0.1", self.ports["proxied"], local_addr=(address, 0)
        )
        headers = [("Host", STORIES_HOST), ("Cookie", f"__Host-gh_session={cookie}")]
        writer.write(raw_request("GET", "/stream", headers))
        service.more.put_nowait(b"data: first\n\n")
        head = await reader.readuntil(b"\r\n\r\n")
        assert await reader.readuntil(b"first\n\n\r\n") == b"d\r\ndata: first\n\n\r\n"
        try:
            yield parse_reply(head), reader
        finally:
            writer.close()
            with contextlib.suppress(ConnectionError):
                await writer.wait_closed()

    def sign_in(self, user=ONE, address=ADDR_A):
        return self.front.start_session(user, source_of(address))

    # Looking

    @property
    def events(self):
        return [json.loads(line) for line in self.lines]

    def named(self, name):
        return [event for event in self.events if event["event"] == name]

    def last_refusal(self):
        event = self.named("request_refused")[-1]
        return event["route"], event["outcome"], event["user"]


def make_records(folder):
    key_path, known_path = folder / "source.key", folder / "known.json"
    key_path.write_text(KEY_HEX + "\n")
    key_path.chmod(0o600)
    known_path.write_text('{"version": 1, "devices": {}}')
    known_path.chmod(0o600)
    return key_path, known_path


def run(folder, scenario, **options):
    async def main():
        async with Stack(folder, **options) as stack:
            await scenario(stack)

    asyncio.run(main())


def assert_refused(reply):
    assert (reply.status, reply.body) == (404, b'{"error":"refused"}')
    assert_protected(reply)


def assert_unavailable(reply):
    assert (reply.status, reply.body) == (503, b'{"error":"unavailable"}')
    assert_protected(reply)


def assert_protected(reply):
    assert {name for name, _ in reply.headers} >= PROTECTIVE
    assert reply.all("Connection") == ["close"]
    assert reply.all("Content-Length") == [str(len(reply.body))]


async def assert_cut(reader, service):
    """The reply ends without its last chunk, and the instance sees that it is over."""
    data = b""
    with contextlib.suppress(ConnectionError):
        async with asyncio.timeout(5):
            data = await reader.read()
    assert b"0\r\n\r\n" not in data
    await until(lambda: service.gone == 1)


# --- `home`'s replies (CONTRACT.md 2.3) ----------------------------------------------------------


def test_there_are_28_sample_replies():
    assert len(EXAMPLES["home_replies"]) == 32


@pytest.mark.parametrize("sample", EXAMPLES["home_replies"], ids=lambda sample: sample["name"])
def test_sample_home_reply(sample):
    reply = sample["reply"]
    args = (sample["route"], reply["status"], reply["headers"], reply["body"].encode())
    kwargs = {"google_client_id": GOOGLE_CLIENT_ID, "redirect_uri": f"{HOME}/auth/callback"}
    if not sample["accepted"]:
        with pytest.raises(InvalidHomeReplyError):
            validate_home_reply(*args, **kwargs)
        return
    accepted = validate_home_reply(*args, **kwargs)
    assert (accepted.status, accepted.body) == (reply["status"], reply["body"].encode())
    names = {name for name, _ in accepted.headers}
    assert names <= {"Content-Type", "Content-Length", "Location", "Set-Cookie"}


HTML = ("Content-Type", "text/html; charset=utf-8")
EMPTY = ("Content-Length", "0")


def start_reply(location=GOOGLE, cookie=ATTEMPT_LINE):
    return "auth_start", 303, [EMPTY, ("Location", location), ("Set-Cookie", cookie)], b""


@pytest.mark.parametrize(
    "reply",
    [
        ("home_page", 100, [EMPTY], b""),
        ("home_page", 200, [HTML], b"x"),
        ("home_page", 200, [HTML, ("Content-Length", "1"), ("Content-Length", "1")], b"x"),
        ("home_page", 200, [HTML, ("Content-Length", "+1")], b"x"),
        ("home_page", 200, [HTML, ("Content-Length", "\u0661")], b"x"),
        ("home_page", 200, [HTML, ("Content-Length", "1"), ("Transfer-Encoding", "x")], b"x"),
        ("home_page", 200, [HTML, EMPTY], b""),
        ("home_page", 200, [HTML, HTML, ("Content-Length", "1")], b"x"),
        ("home_page", 200, [("Content-Length", "1")], b"x"),
        ("home_page", 200, [("Content-Type", "text/html"), ("Content-Length", "1")], b"x"),
        ("home_page", 200, [HTML, ("Content-Length", "1048577")], b"x" * 1048577),
        ("home_page", 200, [HTML, ("Content-Length", "1"), ("gatehouse-other", "1")], b"x"),
        ("home_page", 200, [HTML, ("Content-Length", "1"), ("set-cookie", "a=b")], b"x"),
        ("internal_health", 200, [("Content-Type", "application/json"), ("Content-Length", "12")],
         b'{"ok": true}'),
        ("auth_callback", 303, [EMPTY, ("Location", GOOGLE)], b""),
        ("auth_callback", 200, [EMPTY, ("Gatehouse-Verified", "u_sample01\n")], b""),
        ("auth_callback", 200,
         [EMPTY, ("Gatehouse-Verified", "u_sample01"), ("Gatehouse-X", "1")], b""),
        ("auth_callback", 403, [EMPTY, ("Gatehouse-Verified", "u_sample01")], b""),
        ("proxied", 200, [EMPTY], b""),
        start_reply(location="https://accounts.google.com"),
        start_reply(location=GOOGLE + "\r\nX: y"),
        start_reply(location=GOOGLE + "x" * 4096),
        start_reply(cookie=ATTEMPT_LINE.replace("600", "0")),
        start_reply(cookie=ATTEMPT_LINE.replace("600", "060")),
        start_reply(cookie=ATTEMPT_LINE + "\n"),
        start_reply(cookie=ATTEMPT_LINE.replace("; Secure", "")),
    ],
)  # fmt: skip
def test_other_bad_home_replies(reply):
    with pytest.raises(InvalidHomeReplyError):
        validate_home_reply(*reply)


def test_static_type_follows_the_extension():
    headers = [("Content-Type", "text/css; charset=utf-8"), ("Content-Length", "1")]
    assert validate_home_reply("home_static", 200, headers, b"x", static_name="a.css")
    with pytest.raises(InvalidHomeReplyError):
        validate_home_reply("home_static", 200, headers, b"x", static_name="a.js")


def test_provider_prefix_needs_its_slash():
    assert check_provider_prefix("https://login.example.com:444/a/")
    for prefix in ("https://accounts.google.com", "http://accounts.google.com/", "https:///", ""):
        with pytest.raises(ValueError, match="provider prefix"):
            check_provider_prefix(prefix)
        with pytest.raises(ValueError, match="provider prefix"):
            validate_home_reply(*start_reply(), provider_prefix=prefix)


# --- Framing (GH-C9) -----------------------------------------------------------------------------


def frame(raw, *, max_body=65536, eof=True, **timeouts):
    async def main():
        reader = asyncio.StreamReader()
        for piece in raw if isinstance(raw, list) else [raw]:
            reader.feed_data(piece)
        if eof:
            reader.feed_eof()
        head, body = await read_request(reader, max_body_bytes=max_body, **timeouts)
        return head, await body.read_all()

    return asyncio.run(main())


GET = b"GET / HTTP/1.1\r\nHost: h\r\n"
POST = b"POST / HTTP/1.1\r\nHost: h\r\n"
END = b"\r\n"

BAD_FRAMING = {
    "transfer_encoding": POST + b"Transfer-Encoding: chunked\r\n\r\n0\r\n\r\n",
    "transfer_encoding_case": GET + b"tRANSFER-eNCODING: identity\r\n\r\n",
    "expect": POST + b"Content-Length: 1\r\nExpect: 100-continue\r\n\r\nx",
    "no_host": b"GET / HTTP/1.1\r\n\r\n",
    "no_host_http10": b"GET / HTTP/1.0\r\n\r\n",
    "two_hosts": GET + b"Host: h\r\n\r\n",
    "two_lengths": POST + b"Content-Length: 1\r\ncontent-length: 1\r\n\r\nx",
    "two_types": POST + b"Content-Type: a/b\r\nContent-Type: a/b\r\n\r\n",
    "length_plus": POST + b"Content-Length: +1\r\n\r\nx",
    "length_list": POST + b"Content-Length: 1, 1\r\n\r\nx",
    "length_empty": POST + b"Content-Length: \r\n\r\n",
    "length_11_digits": POST + b"Content-Length: 00000000001\r\n\r\nx",
    "length_over": POST + b"Content-Length: 65537\r\n\r\n",
    "body_on_get": GET + b"Content-Length: 1\r\n\r\nx",
    "body_on_head": b"HEAD / HTTP/1.1\r\nHost: h\r\nContent-Length: 1\r\n\r\nx",
    "folded_space": GET + b"X: a\r\n b\r\n\r\n",
    "folded_tab": GET + b"X: a\r\n\tb\r\n\r\n",
    "no_colon": GET + b"nonsense\r\n\r\n",
    "space_before_colon": GET + b"X : a\r\n\r\n",
    "empty_name": GET + b": a\r\n\r\n",
    "bare_lf": b"GET / HTTP/1.1\nHost: h\n\n",
    "bare_lf_in_value": GET + b"X: a\nY: b\r\n\r\n",
    "bare_cr": GET + b"X: a\rb\r\n\r\n",
    "nul_in_value": GET + b"X: a\0b\r\n\r\n",
    "tab_in_value": GET + b"X: a\tb\r\n\r\n",
    "del_in_value": GET + b"X: a\x7fb\r\n\r\n",
    "control_in_line": b"GET /\x01 HTTP/1.1\r\nHost: h\r\n\r\n",
    "multipart": POST + b"Content-Type: MultiPart/form-data; boundary=x\r\n\r\n",
    "http2": b"GET / HTTP/2.0\r\nHost: h\r\n\r\n",
    "http09": b"GET /\r\nHost: h\r\n\r\n",
    "extra_space": b"GET /  HTTP/1.1\r\nHost: h\r\n\r\n",
    "leading_empty_line": b"\r\n" + GET + END,
    "head_too_large": GET + b"X: " + b"a" * 65536 + b"\r\n\r\n",
    "beyond_no_body": GET + END + b"GET / HTTP/1.1\r\n",
    "beyond_body": POST + b"Content-Length: 1\r\n\r\nxy",
    "ended_in_head": GET,
    "ended_in_body": POST + b"Content-Length: 2\r\n\r\nx",
}


@pytest.mark.parametrize("raw", BAD_FRAMING.values(), ids=BAD_FRAMING.keys())
def test_bad_framing(raw):
    with pytest.raises(FramingError) as caught:
        frame(raw)
    assert not isinstance(caught.value, StalledError)
    # Byte by byte it is the same, wherever a read happens to end.
    if len(raw) < 1000:
        with pytest.raises(FramingError):
            asyncio.run(trickle(raw))


async def trickle(raw):
    reader = asyncio.StreamReader()

    async def feed():
        for byte in raw:
            reader.feed_data(bytes([byte]))
            await asyncio.sleep(0)
        reader.feed_eof()

    feeding = asyncio.create_task(feed())
    try:
        head, body = await read_request(reader, max_body_bytes=65536)
        await feeding  # bytes beyond the body count if they are there when the body is read
        if not body.remaining and not reader.at_eof():
            raise FramingError("left over")
        return head, await body.read_all()
    finally:
        feeding.cancel()
        await asyncio.gather(feeding, return_exceptions=True)


def test_good_framing():
    head, body = frame(POST + b"Content-Length: 65536\r\nX:  a b \r\n\r\n" + b"x" * 65536)
    assert (head.method, head.target, len(body)) == ("POST", "/", 65536)
    assert head.headers[-1] == ("X", "a b")
    head, body = frame(b"GET /a?b?c HTTP/1.0\r\nHost: h\r\nContent-Length: 0\r\n\r\n")
    assert (head.path, head.query, body) == ("/a", "b?c", b"")
    assert frame(GET + END)[0].query is None
    good = POST + b"Content-Length: 3\r\n\r\nabc"
    assert asyncio.run(trickle(good))[1] == b"abc"
    big = POST + b"Content-Length: 65537\r\n\r\n" + b"x" * 65537
    assert len(frame(big, max_body=32 * 1024 * 1024)[1]) == 65537


def test_head_size_limit_is_exact():
    filler = 65536 - len(GET + b"X: \r\n\r\n")
    assert frame(GET + b"X: " + b"a" * filler + b"\r\n\r\n")
    with pytest.raises(FramingError):
        frame(GET + b"X: " + b"a" * (filler + 1) + b"\r\n\r\n")


def test_stalled_and_gone():
    with pytest.raises(StalledError):
        frame(GET, eof=False, head_timeout_s=0.01)
    with pytest.raises(StalledError):
        frame(POST + b"Content-Length: 2\r\n\r\nx", eof=False, body_timeout_s=0.01)
    with pytest.raises(ClientGoneError):
        frame([])


def test_body_reader_never_hands_out_more():
    async def main():
        reader = asyncio.StreamReader()
        reader.feed_data(b"bcd")
        body = BodyReader(reader, b"a", 3, 1)
        assert await body.read() == b"a"
        with pytest.raises(FramingError):
            await body.read()

    asyncio.run(main())


def test_connection_limiter():
    limiter = ConnectionLimiter()
    assert [limiter.try_acquire() for _ in range(65)] == [True] * 64 + [False]
    limiter.release()
    assert limiter.try_acquire()


def test_framing_and_connection_limit_over_tcp(tmp_path):
    async def scenario(stack):
        for port in ("home", "proxied"):
            host = HOME_HOST if port == "home" else STORIES_HOST
            assert_refused(
                await stack.send(
                    port,
                    raw_request("GET", "/", [("Host", host), ("Transfer-Encoding", "chunked")]),
                )
            )
            assert stack.last_refusal() == ("none", "bad_framing", None)
            assert_refused(await stack.send(port, b"nonsense\r\n\r\n"))
        assert_refused(await stack.send("home", BAD_FRAMING["beyond_body"]))
        assert stack.home.visits() == []

        # The page or JSON is chosen as for every refusal.
        raw = GET + b"Sec-Fetch-Mode: navigate\r\nExpect: x\r\n\r\n"
        assert (await stack.send("home", raw)).body.startswith(b"<!doctype html>")

        # Stalled: closed without an answer.
        refusals = len(stack.named("request_refused"))
        assert await stack.send("home", GET) is None
        length = b"Content-Length: 5\r\nContent-Type: application/json\r\n\r\n{"
        assert await stack.send("home", POST + length) is None
        assert len(stack.named("request_refused")) == refusals

    run(tmp_path, scenario, timeouts=FrontTimeouts(head_s=0.05, body_s=0.05))


def test_connection_65_is_closed_and_other_ports_go_on(tmp_path):
    async def scenario(stack):
        idle = [
            await asyncio.open_connection("127.0.0.1", stack.ports["home"]) for _ in range(64)
        ]
        await until(lambda: len(stack.front._connections) == 64)
        assert await stack.ask("/") is None
        assert_refused(await stack.ask("/", port="proxied"))
        for _, writer in idle:
            writer.close()
            await writer.wait_closed()
        await until(lambda: not stack.front._connections)
        assert (await stack.ask("/")).status == 200

    run(tmp_path, scenario, max_connections_per_source=64)


# --- Device records ------------------------------------------------------------------------------


def device_store(folder):
    lines = []
    logger = FrontEventLogger(lines.append, wall_clock=lambda: WALL_START)
    return DeviceStore(*make_records(folder), logger), lines


def test_known_devices_survive_a_restart(tmp_path):
    store, lines = device_store(tmp_path)
    assert store.source_for_address("100.64.0.1") == source_of("100.64.0.1")
    assert store.record_device_use(ONE, A, kind="session") is True
    assert store.record_device_use(ONE, A, kind="session") is False
    assert store.record_device_use(ONE, A, kind="key", key_id="k_sample01") is False
    assert store.record_device_use(TWO, A, kind="key", key_id="k_sample01") is True
    again = DeviceStore(
        tmp_path / "source.key", tmp_path / "known.json", FrontEventLogger(lines.append)
    )
    assert again.record_device_use(ONE, A, kind="session") is False
    events = [json.loads(line) for line in lines]
    assert [(event["event"], event["user"], event["source"]) for event in events] == [
        ("session_new_device", ONE, A),
        ("key_new_device", TWO, A),
    ]
    known = json.loads((tmp_path / "known.json").read_text())
    assert known == {"version": 1, "devices": {ONE: [A], TWO: [A]}}
    assert (tmp_path / "known.json").stat().st_mode & 0o777 == 0o600
    assert sorted(path.name for path in tmp_path.iterdir()) == ["known.json", "source.key"]


@pytest.mark.parametrize(
    "content", [None, "", KEY_HEX[:-1], KEY_HEX + "\n\n", KEY_HEX.upper(), "g" * 64, " " + KEY_HEX]
)
def test_damaged_source_key(tmp_path, content):
    store, _ = device_store(tmp_path)
    path = tmp_path / "source.key"
    path.unlink()
    if content is not None:
        path.write_text(content)
        path.chmod(0o600)
    for call in (store.check, lambda: store.source_for_address(ADDR_A)):
        with pytest.raises(DeviceRecordsError) as caught:
            call()
        assert KEY_HEX[:10] not in str(caught.value)
    assert path.exists() == (content is not None)


def test_unsafe_record_files(tmp_path):
    store, _ = device_store(tmp_path)
    for name, modes in (("source.key", (0o640, 0o604, 0o620)), ("known.json", (0o620, 0o602))):
        path = tmp_path / name
        for mode in modes:
            path.chmod(mode)
            with pytest.raises(DeviceRecordsError):
                store.check()
        path.chmod(0o400)
        store.check()
        real = path.rename(tmp_path / "real")
        path.symlink_to(real)
        with pytest.raises(DeviceRecordsError):
            store.check()
        path.unlink()
        real.rename(path)
        store.check()


@pytest.mark.parametrize(
    "content",
    [
        None,
        "",
        "[]",
        '{"version":1}',
        '{"version":2,"devices":{}}',
        '{"version":true,"devices":{}}',
        '{"version":1,"devices":[]}',
        '{"version":1,"devices":{},"more":1}',
        '{"version":1,"devices":{"bad":[]}}',
        '{"version":1,"devices":{"u_sample01":["short"]}}',
        '{"version":1,"devices":{"u_sample01":"%s"}}' % A,
        '{"version":1,"devices":{"u_sample01":["%s","%s"]}}' % (A, A),
        '{"version":1,"devices":{"u_sample01":[],"u_sample01":[]}}',
    ],
)
def test_damaged_known_devices(tmp_path, content):
    store, lines = device_store(tmp_path)
    path = tmp_path / "known.json"
    path.unlink()
    if content is not None:
        path.write_text(content)
        path.chmod(0o600)
    with pytest.raises(DeviceRecordsError):
        store.check()
    with pytest.raises(DeviceRecordsError):
        store.record_device_use(ONE, A, kind="session")
    assert path.exists() == (content is not None)  # never made anew
    assert lines == []


def test_failed_save_keeps_the_old_list(tmp_path, monkeypatch):
    store, lines = device_store(tmp_path)
    before = (tmp_path / "known.json").read_bytes()

    def fail(*_args):
        raise OSError("disk")

    monkeypatch.setattr("gatehouse.devices.os.replace", fail)
    with pytest.raises(DeviceRecordsError):
        store.record_device_use(ONE, A, kind="session")
    assert (tmp_path / "known.json").read_bytes() == before
    assert len(list(tmp_path.iterdir())) == 2
    assert lines == []


# --- Limits, on their own (GH-C15) ---------------------------------------------------------------


def limits_with(scenario):
    async def main():
        clock, sleeper, lines = Clock(), Sleeper(), []
        logger = FrontEventLogger(lines.append, wall_clock=lambda: WALL_START)
        limiter = RefusalLimiter(logger, clock=clock, sleep=sleeper)
        await scenario(
            limiter, clock, sleeper, lambda: [json.loads(line) for line in lines]
        )

    asyncio.run(main())


def test_refusal_31_waits_and_the_ninth_waiter_is_dropped():
    async def scenario(limiter, clock, sleeper, events):
        for _ in range(30):
            await limiter.refusal(A)
        assert (sleeper.asked, events()) == ([], [])
        assert await limiter.sign_in_step(A) is False
        waiting = [asyncio.create_task(limiter.refusal(A)) for _ in range(7)]
        await until(lambda: sleeper.waiting == 7)
        waiting.append(asyncio.create_task(limiter.sign_in_step(A)))  # among the same 8
        await until(lambda: sleeper.waiting == 8)
        with pytest.raises(DropConnection):
            await limiter.refusal(A)
        with pytest.raises(DropConnection):
            await limiter.sign_in_step(A)
        assert limiter.is_over_limit(B) is False
        await limiter.refusal(B)  # another device isn't held back
        assert sleeper.asked == [5.0] * 8
        assert [(event["event"], event["count"]) for event in events()] == [("device_limited", 31)]
        sleeper.gate.set()
        await asyncio.gather(*waiting)
        assert limiter._waiting == {}

        # Still over after 5 minutes: once more, with the unanswered ones in the count.
        clock.now += 299
        await limiter.refusal(A)
        assert len(events()) == 1
        clock.now += 1
        for _ in range(35):
            await limiter.refusal(A)
        assert [event["count"] for event in events()] == [31, 31]

    limits_with(scenario)


def test_dropped_ones_count():
    async def scenario(limiter, _clock, sleeper, events):
        waiting = [asyncio.create_task(limiter.refusal(A)) for _ in range(38)]
        await until(lambda: sleeper.waiting == 8)
        for _ in range(262):
            with pytest.raises(DropConnection):
                await limiter.refusal(A)
        assert [(event["event"], event["count"]) for event in events()] == [
            ("device_limited", 31),
            ("refusal_burst", 300),
        ]
        sleeper.gate.set()
        await asyncio.gather(*waiting)

    limits_with(scenario)


def test_window_slides_and_memory_is_freed():
    async def scenario(limiter, clock, sleeper, events):
        sleeper.gate.set()
        for number in range(299):
            await limiter.refusal(hashlib.sha256(bytes([number % 256, number // 256])).hexdigest())
        assert len(limiter._devices) == 299
        clock.now += 300
        await limiter.refusal(A)
        assert list(limiter._devices) == [A]
        assert (limiter._all.count, events()) == (1, [])
        for _ in range(30):
            await limiter.refusal(A)
        assert limiter.is_over_limit(A)
        clock.now += 299.9
        assert limiter.is_over_limit(A)
        clock.now += 0.1
        assert not limiter.is_over_limit(A)
        assert limiter._devices == {}

    limits_with(scenario)


def test_an_old_device_behind_a_busy_one_is_pruned_when_asked():
    async def scenario(limiter, clock, sleeper, _events):
        sleeper.gate.set()
        for _ in range(31):
            await limiter.refusal(A)
        clock.now += 200
        await limiter.refusal(B)
        await limiter.refusal(A)
        clock.now += 100
        assert not limiter.is_over_limit(A)

    limits_with(scenario)


# --- The channel to `home` -----------------------------------------------------------------------


def test_what_home_receives(tmp_path):
    async def scenario(stack):
        cookie, _ = stack.sign_in()
        extra = [
            ("Gatehouse-Context", "forged"),
            ("X-Forwarded-For", "10.0.0.1"),
            ("User-Agent", PHRASE),
        ]
        await stack.ask("/", *extra, cookie=cookie)
        seen = stack.home.visits()[-1]
        assert seen.line == "GET / HTTP/1.1"
        assert seen.names == {"host", "connection", "gatehouse-context"}
        assert (seen.all("Host"), seen.all("Connection")) == ([HOME_HOST], ["close"])
        assert stack.home.context() == {"source": A, "user": ONE}
        assert stack.home.seen[0].names == {"host", "connection"}  # the health check

        cookies = f"__Host-gh_attempt={ATTEMPT}; __Host-gh_session={cookie}; other=1"
        await stack.navigate("/auth/callback?state=a&code=b%20c", ("Cookie", cookies))
        seen = stack.home.visits()[-1]
        assert seen.line == "GET /auth/callback?state=a&code=b%20c HTTP/1.1"
        assert seen.all("Cookie") == [f"__Host-gh_attempt={ATTEMPT}"]
        assert stack.home.context() == {"source": A, "user": ONE}

        twice = f"__Host-gh_attempt={ATTEMPT}; __Host-gh_attempt={ATTEMPT}"
        for bad in (twice, "__Host-gh_attempt=short", "other=1"):
            await stack.navigate("/auth/start", ("Cookie", bad))
            assert stack.home.visits()[-1].all("Cookie") == []
        await stack.ask("/", ("Cookie", f"__Host-gh_attempt={ATTEMPT}"))
        assert stack.home.visits()[-1].all("Cookie") == []

    run(tmp_path, scenario)


def test_client_refuses_to_send_what_a_route_may_not_have(tmp_path):
    async def scenario(stack):
        for wrong in ({"attempt": ATTEMPT}, {"query": "a=b"}):
            with pytest.raises(ValueError, match="route"):
                await stack.client.fetch("home_page", "/", source=A, user=None, **wrong)
        assert stack.home.visits() == []

    run(tmp_path, scenario)


@pytest.mark.parametrize(
    "raw",
    [
        b"nonsense",
        b"HTTP/1.1 200 OK\r\nContent-Length: 1",
        b"HTTP/2 200 OK\r\n\r\n",
        b"HTTP/1.1 100 Continue\r\n\r\n" + http_reply(200, [HTML], PAGE),
        http_reply(200, [HTML], PAGE) + b"more",
        http_reply(200, [HTML, ("Set-Cookie", "__Host-gh_session=x")], PAGE),
        http_reply(200, [HTML], PAGE).replace(b"\r\n", b"\n"),
        http_reply(302, [("Location", "https://example.com/")]),
        http_reply(200, [HTML], b"x" * (1024 * 1024 + 1)),
        b"x" * (2 * 1024 * 1024),
    ],
    ids=lambda raw: f"{len(raw)}_bytes",
)
def test_bad_home_reply_never_reaches_the_browser(tmp_path, raw):
    async def scenario(stack):
        stack.home.replies["/"] = raw
        assert_unavailable(await stack.ask("/"))
        [event] = stack.named("home_reply_invalid")
        assert (event["source"], event["route"]) == (A, "home_page")
        assert stack.named("request_refused") == []

    run(tmp_path, scenario)


def test_home_silent_or_gone_gives_unavailable(tmp_path):
    async def scenario(stack):
        for reply in ("hang", None):
            stack.home.replies["/"] = reply
            assert_unavailable(await stack.ask("/"))
        assert stack.named("home_reply_invalid") == []

    run(tmp_path, scenario, home_timeout=0.05)


def test_wrong_account_on_the_channel_gets_nothing(tmp_path):
    async def scenario(stack):
        assert not stack.health.healthy
        with pytest.raises(HomeUnavailableError):
            await stack.client.fetch("home_page", "/", source=A, user=None)
        await asyncio.sleep(0.02)
        assert stack.home.seen == []
        assert len(stack.named("channel_server_refused")) == 2
        for port in ("home", "proxied"):
            assert_unavailable(await stack.ask("/", port=port))

    run(tmp_path, scenario, home_uid=os.getuid() + 1)


def test_bad_health_answer(tmp_path):
    async def scenario(stack):
        stack.home.replies["/internal/health"] = http_reply(
            200, [("Content-Type", "application/json")], b'{"ok":1}'
        )
        assert await stack.client.is_healthy() is False
        [event] = stack.named("home_reply_invalid")
        assert (event["source"], event["route"]) == (None, "internal_health")

    run(tmp_path, scenario)


def test_health_monitor_timing():
    async def main():
        clock, lines, sleeps = Clock(), [], []
        answers = []

        async def check():
            return answers.pop(0)

        async def sleep(seconds):
            sleeps.append(seconds)
            clock.now += seconds
            if not answers:
                raise asyncio.CancelledError

        def names():
            return [json.loads(line)["event"] for line in lines]

        monitor = HealthMonitor(check, FrontEventLogger(lines.append), clock=clock, sleep=sleep)
        assert (monitor.healthy, names()) == (False, [])
        answers += [False, False, False, True, True]
        with pytest.raises(asyncio.CancelledError):
            await monitor.run()
        assert sleeps == [5.0] * 5
        assert names() == ["home_unavailable", "home_available"]
        clock.now += 4.9  # 9.9 seconds after the last good answer
        assert monitor.healthy
        clock.now += 0.1
        assert not monitor.healthy
        answers += [False, True]
        with pytest.raises(asyncio.CancelledError):
            await monitor.run()
        assert names()[2:] == ["home_unavailable", "home_available"]

    asyncio.run(main())


# --- The home site -------------------------------------------------------------------------------


def test_home_pages(tmp_path):
    async def scenario(stack):
        page = await stack.ask("/")
        assert (page.status, page.body) == (200, PAGE)
        assert_protected(page)
        assert page.all("Content-Type") == ["text/html; charset=utf-8"]
        assert page.all("X-Extra") == page.all("Server") == []
        assert stack.home.context() == {"source": A, "user": None}
        style = await stack.ask("/static/app.css")
        assert (style.status, style.all("Content-Type")) == (200, ["text/css; charset=utf-8"])
        assert_refused(await stack.ask("/static/none.css"))
        assert stack.last_refusal() == ("home_static", "home_not_found", None)

    run(tmp_path, scenario)


WRONG_ROUTES = [
    "/internal/health", "/x", "//", "/./", "/../", "/static/", "/static/App.css",
    "/static/app.txt", "/static/a%70p.css", "/static/../api/me", "/static/app.css/", "/static/" +
    "a" * 61 + ".css", "/static\\app.css", "/api/me/", "/API/me", "/api/me?", "/api/me?x=1", "/?",
    "/auth/start?x", "/auth/start/", "/api//me", "/api/session?", "http://x/", "*", "/api/key",
]  # fmt: skip


def test_wrong_routes_and_hosts(tmp_path):
    async def scenario(stack):
        cookie, _ = stack.sign_in()
        stack.sleeper.gate.set()
        for target in WRONG_ROUTES:
            assert_refused(await stack.ask(target, cookie=cookie))
            assert stack.last_refusal() == ("none", "wrong_route", None)
        for method in ("HEAD", "OPTIONS", "POST", "get"):
            assert (await stack.ask("/", method=method)).status == 404
            assert stack.last_refusal() == ("none", "wrong_route", None)
        for host in ("other.example.com", "gatehouse.example.com", STORIES_HOST, ""):
            assert_refused(await stack.send("home", raw_request("GET", "/", [("Host", host)])))
            assert stack.last_refusal() == ("none", "wrong_host", None)
        assert stack.home.visits() == []

    run(tmp_path, scenario)


def test_sign_in_start(tmp_path):
    async def scenario(stack):
        for fetch in (
            [],
            [("Sec-Fetch-Mode", "cors"), ("Sec-Fetch-Site", "same-origin")],
            [("Sec-Fetch-Mode", "navigate")],
            [("Sec-Fetch-Mode", "navigate"), ("Sec-Fetch-Site", "same-site")],
            [("Sec-Fetch-Mode", "navigate"), ("Sec-Fetch-Site", "cross-site")],
        ):
            assert (await stack.ask("/auth/start", *fetch)).status == 404
            assert stack.last_refusal() == ("auth_start", "wrong_fetch", None)
        assert stack.home.visits() == []
        reply = await stack.navigate("/auth/start")
        assert (reply.status, reply.body) == (303, b"")
        assert reply.all("Location") == [GOOGLE]
        assert reply.all("Set-Cookie") == [ATTEMPT_LINE]
        assert_protected(reply)
        refusals = len(stack.named("request_refused"))
        stack.home.replies["/auth/start"] = http_reply(429)
        assert (await stack.navigate("/auth/start")).status == 429
        assert len(stack.named("request_refused")) == refusals

    run(tmp_path, scenario)


def test_callback(tmp_path):
    expired = expire_attempt_cookie()

    async def scenario(stack):
        reply = await stack.navigate("/auth/callback?code=x")
        assert (reply.status, reply.body) == (303, b"")
        assert reply.all("Location") == [f"{CONFIRM}/signin"]
        ticket, attempt = reply.all("Set-Cookie")
        assert attempt == expired
        match = re.fullmatch(
            r"__Host-gh_ticket=([\w-]{43}); Path=/; Max-Age=600; Secure; HttpOnly; SameSite=Lax",
            ticket,
        )
        assert_protected(reply)
        assert stack.store.check_ticket(match[1], A, BOTH).user_id == ONE

        async def refused(query, outcome):
            answer = await stack.navigate("/auth/callback" + query)
            assert (answer.status, answer.all("Set-Cookie")) == (404, [expired])
            assert stack.last_refusal() == ("auth_callback", outcome, None)
            event = stack.named("signin_refused")[-1]
            assert (event["user"], event["source"], event["outcome"]) == (None, A, outcome)

        for query in ("", "?", "?" + "x" * 4097, "?caf\xe9"):
            await refused(query, "wrong_route")
        stack.home.user = "u_nobody01"
        await refused("?code=x", "not_listed")
        stack.home.replies["/auth/callback"] = http_reply(403)
        await refused("?code=x", "home_refused")
        assert len(stack.named("ticket_made")) == 1

        stack.home.replies["/auth/callback"] = http_reply(500)
        answer = await stack.navigate("/auth/callback?code=x")
        assert (answer.status, answer.all("Set-Cookie")) == (503, [expired])
        stack.whitelist = None
        answer = await stack.navigate("/auth/callback?code=x")
        assert (answer.status, answer.all("Set-Cookie")) == (503, [expired])

    run(tmp_path, scenario)


def test_api_me(tmp_path):
    async def scenario(stack):
        for _ in range(40):  # every signed-out visit
            assert_refused(await stack.ask("/api/me", ("Cookie", "other=1")))
        assert (stack.events[1:], stack.sleeper.asked, stack.home.visits()) == ([], [], [])
        cookie, _ = stack.sign_in()
        reply = await stack.ask("/api/me", cookie=cookie)
        assert (reply.status, reply.all("Content-Type")) == (200, ["application/json"])
        assert stack.home.context() == {"source": A, "user": ONE}
        for bad in ("short", new_token(), f"{cookie}; __Host-gh_session={cookie}"):
            assert_refused(await stack.ask("/api/me", cookie=bad))
            assert stack.last_refusal() == ("api_me", "no_session", None)
        assert len(stack.named("request_refused")) == 3
        stack.home.replies["/api/me"] = http_reply(404)
        assert_refused(await stack.ask("/api/me", cookie=cookie))
        assert stack.last_refusal() == ("api_me", "home_not_found", ONE)

    run(tmp_path, scenario)


def test_session_routes_and_their_one_event(tmp_path):
    async def scenario(stack):
        cookie, record = stack.sign_in()
        reply = await stack.ask("/api/session", cookie=cookie)
        assert json.loads(reply.body) == {"csrf": record.csrf_token}
        assert_protected(reply)
        assert_refused(await stack.ask("/api/session"))
        assert stack.last_refusal() == ("api_session", "no_session", None)
        assert len(stack.named("request_refused")) == 1  # held back, then written once
        assert_refused(await post_end(stack, cookie, new_token()))
        assert stack.last_refusal() == ("api_session_end", "wrong_token", ONE)
        done = await post_end(stack, cookie, record.csrf_token)
        assert (done.status, done.body) == (200, b'{"ok":true}')
        assert done.all("Set-Cookie")[0].startswith("__Host-gh_session=; ")
        assert_refused(await stack.ask("/api/session", cookie=cookie))

    run(tmp_path, scenario)


async def post_end(stack, cookie, csrf, target="/api/session/end"):
    headers = [
        ("Origin", HOME),
        ("Gatehouse-CSRF", csrf),
        ("Content-Type", "application/json"),
    ]
    return await stack.ask(target, *headers, method="POST", cookie=cookie, body=b"{}")


# --- A session belongs to its device (GH-C4) -----------------------------------------------------


def test_session_from_another_device(tmp_path):
    async def scenario(stack):
        cookie, _ = stack.sign_in(ONE, ADDR_A)
        assert (await stack.ask("/", port="proxied", cookie=cookie)).status == 200
        for port, target, route in (
            ("home", "/api/me", "api_me"),
            ("home", "/api/session", "api_session"),
            ("proxied", "/", "proxied"),
        ):
            forged = ("X-Forwarded-For", ADDR_A)
            reply = await stack.ask(target, forged, port=port, cookie=cookie, address=ADDR_B)
            assert_refused(reply)
            assert stack.last_refusal() == (route, "session_other_device", ONE)
            event = stack.named("session_wrong_device")[-1]
            assert (event["user"], event["source"]) == (ONE, B)
        assert len(stack.one.seen) == 1

        # On a page open to anyone there is no refusal, but the alert all the same.
        assert (await stack.ask("/", cookie=cookie, address=ADDR_B)).status == 200
        assert stack.home.context() == {"source": B, "user": None}
        assert len(stack.named("session_wrong_device")) == 4
        assert len(stack.named("request_refused")) == 3
        assert (await stack.ask("/api/me", cookie=cookie)).status == 200

    run(tmp_path, scenario)


def test_new_device_is_reported_once(tmp_path):
    async def scenario(stack):
        for address in (ADDR_A, ADDR_A, ADDR_B):
            stack.sign_in(ONE, address)
        assert [event["source"] for event in stack.named("session_new_device")] == [A, B]
        stack.known_path.unlink()
        with pytest.raises(DeviceRecordsError):
            stack.sign_in(TWO)
        assert len(stack.named("session_started")) == 3

    run(tmp_path, scenario)


@pytest.mark.parametrize("target", ["/api/session/end", "/api/session/end-all"])
def test_sign_out_cuts_open_replies(tmp_path, target):
    async def scenario(stack):
        cookie, record = stack.sign_in(ONE)
        other, _ = stack.sign_in(TWO, ADDR_B)
        async with stack.stream(cookie, stack.one) as (_, reader):
            async with stack.stream(other, stack.two, ADDR_B) as (_, other_reader):
                assert (await post_end(stack, cookie, record.csrf_token, target)).status == 200
                await assert_cut(reader, stack.one)
                stack.two.more.put_nowait(b"on")
                assert await other_reader.readuntil(b"on\r\n") == b"2\r\non\r\n"

    run(tmp_path, scenario)


def test_removal_from_the_whitelist_cuts_open_replies(tmp_path):
    async def by_sweep(stack):
        stack.front.sweep()

    async def by_any_request(stack):
        await stack.ask("/", address=ADDR_B)

    async def by_background(stack):
        stack.front.start_background()

    async def loses_service(stack):
        stack.whitelist = whitelist_of(ONE, TWO, services=["other"])
        stack.front.sweep()

    for number, action in enumerate((by_sweep, by_any_request, by_background, loses_service)):

        async def scenario(stack, action=action):
            cookie, _ = stack.sign_in(ONE)
            async with stack.stream(cookie, stack.one) as (_, reader):
                stack.front.sweep()
                assert len(stack.front.open_replies) == 1
                stack.whitelist = whitelist_of(TWO)
                await action(stack)
                await assert_cut(reader, stack.one)
                assert len(stack.front.open_replies) == 0
            stack.whitelist = BOTH
            back = await stack.ask("/api/me", cookie=cookie)  # listed again: only a new session
            assert back.status == (200 if action is loses_service else 404)

        folder = tmp_path / str(number)
        folder.mkdir()
        run(folder, scenario)


def test_idle_session_ends_its_open_reply(tmp_path):
    async def scenario(stack):
        cookie, _ = stack.sign_in(ONE)
        async with stack.stream(cookie, stack.one) as (_, reader):
            stack.clock.now += 7200
            stack.front.sweep()
            await assert_cut(reader, stack.one)
        assert stack.named("session_ended")[-1]["outcome"] == "idle"

    run(tmp_path, scenario)


# --- Whose instance (GH-C8) ----------------------------------------------------------------------


def test_nothing_in_a_request_reaches_the_other_person(tmp_path):
    async def scenario(stack):
        cookie_one, _ = stack.sign_in(ONE, ADDR_A)
        cookie, _ = stack.sign_in(TWO, ADDR_B)
        host, port = stack.one.address
        forged = [
            ("X-SPM-User", ONE),
            ("Remote-User", ONE),
            ("Remote_User", ONE),
            ("Gatehouse-Context", "e30"),
            ("gatehouse-verified", ONE),
            ("Authorization", "Basic x"),
            ("X-Forwarded-For", ADDR_A),
            ("X-Real-IP", ADDR_A),
            ("Forwarded", f"for={ADDR_A}"),
            ("Proxy-Authorization", "x"),
            ("Connection", "keep-alive, Upgrade"),
            ("Upgrade", "websocket"),
            ("TE", "trailers"),
            ("X-Kept", "yes"),
        ]
        cookies = (
            f"session-1=a; __Host-gh_session={cookie};  __HOST-GH_ticket=t; "
            f"__Host-gh_attempt={ATTEMPT}; user={ONE}; theme=dark"
        )
        for target in ("/", f"/scripts/{ONE}/x.js?user={ONE}&upstream={host}:{port}"):
            reply = await stack.ask(
                target, *forged, ("Cookie", cookies), port="proxied", address=ADDR_B
            )
            assert (reply.status, reply.body) == (200, b"hello")
            seen = stack.two.seen[-1]
            assert seen.line == f"GET {target} HTTP/1.1"
            assert seen.names == {"host", "x-kept", "cookie", "connection"}
            assert seen.all("Cookie") == [f"session-1=a; user={ONE}; theme=dark"]
            assert seen.all("Connection") == ["close"]

        # The other person's session, sent from here or added to one's own, opens nothing.
        both = f"__Host-gh_session={cookie_one}; __Host-gh_session={cookie}"
        for sent in (f"__Host-gh_session={cookie_one}", both):
            assert_refused(
                await stack.ask("/", ("Cookie", sent), port="proxied", address=ADDR_B)
            )
        assert_refused(await stack.ask(f"http://{host}:{port}/", port="proxied", cookie=cookie,
                                       address=ADDR_B))  # fmt: skip
        assert (stack.one.seen, len(stack.two.seen)) == ([], 2)

    run(tmp_path, scenario)


def test_cookie_header_of_only_gatehouse_cookies_is_left_out(tmp_path):
    async def scenario(stack):
        cookie, _ = stack.sign_in()
        await stack.ask("/", port="proxied", cookie=cookie)
        assert stack.one.seen[-1].names == {"host", "connection"}

    run(tmp_path, scenario)


def test_proxied_checks_in_order(tmp_path):
    async def scenario(stack):
        async def post(*headers, target="/api/chats/save", **kwargs):
            return await stack.ask(
                target, *headers, port="proxied", method="POST", body=b'{"a":1}', **kwargs
            )

        cookie, _ = stack.sign_in()
        assert_refused(await post(target="/api/other"))
        assert stack.last_refusal() == ("none", "wrong_route", None)
        assert_refused(await post())
        assert stack.last_refusal() == ("proxied", "no_session", None)
        for origin in ([], [("Origin", HOME)], [("Origin", "null")], [("Origin", STORIES)] * 2):
            assert_refused(await post(*origin, cookie=cookie))
            assert stack.last_refusal() == ("proxied", "wrong_origin", ONE)
        assert stack.one.seen == []
        assert (await post(("Origin", STORIES), cookie=cookie)).status == 200
        assert stack.one.seen[-1].body == b'{"a":1}'
        stack.whitelist = whitelist_of(ONE, services=["other"])
        assert_refused(await post(cookie=cookie))
        assert stack.last_refusal() == ("proxied", "no_service", ONE)
        stack.whitelist = whitelist_of(TWO)
        assert_refused(await post(("Origin", STORIES), cookie=cookie))
        assert stack.last_refusal() == ("proxied", "not_listed", ONE)

    run(tmp_path, scenario)


def test_two_people_cannot_share_an_instance():
    common = {
        "home_origin": HOME,
        "confirm_origin": CONFIRM,
        "proxied_service": "stories",
        "allowlist": ProxiedAllowlist([]),
    }
    same = ("127.0.0.1", 8001)
    with pytest.raises(ValueError, match="share"):
        FrontConfig(proxied_origin=STORIES, user_upstreams={ONE: same, TWO: same}, **common)
    with pytest.raises(ValueError, match="origin"):
        FrontConfig(proxied_origin=HOME, user_upstreams={}, **common)


# --- Paths and streaming (GH-C9) -----------------------------------------------------------------


def test_allowlist_paths():
    routes = ProxiedAllowlist(
        [("GET", "/"), ("GET", "/version"), ("POST", "/api/save")],
        ["/scripts/", "/User%20Avatars/"],
    )
    for path in ("/", "/version", "/scripts/a.js", "/scripts/a%20b.js", "/scripts/%C3%A9.js",
                 "/User%20Avatars/a.png", "/scripts/a..b", "/scripts/"):  # fmt: skip
        assert routes.allows("GET", path), path
    for path in ("/scripts", "/Scripts/a.js", "/other", "/scripts/%2f", "/scripts/%2Fx",
                 "/scripts/%5c", "/scripts/%00", "/scripts/%1f", "/scripts/%0A", "/scripts/%7F",
                 "/scripts/%252f", "/scripts/../x", "/scripts/%2e%2E/x", "/scripts/.%2e",
                 "/scripts/./x", "/scripts//x", "/scripts\\x", "/scripts/a\\b", "/scripts/%",
                 "/scripts/%2", "/scripts/%+1", "/scripts/%zz", "/scripts/a\x01", "/scripts/\xe9",
                 "/scripts/a#b", "scripts/a", "", "//", "/User Avatars/a.png"):  # fmt: skip
        assert not routes.allows("GET", path), path
    assert routes.allows("POST", "/api/save")
    for method, path in (("POST", "/api/save/"), ("POST", "/api/%73ave"), ("POST", "/api/Save"),
                         ("POST", "/api//save"), ("POST", "/scripts/a.js"), ("HEAD", "/version"),
                         ("PUT", "/api/save"), ("post", "/api/save")):  # fmt: skip
        assert not routes.allows(method, path), path


def test_allowlist_file():
    routes = ProxiedAllowlist.from_json(STFRONT_ALLOWLIST.read_bytes())
    assert routes.allows("POST", "/api/chats/save")
    assert routes.allows("GET", "/User%20Avatars/a.png")
    for bad in (b"{}", b"[]", b'{"sillytavern": 1}', b"nonsense"):
        with pytest.raises(ValueError, match=r"allowlist|JSON"):
            ProxiedAllowlist.from_json(bad)
    for exact, prefixes in (
        ([("POST", "/a%20b")], []),
        ([("POST", "/a/")], []),
        ([("GET", "a")], []),
        ([], ["/"]),
        ([], ["/a"]),
        ([], ["/a/../"]),
    ):
        with pytest.raises(ValueError, match="allowlist"):
            ProxiedAllowlist(exact, prefixes)


def test_paths_over_tcp(tmp_path):
    async def scenario(stack):
        stack.sleeper.gate.set()
        cookie, _ = stack.sign_in()
        good = "/scripts/a%20b.js?v=%2f..%00&x=//"
        assert (await stack.ask(good, port="proxied", cookie=cookie)).status == 200
        assert stack.one.seen[-1].line == f"GET {good} HTTP/1.1"
        for bad in ("/scripts/a%2fb", "/scripts/%5c", "/scripts/%00", "/scripts/..%2f", "/x"):
            assert_refused(await stack.ask(bad, port="proxied", cookie=cookie))
            assert stack.last_refusal() == ("none", "wrong_route", None)
        assert len(stack.one.seen) == 1

    run(tmp_path, scenario)


def test_streaming_is_unbuffered_and_cookies_are_dropped(tmp_path):
    async def scenario(stack):
        cookie, _ = stack.sign_in()
        async with stack.stream(cookie, stack.one) as (head, reader):
            assert head.status == 200
            assert head.all("Transfer-Encoding") == ["chunked"]
            assert head.all("Connection") == ["close"]
            assert head.all("Set-Cookie") == ["session-1=kept; Path=/"]
            assert head.all("Gatehouse-Verified") == []
            for number in range(5):  # each piece is here before the next one is sent
                stack.one.more.put_nowait(b"piece %d" % number)
                piece = await asyncio.wait_for(reader.readuntil(b"\r\n"), 5)
                assert piece == b"7\r\n"
                assert await reader.readuntil(b"\r\n") == b"piece %d\r\n" % number
            stack.one.more.put_nowait(b"")
            assert await reader.read() == b"0\r\n\r\n"
        await until(lambda: len(stack.front.open_replies) == 0)

    run(tmp_path, scenario)


def test_large_bodies_both_ways(tmp_path):
    async def scenario(stack):
        cookie, _ = stack.sign_in()
        body = os.urandom(3_000_000)
        stack.one.reply = http_reply(200, [], body)
        origin = ("Origin", STORIES)
        reply = await stack.ask(
            "/api/chats/save", origin, port="proxied", method="POST", cookie=cookie, body=body
        )
        assert stack.one.seen[-1].body == body
        assert reply.body == body
        # Refused before the body is read: the answer still arrives.
        part = body[:400000]
        reply = await stack.ask("/api/chats/save", port="proxied", method="POST", body=part)
        assert_refused(reply)

    run(tmp_path, scenario)


def test_bytes_beyond_a_streamed_body(tmp_path):
    async def scenario(stack):
        cookie, _ = stack.sign_in()
        headers = [
            ("Host", STORIES_HOST),
            ("Origin", STORIES),
            ("Cookie", f"__Host-gh_session={cookie}"),
            ("Content-Length", "300000"),
        ]
        raw = raw_request("POST", "/api/chats/save", headers, b"x" * 300001)
        reply = await stack.send("proxied", raw)
        assert reply is None or reply.status == 404
        assert stack.last_refusal()[1] == "bad_framing"
        assert stack.one.seen == []  # never got a whole request

    run(tmp_path, scenario)


@pytest.mark.parametrize(
    "raw",
    [
        b"",
        b"nonsense\r\n\r\n",
        b"HTTP/1.1 101 Switching\r\n\r\n",
        b"HTTP/1.1 200 OK\r\nX: a\nSet-Cookie: __Host-gh_session=x\r\n\r\n",
        b"HTTP/1.1 200 OK\r\nSet-Cookie:\r\n __Host-gh_session=x\r\n\r\n",
        b"HTTP/1.1 200 OK\r\nSet-Cookie : __Host-gh_session=x\r\n\r\n",
        b"HTTP/1.1 200 OK\r\nContent-Length: 1\r\nTransfer-Encoding: chunked\r\n\r\n",
        b"HTTP/1.1 200 OK\r\nContent-Length: 1\r\nContent-Length: 2\r\n\r\nx",
        b"HTTP/1.1 200 OK\r\nX: " + b"a" * 200000,
    ],
    ids=lambda raw: f"{len(raw)}_bytes",
)
def test_malformed_service_reply(tmp_path, raw):
    async def scenario(stack):
        cookie, _ = stack.sign_in()
        stack.one.reply = raw
        assert_unavailable(await stack.ask("/", port="proxied", cookie=cookie))

    run(tmp_path, scenario)


def test_service_down_or_silent(tmp_path):
    async def scenario(stack):
        cookie, _ = stack.sign_in()
        async with stack.stream(cookie, stack.one) as (_, reader):
            await assert_cut(reader, stack.one)  # silent for too long
        await stack.one.stop()
        assert_unavailable(await stack.ask("/", port="proxied", cookie=cookie))
        assert stack.named("request_refused") == []

    run(tmp_path, scenario, timeouts=FrontTimeouts(silence_s=0.1))


# --- When something is missing (GH-C10) ----------------------------------------------------------


async def assert_all_ports_unavailable(stack, cookie=None):
    for port, target in (("home", "/"), ("home", "/api/me"), ("home", "/x"), ("proxied", "/")):
        assert_unavailable(await stack.ask(target, port=port, cookie=cookie))
    page = await stack.navigate("/")
    assert (page.status, page.all("Content-Type")) == (503, ["text/html; charset=utf-8"])


def test_home_stops_and_returns(tmp_path):
    async def scenario(stack):
        cookie, _ = stack.sign_in()
        async with stack.stream(cookie, stack.one) as (_, reader):
            await stack.home.stop()
            stack.clock.now += 9.9
            await stack.health.poll()
            assert_unavailable(await stack.ask("/"))  # `home` didn't answer this one
            assert (await stack.ask("/", port="proxied", cookie=cookie)).status == 200
            assert stack.named("home_unavailable") == []
            stack.clock.now += 0.1
            await assert_all_ports_unavailable(stack, cookie)
            assert len(stack.named("home_unavailable")) == 1
            stack.front.sweep()
            stack.one.more.put_nowait(b"on")  # what is open goes on
            assert await reader.readuntil(b"on\r\n") == b"2\r\non\r\n"
            assert len(stack.front.open_replies) == 1
        Path(stack.home.path).unlink(missing_ok=True)
        await stack.home.start()
        await stack.health.poll()
        assert (await stack.ask("/api/me", cookie=cookie)).status == 200
        assert len(stack.named("home_available")) == 2
        assert stack.named("request_refused") == []

    run(tmp_path, scenario)


def test_before_the_first_good_answer(tmp_path):
    async def scenario(stack):
        await assert_all_ports_unavailable(stack)
        stack.home.healthy = False
        assert await stack.health.poll() is False
        await assert_all_ports_unavailable(stack)
        stack.home.healthy = True
        await stack.health.poll()
        assert (await stack.ask("/")).status == 200

    run(tmp_path, scenario, poll=False)


def test_unreadable_whitelist_refuses_all_and_cuts(tmp_path):
    async def scenario(stack):
        cookie, _ = stack.sign_in()
        async with stack.stream(cookie, stack.one) as (_, reader):
            stack.whitelist = None
            stack.front.sweep()
            await assert_cut(reader, stack.one)
        await assert_all_ports_unavailable(stack, cookie)
        assert [event["outcome"] for event in stack.named("records_unavailable")] == ["whitelist"]
        stack.whitelist = BOTH
        assert (await stack.ask("/api/me", cookie=cookie)).status == 200
        assert stack.named("request_refused") == []

    run(tmp_path, scenario)


@pytest.mark.parametrize("name", ["key_path", "known_path"])
@pytest.mark.parametrize("damage", ["missing", "damaged"])
def test_device_records_missing_or_damaged(tmp_path, name, damage):
    async def scenario(stack):
        cookie, _ = stack.sign_in()
        path = getattr(stack, name)
        good = path.read_bytes()
        async with stack.stream(cookie, stack.one) as (_, reader):
            if damage == "missing":
                path.unlink()
            else:
                path.write_text("nonsense")
            stack.front.sweep()
            await assert_all_ports_unavailable(stack, cookie)
            assert len(stack.front.open_replies) == 1
            stack.one.more.put_nowait(b"on")
            await reader.readuntil(b"on\r\n")
        assert [event["outcome"] for event in stack.named("records_unavailable")] == ["devices"]
        if name == "key_path":
            # Without the key there is no `source` to write, so no refusal is written either.
            bad = raw_request("GET", "/", [("Host", HOME_HOST), ("Expect", "x")])
            assert_unavailable(await stack.send("home", bad))
            assert await stack.send("home", b"nonsense\r\n\r\n") is None
            assert stack.named("request_refused") == []
        assert path.exists() == (damage == "damaged")
        path.write_bytes(good)
        path.chmod(0o600)
        assert (await stack.ask("/api/me", cookie=cookie)).status == 200

    run(tmp_path, scenario)


# --- Guessing (GH-C15) ---------------------------------------------------------------------------


def test_a_guessing_device_is_slowed_and_nobody_else(tmp_path):
    async def scenario(stack):
        cookie, _ = stack.sign_in(ONE, ADDR_A)

        def guess(number):
            forged = ("X-Forwarded-For", f"10.0.0.{number}")
            return stack.ask(f"/guess{number}", forged)

        for number in range(30):
            assert_refused(await guess(number))
        assert stack.sleeper.asked == []

        slowed = [asyncio.create_task(guess(number)) for number in range(5)]
        await until(lambda: stack.sleeper.waiting == 5)
        assert stack.sleeper.asked == [5.0] * 5
        [event] = stack.named("device_limited")
        assert (event["source"], event["count"]) == (A, 31)
        assert len(stack.named("request_refused")) == 30  # written when answered

        # Its sign-in steps wait among the same 8, before `home` hears of them.
        slowed += [asyncio.create_task(stack.navigate("/auth/start"))]
        slowed += [asyncio.create_task(stack.navigate("/auth/callback?code=x")) for _ in range(2)]
        await until(lambda: stack.sleeper.waiting == 8)
        assert stack.home.visits() == []
        for target in ("/guess", "/auth/start", "/auth/callback?code=x"):
            assert await stack.navigate(target) is None
        assert await stack.ask("/", port="proxied") is None  # all ports together

        # A valid session from the slowed device works, and a signed-out page visit too.
        assert (await stack.ask("/", port="proxied", cookie=cookie)).status == 200
        assert (await stack.ask("/")).status == 200
        assert_refused(await stack.ask("/api/me"))

        # Another person on another device signs in and works as normal.
        start = await stack.navigate("/auth/start", address=ADDR_B)
        assert start.status == 303
        stack.home.user = TWO
        assert (await stack.navigate("/auth/callback?code=x", address=ADDR_B)).status == 303
        other, _ = stack.sign_in(TWO, ADDR_B)
        reply = await stack.ask("/", port="proxied", cookie=other, address=ADDR_B)
        assert reply.status == 200
        assert_refused(await stack.ask("/typo", address=ADDR_B))
        assert len(stack.sleeper.asked) == 8

        stack.sleeper.gate.set()
        replies = await asyncio.gather(*slowed)
        assert [reply.status for reply in replies] == [404] * 5 + [303] * 3
        assert len({reply.raw for reply in replies[:5]}) == 1  # the same answer, only later
        assert len(stack.named("device_limited")) == 1

    run(tmp_path, scenario, max_connections_per_source=16)


def test_a_held_callback_waits_once(tmp_path):
    async def scenario(stack):
        stack.home.replies["/auth/callback"] = http_reply(403)
        stack.sleeper.gate.set()
        for _ in range(31):
            await stack.ask("/x")
        assert stack.sleeper.asked == [5.0]
        assert (await stack.navigate("/auth/callback?code=x")).status == 404
        assert stack.sleeper.asked == [5.0] * 2
        assert stack.last_refusal() == ("auth_callback", "home_refused", None)

    run(tmp_path, scenario)


def test_a_burst_over_many_devices_alerts_and_slows_nobody(tmp_path):
    async def scenario(stack):
        for number in range(299):
            await stack.ask("/x", address=f"127.0.1.{number % 200 + 1}")
        assert stack.named("refusal_burst") == []
        for _ in range(5):
            assert_refused(await stack.ask("/x", address=ADDR_B))
        [event] = stack.named("refusal_burst")
        assert event["count"] == 300
        assert (stack.sleeper.asked, stack.named("device_limited")) == ([], [])
        assert len(stack.named("request_refused")) == 304

    run(tmp_path, scenario)


# --- What slices 4 and 5 plug in -----------------------------------------------------------------


def test_hooks(tmp_path):
    fine = {"keys": True}

    def check_keys():
        if not fine["keys"]:
            raise OSError("missing")

    async def confirm(exchange):
        exchange.route = "signin_begin"
        if exchange.head.path == "/fail":
            raise AnswerError("start_again", "challenge_invalid", ONE)
        return json_response(200, {"got": exchange.body.decode()}, "confirm")

    async def api_key(_exchange):
        return json_response(200, {"state": "none"}, "home")

    hooks = FrontHooks(
        confirm_site=confirm,
        home_routes={("GET", "/api/key"): ("api_key", api_key)},
        record_checks={"keys": check_keys},
    )

    async def scenario(stack):
        with pytest.raises(ValueError, match="handler"):
            await stack.front.listen("api", ADDR_A, 0)
        stack.ports["confirm"] = await stack.front.listen("confirm", ADDR_A, 0)
        assert (await stack.ask("/api/key")).body == b'{"state":"none"}'
        host = ("Host", CONFIRM.removeprefix("https://"))
        body = [host, ("Content-Length", "2")]
        reply = await stack.send("confirm", raw_request("POST", "/x", body, b"{}"))
        assert (reply.status, reply.body) == (200, b'{"got":"{}"}')
        reply = await stack.send("confirm", raw_request("GET", "/fail", [host]))
        assert (reply.status, reply.body) == (403, b'{"error":"start_again"}')
        assert stack.last_refusal() == ("signin_begin", "challenge_invalid", ONE)
        assert (await stack.ask("/", port="confirm")).status == 404  # wrong host

        cookie, _ = stack.sign_in()
        async with stack.stream(cookie, stack.one):
            fine["keys"] = False
            stack.front.sweep()
            assert len(stack.front.open_replies) == 1  # only API replies hang on the keys
            assert_unavailable(await stack.ask("/"))
        assert [event["outcome"] for event in stack.named("records_unavailable")] == ["keys"]

    run(tmp_path, scenario, hooks=hooks)
    with pytest.raises(ValueError, match="record"):
        FrontHooks(record_checks={"other": check_keys})


def test_a_fault_in_a_handler_lets_nobody_in(tmp_path, caplog, capsys):
    async def broken(_exchange):
        raise RuntimeError(PHRASE)

    hooks = FrontHooks(home_routes={("GET", "/api/key"): ("api_key", broken)})

    async def scenario(stack):
        assert_unavailable(await stack.ask("/api/key"))

    with caplog.at_level(logging.DEBUG):
        run(tmp_path, scenario, hooks=hooks)
    assert PHRASE not in caplog.text + "".join(capsys.readouterr())


def test_one_address_family(tmp_path):
    async def scenario(stack):
        with pytest.raises(ValueError, match="address"):
            await stack.front.listen("home", "localhost", 0)
        if socket.has_ipv6 and Path("/proc/net/if_inet6").exists():
            port = await stack.front.listen("home", "::", 0)
            with pytest.raises(OSError):
                await asyncio.open_connection("127.0.0.1", port)

    run(tmp_path, scenario)


# --- Nothing private in the logs (GH-C13) --------------------------------------------------------


def test_nothing_private_is_logged(tmp_path, caplog, capsys):
    kept = {}

    async def scenario(stack):
        cookie, record = stack.sign_in()
        secret = f"__Host-gh_session={cookie}; __Host-gh_attempt={ATTEMPT}; note=c4n4ry"
        canary = [("Cookie", secret), ("Authorization", "Bearer c4n4ry"), ("X-Note", PHRASE)]
        ticket = await stack.navigate("/auth/callback?code=c4n4ry", *canary)
        stack.one.reply = http_reply(200, [("X-Note", PHRASE)], PHRASE.encode())
        await stack.ask("/scripts/c4n4ry?q=c4n4ry", *canary, port="proxied")
        body = json.dumps({"mes": PHRASE}).encode()
        for origin in (STORIES, "https://c4n4ry.example"):
            await stack.ask("/api/chats/save", ("Origin", origin), *canary, port="proxied",
                            method="POST", body=body)  # fmt: skip
        await stack.ask("/c4n4ry", *canary)
        await stack.ask("/api/me", *canary, address=ADDR_B)
        await stack.send("home", b"c4n4ry\r\n\r\n")
        stack.home.replies["/"] = http_reply(200, [("X-Note", PHRASE)], PHRASE.encode())
        await stack.ask("/", *canary)
        stack.home.replies["/auth/callback"] = http_reply(403)
        await stack.navigate("/auth/callback?code=c4n4ry", *canary)
        async with stack.stream(cookie, stack.one):
            stack.whitelist = whitelist_of(TWO)
            stack.front.sweep()
        stack.key_path.write_text("c4n4ry")
        await stack.ask("/", *canary)
        kept["lines"] = "".join(stack.lines)
        kept["secrets"] = [cookie, record.csrf_token, ticket.all("Set-Cookie")[0][17:60]]
        for thing in (stack.front, stack.devices, stack.client, record):
            kept["lines"] += repr(thing)

    with caplog.at_level(logging.DEBUG):
        run(tmp_path, scenario)
    assert "request_refused" in kept["lines"]
    captured = capsys.readouterr()
    assert captured.out == captured.err == ""
    everything = kept["lines"] + caplog.text
    for secret in (*kept["secrets"], KEY_HEX, ADDR_A, ADDR_B, ATTEMPT, "c4n4ry", "CANARY",
                   "canary", "@example.com"):  # fmt: skip
        assert secret not in everything


def test_front_modules_never_print_or_log():
    for name in ("framing", "devices", "limits", "home_channel", "front_server"):
        text = (GATEHOUSE / "src" / "gatehouse" / f"{name}.py").read_text("utf-8")
        assert re.search(r"\bprint\(|\blogging\b|traceback", text) is None
