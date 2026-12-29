"""A strict, bounded decoder for the part of CBOR that WebAuthn uses (RFC 8949, CONTRACT.md 3.5).

Integers, byte and text strings, arrays, maps, true, false and null, each of definite length. The
input is hostile. Error texts are fixed and never repeat any of it.
"""

from __future__ import annotations

__all__ = ["MAX_CBOR_BYTES", "MAX_DEPTH", "CborError", "decode", "decode_prefix"]

MAX_CBOR_BYTES = 32 * 1024
MAX_DEPTH = 8

_SIMPLE = {20: False, 21: True, 22: None}


class CborError(ValueError):
    """The input isn't CBOR of the accepted kind."""


def decode(data: bytes) -> object:
    """The one item that `data` holds, with nothing after it."""
    value, used = decode_prefix(data)
    if used != len(data):
        raise CborError("bytes after the item")
    return value


def decode_prefix(data: bytes) -> tuple[object, int]:
    """The item that `data` begins with, and how many bytes it takes."""
    if len(data) > MAX_CBOR_BYTES:
        raise CborError("input is too large")
    decoder = _Decoder(bytes(data))
    return decoder.item(1), decoder.position


class _Decoder:
    def __init__(self, data: bytes) -> None:
        self._data = data
        self.position = 0

    def _take(self, count: int) -> bytes:
        end = self.position + count
        if end > len(self._data):
            raise CborError("input ended early")
        piece = self._data[self.position : end]
        self.position = end
        return piece

    def _argument(self, info: int) -> int:
        if info < 24:
            return info
        if info > 27:  # 28 to 30 are reserved, 31 is an indefinite length
            raise CborError("length of a kind that is not accepted")
        return int.from_bytes(self._take(1 << (info - 24)), "big")

    def item(self, depth: int) -> object:
        """`depth` counts this item: the outermost one is at 1."""
        if depth > MAX_DEPTH:
            raise CborError("nested too deeply")
        first = self._take(1)[0]
        major, info = first >> 5, first & 0x1F
        if major == 7:
            if info not in _SIMPLE:
                raise CborError("value of a kind that is not accepted")
            return _SIMPLE[info]
        if major == 6:
            raise CborError("tags are not accepted")
        argument = self._argument(info)
        if major == 0:
            return argument
        if major == 1:
            return -1 - argument
        if major == 2:
            return self._take(argument)
        if major == 3:
            try:
                return self._take(argument).decode("utf-8")
            except UnicodeDecodeError:
                raise CborError("text is not UTF-8") from None
        if major == 4:
            # No need to check the count first: each round takes a byte or raises.
            return [self.item(depth + 1) for _ in range(argument)]
        return self._map(argument, depth)

    def _map(self, count: int, depth: int) -> dict[object, object]:
        result: dict[object, object] = {}
        for _ in range(count):
            key = self.item(depth + 1)
            # Only these, as Python takes True for 1 and can't use a list as a key.
            if type(key) not in (int, str, bytes):
                raise CborError("map key of a kind that is not accepted")
            if key in result:
                raise CborError("repeated map key")
            result[key] = self.item(depth + 1)
        return result
