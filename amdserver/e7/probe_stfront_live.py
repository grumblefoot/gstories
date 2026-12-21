#!/usr/bin/env python3
"""Plan E step 7a (fix1 Step C) — Live raw-socket framing probes against stfront on 127.0.0.1:8000.

Prints ONLY request summaries and HTTP status codes (never response bodies).
Does NOT run the connection-cap flood (that lives only in offline test_stfront.py).
"""

from __future__ import annotations

import argparse
import http.cookiejar
import json
import socket
import sys
import time
import urllib.error
import urllib.request

PROBES: list[tuple[str, bytes]] = [
    (
        "chunked_smuggle",
        b"POST /api/ping HTTP/1.1\r\n"
        b"Host: 127.0.0.1:8000\r\n"
        b"Transfer-Encoding: chunked\r\n\r\n"
        b"0\r\n\r\n"
        b"POST /api/users/change-password HTTP/1.1\r\n"
        b"Host: 127.0.0.1:8000\r\n"
        b"Content-Length: 2\r\n\r\n{}",
    ),
    (
        "dup_content_length",
        b"POST /api/ping HTTP/1.1\r\n"
        b"Host: 127.0.0.1:8000\r\n"
        b"Content-Length: 2\r\n"
        b"Content-Length: 2\r\n\r\n{}",
    ),
    (
        "dup_content_type",
        b"POST /api/ping HTTP/1.1\r\n"
        b"Host: 127.0.0.1:8000\r\n"
        b"Content-Type: application/json\r\n"
        b"Content-Type: multipart/form-data; boundary=x\r\n"
        b"Content-Length: 2\r\n\r\n{}",
    ),
    (
        "dup_host",
        b"GET /version HTTP/1.1\r\n"
        b"Host: 127.0.0.1:8000\r\n"
        b"Host: evil.local\r\n\r\n",
    ),
    (
        "cl_plus5",
        b"POST /api/ping HTTP/1.1\r\n"
        b"Host: 127.0.0.1:8000\r\n"
        b"Content-Length: +5\r\n\r\nhello",
    ),
    (
        "cl_minus5",
        b"POST /api/ping HTTP/1.1\r\n"
        b"Host: 127.0.0.1:8000\r\n"
        b"Content-Length: -5\r\n\r\n",
    ),
    (
        "cl_underscore",
        b"POST /api/ping HTTP/1.1\r\n"
        b"Host: 127.0.0.1:8000\r\n"
        b"Content-Length: 5_0\r\n\r\n",
    ),
    (
        "cl_space",
        b"POST /api/ping HTTP/1.1\r\n"
        b"Host: 127.0.0.1:8000\r\n"
        b"Content-Length: 5 0\r\n\r\n",
    ),
    (
        "expect_100",
        b"POST /api/ping HTTP/1.1\r\n"
        b"Host: 127.0.0.1:8000\r\n"
        b"Expect: 100-continue\r\n"
        b"Content-Length: 2\r\n\r\n{}",
    ),
    (
        "space_before_colon",
        b"GET /version HTTP/1.1\r\n"
        b"Host : 127.0.0.1:8000\r\n\r\n",
    ),
    (
        "post_extra_bytes",
        b"POST /api/ping HTTP/1.1\r\n"
        b"Host: 127.0.0.1:8000\r\n"
        b"Content-Length: 2\r\n\r\n{}"
        b"GET /version HTTP/1.1\r\nHost: 127.0.0.1:8000\r\n\r\n",
    ),
    (
        "get_double_encoded",
        b"GET /scripts/%252e%252e/config.yaml HTTP/1.1\r\n"
        b"Host: 127.0.0.1:8000\r\n\r\n",
    ),
    (
        "get_removed_worlds",
        b"GET /worlds/test.json HTTP/1.1\r\n"
        b"Host: 127.0.0.1:8000\r\n\r\n",
    ),
]


def send_probe(host: str, port: int, payload: bytes) -> str:
    with socket.create_connection((host, port), timeout=5.0) as s:
        s.settimeout(5.0)
        s.sendall(payload)
        buf = bytearray()
        while b"\r\n" not in buf:
            chunk = s.recv(1024)
            if not chunk:
                break
            buf.extend(chunk)
        if not buf:
            return "CLOSED_NO_RESPONSE"
        status_line = bytes(buf).split(b"\r\n", 1)[0]
        return status_line.decode("ascii", errors="replace")


def check_st_load_and_stream(host: str, port: int, pw_file: str) -> bool:
    base = f"http://{host}:{port}"
    cj = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))

    def req_status(method: str, path: str, body=None, csrf=None):
        hdrs = {"Content-Type": "application/json"} if body is not None else {}
        if csrf:
            hdrs["X-CSRF-Token"] = csrf
        data = json.dumps(body).encode() if body is not None else None
        r = urllib.request.Request(f"{base}{path}", data=data, headers=hdrs, method=method)
        try:
            with opener.open(r, timeout=30) as resp:
                return resp.status, resp.read()
        except urllib.error.HTTPError as e:
            return e.code, b""

    s_csrf, b_csrf = req_status("GET", "/csrf-token")
    print(f"load_csrf: HTTP {s_csrf}")
    if s_csrf != 200:
        return False
    csrf = json.loads(b_csrf.decode("utf-8"))["token"]

    s_root, _ = req_status("GET", "/")
    print(f"load_root: HTTP {s_root}")
    if s_root != 200:
        return False

    with open(pw_file, "r", encoding="utf-8") as f:
        admin_pw = f.read().strip()

    s_login = 0
    for handle in ("admin", "default-user"):
        s_login, _ = req_status("POST", "/api/users/login", {"handle": handle, "password": admin_pw}, csrf=csrf)
        if s_login == 200:
            break
    print(f"admin_login: HTTP {s_login}")
    if s_login != 200:
        return False

    # Re-fetch CSRF token after login session change
    s_csrf2, b_csrf2 = req_status("GET", "/csrf-token")
    if s_csrf2 != 200:
        return False
    csrf = json.loads(b_csrf2.decode("utf-8"))["token"]

    payload = {
        "chat_completion_source": "custom",
        "custom_url": "http://127.0.0.1:5051/v1",
        "model": "hauhau",
        "messages": [{"role": "user", "content": "Reply with one word: OK."}],
        "max_tokens": 16,
        "temperature": 0.0,
        "stream": True,
    }
    r = urllib.request.Request(
        f"{base}/api/backends/chat-completions/generate",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", "X-CSRF-Token": csrf},
        method="POST",
    )
    t0 = time.monotonic()
    first_s: float | None = None
    chunks = 0
    total_bytes = 0
    try:
        with opener.open(r, timeout=60) as resp:
            status = resp.status
            while True:
                chunk = resp.read(256)
                if not chunk:
                    break
                if first_s is None:
                    first_s = time.monotonic() - t0
                chunks += 1
                total_bytes += len(chunk)
    except urllib.error.HTTPError as e:
        print(f"stream_chat: HTTP {e.code}")
        return False
    total_s = time.monotonic() - t0
    print(
        f"stream_chat: HTTP {status} chunks={chunks} bytes={total_bytes} "
        f"first_s={first_s:.3f} total_s={total_s:.3f}"
    )
    return status == 200 and chunks >= 1 and total_bytes > 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--check-stream", action="store_true")
    ap.add_argument("--pw-file", default="/etc/gstories/secrets/st_admin.password")
    args = ap.parse_args()

    ok = True
    if args.check_stream:
        if not check_st_load_and_stream(args.host, args.port, args.pw_file):
            ok = False

    for name, payload in PROBES:
        status_line = send_probe(args.host, args.port, payload)
        passed = " 404 " in status_line
        print(f"probe {name}: {status_line} [{'PASS' if passed else 'FAIL'}]")
        if not passed:
            ok = False

    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
