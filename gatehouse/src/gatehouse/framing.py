"""Strict HTTP/1.1 request framing for every port of `front` (CONTRACT.md section 3.1, GH-R15).

Adapted from `amdserver/e7/stfront.py`. One request per connection. Error texts are fixed and never
repeat what a visitor sent.
"""

from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass, field

from .refusals import Headers, header_values

__all__ = [
    "MAX_CONNECTIONS",
    "MAX_CONNECTIONS_PER_SOURCE",
    "MAX_SERVICE_BODY_BYTES",
    "MAX_SITE_BODY_BYTES",
    "SITE_REQUEST_TIMEOUT_S",
    "BodyReader",
    "ClientGoneError",
    "ConnectionLimiter",
    "FramingError",
    "RequestHead",
    "StalledError",
    "parse_header_lines",
    "read_request",
]

MAX_HEAD_BYTES = 65536  # with the empty line that ends it
MAX_SITE_BODY_BYTES = 65536
MAX_SERVICE_BODY_BYTES = 32 * 1024 * 1024
HEAD_TIMEOUT_S = 15.0
BODY_TIMEOUT_S = 30.0
SITE_REQUEST_TIMEOUT_S = 30.0
MAX_CONNECTIONS = 64
MAX_CONNECTIONS_PER_SOURCE = 8

# More than a StreamReader with the default limit ever holds. One read so takes everything that
# has arrived, and no bytes beyond the declared body stay behind unseen.
_READ_ALL = 1 << 18

_TOKEN_RE = re.compile(rb"^[!#$%&'*+\-.^_`|~0-9A-Za-z]+\Z")
_LENGTH_RE = re.compile(r"^[0-9]{1,10}\Z")
_CONTROL_RE = re.compile(rb"[\x00-\x1F\x7F]")
_CONTROL_BUT_TAB_RE = re.compile(rb"[\x00-\x08\x0A-\x1F\x7F]")
_BARE_CR_OR_LF_RE = re.compile(rb"(?<!\r)\n|\r(?!\n|\Z)")


@dataclass(frozen=True)
class RequestHead:
    method: str = field(repr=False)
    target: str = field(repr=False)  # raw, as sent
    headers: Headers = field(repr=False)

    @property
    def path(self) -> str:
        return self.target.partition("?")[0]

    @property
    def query(self) -> str | None:
        """What follows the first `?`, or None without one."""
        _, mark, query = self.target.partition("?")
        return query if mark else None


class FramingError(Exception):
    """The request isn't clearly framed. `head` is set if at least its lines could be read."""

    def __init__(self, message: str, head: RequestHead | None = None) -> None:
        super().__init__(message)
        self.head = head


class StalledError(FramingError):
    """The visitor stopped sending. The connection is closed without an answer."""


class ClientGoneError(Exception):
    """The visitor closed the connection without sending anything."""


class ConnectionLimiter:
    """At most `limit` open connections, and at most `per_source_limit` per source. Never queues."""

    def __init__(
        self,
        limit: int = MAX_CONNECTIONS,
        *,
        per_source_limit: int = MAX_CONNECTIONS_PER_SOURCE,
        exempt_source: str | None = None,
    ) -> None:
        if limit < 1 or per_source_limit < 1:
            raise ValueError("connection limits must be positive")
        self.limit = limit
        self.per_source_limit = per_source_limit
        self.exempt_source = exempt_source
        self.active = 0
        self._by_source: dict[str, int] = {}

    def try_acquire(self, source: str | None = None) -> bool:
        if self.active >= self.limit:
            return False
        if source is not None and source != self.exempt_source:
            count = self._by_source.get(source, 0)
            if count >= self.per_source_limit:
                return False
            self._by_source[source] = count + 1
        self.active += 1
        return True

    def release(self, source: str | None = None) -> None:
        self.active -= 1
        if source is not None and source != self.exempt_source:
            count = self._by_source.get(source, 0)
            if count <= 1:
                self._by_source.pop(source, None)
            else:
                self._by_source[source] = count - 1


def parse_header_lines(lines: list[bytes], *, allow_tab: bool = False) -> Headers:
    """Header lines without their CRLF, as names and values. Raises FramingError.

    `allow_tab` is for replies of a service, where a tab inside a value is legal and harmless.
    """
    control = _CONTROL_BUT_TAB_RE if allow_tab else _CONTROL_RE
    headers: Headers = []
    for line in lines:
        name, colon, value = line.partition(b":")
        # A folded line starts with a space or a tab, and so has no valid name either.
        if not colon or _TOKEN_RE.fullmatch(name) is None:
            raise FramingError("malformed header line")
        if control.search(value):
            raise FramingError("control character in a header value")
        headers.append((name.decode("ascii"), value.strip(b" \t").decode("latin-1")))
    return headers


class BodyReader:
    """Hands out exactly the declared body."""

    def __init__(
        self, reader: asyncio.StreamReader, initial: bytes, length: int, timeout_s: float
    ) -> None:
        self._reader = reader
        self._initial = initial
        self._timeout_s = timeout_s
        self.remaining = length

    async def read(self) -> bytes:
        """The next piece, or b"" at the end."""
        if self.remaining == 0:
            return b""
        chunk, self._initial = self._initial, b""
        if not chunk:
            try:
                async with asyncio.timeout(self._timeout_s):
                    chunk = await self._reader.read(_READ_ALL)
            except TimeoutError:
                raise StalledError("the body stopped arriving") from None
        if not chunk:
            raise FramingError("the body ended early")
        if len(chunk) > self.remaining:
            raise FramingError("bytes beyond the declared body")
        self.remaining -= len(chunk)
        return chunk

    async def read_all(self) -> bytes:
        body = bytearray()
        while chunk := await self.read():
            body += chunk
        return bytes(body)


async def _read_head(reader: asyncio.StreamReader) -> tuple[bytes, bytes]:
    buffer = bytearray()
    while True:
        chunk = await reader.read(_READ_ALL)
        if not chunk:
            if not buffer:
                raise ClientGoneError
            raise FramingError("the head ended early")
        seen = max(0, len(buffer) - 3)  # the end of the head may be split over two reads
        buffer += chunk
        end = buffer.find(b"\r\n\r\n", seen)
        head = bytes(buffer[seen : end + 4 if end >= 0 else len(buffer)])
        # Checked as it arrives, or a head with bare line feeds would only ever time out. `seen`
        # may fall between a CR and its LF: that LF was checked before.
        if _BARE_CR_OR_LF_RE.search(head, 1 if seen and head[:1] == b"\n" else 0):
            raise FramingError("bare CR or LF")
        if (end + 4 if end >= 0 else len(buffer)) > MAX_HEAD_BYTES:
            raise FramingError("the head is too large")
        if end >= 0:
            return bytes(buffer[:end]), bytes(buffer[end + 4 :])


def _parse_head(data: bytes) -> tuple[RequestHead, bytes]:
    request_line, *lines = data.split(b"\r\n")
    if _CONTROL_RE.search(request_line):
        raise FramingError("control character in the request line")
    parts = request_line.split(b" ")
    if len(parts) != 3 or _TOKEN_RE.fullmatch(parts[0]) is None or not parts[1]:
        raise FramingError("malformed request line")
    headers = parse_header_lines(lines)
    head = RequestHead(parts[0].decode("ascii"), parts[1].decode("latin-1"), headers)
    return head, parts[2]


def _declared_length(head: RequestHead, version: bytes, max_body_bytes: int) -> int:
    """Every rule on a head whose lines could be read. Returns the length of the body."""
    if version not in (b"HTTP/1.0", b"HTTP/1.1"):
        raise FramingError("unknown version", head)
    if header_values(head.headers, "Transfer-Encoding") or header_values(head.headers, "Expect"):
        raise FramingError("a header that is never accepted", head)
    lengths = header_values(head.headers, "Content-Length")
    types = header_values(head.headers, "Content-Type")
    if len(header_values(head.headers, "Host")) != 1 or len(lengths) > 1 or len(types) > 1:
        raise FramingError("a header is missing or repeated", head)
    if types and "multipart/" in types[0].lower():
        raise FramingError("multipart body", head)
    if not lengths:
        return 0
    if _LENGTH_RE.fullmatch(lengths[0]) is None or int(lengths[0]) > max_body_bytes:
        raise FramingError("bad Content-Length", head)
    length = int(lengths[0])
    if length and head.method in ("GET", "HEAD"):
        raise FramingError("a body where none may be", head)
    return length


async def read_request(
    reader: asyncio.StreamReader,
    *,
    max_body_bytes: int,
    head_timeout_s: float = HEAD_TIMEOUT_S,
    body_timeout_s: float = BODY_TIMEOUT_S,
) -> tuple[RequestHead, BodyReader]:
    """Read and check one request head. The body is still to be read."""
    try:
        async with asyncio.timeout(head_timeout_s):
            data, rest = await _read_head(reader)
    except TimeoutError:
        raise StalledError("the head didn't arrive in time") from None
    head, version = _parse_head(data)
    length = _declared_length(head, version, max_body_bytes)
    if len(rest) > length:
        raise FramingError("bytes beyond the declared body", head)
    return head, BodyReader(reader, rest, length, body_timeout_s)
