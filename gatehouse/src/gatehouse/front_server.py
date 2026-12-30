"""`front`'s network server: the home site and the proxied port (CONTRACT.md sections 2.4 to 4.5).

One FrontServer holds what the ports share: the records, the limits on guessing and the open
replies. Each port reads one framed request per connection, makes the common checks in the
contract's order, and hands an Exchange to its handler.

The API port is open to holders of a key, once FrontServer is given the KeyStore.

Slices 4 and 5 plug in through FrontHooks: the confirm site, more home site routes and the check on
the passkey records. Their handlers get the same Exchange. They return a
FrontResponse, or None after `forward`, and refuse by raising AccessRefusedError or AnswerError.
"""

from __future__ import annotations

import asyncio
import contextlib
import http
import ipaddress
import re
import socket
import ssl
from collections.abc import Awaitable, Callable, Collection, Iterable, Mapping
from dataclasses import dataclass, field
from types import MappingProxyType

from .devices import DeviceRecordsError, DeviceStore
from .framing import (
    BODY_TIMEOUT_S,
    HEAD_TIMEOUT_S,
    MAX_CONNECTIONS,
    MAX_CONNECTIONS_PER_SOURCE,
    MAX_SERVICE_BODY_BYTES,
    MAX_SITE_BODY_BYTES,
    SITE_REQUEST_TIMEOUT_S,
    BodyReader,
    ClientGoneError,
    ConnectionLimiter,
    FramingError,
    RequestHead,
    StalledError,
    parse_header_lines,
    read_request,
)
from .front_events import FrontEventLogger
from .front_session_api import SESSION_ROUTES, FrontSessionApi
from .home_channel import (
    ATTEMPT_COOKIE,
    HealthMonitor,
    HomeChannelClient,
    HomeUnavailableError,
    InvalidHomeReplyError,
    ValidatedHomeReply,
)
from .limits import DropConnection, RefusalLimiter
from .refusals import (
    FrontResponse,
    Headers,
    Port,
    build_refusal,
    check_origin,
    header_values,
    protective_headers,
)
from .sessions import (
    SESSION_COOKIE,
    AccessRefusedError,
    SessionRecord,
    SessionStore,
    extract_single_cookie,
    format_ticket_cookie,
)
from .spm_keys import KeyInUseError, KeyRecordsError, KeyStore
from .whitelist import Whitelist, WhitelistError, strict_json

__all__ = [
    "AnswerError",
    "Exchange",
    "FrontConfig",
    "FrontHooks",
    "FrontServer",
    "FrontTimeouts",
    "OpenReplies",
    "ProxiedAllowlist",
    "expire_attempt_cookie",
    "has_keyed_service",
]

SWEEP_EVERY_S = 5.0
CONNECT_TIMEOUT_S = 10.0
SILENCE_TIMEOUT_S = 600.0
TLS_HANDSHAKE_TIMEOUT_S = 15.0
CLOSE_TIMEOUT_S = 5.0
LINGER_S = 1.0
MAX_LINGER_BYTES = 1024 * 1024
MAX_REPLY_HEAD_BYTES = 65536

GATEHOUSE_COOKIE_PREFIX = "__host-gh_"

# Never passed on to a service. `X-SPM-User` isn't in the contract's row for the proxied port, but
# SPEC GH-R14 has every identity header from a client removed.
_STRIPPED = frozenset(
    {
        "authorization",
        "remote-user",
        "x-spm-user",
        "x-forwarded-for",
        "x-real-ip",
        "forwarded",
        "connection",
        "keep-alive",
        "te",
        "trailer",
        "upgrade",
    }
)
_STRIPPED_PREFIXES = ("gatehouse-", "proxy-")

_STATIC_RE = re.compile(r"^/static/([a-z][a-z0-9_-]*\.(?:css|js|svg|png))\Z")
_QUERY_RE = re.compile(r"^[\x21-\x7E]{1,4096}\Z")
_STATUS_LINE_RE = re.compile(rb"^HTTP/1\.[01] ([2-5][0-9]{2})(?: [\x20-\x7E\x80-\xFF]*)?\Z")
_LENGTH_RE = re.compile(r"^[0-9]{1,18}\Z")
_COUNTED = frozenset({"refused", "start_again"})
_EXTRA_RECORDS = frozenset({"passkeys", "keys"})
_FINISH_ROUTES = frozenset({"signin_finish", "register_finish", "key_finish"})
# Method and raw target, matched exactly: no decoding, no query. The value is the route id.
_API_ROUTES = MappingProxyType(
    {
        ("POST", "/v1/chat/completions"): "chat_completions",
        ("GET", "/v1/models"): "models",
    }
)


def has_keyed_service(whitelist: Whitelist, user_id: str) -> bool:
    """Whether this listed person may have and use an SPM key."""
    services = whitelist.users[user_id].services
    return any(whitelist.services[name].kind == "keyed_api" for name in services)


def expire_attempt_cookie() -> str:
    return f"{ATTEMPT_COOKIE}=; Path=/; Max-Age=0; Secure; HttpOnly; SameSite=Lax"


class AnswerError(Exception):
    """Any answer of section 6 other than `refused`, which is an AccessRefusedError.

    `outcome` is the internal code. Only `start_again` needs it, as that is counted and logged.
    """

    def __init__(self, code: str, outcome: str, user_id: str | None = None) -> None:
        super().__init__(code)
        self.code = code
        self.outcome = outcome
        self.user_id = user_id


# --- The proxied service's own routes ------------------------------------------------------------

_PATH_RE = re.compile(r"^/[\x21-\x7E]*\Z")
_BAD_ESCAPE_RE = re.compile(r"%(?![0-9A-Fa-f]{2})")
_ESCAPE_RE = re.compile(r"%([0-9A-Fa-f]{2})")


def _is_plain_path(path: str) -> bool:
    """No escapes, and nothing a service could read as another path."""
    return "%" not in path and _is_safe_get_path(path) and (path == "/" or path[-1] != "/")


def _is_safe_get_path(path: str) -> bool:
    if _PATH_RE.fullmatch(path) is None or _BAD_ESCAPE_RE.search(path):
        return False
    if any(mark in path for mark in ("\\", "//", "?", "#")):
        return False
    codes = {int(code, 16) for code in _ESCAPE_RE.findall(path)}
    # An escaped `%` is out too, as in stfront: a service that decodes twice would see the rest.
    if codes & {0x25, 0x2F, 0x5C, 0x7F} or any(code <= 0x1F for code in codes):
        return False
    decoded = _ESCAPE_RE.sub(lambda match: chr(int(match[1], 16)), path)
    return not any(segment in (".", "..") for segment in decoded.split("/"))


class ProxiedAllowlist:
    """The routes of the proxied service. Paths are matched raw, and passed on unchanged."""

    def __init__(
        self,
        exact: Iterable[tuple[str, str]],
        get_prefixes: Iterable[str] = (),
    ) -> None:
        self._exact = frozenset((method, path) for method, path in exact)
        self._prefixes = tuple(get_prefixes)
        for method, path in self._exact:
            safe = _is_safe_get_path(path) if method == "GET" else _is_plain_path(path)
            if not safe or re.fullmatch(r"[A-Z]+", method) is None:
                raise ValueError("invalid route in the allowlist")
        for prefix in self._prefixes:
            if prefix == "/" or not prefix.endswith("/") or not _is_safe_get_path(prefix):
                raise ValueError("invalid prefix in the allowlist")

    @classmethod
    def from_json(cls, data: bytes, section: str = "sillytavern") -> ProxiedAllowlist:
        """Read the format of `stfront_allowlist.json`. Raises ValueError."""
        try:
            entry = strict_json(data)[section]  # type: ignore[index]
            exact = [(method, path) for method, path in entry["non_get_exact"]]
            exact += [("GET", path) for path in entry["get_exact"]]
            return cls(exact, entry["get_prefixes"])
        except (KeyError, TypeError, AttributeError):
            raise ValueError("invalid allowlist") from None

    def allows(self, method: str, path: str) -> bool:
        if method != "GET":
            return (method, path) in self._exact
        return _is_safe_get_path(path) and (
            (method, path) in self._exact or path.startswith(self._prefixes)
        )


# --- Configuration and hooks ---------------------------------------------------------------------


@dataclass(frozen=True)
class FrontTimeouts:
    head_s: float = HEAD_TIMEOUT_S
    body_s: float = BODY_TIMEOUT_S
    site_request_s: float = SITE_REQUEST_TIMEOUT_S
    connect_s: float = CONNECT_TIMEOUT_S
    silence_s: float = SILENCE_TIMEOUT_S


@dataclass(frozen=True)
class FrontConfig:
    home_origin: str
    confirm_origin: str
    proxied_origin: str
    proxied_service: str  # the id of the service in the whitelist
    user_upstreams: Mapping[str, tuple[str, int]]  # each person's own instance
    allowlist: ProxiedAllowlist
    timeouts: FrontTimeouts = FrontTimeouts()
    spm_upstreams: Mapping[str, tuple[str, int]] = MappingProxyType({})  # each person's own SPM
    max_connections_per_source: int = MAX_CONNECTIONS_PER_SOURCE
    exempt_source_address: str | None = None

    def __post_init__(self) -> None:
        origins = [self.home_origin, self.confirm_origin, self.proxied_origin]
        if len({check_origin(origin) for origin in origins}) != len(origins):
            raise ValueError("each site and service needs its own origin")
        upstreams = [*self.user_upstreams.values(), *self.spm_upstreams.values()]
        if len(set(upstreams)) != len(upstreams):
            raise ValueError("two people share an instance")
        if (
            type(self.max_connections_per_source) is not int
            or not 1 <= self.max_connections_per_source <= MAX_CONNECTIONS
        ):
            raise ValueError("invalid max_connections_per_source")
        if self.exempt_source_address is not None:
            if not isinstance(self.exempt_source_address, str):
                raise ValueError("invalid exempt_source_address")
            ipaddress.ip_address(self.exempt_source_address)


@dataclass
class Exchange:
    """One framed request that passed the common checks, and what is known about it."""

    port: Port
    source: str
    head: RequestHead
    body: bytes = field(repr=False)  # on the sites; on a service port it is still in `body_reader`
    body_reader: BodyReader | None = field(repr=False)
    client: asyncio.StreamWriter = field(repr=False)
    whitelist: Whitelist = field(repr=False)
    route: str = "none"
    extra: Headers = field(repr=False, default_factory=list)  # goes on every answer to it
    waited: bool = False  # the 5 seconds of section 4.5 are over
    counted: bool = True  # False for the one refusal that is neither counted nor logged
    answered: bool = False  # part of an answer was sent, so there can't be another
    client_reader: asyncio.StreamReader | None = field(repr=False, default=None)
    watcher: asyncio.Task[None] | None = field(repr=False, default=None)  # sees the client leave

    @property
    def headers(self) -> Headers:
        return self.head.headers


Handler = Callable[[Exchange], Awaitable[FrontResponse | None]]


@dataclass(frozen=True)
class FrontHooks:
    """What slices 4 and 5 add. The confirm site can't open without a handler. The API port needs
    one, or FrontServer's own with a KeyStore."""

    confirm_site: Handler | None = None
    api_port: Handler | None = None
    # More routes of the home site, by method and raw target: route id and handler.
    home_routes: Mapping[tuple[str, str], tuple[str, Handler]] = MappingProxyType({})
    # `passkeys` and `keys`: a check that raises means missing or damaged.
    record_checks: Mapping[str, Callable[[], object]] = MappingProxyType({})

    def __post_init__(self) -> None:
        if not self.record_checks.keys() <= _EXTRA_RECORDS:
            raise ValueError("unknown kind of record")


# --- Open replies --------------------------------------------------------------------------------


@dataclass(frozen=True)
class _OpenReply:
    owner: str  # a session id, or a key id on the API port
    user_id: str
    port: Port


class OpenReplies:
    """The replies being passed on, so that they can be cut."""

    def __init__(self) -> None:
        self._tasks: dict[asyncio.Task[object], _OpenReply] = {}

    def __len__(self) -> int:
        return len(self._tasks)

    @contextlib.contextmanager
    def opened(self, owner: str, user_id: str, port: Port):
        task = asyncio.current_task()
        assert task is not None  # noqa: S101 - only called from a connection's own task
        self._tasks[task] = _OpenReply(owner, user_id, port)
        try:
            yield
        finally:
            self._tasks.pop(task, None)

    def cut(self, owners: Collection[str]) -> None:
        self.cut_where(lambda reply: reply.owner in owners)

    def cut_where(self, unwanted: Callable[[_OpenReply], bool]) -> None:
        for task, reply in list(self._tasks.items()):
            if unwanted(reply):
                del self._tasks[task]
                task.cancel()


# --- Passing a request on ------------------------------------------------------------------------


def _is_gatehouse_cookie(pair: str) -> bool:
    # Leading `=` and spaces too: a browser may store `=name=value` and send it as `name=value`.
    return pair.lstrip("= \t").lower().startswith(GATEHOUSE_COOKIE_PREFIX)


def _headers_for_service(headers: Headers) -> Headers:
    kept: Headers = []
    for name, value in headers:
        # Some servers can't tell `Remote_User` from `Remote-User`.
        plain = name.lower().replace("_", "-")
        if plain in _STRIPPED or plain.startswith(_STRIPPED_PREFIXES):
            continue
        if plain == "cookie":
            pairs = value.split(";")
            others = [pair for pair in pairs if not _is_gatehouse_cookie(pair)]
            if len(others) != len(pairs):
                value = ";".join(others).strip(" \t;")
                if not value:
                    continue
        kept.append((name, value))
    return kept


def _headers_for_spm(headers: Headers, user_id: str) -> Headers:
    """No cookie at all, and the person of the key in place of whoever was named (section 2.6)."""
    kept = [item for item in _headers_for_service(headers) if item[0].lower() != "cookie"]
    return [*kept, ("X-SPM-User", user_id)]


def _headers_from_service(headers: Headers) -> Headers:
    return [
        (name, value)
        for name, value in headers
        if name.lower() != "connection"
        and not name.lower().startswith("gatehouse-")
        and not (name.lower() == "set-cookie" and _is_gatehouse_cookie(value))
    ]


def _head_bytes(first_line: str, headers: Headers) -> bytes:
    lines = [first_line, *(f"{name}: {value}" for name, value in headers), "", ""]
    return "\r\n".join(lines).encode("latin-1")


def _reply_length(method: str, status: int, headers: Headers) -> int | None:
    """How many bytes of body follow, or None until the service closes. Raises FramingError."""
    lengths = header_values(headers, "Content-Length")
    chunked = header_values(headers, "Transfer-Encoding")
    if len(lengths) > 1 or (lengths and chunked):
        raise FramingError("unclear length of a reply")
    if lengths and _LENGTH_RE.fullmatch(lengths[0]) is None:
        raise FramingError("bad Content-Length in a reply")
    if method == "HEAD" or status in (204, 304):
        return 0
    return int(lengths[0]) if lengths else None


async def _read_reply_head(
    reader: asyncio.StreamReader, silence_s: float
) -> tuple[bytes, int, Headers, bytes]:
    """Status line, status, headers, and what came of the body. Raises FramingError."""
    data = bytearray()
    while b"\r\n\r\n" not in data:
        if len(data) > MAX_REPLY_HEAD_BYTES:
            raise FramingError("the head of a reply is too large")
        async with asyncio.timeout(silence_s):
            chunk = await reader.read(65536)
        if not chunk:
            raise FramingError("a reply ended early")
        data += chunk
    head, _, rest = bytes(data).partition(b"\r\n\r\n")
    # Parsed strictly: a bare line feed or a folded line could hide a cookie for the browser.
    status_line, *lines = head.split(b"\r\n")
    match = _STATUS_LINE_RE.fullmatch(status_line)
    if match is None:
        raise FramingError("malformed status line in a reply")
    return status_line, int(match[1]), parse_header_lines(lines, allow_tab=True), rest


# --- The server ----------------------------------------------------------------------------------


class _HeldEvents:
    """Keeps back FrontSessionApi's `request_refused`, which is written once it is answered."""

    def __init__(self, events: FrontEventLogger) -> None:
        self._events = events
        self.refusal: dict[str, str | int | None] | None = None

    def emit(self, event: str, /, **fields: str | int | None) -> None:
        if event == "request_refused":
            self.refusal = fields
        else:
            self._events.emit(event, **fields)


@dataclass(frozen=True)
class _PortSetup:
    name: Port
    handler: Handler
    host: str | None  # the sites check `Host`
    max_body_bytes: int
    limiter: ConnectionLimiter
    tls: ssl.SSLContext | None


class FrontServer:
    def __init__(
        self,
        config: FrontConfig,
        *,
        sessions: SessionStore,
        whitelist_loader: Callable[[], Whitelist],
        devices: DeviceStore,
        limiter: RefusalLimiter,
        home: HomeChannelClient,
        health: HealthMonitor,
        events: FrontEventLogger,
        hooks: FrontHooks | None = None,
        keys: KeyStore | None = None,
        sleep: Callable[[float], Awaitable[object]] = asyncio.sleep,
    ) -> None:
        self.open_replies = OpenReplies()
        self._config = config
        self._sessions = sessions
        self._load_whitelist = whitelist_loader
        self._devices = devices
        self._limiter = limiter
        self._home = home
        self._health = health
        self._events = events
        self._hooks = hooks or FrontHooks()
        self._keys = keys
        self._record_checks = dict(self._hooks.record_checks)
        if keys is not None:
            self._record_checks["keys"] = keys.check
        self._sleep = sleep
        self._down: set[str] = set()  # kinds of records that don't load now
        self._servers: list[asyncio.Server] = []
        self._background: list[asyncio.Task[None]] = []
        self._connections: set[asyncio.Task[object]] = set()

    # Starting and stopping

    async def listen(
        self, name: Port, address: str, port: int, *, tls: ssl.SSLContext | None = None
    ) -> int:
        """Open one of the four ports on one IP address. Returns the port number."""
        handlers: dict[Port, tuple[Handler | None, str | None]] = {
            "home": (self._home_site, self._config.home_origin),
            "confirm": (
                self._confirm_site if self._hooks.confirm_site else None,
                self._config.confirm_origin,
            ),
            "proxied": (self._proxied_port, None),
            "api": (self._hooks.api_port or (self._api_port if self._keys else None), None),
        }
        handler, origin = handlers[name]
        if handler is None:
            raise ValueError("this port has no handler")
        exempt = (
            str(ipaddress.ip_address(self._config.exempt_source_address))
            if self._config.exempt_source_address is not None
            else None
        )
        setup = _PortSetup(
            name=name,
            handler=handler,
            host=origin.removeprefix("https://") if origin else None,
            max_body_bytes=MAX_SITE_BODY_BYTES if origin else MAX_SERVICE_BODY_BYTES,
            limiter=ConnectionLimiter(
                per_source_limit=self._config.max_connections_per_source,
                exempt_source=exempt,
            ),
            tls=tls,
        )
        # One address family, so that a device has one address (section 2.2).
        ip = ipaddress.ip_address(address)
        sock = socket.socket(socket.AF_INET6 if ip.version == 6 else socket.AF_INET)
        try:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            if ip.version == 6:
                sock.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)
            sock.bind((address, port))
            sock.setblocking(False)
            server = await asyncio.start_server(
                lambda reader, writer: self._connection(reader, writer, setup), sock=sock
            )
        except BaseException:
            sock.close()
            raise
        self._servers.append(server)
        return sock.getsockname()[1]

    def start_background(self) -> None:
        """Start the health checks and the sweep. Without them `front` never becomes healthy."""
        self._background += [
            asyncio.create_task(self._health.run()),
            asyncio.create_task(self._sweep_forever()),
        ]

    async def stop(self) -> None:
        for server in self._servers:
            server.close()
        tasks = [*self._background, *self._connections]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        for server in self._servers:
            await server.wait_closed()
        self._servers.clear()
        self._background.clear()

    # Records, and ending what is no longer allowed

    def sweep(self) -> None:
        """Read every record again, and cut the replies that may not go on (sections 2.5, 3.7)."""
        for kind in self._record_checks:
            if self._check_extra(kind) and kind == "keys":
                self._sweep_keys()
        self._check_devices()
        whitelist = self._read_whitelist()
        if whitelist is None:
            return
        self._reconcile(whitelist)

    def _sweep_keys(self) -> None:
        """Cut the replies on every key that expired, or that is gone for whatever reason."""
        if self._keys is not None:
            live = self._keys.sweep()
            self.open_replies.cut_where(
                lambda reply: reply.port == "api" and reply.owner not in live
            )

    async def _sweep_forever(self) -> None:
        while True:
            try:
                self.sweep()
            except Exception:  # noqa: BLE001 - if it can't be checked, nothing stays open
                self.open_replies.cut_where(lambda _reply: True)
            await self._sleep(SWEEP_EVERY_S)

    def _note(self, kind: str, *, loaded: bool) -> bool:
        """One event each time a kind of record stops loading."""
        if loaded:
            self._down.discard(kind)
        elif kind not in self._down:
            self._down.add(kind)
            self._events.emit("records_unavailable", outcome=kind)
        return loaded

    def _read_whitelist(self) -> Whitelist | None:
        try:
            whitelist = self._load_whitelist()
        except WhitelistError:
            self.open_replies.cut_where(lambda _reply: True)
            self._note("whitelist", loaded=False)
            return None
        self._note("whitelist", loaded=True)
        return whitelist

    def _check_devices(self) -> bool:
        try:
            self._devices.check()
        except DeviceRecordsError:
            return self._note("devices", loaded=False)
        return self._note("devices", loaded=True)

    def _check_extra(self, kind: str) -> bool:
        try:
            self._record_checks[kind]()
        except Exception:  # noqa: BLE001 - whatever is wrong with it, it can't be used
            if kind == "keys":
                self.open_replies.cut_where(lambda reply: reply.port == "api")
            return self._note(kind, loaded=False)
        return self._note(kind, loaded=True)

    def current_whitelist(self) -> Whitelist:
        """The whitelist, if nothing at all is missing (section 2.5)."""
        # All are looked at, so that each one missing gets its event.
        others = [self._check_devices(), *map(self._check_extra, self._record_checks)]
        whitelist = self._read_whitelist()
        if whitelist is None or not all(others):
            raise AnswerError("unavailable", "records_damaged")
        if not self._health.healthy:
            raise AnswerError("unavailable", "home_down")
        return whitelist

    def _reconcile(self, whitelist: Whitelist) -> None:
        self.open_replies.cut(self._sessions.reconcile_whitelist(whitelist))
        self.open_replies.cut_where(lambda reply: not self._may_go_on(whitelist, reply))

    def _may_go_on(self, whitelist: Whitelist, reply: _OpenReply) -> bool:
        """Whether the person is still listed and still has the service of this port."""
        if reply.user_id not in whitelist.users:
            return False
        if reply.port == "api":
            return has_keyed_service(whitelist, reply.user_id)
        return self._has_service(whitelist, reply.user_id)

    def _has_service(self, whitelist: Whitelist, user_id: str) -> bool:
        service = whitelist.services.get(self._config.proxied_service)
        return (
            service is not None
            and service.kind == "proxied"
            and service.id in whitelist.users[user_id].services
        )

    def start_session(
        self, user_id: str, source: str, *, replace_cookie: str | None = None
    ) -> tuple[str, SessionRecord]:
        """For slice 4, after a passkey. Returns the cookie's value and the session.

        The device is recorded first: if that fails, DeviceRecordsError and no session.
        """
        self._devices.record_device_use(user_id, source, kind="session")
        raw, record, ended = self._sessions.create_session(
            user_id, source, replace_cookie=replace_cookie
        )
        self.open_replies.cut(ended)
        return raw, record

    # One connection

    async def _connection(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter, setup: _PortSetup
    ) -> None:
        peer = writer.get_extra_info("peername")
        peer_ip = str(ipaddress.ip_address(peer[0])) if peer else None
        if not setup.limiter.try_acquire(peer_ip):
            writer.transport.abort()
            return
        task = asyncio.current_task()
        assert task is not None  # noqa: S101 - asyncio runs this as a task
        self._connections.add(task)
        try:
            if setup.tls is not None:
                # Here and not in start_server, so that handshakes count towards the 64. Nothing
                # may be awaited before this, or the first bytes would be read as plain text.
                await writer.start_tls(setup.tls, ssl_handshake_timeout=TLS_HANDSHAKE_TIMEOUT_S)
            await self._serve(reader, writer, setup)
            async with asyncio.timeout(CLOSE_TIMEOUT_S):
                writer.close()
                await writer.wait_closed()
        except (Exception, asyncio.CancelledError):  # noqa: BLE001
            # Cut, dropped, stalled, gone, or a fault. No text about it reaches a log or a visitor.
            pass
        finally:
            writer.transport.abort()  # does nothing after a clean close
            self._connections.discard(task)
            setup.limiter.release(peer_ip)

    async def _serve(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter, setup: _PortSetup
    ) -> None:
        # The connection's own address. No header is ever asked.
        address = writer.get_extra_info("peername")[0]
        try:
            source = self._devices.source_for_address(address)
        except DeviceRecordsError:
            source = None

        body_reader, body, framing_ok = None, b"", True
        try:
            if setup.host is not None:
                async with asyncio.timeout(self._config.timeouts.site_request_s):
                    head, body_reader = await read_request(
                        reader,
                        max_body_bytes=setup.max_body_bytes,
                        head_timeout_s=self._config.timeouts.head_s,
                        body_timeout_s=self._config.timeouts.body_s,
                    )
                    body = await body_reader.read_all()
            else:
                head, body_reader = await read_request(
                    reader,
                    max_body_bytes=setup.max_body_bytes,
                    head_timeout_s=self._config.timeouts.head_s,
                    body_timeout_s=self._config.timeouts.body_s,
                )
        except (StalledError, ClientGoneError, TimeoutError):
            return
        except FramingError as error:
            framing_ok = False
            if error.head is None and body_reader is None:
                if source is None:
                    return
                head = RequestHead("", "", [])
            elif error.head is not None:
                head = error.head

        nobody = Whitelist(services={}, users={})
        exchange = Exchange(
            setup.name, source or "", head, body, body_reader, writer, nobody, client_reader=reader
        )
        if setup.name == "home" and (head.method, head.path) == ("GET", "/auth/callback"):
            exchange.extra.append(("Set-Cookie", expire_attempt_cookie()))

        response = await self._answer(exchange, setup, framing_ok=framing_ok)
        if response is None:
            return
        await self._send(exchange, response)
        if not framing_ok or (body_reader is not None and body_reader.remaining):
            await self._linger(reader, writer)

    async def _answer(
        self, exchange: Exchange, setup: _PortSetup, *, framing_ok: bool
    ) -> FrontResponse | None:
        """The checks of section 3.1 in their order, then the port's handler."""
        try:
            try:
                if not exchange.source:
                    self._check_devices()
                    raise AnswerError("unavailable", "records_damaged")
                if not framing_ok:
                    raise AccessRefusedError("bad_framing")
                exchange.whitelist = self.current_whitelist()
                if setup.host is not None and header_values(exchange.headers, "Host") != [
                    setup.host
                ]:
                    raise AccessRefusedError("wrong_host")
                return await setup.handler(exchange)
            except FramingError as error:
                # In a body on its way to a service, which so never gets all of it.
                if isinstance(error, StalledError):
                    raise DropConnection from None
                raise AccessRefusedError("bad_framing") from None
            except DeviceRecordsError:
                self._check_devices()
                raise AnswerError("unavailable", "records_damaged") from None
            except KeyRecordsError:
                self._check_extra("keys")
                raise AnswerError("unavailable", "records_damaged") from None
        except AccessRefusedError as refusal:
            return await self._refuse(exchange, "refused", refusal.outcome, refusal.user_id)
        except AnswerError as answer:
            return await self._refuse(exchange, answer.code, answer.outcome, answer.user_id)
        except (DropConnection, OSError):
            raise
        except Exception:  # noqa: BLE001 - a fault in this program lets nobody in
            return await self._refuse(exchange, "unavailable", "", None)

    async def _refuse(
        self, exchange: Exchange, code: str, outcome: str, user_id: str | None
    ) -> FrontResponse:
        if exchange.answered:
            raise DropConnection
        if code in _COUNTED and exchange.counted:
            source = exchange.source
            await self._limiter.refusal(source, already_waited=exchange.waited)
            self._events.emit(
                "request_refused",
                user=user_id,
                source=source,
                route=exchange.route,
                outcome=outcome,
            )
            if exchange.route == "auth_callback":
                self._events.emit("signin_refused", user=user_id, source=source, outcome=outcome)
            elif code == "start_again" and exchange.route in _FINISH_ROUTES:
                self._events.emit(
                    "passkey_failed",
                    user=user_id,
                    source=source,
                    route=exchange.route,
                    outcome=outcome,
                )
        return build_refusal(
            code,
            port=exchange.port,
            request_headers=exchange.headers,
            home_origin=self._config.home_origin,
        )

    async def _send(self, exchange: Exchange, response: FrontResponse) -> None:
        phrase = http.HTTPStatus(response.status).phrase
        headers = [*response.headers, *exchange.extra, ("Connection", "close")]
        exchange.answered = True
        writer = exchange.client
        writer.write(_head_bytes(f"HTTP/1.1 {response.status} {phrase}", headers) + response.body)
        async with asyncio.timeout(self._config.timeouts.body_s):
            await writer.drain()

    async def _linger(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        """Take in a little of what is unread. Closing at once could wipe out the answer."""
        with contextlib.suppress(OSError):
            async with asyncio.timeout(LINGER_S):
                if writer.can_write_eof():
                    writer.write_eof()
                taken = 0
                while taken < MAX_LINGER_BYTES and (chunk := await reader.read(65536)):
                    taken += len(chunk)

    # The home site (sections 3.2 and 3.3)

    async def _home_site(self, exchange: Exchange) -> FrontResponse | None:
        try:
            return await self._home_route(exchange)
        finally:
            self._reconcile_now()

    async def _confirm_site(self, exchange: Exchange) -> FrontResponse | None:
        assert self._hooks.confirm_site is not None  # noqa: S101 - `listen` checked it
        try:
            return await self._hooks.confirm_site(exchange)
        finally:
            self._reconcile_now()

    def _reconcile_now(self) -> None:
        # Whoever left the whitelist loses everything now, not only when they come back. Read
        # again, because `home` may have taken a while and someone may have been added.
        whitelist = self._read_whitelist()
        if whitelist is not None:
            self._reconcile(whitelist)

    async def _home_route(self, exchange: Exchange) -> FrontResponse | None:
        key = (exchange.head.method, exchange.head.target)
        if key == ("GET", "/"):
            exchange.route = "home_page"
            return await self._from_home(exchange, self._visitor(exchange))
        if key == ("GET", "/api/me"):
            return await self._api_me(exchange)
        if key == ("GET", "/auth/start"):
            return await self._auth_start(exchange)
        if (exchange.head.method, exchange.head.path) == ("GET", "/auth/callback"):
            return await self._auth_callback(exchange)
        if key in SESSION_ROUTES:
            return self._session_route(exchange)
        if key in self._hooks.home_routes:
            exchange.route, handler = self._hooks.home_routes[key]
            return await handler(exchange)
        static = _STATIC_RE.fullmatch(key[1])
        if key[0] == "GET" and static is not None and len(static[1]) <= 64:
            exchange.route = "home_static"
            return await self._from_home(exchange, self._visitor(exchange))
        raise AccessRefusedError("wrong_route")

    def check_signed_in(self, exchange: Exchange, *, touch: bool = True) -> SessionRecord:
        """The session of the contract's word "signed in", or AccessRefusedError."""
        cookie = extract_single_cookie(exchange.headers, SESSION_COOKIE)
        return self._sessions.check_session(
            cookie, exchange.source, exchange.whitelist, touch=touch
        )

    def _visitor(self, exchange: Exchange) -> str | None:
        """For the routes open to anyone: who this is, or None."""
        try:
            return self.check_signed_in(exchange).user_id
        except AccessRefusedError:
            return None

    async def _ask_home(
        self, exchange: Exchange, user: str | None, *, attempt: str | None = None
    ) -> ValidatedHomeReply:
        try:
            return await self._home.fetch(
                exchange.route,
                exchange.head.path,
                source=exchange.source,
                user=user,
                query=exchange.head.query,
                attempt=attempt,
            )
        except HomeUnavailableError:
            raise AnswerError("unavailable", "home_down") from None
        except InvalidHomeReplyError:
            raise AnswerError("unavailable", "bad_home_reply") from None

    async def _from_home(self, exchange: Exchange, user: str | None) -> FrontResponse:
        reply = await self._ask_home(exchange, user)
        if reply.status == 404:
            raise AccessRefusedError("home_not_found", user)
        return FrontResponse(
            reply.status, [*reply.headers, *protective_headers("home")], reply.body
        )

    async def _api_me(self, exchange: Exchange) -> FrontResponse:
        exchange.route = "api_me"
        # Every signed-out visit asks this once. A bad cookie is a refusal like any other.
        exchange.counted = any(
            pair.partition("=")[0].strip(" \t") == SESSION_COOKIE
            for line in header_values(exchange.headers, "Cookie")
            for pair in line.split(";")
        )
        return await self._from_home(exchange, self.check_signed_in(exchange).user_id)

    async def _hold_back(self, exchange: Exchange) -> None:
        """The device limit on sign-in steps (section 4.5)."""
        exchange.waited = await self._limiter.sign_in_step(exchange.source)
        if exchange.waited:
            exchange.whitelist = self.current_whitelist()  # things may have changed meanwhile

    async def _auth_start(self, exchange: Exchange) -> FrontResponse:
        exchange.route = "auth_start"
        site = header_values(exchange.headers, "Sec-Fetch-Site")
        if header_values(exchange.headers, "Sec-Fetch-Mode") != ["navigate"] or site not in (
            ["none"],
            ["same-origin"],
        ):
            raise AccessRefusedError("wrong_fetch")
        await self._hold_back(exchange)
        attempt = extract_single_cookie(exchange.headers, ATTEMPT_COOKIE)
        reply = await self._ask_home(exchange, self._visitor(exchange), attempt=attempt)
        if reply.status == 429:
            raise AnswerError("try_later", "too_many_starts")
        return FrontResponse(303, [*reply.headers, *protective_headers("home")])

    async def _auth_callback(self, exchange: Exchange) -> FrontResponse:
        exchange.route = "auth_callback"
        if _QUERY_RE.fullmatch(exchange.head.query or "") is None:
            raise AccessRefusedError("wrong_route")
        await self._hold_back(exchange)
        attempt = extract_single_cookie(exchange.headers, ATTEMPT_COOKIE)
        reply = await self._ask_home(exchange, self._visitor(exchange), attempt=attempt)
        if reply.verified_user is None:
            raise AccessRefusedError("home_refused")
        # Section 2.4. `home` may have taken a while, so the whitelist is read again.
        exchange.whitelist = self.current_whitelist()
        if reply.verified_user not in exchange.whitelist.users:
            raise AccessRefusedError("not_listed")
        raw, _ticket = self._sessions.create_ticket(reply.verified_user, exchange.source)
        headers = [
            ("Content-Length", "0"),
            ("Location", f"{self._config.confirm_origin}/signin"),
            ("Set-Cookie", format_ticket_cookie(raw)),
            *protective_headers("home"),
        ]
        return FrontResponse(303, headers)

    def _session_route(self, exchange: Exchange) -> FrontResponse:
        """FrontSessionApi's answer. Its refusals go the same way as all others."""
        held = _HeldEvents(self._events)
        api = FrontSessionApi(
            self._config.home_origin,
            self._config.confirm_origin,
            self._sessions,
            lambda: exchange.whitelist,
            held,  # type: ignore[arg-type]
            on_sessions_ended=self.open_replies.cut,
        )
        head = exchange.head
        exchange.route = SESSION_ROUTES[head.method, head.target]
        response = api.handle(
            head.method, head.target, head.headers, exchange.body, exchange.source
        )
        if held.refusal is not None:
            raise AccessRefusedError(held.refusal["outcome"], held.refusal["user"])
        return response

    # The proxied port (sections 2.6 and 3.7)

    async def _proxied_port(self, exchange: Exchange) -> None:
        head = exchange.head
        if not self._config.allowlist.allows(head.method, head.path):
            raise AccessRefusedError("wrong_route")
        exchange.route = "proxied"
        try:
            session = self.check_signed_in(exchange, touch=False)
        finally:
            self._reconcile(exchange.whitelist)
        user_id = session.user_id
        if not self._has_service(exchange.whitelist, user_id):
            raise AccessRefusedError("no_service", user_id)
        if head.method != "GET" and header_values(head.headers, "Origin") != [
            self._config.proxied_origin
        ]:
            raise AccessRefusedError("wrong_origin", user_id)
        self.check_signed_in(exchange)  # accepted, so it counts as use
        upstream = self._config.user_upstreams.get(user_id)
        if upstream is None:
            raise AnswerError("unavailable", "service_down")
        await self.forward(
            exchange,
            upstream,
            _headers_for_service(head.headers),
            owner=session.session_id,
            user_id=user_id,
        )

    # The API port (sections 2.6 and 3.7)

    async def _api_port(self, exchange: Exchange) -> None:
        assert self._keys is not None  # noqa: S101 - `listen` checked it
        head = exchange.head
        route = _API_ROUTES.get((head.method, head.target))
        if route is None:
            raise AccessRefusedError("wrong_route")
        exchange.route = route
        self._reconcile(exchange.whitelist)
        key = self._keys.verify_authorization(header_values(head.headers, "Authorization"))
        if key is None:
            raise AccessRefusedError("bad_key")
        user_id = key.user_id
        if user_id not in exchange.whitelist.users:
            raise AccessRefusedError("not_listed", user_id)
        if not has_keyed_service(exchange.whitelist, user_id):
            raise AccessRefusedError("no_service", user_id)
        self._devices.record_device_use(user_id, exchange.source, kind="key", key_id=key.key_id)
        self._keys.record_use(key)
        # The model list never takes the slot of the one chat in progress.
        chat = route == "chat_completions"
        slot = self._keys.chat_slot(key.key_id) if chat else contextlib.nullcontext()
        try:
            with slot:
                upstream = self._config.spm_upstreams.get(user_id)
                if upstream is None:
                    raise AnswerError("unavailable", "service_down")
                await self.forward(
                    exchange,
                    upstream,
                    _headers_for_spm(head.headers, user_id),
                    owner=key.key_id,
                    user_id=user_id,
                    watch_client=True,
                )
        except KeyInUseError:
            raise AnswerError("busy", "key_in_use", user_id) from None

    def _watch_client(self, exchange: Exchange) -> None:
        """End this connection as soon as the client leaves, also while nothing is being sent.

        Only once the whole body is in, as nothing else may read from the client then. Bytes
        beyond the body end the connection too.
        """
        connection = asyncio.current_task()
        reader = exchange.client_reader
        assert connection is not None and reader is not None  # noqa: S101 - set by `_serve`

        async def watch() -> None:
            with contextlib.suppress(OSError):
                await reader.read(1)
            connection.cancel()  # the same way out as a reply that is cut

        exchange.watcher = asyncio.create_task(watch())

    async def forward(
        self,
        exchange: Exchange,
        upstream: tuple[str, int],
        headers: Headers,
        *,
        owner: str,
        user_id: str,
        watch_client: bool = False,
    ) -> None:
        """Pass the request on, and the reply back as it arrives. `owner` is for cutting it.

        With `watch_client` the request to the service ends as soon as the client leaves.
        """
        times = self._config.timeouts
        service: asyncio.StreamWriter | None = None
        with self.open_replies.opened(owner, user_id, exchange.port):
            try:
                try:
                    async with asyncio.timeout(times.connect_s):
                        reader, service = await asyncio.open_connection(*upstream)
                except OSError:
                    raise AnswerError("unavailable", "service_down") from None
                await self._send_to_service(exchange, service, headers, watch_client)
                try:
                    status_line, status, reply_headers, rest = await _read_reply_head(
                        reader, times.silence_s
                    )
                    length = _reply_length(exchange.head.method, status, reply_headers)
                except (FramingError, OSError):
                    raise AnswerError("unavailable", "service_down") from None
                await self._pass_back(exchange, reader, status_line, reply_headers, rest, length)
            finally:
                if exchange.watcher is not None:
                    exchange.watcher.cancel()
                if service is not None:
                    service.transport.abort()

    async def _send_to_service(
        self,
        exchange: Exchange,
        service: asyncio.StreamWriter,
        headers: Headers,
        watch_client: bool,
    ) -> None:
        head = exchange.head
        body_reader = exchange.body_reader
        assert body_reader is not None  # noqa: S101 - every request has one
        first_line = f"{head.method} {head.target} HTTP/1.1"
        chunk = _head_bytes(first_line, [*headers, ("Connection", "close")])
        while chunk:
            if watch_client and exchange.watcher is None and not body_reader.remaining:
                self._watch_client(exchange)
            try:
                service.write(chunk)
                async with asyncio.timeout(self._config.timeouts.silence_s):
                    await service.drain()
            except OSError:
                raise AnswerError("unavailable", "service_down") from None
            chunk = await body_reader.read()

    async def _pass_back(
        self,
        exchange: Exchange,
        reader: asyncio.StreamReader,
        status_line: bytes,
        headers: Headers,
        chunk: bytes,
        length: int | None,
    ) -> None:
        silence_s = self._config.timeouts.silence_s
        client = exchange.client
        exchange.answered = True
        kept = [*_headers_from_service(headers), ("Connection", "close")]
        client.write(_head_bytes(status_line.decode("latin-1"), kept))
        while True:
            if length is not None:
                chunk = chunk[:length]
                length -= len(chunk)
            client.write(chunk)
            async with asyncio.timeout(silence_s):
                await client.drain()
            if length == 0:
                return
            async with asyncio.timeout(silence_s):
                chunk = await reader.read(65536)
            if not chunk:
                if length:
                    raise DropConnection  # the service broke off, and the visitor must see that
                return
