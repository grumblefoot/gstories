"""The watcher on Gatehouse's machine (GH-R24, CONTRACT.md section 7).

It reads the event logs of `home`, `front` and the owner's tool, and compares the watched files with
what it knew, without asking either program. It only reads those; it writes its own output and
state, and has no network code. The admin machine fetches the output (`watcher_collector`).

Output: one compact JSON object per line. `prev_hash` is the SHA-256 of the line before, without its
newline. Three channels keep noise away from alerts: `single`, `summed` and `heartbeat`.

Everything read is hostile. A record holds fixed words, checked internal ids, digests, counts and
times, never text from a log or a file (GH-R21). After a crash an alert may come twice, but none is
lost: records are written first, and only then the place reached in the logs.
"""

from __future__ import annotations

import contextlib
import datetime
import hashlib
import json
import os
import re
import secrets
import stat
import threading
import time
from collections.abc import Callable, Iterable, Mapping
from pathlib import Path
from types import MappingProxyType
from typing import BinaryIO

from .events import EventLogger
from .front_events import FrontEventLogger
from .whitelist import USER_ID_RE, strict_json

__all__ = [
    "FIRST_PREV_HASH",
    "LOG_NAMES",
    "SINGLE_EVENTS",
    "SUMMED_EVENTS",
    "Watcher",
    "WatcherError",
    "hash_watched",
    "parse_record",
]

FilePath = str | os.PathLike[str]

FIRST_PREV_HASH = "0" * 64
MAX_LINE_BYTES = 4096  # far more than any event or record needs
MAX_ENTRIES = 10_000  # files in one watched folder
_CHUNK_BYTES = 256 * 1024
_TAIL_BYTES = 1024

# In reading order: the log of `home`, the part most likely to be taken over, holds up no other.
LOG_NAMES = ("owner_admin", "front", "home")

SINGLE_EVENTS = MappingProxyType(
    {
        "owner_admin": frozenset({"passkey_approved", "passkey_removed"}),
        "front": frozenset(
            {
                "home_unavailable",
                "records_unavailable",
                "ticket_wrong_device",
                "session_new_device",
                "session_wrong_device",
                "passkey_waiting",
                "key_issued",
                "key_renewed",
                "key_replaced",
                "key_new_device",
            }
        ),
        "home": frozenset({"home_records_unavailable", "google_id_recorded"}),
    }
)
SUMMED_EVENTS = frozenset(
    {
        "channel_client_refused",
        "channel_server_refused",
        "home_reply_invalid",
        "signin_refused",
        "passkey_failed",
        "refusal_burst",
    }
)

_HEAD = ("seq", "prev_hash", "time", "channel", "event")
_OWN_TARGETS = ("watcher_state", "watcher_output")

_SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
_TIME_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z\Z")
# Too short and plain for an email, a key or a token. Any other file name is replaced by a digest.
_NAME = r"[a-z0-9_]{1,32}(?:\.[a-z0-9-]{1,12}){0,2}"
_NAME_RE = re.compile(rf"{_NAME}\Z")
_TARGET_RE = re.compile(rf"(?=.{{1,240}}\Z)[a-z][a-z0-9_]{{0,31}}(?::{_NAME}(?:/{_NAME})*)?\Z")


class WatcherError(Exception):
    """The watcher can't write its own records. The text is fixed."""


# --- Records, shared with the collector ----------------------------------------------------------


def format_utc(moment: float) -> str:
    return datetime.datetime.fromtimestamp(moment, datetime.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_utc(value: object) -> float:
    """Seconds since 1970. Raises ValueError."""
    if not isinstance(value, str) or _TIME_RE.match(value) is None:
        raise ValueError("not a UTC time")
    return datetime.datetime.fromisoformat(value).timestamp()


def line_hash(line: bytes) -> str:
    return hashlib.sha256(line).hexdigest()


def encode_record(record: Mapping[str, object]) -> bytes:
    return json.dumps(record, separators=(",", ":")).encode("ascii")


def _matches(pattern: re.Pattern[str], value: object) -> bool:
    return isinstance(value, str) and pattern.match(value) is not None


def _is_count(value: object) -> bool:
    return type(value) is int and value >= 1


def _event_fields(log: str, event: object, fields: dict[str, object]) -> dict[str, object] | None:
    """The fields in their fixed order, or None unless this log may hold exactly this event."""
    if log == "owner_admin":
        known = isinstance(event, str) and event in SINGLE_EVENTS[log]
        ok = known and fields.keys() == {"user"} and _matches(USER_ID_RE, fields["user"])
        return fields if ok else None
    written: list[str] = []
    logger = (EventLogger if log == "home" else FrontEventLogger)(written.append)
    try:
        logger.emit(event, **fields)  # its own rules decide, so the two can't drift apart
    except ValueError:
        return None
    return {name: value for name, value in json.loads(written[0]).items() if name in fields}


def _valid_payload(channel: object, event: object, payload: dict[str, object]) -> bool:
    names = tuple(payload)
    if channel == "heartbeat":
        return event == "watcher_alive" and not names
    if channel == "summed":
        counts = payload.get("counts")
        if event != "burst_summary" or names != ("since", "count", "counts"):
            return False
        parse_utc(payload["since"])
        return (
            isinstance(counts, dict)
            and counts.keys() <= SUMMED_EVENTS
            and all(map(_is_count, counts.values()))
            and _is_count(payload["count"])
            and payload["count"] == sum(counts.values())
        )
    if channel != "single":
        return False
    target = payload.get("target")
    if event == "log_tampered":
        return names == ("target",) and target in (*LOG_NAMES, *_OWN_TARGETS)
    if event == "file_missing":
        return names == ("target",) and _matches(_TARGET_RE, target)
    if event in ("file_changed", "file_added"):
        digest = payload.get("sha256")
        return (
            names == ("target", "sha256")
            and _matches(_TARGET_RE, target)
            and (_matches(_SHA256_RE, digest) or (event == "file_added" and digest is None))
        )
    log = payload.get("log")
    if names[:2] != ("log", "logged_at") or log not in LOG_NAMES:
        return False
    parse_utc(payload["logged_at"])
    fields = {name: value for name, value in payload.items() if name not in ("log", "logged_at")}
    checked = _event_fields(log, event, fields) if event in SINGLE_EVENTS[log] else None
    return checked is not None and tuple(checked) == names[2:]


def parse_record(line: bytes, last_seq: int, last_hash: str) -> dict[str, object]:
    """Check one output line (no newline) as the one after `last_seq`. Raises ValueError only."""
    record = strict_json(line) if len(line) <= MAX_LINE_BYTES else None
    if not isinstance(record, dict) or tuple(record)[: len(_HEAD)] != _HEAD:
        raise ValueError("not a watcher record")
    try:
        parse_utc(record["time"])
        payload = {name: value for name, value in record.items() if name not in _HEAD}
        ok = (
            encode_record(record) == line  # one spelling only
            and type(record["seq"]) is int
            and record["seq"] == last_seq + 1
            and record["prev_hash"] == last_hash
            and _valid_payload(record["channel"], record["event"], payload)
        )
    except (TypeError, ValueError):  # TypeError: a list or object where a word belongs
        ok = False
    if not ok:
        raise ValueError("not the next watcher record")
    return record


# --- Files ---------------------------------------------------------------------------------------


def open_regular(path: FilePath) -> BinaryIO:
    """Open for reading. OSError unless it is a regular file, reached without a final symlink."""
    # Without O_NONBLOCK, a pipe put in place of a file would hang the watcher.
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise OSError("not a regular file")
        return os.fdopen(fd, "rb")
    except BaseException:
        with contextlib.suppress(OSError):
            os.close(fd)
        raise


def _sync_folder(folder: Path) -> None:
    fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def replace_file(path: Path, data: bytes) -> None:
    """In one step: a crash leaves the old file or the new one."""
    temporary = path.parent / f".{path.name}.{secrets.token_hex(8)}"
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC
    try:
        with os.fdopen(os.open(temporary, flags, 0o600), "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temporary)
        raise
    _sync_folder(path.parent)


def create_file(path: Path) -> None:
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC
    os.close(os.open(path, flags, 0o640))
    _sync_folder(path.parent)


def append_file(path: Path, data: bytes) -> None:
    """Add to the end and wait until it is on the disk."""
    fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        view = memoryview(data)
        while view:
            view = view[os.write(fd, view) :]
        os.fsync(fd)
    finally:
        os.close(fd)


def cut_torn_line(path: Path, end: int) -> None:
    """Drop the unfinished last line that a crash or a full disk left after `end`."""
    fd = os.open(path, os.O_WRONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        os.ftruncate(fd, end)
        os.fsync(fd)
    finally:
        os.close(fd)


def _file_id(st: os.stat_result) -> list[int]:
    return [st.st_dev, st.st_ino]


def _hash_file(path: FilePath) -> str | None:
    """None if it is missing, unreadable or not a regular file."""
    try:
        with open_regular(path) as handle:
            return hashlib.file_digest(handle, "sha256").hexdigest()
    except OSError:
        return None


def _file_target(label: str, parts: tuple[str, ...]) -> str:
    name = "/".join(
        part if _NAME_RE.match(part) else f"name_{line_hash(os.fsencode(part))[:16]}"
        for part in parts
    )
    if len(label) + len(name) > 200:
        name = f"name_{line_hash(os.fsencode('/'.join(parts)))[:16]}"
    return f"{label}:{name}"


def _hash_folder(label: str, folder: Path) -> dict[str, str | None] | None:
    """Every entry below the folder, symlinks as None. None if any part can't be listed."""
    found: dict[str, str | None] = {}
    waiting: list[tuple[str, ...]] = [()]
    try:
        if not stat.S_ISDIR(os.lstat(folder).st_mode):
            return None
        while waiting:
            parts = waiting.pop()
            with os.scandir(folder.joinpath(*parts)) as entries:
                for entry in entries:
                    below = (*parts, entry.name)
                    if entry.is_dir(follow_symlinks=False):
                        waiting.append(below)
                    else:
                        found[_file_target(label, below)] = _hash_file(entry.path)
                    if len(found) + len(waiting) > MAX_ENTRIES:
                        return None
    except OSError:
        return None
    return found


def _look(
    label: str, path: Path, is_folder: bool | None
) -> tuple[bool | None, dict[str, str | None] | None]:
    """What is there now. `is_folder` is what it was before, None if that isn't known yet."""
    if is_folder is None:
        with contextlib.suppress(OSError):
            mode = os.lstat(path).st_mode
            is_folder = True if stat.S_ISDIR(mode) else False if stat.S_ISREG(mode) else None
    if is_folder:
        return True, _hash_folder(label, path)
    return is_folder, {label: _hash_file(path)}


def _checked_paths(watched: Mapping[str, FilePath]) -> dict[str, Path]:
    if not all(_matches(_TARGET_RE, label) for label in watched):
        raise ValueError("invalid label for a watched path")
    return {label: Path(path) for label, path in watched.items()}


def hash_watched(
    watched: Mapping[str, FilePath], *, optional: Iterable[str] = ()
) -> dict[str, str]:
    """A baseline for the owner to make right after installing, and to give to `Watcher`."""
    paths = _checked_paths(watched)
    optional_set = frozenset(optional)
    if not optional_set <= paths.keys():
        raise ValueError("unknown optional watched label")
    result: dict[str, str] = {}
    for label, path in paths.items():
        if label in optional_set:
            try:
                os.lstat(path)
            except FileNotFoundError:
                continue
        _, found = _look(label, path, None)
        if found is None or None in found.values():
            raise WatcherError("a watched file is missing or can't be read")
        result.update({target: digest for target, digest in found.items() if digest})
    return result


# --- The watcher ---------------------------------------------------------------------------------


def _new_position() -> dict[str, object]:
    return {"id": None, "offset": 0, "tail": line_hash(b""), "skipping": False, "lost": False}


def _tail_hash(handle: BinaryIO, offset: int) -> str:
    size = min(offset, _TAIL_BYTES)
    return line_hash(os.pread(handle.fileno(), size, offset - size))


class Watcher:
    """Call `poll` about every second. It returns the records it wrote.

    `logs` maps each name in LOG_NAMES to a path. `watched` maps labels to files or folders; a file
    in a folder is named `<label>:<name>`. The first run takes what it finds as the baseline, unless
    `baseline` (from `hash_watched`) says what should be there. A log is rotated by renaming it to
    `<name>.1`; any other replacement counts as tampering.
    """

    def __init__(
        self,
        logs: Mapping[str, FilePath],
        watched: Mapping[str, FilePath],
        output_path: FilePath,
        state_path: FilePath,
        *,
        optional_watched: Iterable[str] = (),
        baseline: Mapping[str, str] | None = None,
        burst_window_s: float = 300,
        heartbeat_interval_s: float = 60,
        clock: Callable[[], float] = time.monotonic,
        wall_clock: Callable[[], float] = time.time,
    ) -> None:
        if not logs.keys() <= set(LOG_NAMES):
            raise ValueError("unknown log name")
        if baseline is not None and not all(
            _matches(_TARGET_RE, target) and _matches(_SHA256_RE, digest)
            for target, digest in baseline.items()
        ):
            raise ValueError("invalid baseline")
        self._logs = {name: Path(logs[name]) for name in LOG_NAMES if name in logs}
        self._watched = _checked_paths(watched)
        self._optional_watched = frozenset(optional_watched)
        if not self._optional_watched <= self._watched.keys():
            raise ValueError("unknown optional watched label")
        self._baseline = None if baseline is None else dict(baseline)
        self._output_path = Path(output_path)
        self._state_path = Path(state_path)
        self._burst_window_s = burst_window_s
        self._heartbeat_interval_s = heartbeat_interval_s
        self._clock = clock
        self._wall_clock = wall_clock
        self._state: dict | None = None  # None: read it from the disk first
        self._saved = b""
        self._burst_started = 0.0
        self._last_beat: float | None = None
        self._pending: list[bytes] = []
        self._written: list[dict[str, object]] = []
        self._tampered: set[str] = set()

    def poll(self) -> list[dict[str, object]]:
        """Look at everything once. WatcherError if the output or state can't be written.

        After an error the next call starts again from what is on the disk.
        """
        self._pending, self._written, self._tampered = [], [], set()
        try:
            if self._state is None:
                self._load()
            self._check_output()
            self._check_files()
            self._commit()
            for name, path in self._logs.items():
                self._check_log(name, path)
                self._commit()
        except OSError:
            self._state = None
            raise WatcherError("the watcher's own records can't be read or written") from None
        except BaseException:
            self._state = None
            raise
        return self._written

    def run(self, stop: threading.Event, interval_s: float = 1.0) -> None:
        """Poll until `stop` is set. While polls fail no heartbeat is written, and that alerts."""
        while not stop.is_set():
            with contextlib.suppress(WatcherError):
                self.poll()
            stop.wait(interval_s)

    # State and output

    def _load(self) -> None:
        state = None
        try:
            with open_regular(self._state_path) as handle:
                data = handle.read()
            state = strict_json(data)
            if not isinstance(state, dict) or state.get("version") != 1:
                raise ValueError("unknown state")
            damaged = False
        except FileNotFoundError:
            damaged = False
        except ValueError:
            state, damaged = None, True
        fresh = state is None
        if state is None:
            state = {
                "version": 1,
                "seq": 0,
                "prev_hash": FIRST_PREV_HASH,
                "output": {"id": None, "size": 0},
                "files": None,
                "logs": {},
                "burst": {"since": None, "counts": {}},
            }
            with contextlib.suppress(FileNotFoundError):
                damaged = damaged or os.lstat(self._output_path).st_size > 0
        self._state = state
        self._saved = b""
        if fresh and damaged:
            self._read_output(0)  # goes on with the chain in the output
            self._tamper("watcher_state")
        since = state["burst"]["since"]
        if since is not None:  # a restart doesn't start the window again
            age = self._wall_clock() - since
            window = self._burst_window_s
            self._burst_started = self._clock() - (age if 0 <= age < window else window)

    def _read_output(self, start: int) -> bool:
        """Take in lines after `start` that the state doesn't know. False if one isn't ours."""
        state, ours, end = self._state, True, start
        try:
            handle = open_regular(self._output_path)
        except FileNotFoundError:
            create_file(self._output_path)
            handle = open_regular(self._output_path)
        with handle:
            handle.seek(start)
            for raw in handle:
                if not raw.endswith(b"\n"):
                    break
                end += len(raw)
                try:
                    record = parse_record(raw[:-1], state["seq"], state["prev_hash"])
                except ValueError:
                    ours = False
                    continue
                state["seq"], state["prev_hash"] = record["seq"], line_hash(raw[:-1])
            st = os.fstat(handle.fileno())
        if st.st_size > end:
            cut_torn_line(self._output_path, end)
        state["output"] = {"id": _file_id(st), "size": end}
        return ours

    def _check_output(self) -> None:
        known = self._state["output"]
        try:
            st = os.lstat(self._output_path)
            now = {"id": _file_id(st), "size": st.st_size}
        except FileNotFoundError:
            now = {"id": None, "size": 0}
        if now == known and now["id"] is not None:
            return
        same = known["id"] in (None, now["id"]) and now["size"] >= known["size"]
        # The same file, longer: a crash came between writing records and saving the state.
        ours = self._read_output(known["size"] if same else 0)
        if not (same and ours):
            self._tamper("watcher_output")

    def _add(self, channel: str, event: str, payload: Mapping[str, object]) -> None:
        state = self._state
        record = {
            "seq": state["seq"] + 1,
            "prev_hash": state["prev_hash"],
            "time": format_utc(self._wall_clock()),
            "channel": channel,
            "event": event,
            **payload,
        }
        line = encode_record(record)
        state["seq"], state["prev_hash"] = record["seq"], line_hash(line)
        self._pending.append(line + b"\n")
        self._written.append(record)

    def _tamper(self, target: str) -> None:
        """Once per poll for each target, so that a log full of rubbish can't bury the rest."""
        if target not in self._tampered:
            self._tampered.add(target)
            self._add("single", "log_tampered", {"target": target})

    def _commit(self) -> None:
        """Write what is waiting and what is due, then the state."""
        now, state = self._clock(), self._state
        burst = state["burst"]
        if burst["counts"] and now - self._burst_started >= self._burst_window_s:
            counts = dict(sorted(burst["counts"].items()))
            summary = {
                "since": format_utc(burst["since"]),
                "count": sum(counts.values()),
                "counts": counts,
            }
            self._add("summed", "burst_summary", summary)
            state["burst"] = {"since": None, "counts": {}}
        if self._last_beat is None or now - self._last_beat >= self._heartbeat_interval_s:
            self._add("heartbeat", "watcher_alive", {})
            self._last_beat = now
        if self._pending:
            data = b"".join(self._pending)
            append_file(self._output_path, data)
            state["output"]["size"] += len(data)
            self._pending = []
        saved = json.dumps(state, separators=(",", ":")).encode("ascii")
        if saved != self._saved:
            replace_file(self._state_path, saved)
            self._saved = saved

    # Watched files

    def _check_files(self) -> None:
        known = self._state["files"]
        take_as_is = known is None and self._baseline is None
        entries = {}
        for label, path in self._watched.items():
            entry = (known or {}).get(label)
            if entry is None:
                expected = self._baseline if known is None and self._baseline else {}
                old = {
                    target: digest
                    for target, digest in expected.items()
                    if target == label or target.startswith(f"{label}:")
                }
                entry = {"folder": None, "gone": False, "files": old}
            entries[label] = self._compare(label, path, entry, take_as_is)
        self._state["files"] = entries

    def _compare(self, label: str, path: Path, entry: dict, take_as_is: bool) -> dict:
        if label in self._optional_watched:
            return self._compare_optional(label, path, entry, take_as_is)
        folder, new = _look(label, path, entry["folder"])
        old = entry["files"]
        if new is None:  # the whole folder: one alert, and its files stay known
            if not entry["gone"]:
                self._add("single", "file_missing", {"target": label})
            return {"folder": folder, "gone": True, "files": old}
        for target in sorted(old.keys() | new.keys()):
            known, was, now = target in old, old.get(target), new.get(target)
            if now is None:
                if was is not None or (not known and (take_as_is or not folder)):
                    self._add("single", "file_missing", {"target": target})
                elif not known:  # a symlink or the like, new in a folder
                    self._add("single", "file_added", {"target": target, "sha256": None})
            elif known and was != now:
                self._add("single", "file_changed", {"target": target, "sha256": now})
            elif not known and not take_as_is:
                self._add("single", "file_added", {"target": target, "sha256": now})
        return {"folder": folder, "gone": False, "files": new}

    def _compare_optional(self, label: str, path: Path, entry: dict, take_as_is: bool) -> dict:
        """Compare a watched path where absence is normal, and appearing or changing alerts."""
        old = entry["files"]
        try:
            os.lstat(path)
        except FileNotFoundError:
            if not entry.get("absent") and (old or entry["folder"] is not None):
                if old:
                    for target in sorted(old):
                        self._add("single", "file_missing", {"target": target})
                else:
                    self._add("single", "file_missing", {"target": label})
            return {"folder": None, "gone": False, "absent": True, "files": {}}

        was_absent = bool(entry.get("absent"))
        folder, new = _look(label, path, None if was_absent else entry["folder"])
        if new is None:
            if not entry["gone"]:
                self._add("single", "file_missing", {"target": label})
            return {"folder": folder, "gone": True, "absent": False, "files": old}
        if was_absent and not new:
            self._add("single", "file_added", {"target": label, "sha256": None})
            return {"folder": folder, "gone": False, "absent": False, "files": new}
        effective_take_as_is = take_as_is and not was_absent
        for target in sorted(old.keys() | new.keys()):
            known, was, now = target in old, old.get(target), new.get(target)
            if now is None:
                if was is not None:
                    self._add("single", "file_missing", {"target": target})
                elif not known:
                    if not effective_take_as_is:
                        self._add("single", "file_added", {"target": target, "sha256": None})
            elif known and was != now:
                self._add("single", "file_changed", {"target": target, "sha256": now})
            elif not known and not effective_take_as_is:
                self._add("single", "file_added", {"target": target, "sha256": now})
        return {"folder": folder, "gone": False, "absent": False, "files": new}

    # Event logs

    def _check_log(self, name: str, path: Path) -> None:
        place = self._state["logs"].setdefault(name, _new_position())
        try:
            handle = open_regular(path)
        except OSError:
            # Between the two steps of a rotation the log is missing for a moment.
            if not self._read_rotated(name, path, place, finished=False) and not place["lost"]:
                place["lost"] = True
                self._tamper(name)
            return
        with handle:
            file_id = _file_id(os.fstat(handle.fileno()))
            if place["id"] != file_id:
                if (
                    place["id"] is not None
                    and not self._read_rotated(name, path, place, finished=True)
                    and not place["lost"]
                ):
                    self._tamper(name)
                place.update(_new_position(), id=file_id)
            place["lost"] = False
            self._read_log(name, handle, place)

    def _read_rotated(self, name: str, path: Path, place: dict, *, finished: bool) -> bool:
        """Read on in `<name>.1`. False if that isn't the log that was being read."""
        if place["id"] is None:
            return False
        try:
            handle = open_regular(path.with_name(f"{path.name}.1"))
        except OSError:
            return False
        with handle:
            st = os.fstat(handle.fileno())
            if _file_id(st) != place["id"]:
                return False
            self._read_log(name, handle, place)
            if finished and place["offset"] < st.st_size:  # a last line that nobody will finish
                self._tamper(name)
        return True

    def _read_log(self, name: str, handle: BinaryIO, place: dict, *, max_bytes: int = 4 * 1024 * 1024) -> None:
        size = os.fstat(handle.fileno()).st_size  # what comes later is for the next poll
        if size < place["offset"] or _tail_hash(handle, place["offset"]) != place["tail"]:
            self._tamper(name)
            place.update(_new_position(), id=place["id"])  # better twice than never
        limit = min(size, place["offset"] + max_bytes)
        while place["offset"] < limit:
            offset = place["offset"]
            chunk = os.pread(handle.fileno(), min(_CHUNK_BYTES, limit - offset), offset)
            if not chunk:
                break
            start = 0
            if place["skipping"]:  # in a line that was too long
                start = chunk.find(b"\n") + 1
                place["skipping"] = start == 0
            end = chunk.rfind(b"\n") + 1
            if place["skipping"]:
                end = len(chunk)
            elif end > start:
                self._take_lines(name, chunk[start : end - 1].split(b"\n"))
            elif len(chunk) - start > MAX_LINE_BYTES:
                self._tamper(name)
                place["skipping"] = True
                end = len(chunk)
            elif start == 0:
                break  # a line still being written
            place["offset"] = offset + end
            place["tail"] = _tail_hash(handle, place["offset"])
            self._commit()

    def _take_lines(self, name: str, lines: Iterable[bytes]) -> None:
        burst = self._state["burst"]
        for line in lines:
            try:
                fields = strict_json(line) if len(line) <= MAX_LINE_BYTES else None
                if not isinstance(fields, dict):
                    raise ValueError("not an event")
                logged_at = fields.pop("time", None)
                parse_utc(logged_at)
                event = fields.pop("event", None)
                checked = _event_fields(name, event, fields)
                if checked is None:
                    raise ValueError("not an event of this log")
            except ValueError:
                self._tamper(name)
                continue
            if event in SINGLE_EVENTS[name]:
                self._add("single", event, {"log": name, "logged_at": logged_at, **checked})
            elif event in SUMMED_EVENTS:
                if not burst["counts"]:
                    burst["since"] = self._wall_clock()
                    self._burst_started = self._clock()
                burst["counts"][event] = burst["counts"].get(event, 0) + 1
