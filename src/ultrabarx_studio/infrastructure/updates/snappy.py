"""Decoder for the Snappy block format, which GitHub uses for attestation bundles.

Only decompression, size-bounded, so no compiled dependency is needed for a few kilobytes.
Format: https://github.com/google/snappy/blob/main/format_description.txt
"""

from __future__ import annotations

_LITERAL, _COPY_1, _COPY_2 = 0, 1, 2


def decompress(data: bytes, limit: int) -> bytes:
    """Return the original bytes; raise ``ValueError`` if malformed or longer than ``limit``."""
    expected, position = _length(data)
    if expected > limit:
        raise ValueError("compressed data is larger than allowed")
    out = bytearray()
    try:
        while position < len(data):
            tag = data[position]
            position += 1
            kind = tag & 3
            if kind == _LITERAL:
                size = (tag >> 2) + 1
                if size > 60:
                    width = size - 60
                    size = int.from_bytes(data[position : position + width], "little") + 1
                    position += width
                chunk = data[position : position + size]
                if len(chunk) != size:
                    raise ValueError("truncated literal")
                out += chunk
                position += size
            else:
                if kind == _COPY_1:
                    size = ((tag >> 2) & 7) + 4
                    offset = ((tag >> 5) << 8) | data[position]
                    position += 1
                else:
                    size = (tag >> 2) + 1
                    width = 2 if kind == _COPY_2 else 4
                    offset = int.from_bytes(data[position : position + width], "little")
                    position += width
                if not 0 < offset <= len(out):
                    raise ValueError("copy from before the start")
                for _ in range(size):  # byte by byte: a copy may overlap what it writes
                    out.append(out[-offset])
            if len(out) > expected:
                raise ValueError("more data than announced")
    except IndexError as exc:
        raise ValueError("truncated data") from exc
    if len(out) != expected:
        raise ValueError("less data than announced")
    return bytes(out)


def _length(data: bytes) -> tuple[int, int]:
    value = 0
    for index, byte in enumerate(data[:5]):
        value |= (byte & 0x7F) << (7 * index)
        if byte < 0x80:
            return value, index + 1
    raise ValueError("missing length")
