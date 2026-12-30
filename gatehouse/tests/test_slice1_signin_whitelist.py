"""Slice 1, offline: GH-C1, GH-C2, GH-C13 and GH-C14, and the contract's sample messages.

Google is played by `FakeGoogle` behind an httpx mock transport. No network, account or email.
"""

from __future__ import annotations

import asyncio
import base64
import copy
import hashlib
import hmac
import json
import logging
import os
import re
import stat
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import parse_qs, parse_qsl, urlencode, urlsplit

import httpx
import pytest
from cryptography.hazmat.primitives.asymmetric.padding import PKCS1v15
from cryptography.hazmat.primitives.asymmetric.rsa import generate_private_key
from cryptography.hazmat.primitives.hashes import SHA256

from gatehouse import google_ids as google_ids_module
from gatehouse import google_oidc, home_auth
from gatehouse import whitelist as whitelist_module
from gatehouse.auth_provider import (
    AttemptInvalidError,
    AuthStartResult,
    RateLimitedError,
    VerifiedIdentity,
)
from gatehouse.events import HOME_OUTCOMES, EventLogger
from gatehouse.google_ids import GoogleIdsError, GoogleIdStore
from gatehouse.google_oidc import GoogleOidcConfig, GoogleOidcProvider
from gatehouse.home_auth import HomeAuthHandler, HomeResponse
from gatehouse.whitelist import WhitelistError, load_whitelist, parse_whitelist

GATEHOUSE = Path(__file__).resolve().parents[1]
EXAMPLES = json.loads((GATEHOUSE / "contract" / "examples.json").read_text("utf-8"))

SOURCE_A = "a" * 64
SOURCE_B = "b" * 64
WALL_START = 1_767_225_600.0  # 2026-01-01T00:00:00Z

CLIENT_ID = "client-id.apps.example.com"
CLIENT_SECRET = "CANARYclientsecret"
REDIRECT_URI = "https://gatehouse.example.com:8443/auth/callback"
ACCESS_TOKEN = "CANARYaccesstoken"
SECRET_PHRASE = "CANARY the owl sings at noon"
SUB = "CANARYsub1001"
EMAIL = "canary.person@gmail.com"

KEY = generate_private_key(public_exponent=65537, key_size=2048)
OTHER_KEY = generate_private_key(public_exponent=65537, key_size=2048)

GMAIL_WHITELIST = {
    "version": 1,
    "services": [
        {"id": "spm", "name": "SPM", "kind": "keyed_api", "url": "https://gh.example.com:8445/v1"},
        {"id": "agent", "name": "Agent", "kind": "link", "url": "https://agent.example.com/"},
    ],
    "users": [
        {
            "id": "u_sample01",
            "email": EMAIL,
            "name": "Sample One",
            "services": ["spm", "agent"],
            "two_step_confirmed": "2026-01-01",
        },
        {
            "id": "u_sample02",
            "email": "two@workspace.example.com",
            "name": "Sample Two",
            "services": ["spm"],
            "two_step_confirmed": "2026-01-01",
        },
    ],
}


def b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def context(source: object = SOURCE_A, user: object = None) -> tuple[str, str]:
    raw = json.dumps({"source": source, "user": user}).encode()
    return ("Gatehouse-Context", b64(raw))


class Clock:
    """Both clocks. Time moves only when a test says so."""

    def __init__(self) -> None:
        self.passed = 0.0

    def monotonic(self) -> float:
        return 5.0 + self.passed

    def wall(self) -> float:
        return WALL_START + self.passed


def make_token(claims: object, *, key=KEY, header: dict | None = None) -> str:
    head = b64(json.dumps(header or {"alg": "RS256", "kid": "k1"}).encode())
    signing_input = f"{head}.{b64(json.dumps(claims).encode())}"
    return f"{signing_input}.{b64(key.sign(signing_input.encode(), PKCS1v15(), SHA256()))}"


class FakeGoogle:
    """The consent page, the token endpoint and the key endpoint."""

    def __init__(self, clock: Clock) -> None:
        self.clock = clock
        self.kid = "k1"
        self.sub = SUB
        self.email = EMAIL
        self.claims: dict[str, object] = {}  # overrides; None removes the claim
        self.make_id_token = lambda claims: make_token(
            claims, header={"alg": "RS256", "kid": self.kid}
        )
        self.jwks_headers: list[tuple[str, str]] = [("Cache-Control", "public, max-age=1000")]
        self.jwks_fetches = 0
        self.override = None  # async callable(request) -> Response | None
        self.grants: dict[str, dict[str, str]] = {}
        self.forms: list[dict[str, str]] = []
        self.id_tokens: list[str] = []

    def consent(self, location: str) -> dict[str, str]:
        """What the browser brings back after the person agrees."""
        asked = dict(parse_qsl(urlsplit(location).query))
        code = f"CANARYcode{len(self.grants)}"
        self.grants[code] = asked
        return {"state": asked["state"], "code": code}

    async def __call__(self, request: httpx.Request) -> httpx.Response:
        if self.override is not None:
            response = await self.override(request)
            if response is not None:
                return response
        if str(request.url) == "https://oauth2.googleapis.com/token":
            return self._token(request)
        assert str(request.url) == "https://www.googleapis.com/oauth2/v3/certs"
        assert request.method == "GET"
        self.jwks_fetches += 1
        numbers = KEY.public_key().public_numbers()
        jwk = {"kty": "RSA", "kid": self.kid, "alg": "RS256", "use": "sig"}
        jwk["n"] = b64(numbers.n.to_bytes(256, "big"))
        jwk["e"] = b64(numbers.e.to_bytes(3, "big"))
        return httpx.Response(200, headers=self.jwks_headers, json={"keys": [jwk]})

    def _token(self, request: httpx.Request) -> httpx.Response:
        assert request.method == "POST"
        pairs = parse_qsl(request.content.decode("ascii"), strict_parsing=True)
        form = dict(pairs)
        assert len(pairs) == len(form)
        self.forms.append(form)
        asked = self.grants.pop(form["code"], None)
        if asked is None:
            return httpx.Response(400, json={"error": "invalid_grant"})
        # PKCE: the verifier must hash to the challenge sent at the start.
        challenge = b64(hashlib.sha256(form["code_verifier"].encode()).digest())
        assert challenge == asked["code_challenge"]
        now = self.clock.wall()
        claims = {
            "iss": "https://accounts.google.com",
            "aud": CLIENT_ID,
            "azp": CLIENT_ID,
            "sub": self.sub,
            "email": self.email,
            "email_verified": True,
            "name": SECRET_PHRASE,
            "nonce": asked["nonce"],
            "iat": now,
            "exp": now + 3600,
        }
        claims.update(self.claims)
        claims = {name: value for name, value in claims.items() if value is not None}
        id_token = self.make_id_token(claims)
        self.id_tokens.append(id_token)
        return httpx.Response(200, json={"access_token": ACCESS_TOKEN, "id_token": id_token})


COOKIE_RE = re.compile(
    r"__Host-gh_attempt=[A-Za-z0-9_-]{43}; Path=/; Max-Age=(?:[1-9]|[1-9][0-9]|[1-5][0-9]{2}|600); "
    r"Secure; HttpOnly; SameSite=Lax"
)


def conforms(route: str, status: int, headers: list, body: bytes) -> bool:
    """CONTRACT.md 2.3 for slice 1's routes, written apart from the code under test."""
    names = [name for name, _ in headers]
    values = dict(headers)
    if len(set(names)) != len(names) or values.pop("Content-Length", None) != str(len(body)):
        return False
    if (route, status) == ("internal_health", 200):
        return body == b'{"ok":true}' and values == {"Content-Type": "application/json"}
    if body:
        return False
    if (route, status) == ("auth_start", 303):
        location = values.pop("Location", "")
        cookie = values.pop("Set-Cookie", None)
        if (
            values
            or len(location) > 4096
            or "#" in location
            or (cookie is not None and COOKIE_RE.fullmatch(cookie) is None)
        ):
            return False
        base, sep, query = location.partition("?")
        if sep != "?" or base != "https://accounts.google.com/o/oauth2/v2/auth":
            return False
        parts = query.split("&")
        if len(parts) != 9:
            return False
        parsed = {}
        for part in parts:
            k, eq, v = part.partition("=")
            if eq != "=" or k in parsed or not re.fullmatch(r"[a-z_]+", k):
                return False
            parsed[k] = v
        tok = r"[A-Za-z0-9_-]{43}"
        return (
            parsed.get("response_type") == "code"
            and parsed.get("client_id") in (CLIENT_ID, "client-sample.apps.googleusercontent.com")
            and parsed.get("redirect_uri")
            in (
                "https%3A%2F%2Fgatehouse.example.com%3A8443%2Fauth%2Fcallback",
                "https%3A%2F%2Fhome.example.com%2Fauth%2Fcallback",
            )
            and parsed.get("scope") == "openid+email+profile"
            and re.fullmatch(tok, parsed.get("state", "")) is not None
            and re.fullmatch(tok, parsed.get("nonce", "")) is not None
            and re.fullmatch(tok, parsed.get("code_challenge", "")) is not None
            and parsed.get("code_challenge_method") == "S256"
            and parsed.get("prompt") == "select_account"
        )
    if (route, status) == ("auth_callback", 200):
        verified = values.pop("Gatehouse-Verified", "")
        return not values and re.fullmatch(r"u_[a-z0-9]{8}", verified) is not None
    allowed = {("auth_start", 429), ("auth_callback", 403), ("internal_health", 503)}
    return (route, status) in allowed and not values


ROUTES = {
    "/auth/start": "auth_start",
    "/auth/callback": "auth_callback",
    "/internal/health": "internal_health",
}
REFUSED = HomeResponse(403, [("Content-Length", "0")], b"")
BAD_REQUEST = HomeResponse(400, [("Content-Length", "0")], b"")


class Home:
    """The handler with its files in a temporary folder. Checks every reply it gives."""

    def __init__(self, folder: Path) -> None:
        self.clock = Clock()
        self.google = FakeGoogle(self.clock)
        self.whitelist_path = folder / "whitelist.json"
        self.ids_path = folder / "google_ids.jsonl"
        self.set_whitelist(GMAIL_WHITELIST)
        self.ids_path.touch()
        self.lines: list[str] = []
        self.replies: list[HomeResponse] = []
        self.provider = self.new_provider()
        self.handler = self.new_handler(self.provider)

    def set_whitelist(self, document: object) -> None:
        self.whitelist_path.write_text(json.dumps(document), "utf-8")

    def new_provider(self, **options) -> GoogleOidcProvider:
        return GoogleOidcProvider(
            GoogleOidcConfig(CLIENT_ID, CLIENT_SECRET, REDIRECT_URI),
            transport=httpx.MockTransport(self.google),
            clock=self.clock.monotonic,
            wall_clock=self.clock.wall,
            **options,
        )

    def new_handler(self, provider) -> HomeAuthHandler:
        return HomeAuthHandler(
            provider=provider,
            whitelist_path=self.whitelist_path,
            google_ids=GoogleIdStore(self.ids_path),
            events=EventLogger(self.lines.append, wall_clock=self.clock.wall),
        )

    def use(self, provider) -> None:
        self.provider = provider
        self.handler = self.new_handler(provider)

    @property
    def events(self) -> list[dict]:
        return [json.loads(line) for line in self.lines]

    @property
    def last(self) -> dict:
        """The last event without its time."""
        return {name: value for name, value in self.events[-1].items() if name != "time"}

    def request(self, path: str, query: str = "", headers: list | None = None) -> HomeResponse:
        headers = [context()] if headers is None else headers
        reply = asyncio.run(self.handler.handle_request("GET", path, query, headers))
        assert conforms(ROUTES[path], reply.status, reply.headers, reply.body), reply
        self.replies.append(reply)
        return reply

    def start(self, source: str = SOURCE_A) -> SimpleNamespace:
        """Press the sign-in link and agree at Google."""
        reply = self.request("/auth/start", headers=[context(source)])
        assert reply.status == 303
        headers = dict(reply.headers)
        return SimpleNamespace(
            source=source,
            location=headers["Location"],
            cookie=headers["Set-Cookie"].partition(";")[0],
            params=self.google.consent(headers["Location"]),
        )

    def finish(self, attempt, *, query=None, source=None, cookies=None) -> HomeResponse:
        """Come back from Google, with any part replaced."""
        cookies = [attempt.cookie] if cookies is None else cookies
        return self.request(
            "/auth/callback",
            urlencode(attempt.params) if query is None else query,
            [context(source or attempt.source), *(("Cookie", cookie) for cookie in cookies)],
        )

    def sign_in(self, source: str = SOURCE_A) -> HomeResponse:
        return self.finish(self.start(source))

    def assert_refused(self, reply: HomeResponse, outcome: str, user=None, source=SOURCE_A) -> None:
        assert reply == REFUSED
        assert self.last == {
            "event": "signin_check_failed",
            "user": user,
            "source": source,
            "outcome": outcome,
        }


def assert_verified(reply: HomeResponse, user: str = "u_sample01") -> None:
    assert reply == HomeResponse(200, [("Content-Length", "0"), ("Gatehouse-Verified", user)], b"")


@pytest.fixture
def writable_ok(monkeypatch):
    """Files in a test's folder always belong to the tester, so only here this check is off."""
    monkeypatch.setattr(whitelist_module, "ensure_not_writable", lambda path, st: None)


@pytest.fixture
def home(tmp_path, writable_ok) -> Home:
    return Home(tmp_path)


# --- The contract's samples ----------------------------------------------------------------------


def test_example_whitelist_is_valid(tmp_path, writable_ok):
    path = tmp_path / "whitelist.json"
    path.write_text(json.dumps(EXAMPLES["whitelist_valid"]), "utf-8")
    loaded = load_whitelist(path)
    assert list(loaded.users) == ["u_sample01", "u_sample02"]
    assert loaded.users["u_sample02"].services == ("stories", "spm", "agent")
    assert loaded.user_by_email("ONE@example.com") is loaded.users["u_sample01"]


def test_example_count():
    assert len(EXAMPLES["whitelist_invalid"]) == 12


@pytest.mark.parametrize("sample", EXAMPLES["whitelist_invalid"], ids=lambda sample: sample["name"])
def test_example_whitelist_is_invalid(tmp_path, writable_ok, sample):
    path = tmp_path / "whitelist.json"
    path.write_text(json.dumps(sample["whitelist"]), "utf-8")
    with pytest.raises(WhitelistError):
        load_whitelist(path)


SLICE1_REPLIES = [item for item in EXAMPLES["home_replies"] if item["route"] in ROUTES.values()]


@pytest.mark.parametrize("sample", SLICE1_REPLIES, ids=lambda sample: sample["name"])
def test_reply_checker_agrees_with_examples(sample):
    reply = sample["reply"]
    result = conforms(sample["route"], reply["status"], reply["headers"], reply["body"].encode())
    assert result is sample["accepted"]


@pytest.mark.parametrize("sample", EXAMPLES["contexts"])
def test_example_contexts_are_accepted(home, sample):
    assert home.request("/auth/start", headers=[context(**sample)]).status == 303


HOME_EVENTS = (
    "signin_started",
    "signin_limited",
    "signin_check_failed",
    "signin_verified",
    "google_id_recorded",
    "home_records_unavailable",
    "channel_client_refused",
)


@pytest.mark.parametrize("sample", EXAMPLES["events"], ids=lambda sample: sample["event"])
def test_example_events(sample):
    lines: list[str] = []
    logger = EventLogger(lines.append, wall_clock=lambda: WALL_START)
    fields = {name: value for name, value in sample.items() if name not in ("time", "event")}
    if sample["event"] in HOME_EVENTS:
        logger.emit(sample["event"], **fields)
        assert lines == [json.dumps(sample, separators=(",", ":")) + "\n"]
    else:
        with pytest.raises(ValueError):
            logger.emit(sample["event"], **fields)
        assert lines == []


# --- Events --------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("event", "fields"),
    [
        ("made_up", {}),
        ("signin_started", {}),
        ("signin_started", {"source": SOURCE_A, "user": None}),
        ("signin_started", {"source": SOURCE_A + "\n"}),
        ("signin_started", {"source": SOURCE_A.upper()}),
        ("signin_started", {"source": None}),
        ("signin_verified", {"user": "u_sample01\n", "source": SOURCE_A}),
        ("signin_verified", {"user": EMAIL, "source": SOURCE_A}),
        ("signin_check_failed", {"user": None, "source": SOURCE_A, "outcome": "home_refused"}),
        ("signin_check_failed", {"user": None, "source": SOURCE_A, "outcome": SECRET_PHRASE}),
        ("home_records_unavailable", {"outcome": "not_listed"}),
        ("channel_client_refused", {"event": "x"}),
        ("channel_client_refused", {"time": "x"}),
    ],
)
def test_event_logger_refuses(event, fields):
    lines: list[str] = []
    with pytest.raises(ValueError) as caught:
        EventLogger(lines.append).emit(event, **fields)
    assert lines == []
    assert EMAIL not in str(caught.value) and SECRET_PHRASE not in str(caught.value)


@pytest.mark.parametrize("outcome", sorted(HOME_OUTCOMES))
def test_event_logger_accepts_every_home_outcome(outcome):
    lines: list[str] = []
    EventLogger(lines.append).emit(
        "signin_check_failed", user=None, source=SOURCE_A, outcome=outcome
    )
    assert json.loads(lines[0])["outcome"] == outcome


# --- Whitelist: contents -------------------------------------------------------------------------


def altered(section: str | None, field: str, value: object) -> bytes:
    document = copy.deepcopy(GMAIL_WHITELIST)
    target = document if section is None else document[section][0]
    target[field] = value
    return json.dumps(document).encode()


@pytest.mark.parametrize(
    ("section", "field", "value"),
    [
        (None, "version", True),
        (None, "version", 1.0),
        (None, "version", "1"),
        (None, "extra", 1),
        (None, "users", {}),
        (None, "services", None),
        ("services", "extra", 1),
        ("services", "id", "spm\n"),
        ("services", "id", "1spm"),
        ("services", "id", "a" * 33),
        ("services", "kind", ["link"]),
        ("services", "name", ""),
        ("services", "name", "a" * 65),
        ("services", "name", "a\x1f"),
        ("services", "name", "a\x7f"),
        ("services", "name", "a\x85"),
        ("services", "name", "a\ud800"),
        ("services", "url", "https://"),
        ("services", "url", "https:///path"),
        ("services", "url", "HTTPS://example.com/"),
        ("services", "url", "https://example.com/\n"),
        ("services", "url", "https://example.com/a b"),
        ("services", "url", "https://example.com/é"),
        ("services", "url", "https://user@example.com/"),
        ("services", "url", "https://example.com\\@other.example.com/"),
        ("services", "url", "https://example.com/?q=1"),
        ("services", "url", "https://example.com/#top"),
        ("services", "url", "https://-example.com/"),
        ("services", "url", "https://example..com/"),
        ("services", "url", "https://example.com:/"),
        ("services", "url", "https://example.com:0/"),
        ("services", "url", "https://example.com:65536/"),
        ("services", "url", "https://example.com/" + "a" * 181),
        ("users", "id", "u_sample01\n"),
        ("users", "id", "u_sample1"),
        ("users", "id", 1),
        ("users", "name", "a\n"),
        ("users", "email", "one@example.com\n"),
        ("users", "email", "one"),
        ("users", "email", "one@two@example.com"),
        ("users", "email", "@example.com"),
        ("users", "email", ".one@example.com"),
        ("users", "email", "one.@example.com"),
        ("users", "email", "a" * 65 + "@example.com"),
        ("users", "email", "one!@example.com"),
        ("users", "email", "oné@example.com"),
        ("users", "email", "one@example"),
        ("users", "email", "one@-example.com"),
        ("users", "email", "one@example-.com"),
        ("users", "email", "one@" + "a" * 64 + ".com"),
        ("users", "email", "one@" + ".".join(["a" * 62] * 4)),
        ("users", "services", "spm"),
        ("users", "services", ["spm", "spm"]),
        ("users", "services", [["spm"]]),
        ("users", "two_step_confirmed", "2026-02-30"),
        ("users", "two_step_confirmed", "20260101"),
        ("users", "two_step_confirmed", "2026-W01-1"),
        ("users", "two_step_confirmed", "2026-01-01\n"),
        ("users", "two_step_confirmed", "２026-01-01"),
        ("users", "two_step_confirmed", None),
    ],
)
def test_whitelist_field_rules(section, field, value):
    with pytest.raises(WhitelistError):
        parse_whitelist(altered(section, field, value))


@pytest.mark.parametrize(
    ("section", "field", "value"),
    [
        ("services", "id", "a" * 32),
        ("services", "name", "é" * 64),
        ("services", "url", "https://example.com"),
        ("services", "url", "https://example.com:65535/a@b"),
        ("services", "url", "https://example.com/" + "a" * 180),
        ("users", "email", "a" * 64 + "@example.com"),
        ("users", "email", "a.b_c%d+e-f@ex-ample.example.com"),
        ("users", "services", []),
        ("users", "two_step_confirmed", "2024-02-29"),
    ],
)
def test_whitelist_accepts_the_edges(section, field, value):
    if (section, field) == ("services", "id"):
        document = json.loads(altered(section, field, value))
        for user in document["users"]:
            user["services"] = [value]
        parse_whitelist(json.dumps(document).encode())
    else:
        parse_whitelist(altered(section, field, value))


@pytest.mark.parametrize(
    "data",
    [
        b"",
        b"{",
        b"[]",
        b"\xff\xfe",
        b'{"version": 1, "version": 1, "services": [], "users": []}',
        b'{"version": NaN, "services": [], "users": []}',
        b"[" * 200_000,
        json.dumps(GMAIL_WHITELIST)
        .replace('"name": "Sample One"', '"name": "x", "name": "y"')
        .encode(),
    ],
    ids=["empty", "cut", "list", "not-utf8", "repeated-key", "nan", "deep", "repeated-inner-key"],
)
def test_whitelist_refuses_broken_json(data):
    with pytest.raises(WhitelistError):
        parse_whitelist(data)


# --- Whitelist: the file -------------------------------------------------------------------------


def test_whitelist_file_kinds(tmp_path, writable_ok):
    good = tmp_path / "good.json"
    good.write_text(json.dumps(GMAIL_WHITELIST), "utf-8")
    link = tmp_path / "link.json"
    link.symlink_to(good)
    fifo = tmp_path / "fifo.json"
    os.mkfifo(fifo)
    for path in (link, fifo, tmp_path, tmp_path / "missing.json"):
        with pytest.raises(WhitelistError):
            load_whitelist(path)
    load_whitelist(good)


def test_whitelist_size_limit(tmp_path, writable_ok):
    path = tmp_path / "whitelist.json"
    data = json.dumps(GMAIL_WHITELIST).encode()
    path.write_bytes(data.ljust(1024 * 1024))
    load_whitelist(path)
    path.write_bytes(data.ljust(1024 * 1024 + 1))
    with pytest.raises(WhitelistError):
        load_whitelist(path)


def test_own_whitelist_is_refused_without_any_patch(tmp_path):
    """The real check, on a real file: the tester owns it, so it is unsafe even when read-only."""
    path = tmp_path / "whitelist.json"
    path.write_text(json.dumps(GMAIL_WHITELIST), "utf-8")
    path.chmod(0o444)
    tmp_path.chmod(0o555)
    try:
        assert path.stat().st_uid == os.geteuid()
        with pytest.raises(WhitelistError):
            load_whitelist(path)
    finally:
        tmp_path.chmod(0o755)


@pytest.fixture
def stranger(tmp_path, monkeypatch):
    """Pretend to run as an account that owns neither the file nor its folder."""
    folder = tmp_path / "etc"
    folder.mkdir()
    path = folder / "whitelist.json"
    path.write_text(json.dumps(GMAIL_WHITELIST), "utf-8")
    path.chmod(0o644)
    folder.chmod(0o755)
    st = path.stat()
    account = SimpleNamespace(
        path=path, folder=folder, uid=st.st_uid + 1, gid=st.st_gid + 1, groups=[], can_write=set()
    )
    monkeypatch.setattr(os, "geteuid", lambda: account.uid)
    monkeypatch.setattr(os, "getegid", lambda: account.gid)
    monkeypatch.setattr(os, "getgroups", lambda: account.groups)
    monkeypatch.setattr(os, "access", lambda path, mode: Path(path) in account.can_write)
    return account


def test_strangers_whitelist_loads(stranger):
    assert "u_sample01" in load_whitelist(stranger.path).users


@pytest.mark.parametrize("which", ["path", "folder"])
@pytest.mark.parametrize("how", ["access", "world", "group", "extra-group", "owner"])
def test_writable_whitelist_is_refused(stranger, monkeypatch, which, how):
    target: Path = getattr(stranger, which)
    mode = stat.S_IMODE(target.stat().st_mode)
    gid = target.stat().st_gid
    if how == "access":
        stranger.can_write.add(target)
    elif how == "world":
        target.chmod(mode | stat.S_IWOTH)
    elif how in ("group", "extra-group"):
        target.chmod(mode | stat.S_IWGRP)
        load_whitelist(stranger.path)  # someone else's group is fine
        if how == "group":
            stranger.gid = gid
        else:
            stranger.groups = [gid]
    else:
        # Only one of the two belongs to us, and it isn't even writable.
        target.chmod(mode & ~0o222)
        real_stat, real_lstat = os.stat, os.lstat

        def owned(real):
            def wrapper(path, *args, **kwargs):
                st = real(path, *args, **kwargs)
                if not isinstance(path, int) and Path(path) == target:
                    return SimpleNamespace(
                        st_uid=stranger.uid, st_gid=st.st_gid, st_mode=st.st_mode
                    )
                return st

            return wrapper

        monkeypatch.setattr(os, "stat", owned(real_stat))
        monkeypatch.setattr(os, "lstat", owned(real_lstat))
    with pytest.raises(WhitelistError, match="can be changed"):
        load_whitelist(stranger.path)


# --- The record of Google ids --------------------------------------------------------------------


def ids_line(user: object = "u_sample01", sub: object = "1001") -> str:
    return json.dumps({"user": user, "sub": sub}) + "\n"


@pytest.fixture
def ids_path(tmp_path) -> Path:
    path = tmp_path / "ids.jsonl"
    path.touch()
    return path


def test_ids_are_added_and_kept(ids_path):
    store = GoogleIdStore(ids_path)
    assert dict(store.load().sub_by_user) == {}
    store.record_sub("u_sample01", "1001")
    first = ids_path.read_bytes()
    assert first.decode() == ids_line()
    store.record_sub("u_sample02", "é" * 255)
    assert ids_path.read_bytes().startswith(first)
    loaded = GoogleIdStore(ids_path).load()
    assert dict(loaded.user_by_sub) == {"1001": "u_sample01", "é" * 255: "u_sample02"}


@pytest.mark.parametrize(
    ("user", "sub"),
    [
        ("u_sample01", "2002"),  # this person has one
        ("u_sample01", "1001"),
        ("u_sample02", "1001"),  # this id has a person
        ("u_sample02\n", "2002"),
        ("u_sample02", ""),
        ("u_sample02", "a" * 256),
        ("u_sample02", "a\nb"),
        ("u_sample02", "a\x9f"),
        ("u_sample02", "\ud800"),
        ("u_sample02", 2002),
    ],
)
def test_ids_refuse_to_record(ids_path, user, sub):
    ids_path.write_text(ids_line())
    with pytest.raises(GoogleIdsError):
        GoogleIdStore(ids_path).record_sub(user, sub)
    assert ids_path.read_text() == ids_line()


@pytest.mark.parametrize(
    "content",
    [
        ids_line().rstrip("\n"),
        ids_line() + '{"user": "u_sam',
        "\n",
        ids_line() + "\n",
        "[]\n",
        '{"user": "u_sample01"}\n',
        '{"user": "u_sample01", "sub": "1", "extra": 1}\n',
        '{"user": "u_sample01", "sub": "1", "sub": "1"}\n',
        ids_line(user="u_sample01\n"),
        ids_line(sub=1001),
        ids_line(sub=""),
        ids_line(sub="a\x00"),
        ids_line() + ids_line(sub="2002"),
        ids_line() + ids_line(user="u_sample02"),
        ids_line() + ids_line(),
        "\udcff\n",
    ],
)
def test_damaged_ids_fail_closed(ids_path, content):
    data = content.encode("utf-8", "surrogateescape")
    ids_path.write_bytes(data)
    store = GoogleIdStore(ids_path)
    with pytest.raises(GoogleIdsError):
        store.load()
    with pytest.raises(GoogleIdsError):
        store.record_sub("u_sample09", "9009")
    assert ids_path.read_bytes() == data


def test_ids_file_kinds(tmp_path, ids_path):
    link = tmp_path / "link.jsonl"
    link.symlink_to(ids_path)
    missing = tmp_path / "missing.jsonl"
    for path in (link, tmp_path, missing):
        with pytest.raises(GoogleIdsError):
            GoogleIdStore(path).load()
        with pytest.raises(GoogleIdsError):
            GoogleIdStore(path).record_sub("u_sample01", "1001")
    assert not missing.exists()
    assert ids_path.read_bytes() == b""


def test_ids_are_opened_for_appending_only(ids_path, monkeypatch):
    flags_used = []
    real_open = os.open

    def spy(path, flags, *args, **kwargs):
        flags_used.append(flags)
        return real_open(path, flags, *args, **kwargs)

    monkeypatch.setattr(os, "open", spy)
    GoogleIdStore(ids_path).record_sub("u_sample01", "1001")
    assert all(not flags & (os.O_TRUNC | os.O_CREAT | os.O_RDWR) for flags in flags_used)
    writing = [flags for flags in flags_used if flags & os.O_WRONLY]
    assert len(writing) == 1 and writing[0] & os.O_APPEND


def test_short_write_is_an_error_and_then_damage(ids_path, monkeypatch):
    real_write = os.write
    monkeypatch.setattr(google_ids_module.os, "write", lambda fd, data: real_write(fd, data[:5]))
    store = GoogleIdStore(ids_path)
    with pytest.raises(GoogleIdsError):
        store.record_sub("u_sample01", "1001")
    monkeypatch.undo()
    with pytest.raises(GoogleIdsError):
        store.load()


# --- GH-C1: the request to Google ----------------------------------------------------------------


def test_request_to_google(home):
    attempt = home.start()
    assert attempt.location.startswith("https://accounts.google.com/o/oauth2/v2/auth?")
    asked = parse_qs(urlsplit(attempt.location).query, strict_parsing=True)
    for name in ("state", "nonce", "code_challenge"):
        assert re.fullmatch(r"[A-Za-z0-9_-]{43}", asked.pop(name)[0])
    assert asked == {
        "response_type": ["code"],
        "client_id": [CLIENT_ID],
        "redirect_uri": [REDIRECT_URI],
        "scope": ["openid email profile"],
        "code_challenge_method": ["S256"],
        "prompt": ["select_account"],
    }
    assert home.last == {"event": "signin_started", "source": SOURCE_A}

    assert_verified(home.finish(attempt))
    (form,) = home.google.forms
    assert re.fullmatch(r"[A-Za-z0-9_-]{86}", form.pop("code_verifier"))  # FakeGoogle checks it
    assert form == {
        "grant_type": "authorization_code",
        "code": attempt.params["code"],
        "client_id": CLIENT_ID,
        "client_secret": CLIENT_SECRET,
        "redirect_uri": REDIRECT_URI,
    }


@pytest.mark.parametrize(
    "change",
    [
        {"redirect_uri": "http://gatehouse.example.com/auth/callback"},
        {"redirect_uri": "https://gatehouse.example.com/auth callback"},
        {"redirect_uri": REDIRECT_URI + "\n"},
        {"auth_uri": "https://accounts.google.com"},
        {"auth_uri": "https://accounts.google.com.example.com/"},
        {"token_uri": "http://oauth2.googleapis.com/token"},
        {"jwks_uri": "http://www.googleapis.com/oauth2/v3/certs"},
        {"client_id": ""},
        {"client_secret": ""},
        {"client_secret": CLIENT_SECRET + "\n"},
    ],
)
def test_config_refuses(change):
    fields = {"client_id": CLIENT_ID, "client_secret": CLIENT_SECRET, "redirect_uri": REDIRECT_URI}
    with pytest.raises(ValueError) as caught:
        GoogleOidcConfig(**{**fields, **change})
    assert CLIENT_SECRET not in str(caught.value)


# --- GH-C1: the ID token -------------------------------------------------------------------------


def unsigned(claims: dict) -> str:
    head = b64(json.dumps({"alg": "none", "kid": "k1"}).encode())
    return f"{head}.{b64(json.dumps(claims).encode())}."


def unsigned_with_junk(claims: dict) -> str:
    return unsigned(claims) + "AAAA"


def hs256(claims: dict) -> str:
    """Signed with the public modulus as a shared secret, the classic confusion attack."""
    head = b64(json.dumps({"alg": "HS256", "kid": "k1"}).encode())
    signing_input = f"{head}.{b64(json.dumps(claims).encode())}"
    secret = KEY.public_key().public_numbers().n.to_bytes(256, "big")
    return f"{signing_input}.{b64(hmac.digest(secret, signing_input.encode(), 'sha256'))}"


def swapped_payload(claims: dict) -> str:
    head, _, signature = make_token({**claims, "sub": "other"}).split(".")
    return f"{head}.{b64(json.dumps(claims).encode())}.{signature}"


@pytest.mark.parametrize(
    "forge",
    [
        lambda claims: make_token(claims, key=OTHER_KEY),
        swapped_payload,
        unsigned,
        unsigned_with_junk,
        hs256,
        lambda claims: make_token(claims, header={"alg": "RS512", "kid": "k1"}),
        lambda claims: make_token(claims, header={"alg": "RS256"}),
        lambda claims: make_token(claims, header={"alg": "RS256", "kid": ""}),
        lambda claims: make_token(claims, header={"alg": "RS256", "kid": 1}),
        lambda claims: make_token(claims, header={"alg": "RS256", "kid": "unknown"}),
        lambda claims: make_token([claims]),
        lambda claims: make_token(claims) + ".AAAA",
        lambda claims: make_token(claims).replace(".", ".!", 1),
        lambda claims: "one.two",
        lambda claims: "é.é.é",
    ],
)
def test_forged_tokens(home, forge):
    home.google.make_id_token = forge
    home.assert_refused(home.sign_in(), "token_invalid")
    assert home.ids_path.read_bytes() == b""


@pytest.mark.parametrize(
    "claims",
    [
        {"exp": WALL_START - 30},
        {"exp": None},
        {"exp": True},
        {"exp": str(WALL_START + 3600)},
        {"exp": float("inf")},
        {"iat": WALL_START + 61},
        {"iat": WALL_START - 901},
        {"iat": -(10**400)},
        {"iat": None},
        {"iat": "0"},
        {"aud": "other"},
        {"aud": None},
        {"aud": [CLIENT_ID], "azp": "other"},
        {"aud": ["other"]},
        {"iss": "https://accounts.example.com"},
        {"iss": ["accounts.google.com"]},
        {"iss": None},
        {"nonce": "A" * 43},
        {"nonce": "é"},
        {"nonce": None},
        {"email_verified": "true"},
        {"email_verified": 1},
        {"email_verified": False},
        {"email_verified": None},
        {"sub": ""},
        {"sub": "a" * 256},
        {"sub": "a\n"},
        {"sub": 1001},
        {"sub": None},
        {"email": ""},
        {"email": " "},
        {"email": "cané@gmail.com"},
        {"email": None},
        {"email": [EMAIL]},
    ],
    ids=str,
)
def test_bad_claims(home, claims):
    home.google.claims = claims
    home.assert_refused(home.sign_in(), "token_invalid")


@pytest.mark.parametrize(
    "claims",
    [
        {"exp": WALL_START - 29},
        {"iat": WALL_START + 60},
        {"iat": int(WALL_START) - 900},
        {"aud": ["other", CLIENT_ID]},
        {"iss": "accounts.google.com"},
        {"name": None},
    ],
    ids=str,
)
def test_good_claims_at_the_edge(home, claims):
    home.google.claims = claims
    assert_verified(home.sign_in())


# --- GH-C1: attempts -----------------------------------------------------------------------------


def test_replayed_callback(home):
    attempt = home.start()
    query = urlencode(attempt.params)
    assert_verified(home.finish(attempt, query=query))
    home.assert_refused(home.finish(attempt, query=query), "attempt_invalid")
    assert len(home.google.forms) == 1


def test_swapped_attempts(home):
    one, two = home.start(), home.start()
    home.assert_refused(home.finish(one, query=urlencode(two.params)), "attempt_invalid")
    home.assert_refused(home.finish(two, query=urlencode(one.params)), "attempt_invalid")
    assert home.google.forms == []


def test_other_source(home):
    attempt = home.start(SOURCE_A)
    home.assert_refused(home.finish(attempt, source=SOURCE_B), "attempt_invalid", source=SOURCE_B)
    home.assert_refused(home.finish(attempt), "attempt_invalid")


BAD_QUERIES = {
    "empty": lambda state, code: "",
    "wrong-state": lambda state, code: f"state={'A' * 43}&code={code}",
    "no-state": lambda state, code: f"code={code}",
    "empty-state": lambda state, code: f"state=&code={code}",
    "two-states": lambda state, code: f"state={state}&state={state}&code={code}",
    "raw-non-ascii-state": lambda state, code: f"state=é&code={code}",
    "escaped-non-ascii-state": lambda state, code: f"state=%C3%A9&code={code}",
    "bytes-that-are-not-utf8": lambda state, code: f"state=%FF&code={code}",
    "no-code": lambda state, code: f"state={state}",
    "empty-code": lambda state, code: f"state={state}&code=",
    "two-codes": lambda state, code: f"state={state}&code={code}&code={code}",
    "non-ascii-code": lambda state, code: f"state={state}&code=%C3%A9",
    "not-a-query": lambda state, code: "&&==;;%%",
    "error-without-state": lambda state, code: "error=access_denied",
    "too-long": lambda state, code: f"state={state}&code={code}&x={'a' * 4096}",
}


@pytest.mark.parametrize("name", BAD_QUERIES)
def test_bad_callback_query_uses_up_the_attempt(home, name):
    attempt = home.start()
    reply = home.finish(attempt, query=BAD_QUERIES[name](**attempt.params))
    home.assert_refused(reply, "attempt_invalid")
    home.assert_refused(home.finish(attempt), "attempt_invalid")  # now with the right query
    assert home.google.forms == []


@pytest.mark.parametrize("extra", ["", "&code=x"])
def test_google_reports_an_error(home, extra):
    attempt = home.start()
    query = f"error=access_denied&state={attempt.params['state']}{extra}"
    home.assert_refused(home.finish(attempt, query=query), "provider_failed")
    home.assert_refused(home.finish(attempt), "attempt_invalid")


@pytest.mark.parametrize(("age", "works"), [(599.0, True), (600.0, False), (601.0, False)])
def test_attempt_age(home, age, works):
    attempt = home.start()
    home.clock.passed += age
    reply = home.finish(attempt)
    if works:
        assert_verified(reply)
    else:
        home.assert_refused(reply, "attempt_invalid")


def test_bad_cookies(home):
    attempt = home.start()
    for cookies in (
        [],
        [attempt.cookie, attempt.cookie],
        [f"{attempt.cookie}; {attempt.cookie}"],
        [attempt.cookie + "="],
        [attempt.cookie + "\n"],
        [attempt.cookie[:-1]],
        [attempt.cookie.replace("attempt", "session")],
        ["__Host-gh_attempt=" + "é" * 43],
    ):
        home.assert_refused(home.finish(attempt, cookies=cookies), "attempt_invalid")
    assert_verified(home.finish(attempt))  # none of these named the attempt


# --- GH-C1: the context header and routes --------------------------------------------------------


def raw_context(text: str) -> tuple[str, str]:
    return ("Gatehouse-Context", b64(text.encode()))


GOOD_VALUE = context()[1]
# Good in every way but the padding: one or two spaces make the length need it.
PADDED_VALUE = next(
    value
    for spaces in range(3)
    if (
        value := base64.urlsafe_b64encode(
            json.dumps({"source": SOURCE_A, "user": None}).encode() + b" " * spaces
        ).decode()
    ).endswith("=")
)
BAD_CONTEXTS = {
    "missing": [],
    "two": [context(), context()],
    "two-in-other-case": [context(), ("gatehouse-context", GOOD_VALUE)],
    "padded": [("Gatehouse-Context", PADDED_VALUE)],
    "newline": [("Gatehouse-Context", GOOD_VALUE + "\n")],
    "not-base64url": [("Gatehouse-Context", GOOD_VALUE[:8] + "+/" + GOOD_VALUE[8:])],
    "junk-inside": [("Gatehouse-Context", GOOD_VALUE[:8] + "!" + GOOD_VALUE[8:])],
    # Python's decoder skips these four, so only a check of the alphabet itself finds them.
    "junk-that-decodes": [("Gatehouse-Context", GOOD_VALUE[:8] + "!!!!" + GOOD_VALUE[8:])],
    "bad-length": [("Gatehouse-Context", "AAAAA")],
    "empty": [("Gatehouse-Context", "")],
    "not-json": [raw_context("{")],
    "not-utf8": [("Gatehouse-Context", b64(b"\xff\xfe"))],
    "list": [raw_context("[]")],
    "no-user": [raw_context(json.dumps({"source": SOURCE_A}))],
    "extra-key": [raw_context(json.dumps({"source": SOURCE_A, "user": None, "x": 1}))],
    "repeated-key": [raw_context(f'{{"source":"{SOURCE_A}","source":"{SOURCE_A}","user":null}}')],
    "source-newline": [context(SOURCE_A + "\n")],
    "source-upper": [context(SOURCE_A.upper())],
    "source-short": [context("a" * 63)],
    "source-null": [context(None)],
    "user-bad": [context(user="sample")],
    "user-newline": [context(user="u_sample01\n")],
    "user-number": [context(user=1)],
}


def test_padded_and_junk_samples_would_decode():
    for name in ("padded", "junk-that-decodes"):
        decoded = json.loads(base64.urlsafe_b64decode(BAD_CONTEXTS[name][0][1] + "=="))
        assert decoded == {"source": SOURCE_A, "user": None}


@pytest.mark.parametrize("path", ["/auth/start", "/auth/callback"])
@pytest.mark.parametrize("name", BAD_CONTEXTS)
def test_bad_context(home, name, path):
    attempt = home.start()
    before = list(home.lines)
    headers = [*BAD_CONTEXTS[name], ("Cookie", attempt.cookie)]
    query = urlencode(attempt.params) if path == "/auth/callback" else ""
    reply = asyncio.run(home.handler.handle_request("GET", path, query, headers))
    assert reply == BAD_REQUEST
    assert home.lines == before
    assert_verified(home.finish(attempt))  # the provider never heard of it


@pytest.mark.parametrize(
    ("method", "path", "query"),
    [
        ("GET", "/", ""),
        ("GET", "/auth/start/", ""),
        ("GET", "/Auth/start", ""),
        ("GET", "/auth/start", "x=1"),
        ("POST", "/auth/start", ""),
        ("HEAD", "/auth/callback", "state=x"),
        ("get", "/auth/start", ""),
        ("POST", "/internal/health", ""),
        ("GET", "/internal/health", "x=1"),
    ],
)
def test_unknown_routes(home, method, path, query):
    reply = asyncio.run(home.handler.handle_request(method, path, query, [context()]))
    assert reply == BAD_REQUEST
    assert home.lines == []


def test_header_names_ignore_case(home):
    attempt = home.start()
    headers = [("GATEHOUSE-CONTEXT", GOOD_VALUE), ("cookie", attempt.cookie)]
    assert_verified(home.request("/auth/callback", urlencode(attempt.params), headers))


# --- GH-C1: trouble at Google --------------------------------------------------------------------

TOKEN_HOST, KEYS_HOST = "oauth2.googleapis.com", "www.googleapis.com"


def answer(host: str, response: httpx.Response | Exception):
    async def override(request: httpx.Request) -> httpx.Response | None:
        if request.url.host != host:
            return None
        if isinstance(response, Exception):
            raise response
        return response

    return override


@pytest.mark.parametrize("host", [TOKEN_HOST, KEYS_HOST])
@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(500),
        httpx.Response(302, headers={"Location": "https://example.com/"}),
        httpx.Response(201, json={}),
        httpx.Response(200, content=b"not json"),
        httpx.Response(200, content=b"\xff"),
        httpx.Response(200, json=[]),
        httpx.Response(200, json={}),
        httpx.Response(200, json={"id_token": 1, "keys": [1, {"kty": "RSA", "kid": "k1"}]}),
        httpx.ConnectError(SECRET_PHRASE),
        httpx.ReadTimeout(SECRET_PHRASE),
        RuntimeError(SECRET_PHRASE),
    ],
    ids=repr,
)
def test_google_fails(home, host, response):
    home.google.override = answer(host, response)
    home.assert_refused(home.sign_in(), "provider_failed")
    home.google.override = None
    assert_verified(home.sign_in())  # trouble passes


@pytest.mark.parametrize("host", [TOKEN_HOST, KEYS_HOST])
def test_stalled_google_hits_the_deadline(home, host):
    async def stall(request: httpx.Request) -> None:
        if request.url.host == host:
            await asyncio.sleep(3600)

    home.google.override = stall
    home.use(home.new_provider(callback_deadline=0.05))
    home.assert_refused(home.sign_in(), "provider_failed")


def test_deadline_covers_all_requests_together(home):
    async def slow(request: httpx.Request) -> None:
        await asyncio.sleep(0.2)  # each request alone is within the deadline

    home.google.override = slow
    home.use(home.new_provider(callback_deadline=0.3))
    home.assert_refused(home.sign_in(), "provider_failed")
    assert google_oidc.CALLBACK_DEADLINE_SECONDS == 20.0


class StubProvider:
    """A stand-in for another sign-in provider (GH-R22)."""

    def __init__(self, result: object = None, start: object = None) -> None:
        self.result = result
        self.start = start or AuthStartResult(
            "https://accounts.google.com/o/oauth2/v2/auth"
            "?response_type=code"
            f"&client_id={CLIENT_ID}"
            "&redirect_uri=https%3A%2F%2Fhome.example.com%2Fauth%2Fcallback"
            "&scope=openid+email+profile"
            "&state=BBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBA"
            "&nonce=CCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCA"
            "&code_challenge=DDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDA"
            "&code_challenge_method=S256"
            "&prompt=select_account",
            "A" * 43,
        )

    def start_signin(self, source: str) -> AuthStartResult:
        if isinstance(self.start, Exception):
            raise self.start
        return self.start

    async def complete_callback(self, source, attempt_cookie, query) -> VerifiedIdentity:
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


@pytest.mark.parametrize(
    "result", [RuntimeError(SECRET_PHRASE), RateLimitedError(), UnicodeError()], ids=repr
)
def test_unexpected_fault_before_the_identity(home, result):
    home.use(StubProvider(result))
    home.assert_refused(home.request("/auth/callback", "x"), "provider_failed")


def test_unexpected_fault_after_the_identity(home, monkeypatch):
    home.use(StubProvider(None))  # not an identity at all
    home.assert_refused(home.request("/auth/callback", "x"), "home_records_damaged")

    home.use(StubProvider(VerifiedIdentity(SUB, EMAIL, "")))

    def broken(self, user_id, sub):
        raise RuntimeError(SECRET_PHRASE)

    with monkeypatch.context() as patch:
        patch.setattr(GoogleIdStore, "record_sub", broken)
        home.assert_refused(
            home.request("/auth/callback", "x"), "home_records_damaged", user="u_sample01"
        )
    with monkeypatch.context() as patch:
        patch.setattr(home_auth, "load_whitelist", lambda path: 1 / 0)
        home.assert_refused(home.request("/auth/callback", "x"), "home_records_damaged")


def test_full_log_never_lets_anyone_in(home):
    def full(line: str) -> None:
        raise OSError(SECRET_PHRASE)

    attempt = home.start()
    home.handler._events = EventLogger(full)
    assert home.finish(attempt) == REFUSED
    start = asyncio.run(home.handler.handle_request("GET", "/auth/start", "", [context()]))
    assert start == HomeResponse(503, [("Content-Length", "0")], b"")


@pytest.mark.parametrize(
    "start",
    [
        RuntimeError(SECRET_PHRASE),
        AttemptInvalidError(),
        AuthStartResult("https://accounts.google.com/\r\nX: y", "A" * 43),
        AuthStartResult("https://accounts.google.com/" + "a" * 4096, "A" * 43),
        AuthStartResult("https://accounts.google.com/x", "A; Domain=example.com"),
    ],
    ids=lambda start: type(start).__name__,
)
def test_fault_at_the_start(home, start):
    home.use(StubProvider(start=start))
    reply = asyncio.run(home.handler.handle_request("GET", "/auth/start", "", [context()]))
    assert reply == HomeResponse(503, [("Content-Length", "0")], b"")
    assert home.lines == []


# --- GH-C1: Google's keys ------------------------------------------------------------------------


def fetches_after(home: Home, headers: list[tuple[str, str]], wait: float) -> int:
    """How often the keys are fetched for two sign-ins `wait` seconds apart."""
    home.google.jwks_headers = headers
    assert_verified(home.sign_in())
    home.clock.passed += wait
    assert_verified(home.sign_in())
    return home.google.jwks_fetches


@pytest.mark.parametrize(
    ("headers", "kept_for"),
    [
        ([("Cache-Control", "public, max-age=100")], 100),
        ([("Cache-Control", "Public, MAX-AGE=100, must-revalidate")], 100),
        ([("Cache-Control", "max-age=100"), ("Age", "40")], 60),
        ([("Cache-Control", "max-age=9000")], 3600),
        ([("Cache-Control", "max-age=9000"), ("Age", "8900")], 100),
    ],
)
def test_keys_are_kept_as_long_as_google_allows(home, headers, kept_for):
    assert fetches_after(home, headers, kept_for - 1) == 1
    home.clock.passed += 1
    assert_verified(home.sign_in())
    assert home.google.jwks_fetches == 2


@pytest.mark.parametrize(
    "headers",
    [
        [],
        [("Cache-Control", "public")],
        [("Cache-Control", "max-age=0")],
        [("Cache-Control", "max-age=100, no-store")],
        [("Cache-Control", "no-cache, max-age=100")],
        [("Cache-Control", 'no-cache="x", max-age=100')],
        [("Cache-Control", "max-age")],
        [("Cache-Control", "max-age=")],
        [("Cache-Control", "max-age=-1")],
        [("Cache-Control", "max-age=1e3")],
        [("Cache-Control", 'max-age="100"')],
        [("Cache-Control", "max-age =100")],
        [("Cache-Control", "max-age= 100")],
        [("Cache-Control", "max-age=" + "9" * 5000)],
        [("Cache-Control", "max-age=100, max-age=100")],
        [("Cache-Control", "max-age=100"), ("Cache-Control", "max-age=100")],
        [("Cache-Control", "s-maxage=100")],
        [("Cache-Control", "max-age=100"), ("Age", "100")],
        [("Cache-Control", "max-age=100"), ("Age", "200")],
        [("Cache-Control", "max-age=100"), ("Age", "x")],
        [("Cache-Control", "max-age=100"), ("Age", "-1")],
        [("Cache-Control", "max-age=100"), ("Age", "1"), ("Age", "1")],
        [("Cache-Control", "max-age=100"), ("Age", "1, 1")],
    ],
    ids=lambda headers: str(headers)[:60],
)
def test_keys_are_not_kept(home, headers):
    assert fetches_after(home, headers, 0) == 2


def test_unknown_key_forces_one_fetch_per_minute(home):
    assert_verified(home.sign_in())
    header = {"alg": "RS256", "kid": "x"}
    home.google.make_id_token = lambda claims: make_token(claims, header=header)
    for wait, fetches in ((0, 2), (0, 2), (59, 2), (1, 3)):
        home.clock.passed += wait
        home.assert_refused(home.sign_in(), "token_invalid")
        assert home.google.jwks_fetches == fetches


def test_new_google_key_is_picked_up(home):
    assert_verified(home.sign_in())
    home.google.kid = "k2"
    assert_verified(home.sign_in())
    assert home.google.jwks_fetches == 2


# --- GH-C1, GH-R23: limits -----------------------------------------------------------------------


def try_start(home: Home, source: str) -> bool:
    try:
        home.provider.start_signin(source)
    except RateLimitedError:
        return False
    return True


def test_ten_starts_per_source(home):
    for _ in range(10):
        home.start()
        home.clock.passed += 1
    before = copy.deepcopy(home.provider._starts), dict(home.provider._attempts)
    limited = home.request("/auth/start")
    assert limited == HomeResponse(429, [("Content-Length", "0")], b"")
    assert home.last == {"event": "signin_limited", "source": SOURCE_A}
    assert (home.provider._starts, home.provider._attempts) == before  # it stored nothing

    home.start(SOURCE_B)  # another device isn't affected
    home.clock.passed = 599
    assert not try_start(home, SOURCE_A)
    home.clock.passed = 600  # the window slides: exactly the first start has left it
    assert try_start(home, SOURCE_A)
    assert not try_start(home, SOURCE_A)


def test_finished_attempts_still_count_as_starts(home):
    for _ in range(10):
        assert_verified(home.sign_in())
    assert home.provider._attempts == {}
    assert home.request("/auth/start").status == 429


def test_eleventh_unfinished_attempt_replaces_the_oldest(home):
    other = home.start(SOURCE_B)
    attempts = [home.start() for _ in range(10)]
    home.provider._starts.clear()  # the limit on starts would otherwise come first
    newest = home.start()
    assert len(home.provider._attempts) == 11
    home.assert_refused(home.finish(attempts[0]), "attempt_invalid")
    for attempt in (attempts[1], newest, other):
        assert_verified(home.finish(attempt))


def test_flood_is_bounded_and_cancels_nobody(home):
    person = home.start()
    started = [try_start(home, f"{number:064x}") for number in range(1500)]
    assert started == [True] * 999 + [False] * 501
    assert len(home.provider._attempts) == 1000
    assert len(home.provider._starts) == 1000
    assert home.request("/auth/start", headers=[context(SOURCE_B)]).status == 429

    home.clock.passed += 599
    assert_verified(home.finish(person))
    home.clock.passed += 1
    assert try_start(home, SOURCE_B)
    assert len(home.provider._attempts) == 1
    assert list(home.provider._starts) == [SOURCE_B]


def test_full_house_still_replaces_a_sources_own_oldest(home):
    for number in range(100):
        for _ in range(10):
            assert try_start(home, f"{number:064x}")
    home.provider._starts.clear()
    assert not try_start(home, SOURCE_A)
    assert try_start(home, f"{0:064x}")
    assert len(home.provider._attempts) == 1000


# --- GH-C2: who gets in --------------------------------------------------------------------------


def test_first_sign_in_records_the_id_and_later_ones_match_by_it(home):
    home.google.email = EMAIL.upper()
    assert_verified(home.sign_in())
    assert [event["event"] for event in home.events] == [
        "signin_started",
        "google_id_recorded",
        "signin_verified",
    ]
    for event in home.events[1:]:
        assert (event["user"], event["source"]) == ("u_sample01", SOURCE_A)
    recorded = home.ids_path.read_bytes()
    assert recorded.decode() == ids_line(sub=SUB)

    home.google.email = "renamed.person@gmail.com"
    assert_verified(home.sign_in())
    assert home.ids_path.read_bytes() == recorded
    assert [event["event"] for event in home.events[3:]] == ["signin_started", "signin_verified"]


@pytest.mark.parametrize(
    ("email", "outcome", "user"),
    [
        ("stranger@gmail.com", "not_listed", None),
        ("stranger@example.com", "not_gmail", None),
        ("two@workspace.example.com", "not_gmail", "u_sample02"),
        ("stranger@gmail.com.example.com", "not_gmail", None),
        ("stranger@notgmail.com", "not_gmail", None),
        ("stranger@googlemail.com", "not_gmail", None),
        ("canary.person+x@gmail.com", "not_listed", None),
    ],
)
def test_who_is_refused(home, email, outcome, user):
    home.google.email = email
    home.assert_refused(home.sign_in(), outcome, user=user)
    assert home.ids_path.read_bytes() == b""


def test_another_google_account_with_a_listed_email(home):
    assert_verified(home.sign_in())
    home.google.sub = "2002"
    home.assert_refused(home.sign_in(), "id_mismatch", user="u_sample01")
    assert home.ids_path.read_text() == ids_line(sub=SUB)


def test_recorded_person_is_refused_after_removal_or_leaving_gmail(home):
    assert_verified(home.sign_in())
    home.google.email = "person@example.com"
    home.assert_refused(home.sign_in(), "not_gmail", user="u_sample01")
    home.google.email = EMAIL
    home.set_whitelist({**GMAIL_WHITELIST, "users": GMAIL_WHITELIST["users"][1:]})
    home.assert_refused(home.sign_in(), "not_listed", user="u_sample01")


def test_recorded_id_wins_over_someone_elses_email(home):
    """The person who owns the id is meant, even if they now use another listed person's address."""
    document = copy.deepcopy(GMAIL_WHITELIST)
    document["users"][1]["email"] = "second@gmail.com"
    home.set_whitelist(document)
    assert_verified(home.sign_in())
    home.google.email = "second@gmail.com"
    assert_verified(home.sign_in(), "u_sample01")


def test_non_ascii_lookalike_never_matches(home):
    document = copy.deepcopy(GMAIL_WHITELIST)
    document["users"][0]["email"] = "kay@gmail.com"
    home.set_whitelist(document)
    home.use(StubProvider(VerifiedIdentity(SUB, "\u212aay@gmail.com", "")))  # Kelvin sign
    home.assert_refused(home.request("/auth/callback", "x"), "not_listed")


# --- GH-C2, GH-R4: damaged records ---------------------------------------------------------------


def damage_whitelist(home: Home) -> None:
    home.whitelist_path.write_text("{")


def remove_whitelist(home: Home) -> None:
    home.whitelist_path.unlink()


def damage_ids(home: Home) -> None:
    home.ids_path.write_text(ids_line(sub=SUB).rstrip("\n"))


def remove_ids(home: Home) -> None:
    home.ids_path.unlink()


@pytest.mark.parametrize("damage", [damage_whitelist, remove_whitelist, damage_ids, remove_ids])
def test_damaged_records_refuse_everyone(home, damage):
    outage = {"event": "home_records_unavailable", "outcome": "home_records_damaged"}
    whitelist, ids = home.whitelist_path.read_bytes(), home.ids_path.read_bytes()
    damage(home)  # already so at startup
    unhealthy = HomeResponse(503, [("Content-Length", "0")], b"")

    assert home.request("/internal/health", headers=[]) == unhealthy
    assert home.last == outage
    assert home.request("/internal/health", headers=[]) == unhealthy
    assert len(home.lines) == 1  # once per outage
    home.assert_refused(home.sign_in(), "home_records_damaged")

    home.whitelist_path.write_bytes(whitelist)
    home.ids_path.write_bytes(ids)
    before = len(home.lines)
    healthy = home.request("/internal/health", headers=[])
    assert healthy == HomeResponse(
        200, [("Content-Type", "application/json"), ("Content-Length", "11")], b'{"ok":true}'
    )
    assert len(home.lines) == before
    assert_verified(home.sign_in())

    damage(home)
    assert home.request("/internal/health", headers=[]) == unhealthy
    assert home.last == outage


def test_unsafe_whitelist_refuses_everyone(tmp_path):
    """Without the test's patch: the tester can write this file, so `home` is unhealthy."""
    home = Home(tmp_path)
    assert home.request("/internal/health", headers=[]).status == 503
    home.assert_refused(home.sign_in(), "home_records_damaged")


# --- GH-C13: nothing private in logs or replies --------------------------------------------------


def test_nothing_private_leaks(home, caplog, capsys):
    caplog.set_level(logging.DEBUG)
    for name in ("httpx", "httpcore.connection", "httpcore.http11"):
        logging.getLogger(name).critical("%s %s", SECRET_PHRASE, name)

    starts, attempts = [], []
    verifiers = []

    def run(**changes) -> None:
        for name, value in changes.items():
            setattr(home.google, name, value)
        attempt = home.start(f"{len(starts):064x}")
        starts.append(home.replies[-1])
        attempts.append(attempt)
        verifiers.extend(item.code_verifier for item in home.provider._attempts.values())
        home.finish(attempt)

    run()
    assert_verified(home.replies[-1])
    run(sub="CANARYsub2002")
    run(sub=SUB, email="canary.other@example.com")
    run(sub="CANARYsub3003", email="canary.stranger@gmail.com")
    run(claims={"nonce": SECRET_PHRASE})
    run(claims={}, override=answer(TOKEN_HOST, httpx.Response(500, text=SECRET_PHRASE)))
    run(override=answer(KEYS_HOST, httpx.ConnectError(SECRET_PHRASE)))
    home.google.override = None
    home.google.jwks_headers = []
    denied = home.start(SOURCE_B)
    attempts.append(denied)
    starts.append(home.replies[-1])
    home.finish(denied, query=f"state={denied.params['state']}&error={SECRET_PHRASE}")
    home.request("/auth/callback", f"code={SECRET_PHRASE}&state={SECRET_PHRASE}")
    damage_ids(home)
    run()
    home.request("/internal/health", headers=[])

    outcomes = {event["outcome"] for event in home.events if "outcome" in event}
    assert outcomes == HOME_OUTCOMES  # every kind of failure was seen

    canaries = {
        CLIENT_SECRET,
        ACCESS_TOKEN,
        SECRET_PHRASE,
        SUB,
        EMAIL,
        "CANARY",
        "canary.",
        *verifiers,
        *(form["code_verifier"] for form in home.google.forms),
        *home.google.id_tokens,
        *(attempt.params["code"] for attempt in attempts),
    }
    start_only = set()
    for attempt in attempts:
        start_only.add(attempt.cookie.partition("=")[2])
        start_only.add(attempt.params["state"])
        start_only.add(parse_qs(urlsplit(attempt.location).query)["nonce"][0])
    assert len(start_only) == 3 * len(attempts) and len(verifiers) >= 8

    log = "".join(home.lines)
    for reply in home.replies:
        text = repr((reply.status, reply.headers, reply.body))
        assert not [canary for canary in canaries if canary in text]
        if reply not in starts:
            assert not [value for value in start_only if value in text]
        assert not [value for value in canaries | start_only if value in repr(reply)]
    assert not [value for value in canaries | start_only if value in log]
    for reply, attempt in zip(starts, attempts):
        headers = dict(reply.headers)
        cookie = attempt.cookie.partition("=")[2]
        assert cookie not in headers["Location"] and cookie in headers["Set-Cookie"]
        assert attempt.params["state"] not in headers["Set-Cookie"]

    # asyncio's own debug line about its selector is the only thing any library may say.
    assert {record.name for record in caplog.records} <= {"asyncio"}
    assert not [value for value in canaries | start_only if value in caplog.text]
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize("name", ["httpx", "httpcore", "httpcore.connection", "httpcore.http11"])
def test_http_loggers_are_silent(caplog, capsys, name):
    caplog.set_level(logging.DEBUG)
    if "." in name:  # even a child that someone switched on stops at its silenced parent
        caplog.set_level(logging.DEBUG, logger=name)
    for level in (logging.DEBUG, logging.INFO, logging.WARNING, logging.ERROR, logging.CRITICAL):
        logging.getLogger(name).log(level, SECRET_PHRASE)
    assert caplog.records == []
    assert capsys.readouterr() == ("", "")


def test_reprs_hide_secrets(home):
    attempt = home.start()
    record = home.provider._attempts[attempt.cookie.partition("=")[2]]
    assert_verified(home.finish(attempt))
    objects = [
        home.provider._config,
        record,
        home.provider.start_signin(SOURCE_B),
        VerifiedIdentity(SUB, EMAIL, SECRET_PHRASE),
        load_whitelist(home.whitelist_path),
        GoogleIdStore(home.ids_path).load(),
        home.replies[0],
    ]
    text = repr(objects)
    attempt_secrets = (record.state, record.nonce, record.code_verifier)
    for secret in (CLIENT_SECRET, SUB, EMAIL, SECRET_PHRASE, *attempt_secrets):
        assert secret not in text
    assert "state=" not in text and "__Host-gh_attempt" not in text


# --- GH-C14: another provider --------------------------------------------------------------------


def test_provider_swap_keeps_the_person(home):
    assert_verified(home.sign_in())
    whitelist, ids = home.whitelist_path.read_bytes(), home.ids_path.read_bytes()
    services = load_whitelist(home.whitelist_path).users["u_sample01"].services

    home.use(StubProvider(VerifiedIdentity(SUB, EMAIL, "")))
    assert home.request("/auth/start").status == 303
    reply = home.request("/auth/callback", "x")
    assert_verified(reply, "u_sample01")
    verified = dict(reply.headers)["Gatehouse-Verified"]
    assert services == ("spm", "agent")
    assert load_whitelist(home.whitelist_path).users[verified].services == services
    assert (home.whitelist_path.read_bytes(), home.ids_path.read_bytes()) == (whitelist, ids)

    home.use(StubProvider(VerifiedIdentity("2002", EMAIL, "")))
    home.assert_refused(home.request("/auth/callback", "x"), "id_mismatch", user="u_sample01")


def test_home_auth_does_not_know_google():
    source = Path(home_auth.__file__).read_text("utf-8")
    assert "google_oidc" not in source and "httpx" not in source
