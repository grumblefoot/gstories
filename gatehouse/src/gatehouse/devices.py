"""Device records: the source key and the known devices (CONTRACT.md sections 2.2, 2.5 and 4.3).

Installation makes both files. A running program never does: if one is missing or damaged, every
call raises DeviceRecordsError. Both are read afresh each time, so a repaired file works at once.
"""

from __future__ import annotations

import contextlib
import hashlib
import hmac
import json
import os
import re
import secrets
import stat
from pathlib import Path

from .events import SOURCE_RE
from .front_events import KEY_ID_RE, FrontEventLogger
from .whitelist import USER_ID_RE, UnsafeFileError, lstat_regular, read_checked, strict_json

__all__ = ["DeviceRecordsError", "DeviceStore"]

MAX_KNOWN_BYTES = 16 * 1024 * 1024
_KEY_RE = re.compile(rb"^[0-9a-f]{64}\n?\Z")


class DeviceRecordsError(Exception):
    """The source key or the list of known devices is missing or damaged. `front` refuses."""


class DeviceStore:
    """`key_path` holds the source key: 64 lowercase hex characters, at most one newline after."""

    def __init__(self, key_path: Path, known_path: Path, events: FrontEventLogger) -> None:
        self._key_path = Path(key_path)
        self._known_path = Path(known_path)
        self._events = events

    def check(self) -> None:
        """Raise unless both files load."""
        self._load_key()
        self._load_known()

    def source_for_address(self, addr: str) -> str:
        """The stand-in id of a device, from the address of its connection."""
        return hmac.new(self._load_key(), addr.encode("utf-8"), hashlib.sha256).hexdigest()

    def record_device_use(
        self, user_id: str, source: str, *, kind: str, key_id: str | None = None
    ) -> bool:
        """Remember this device for this person. True, and an event, if it was new for them."""
        if USER_ID_RE.fullmatch(user_id) is None or SOURCE_RE.fullmatch(source) is None:
            raise ValueError("invalid user or source")
        if kind == "session" and key_id is None:
            event, fields = "session_new_device", {}
        elif kind == "key" and key_id is not None and KEY_ID_RE.fullmatch(key_id):
            event, fields = "key_new_device", {"key_id": key_id}
        else:
            raise ValueError("invalid kind of use")
        known = self._load_known()
        if source in known.get(user_id, ()):
            return False
        known.setdefault(user_id, []).append(source)
        self._save(known)
        self._events.emit(event, user=user_id, source=source, **fields)
        return True

    # Inside

    def _read(self, path: Path, forbidden_mode: int, max_bytes: int) -> bytes:
        try:
            st = lstat_regular(path)
            if stat.S_IMODE(st.st_mode) & forbidden_mode:
                raise UnsafeFileError("file is open to other accounts")
            return read_checked(path, st, max_bytes)
        except UnsafeFileError:
            raise DeviceRecordsError("device records are missing or unsafe") from None

    def _load_key(self) -> bytes:
        data = self._read(self._key_path, 0o177, 65)
        if _KEY_RE.fullmatch(data) is None:
            raise DeviceRecordsError("the source key is damaged")
        return bytes.fromhex(data[:64].decode("ascii"))

    def _load_known(self) -> dict[str, list[str]]:
        data = self._read(self._known_path, 0o022, MAX_KNOWN_BYTES)
        try:
            document = strict_json(data)
        except ValueError:
            raise DeviceRecordsError("the known devices are damaged") from None
        if (
            not isinstance(document, dict)
            or document.keys() != {"version", "devices"}
            or type(document["version"]) is not int
            or document["version"] != 1
            or not isinstance(document["devices"], dict)
        ):
            raise DeviceRecordsError("the known devices are damaged")
        for user_id, sources in document["devices"].items():
            if (
                USER_ID_RE.fullmatch(user_id) is None
                or not isinstance(sources, list)
                or not all(isinstance(item, str) and SOURCE_RE.fullmatch(item) for item in sources)
                or len(set(sources)) != len(sources)
            ):
                raise DeviceRecordsError("the known devices are damaged")
        return document["devices"]

    def _save(self, known: dict[str, list[str]]) -> None:
        """Replace the file in one step, so that a crash leaves the old one or the new one."""
        document = {"version": 1, "devices": known}
        data = json.dumps(document, separators=(",", ":")).encode("ascii")
        folder = self._known_path.parent
        temporary = folder / f".{self._known_path.name}.{secrets.token_hex(8)}"
        try:
            flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC
            try:
                with os.fdopen(os.open(temporary, flags, 0o600), "wb") as handle:
                    handle.write(data)
                    handle.flush()
                    os.fsync(handle.fileno())
                os.replace(temporary, self._known_path)
            except BaseException:
                with contextlib.suppress(OSError):
                    os.unlink(temporary)
                raise
            folder_fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
            try:
                os.fsync(folder_fd)
            finally:
                os.close(folder_fd)
        except OSError:
            raise DeviceRecordsError("the known devices can't be saved") from None
