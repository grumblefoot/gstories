#!/usr/bin/env python3
"""Offline unit tests for stfront.py (Plan E7a fix1, S3-R20 / S3-C14).

Uses standard library only (unittest + asyncio). Starts stfront handlers against a
fake local upstream that records every raw byte received.
"""

from __future__ import annotations

import asyncio
import importlib.util
import os
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ALLOWLIST_PATH = str(HERE / "stfront_allowlist.json")

_spec = importlib.util.spec_from_file_location("stfront", str(HERE / "stfront.py"))
assert _spec and _spec.loader
stfront = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(stfront)


class FakeUpstream:
    """Local TCP server that records every raw byte received per connection."""

    def __init__(self, responder=None) -> None:
        self.received: list[bytes] = []
        self.responder = responder
        self.server: asyncio.AbstractServer | None = None
        self.port: int = 0

    async def start(self) -> None:
        self.server = await asyncio.start_server(self._handle, "127.0.0.1", 0)
        self.port = self.server.sockets[0].getsockname()[1]

    async def stop(self) -> None:
        if self.server is not None:
            self.server.close()
            await self.server.wait_closed()

    def total_bytes(self) -> int:
        return sum(len(b) for b in self.received)

    def clear(self) -> None:
        self.received.clear()

    async def _handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        buf = bytearray()
        try:
            if self.responder is not None:
                await self.responder(reader, writer, buf)
            else:
                # Read head + declared Content-Length (or until EOF)
                while b"\r\n\r\n" not in buf:
                    chunk = await asyncio.wait_for(reader.read(4096), timeout=2.0)
                    if not chunk:
                        break
                    buf.extend(chunk)
                if b"\r\n\r\n" in buf:
                    head_end = buf.index(b"\r\n\r\n")
                    head = bytes(buf[:head_end])
                    cl = 0
                    for line in head.split(b"\r\n")[1:]:
                        if line.lower().startswith(b"content-length:"):
                            cl = int(line.split(b":", 1)[1].strip())
                    body_have = len(buf) - (head_end + 4)
                    while body_have < cl:
                        chunk = await asyncio.wait_for(reader.read(4096), timeout=2.0)
                        if not chunk:
                            break
                        buf.extend(chunk)
                        body_have += len(chunk)
                self.received.append(bytes(buf))
                body = b'{"ok":true}'
                resp = (
                    b"HTTP/1.1 200 OK\r\n"
                    b"Content-Type: application/json\r\n"
                    b"Content-Length: " + str(len(body)).encode() + b"\r\n"
                    b"Connection: close\r\n\r\n" + body
                )
                writer.write(resp)
                await writer.drain()
        except Exception:
            if buf:
                self.received.append(bytes(buf))
        finally:
            writer.close()
            try:
                await writer.wait_closed()
            except Exception:
                pass


class StfrontTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.al = stfront.Allowlist(ALLOWLIST_PATH)
        self.st_up = FakeUpstream()
        self.spm_up = FakeUpstream()
        await self.st_up.start()
        await self.spm_up.start()

        self.st_limiter = stfront.ConnectionLimiter(64)
        self.spm_limiter = stfront.ConnectionLimiter(64)

        self.st_srv = await asyncio.start_server(
            lambda r, w: stfront.handle_client(
                r, w, "127.0.0.1", self.st_up.port, self.al.allow_st,
                limiter=self.st_limiter, head_timeout=2.0, body_read_timeout=2.0,
            ),
            "127.0.0.1",
            0,
        )
        self.st_port = self.st_srv.sockets[0].getsockname()[1]

        self.spm_srv = await asyncio.start_server(
            lambda r, w: stfront.handle_client(
                r, w, "127.0.0.1", self.spm_up.port, self.al.allow_spm,
                limiter=self.spm_limiter, head_timeout=2.0, body_read_timeout=2.0,
            ),
            "127.0.0.1",
            0,
        )
        self.spm_port = self.spm_srv.sockets[0].getsockname()[1]

    async def asyncTearDown(self) -> None:
        for srv in (self.st_srv, self.spm_srv):
            srv.close()
            await srv.wait_closed()
        await self.st_up.stop()
        await self.spm_up.stop()

    async def send_raw(self, payload: bytes, port: int | None = None) -> bytes:
        target_port = port if port is not None else self.st_port
        reader, writer = await asyncio.open_connection("127.0.0.1", target_port)
        try:
            writer.write(payload)
            await writer.drain()
            return await asyncio.wait_for(reader.read(), timeout=3.0)
        finally:
            writer.close()
            try:
                await writer.wait_closed()
            except Exception:
                pass

    def assert_refused_404_zero_upstream(self, resp: bytes, upstream: FakeUpstream | None = None) -> None:
        up = upstream if upstream is not None else self.st_up
        self.assertEqual(resp, stfront.GENERIC_404, f"Expected generic 404, got {resp!r}")
        self.assertEqual(up.total_bytes(), 0, f"Upstream received bytes: {up.received!r}")

    # --- Rule 1: Transfer-Encoding + chunked smuggling ---

    async def test_rule1_transfer_encoding_refused(self) -> None:
        for te_val in (b"chunked", b"identity", b"gzip", b"gzip, chunked"):
            self.st_up.clear()
            req = (
                b"POST /api/ping HTTP/1.1\r\n"
                b"Host: localhost\r\n"
                b"Transfer-Encoding: " + te_val + b"\r\n\r\n"
                b"0\r\n\r\n"
            )
            resp = await self.send_raw(req)
            self.assert_refused_404_zero_upstream(resp)

    async def test_chunked_smuggling_hidden_second_request(self) -> None:
        req = (
            b"POST /api/ping HTTP/1.1\r\n"
            b"Host: localhost\r\n"
            b"Transfer-Encoding: chunked\r\n\r\n"
            b"0\r\n\r\n"
            b"POST /api/users/change-password HTTP/1.1\r\n"
            b"Host: localhost\r\n"
            b"Content-Length: 2\r\n\r\n{}"
        )
        resp = await self.send_raw(req)
        self.assert_refused_404_zero_upstream(resp)

    # --- Rule 2: Duplicate singleton headers ---

    async def test_rule2_duplicate_headers_refused(self) -> None:
        cases = [
            # Duplicate Content-Length
            (
                b"POST /api/ping HTTP/1.1\r\n"
                b"Host: localhost\r\n"
                b"Content-Length: 2\r\n"
                b"content-length: 2\r\n\r\n{}"
            ),
            # Duplicate Content-Type (JSON then multipart)
            (
                b"POST /api/ping HTTP/1.1\r\n"
                b"Host: localhost\r\n"
                b"Content-Type: application/json\r\n"
                b"Content-Type: multipart/form-data; boundary=x\r\n"
                b"Content-Length: 2\r\n\r\n{}"
            ),
            # Duplicate Content-Type (multipart then JSON)
            (
                b"POST /api/ping HTTP/1.1\r\n"
                b"Host: localhost\r\n"
                b"Content-Type: multipart/form-data; boundary=x\r\n"
                b"Content-Type: application/json\r\n"
                b"Content-Length: 2\r\n\r\n{}"
            ),
            # Duplicate Host
            (
                b"GET /version HTTP/1.1\r\n"
                b"Host: localhost\r\n"
                b"host: evil.local\r\n\r\n"
            ),
        ]
        for req in cases:
            self.st_up.clear()
            resp = await self.send_raw(req)
            self.assert_refused_404_zero_upstream(resp)

    # --- Rule 3: Content-Length format ---

    async def test_rule3_invalid_content_length_refused(self) -> None:
        for bad_cl in (b"+5", b"-5", b"5_0", b"5 0", b"0x5", b"", b"abc", b"10000000000"):
            self.st_up.clear()
            req = (
                b"POST /api/ping HTTP/1.1\r\n"
                b"Host: localhost\r\n"
                b"Content-Length: " + bad_cl + b"\r\n\r\n"
            )
            resp = await self.send_raw(req)
            self.assert_refused_404_zero_upstream(resp)

    # --- Rule 4: Content-Length cap ---

    async def test_rule4_oversized_content_length_refused(self) -> None:
        over = str(stfront.MAX_BODY_BYTES + 1).encode()
        req = (
            b"POST /api/ping HTTP/1.1\r\n"
            b"Host: localhost\r\n"
            b"Content-Length: " + over + b"\r\n\r\n"
        )
        resp = await self.send_raw(req)
        self.assert_refused_404_zero_upstream(resp)

    # --- Rule 5: GET / HEAD with non-zero Content-Length ---

    async def test_rule5_get_or_head_with_nonzero_content_length_refused(self) -> None:
        for method in (b"GET", b"HEAD"):
            self.st_up.clear()
            req = (
                method + b" /version HTTP/1.1\r\n"
                b"Host: localhost\r\n"
                b"Content-Length: 5\r\n\r\nhello"
            )
            resp = await self.send_raw(req)
            self.assert_refused_404_zero_upstream(resp)

    async def test_rule5_get_with_zero_content_length_allowed(self) -> None:
        req = (
            b"GET /version HTTP/1.1\r\n"
            b"Host: localhost\r\n"
            b"Content-Length: 0\r\n\r\n"
        )
        resp = await self.send_raw(req)
        self.assertTrue(resp.startswith(b"HTTP/1.1 200 OK\r\n"))
        self.assertEqual(len(self.st_up.received), 1)

    # --- Rule 6: Extra bytes beyond declared body ---

    async def test_rule6_extra_bytes_after_body_refused(self) -> None:
        cases = [
            # POST with Content-Length: 2 followed by a pipelined request
            (
                b"POST /api/ping HTTP/1.1\r\n"
                b"Host: localhost\r\n"
                b"Content-Length: 2\r\n\r\n{}"
                b"GET /api/users/me HTTP/1.1\r\nHost: localhost\r\n\r\n"
            ),
            # GET with no Content-Length followed by body bytes
            (
                b"GET /version HTTP/1.1\r\n"
                b"Host: localhost\r\n\r\nextra"
            ),
        ]
        for req in cases:
            self.st_up.clear()
            resp = await self.send_raw(req)
            self.assert_refused_404_zero_upstream(resp)

    # --- Rule 7: Malformed lines, obs-fold, bad header names, bare CR/LF, control chars ---

    async def test_rule7_malformed_lines_refused(self) -> None:
        cases = [
            # obs-fold with space
            b"GET /version HTTP/1.1\r\nHost: localhost\r\n continued\r\n\r\n",
            # obs-fold with tab
            b"GET /version HTTP/1.1\r\nHost: localhost\r\n\tcontinued\r\n\r\n",
            # space before colon in header name
            b"GET /version HTTP/1.1\r\nHost : localhost\r\n\r\n",
            # empty header name
            b"GET /version HTTP/1.1\r\n: value\r\n\r\n",
            # non-token char in header name
            b"GET /version HTTP/1.1\r\nX(Bad): 1\r\n\r\n",
            # bare LF inside CRLF-terminated head
            b"GET /version HTTP/1.1\r\nHost: localhost\nX-Foo: 1\r\n\r\n",
            # bare LF-only head
            b"GET /version HTTP/1.1\nHost: localhost\n\n",
            # bare CR inside head
            b"GET /version HTTP/1.1\rHost: localhost\r\n\r\n",
            # NUL in request line query string
            b"GET /version?a=\x00b HTTP/1.1\r\nHost: localhost\r\n\r\n",
            # control char (0x01) in request line
            b"GET /version?a=\x01 HTTP/1.1\r\nHost: localhost\r\n\r\n",
            # DEL (0x7f) in request line
            b"GET /version?a=\x7f HTTP/1.1\r\nHost: localhost\r\n\r\n",
            # NUL in header value
            b"GET /version HTTP/1.1\r\nHost: localhost\r\nX-Test: a\x00b\r\n\r\n",
            # control char in header value
            b"GET /version HTTP/1.1\r\nHost: localhost\r\nX-Test: a\x1fb\r\n\r\n",
            # DEL in header value
            b"GET /version HTTP/1.1\r\nHost: localhost\r\nX-Test: a\x7fb\r\n\r\n",
        ]
        for req in cases:
            self.st_up.clear()
            resp = await self.send_raw(req)
            self.assert_refused_404_zero_upstream(resp)

    # --- Rule 8: %25 in GET path ---

    async def test_rule8_double_encoded_percent25_in_get_refused(self) -> None:
        for path in (b"/scripts/%252e%252e/secret", b"/scripts/%252findex.js", b"/img/a%25b.png"):
            self.st_up.clear()
            req = b"GET " + path + b" HTTP/1.1\r\nHost: localhost\r\n\r\n"
            resp = await self.send_raw(req)
            self.assert_refused_404_zero_upstream(resp)

    # --- Rule 9: Expect header ---

    async def test_rule9_expect_header_refused(self) -> None:
        req = (
            b"POST /api/ping HTTP/1.1\r\n"
            b"Host: localhost\r\n"
            b"Expect: 100-continue\r\n"
            b"Content-Length: 2\r\n\r\n{}"
        )
        resp = await self.send_raw(req)
        self.assert_refused_404_zero_upstream(resp)

    # --- Valid POST forwarding, header stripping, exact body length ---

    async def test_valid_post_forwarded_verbatim(self) -> None:
        body = b'{"hello":"world","n":123}'
        req = (
            b"POST /api/ping HTTP/1.1\r\n"
            b"Host: localhost\r\n"
            b"Content-Type: \tapplication/json \t\r\n"
            b"Content-Length:  " + str(len(body)).encode() + b" \t\r\n"
            b"X-Forwarded-For: 1.2.3.4\r\n"
            b"Trailer: X-Sum\r\n"
            b"Upgrade: websocket\r\n\r\n" + body
        )
        resp = await self.send_raw(req)
        self.assertTrue(resp.startswith(b"HTTP/1.1 200 OK\r\n"))
        self.assertEqual(len(self.st_up.received), 1)
        raw_up = self.st_up.received[0]
        head, forwarded_body = raw_up.split(b"\r\n\r\n", 1)
        lines = head.split(b"\r\n")
        self.assertEqual(lines[0], b"POST /api/ping HTTP/1.1")
        self.assertEqual(forwarded_body, body)
        lower_head = head.lower()
        self.assertNotIn(b"x-forwarded-for:", lower_head)
        self.assertNotIn(b"trailer:", lower_head)
        self.assertNotIn(b"upgrade:", lower_head)
        self.assertIn(b"connection: close", lower_head)

    # --- Early body EOF closes upstream without completing ---

    async def test_early_body_eof_closes_upstream_without_response(self) -> None:
        upstream_saw_eof = asyncio.Event()

        async def slow_read_responder(reader, writer, buf):
            while True:
                chunk = await reader.read(4096)
                if not chunk:
                    upstream_saw_eof.set()
                    return
                buf.extend(chunk)

        up = FakeUpstream(responder=slow_read_responder)
        await up.start()
        srv = await asyncio.start_server(
            lambda r, w: stfront.handle_client(r, w, "127.0.0.1", up.port, self.al.allow_st),
            "127.0.0.1",
            0,
        )
        port = srv.sockets[0].getsockname()[1]
        try:
            reader, writer = await asyncio.open_connection("127.0.0.1", port)
            # Claim 100 bytes, send only 5, then close write side (EOF)
            writer.write(
                b"POST /api/ping HTTP/1.1\r\n"
                b"Host: localhost\r\n"
                b"Content-Length: 100\r\n\r\n12345"
            )
            await writer.drain()
            writer.write_eof()
            resp = await asyncio.wait_for(reader.read(), timeout=2.0)
            self.assertEqual(resp, b"")
            await asyncio.wait_for(upstream_saw_eof.wait(), timeout=2.0)
            writer.close()
            await writer.wait_closed()
        finally:
            srv.close()
            await srv.wait_closed()
            await up.stop()

    # --- Streamed reply arrives incrementally ---

    async def test_streamed_reply_passed_through_in_pieces(self) -> None:
        piece1_received = asyncio.Event()

        async def streaming_responder(reader, writer, buf):
            while b"\r\n\r\n" not in buf:
                chunk = await reader.read(4096)
                if not chunk:
                    return
                buf.extend(chunk)
            writer.write(
                b"HTTP/1.1 200 OK\r\n"
                b"Content-Type: text/event-stream\r\n"
                b"Connection: close\r\n\r\n"
                b"data: piece1\n\n"
            )
            await writer.drain()
            # Wait until the client has actually received piece 1 before sending piece 2
            await asyncio.wait_for(piece1_received.wait(), timeout=2.0)
            writer.write(b"data: piece2\n\n")
            await writer.drain()

        up = FakeUpstream(responder=streaming_responder)
        await up.start()
        srv = await asyncio.start_server(
            lambda r, w: stfront.handle_client(r, w, "127.0.0.1", up.port, self.al.allow_st),
            "127.0.0.1",
            0,
        )
        port = srv.sockets[0].getsockname()[1]
        try:
            reader, writer = await asyncio.open_connection("127.0.0.1", port)
            writer.write(b"POST /api/ping HTTP/1.1\r\nHost: localhost\r\nContent-Length: 0\r\n\r\n")
            await writer.drain()
            first = await asyncio.wait_for(reader.read(4096), timeout=2.0)
            self.assertIn(b"data: piece1\n\n", first)
            self.assertNotIn(b"data: piece2\n\n", first)
            piece1_received.set()
            rest = await asyncio.wait_for(reader.read(), timeout=2.0)
            self.assertIn(b"data: piece2\n\n", rest)
            writer.close()
            await writer.wait_closed()
        finally:
            srv.close()
            await srv.wait_closed()
            await up.stop()

    # --- Connection cap (70 connections against cap 64) + per-listener isolation ---

    async def test_connection_cap_closes_immediately_and_isolates_spm(self) -> None:
        held = []
        try:
            # Open 64 idle connections to ST listener (fills st_limiter to 64/64)
            for _ in range(64):
                r, w = await asyncio.open_connection("127.0.0.1", self.st_port)
                held.append((r, w))
            # Give event loop a moment to accept all 64
            await asyncio.sleep(0.05)
            self.assertEqual(self.st_limiter.active, 64)

            # Connections 65..70 must be closed immediately (not queued)
            t0 = time.monotonic()
            for _ in range(6):
                r, w = await asyncio.open_connection("127.0.0.1", self.st_port)
                data = await asyncio.wait_for(r.read(), timeout=0.5)
                self.assertEqual(data, b"")
                w.close()
                await w.wait_closed()
            self.assertLess(time.monotonic() - t0, 1.0)

            # Meanwhile, the separate 5051 (SPM) listener is NOT blocked
            spm_resp = await self.send_raw(
                b"GET /v1/models HTTP/1.1\r\nHost: localhost\r\n\r\n",
                port=self.spm_port,
            )
            self.assertTrue(spm_resp.startswith(b"HTTP/1.1 200 OK\r\n"))
        finally:
            for _, w in held:
                w.close()
            for _, w in held:
                try:
                    await w.wait_closed()
                except Exception:
                    pass

    # --- Slow head timeout ---

    async def test_slow_head_closed_after_timeout(self) -> None:
        srv = await asyncio.start_server(
            lambda r, w: stfront.handle_client(
                r, w, "127.0.0.1", self.st_up.port, self.al.allow_st,
                head_timeout=0.15,
            ),
            "127.0.0.1",
            0,
        )
        port = srv.sockets[0].getsockname()[1]
        try:
            reader, writer = await asyncio.open_connection("127.0.0.1", port)
            writer.write(b"GET /version HTTP/1.1\r\nHost: loc")
            await writer.drain()
            t0 = time.monotonic()
            data = await asyncio.wait_for(reader.read(), timeout=1.0)
            elapsed = time.monotonic() - t0
            self.assertEqual(data, b"")
            self.assertGreaterEqual(elapsed, 0.1)
            self.assertEqual(self.st_up.total_bytes(), 0)
            writer.close()
            await writer.wait_closed()
        finally:
            srv.close()
            await srv.wait_closed()

    async def test_stalled_body_closed_after_timeout(self) -> None:
        upstream_saw_eof = asyncio.Event()

        async def wait_body_responder(reader, writer, buf):
            while True:
                chunk = await reader.read(4096)
                if not chunk:
                    upstream_saw_eof.set()
                    return
                buf.extend(chunk)

        up = FakeUpstream(responder=wait_body_responder)
        await up.start()
        srv = await asyncio.start_server(
            lambda r, w: stfront.handle_client(
                r, w, "127.0.0.1", up.port, self.al.allow_st,
                body_read_timeout=0.15,
            ),
            "127.0.0.1",
            0,
        )
        port = srv.sockets[0].getsockname()[1]
        try:
            reader, writer = await asyncio.open_connection("127.0.0.1", port)
            # Declare 50 bytes, send only 5, then stall without closing
            writer.write(
                b"POST /api/ping HTTP/1.1\r\n"
                b"Host: localhost\r\n"
                b"Content-Length: 50\r\n\r\n12345"
            )
            await writer.drain()
            t0 = time.monotonic()
            data = await asyncio.wait_for(reader.read(), timeout=1.0)
            elapsed = time.monotonic() - t0
            self.assertEqual(data, b"")
            self.assertGreaterEqual(elapsed, 0.1)
            await asyncio.wait_for(upstream_saw_eof.wait(), timeout=1.0)
            writer.close()
            await writer.wait_closed()
        finally:
            srv.close()
            await srv.wait_closed()
            await up.stop()

    # --- Existing allowlist and path-variant refusals still hold ---

    async def test_allowlist_and_path_variants(self) -> None:
        refused = [
            b"POST /API/ping HTTP/1.1\r\nHost: localhost\r\nContent-Length: 0\r\n\r\n",
            b"POST /api/ping/ HTTP/1.1\r\nHost: localhost\r\nContent-Length: 0\r\n\r\n",
            b"POST /api%2fping HTTP/1.1\r\nHost: localhost\r\nContent-Length: 0\r\n\r\n",
            b"POST /api/../api/ping HTTP/1.1\r\nHost: localhost\r\nContent-Length: 0\r\n\r\n",
            b"POST /api/users/change-password HTTP/1.1\r\nHost: localhost\r\nContent-Length: 0\r\n\r\n",
            b"GET /scripts/../config.yaml HTTP/1.1\r\nHost: localhost\r\n\r\n",
            b"GET /scripts/%2e%2e/config.yaml HTTP/1.1\r\nHost: localhost\r\n\r\n",
            b"GET /scripts/a%2fb HTTP/1.1\r\nHost: localhost\r\n\r\n",
            # Removed /worlds/ prefix
            b"GET /worlds/test.json HTTP/1.1\r\nHost: localhost\r\n\r\n",
            # Multipart refused even on allowlisted route
            (
                b"POST /api/ping HTTP/1.1\r\n"
                b"Host: localhost\r\n"
                b"Content-Type: multipart/form-data; boundary=abc\r\n"
                b"Content-Length: 2\r\n\r\n{}"
            ),
        ]
        for req in refused:
            self.st_up.clear()
            resp = await self.send_raw(req)
            self.assert_refused_404_zero_upstream(resp)

        # Valid allowlisted GET still succeeds
        self.st_up.clear()
        resp = await self.send_raw(b"GET /User%20Avatars/test.png HTTP/1.1\r\nHost: localhost\r\n\r\n")
        self.assertTrue(resp.startswith(b"HTTP/1.1 200 OK\r\n"))
        self.assertTrue(self.st_up.received[0].startswith(b"GET /User%20Avatars/test.png HTTP/1.1\r\n"))


if __name__ == "__main__":
    unittest.main()
