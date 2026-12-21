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
import signal
import socket
import sys
import urllib.parse

IP_FREEBIND = getattr(socket, "IP_FREEBIND", 15)
STRIP_HEADERS = frozenset({b"x-forwarded-for", b"x-real-ip", b"forwarded"})
HOP_BY_HOP = frozenset({
    b"connection", b"keep-alive", b"proxy-authenticate", b"proxy-authorization",
    b"te", b"trailers", b"upgrade",
})
MAX_HEADER_BYTES = 65536
UPSTREAM_TIMEOUT_S = 600.0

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
            # Reject encoded '/', '\', NUL, control chars
            if val in (0x2F, 0x5C, 0x00) or val < 0x20 or val == 0x7F:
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
        data = json.loads(open(path, "r", encoding="utf-8").read())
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


async def read_http_head(reader: asyncio.StreamReader) -> tuple[bytes, list[tuple[bytes, bytes]]] | None:
    buf = bytearray()
    while b"\r\n\r\n" not in buf:
        chunk = await asyncio.wait_for(reader.read(4096), timeout=30.0)
        if not chunk:
            return None
        buf.extend(chunk)
        if len(buf) > MAX_HEADER_BYTES:
            return None
    head_end = buf.index(b"\r\n\r\n")
    head = bytes(buf[:head_end])
    extra = bytes(buf[head_end + 4 :])
    # Put extra bytes back by returning them in a wrapper? Simpler: return (head, extra)
    lines = head.split(b"\r\n")
    if not lines:
        return None
    req_line = lines[0]
    headers: list[tuple[bytes, bytes]] = []
    for line in lines[1:]:
        if b":" not in line:
            return None
        k, v = line.split(b":", 1)
        headers.append((k.strip(), v.strip()))
    return req_line, headers, extra  # type: ignore[return-value]


async def pump_body(
    reader: asyncio.StreamReader,
    initial: bytes,
    writer: asyncio.StreamWriter,
    content_length: int | None,
    chunked: bool,
) -> None:
    if chunked:
        buf = bytearray(initial)
        while True:
            while b"\r\n" not in buf:
                more = await reader.read(8192)
                if not more:
                    return
                buf.extend(more)
            idx = buf.index(b"\r\n")
            size_line = bytes(buf[: idx + 2])
            del buf[: idx + 2]
            writer.write(size_line)
            size_hex = size_line.split(b";", 1)[0].strip()
            chunk_size = int(size_hex, 16)
            if chunk_size == 0:
                # Drain trailing CRLF / trailers
                while len(buf) < 2:
                    more = await reader.read(4096)
                    if not more:
                        break
                    buf.extend(more)
                writer.write(bytes(buf))
                await writer.drain()
                return
            need = chunk_size + 2
            while len(buf) < need:
                more = await reader.read(min(65536, need - len(buf)))
                if not more:
                    return
                buf.extend(more)
            writer.write(bytes(buf[:need]))
            del buf[:need]
            await writer.drain()
    elif content_length is not None and content_length > 0:
        sent = 0
        if initial:
            take = initial[:content_length]
            writer.write(take)
            sent += len(take)
            await writer.drain()
        while sent < content_length:
            more = await reader.read(min(65536, content_length - sent))
            if not more:
                break
            writer.write(more)
            sent += len(more)
            await writer.drain()


async def handle_client(
    client_reader: asyncio.StreamReader,
    client_writer: asyncio.StreamWriter,
    upstream_host: str,
    upstream_port: int,
    checker,
) -> None:
    up_writer: asyncio.StreamWriter | None = None
    try:
        parsed = await read_http_head(client_reader)
        if parsed is None:
            client_writer.write(GENERIC_404)
            await client_writer.drain()
            return
        req_line, headers, initial_body = parsed
        parts = req_line.split(b" ")
        if len(parts) != 3:
            client_writer.write(GENERIC_404)
            await client_writer.drain()
            return
        method = parts[0].decode("ascii", errors="replace")
        raw_target = parts[1].decode("latin1")
        version = parts[2]
        if version not in (b"HTTP/1.1", b"HTTP/1.0"):
            client_writer.write(GENERIC_404)
            await client_writer.drain()
            return

        raw_path, _ = split_target(raw_target)
        content_type = b""
        content_length: int | None = None
        chunked = False
        fwd_headers: list[tuple[bytes, bytes]] = []
        for k, v in headers:
            kl = k.lower()
            if kl in STRIP_HEADERS or kl in HOP_BY_HOP:
                continue
            if kl == b"content-type":
                content_type = v
            elif kl == b"content-length":
                try:
                    content_length = int(v)
                except ValueError:
                    client_writer.write(GENERIC_404)
                    await client_writer.drain()
                    return
            elif kl == b"transfer-encoding" and b"chunked" in v.lower():
                chunked = True
            fwd_headers.append((k, v))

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

        await pump_body(client_reader, initial_body, up_writer, content_length, chunked)

        # Unbuffered streaming back to client (supports SSE and chunked responses)
        while True:
            data = await asyncio.wait_for(up_reader.read(8192), timeout=UPSTREAM_TIMEOUT_S)
            if not data:
                break
            client_writer.write(data)
            await client_writer.drain()
    except (asyncio.TimeoutError, ConnectionError, OSError):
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

    servers = []
    # Primary ST front listener on 127.0.0.1:8000
    s_local = await asyncio.start_server(
        lambda r, w: handle_client(r, w, "127.0.0.1", st_up_port, al.allow_st),
        sock=make_socket("127.0.0.1", st_port, freebind=False),
    )
    servers.append(s_local)
    print(f"[stfront] ST filter listening on 127.0.0.1:{st_port} -> 127.0.0.1:{st_up_port}", flush=True)

    # Optional tailnet IP bind with IP_FREEBIND (set in P5 via untracked local config)
    for host in extra_binds:
        s_extra = await asyncio.start_server(
            lambda r, w: handle_client(r, w, "127.0.0.1", st_up_port, al.allow_st),
            sock=make_socket(host, st_port, freebind=True),
        )
        servers.append(s_extra)
        print(f"[stfront] ST filter listening on extra bind port {st_port} (IP_FREEBIND)", flush=True)

    # Local SPM API-only listener on 127.0.0.1:5051 -> 127.0.0.1:5050
    s_spm = await asyncio.start_server(
        lambda r, w: handle_client(r, w, "127.0.0.1", spm_up_port, al.allow_spm),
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

