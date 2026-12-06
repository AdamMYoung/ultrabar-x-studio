"""In-memory device for development, demos and tests. Satisfies the same contract as real links."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from dataclasses import replace

from ultrabarx_studio.domain.errors import TransportError
from ultrabarx_studio.domain.models import (
    CoreCommand,
    DeviceInfo,
    InputEvent,
    Module,
    ModuleKind,
)

MOCK_DEVICE = DeviceInfo(serial="MOCK0001", address="127.0.0.1", name="Mock CoreBAR", version="0")


class MockDiscovery:
    """Always finds the mock device."""

    async def discover(self, timeout: float = 3.0) -> list[DeviceInfo]:
        """Return the single mock device."""
        return [MOCK_DEVICE]


class MockTransport:
    """A fake Core with two modules; tests push gestures with :meth:`emit`."""

    def __init__(self) -> None:
        """Create a disconnected mock."""
        self.connected = False
        self.fail_next_connects = 0
        self.sent: list[CoreCommand] = []
        self._queue: asyncio.Queue[InputEvent | None] = asyncio.Queue()
        self._changes: asyncio.Queue[Module | None] = asyncio.Queue()
        self._modules = [
            Module("MOD00001", ModuleKind.DOT_KEY),
            Module("MOD00002", ModuleKind.KNOB_KEY),
        ]

    async def connect(self, device: DeviceInfo) -> None:
        """Mark connected (fails ``fail_next_connects`` times first, for retry tests)."""
        if self.fail_next_connects > 0:
            self.fail_next_connects -= 1
            raise TransportError("Connection refused")
        self.connected = True

    async def disconnect(self) -> None:
        """Mark disconnected and end the input stream."""
        self.connected = False
        await self._queue.put(None)
        await self._changes.put(None)

    async def list_modules(self) -> list[Module]:
        """Return the fixed inventory."""
        self._require_connected()
        return list(self._modules)

    async def input_events(self) -> AsyncIterator[InputEvent]:
        """Yield emitted gestures until disconnected."""
        while True:
            event = await self._queue.get()
            if event is None:
                return
            yield event

    async def module_changes(self) -> AsyncIterator[Module]:
        """Yield modules whose state changed until disconnected."""
        while True:
            module = await self._changes.get()
            if module is None:
                return
            yield module

    async def drop(self) -> None:
        """Test helper: simulate the link dropping unexpectedly."""
        self.connected = False
        await self._queue.put(None)

    async def set_module_online(self, serial: str, online: bool) -> None:
        """Test helper: flip a module's online state and announce it."""
        self._modules = [
            replace(m, online=online) if m.serial == serial else m for m in self._modules
        ]
        await self._changes.put(next(m for m in self._modules if m.serial == serial))

    async def send(self, command: CoreCommand) -> None:
        """Record the command."""
        self._require_connected()
        self.sent.append(command)

    async def emit(self, event: InputEvent) -> None:
        """Test helper: simulate a gesture."""
        await self._queue.put(event)

    def _require_connected(self) -> None:
        if not self.connected:
            raise TransportError("Not connected")
