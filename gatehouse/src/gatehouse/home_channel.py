"""`front`'s side of the channel to `home` (CONTRACT.md sections 2.1 to 2.5).

`front` doesn't trust `home`. Whatever isn't in the contract's table fails the whole reply.
"""

from __future__ import annotations

import asyncio
import base64
import json
import os
import re
import socket
import struct
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from types import MappingProxyType
from urllib.parse import parse_qsl, urlsplit

from .front_events import FrontEventLogger
from .framing import FramingError, parse_header_lines
from .refusals import Headers, header_values
from .whitelist import USER_ID_RE

__all__ = [
    "ATTEMPT_COOKIE",
    "GOOGLE_AUTH_URL",
    "PROVIDER_PREFIX",
    "HealthMonitor",
    "HomeChannelClient",
    "HomeUnavailableError",
    "InvalidHomeReplyError",
    "ValidatedHomeReply",
    "check_google_client_id",
    "check_provider_prefix",
    "validate_home_reply",
]

ATTEMPT_COOKIE = "__Host-gh_attempt"
PROVIDER_PREFIX = "https://accounts.google.com/"
GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"

REPLY_TIMEOUT_S = 30.0
HEALTH_TIMEOUT_S = 5.0
HEALTH_EVERY_S = 5.0
HEALTHY_FOR_S = 10.0
MAX_BODY_BYTES = 1024 * 1024
MAX_HEAD_BYTES = 65536
MAX_LOCATION = 4096

_HEALTH_ROUTE = "internal_health"
_HEALTH_BODY = b'{"ok":true}'

# Section 2.3: every reply that exists, and whether it has a body.
_REPLIES = MappingProxyType(
    {
        ("home_page", 200): True,
        ("home_static", 200): True,
        ("home_static", 404): False,
        ("api_me", 200): True,
        ("api_me", 404): False,
        ("auth_start", 303): False,
        ("auth_start", 429): False,
        ("auth_callback", 200): False,
        ("auth_callback", 403): False,
        (_HEALTH_ROUTE, 200): True,
        (_HEALTH_ROUTE, 503): False,
    }
)
_STATIC_TYPES = MappingProxyType(
    {
        "css": "text/css; charset=utf-8",
        "js": "text/javascript; charset=utf-8",
        "svg": "image/svg+xml",
        "png": "image/png",
    }
)
_TYPES = MappingProxyType(
    {
        "home_page": "text/html; charset=utf-8",
        "api_me": "application/json",
        _HEALTH_ROUTE: "application/json",
    }
)

_PREFIX_RE = re.compile(r"^https://[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?(?::[0-9]{1,5})?/[\x21-\x7E]*\Z")
_LOCATION_RE = re.compile(r"^[\x21-\x7E]+\Z")
_PRINTABLE_RE = re.compile(r"^[\x21-\x7E]+\Z")
_TOKEN_RE = re.compile(r"^[A-Za-z0-9_-]{43}\Z")
_RAW_KEY_RE = re.compile(r"^[a-z_]+\Z")
_DIGITS_RE = re.compile(r"^[0-9]{1,10}\Z")
_ATTEMPT_RE = re.compile(
    rf"^{ATTEMPT_COOKIE}=[A-Za-z0-9_-]{{43}}; Path=/; Max-Age=([1-9][0-9]{{0,2}}); "
    r"Secure; HttpOnly; SameSite=Lax\Z"
)
_STATUS_LINE_RE = re.compile(rb"^HTTP/1\.[01] ([0-9]{3})(?: [\x20-\x7E]*)?\Z")
_AUTH_PARAMS = frozenset(
    {
        "response_type",
        "client_id",
        "redirect_uri",
        "scope",
        "state",
        "nonce",
        "code_challenge",
        "code_challenge_method",
        "prompt",
    }
)


class InvalidHomeReplyError(Exception):
    """`home`'s reply broke section 2.3. Nothing of it may reach a browser."""


class HomeUnavailableError(Exception):
    """`home` didn't answer, or another account did."""


@dataclass(frozen=True)
class ValidatedHomeReply:
    route: str
    status: int
    headers: Headers = field(repr=False)  # only what the browser may get
    body: bytes = field(repr=False, default=b"")
    verified_user: str | None = None


def check_provider_prefix(prefix: str) -> str:
    """A configured prefix. Without a slash after the host, another host could begin with it."""
    if _PREFIX_RE.fullmatch(prefix) is None:
        raise ValueError("invalid provider prefix")
    return prefix


def check_google_client_id(client_id: str) -> str:
    """A configured Google OAuth client_id: non-empty printable ASCII."""
    if not isinstance(client_id, str) or _PRINTABLE_RE.fullmatch(client_id) is None:
        raise ValueError("invalid google_client_id")
    return client_id


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise InvalidHomeReplyError(message)


def _check_auth_location(
    location: str,
    *,
    provider_prefix: str,
    google_client_id: str | None,
    redirect_uri: str | None,
) -> None:
    """Validate the full Google OAuth authorization URL (CONTRACT.md 1.1 section 2.3)."""
    _require(
        len(location) <= MAX_LOCATION
        and _LOCATION_RE.fullmatch(location) is not None
        and location.startswith(provider_prefix)
        and "#" not in location,
        "Location",
    )
    _require(bool(google_client_id) and bool(redirect_uri), "Location")
    base, sep, query = location.partition("?")
    parsed = urlsplit(location)
    expected = urlsplit(GOOGLE_AUTH_URL)
    _require(
        sep == "?"
        and bool(query)
        and base == GOOGLE_AUTH_URL
        and parsed.scheme == expected.scheme
        and parsed.netloc == expected.netloc
        and parsed.path == expected.path
        and parsed.fragment == "",
        "Location",
    )
    # Reject percent-encoded or malformed parameter names before decoding values.
    raw_parts = query.split("&")
    _require(len(raw_parts) == len(_AUTH_PARAMS), "Location")
    for part in raw_parts:
        raw_key, eq, _raw_val = part.partition("=")
        _require(eq == "=" and _RAW_KEY_RE.fullmatch(raw_key) is not None, "Location")
    try:
        pairs = parse_qsl(query, keep_blank_values=True, strict_parsing=True)
    except ValueError:
        raise InvalidHomeReplyError("Location") from None
    _require(len(pairs) == len(_AUTH_PARAMS), "Location")
    params: dict[str, str] = {}
    for key, value in pairs:
        _require(key not in params, "Location")
        params[key] = value
    _require(params.keys() == _AUTH_PARAMS, "Location")
    _require(
        params["response_type"] == "code"
        and params["client_id"] == google_client_id
        and params["redirect_uri"] == redirect_uri
        and params["scope"] == "openid email profile"
        and _TOKEN_RE.fullmatch(params["state"]) is not None
        and _TOKEN_RE.fullmatch(params["nonce"]) is not None
        and _TOKEN_RE.fullmatch(params["code_challenge"]) is not None
        and params["code_challenge_method"] == "S256"
        and params["prompt"] == "select_account",
        "Location",
    )


def validate_home_reply(
    route_id: str,
    status: int,
    headers: Headers,
    body: bytes,
    *,
    provider_prefix: str = PROVIDER_PREFIX,
    google_client_id: str | None = None,
    redirect_uri: str | None = None,
    static_name: str | None = None,
) -> ValidatedHomeReply:
    """Accept a reply that the table of section 2.3 allows, or raise InvalidHomeReplyError.

    `static_name` is the file asked for on `home_static`; its extension fixes the type. Without
    it, any of the four types passes.
    """
    check_provider_prefix(provider_prefix)
    headers = [(name, value) for name, value in headers]
    _require((route_id, status) in _REPLIES, "status not allowed on this route")
    has_body = _REPLIES[route_id, status]

    lengths = header_values(headers, "Content-Length")
    _require(not header_values(headers, "Transfer-Encoding"), "Transfer-Encoding")
    _require(len(lengths) == 1 and _DIGITS_RE.fullmatch(lengths[0]) is not None, "Content-Length")
    _require(int(lengths[0]) == len(body), "Content-Length differs from the body")
    _require(len(body) <= MAX_BODY_BYTES, "body too large")
    _require(bool(body) == has_body, "body missing, or present where none may be")
    kept: Headers = [("Content-Length", str(len(body)))]

    if has_body:
        types = header_values(headers, "Content-Type")
        if route_id != "home_static":
            allowed = [_TYPES[route_id]]
        elif static_name is None:
            allowed = list(_STATIC_TYPES.values())
        else:
            allowed = [_STATIC_TYPES.get(static_name.rpartition(".")[2], "")]
        _require(len(types) == 1 and types[0] in allowed, "Content-Type")
        kept.insert(0, ("Content-Type", types[0]))
    if (route_id, status) == (_HEALTH_ROUTE, 200):
        _require(body == _HEALTH_BODY, "unknown health answer")

    locations = header_values(headers, "Location")
    cookies = header_values(headers, "Set-Cookie")
    if (route_id, status) == ("auth_start", 303):
        _require(len(locations) == 1, "Location")
        _check_auth_location(
            locations[0],
            provider_prefix=provider_prefix,
            google_client_id=google_client_id,
            redirect_uri=redirect_uri,
        )
        _require(len(cookies) <= 1, "more than one Set-Cookie")
        kept.append(("Location", locations[0]))
        for cookie in cookies:
            match = _ATTEMPT_RE.fullmatch(cookie)
            _require(match is not None and int(match[1]) <= 600, "Set-Cookie")
            kept.append(("Set-Cookie", cookie))
    else:
        _require(not locations and not cookies, "Location or Set-Cookie where none may be")

    own = [(name, value) for name, value in headers if name.lower().startswith("gatehouse-")]
    verified = None
    if (route_id, status) == ("auth_callback", 200):
        _require(len(own) == 1 and own[0][0].lower() == "gatehouse-verified", "Gatehouse-Verified")
        verified = own[0][1]
        _require(USER_ID_RE.fullmatch(verified) is not None, "Gatehouse-Verified")
    else:
        _require(not own, "Gatehouse header where none may be")
    return ValidatedHomeReply(route_id, status, kept, body, verified)


def _parse_reply(data: bytes) -> tuple[int, Headers, bytes]:
    head, end, body = data.partition(b"\r\n\r\n")
    status_line, *lines = head.split(b"\r\n")
    match = _STATUS_LINE_RE.fullmatch(status_line)
    if not end or len(head) > MAX_HEAD_BYTES or match is None:
        raise InvalidHomeReplyError("malformed HTTP")
    try:
        return int(match[1]), parse_header_lines(lines), body
    except FramingError:
        raise InvalidHomeReplyError("malformed HTTP") from None


class HomeChannelClient:
    def __init__(
        self,
        socket_path: str | os.PathLike[str],
        expected_home_uid: int,
        home_host: str,
        provider_prefix: str,
        events: FrontEventLogger,
        *,
        google_client_id: str | None = None,
        reply_timeout_s: float = REPLY_TIMEOUT_S,
        health_timeout_s: float = HEALTH_TIMEOUT_S,
    ) -> None:
        self._path = os.fspath(socket_path)
        self._uid = expected_home_uid
        self._host = home_host
        self._prefix = check_provider_prefix(provider_prefix)
        self._google_client_id = (
            None if google_client_id is None else check_google_client_id(google_client_id)
        )
        self._redirect_uri = f"https://{home_host}/auth/callback"
        self._events = events
        self._reply_timeout_s = reply_timeout_s
        self._health_timeout_s = health_timeout_s

    async def fetch(
        self,
        route_id: str,
        path: str,
        *,
        source: str,
        user: str | None,
        query: str | None = None,
        attempt: str | None = None,
    ) -> ValidatedHomeReply:
        """Ask `home`. Raises HomeUnavailableError, or InvalidHomeReplyError with its event."""
        context = json.dumps({"source": source, "user": user}, separators=(",", ":"))
        encoded = base64.urlsafe_b64encode(context.encode("ascii")).decode("ascii").rstrip("=")
        headers = [("Gatehouse-Context", encoded)]
        if attempt is not None:
            if route_id not in ("auth_start", "auth_callback"):
                raise ValueError("no cookie goes to this route")
            headers.append(("Cookie", f"{ATTEMPT_COOKIE}={attempt}"))
        target = path
        if query is not None:
            if route_id != "auth_callback":
                raise ValueError("no query goes to this route")
            target = f"{path}?{query}"
        return await self._ask(route_id, target, headers, source, self._reply_timeout_s)

    async def is_healthy(self) -> bool:
        """One health check. Only a valid 200 is a good answer."""
        try:
            reply = await self._ask(
                _HEALTH_ROUTE, "/internal/health", [], None, self._health_timeout_s
            )
        except (HomeUnavailableError, InvalidHomeReplyError):
            return False
        return reply.status == 200

    # Inside

    async def _ask(
        self, route_id: str, target: str, headers: Headers, source: str | None, timeout_s: float
    ) -> ValidatedHomeReply:
        lines = [f"GET {target} HTTP/1.1", f"Host: {self._host}", "Connection: close"]
        lines += [f"{name}: {value}" for name, value in headers]
        request = "\r\n".join([*lines, "", ""]).encode("ascii")
        try:
            data = await self._exchange(request, timeout_s)
            status, reply_headers, body = _parse_reply(data)
            return validate_home_reply(
                route_id,
                status,
                reply_headers,
                body,
                provider_prefix=self._prefix,
                google_client_id=self._google_client_id,
                redirect_uri=self._redirect_uri,
                static_name=target.rpartition("/")[2] if route_id == "home_static" else None,
            )
        except InvalidHomeReplyError:
            self._events.emit("home_reply_invalid", source=source, route=route_id)
            raise

    async def _exchange(self, request: bytes, timeout_s: float) -> bytes:
        """Send the request, and read until `home` closes, as `Connection: close` asks."""
        sock: socket.socket | None = None
        writer: asyncio.StreamWriter | None = None
        data = bytearray()
        try:
            async with asyncio.timeout(timeout_s):
                sock = await self._connect()
                self._check_peer(sock)
                reader, writer = await asyncio.open_unix_connection(sock=sock)
                writer.write(request)
                await writer.drain()
                while chunk := await reader.read(65536):
                    data += chunk
                    if len(data) > MAX_HEAD_BYTES + 4 + MAX_BODY_BYTES:
                        raise InvalidHomeReplyError("reply too large")
        except (OSError, TimeoutError):
            raise HomeUnavailableError("home didn't answer") from None
        finally:
            if writer is not None:
                writer.transport.abort()
            elif sock is not None:
                sock.close()
        if not data:
            raise HomeUnavailableError("home closed the connection")
        return bytes(data)

    async def _connect(self) -> socket.socket:
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            sock.setblocking(False)
            await asyncio.get_running_loop().sock_connect(sock, self._path)
        except BaseException:
            sock.close()
            raise
        return sock

    def _check_peer(self, sock: socket.socket) -> None:
        size = struct.calcsize("3i")
        raw = sock.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, size)
        _pid, uid, _gid = struct.unpack("3i", raw)
        if uid != self._uid:
            self._events.emit("channel_server_refused")
            raise HomeUnavailableError("another account answered")


class HealthMonitor:
    """Asks `home` every 5 seconds. Healthy means a good answer less than 10 seconds ago."""

    def __init__(
        self,
        check: Callable[[], Awaitable[bool]],
        events: FrontEventLogger,
        *,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Awaitable[object]] = asyncio.sleep,
    ) -> None:
        self._check = check
        self._events = events
        self._clock = clock
        self._sleep = sleep
        self._last_good: float | None = None
        self._started = clock()
        self._reported: bool | None = None  # the last state written, None after a start

    @property
    def healthy(self) -> bool:
        """The state now. Writes the event if it has changed."""
        now = self._clock()
        healthy = self._last_good is not None and now - self._last_good < HEALTHY_FOR_S
        if healthy and self._reported is not True:
            self._reported = True
            self._events.emit("home_available")
        elif not healthy and self._reported is not False:
            # After a start, `home` has the same 10 seconds before its silence is an event.
            if self._last_good is not None or now - self._started >= HEALTHY_FOR_S:
                self._reported = False
                self._events.emit("home_unavailable")
        return healthy

    async def poll(self) -> bool:
        if await self._check():
            self._last_good = self._clock()
        return self.healthy

    async def run(self) -> None:
        while True:
            began = self._clock()
            try:
                await self.poll()
            except Exception:  # noqa: BLE001, S110 - no good answer; the loop has to go on
                pass
            await self._sleep(max(0.0, HEALTH_EVERY_S - (self._clock() - began)))
