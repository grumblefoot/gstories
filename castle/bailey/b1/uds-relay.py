#!/usr/bin/env python3
"""Minimal stdlib-only TCP->UDS relay for Bailey (Plan E7b step G2, Unit 5).

Installed at /usr/local/share/bailey/uds-relay.py (root:root 0644, container_ro_file_t).
Runs inside bailey-relay.container (64 MiB cap, no secrets, ReadOnly=true) to bridge
pod-local SillyTavern (127.0.0.1:5050) to bailey-proxy's Unix domain socket
(/run/bailey/proxy/proxy.sock) without modifying SPM v0.6.0.

Properties:
- Opens a fresh UDS connection per accepted TCP client (survives proxy restarts).
- Hard concurrency cap MAX_CONNS = 32; connections beyond 32 are closed immediately.
- Backpressure via writer.drain() with bounded chunk reads (64 KiB).
- On normal proxy EOF: flushes remaining buffered bytes to client before closing.
- On client disconnect or error on either side: closes/aborts peer promptly so a
  cancelled chat stops consuming shared GPU time.
- Logs zero request/response traffic (E-D4).
"""

from __future__ import annotations

import argparse
import asyncio
import signal
import sys

MAX_CONNS = 32
CHUNK_SIZE = 65536


class UdsRelay:
    def __init__(self, host: str, port: int, unix_path: str, max_conns: int = MAX_CONNS) -> None:
        self.host = host
        self.port = port
        self.unix_path = unix_path
        self.max_conns = max_conns
        self._active = 0
        self._server: asyncio.AbstractServer | None = None

    @staticmethod
    async def _close_writer(writer: asyncio.StreamWriter, abort: bool = False) -> None:
        try:
            if abort:
                transport = writer.transport
                if transport is not None:
                    transport.abort()
                return
            if not writer.is_closing():
                writer.close()
            await writer.wait_closed()
        except OSError:
            pass

    async def _pipe(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
        send_eof: bool,
    ) -> str:
        """Pump bytes from reader to writer. Returns 'eof' or 'error'."""
        try:
            while True:
                data = await reader.read(CHUNK_SIZE)
                if not data:
                    if send_eof and writer.can_write_eof() and not writer.is_closing():
                        try:
                            writer.write_eof()
                        except OSError:
                            pass
                    await writer.drain()
                    return "eof"
                writer.write(data)
                await writer.drain()
        except (OSError, asyncio.CancelledError):
            return "error"

    async def handle_client(
        self,
        client_reader: asyncio.StreamReader,
        client_writer: asyncio.StreamWriter,
    ) -> None:
        if self._active >= self.max_conns:
            await self._close_writer(client_writer, abort=True)
            return

        self._active += 1
        uds_writer: asyncio.StreamWriter | None = None
        try:
            try:
                uds_reader, uds_writer = await asyncio.open_unix_connection(self.unix_path)
            except OSError:
                await self._close_writer(client_writer, abort=True)
                return

            c2u = asyncio.create_task(self._pipe(client_reader, uds_writer, send_eof=True))
            u2c = asyncio.create_task(self._pipe(uds_reader, client_writer, send_eof=True))

            done, pending = await asyncio.wait(
                {c2u, u2c},
                return_when=asyncio.FIRST_COMPLETED,
            )

            # If proxy closed normally (EOF after flushing), finish/close cleanly;
            # if client disconnected or either side errored, abort peer immediately.
            abort_peer = False
            if u2c in done and u2c.result() == "eof":
                # Proxy finished response and flushed to client; cancel client reader cleanly.
                for task in pending:
                    task.cancel()
                await asyncio.gather(*pending, return_exceptions=True)
                await self._close_writer(client_writer, abort=False)
                await self._close_writer(uds_writer, abort=False)
                return

            if c2u in done and c2u.result() == "eof":
                # Client half-closed request (or disconnected). Wait briefly for proxy response
                # unless client actually closed read side; if proxy finishes, flush to client.
                u2c_res = await u2c
                abort_peer = u2c_res != "eof"
                await self._close_writer(client_writer, abort=abort_peer)
                await self._close_writer(uds_writer, abort=abort_peer)
                return

            # Error on either side: cancel pending and abort both transports immediately.
            for task in pending:
                task.cancel()
            await asyncio.gather(*pending, return_exceptions=True)
            await self._close_writer(uds_writer, abort=True)
            await self._close_writer(client_writer, abort=True)
        finally:
            self._active -= 1
            if uds_writer is not None and not uds_writer.is_closing():
                await self._close_writer(uds_writer, abort=True)

    async def start(self) -> int:
        self._server = await asyncio.start_server(
            self.handle_client,
            host=self.host,
            port=self.port,
            reuse_address=True,
        )
        sock = self._server.sockets[0]
        return int(sock.getsockname()[1])

    async def stop(self) -> None:
        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()

    async def serve_forever(self) -> None:
        await self.start()
        stop_event = asyncio.Event()
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGINT, signal.SIGTERM):
            try:
                loop.add_signal_handler(sig, stop_event.set)
            except NotImplementedError:
                pass
        await stop_event.wait()
        await self.stop()


def parse_listen(spec: str) -> tuple[str, int]:
    host, sep, port_s = spec.rpartition(":")
    if not sep or not host:
        raise ValueError(f"invalid --listen address: {spec!r}")
    port = int(port_s)
    if not (1 <= port <= 65535):
        raise ValueError(f"invalid port: {port}")
    if host != "127.0.0.1":
        raise ValueError(f"relay must listen on 127.0.0.1 only, got {host!r}")
    return host, port


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Bailey pod-local TCP->UDS relay")
    parser.add_argument("--listen", default="127.0.0.1:5050", help="IPv4 loopback host:port")
    parser.add_argument("--unix", required=True, help="Target Unix domain socket path")
    parser.add_argument("--max-conns", type=int, default=MAX_CONNS, help="Max concurrent connections")
    args = parser.parse_args(argv)

    host, port = parse_listen(args.listen)
    if not args.unix.startswith("/"):
        raise SystemExit("error: --unix must be an absolute path")
    if args.max_conns < 1 or args.max_conns > 256:
        raise SystemExit("error: --max-conns out of bounds")

    relay = UdsRelay(host=host, port=port, unix_path=args.unix, max_conns=args.max_conns)
    asyncio.run(relay.serve_forever())
    return 0


if __name__ == "__main__":
    sys.exit(main())

