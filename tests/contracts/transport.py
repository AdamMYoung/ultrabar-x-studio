"""Behaviour every ``DeviceTransport`` must have. Real adapters subclass ``TransportContract``.

Subclass and provide the ``transport`` and ``device`` fixtures; override ``trigger_input`` and
``trigger_module_change`` if the adapter can be driven in tests (otherwise those tests skip).
"""

from __future__ import annotations

import asyncio

import pytest

from ultrabarx_studio.domain.errors import TransportError
from ultrabarx_studio.domain.models import (
    CoreCommand,
    CoreCommandKind,
    InputEvent,
    InputKind,
)
from ultrabarx_studio.domain.ports import DeviceTransport


class TransportContract:
    """Mix into a test class; pytest collects the ``test_*`` methods."""

    serial = "MOD00001"
    """A module with a ``key1`` that the adapter under test reports."""

    async def trigger_input(self, transport: DeviceTransport, event: InputEvent) -> None:
        """Make ``transport`` emit ``event`` (adapter specific)."""
        pytest.skip("adapter cannot simulate input")

    async def trigger_module_change(self, transport: DeviceTransport, serial: str) -> None:
        """Make the module ``serial`` go offline (adapter specific)."""
        pytest.skip("adapter cannot simulate module changes")

    def test_satisfies_port(self, transport):
        assert isinstance(transport, DeviceTransport)

    async def test_operations_require_connection(self, transport):
        with pytest.raises(TransportError):
            await transport.list_modules()
        with pytest.raises(TransportError):
            await transport.send(CoreCommand(CoreCommandKind.WAKE_SCREEN))

    async def test_connect_lists_modules_and_disconnect_is_idempotent(self, transport, device):
        await transport.connect(device)
        assert await transport.list_modules()
        await transport.disconnect()
        await transport.disconnect()

    async def test_disconnect_ends_input_stream(self, transport, device):
        await transport.connect(device)
        await transport.disconnect()
        assert [e async for e in transport.input_events()] == []

    async def test_input_events_are_delivered(self, transport, device):
        await transport.connect(device)
        event = InputEvent(self.serial, "key1", InputKind.PRESS)
        stream = transport.input_events()
        await self.trigger_input(transport, event)
        assert await asyncio.wait_for(anext(stream), 1) == event
        await transport.disconnect()

    async def test_module_changes_are_delivered(self, transport, device):
        await transport.connect(device)
        stream = transport.module_changes()
        await self.trigger_module_change(transport, self.serial)
        module = await asyncio.wait_for(anext(stream), 1)
        assert module.serial == self.serial
        assert module.online is False
        await transport.disconnect()
