"""`home`'s event log (CONTRACT.md section 7, GH-R21): one compact JSON object per line.

An event holds a fixed name, a time, internal ids and a fixed outcome code. Anything else is a
ValueError, whose text never repeats the rejected value.
"""

from __future__ import annotations

import datetime
import json
import re
import time
from collections.abc import Callable
from types import MappingProxyType

from .whitelist import USER_ID_RE

__all__ = ["HOME_OUTCOMES", "SOURCE_RE", "EventLogger"]

SOURCE_RE = re.compile(r"^[0-9a-f]{64}\Z")

_RECORDS_DAMAGED = "home_records_damaged"
HOME_OUTCOMES = frozenset(
    {
        "attempt_invalid",
        "provider_failed",
        "token_invalid",
        "not_gmail",
        "not_listed",
        "id_mismatch",
        _RECORDS_DAMAGED,
    }
)

_EVENT_FIELDS = MappingProxyType(
    {
        "signin_started": ("source",),
        "signin_limited": ("source",),
        "signin_check_failed": ("user", "source", "outcome"),
        "signin_verified": ("user", "source"),
        "google_id_recorded": ("user", "source"),
        "home_records_unavailable": ("outcome",),
        "channel_client_refused": (),
    }
)


def _valid(event: str, name: str, value: object) -> bool:
    if name == "user" and value is None:  # not known
        return True
    if not isinstance(value, str):
        return False
    if name == "user":
        return USER_ID_RE.fullmatch(value) is not None
    if name == "source":
        return SOURCE_RE.fullmatch(value) is not None
    if event == "home_records_unavailable":
        return value == _RECORDS_DAMAGED
    return value in HOME_OUTCOMES


class EventLogger:
    """Checks each event and hands the finished line to `write`."""

    def __init__(
        self,
        write: Callable[[str], object],
        *,
        wall_clock: Callable[[], float] = time.time,
    ) -> None:
        self._write = write
        self._wall_clock = wall_clock

    def emit(self, event: str, /, **fields: str | None) -> None:
        names = _EVENT_FIELDS.get(event) if isinstance(event, str) else None
        if names is None:
            raise ValueError("unknown event")
        if fields.keys() != set(names):
            raise ValueError("wrong fields for this event")
        if not all(_valid(event, name, fields[name]) for name in names):
            raise ValueError("invalid value in event")
        now = datetime.datetime.fromtimestamp(self._wall_clock(), datetime.UTC)
        line = {"time": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "event": event}
        line.update((name, fields[name]) for name in names)
        self._write(json.dumps(line, separators=(",", ":")) + "\n")
