"""`front`'s event log (CONTRACT.md section 7, GH-R21): one compact JSON object per line.

An event holds a fixed name, a time, internal ids, a count and fixed codes. Anything else is a
ValueError, whose text never repeats the rejected value.
"""

from __future__ import annotations

import datetime
import json
import re
import time
from collections.abc import Callable
from types import MappingProxyType

from .events import SOURCE_RE
from .whitelist import USER_ID_RE

__all__ = ["FRONT_EVENTS", "ROUTE_IDS", "FrontEventLogger"]

KEY_ID_RE = re.compile(r"^k_[a-z0-9]{8}\Z")

_HEALTH_ROUTE = "internal_health"
_HOME_ROUTES = frozenset({"home_page", "home_static", "auth_start", "auth_callback", "api_me"})
_BEGIN_ROUTES = frozenset({"signin_begin", "register_begin", "key_begin"})
_FINISH_ROUTES = frozenset({"signin_finish", "register_finish", "key_finish"})

# Every route id of CONTRACT.md section 3. `internal_health` isn't one: no visitor can reach it.
ROUTE_IDS = (
    _HOME_ROUTES
    | _BEGIN_ROUTES
    | _FINISH_ROUTES
    | {"api_session", "api_key", "api_session_end", "api_session_end_all"}
    | {"signin_page", "key_page", "key_revoke", "confirm_static"}
    | {"chat_completions", "models", "proxied"}
)

# The internal codes of section 6 that people see as `start_again` and as `refused`.
_START_AGAIN = frozenset({"challenge_invalid", "passkey_invalid"})
_REFUSED = frozenset(
    {
        "bad_framing",
        "wrong_host",
        "wrong_route",
        "wrong_fetch",
        "no_ticket",
        "ticket_other_device",
        "no_session",
        "session_other_device",
        "not_listed",
        "no_service",
        "wrong_origin",
        "wrong_token",
        "bad_body",
        "bad_key",
        "home_refused",
        "home_not_found",
    }
)

_KEY_FIELDS = ("user", "source", "key_id")

FRONT_EVENTS = MappingProxyType(
    {
        "channel_server_refused": (),
        "home_reply_invalid": ("source", "route"),
        "home_unavailable": (),
        "home_available": (),
        "records_unavailable": ("outcome",),
        "request_refused": ("user", "source", "route", "outcome"),
        "signin_refused": ("user", "source", "outcome"),
        "ticket_made": ("user", "source"),
        "ticket_wrong_device": ("user", "source"),
        "session_started": ("user", "source"),
        "session_new_device": ("user", "source"),
        "session_wrong_device": ("user", "source"),
        "session_ended": ("user", "outcome"),
        "sessions_ended_all": ("user", "source", "count"),
        "passkey_waiting": ("user", "source"),
        "passkey_failed": ("user", "source", "route", "outcome"),
        "begins_limited": ("user", "source", "route"),
        "key_issued": _KEY_FIELDS,
        "key_renewed": _KEY_FIELDS,
        "key_replaced": _KEY_FIELDS,
        "key_revoked": _KEY_FIELDS,
        "key_expired": ("user", "key_id"),
        "key_new_device": _KEY_FIELDS,
        "device_limited": ("source", "count"),
        "refusal_burst": ("count",),
    }
)

_USER_MAY_BE_UNKNOWN = frozenset({"request_refused", "signin_refused", "passkey_failed"})

_ROUTES = MappingProxyType(
    {
        "home_reply_invalid": _HOME_ROUTES | {_HEALTH_ROUTE},
        "request_refused": ROUTE_IDS | {"none"},
        "passkey_failed": _FINISH_ROUTES,
        "begins_limited": _BEGIN_ROUTES,
    }
)

_OUTCOMES = MappingProxyType(
    {
        "records_unavailable": frozenset({"whitelist", "passkeys", "keys", "devices"}),
        # Every refusal that counts (section 4.5): each `refused` and each `start_again`.
        "request_refused": _REFUSED | _START_AGAIN,
        # What can go wrong once /auth/callback is matched (sections 2.3, 2.4 and 3.2).
        "signin_refused": frozenset({"home_refused", "not_listed", "wrong_route"}),
        "session_ended": frozenset(
            {"signed_out", "idle", "too_old", "replaced", "over_limit", "person_removed"}
        ),
        "passkey_failed": _START_AGAIN,
    }
)


def _valid(event: str, name: str, fields: dict[str, object]) -> bool:
    value = fields[name]
    if name == "count":
        return type(value) is int and value >= 1
    if name == "source" and event == "home_reply_invalid" and fields["route"] == _HEALTH_ROUTE:
        return value is None  # a health check has no visitor
    if name == "user" and value is None:
        return event in _USER_MAY_BE_UNKNOWN
    if not isinstance(value, str):
        return False
    if name == "user":
        return USER_ID_RE.fullmatch(value) is not None
    if name == "source":
        return SOURCE_RE.fullmatch(value) is not None
    if name == "key_id":
        return KEY_ID_RE.fullmatch(value) is not None
    return value in (_ROUTES if name == "route" else _OUTCOMES)[event]


class FrontEventLogger:
    """Checks each event and hands the finished line to `write`."""

    def __init__(
        self,
        write: Callable[[str], object],
        *,
        wall_clock: Callable[[], float] = time.time,
    ) -> None:
        self._write = write
        self._wall_clock = wall_clock

    def emit(self, event: str, /, **fields: str | int | None) -> None:
        names = FRONT_EVENTS.get(event) if isinstance(event, str) else None
        if names is None:
            raise ValueError("unknown event")
        if fields.keys() != set(names):
            raise ValueError("wrong fields for this event")
        if not all(_valid(event, name, fields) for name in names):
            raise ValueError("invalid value in event")
        now = datetime.datetime.fromtimestamp(self._wall_clock(), datetime.UTC)
        line: dict[str, object] = {"time": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "event": event}
        line.update((name, fields[name]) for name in names)
        self._write(json.dumps(line, separators=(",", ":")) + "\n")
