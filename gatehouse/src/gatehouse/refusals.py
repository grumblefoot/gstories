"""`front`'s refusals and protective headers (CONTRACT.md sections 4.4 and 6).

A refusal depends on its public code, the port and `Sec-Fetch-Mode` only. It never shows its cause.
`Connection: close` belongs to the transport and isn't added here.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Literal

__all__ = [
    "REFUSALS",
    "FrontResponse",
    "Headers",
    "Port",
    "build_refusal",
    "check_origin",
    "header_values",
    "json_response",
    "protective_headers",
]

Headers = list[tuple[str, str]]
Port = Literal["home", "confirm", "proxied", "api"]

_PORTS = frozenset({"home", "confirm", "proxied", "api"})

# Public code: status and text.
REFUSALS = MappingProxyType(
    {
        "refused": (404, "Not available."),
        "busy": (429, "Another request is still running. Try again when it ends."),
        "try_later": (429, "Too many attempts. Try again later."),
        "unavailable": (503, "Gatehouse is unavailable right now."),
        "start_again": (403, "That step didn't work. Start again."),
        "conflict": (409, "Your key has changed. Go back to the home page."),
    }
)

_PAGE = (
    '<!doctype html><html lang="en"><head><meta charset="utf-8">'
    '<meta name="viewport" content="width=device-width"><link rel="icon" href="data:,">'
    "<title>Gatehouse</title></head><body><main><p>{text}</p>"
    '<p><a href="{home}/">Home page</a></p></main></body></html>'
)

_PROTECTIVE_HEADERS = (
    (
        "Content-Security-Policy",
        "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
        "connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
    ),
    ("Cross-Origin-Opener-Policy", "same-origin"),
    ("Cross-Origin-Resource-Policy", "same-origin"),
    ("Referrer-Policy", "no-referrer"),
    ("Cache-Control", "no-store"),
    ("X-Content-Type-Options", "nosniff"),
    ("Strict-Transport-Security", "max-age=31536000"),
)

_ORIGIN_RE = re.compile(r"^https://[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?(?::[1-9][0-9]{0,4})?\Z")


@dataclass(frozen=True)
class FrontResponse:
    status: int
    headers: Headers = field(repr=False)
    body: bytes = field(repr=False, default=b"")


def header_values(headers: Headers, name: str) -> list[str]:
    """Every value of this header, in order. Names match without regard to case."""
    wanted = name.lower()
    return [value for key, value in headers if key.lower() == wanted]


def check_origin(origin: str) -> str:
    """A configured origin, written exactly as a browser writes it in `Origin`."""
    if _ORIGIN_RE.fullmatch(origin) is None or origin.endswith(":443"):
        raise ValueError("invalid configured origin")
    return origin


def protective_headers(port: Port) -> Headers:
    """Section 4.4. Only the confirm site may use passkeys."""
    if port not in _PORTS:
        raise ValueError("unknown port")
    allowed = "(self)" if port == "confirm" else "()"
    policy = f"publickey-credentials-get={allowed}, publickey-credentials-create={allowed}"
    return [*_PROTECTIVE_HEADERS, ("Permissions-Policy", policy)]


def _response(
    status: int, content_type: str, body: bytes, port: Port, extra: Headers
) -> FrontResponse:
    return FrontResponse(
        status,
        [
            ("Content-Type", content_type),
            ("Content-Length", str(len(body))),
            *extra,
            *protective_headers(port),
        ],
        body,
    )


def json_response(
    status: int, value: object, port: Port, *, extra: Headers | None = None
) -> FrontResponse:
    """`value` as compact JSON, with the protective headers."""
    body = json.dumps(value, separators=(",", ":")).encode("utf-8")
    return _response(status, "application/json", body, port, extra or [])


def build_refusal(
    code: str,
    *,
    port: Port,
    request_headers: Headers,
    home_origin: str,
    extra: Headers | None = None,
) -> FrontResponse:
    """The answer for a public refusal code. `extra` is for a cookie that has to expire."""
    if code not in REFUSALS:
        raise ValueError("unknown refusal")
    status, text = REFUSALS[code]
    if port == "api":
        error = {"message": text, "type": "gatehouse", "code": code}
        return json_response(status, {"error": error}, port, extra=extra)
    if header_values(request_headers, "Sec-Fetch-Mode") == ["navigate"]:
        page = _PAGE.format(text=text, home=check_origin(home_origin)).encode("utf-8")
        return _response(status, "text/html; charset=utf-8", page, port, extra or [])
    return json_response(status, {"error": code}, port, extra=extra)
