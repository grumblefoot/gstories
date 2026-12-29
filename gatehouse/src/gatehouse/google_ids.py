"""`home`'s record of Google account ids (GH-R3): which `sub` belongs to which internal user.

The file is JSON Lines and only ever grows. `home` can add an id for a person who has none; the
machine (`chattr +a`, slice 8) stops it changing or removing one. Installation makes the empty
file, so a missing one is damage, never a fresh start.
"""

from __future__ import annotations

import json
import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from types import MappingProxyType

from .whitelist import (
    USER_ID_RE,
    UnsafeFileError,
    is_clean_text,
    lstat_regular,
    open_checked,
    read_checked,
    strict_json,
)

__all__ = ["GoogleIdStore", "GoogleIds", "GoogleIdsError"]

MAX_SUB_LENGTH = 255


class GoogleIdsError(Exception):
    """The record is missing or damaged, or an id may not or could not be added."""


@dataclass(frozen=True)
class GoogleIds:
    """The record as it was when loaded."""

    sub_by_user: Mapping[str, str] = field(repr=False)
    user_by_sub: Mapping[str, str] = field(repr=False)


def _valid_binding(user_id: object, sub: object) -> bool:
    return (
        isinstance(user_id, str)
        and USER_ID_RE.fullmatch(user_id) is not None
        and is_clean_text(sub, MAX_SUB_LENGTH)
    )


def _parse(data: bytes) -> GoogleIds:
    sub_by_user: dict[str, str] = {}
    user_by_sub: dict[str, str] = {}
    if data and not data.endswith(b"\n"):
        raise GoogleIdsError("record ends in the middle of a line")
    for line in data.split(b"\n")[:-1]:
        try:
            entry = strict_json(line)
        except ValueError:
            raise GoogleIdsError("record has a malformed line") from None
        if not isinstance(entry, dict) or entry.keys() != {"user", "sub"}:
            raise GoogleIdsError("record has a malformed line")
        user_id, sub = entry["user"], entry["sub"]
        if not _valid_binding(user_id, sub):
            raise GoogleIdsError("record has a malformed line")
        # `record_sub` never repeats either one, so any repeat means something else wrote here.
        if user_id in sub_by_user or sub in user_by_sub:
            raise GoogleIdsError("record names a person or a Google id twice")
        sub_by_user[user_id] = sub
        user_by_sub[sub] = user_id
    return GoogleIds(MappingProxyType(sub_by_user), MappingProxyType(user_by_sub))


class GoogleIdStore:
    def __init__(self, path: str | os.PathLike[str]) -> None:
        self._path = Path(path)

    def load(self) -> GoogleIds:
        """Read and check the whole record. Any fault raises GoogleIdsError."""
        return self._load()[0]

    def _load(self) -> tuple[GoogleIds, os.stat_result]:
        try:
            st = lstat_regular(self._path)
            data = read_checked(self._path, st)
        except UnsafeFileError:
            raise GoogleIdsError("record is missing, unsafe or unreadable") from None
        return _parse(data), st

    def record_sub(self, user_id: str, sub: str) -> None:
        """Add the first Google id of one person. Never changes an existing line."""
        if not _valid_binding(user_id, sub):
            raise GoogleIdsError("not a valid user id or Google id")
        current, st = self._load()
        if user_id in current.sub_by_user:
            raise GoogleIdsError("this person already has a Google id")
        if sub in current.user_by_sub:
            raise GoogleIdsError("this Google id already belongs to someone")

        line = (json.dumps({"user": user_id, "sub": sub}) + "\n").encode("ascii")
        try:
            fd = open_checked(self._path, st, os.O_WRONLY | os.O_APPEND)
        except UnsafeFileError:
            raise GoogleIdsError("record can't be opened for adding") from None
        try:
            # A short write leaves a line without its end, which the next load reports as damage.
            if os.write(fd, line) != len(line):
                raise GoogleIdsError("record was only partly written")
            os.fsync(fd)
        except OSError:
            raise GoogleIdsError("record can't be written") from None
        finally:
            os.close(fd)
