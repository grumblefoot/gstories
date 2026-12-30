"""Tickets and sessions, in memory only (CONTRACT.md sections 4.1, 4.2 and 4.5; GH-R7, GH-R25).

Cookie values are kept only as SHA-256 hashes. A restart forgets everything. The store is plain
synchronous code for `front`'s one event loop and isn't safe to share between threads.

Every method that can end sessions returns their ids, so that open replies on them can be cut.
`check_session` and `check_ticket` can't return them: the next `reconcile_whitelist` does.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import re
import secrets
import time
from collections.abc import Callable
from dataclasses import dataclass, field, replace

from .front_events import FrontEventLogger
from .refusals import Headers, header_values
from .whitelist import Whitelist

__all__ = [
    "SESSION_COOKIE",
    "TICKET_COOKIE",
    "AccessRefusedError",
    "SessionRecord",
    "SessionStore",
    "TicketRecord",
    "expire_session_cookie",
    "expire_ticket_cookie",
    "extract_single_cookie",
    "format_session_cookie",
    "format_ticket_cookie",
    "new_token",
    "verify_csrf",
]

TICKET_COOKIE = "__Host-gh_ticket"
SESSION_COOKIE = "__Host-gh_session"

TICKET_SECONDS = 600
SESSION_SECONDS = 43200
IDLE_SECONDS = 7200
MAX_TICKETS_PER_DEVICE = 10
MAX_SESSIONS_PER_USER = 10

_TOKEN_RE = re.compile(r"^[A-Za-z0-9_-]{43}\Z")


# --- Tokens and cookies --------------------------------------------------------------------------


def new_token() -> str:
    """32 random bytes as base64url without padding."""
    return base64.urlsafe_b64encode(secrets.token_bytes(32)).decode("ascii").rstrip("=")


def _is_token(value: object) -> bool:
    return isinstance(value, str) and _TOKEN_RE.fullmatch(value) is not None


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode("ascii")).hexdigest()


def _derive_token(secret: bytes, label: bytes) -> str:
    """Derive a domain-separated 43-char base64url token from a secret (e.g. the session cookie)."""
    digest = hmac.new(secret, label, hashlib.sha256).digest()
    return base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")


def verify_csrf(presented: str | None, expected: str) -> bool:
    """Compare request tokens in constant time. Anything that isn't a token is wrong."""
    if not _is_token(presented) or not _is_token(expected):
        return False
    return hmac.compare_digest(presented.encode("ascii"), expected.encode("ascii"))


def _cookie(name: str, value: str, max_age: int, same_site: str) -> str:
    return f"{name}={value}; Path=/; Max-Age={max_age}; Secure; HttpOnly; SameSite={same_site}"


def _checked(value: str) -> str:
    if not _is_token(value):
        raise ValueError("invalid cookie value")
    return value


def format_ticket_cookie(value: str) -> str:
    return _cookie(TICKET_COOKIE, _checked(value), TICKET_SECONDS, "Lax")


def expire_ticket_cookie() -> str:
    return _cookie(TICKET_COOKIE, "", 0, "Lax")


def format_session_cookie(value: str) -> str:
    return _cookie(SESSION_COOKIE, _checked(value), SESSION_SECONDS, "Strict")


def expire_session_cookie() -> str:
    return _cookie(SESSION_COOKIE, "", 0, "Strict")


def extract_single_cookie(headers: Headers, name: str) -> str | None:
    """The value of a cookie sent exactly once and well formed, otherwise None."""
    lines = header_values(headers, "Cookie")
    if len(lines) != 1:
        return None
    pairs = [part.strip(" \t").partition("=") for part in lines[0].split(";")]
    values = [value for key, _, value in pairs if key == name]
    if len(values) != 1 or not _is_token(values[0]):
        return None
    return values[0]


# --- The store -----------------------------------------------------------------------------------


class AccessRefusedError(Exception):
    """No access. `outcome` is an internal code; `user_id` is set once a record was found."""

    def __init__(self, outcome: str, user_id: str | None = None) -> None:
        super().__init__(outcome)
        self.outcome = outcome
        self.user_id = user_id


@dataclass(frozen=True)
class TicketRecord:
    ticket_id: str
    user_id: str
    device_source: str
    csrf_token: str = field(repr=False)
    created_at: float


@dataclass(frozen=True)
class SessionRecord:
    session_id: str  # an internal handle, of no use to a visitor
    user_id: str
    device_source: str
    csrf_token: str = field(repr=False)  # home site only
    confirm_csrf_token: str = field(repr=False)  # confirm site only
    created_at: float
    last_used: float


class SessionStore:
    def __init__(
        self, events: FrontEventLogger, *, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self._events = events
        self._clock = clock
        # By the hash of the cookie value, oldest first.
        self._tickets: dict[str, TicketRecord] = {}
        self._sessions: dict[str, SessionRecord] = {}
        self._unreported: list[str] = []  # ended sessions that no caller was told of yet

    # Tickets

    def create_ticket(self, user_id: str, device_source: str) -> tuple[str, TicketRecord]:
        now = self._clock()
        self._prune_tickets(now)
        held = [key for key, item in self._tickets.items() if item.device_source == device_source]
        for key in held[: max(0, len(held) - MAX_TICKETS_PER_DEVICE + 1)]:
            del self._tickets[key]
        self._events.emit("ticket_made", user=user_id, source=device_source)
        raw = new_token()
        record = TicketRecord(secrets.token_hex(16), user_id, device_source, new_token(), now)
        self._tickets[_digest(raw)] = record
        return raw, record

    def check_ticket(
        self, raw_cookie: str | None, device_source: str, whitelist: Whitelist
    ) -> TicketRecord:
        self._prune_tickets(self._clock())
        record = self._tickets.get(_digest(raw_cookie)) if _is_token(raw_cookie) else None
        if record is None:
            raise AccessRefusedError("no_ticket")
        if record.device_source != device_source:
            self._events.emit("ticket_wrong_device", user=record.user_id, source=device_source)
            raise AccessRefusedError("ticket_other_device", record.user_id)
        if record.user_id not in whitelist.users:
            self._unreported += self._remove_person(record.user_id)
            raise AccessRefusedError("not_listed", record.user_id)
        return record

    def consume_ticket(self, ticket_id: str) -> bool:
        """Remove a ticket for good. False if it was already gone."""
        for key, record in self._tickets.items():
            if record.ticket_id == ticket_id:
                del self._tickets[key]
                return True
        return False

    # Sessions

    def create_session(
        self, user_id: str, device_source: str, *, replace_cookie: str | None = None
    ) -> tuple[str, SessionRecord, list[str]]:
        """Start a session. Also ends the one this browser had, whoever's it was."""
        now = self._clock()
        ended = self._prune_sessions(now)
        if _is_token(replace_cookie):
            old_key = _digest(replace_cookie)
            old = self._sessions.get(old_key)
            if old is not None:
                if old.device_source != device_source:
                    # Ended all the same, but a copied cookie always alerts.
                    self._events.emit(
                        "session_wrong_device", user=old.user_id, source=device_source
                    )
                ended.append(self._end(old_key, "replaced"))
        held = [key for key, item in self._sessions.items() if item.user_id == user_id]
        for key in held[: max(0, len(held) - MAX_SESSIONS_PER_USER + 1)]:
            ended.append(self._end(key, "over_limit"))
        self._events.emit("session_started", user=user_id, source=device_source)
        raw = new_token()
        home_csrf = new_token()
        confirm_csrf = _derive_token(raw.encode("ascii"), b"gatehouse-csrf-confirm-v1")
        record = SessionRecord(
            secrets.token_hex(16), user_id, device_source, home_csrf, confirm_csrf, now, now
        )
        self._sessions[_digest(raw)] = record
        return raw, record, ended

    def check_session(
        self,
        raw_cookie: str | None,
        device_source: str,
        whitelist: Whitelist,
        *,
        touch: bool = True,
    ) -> SessionRecord:
        """The live session this cookie names. `touch` counts the request as use."""
        now = self._clock()
        self._unreported += self._prune_sessions(now)
        key = _digest(raw_cookie) if _is_token(raw_cookie) else ""
        record = self._sessions.get(key)
        if record is None:
            raise AccessRefusedError("no_session")
        if record.device_source != device_source:
            self._events.emit("session_wrong_device", user=record.user_id, source=device_source)
            raise AccessRefusedError("session_other_device", record.user_id)
        if record.user_id not in whitelist.users:
            self._unreported += self._remove_person(record.user_id)
            raise AccessRefusedError("not_listed", record.user_id)
        if touch:
            record = self._sessions[key] = replace(record, last_used=now)
        return record

    def reconcile_whitelist(self, whitelist: Whitelist) -> list[str]:
        """Remove everything of people no longer listed, and all that ran out.

        Returns every session id that ended and that no caller was told of before.
        """
        now = self._clock()
        self._prune_tickets(now)
        ended, self._unreported = self._unreported, []
        ended += self._prune_sessions(now)
        holders = [item.user_id for item in (*self._tickets.values(), *self._sessions.values())]
        for user_id in dict.fromkeys(holders):
            if user_id not in whitelist.users:
                ended += self._remove_person(user_id)
        return ended

    def end_session(self, session_id: str) -> bool:
        """Sign out of one session. False if it was already gone."""
        for key, record in self._sessions.items():
            if record.session_id == session_id:
                self._end(key, "signed_out")
                return True
        return False

    def end_all_sessions(self, user_id: str, device_source: str) -> list[str]:
        """End all of a person's sessions. One event covers them, with their number."""
        keys = [key for key, item in self._sessions.items() if item.user_id == user_id]
        ended = [self._sessions.pop(key).session_id for key in keys]
        if ended:
            self._events.emit(
                "sessions_ended_all", user=user_id, source=device_source, count=len(ended)
            )
        return ended

    # Inside

    def _end(self, key: str, outcome: str) -> str:
        record = self._sessions.pop(key)  # first, so that it's gone even if logging fails
        self._events.emit("session_ended", user=record.user_id, outcome=outcome)
        return record.session_id

    def _prune_tickets(self, now: float) -> None:
        for key, record in list(self._tickets.items()):
            if now - record.created_at >= TICKET_SECONDS:
                del self._tickets[key]

    def _prune_sessions(self, now: float) -> list[str]:
        ended = []
        for key, record in list(self._sessions.items()):
            if now - record.created_at >= SESSION_SECONDS:
                ended.append(self._end(key, "too_old"))
            elif now - record.last_used >= IDLE_SECONDS:
                ended.append(self._end(key, "idle"))
        return ended

    def _remove_person(self, user_id: str) -> list[str]:
        """For good: being listed again later brings nothing back."""
        for key in [key for key, item in self._tickets.items() if item.user_id == user_id]:
            del self._tickets[key]
        keys = [key for key, item in self._sessions.items() if item.user_id == user_id]
        return [self._end(key, "person_removed") for key in keys]
