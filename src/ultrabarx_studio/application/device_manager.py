"""Connects to a Core and keeps the module inventory and input stream flowing."""

from __future__ import annotations

import asyncio
import contextlib

from ultrabarx_studio.domain.events import (
    DeviceConnected,
    DeviceDisconnected,
    InputReceived,
    ModulesChanged,
)
from ultrabarx_studio.domain.models import CoreCommand, DeviceInfo, Module
from ultrabarx_studio.domain.ports import DeviceDiscovery, DeviceTransport, EventBus


class DeviceManager:
    """Owns the lifecycle of the single active device connection."""

    def __init__(
        self, discovery: DeviceDiscovery, transport: DeviceTransport, bus: EventBus
    ) -> None:
        """Wire the manager to its ports."""
        self._discovery = discovery
        self._transport = transport
        self._bus = bus
        self._device: DeviceInfo | None = None
        self._pump: asyncio.Task[None] | None = None
        self._watch: asyncio.Task[None] | None = None

    @property
    def device(self) -> DeviceInfo | None:
        """The connected device, if any."""
        return self._device

    async def discover(self, timeout: float = 3.0) -> list[DeviceInfo]:
        """Find Cores on the network."""
        return await self._discovery.discover(timeout)

    async def connect(self, device: DeviceInfo) -> list[Module]:
        """Connect, publish the inventory and start relaying input events."""
        await self.disconnect()
        await self._transport.connect(device)
        self._device = device
        modules = await self._transport.list_modules()
        await self._bus.publish(DeviceConnected(device))
        await self._bus.publish(ModulesChanged(tuple(modules)))
        self._pump = asyncio.create_task(self._relay_input())
        self._watch = asyncio.create_task(self._relay_module_changes())
        return modules

    async def refresh_modules(self) -> list[Module]:
        """Re-read the inventory and publish it."""
        modules = await self._transport.list_modules()
        await self._bus.publish(ModulesChanged(tuple(modules)))
        return modules

    async def send(self, command: CoreCommand) -> None:
        """Send a command to the connected Core."""
        await self._transport.send(command)

    async def disconnect(self) -> None:
        """Close the connection if open."""
        for attr in ("_pump", "_watch"):
            task = getattr(self, attr)
            if task is not None:
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await task
                setattr(self, attr, None)
        if self._device is not None:
            serial = self._device.serial
            self._device = None
            await self._transport.disconnect()
            await self._bus.publish(DeviceDisconnected(serial))

    async def _relay_input(self) -> None:
        async for event in self._transport.input_events():
            await self._bus.publish(InputReceived(event))

    async def _relay_module_changes(self) -> None:
        async for _ in self._transport.module_changes():
            await self.refresh_modules()
