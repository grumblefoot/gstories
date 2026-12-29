"""`home`'s server on its private Unix socket (CONTRACT.md sections 2.1 to 2.3, 2.5 and 3.2).

Only `front` may connect, which the kernel proves through SO_PEERCRED. One GET per connection. What
the contract doesn't name gets 400 with an empty body. HomeAuthHandler answers the sign-in routes
and the health check; the page, its files and `/api/me` are answered here.
"""

from __future__ import annotations

import asyncio
import base64
import contextlib
import http
import json
import os
import re
import socket
import stat
import struct
from collections.abc import Callable

from .events import EventLogger
from .framing import (
    HEAD_TIMEOUT_S,
    ClientGoneError,
    FramingError,
    RequestHead,
    StalledError,
    read_request,
)
from .home_auth import HomeAuthHandler, HomeResponse, _context_source
from .home_page import STATIC_FILES, render_home_page
from .refusals import Headers, header_values
from .whitelist import Whitelist, WhitelistError

__all__ = ["HomeServer"]

SEND_TIMEOUT_S = 30.0
SOCKET_MODE = 0o660

_STATIC_RE = re.compile(r"^/static/([a-z][a-z0-9_-]*\.(?:css|js|svg|png))\Z")
_QUERY_RE = re.compile(r"^[\x21-\x7E]{1,4096}\Z")
_PEERCRED = struct.Struct("iII")  # pid, uid, gid


def _empty(status: int) -> HomeResponse:
    return HomeResponse(status, [("Content-Length", "0")])


def _file(content_type: str, body: bytes) -> HomeResponse:
    return HomeResponse(
        200, [("Content-Type", content_type), ("Content-Length", str(len(body)))], body
    )


def _context_user(headers: Headers) -> str | None:
    """`user` from the context. Raises ValueError without exactly one well-formed context."""
    # One set of rules for both halves of `home`: only what passed them is read again here.
    if _context_source(headers) is None:
        raise ValueError("no valid context")
    raw = header_values(headers, "Gatehouse-Context")[0]
    return json.loads(base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4)))["user"]


def _peer_uid(writer: asyncio.StreamWriter) -> int:
    raw = writer.get_extra_info("socket").getsockopt(
        socket.SOL_SOCKET, socket.SO_PEERCRED, _PEERCRED.size
    )
    return _PEERCRED.unpack(raw)[1]


def _remove_stale_socket(path: str) -> None:
    """Make room for a new socket. Anything there that isn't a socket stays, and is an error."""
    try:
        mode = os.lstat(path).st_mode
    except FileNotFoundError:
        return
    if not stat.S_ISSOCK(mode):  # a symlink too, wherever it leads
        raise RuntimeError("the socket path is taken by something else")
    os.unlink(path)


class HomeServer:
    def __init__(
        self,
        socket_path: str | os.PathLike[str],
        expected_front_uid: int,
        confirm_origin: str,
        whitelist_loader: Callable[[], Whitelist],
        auth_handler: HomeAuthHandler,
        events: EventLogger,
        *,
        head_timeout_s: float = HEAD_TIMEOUT_S,
        send_timeout_s: float = SEND_TIMEOUT_S,
    ) -> None:
        self._path = os.fspath(socket_path)
        self._front_uid = expected_front_uid
        self._load_whitelist = whitelist_loader
        self._auth = auth_handler
        self._events = events
        self._head_timeout_s = head_timeout_s
        self._send_timeout_s = send_timeout_s
        # Made once, so it can't depend on who asks.
        self._page = _file("text/html; charset=utf-8", render_home_page(confirm_origin))
        self._server: asyncio.Server | None = None
        self._inode: int | None = None
        self._connections: set[asyncio.Task[None]] = set()

    # Starting and stopping

    async def start(self) -> None:
        """Make the socket and listen. `home` makes it itself, or SO_PEERCRED would lie (2.1)."""
        if self._server is not None:
            raise RuntimeError("already started")
        _remove_stale_socket(self._path)
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            sock.bind(self._path)
            # Nobody can connect before the server listens, so not under the old mode either.
            os.chmod(self._path, SOCKET_MODE)
            self._inode = os.lstat(self._path).st_ino
            # asyncio's own cleanup would log the path if it failed (GH-R21).
            self._server = await asyncio.start_unix_server(
                self.accept, sock=sock, cleanup_socket=False
            )
        except BaseException:
            sock.close()
            raise

    async def stop(self) -> None:
        server, self._server = self._server, None
        if server is not None:
            server.close()
        connections = list(self._connections)
        for task in connections:
            task.cancel()
        await asyncio.gather(*connections, return_exceptions=True)
        if server is not None:
            await server.wait_closed()
            with contextlib.suppress(OSError):
                if os.lstat(self._path).st_ino == self._inode:  # not a successor's
                    os.unlink(self._path)

    # One connection

    def accept(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        """Not a coroutine: asyncio calls it before it reads the first byte."""
        try:
            allowed = _peer_uid(writer) == self._front_uid
        except OSError:
            allowed = False
        if not allowed:
            writer.transport.abort()
            with contextlib.suppress(Exception):  # it stays refused even if the log is full
                self._events.emit("channel_client_refused")
            return
        task = asyncio.create_task(self._connection(reader, writer))
        self._connections.add(task)
        task.add_done_callback(self._connections.discard)

    async def _connection(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        try:
            try:
                head, _no_body = await read_request(
                    reader, max_body_bytes=0, head_timeout_s=self._head_timeout_s
                )
            except (StalledError, ClientGoneError):
                return
            except FramingError:
                response = _empty(400)
            else:
                response = await self.handle_request(head)
            async with asyncio.timeout(self._send_timeout_s):
                writer.write(_reply_bytes(response))
                await writer.drain()
                writer.close()
                await writer.wait_closed()
        except (Exception, asyncio.CancelledError):  # noqa: BLE001, S110
            pass  # `front` left, or this server stops. No text about it reaches a log.
        finally:
            writer.transport.abort()  # does nothing after a clean close

    # The routes

    async def handle_request(self, head: RequestHead) -> HomeResponse:
        """The answer to one well-framed request."""
        try:
            return await self._route(head)
        except Exception:  # noqa: BLE001 - a fault in this program
            # The callback always fails with 403 (2.3). Elsewhere `front` turns any status that it
            # doesn't expect into `unavailable`, which is the truth.
            return _empty(403 if head.path == "/auth/callback" else 503)

    async def _route(self, head: RequestHead) -> HomeResponse:
        path, query = head.path, head.query
        if head.method != "GET":
            return _empty(400)
        if path == "/auth/callback":
            if query is None or _QUERY_RE.fullmatch(query) is None:
                return _empty(400)
        elif query is not None:  # a bare `?` counts as one
            return _empty(400)

        if path == "/internal/health":
            return await self._ask_auth(head)
        try:
            user_id = _context_user(head.headers)
        except ValueError:
            return _empty(400)

        if path in ("/auth/start", "/auth/callback"):
            return await self._ask_auth(head)
        if path == "/":
            return self._page
        if path == "/api/me":
            return _empty(400) if user_id is None else self._api_me(user_id)
        static = _STATIC_RE.fullmatch(path)
        if static is None or len(static[1]) > 64:
            return _empty(400)
        found = STATIC_FILES.get(static[1])
        return _empty(404) if found is None else _file(*found)

    async def _ask_auth(self, head: RequestHead) -> HomeResponse:
        return await self._auth.handle_request("GET", head.path, head.query or "", head.headers)

    def _api_me(self, user_id: str) -> HomeResponse:
        """Name and services, read afresh. 404 is the contract's only "no" on this route."""
        try:
            whitelist = self._load_whitelist()
        except WhitelistError:
            return _empty(404)
        user = whitelist.users.get(user_id)
        if user is None:
            return _empty(404)
        services = [whitelist.services[service_id] for service_id in user.services]
        fields = {
            "name": user.name,
            "services": [
                {"id": service.id, "name": service.name, "kind": service.kind, "url": service.url}
                for service in services
            ],
        }
        return _file("application/json", json.dumps(fields, separators=(",", ":")).encode("utf-8"))


def _reply_bytes(response: HomeResponse) -> bytes:
    phrase = http.HTTPStatus(response.status).phrase
    headers = [*response.headers, ("Connection", "close")]
    lines = [f"HTTP/1.1 {response.status} {phrase}"]
    lines += [f"{name}: {value}" for name, value in headers]
    return "\r\n".join([*lines, "", ""]).encode("latin-1") + response.body
