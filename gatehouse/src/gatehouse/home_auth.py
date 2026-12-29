"""`home`'s answers on `/auth/start`, `/auth/callback` and `/internal/health`.

A pure handler: request parts in, reply out (CONTRACT.md sections 2.2, 2.3, 2.5 and 5.1). It never
says why it refuses (GH-R4). The reason goes to the event log, as a fixed code.
"""

from __future__ import annotations

import base64
import contextlib
import os
import re
from dataclasses import dataclass, field

from .auth_provider import (
    AttemptInvalidError,
    RateLimitedError,
    SignInProvider,
    TokenInvalidError,
)
from .events import SOURCE_RE, EventLogger
from .google_ids import GoogleIds, GoogleIdStore
from .whitelist import USER_ID_RE, Whitelist, load_whitelist, strict_json

__all__ = ["HomeAuthHandler", "HomeResponse"]

Headers = list[tuple[str, str]]

_BASE64URL_RE = re.compile(r"^[A-Za-z0-9_-]+\Z")
_COOKIE_VALUE_RE = re.compile(r"^[A-Za-z0-9_-]{43}\Z")
_COOKIE_HEADER_RE = re.compile(r"^__Host-gh_attempt=([A-Za-z0-9_-]{43})\Z")
_LOCATION_RE = re.compile(r"^https://[\x21-\x7E]{1,4088}\Z")

_HEALTH_BODY = b'{"ok":true}'


@dataclass(frozen=True)
class HomeResponse:
    status: int
    headers: Headers = field(repr=False)
    body: bytes = b""


class _RefusedError(Exception):
    """Ends a callback with this outcome."""

    def __init__(self, outcome: str) -> None:
        super().__init__(outcome)
        self.outcome = outcome


def _empty(status: int, *headers: tuple[str, str]) -> HomeResponse:
    return HomeResponse(status, [("Content-Length", "0"), *headers])


def _header_values(headers: Headers, name: str) -> list[str]:
    return [value for key, value in headers if key.lower() == name]


def _context_source(headers: Headers) -> str | None:
    """`source` from the one well-formed Gatehouse-Context header, or None."""
    values = _header_values(headers, "gatehouse-context")
    if len(values) != 1 or _BASE64URL_RE.fullmatch(values[0]) is None:
        return None
    try:
        context = strict_json(base64.urlsafe_b64decode(values[0] + "=" * (-len(values[0]) % 4)))
    except ValueError:
        return None
    if not isinstance(context, dict) or context.keys() != {"source", "user"}:
        return None
    source, user = context["source"], context["user"]
    if not isinstance(source, str) or SOURCE_RE.fullmatch(source) is None:
        return None
    if user is not None and (not isinstance(user, str) or USER_ID_RE.fullmatch(user) is None):
        return None
    return source


def _attempt_cookie(headers: Headers) -> str | None:
    values = _header_values(headers, "cookie")
    match = _COOKIE_HEADER_RE.fullmatch(values[0]) if len(values) == 1 else None
    return match[1] if match else None


class HomeAuthHandler:
    def __init__(
        self,
        *,
        provider: SignInProvider,
        whitelist_path: str | os.PathLike[str],
        google_ids: GoogleIdStore,
        events: EventLogger,
    ) -> None:
        self._provider = provider
        self._whitelist_path = whitelist_path
        self._google_ids = google_ids
        self._events = events
        self._outage_reported = False

    async def handle_request(
        self, method: str, path: str, query: str, headers: Headers
    ) -> HomeResponse:
        # Only the callback has a query (CONTRACT.md 2.2).
        route = (method, path) if not query or path == "/auth/callback" else None
        if route == ("GET", "/internal/health"):
            return self._health()
        source = _context_source(headers)
        if source is not None and route == ("GET", "/auth/start"):
            return self._start(source)
        if source is not None and route == ("GET", "/auth/callback"):
            return await self._callback(source, _attempt_cookie(headers), query)
        return _empty(400)

    def _load_records(self) -> tuple[Whitelist, GoogleIds]:
        return load_whitelist(self._whitelist_path), self._google_ids.load()

    # --- /internal/health -------------------------------------------------------------------

    def _health(self) -> HomeResponse:
        try:
            self._load_records()
        except Exception:
            if not self._outage_reported:
                with contextlib.suppress(Exception):  # if it can't be written, try again next time
                    self._events.emit("home_records_unavailable", outcome="home_records_damaged")
                    self._outage_reported = True
            return _empty(503)
        self._outage_reported = False
        return HomeResponse(
            200,
            [("Content-Type", "application/json"), ("Content-Length", str(len(_HEALTH_BODY)))],
            _HEALTH_BODY,
        )

    # --- /auth/start ------------------------------------------------------------------------

    def _start(self, source: str) -> HomeResponse:
        try:
            started = self._provider.start_signin(source)
            if (
                _LOCATION_RE.fullmatch(started.redirect_url) is None
                or _COOKIE_VALUE_RE.fullmatch(started.attempt_cookie) is None
            ):
                raise ValueError("provider gave an unusable redirect or cookie")
            self._events.emit("signin_started", source=source)
        except RateLimitedError:
            with contextlib.suppress(Exception):
                self._events.emit("signin_limited", source=source)
            return _empty(429)
        except Exception:
            # The contract has no reply for a fault here. `front` turns any status it doesn't
            # expect into `unavailable`, which is the truth; 429 would claim a limit was reached.
            return _empty(503)
        cookie = (
            f"__Host-gh_attempt={started.attempt_cookie}; "
            "Path=/; Max-Age=600; Secure; HttpOnly; SameSite=Lax"
        )
        return _empty(303, ("Location", started.redirect_url), ("Set-Cookie", cookie))

    # --- /auth/callback ---------------------------------------------------------------------

    async def _callback(self, source: str, cookie: str | None, query: str) -> HomeResponse:
        user_id: str | None = None
        outcome = "provider_failed"  # for any fault until the provider has proved who this is
        try:
            identity = await self._provider.complete_callback(source, cookie, query)
            outcome = "home_records_damaged"  # for any fault from here on

            whitelist, google_ids = self._load_records()
            user_id = google_ids.user_by_sub.get(identity.subject)
            is_recorded = user_id is not None
            if not is_recorded:
                user = whitelist.user_by_email(identity.email)
                if user is not None:
                    user_id = user.id
                    if user_id in google_ids.sub_by_user:
                        raise _RefusedError("id_mismatch")
            if not identity.email.lower().endswith("@gmail.com"):
                raise _RefusedError("not_gmail")
            if user_id is None or user_id not in whitelist.users:
                raise _RefusedError("not_listed")
            if not is_recorded:
                self._google_ids.record_sub(user_id, identity.subject)
                self._events.emit("google_id_recorded", user=user_id, source=source)
            self._events.emit("signin_verified", user=user_id, source=source)
            return _empty(200, ("Gatehouse-Verified", user_id))
        except AttemptInvalidError:
            outcome = "attempt_invalid"
        except TokenInvalidError:
            outcome = "token_invalid"
        except _RefusedError as refusal:
            outcome = refusal.outcome
        except Exception:
            pass  # `outcome` already says which half failed
        with contextlib.suppress(Exception):  # the person gets the 403 even if the log is full
            self._events.emit("signin_check_failed", user=user_id, source=source, outcome=outcome)
        return _empty(403)
