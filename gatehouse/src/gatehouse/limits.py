"""Limits on guessing, per device and over all devices (CONTRACT.md section 4.5, GH-R23).

Only counted refusals belong here: `refused` and `start_again`. The caller leaves out the rest.
"""

from __future__ import annotations

import asyncio
import time
from collections import deque
from collections.abc import Awaitable, Callable

from .front_events import FrontEventLogger

__all__ = ["DropConnection", "RefusalLimiter"]

WINDOW_S = 300.0
DEVICE_LIMIT = 30
BURST_LIMIT = 300
DELAY_S = 5.0
MAX_WAITING = 8

# Refusals this close together share one entry, so that a flood takes a bounded amount of memory.
_GRAIN_S = 0.1


class DropConnection(Exception):  # noqa: N818 - an instruction to the caller, not a fault
    """Too many already wait for this device. Close the connection without an answer."""


class _Window:
    """How many refusals there were in the last WINDOW_S seconds."""

    def __init__(self) -> None:
        self._entries: deque[list[float]] = deque()  # [time, number]
        self.count = 0
        self.reported_at: float | None = None

    def add(self, now: float) -> None:
        if self._entries and now - self._entries[-1][0] < _GRAIN_S:
            self._entries[-1][1] += 1
        else:
            self._entries.append([now, 1])
        self.count += 1

    def prune(self, now: float) -> None:
        while self._entries and now - self._entries[0][0] >= WINDOW_S:
            self.count -= int(self._entries.popleft()[1])

    def may_report(self, now: float) -> bool:
        """At most once per window."""
        if self.reported_at is not None and now - self.reported_at < WINDOW_S:
            return False
        self.reported_at = now
        return True


class RefusalLimiter:
    def __init__(
        self,
        events: FrontEventLogger,
        *,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Awaitable[object]] = asyncio.sleep,
    ) -> None:
        self._events = events
        self._clock = clock
        self._sleep = sleep
        self._all = _Window()
        self._devices: dict[str, _Window] = {}  # the one refused longest ago comes first
        self._waiting: dict[str, int] = {}

    def is_over_limit(self, source: str) -> bool:
        now = self._clock()
        self._prune(now)
        window = self._devices.get(source)
        if window is None:
            return False
        window.prune(now)
        return window.count > DEVICE_LIMIT

    async def refusal(self, source: str, *, already_waited: bool = False) -> None:
        """Count a refusal, and return when it may be answered. Raises DropConnection."""
        self._count(source)
        if self.is_over_limit(source) and not already_waited:
            if self._waiting.get(source, 0) >= MAX_WAITING:
                raise DropConnection
            await self._wait(source)

    async def sign_in_step(self, source: str) -> bool:
        """Hold back a sign-in step of a device over the limit. True if it had to wait."""
        if not self.is_over_limit(source):
            return False
        if self._waiting.get(source, 0) >= MAX_WAITING:
            self._count(source)  # closed unanswered counts too
            raise DropConnection
        await self._wait(source)
        return True

    # Inside

    async def _wait(self, source: str) -> None:
        self._waiting[source] = self._waiting.get(source, 0) + 1
        try:
            await self._sleep(DELAY_S)
        finally:
            self._waiting[source] -= 1
            if not self._waiting[source]:
                del self._waiting[source]

    def _count(self, source: str) -> None:
        now = self._clock()
        self._prune(now)
        window = self._devices.pop(source, None) or _Window()
        self._devices[source] = window  # moved to the end
        window.prune(now)
        window.add(now)
        self._all.add(now)
        if window.count > DEVICE_LIMIT and window.may_report(now):
            self._events.emit("device_limited", source=source, count=window.count)
        if self._all.count >= BURST_LIMIT and self._all.may_report(now):
            self._events.emit("refusal_burst", count=self._all.count)

    def _prune(self, now: float) -> None:
        self._all.prune(now)
        for source, window in list(self._devices.items()):
            window.prune(now)
            if window.count:
                # The rest were refused later. Their own old entries go when they are looked at.
                break
            del self._devices[source]
