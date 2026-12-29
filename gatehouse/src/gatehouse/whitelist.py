"""Strict loader for the owner's whitelist (CONTRACT.md section 8).

One fault anywhere makes the whole file invalid, and then everyone is refused. Error messages are
fixed texts: they never hold a path, an email or any other content of the file.
"""

from __future__ import annotations

import datetime
import json
import os
import re
import stat
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from types import MappingProxyType

__all__ = ["Service", "User", "Whitelist", "WhitelistError", "load_whitelist", "parse_whitelist"]

MAX_WHITELIST_BYTES = 1024 * 1024

USER_ID_RE = re.compile(r"^u_[a-z0-9]{8}\Z")
_SERVICE_ID_RE = re.compile(r"^[a-z][a-z0-9_]{0,31}\Z")
_DATE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}\Z")
_LABEL = r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
_EMAIL_LOCAL_RE = re.compile(r"[A-Za-z0-9_%+-]+(?:\.[A-Za-z0-9_%+-]+)*\Z")
_EMAIL_DOMAIN_RE = re.compile(rf"{_LABEL}(?:\.{_LABEL})+\Z")
_AUTHORITY_RE = re.compile(rf"(?P<host>{_LABEL}(?:\.{_LABEL})*)(?::(?P<port>[1-9][0-9]{{0,4}}))?\Z")
_URL_CHARS_RE = re.compile(r"[\x21-\x7E]+\Z")
# Control characters, and lone surrogates, which are not characters and can't be written as UTF-8.
_BAD_TEXT_RE = re.compile(r"[\x00-\x1F\x7F-\x9F\uD800-\uDFFF]")

_KINDS = ("link", "proxied", "keyed_api")


class WhitelistError(Exception):
    """The whitelist is missing, unsafe or invalid. Everyone is refused."""


class UnsafeFileError(Exception):
    """A record file is missing, not a regular file, or can't be read."""


@dataclass(frozen=True)
class Service:
    id: str
    name: str
    kind: str
    url: str


@dataclass(frozen=True)
class User:
    id: str
    email: str = field(repr=False)
    name: str = field(repr=False)
    services: tuple[str, ...]
    two_step_confirmed: datetime.date


@dataclass(frozen=True)
class Whitelist:
    services: Mapping[str, Service]
    users: Mapping[str, User]

    def user_by_email(self, email: str) -> User | None:
        """The listed person with this email, without regard to case."""
        if not email.isascii():  # lower() maps some non-ASCII letters onto ASCII ones
            return None
        wanted = email.lower()
        for user in self.users.values():
            if user.email.lower() == wanted:
                return user
        return None


# --- Strict input helpers, shared with the other modules -----------------------------------------


def _unique_pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("repeated JSON key")
    return result


def _no_constant(_text: str) -> object:
    raise ValueError("not a JSON number")


def strict_json(data: bytes) -> object:
    """Parse UTF-8 JSON, refusing repeated keys and NaN/Infinity. Raises ValueError only."""
    try:
        return json.loads(
            data.decode("utf-8"), object_pairs_hook=_unique_pairs, parse_constant=_no_constant
        )
    except (ValueError, RecursionError):
        raise ValueError("invalid JSON") from None


def is_clean_text(value: object, max_length: int) -> bool:
    """A string of 1 to `max_length` characters without control characters."""
    return (
        isinstance(value, str)
        and 1 <= len(value) <= max_length
        and _BAD_TEXT_RE.search(value) is None
    )


def lstat_regular(path: Path) -> os.stat_result:
    """Stat a file that must exist and be a regular file, not a symlink."""
    try:
        st = os.lstat(path)
    except (OSError, ValueError):
        raise UnsafeFileError("file is missing or can't be inspected") from None
    if not stat.S_ISREG(st.st_mode):
        raise UnsafeFileError("not a regular file")
    return st


def open_checked(path: Path, st: os.stat_result, flags: int) -> int:
    """Open the very file that `st` describes. The caller closes the descriptor."""
    try:
        fd = os.open(path, flags | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    except OSError:
        raise UnsafeFileError("file can't be opened") from None
    try:
        same = os.path.samestat(st, os.fstat(fd))
    except OSError:
        same = False
    if not same:
        os.close(fd)
        raise UnsafeFileError("file changed while it was opened")
    return fd


def read_checked(path: Path, st: os.stat_result, max_bytes: int | None = None) -> bytes:
    """Read the file that `st` describes, refusing more than `max_bytes`."""
    fd = open_checked(path, st, os.O_RDONLY)
    try:
        with os.fdopen(fd, "rb") as handle:
            data = handle.read(-1 if max_bytes is None else max_bytes + 1)
    except OSError:
        raise UnsafeFileError("file can't be read") from None
    if max_bytes is not None and len(data) > max_bytes:
        raise UnsafeFileError("file is too large")
    return data


# --- Loading -------------------------------------------------------------------------------------


def _mode_lets_us_write(st: os.stat_result) -> bool:
    if st.st_mode & stat.S_IWOTH:
        return True
    if st.st_mode & stat.S_IWGRP and st.st_gid in {os.getegid(), *os.getgroups()}:
        return True
    return bool(st.st_mode & stat.S_IWUSR) and st.st_uid == os.geteuid()


def ensure_not_writable(path: Path, st: os.stat_result) -> None:
    """Refuse a file that the running account could change or replace.

    An owner counts as able to write, because it can chmod. The same goes for the folder, where a
    writer could swap the file. There is no switch to turn this off.
    """
    try:
        parent = path.parent
        parent_st = os.stat(parent)
        unsafe = any(
            entry_st.st_uid == os.geteuid()
            or _mode_lets_us_write(entry_st)
            or os.access(entry, os.W_OK)
            for entry, entry_st in ((path, st), (parent, parent_st))
        )
    except OSError:
        unsafe = True
    if unsafe:
        raise WhitelistError("whitelist can be changed by the running account")


def load_whitelist(path: str | os.PathLike[str]) -> Whitelist:
    """Load and check the whitelist. Any fault raises WhitelistError."""
    file = Path(path)
    try:
        st = lstat_regular(file)
        ensure_not_writable(file, st)
        data = read_checked(file, st, MAX_WHITELIST_BYTES)
    except UnsafeFileError:
        raise WhitelistError("whitelist is missing, unsafe or unreadable") from None
    return parse_whitelist(data)


def parse_whitelist(data: bytes) -> Whitelist:
    """Check the bytes of a whitelist against every rule in CONTRACT.md section 8."""
    if len(data) > MAX_WHITELIST_BYTES:
        raise WhitelistError("whitelist is too large")
    try:
        document = strict_json(data)
    except ValueError:
        raise WhitelistError("whitelist is not valid JSON") from None

    top = _exact_object(document, ("version", "services", "users"))
    _require(type(top["version"]) is int and top["version"] == 1, "unknown version")

    services: dict[str, Service] = {}
    for raw in _list(top["services"]):
        service = _parse_service(raw)
        _require(service.id not in services, "repeated service id")
        services[service.id] = service

    users: dict[str, User] = {}
    emails: set[str] = set()
    for raw in _list(top["users"]):
        user = _parse_user(raw, services)
        _require(user.id not in users, "repeated user id")
        _require(user.email.lower() not in emails, "repeated email")
        users[user.id] = user
        emails.add(user.email.lower())

    return Whitelist(services=MappingProxyType(services), users=MappingProxyType(users))


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise WhitelistError(message)


def _exact_object(value: object, keys: tuple[str, ...]) -> dict[str, object]:
    if not isinstance(value, dict) or value.keys() != set(keys):
        raise WhitelistError("missing or unknown field")
    return value


def _list(value: object) -> list[object]:
    if not isinstance(value, list):
        raise WhitelistError("not a list")
    return value


def _matching(value: object, pattern: re.Pattern[str], message: str) -> str:
    if not isinstance(value, str) or pattern.fullmatch(value) is None:
        raise WhitelistError(message)
    return value


def _name(value: object) -> str:
    if not isinstance(value, str) or not is_clean_text(value, 64):
        raise WhitelistError("bad name")
    return value


def _parse_service(raw: object) -> Service:
    entry = _exact_object(raw, ("id", "name", "kind", "url"))
    kind = entry["kind"]
    if not isinstance(kind, str) or kind not in _KINDS:
        raise WhitelistError("unknown kind of service")
    return Service(
        id=_matching(entry["id"], _SERVICE_ID_RE, "bad service id"),
        name=_name(entry["name"]),
        kind=kind,
        url=_url(entry["url"]),
    )


def _url(value: object) -> str:
    url = _matching(value, _URL_CHARS_RE, "bad url")
    _require(len(url) <= 200 and url.startswith("https://"), "bad url")
    _require("?" not in url and "#" not in url, "bad url")
    # The authority pattern has no "@" or "\", so neither a user name nor a disguised one passes.
    authority = _AUTHORITY_RE.fullmatch(url.removeprefix("https://").partition("/")[0])
    if authority is None or int(authority["port"] or 443) > 65535:
        raise WhitelistError("bad url")
    return url


def _email(value: object) -> str:
    if not isinstance(value, str) or not value.isascii() or len(value) > 254:
        raise WhitelistError("bad email")
    local, _, domain = value.partition("@")
    _require(
        len(local) <= 64
        and _EMAIL_LOCAL_RE.fullmatch(local) is not None
        and _EMAIL_DOMAIN_RE.fullmatch(domain) is not None,
        "bad email",
    )
    return value


def _date(value: object) -> datetime.date:
    text = _matching(value, _DATE_RE, "bad date")
    try:
        return datetime.date.fromisoformat(text)
    except ValueError:
        raise WhitelistError("bad date") from None


def _parse_user(raw: object, services: Mapping[str, Service]) -> User:
    entry = _exact_object(raw, ("id", "email", "name", "services", "two_step_confirmed"))
    chosen: list[str] = []
    for service_id in _list(entry["services"]):
        if not isinstance(service_id, str) or service_id not in services:
            raise WhitelistError("unknown service")
        _require(service_id not in chosen, "repeated service")
        chosen.append(service_id)
    return User(
        id=_matching(entry["id"], USER_ID_RE, "bad user id"),
        email=_email(entry["email"]),
        name=_name(entry["name"]),
        services=tuple(chosen),
        two_step_confirmed=_date(entry["two_step_confirmed"]),
    )
