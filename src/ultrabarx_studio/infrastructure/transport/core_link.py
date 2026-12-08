"""One encrypted connection to a Core's service: a JSON object per line, in both directions."""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import json
import ssl
from typing import Protocol

from ultrabarx_studio.domain.errors import TransportError

PORT = 7431
MAX_LINE = 1 << 20
CONNECT_TIMEOUT = 5.0


class CoreLink(Protocol):
    """Frames to and from one Core."""

    fingerprint: str
    """SHA-256 of the certificate the other end presented."""

    async def send(self, frame: dict[str, object]) -> None:
        """Write one frame; raises ``TransportError``."""
        ...

    async def receive(self) -> dict[str, object]:
        """The next frame; raises ``TransportError`` when the connection ends."""
        ...

    async def close(self) -> None:
        """Hang up. Safe to call twice."""
        ...


def parse_line(line: bytes) -> dict[str, object] | None:
    """A frame, or ``None`` for anything that is not one.

    The Core sometimes wraps a request in an envelope that has no ``act``, with the usual
    frame as a string inside; that is unwrapped here.
    """
    try:
        frame = json.loads(line)
        match frame:
            case {"data": {"payload": str(inner)}} if "act" not in frame:
                frame = json.loads(inner)
    except (ValueError, RecursionError):
        return None
    return frame if isinstance(frame, dict) else None


class TlsLink:
    """A ``CoreLink`` over TLS.

    The Core's certificate is self-signed, so it cannot be checked against an authority.
    Instead the one seen while pairing is remembered and nothing is sent to any other.
    """

    def __init__(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        """Wrap an open connection."""
        self._reader, self._writer = reader, writer
        peer = writer.get_extra_info("ssl_object").getpeercert(binary_form=True)
        self.fingerprint = hashlib.sha256(peer).hexdigest()

    @classmethod
    async def open(cls, host: str, pin: str | None = None, port: int = PORT) -> TlsLink:
        """Connect, refusing a certificate other than ``pin`` when one is given."""
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE  # replaced by the pin below
        try:
            reader, writer = await asyncio.wait_for(
                asyncio.open_connection(host, port, ssl=context, limit=MAX_LINE),
                CONNECT_TIMEOUT,
            )
        except (OSError, TimeoutError) as exc:
            raise TransportError(f"Could not reach the Core at {host}.") from exc
        link = cls(reader, writer)
        if pin and link.fingerprint != pin:
            await link.close()
            raise TransportError(
                "The Core's certificate is not the one seen while pairing. "
                "Pair again only if you expected this."
            )
        return link

    async def send(self, frame: dict[str, object]) -> None:
        """Write one frame."""
        try:
            self._writer.write(json.dumps(frame).encode() + b"\n")
            await self._writer.drain()
        except (OSError, RuntimeError) as exc:
            raise TransportError("The connection to the Core was lost.") from exc

    async def receive(self) -> dict[str, object]:
        """The next readable frame."""
        while True:
            try:
                line = await self._reader.readline()
            except (OSError, ValueError) as exc:  # ValueError: a line longer than MAX_LINE
                raise TransportError("The connection to the Core was lost.") from exc
            if not line.endswith(b"\n"):
                raise TransportError("The Core closed the connection.")
            if (frame := parse_line(line)) is not None:
                return frame

    async def close(self) -> None:
        """Hang up."""
        self._writer.close()
        with contextlib.suppress(OSError, ssl.SSLError):
            await self._writer.wait_closed()
