"""The admin machine's side of the watcher (GH-R24): the copy that Gatehouse's machine can't change.

It fetches the watcher's new lines; Gatehouse's machine never connects to it. Each line is checked
as the next link of the chain before it is added to the local copy. The first bad line stops the
copying until the right line arrives, or until the owner has looked into it. If nothing fresh
arrives for a while, because the watcher or the copying stopped, that alerts too.

Whatever comes from Gatehouse's machine is hostile. An alert is either a record that passed every
check of `watcher.parse_record`, or one of this module's own two, `copy_tampered` and
`watcher_stopped`.
"""

from __future__ import annotations

import contextlib
import json
import os
import time
from collections.abc import Callable, Iterable
from itertools import islice
from pathlib import Path

from .watcher import (
    FIRST_PREV_HASH,
    append_file,
    create_file,
    cut_torn_line,
    format_utc,
    line_hash,
    open_regular,
    parse_record,
    parse_utc,
    replace_file,
)
from .whitelist import strict_json

__all__ = ["CollectorError", "WatcherCollector"]

AlertSink = Callable[[dict[str, object]], object]

MAX_LINES_PER_PULL = 50_000
_BATCH_LINES = 1000
# In this order: a summary, or a sink that fails on one, never holds up a single alert.
_CHANNELS = ("single", "summed")


class CollectorError(Exception):
    """The local copy or state is damaged or can't be written. The text is fixed."""


class WatcherCollector:
    """Keeps the copy in `mirror_path` and hands alerts to `alert_sink`, each with its `channel`.

    An alert counts as delivered when `alert_sink` returns. If it raises, the alert is offered again
    at the next call, so one may come twice but none is lost.
    """

    def __init__(
        self,
        mirror_path: str | os.PathLike[str],
        state_path: str | os.PathLike[str],
        alert_sink: AlertSink,
        *,
        max_silence_s: float = 180,
        wall_clock: Callable[[], float] = time.time,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._mirror_path = Path(mirror_path)
        self._state_path = Path(state_path)
        self._sink = alert_sink
        self._max_silence_s = max_silence_s
        self._wall_clock = wall_clock
        self._clock = clock
        self._last_heard = clock()
        self._load()

    @property
    def last_seq(self) -> int:
        return self._seq

    @property
    def last_heartbeat_time(self) -> float:
        """When the watcher last showed life. Before the first record: when collecting began."""
        return self._state["last_heartbeat_time"]

    # Copying

    def pull_once(self, pull: Callable[[int], Iterable[str]]) -> int:
        """Fetch what follows `last_seq` with `pull(last_seq)`, and take it in.

        `pull` gives lines with their newline. One without it is still being written and is left
        for the next time. A failed fetch isn't an error here: `check_liveness` notices the silence.
        """
        try:
            fetched = list(islice(pull(self._seq), MAX_LINES_PER_PULL))
        except Exception:
            return 0
        if fetched and isinstance(fetched[-1], str) and not fetched[-1].endswith("\n"):
            fetched.pop()
        return self.ingest_lines(fetched)

    def ingest_lines(self, lines: Iterable[str]) -> int:
        """Add the lines that continue the chain, up to the first that doesn't. Returns how many."""
        added, batch, broken = 0, [], False
        for line in lines:
            try:
                raw = line.removesuffix("\n").encode("ascii")
                record = parse_record(raw, self._seq + len(batch), self._batch_hash(batch))
            except (AttributeError, TypeError, ValueError):  # the first two: not a string
                broken = True
                break
            batch.append((raw, record))
            if len(batch) == _BATCH_LINES:
                added += self._append(batch)
                batch = []
        added += self._append(batch)
        self._deliver()
        if broken:
            self._report_tampering()
        return added

    def check_prefix(self, lines: Iterable[str]) -> bool:
        """Compare the watcher's whole output, fetched again from line 1, with the copy.

        False, and an alert, if an old line there was changed or removed. The copy stays as it is.
        """
        theirs = iter(lines)
        same = True
        with self._guarded(), open_regular(self._mirror_path) as mirror:
            for ours in mirror:
                line = next(theirs, None)
                expected = ours[:-1].decode("ascii")
                if not isinstance(line, str) or line.removesuffix("\n") != expected:
                    same = False
                    break
        if not same:
            self._report_tampering()
        return same

    # Silence

    def check_liveness(self) -> bool:
        """False if the watcher or the copying has stopped. Alerts once each time that happens."""
        self._deliver()
        if self._is_fresh():
            self._set_flag("stopped_reported", False)
            return True
        if not self._state["stopped_reported"]:
            self._alert("watcher_stopped")
            self._set_flag("stopped_reported", True)
        return False

    def _is_fresh(self) -> bool:
        # Two clocks, so that setting this machine's time back doesn't hide a silence.
        silence = max(
            self._wall_clock() - self.last_heartbeat_time, self._clock() - self._last_heard
        )
        return silence <= self._max_silence_s

    # Inside

    @contextlib.contextmanager
    def _guarded(self):
        try:
            yield
        except OSError:
            raise CollectorError("the local copy can't be read or written") from None

    def _load(self) -> None:
        with self._guarded():
            state = self._read_state()
            new = state is None
            if new:
                state = {
                    "version": 1,
                    "last_seq": 0,
                    "last_hash": FIRST_PREV_HASH,
                    "last_heartbeat_time": self._wall_clock(),
                    "delivered": dict.fromkeys(_CHANNELS, 0),
                    "stopped_reported": False,
                    "tampering_reported": False,
                }
            self._state = state
            self._saved = b""
            intact = self._read_mirror()
            if not intact:
                self._alert("copy_tampered")
                raise CollectorError("the local copy is damaged")
            if new and self._seq > 0:
                # The state was lost. Which alerts were delivered isn't known: say so once,
                # and don't send years of them again.
                state["delivered"] = dict.fromkeys(_CHANNELS, self._size)
                self._alert("copy_tampered")
            self._save()

    def _read_state(self) -> dict | None:
        try:
            with open_regular(self._state_path) as handle:
                state = strict_json(handle.read())
        except (FileNotFoundError, ValueError):
            return None
        return state if isinstance(state, dict) and state.get("version") == 1 else None

    def _read_mirror(self) -> bool:
        """Check the whole copy, and find its end. False if it isn't what was written."""
        self._seq, self._hash, self._size = 0, FIRST_PREV_HASH, 0
        known_seq, known_hash = self._state["last_seq"], self._state["last_hash"]
        reached = known_seq == 0
        try:
            handle = open_regular(self._mirror_path)
        except FileNotFoundError:
            if not reached:
                return False
            create_file(self._mirror_path)
            return True
        torn = False
        with handle:
            for raw in handle:
                if not raw.endswith(b"\n"):
                    torn = True
                    break
                try:
                    parse_record(raw[:-1], self._seq, self._hash)
                except ValueError:
                    return False
                self._seq, self._hash = self._seq + 1, line_hash(raw[:-1])
                self._size += len(raw)
                reached = reached or (self._seq, self._hash) == (known_seq, known_hash)
        if reached and torn:
            cut_torn_line(self._mirror_path, self._size)
        return reached

    def _batch_hash(self, batch: list[tuple[bytes, dict[str, object]]]) -> str:
        return line_hash(batch[-1][0]) if batch else self._hash

    def _append(self, batch: list[tuple[bytes, dict[str, object]]]) -> int:
        if not batch:
            return 0
        data = b"".join(raw + b"\n" for raw, _record in batch)
        with self._guarded():
            if os.lstat(self._mirror_path).st_size != self._size:
                raise CollectorError("the local copy was changed; start the collector again")
            try:
                append_file(self._mirror_path, data)
            except OSError:
                with contextlib.suppress(OSError):  # else the next start does it
                    cut_torn_line(self._mirror_path, self._size)
                raise
            self._seq += len(batch)
            self._hash = self._batch_hash(batch)
            self._size += len(data)
            # The time in the record counts, not that of its arrival: an old backlog is no sign of
            # life. A time in the future counts as now, or it would hide a later silence.
            newest = max(parse_utc(record["time"]) for _raw, record in batch)
            newest = min(newest, self._wall_clock())
            if newest >= self.last_heartbeat_time:
                self._state["last_heartbeat_time"] = newest
            self._last_heard = self._clock()
            self._state["tampering_reported"] = False
            if self._is_fresh():
                self._state["stopped_reported"] = False
            self._save()
        return len(batch)

    def _deliver(self) -> None:
        """Hand over what the copy holds and the sink hasn't had yet."""
        delivered = self._state["delivered"]
        try:
            for channel in _CHANNELS:
                if delivered[channel] == self._size:
                    continue
                with self._guarded():
                    handle = open_regular(self._mirror_path)
                with handle:
                    handle.seek(delivered[channel])
                    while delivered[channel] < self._size:
                        with self._guarded():
                            raw = handle.readline()
                        try:
                            record = strict_json(raw)
                        except ValueError:
                            raise CollectorError("the local copy is damaged") from None
                        if record["channel"] == channel:
                            self._sink(record)
                        delivered[channel] += len(raw)
        finally:
            with self._guarded():
                self._save()

    def _alert(self, event: str) -> None:
        now = format_utc(self._wall_clock())
        self._sink({"time": now, "channel": "single", "event": event})

    def _report_tampering(self) -> None:
        """Once, until a good line arrives: every later fetch fails for the same reason."""
        if not self._state["tampering_reported"]:
            self._alert("copy_tampered")
            self._set_flag("tampering_reported", True)

    def _set_flag(self, name: str, value: bool) -> None:
        self._state[name] = value
        with self._guarded():
            self._save()

    def _save(self) -> None:
        self._state["last_seq"], self._state["last_hash"] = self._seq, self._hash
        data = json.dumps(self._state, separators=(",", ":")).encode("ascii")
        if data != self._saved:
            replace_file(self._state_path, data)
            self._saved = data
