#!/usr/bin/env python3
"""Plan E step 7a — stfront: strict allowlist front filter + SPM API-only local filter.

Runs under service account `stfront` (no root, no GPU, outbound to 127.0.0.1:8001 & 5050 only).
- Listener(s) on 127.0.0.1:8000 (and optional extra bind addresses from STFRONT_EXTRA_BINDS,
  bound with IP_FREEBIND so boot order against tailscaled cannot fail) -> 127.0.0.1:8001.
- Local SPM API-only listener on 127.0.0.1:5051 -> 127.0.0.1:5050.

Security properties (Plan E7a P4, S1-R3, S3-R13):
- Strips incoming X-Forwarded-For, X-Real-IP, Forwarded headers.
- Matches raw request-target path BEFORE any normalization, and forwards the EXACT matched
  request-target verbatim (never decodes/lowercases/rewrites before forwarding).
- Non-GET requests match exact (METHOD, raw_path) pairs; any %xx, backslash, dot-segment,
  repeated/trailing slash, or case difference returns generic 404 Not Found.
- Multipart uploads (Content-Type: multipart/*) are always refused (404).
- GET requests allow exact paths plus fixed static prefixes from stfront_allowlist.json;
  %xx escapes in GET paths are permitted only if they decode to no '/', '\\', NUL, or
  control char (<0x20, 0x7f), with no '.'/'..' segments or '//'.
- Unbuffered streaming for SSE/chunked responses with long generation timeouts.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import signal
import socket
import sys
import urllib.parse

IP_FREEBIND = getattr(socket, "IP_FREEBIND", 15)
STRIP_HEADERS = frozenset({b"x-forwarded-for", b"x-real-ip", b"forwarded"})
HOP_BY_HOP = frozenset({
    b"connection", b"keep-alive", b"proxy-authenticate", b"proxy-authorization",
    b"te", b"trailer", b"upgrade",
})
SINGLETON_HEADERS = frozenset({
    b"content-length", b"content-type", b"host", b"transfer-encoding",
})
HEADER_NAME_RE = re.compile(rb"^[!#$%&'*+\-.^_`|~0-9A-Za-z]+$")
CONTENT_LENGTH_RE = re.compile(rb"^[0-9]{1,10}$")

MAX_HEADER_BYTES = 65536
# 32 MiB cap: large enough for SillyTavern full-context JSON chats and settings snapshots,
# small enough to bound memory/upstream abuse.
MAX_BODY_BYTES = int(os.environ.get("STFRONT_MAX_BODY_BYTES", str(32 * 1024 * 1024)))
HEAD_TIMEOUT_S = float(os.environ.get("STFRONT_HEAD_TIMEOUT_S", "15.0"))
BODY_READ_TIMEOUT_S = float(os.environ.get("STFRONT_BODY_READ_TIMEOUT_S", "30.0"))
UPSTREAM_TIMEOUT_S = 600.0
MAX_CONNS_ST = int(os.environ.get("STFRONT_MAX_CONNS_ST", "64"))
MAX_CONNS_SPM = int(os.environ.get("STFRONT_MAX_CONNS_SPM", "64"))


class BadRequestError(Exception):
    """Raised on any HTTP framing or syntax violation; converted to generic 404."""


class ConnectionLimiter:
    """Non-queuing per-listener-group concurrent connection cap."""

    def __init__(self, limit: int) -> None:
        self.limit = limit
        self.active = 0

    def try_acquire(self) -> bool:
        if self.active >= self.limit:
            return False
        self.active += 1
        return True

    def release(self) -> None:
        self.active -= 1

GENERIC_404 = (
    b"HTTP/1.1 404 Not Found\r\n"
    b"Content-Type: text/plain; charset=utf-8\r\n"
    b"Content-Length: 10\r\n"
    b"Connection: close\r\n\r\n"
    b"Not Found\n"
)
GENERIC_502 = (
    b"HTTP/1.1 502 Bad Gateway\r\n"
    b"Content-Type: text/plain; charset=utf-8\r\n"
    b"Content-Length: 12\r\n"
    b"Connection: close\r\n\r\n"
    b"Bad Gateway\n"
)


def split_target(raw_target: str) -> tuple[str, str]:
    if "?" in raw_target:
        p, q = raw_target.split("?", 1)
        return p, "?" + q
    return raw_target, ""


def is_safe_get_path(raw_path: str) -> bool:
    if not raw_path.startswith("/") or "\\" in raw_path or "//" in raw_path:
        return False
    # Validate percent-encodings without altering raw_path
    i = 0
    n = len(raw_path)
    while i < n:
        ch = raw_path[i]
        if ord(ch) < 0x20 or ord(ch) == 0x7F:
            return False
        if ch == "%":
            if i + 2 >= n:
                return False
            hex_pair = raw_path[i + 1 : i + 3]
            try:
                val = int(hex_pair, 16)
            except ValueError:
                return False
            # Reject encoded '/', '\', '%', NUL, control chars
            if val in (0x2F, 0x5C, 0x25, 0x00) or val < 0x20 or val == 0x7F:
                return False
            i += 3
        else:
            i += 1
    # Check segments after decoding for dot-segments
    for seg in raw_path.split("/"):
        if not seg:
            continue
        dec = urllib.parse.unquote(seg)
        if dec in (".", "..") or "/" in dec or "\\" in dec:
            return False
    return True


def is_strict_non_get_path(raw_path: str) -> bool:
    if not raw_path.startswith("/"):
        return False
    if "%" in raw_path or "\\" in raw_path or "//" in raw_path:
        return False
    if len(raw_path) > 1 and raw_path.endswith("/"):
        return False
    for seg in raw_path.split("/"):
        if seg in (".", ".."):
            return False
    return True


class Allowlist:
    def __init__(self, path: str) -> None:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        st = data["sillytavern"]
        self.st_non_get: frozenset[tuple[str, str]] = frozenset(
            (m, p) for m, p in st["non_get_exact"]
        )
        self.st_get_exact: frozenset[str] = frozenset(st["get_exact"])
        self.st_get_prefixes: tuple[str, ...] = tuple(st["get_prefixes"])
        for pfx in self.st_get_prefixes:
            if pfx == "/" or not pfx.startswith("/") or not pfx.endswith("/"):
                raise ValueError(f"Invalid GET prefix in allowlist: {pfx!r}")
        self.spm_exact: frozenset[tuple[str, str]] = frozenset(
            (m, p) for m, p in data["spm_api"]["exact"]
        )

    def allow_st(self, method: str, raw_path: str, content_type: bytes) -> bool:
        if b"multipart/" in content_type.lower():
            return False
        if method == "GET":
            if not is_safe_get_path(raw_path):
                return False
            if raw_path in self.st_get_exact:
                return True
            return any(raw_path.startswith(pfx) for pfx in self.st_get_prefixes)
        if not is_strict_non_get_path(raw_path):
            return False
        return (method, raw_path) in self.st_non_get

    def allow_spm(self, method: str, raw_path: str, content_type: bytes) -> bool:
        if b"multipart/" in content_type.lower():
            return False
        if not is_strict_non_get_path(raw_path):
            return False
        return (method, raw_path) in self.spm_exact


def _has_bare_cr_or_lf(buf: bytearray) -> bool:
    """Return True if buf (which does not yet contain CRLFCRLF) has any bare LF or bare CR."""
    n = len(buf)
    for i, b in enumerate(buf):
        if b == 0x0A:
            if i == 0 or buf[i - 1] != 0x0D:
                return True
        elif b == 0x0D:
            if i + 1 < n and buf[i + 1] != 0x0A:
                return True
    return False


async def read_http_head(
    reader: asyncio.StreamReader,
    timeout: float = HEAD_TIMEOUT_S,
) -> tuple[bytes, list[tuple[bytes, bytes]], bytes] | None:
    buf = bytearray()
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout
    while b"\r\n\r\n" not in buf:
        remaining = deadline - loop.time()
        if remaining <= 0:
            raise asyncio.TimeoutError("request head timeout")
        chunk = await asyncio.wait_for(reader.read(4096), timeout=remaining)
        if not chunk:
            if not buf:
                return None
            raise BadRequestError("eof before end of headers")
        buf.extend(chunk)
        if b"\r\n\r\n" in buf:
            break
        if len(buf) > MAX_HEADER_BYTES:
            raise BadRequestError("headers too large")
        if _has_bare_cr_or_lf(buf):
            raise BadRequestError("bare CR or LF in request head")

    head_end = buf.index(b"\r\n\r\n")
    if head_end > MAX_HEADER_BYTES:
        raise BadRequestError("headers too large")
    head = bytes(buf[:head_end])
    extra = bytes(buf[head_end + 4 :])

    lines = head.split(b"\r\n")
    if not lines or not lines[0]:
        raise BadRequestError("empty request line")
    for line in lines:
        if b"\r" in line or b"\n" in line:
            raise BadRequestError("bare CR or LF in head line")

    req_line = lines[0]
    if any(b < 0x20 or b == 0x7F for b in req_line):
        raise BadRequestError("control character in request line")

    headers: list[tuple[bytes, bytes]] = []
    for line in lines[1:]:
        if not line or line.startswith((b" ", b"\t")):
            raise BadRequestError("obs-fold or empty header line")
        if b":" not in line:
            raise BadRequestError("header missing colon")
        k, v = line.split(b":", 1)
        if not HEADER_NAME_RE.fullmatch(k):
            raise BadRequestError("invalid header name")
        v = v.strip(b" \t")
        if any(b == 0x7F or (b < 0x20 and b != 0x09) for b in v):
            raise BadRequestError("control character in header value")
        headers.append((k, v))
    return req_line, headers, extra


async def pump_body(
    reader: asyncio.StreamReader,
    initial: bytes,
    writer: asyncio.StreamWriter,
    content_length: int | None,
    read_timeout: float = BODY_READ_TIMEOUT_S,
) -> bool:
    """Forward exactly content_length bytes to upstream. Return False if body ends early or times out."""
    if content_length is None or content_length == 0:
        return True
    sent = 0
    if initial:
        take = initial[:content_length]
        writer.write(take)
        sent += len(take)
        await writer.drain()
    while sent < content_length:
        more = await asyncio.wait_for(
            reader.read(min(65536, content_length - sent)),
            timeout=read_timeout,
        )
        if not more:
            return False
        writer.write(more)
        sent += len(more)
        await writer.drain()
    return True


async def handle_client(
    client_reader: asyncio.StreamReader,
    client_writer: asyncio.StreamWriter,
    upstream_host: str,
    upstream_port: int,
    checker,
    limiter: ConnectionLimiter | None = None,
    head_timeout: float = HEAD_TIMEOUT_S,
    body_read_timeout: float = BODY_READ_TIMEOUT_S,
    max_body_bytes: int = MAX_BODY_BYTES,
) -> None:
    if limiter is not None and not limiter.try_acquire():
        client_writer.close()
        try:
            await client_writer.wait_closed()
        except Exception:
            pass
        return

    up_writer: asyncio.StreamWriter | None = None
    try:
        try:
            parsed = await read_http_head(client_reader, timeout=head_timeout)
        except (BadRequestError, ValueError):
            client_writer.write(GENERIC_404)
            await client_writer.drain()
            return
        if parsed is None:
            return

        req_line, headers, initial_body = parsed
        parts = req_line.split(b" ")
        if len(parts) != 3 or not HEADER_NAME_RE.fullmatch(parts[0]) or not parts[1]:
            client_writer.write(GENERIC_404)
            await client_writer.drain()
            return
        method = parts[0].decode("ascii")
        raw_target = parts[1].decode("latin1")
        version = parts[2]
        if version not in (b"HTTP/1.1", b"HTTP/1.0"):
            client_writer.write(GENERIC_404)
            await client_writer.drain()
            return

        raw_path, _ = split_target(raw_target)
        content_type = b""
        content_length: int | None = None
        seen_singletons: set[bytes] = set()
        fwd_headers: list[tuple[bytes, bytes]] = []

        for k, v in headers:
            kl = k.lower()
            # Rule 1: refuse any Transfer-Encoding header
            if kl == b"transfer-encoding":
                client_writer.write(GENERIC_404)
                await client_writer.drain()
                return
            # Rule 9: refuse any Expect header
            if kl == b"expect":
                client_writer.write(GENERIC_404)
                await client_writer.drain()
                return
            # Rule 2: refuse duplicate Content-Length, Content-Type, Host (and TE above)
            if kl in SINGLETON_HEADERS:
                if kl in seen_singletons:
                    client_writer.write(GENERIC_404)
                    await client_writer.drain()
                    return
                seen_singletons.add(kl)
            if kl in STRIP_HEADERS or kl in HOP_BY_HOP:
                continue
            if kl == b"content-type":
                content_type = v
            elif kl == b"content-length":
                # Rule 3: 1 to 10 ASCII digits only (after OWS strip in read_http_head)
                if not CONTENT_LENGTH_RE.fullmatch(v):
                    client_writer.write(GENERIC_404)
                    await client_writer.drain()
                    return
                content_length = int(v)
                # Rule 4: enforce body size cap
                if content_length > max_body_bytes:
                    client_writer.write(GENERIC_404)
                    await client_writer.drain()
                    return
            fwd_headers.append((k, v))

        # Rule 5: GET or HEAD with non-zero Content-Length
        if method in ("GET", "HEAD") and content_length is not None and content_length != 0:
            client_writer.write(GENERIC_404)
            await client_writer.drain()
            return

        # Rule 6: refuse bytes beyond declared body
        expected_len = content_length if content_length is not None else 0
        if len(initial_body) > expected_len:
            client_writer.write(GENERIC_404)
            await client_writer.drain()
            return

        # Rule 8: refuse %25 in GET paths (double-encoding guard)
        if method == "GET" and "%25" in raw_path:
            client_writer.write(GENERIC_404)
            await client_writer.drain()
            return

        if not checker(method, raw_path, content_type):
            client_writer.write(GENERIC_404)
            await client_writer.drain()
            return

        try:
            up_reader, up_writer = await asyncio.wait_for(
                asyncio.open_connection(upstream_host, upstream_port), timeout=10.0
            )
        except OSError:
            client_writer.write(GENERIC_502)
            await client_writer.drain()
            return

        # Forward EXACT raw request-target verbatim, with Connection: close for clean framing
        out = bytearray()
        out.extend(parts[0] + b" " + parts[1] + b" HTTP/1.1\r\n")
        for k, v in fwd_headers:
            out.extend(k + b": " + v + b"\r\n")
        out.extend(b"Connection: close\r\n\r\n")
        up_writer.write(out)
        await up_writer.drain()

        body_ok = await pump_body(
            client_reader,
            initial_body,
            up_writer,
            content_length,
            read_timeout=body_read_timeout,
        )
        if not body_ok:
            # Client body ended early: close upstream without completing request
            return

        # Unbuffered streaming back to client (supports SSE and chunked responses)
        while True:
            data = await asyncio.wait_for(up_reader.read(8192), timeout=UPSTREAM_TIMEOUT_S)
            if not data:
                break
            client_writer.write(data)
            await client_writer.drain()
    except (asyncio.TimeoutError, ConnectionError, OSError):
        pass
    except Exception:
        # Never emit a traceback to client or stderr
        pass
    finally:
        if up_writer is not None:
            up_writer.close()
            try:
                await up_writer.wait_closed()
            except Exception:
                pass
        client_writer.close()
        try:
            await client_writer.wait_closed()
        except Exception:
            pass
        if limiter is not None:
            limiter.release()


def make_socket(host: str, port: int, freebind: bool = False) -> socket.socket:
    family = socket.AF_INET6 if ":" in host else socket.AF_INET
    sock = socket.socket(family, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    if freebind and family == socket.AF_INET:
        sock.setsockopt(socket.IPPROTO_IP, IP_FREEBIND, 1)
    sock.bind((host, port))
    sock.listen(128)
    sock.setblocking(False)
    return sock


async def main() -> None:
    allowlist_path = os.environ.get("STFRONT_ALLOWLIST", "/etc/gstories/stfront_allowlist.json")
    al = Allowlist(allowlist_path)

    st_port = int(os.environ.get("STFRONT_PORT", "8000"))
    st_up_port = int(os.environ.get("ST_UPSTREAM_PORT", "8001"))
    spm_port = int(os.environ.get("SPM_FILTER_PORT", "5051"))
    spm_up_port = int(os.environ.get("SPM_UPSTREAM_PORT", "5050"))
    extra_binds = [
        h.strip() for h in os.environ.get("STFRONT_EXTRA_BINDS", "").split(",") if h.strip()
    ]

    st_limiter = ConnectionLimiter(MAX_CONNS_ST)
    spm_limiter = ConnectionLimiter(MAX_CONNS_SPM)

    servers = []
    # Primary ST front listener on 127.0.0.1:8000
    s_local = await asyncio.start_server(
        lambda r, w: handle_client(r, w, "127.0.0.1", st_up_port, al.allow_st, limiter=st_limiter),
        sock=make_socket("127.0.0.1", st_port, freebind=False),
    )
    servers.append(s_local)
    print(f"[stfront] ST filter listening on 127.0.0.1:{st_port} -> 127.0.0.1:{st_up_port}", flush=True)

    # Optional tailnet IP bind with IP_FREEBIND (set in P5 via untracked local config)
    for host in extra_binds:
        s_extra = await asyncio.start_server(
            lambda r, w: handle_client(r, w, "127.0.0.1", st_up_port, al.allow_st, limiter=st_limiter),
            sock=make_socket(host, st_port, freebind=True),
        )
        servers.append(s_extra)
        print(f"[stfront] ST filter listening on extra bind port {st_port} (IP_FREEBIND)", flush=True)

    # Local SPM API-only listener on 127.0.0.1:5051 -> 127.0.0.1:5050
    s_spm = await asyncio.start_server(
        lambda r, w: handle_client(r, w, "127.0.0.1", spm_up_port, al.allow_spm, limiter=spm_limiter),
        sock=make_socket("127.0.0.1", spm_port, freebind=False),
    )
    servers.append(s_spm)
    print(f"[stfront] SPM API-only filter listening on 127.0.0.1:{spm_port} -> 127.0.0.1:{spm_up_port}", flush=True)

    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, stop.set)

    await stop.wait()
    for srv in servers:
        srv.close()
        await srv.wait_closed()


if __name__ == "__main__":
    asyncio.run(main())

