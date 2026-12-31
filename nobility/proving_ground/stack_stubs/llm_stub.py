#!/usr/bin/python3 -IB
"""Proving Ground synthetic LLM stub (replaces llama-server on GPU-less VM).

Runs as the `llm` account on 127.0.0.1:8081 (chat) or 127.0.0.1:8082 (embed),
enforcing Bearer token auth from systemd LoadCredential ($CREDENTIALS_DIRECTORY).

Does NOT prove GPU VRAM/GTT, /dev/kfd confinement, llama-server flags, real SSE
chunk timing under load, stop-token/tool-call semantics, or embedding quality.
"""

from __future__ import annotations

import argparse
import hmac
import http.server
import json
import os
import sys
import time
from pathlib import Path

EMBED_DIM = 1024
MAX_REQ_BYTES = 2 * 1024 * 1024


def load_api_key(cred_name: str) -> str:
    cred_dir = os.environ.get("CREDENTIALS_DIRECTORY", "")
    if not cred_dir:
        raise SystemExit("CREDENTIALS_DIRECTORY not set")
    p = Path(cred_dir) / cred_name
    key = p.read_text(encoding="utf-8").strip()
    if not key:
        raise SystemExit(f"empty credential: {cred_name}")
    return key


def make_handler(mode: str, model_id: str, api_key: str) -> type[http.server.BaseHTTPRequestHandler]:
    unit_vec = [1.0] + [0.0] * (EMBED_DIM - 1)

    class StubHandler(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt: str, *args: object) -> None:
            # Numbers/status only; never log raw paths, request lines, bodies, or auth headers.
            code = str(args[1]) if len(args) > 1 else "-"
            if not (code.isascii() and code.isdigit()):
                code = "-"
            sys.stderr.write(f"llm-stub[{mode}] status={code}\n")

        def _send_json(self, code: int, obj: dict) -> None:
            body = json.dumps(obj).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            if code >= 400:
                self.close_connection = True
                self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(body)

        def _check_auth(self) -> bool:
            auth = self.headers.get("Authorization", "")
            if not auth.startswith("Bearer "):
                self._send_json(401, {"error": {"message": "missing bearer token"}})
                return False
            token = auth[7:].strip()
            if not hmac.compare_digest(token.encode("utf-8"), api_key.encode("utf-8")):
                self._send_json(401, {"error": {"message": "invalid bearer token"}})
                return False
            return True

        def _read_json_body(self) -> dict | None:
            if "Transfer-Encoding" in self.headers:
                self._send_json(400, {"error": {"message": "transfer-encoding not supported"}})
                return None
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                self._send_json(400, {"error": {"message": "invalid content-length"}})
                return None
            if length < 0 or length > MAX_REQ_BYTES:
                self._send_json(413, {"error": {"message": "body too large"}})
                return None
            raw = self.rfile.read(length) if length else b"{}"
            try:
                obj = json.loads(raw.decode("utf-8"))
            except Exception:
                self._send_json(400, {"error": {"message": "invalid json"}})
                return None
            if not isinstance(obj, dict):
                self._send_json(400, {"error": {"message": "json object required"}})
                return None
            return obj

        def do_GET(self) -> None:
            path = self.path.split("?", 1)[0]
            if path == "/health":
                self._send_json(200, {"status": "ok", "stub": True, "mode": mode})
                return
            if path == "/v1/models":
                if not self._check_auth():
                    return
                self._send_json(
                    200,
                    {
                        "object": "list",
                        "data": [{"id": model_id, "object": "model", "owned_by": "proving-ground-stub"}],
                    },
                )
                return
            self._send_json(404, {"error": {"message": "not found"}})

        def do_POST(self) -> None:
            path = self.path.split("?", 1)[0]
            if not self._check_auth():
                return
            payload = self._read_json_body()
            if payload is None:
                return

            if mode == "chat" and path == "/v1/chat/completions":
                now = int(time.time())
                stream = bool(payload.get("stream", False))
                if stream:
                    chunks = [
                        {
                            "id": f"chatcmpl-pg-{now}",
                            "object": "chat.completion.chunk",
                            "created": now,
                            "model": model_id,
                            "choices": [{"index": 0, "delta": {"role": "assistant", "content": "Stub "}, "finish_reason": None}],
                        },
                        {
                            "id": f"chatcmpl-pg-{now}",
                            "object": "chat.completion.chunk",
                            "created": now,
                            "model": model_id,
                            "choices": [{"index": 0, "delta": {"content": "reply."}, "finish_reason": None}],
                        },
                        {
                            "id": f"chatcmpl-pg-{now}",
                            "object": "chat.completion.chunk",
                            "created": now,
                            "model": model_id,
                            "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}],
                        },
                    ]
                    out = b"".join(f"data: {json.dumps(c)}\n\n".encode("utf-8") for c in chunks) + b"data: [DONE]\n\n"
                    self.send_response(200)
                    self.send_header("Content-Type", "text/event-stream")
                    self.send_header("Cache-Control", "no-cache")
                    self.send_header("Content-Length", str(len(out)))
                    self.end_headers()
                    self.wfile.write(out)
                else:
                    self._send_json(
                        200,
                        {
                            "id": f"chatcmpl-pg-{now}",
                            "object": "chat.completion",
                            "created": now,
                            "model": model_id,
                            "choices": [
                                {
                                    "index": 0,
                                    "message": {"role": "assistant", "content": "Stub reply."},
                                    "finish_reason": "stop",
                                }
                            ],
                            "usage": {"prompt_tokens": 10, "completion_tokens": 2, "total_tokens": 12},
                        },
                    )
                return

            if mode == "embed" and path == "/v1/embeddings":
                inp = payload.get("input", "")
                if isinstance(inp, list):
                    if len(inp) > 64:
                        self._send_json(400, {"error": {"message": "batch too large (max 64)"}})
                        return
                    n = max(1, len(inp))
                else:
                    n = 1
                data = [{"object": "embedding", "index": i, "embedding": unit_vec} for i in range(n)]
                self._send_json(
                    200,
                    {
                        "object": "list",
                        "data": data,
                        "model": model_id,
                        "usage": {"prompt_tokens": n, "total_tokens": n},
                    },
                )
                return

            self._send_json(404, {"error": {"message": "not found"}})

    return StubHandler


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=("chat", "embed"), required=True)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, required=True)
    ap.add_argument("--model", required=True)
    ap.add_argument("--cred-name", required=True)
    args = ap.parse_args()

    api_key = load_api_key(args.cred_name)
    srv = http.server.ThreadingHTTPServer((args.host, args.port), make_handler(args.mode, args.model, api_key))
    srv.serve_forever()


if __name__ == "__main__":
    main()

