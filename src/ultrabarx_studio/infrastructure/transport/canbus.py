"""Decodes the Core's module bus (CAN); see ``docs/protocols.md`` for the layout.

This only reads. A message is a header frame followed by its data frames; both are protected
by a CRC-8, and anything that fails either check is dropped.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass

from ultrabarx_studio.domain.gestures import KeyState
from ultrabarx_studio.domain.models import Module, kind_for_product_id

FROM_MODULE = 0x400
"""Set in the CAN id of frames a module sends; clear in frames the Core sends to it."""
INPUT_COMMAND = 0x22
ANNOUNCE_COMMANDS = (0x09, 0x10)
"""A module joining, and a module that has just powered up."""
OFFLINE_AFTER = 15.0
"""Seconds of silence before a module counts as offline; the Core checks about every 5."""
_HEADER = 8
_CANDUMP = re.compile(r"^\s*<0x([0-9a-fA-F]{1,8})>\s+\[(\d)\]((?:\s+[0-9a-fA-F]{2})*)\s*$")


@dataclass(frozen=True, slots=True)
class Message:
    """One complete, checksum-verified bus message."""

    address: int
    """The module the message is from or for."""
    from_module: bool
    is_reply: bool
    source_device: int
    """Which part of the sender: for example a KnobKey's knob or its key."""
    command: int
    sequence: int
    data: bytes = b""


def crc8(data: bytes) -> int:
    """CRC-8 with polynomial 0x07, initial value 0, no reflection."""
    value = 0
    for byte in data:
        value ^= byte
        for _ in range(8):
            value = ((value << 1) ^ 0x07 if value & 0x80 else value << 1) & 0xFF
    return value


def parse_candump(line: str) -> tuple[int, bytes] | None:
    """``(can_id, payload)`` from one line of the Core's ``candump``, or ``None``."""
    match = _CANDUMP.match(line)
    if match is None:
        return None
    payload = bytes.fromhex("".join(match[3].split()))
    return (int(match[1], 16), payload) if len(payload) == int(match[2]) <= 8 else None


class MessageAssembler:
    """Joins frames back into messages; frames of different modules may interleave."""

    def __init__(self) -> None:
        """Start with nothing half received."""
        self._pending: dict[int, tuple[bytes, bytes]] = {}
        self.rejected = 0
        """Frames or messages dropped for a bad checksum or length."""

    def feed(self, can_id: int, payload: bytes) -> Message | None:
        """Add one frame; returns the message it completes, if any."""
        pending = self._pending.pop(can_id, None)
        if pending is not None:
            header, body = pending
            if len(body) + len(payload) <= header[5]:
                body += payload
                if len(body) < header[5]:
                    self._pending[can_id] = (header, body)
                    return None
                if crc8(body) != header[6]:
                    self.rejected += 1
                    return None
                return _message(can_id, header, body)
            self.rejected += 1  # a frame was lost: read this one as a new header
        if len(payload) != _HEADER or crc8(payload[:7]) != payload[7]:
            self.rejected += 1
            return None
        if payload[5]:
            self._pending[can_id] = (payload, b"")
            return None
        return _message(can_id, payload, b"")


def _message(can_id: int, header: bytes, data: bytes) -> Message:
    return Message(
        address=can_id & ~FROM_MODULE,
        from_module=bool(can_id & FROM_MODULE),
        is_reply=header[0] >> 4 == 0xF,
        source_device=header[2] >> 4,
        command=header[3],
        sequence=header[4],
        data=data,
    )


def _is_input(message: Message) -> bool:
    return message.from_module and message.command == INPUT_COMMAND and len(message.data) == 5


def key_report(message: Message) -> tuple[int, KeyState] | None:
    """``(key index, state)`` for a key's input message.

    A knob turn has the same command and length, so the caller must know from the module's
    kind which source device is a key and which is a knob.
    """
    if not _is_input(message) or message.data[4] not in KeyState:
        return None
    return message.data[3], KeyState(message.data[4])


def turn_delta(message: Message) -> int | None:
    """Signed amount a knob moved since its last report (positive one way, negative back)."""
    if not _is_input(message) or message.data[4] != 0:
        return None
    return int.from_bytes(message.data[2:4], "big", signed=True) or None


def announcement(message: Message) -> tuple[str, int] | None:
    """``(serial, product id)`` from a module saying who it is, else ``None``."""
    data = message.data
    if not message.from_module or message.command not in ANNOUNCE_COMMANDS or len(data) < 12:
        return None
    return data[:8].hex().upper(), int.from_bytes(data[8:12], "big")


class ModuleTracker:
    """Which modules are attached, learnt from listening to the bus.

    A module says who it is only when it joins, so what was learnt before (``known``, by
    address) can be handed back in. Such a module is listed once its address is heard again.
    """

    def __init__(self, known: Mapping[int, tuple[str, int]] | None = None) -> None:
        """Start with modules identified earlier, none of them heard from yet."""
        self._known: dict[int, tuple[str, int]] = dict(known or {})
        self._seen: dict[int, float] = {}

    @property
    def known(self) -> dict[int, tuple[str, int]]:
        """``address -> (serial, product id)`` for every module ever identified."""
        return dict(self._known)

    def observe(self, message: Message, now: float) -> None:
        """Take note of a message received at ``now`` (a monotonic time in seconds)."""
        if not message.from_module:
            return
        self._seen[message.address] = now
        found = announcement(message)
        if found is not None:
            # A module moved to a new address must not be listed twice.
            for address, (serial, _) in list(self._known.items()):
                if serial == found[0] and address != message.address:
                    del self._known[address]
            self._known[message.address] = found

    def modules(self, now: float) -> list[Module]:
        """Every identified module that has been heard from, in address order."""
        return [self._module(a, now) for a in sorted(self._known) if a in self._seen]

    def module_at(self, address: int, now: float) -> Module | None:
        """The identified module at ``address``, if any."""
        heard = address in self._known and address in self._seen
        return self._module(address, now) if heard else None

    def _module(self, address: int, now: float) -> Module:
        serial, product = self._known[address]
        return Module(
            serial,
            kind_for_product_id(product),
            online=now - self._seen[address] <= OFFLINE_AFTER,
            product_id=product,
        )
