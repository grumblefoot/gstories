"""Runs the watcher as a service (GH-R24), and holds what the three services' start-up shares.

    python -m gatehouse.watcher_main --config FILE

FILE is JSON with exactly these fields: `logs` (the path of each of `home`, `front` and
`owner_admin`), `watched` (label to file or folder), `output_path`, `state_path` and
`poll_interval_s` (0.1 to 60).

The services never print or log a text (GH-R21): the exit code alone says what went wrong. systemd
shows these codes by name. The shared part lives here because this service may load no network
code, so neither of the others could hold it.
"""

from __future__ import annotations

import contextlib
import os
import signal
import stat
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TypeVar

from .watcher import LOG_NAMES, Watcher, WatcherError
from .whitelist import UnsafeFileError, lstat_regular, open_checked, read_checked, strict_json

__all__ = [
    "EXIT_CONFIG",
    "EXIT_FAULT",
    "EXIT_USAGE",
    "STOP_SIGNALS",
    "ConfigError",
    "EventFile",
    "WatcherSettings",
    "absolute_path",
    "exact_object",
    "load_settings",
    "main",
    "make_watcher",
    "read_file",
    "run_service",
    "text_field",
]

EXIT_USAGE, EXIT_FAULT, EXIT_CONFIG = 64, 70, 78  # USAGE, SOFTWARE and CONFIG of sysexits.h
STOP_SIGNALS = frozenset({signal.SIGTERM, signal.SIGINT})
MAX_CONFIG_BYTES = 1024 * 1024

Settings = TypeVar("Settings")


# --- Shared by the three services ----------------------------------------------------------------


class ConfigError(Exception):
    """The configuration, or a file it names, can't be used. The text is fixed."""


def read_file(path: str | os.PathLike[str], max_bytes: int, *, forbidden_mode: int) -> bytes:
    """A regular file, not a symlink, with none of the `forbidden_mode` bits."""
    file = Path(path)
    try:
        st = lstat_regular(file)
        if stat.S_IMODE(st.st_mode) & forbidden_mode:
            raise ConfigError("a file is open to other accounts")
        return read_checked(file, st, max_bytes)
    except UnsafeFileError:
        raise ConfigError("a file is missing, unsafe or unreadable") from None


def exact_object(value: object, names: Sequence[str]) -> dict[str, object]:
    if not isinstance(value, dict) or value.keys() != set(names):
        raise ConfigError("missing or unknown field")
    return value


def text_field(value: object) -> str:
    if not isinstance(value, str) or not value:
        raise ConfigError("not a text")
    return value


def absolute_path(value: object) -> Path:
    path = text_field(value)
    if not path.startswith("/") or "\0" in path:
        raise ConfigError("not an absolute path")
    return Path(path)


class EventFile:
    """Adds lines to an event log. Installation makes the file; a running program never does.

    It is opened for each line, so that a log rotated by renaming needs no restart.
    """

    def __init__(self, path: Path) -> None:
        self._path = path
        try:
            os.close(self._open())
        except UnsafeFileError:
            raise ConfigError("the event log can't be written") from None

    def _open(self) -> int:
        return open_checked(self._path, lstat_regular(self._path), os.O_WRONLY | os.O_APPEND)

    def __call__(self, line: str) -> None:
        data = line.encode("ascii")
        fd = self._open()
        try:
            if os.write(fd, data) != len(data):
                raise OSError("an event was only partly written")
        finally:
            os.close(fd)


def run_service(
    argv: Sequence[str] | None,
    load: Callable[[object], Settings],
    serve: Callable[[Settings], None],
) -> int:
    """Load the configuration, serve until a signal, and return the exit code. Never a text."""
    args = sys.argv[1:] if argv is None else list(argv)
    if len(args) != 2 or args[0] != "--config":
        return EXIT_USAGE
    try:
        document = strict_json(read_file(args[1], MAX_CONFIG_BYTES, forbidden_mode=0o022))
        settings = load(document)
    except (Exception, KeyboardInterrupt):  # noqa: BLE001 - whatever is wrong, it doesn't start
        return EXIT_CONFIG
    try:
        serve(settings)
    except (Exception, KeyboardInterrupt):  # noqa: BLE001 - a traceback could quote a visitor
        return EXIT_FAULT
    return 0


# --- The watcher ---------------------------------------------------------------------------------


@dataclass(frozen=True)
class WatcherSettings:
    logs: Mapping[str, Path]
    watched: Mapping[str, Path]
    output_path: Path
    state_path: Path
    poll_interval_s: float
    optional_watched: frozenset[str] = frozenset()


_WATCHER_FIELDS = ("logs", "watched", "output_path", "state_path", "poll_interval_s")


def load_settings(document: object) -> WatcherSettings:
    fields = exact_object(document, _WATCHER_FIELDS)
    logs = exact_object(fields["logs"], LOG_NAMES)
    watched, interval = fields["watched"], fields["poll_interval_s"]
    if not isinstance(watched, dict) or not watched:
        raise ConfigError("nothing to watch")
    if type(interval) not in (int, float) or not 0.1 <= interval <= 60:
        raise ConfigError("bad interval")
    watched_paths: dict[str, Path] = {}
    optional: set[str] = set()
    for label, spec in watched.items():
        if isinstance(spec, str):
            watched_paths[label] = absolute_path(spec)
        elif isinstance(spec, dict):
            item = exact_object(spec, ("path", "missing_ok"))
            if type(item["missing_ok"]) is not bool:
                raise ConfigError("bad missing_ok")
            watched_paths[label] = absolute_path(item["path"])
            if item["missing_ok"]:
                optional.add(label)
        else:
            raise ConfigError("bad watched entry")
    settings = WatcherSettings(
        logs={name: absolute_path(path) for name, path in logs.items()},
        watched=watched_paths,
        output_path=absolute_path(fields["output_path"]),
        state_path=absolute_path(fields["state_path"]),
        poll_interval_s=interval,
        optional_watched=frozenset(optional),
    )
    make_watcher(settings)  # it checks the labels, and touches no file yet
    return settings


def make_watcher(settings: WatcherSettings) -> Watcher:
    return Watcher(
        settings.logs,
        settings.watched,
        settings.output_path,
        settings.state_path,
        optional_watched=settings.optional_watched,
    )


def _serve(settings: WatcherSettings) -> None:
    watcher = make_watcher(settings)
    # Blocked, a signal waits until a poll is done, and ends the pause between two at once.
    before = signal.pthread_sigmask(signal.SIG_BLOCK, STOP_SIGNALS)
    try:
        while True:
            with contextlib.suppress(WatcherError):  # then no heartbeat either, and that alerts
                watcher.poll()
            if signal.sigtimedwait(STOP_SIGNALS, settings.poll_interval_s) is not None:
                return
    finally:
        signal.pthread_sigmask(signal.SIG_SETMASK, before)


def main(argv: Sequence[str] | None = None) -> int:
    return run_service(argv, load_settings, _serve)


if __name__ == "__main__":
    sys.exit(main())
