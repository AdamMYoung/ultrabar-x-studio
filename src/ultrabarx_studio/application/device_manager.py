"""Connects to a Core and keeps the module inventory and input stream flowing."""

from __future__ import annotations

import asyncio
import contextlib

from ultrabarx_studio.domain.errors import TransportError
from ultrabarx_studio.domain.events import (
    ConnectionState,
    ConnectionStateChanged,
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
        self,
        discovery: DeviceDiscovery,
        transport: DeviceTransport,
        bus: EventBus,
        *,
        reconnect_delays: tuple[float, ...] = (1.0, 2.0, 5.0, 10.0, 30.0),
    ) -> None:
        """Wire the manager to its ports.

        ``reconnect_delays`` is the backoff schedule; the last value repeats until it succeeds.
        """
        self._delays = reconnect_delays
        self._state = ConnectionState.DISCONNECTED
        self._retry: asyncio.Task[None] | None = None
        self._discovery = discovery
        self._transport = transport
        self._bus = bus
        self._device: DeviceInfo | None = None
        self._pump: asyncio.Task[None] | None = None
        self._watch: asyncio.Task[None] | None = None

    @property
    def state(self) -> ConnectionState:
        """Current connection state."""
        return self._state

    async def _set_state(self, state: ConnectionState, attempt: int = 0) -> None:
        self._state = state
        await self._bus.publish(ConnectionStateChanged(state, attempt))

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
        await self._set_state(ConnectionState.CONNECTING)
        try:
            return await self._establish(device)
        except Exception:
            await self._set_state(ConnectionState.DISCONNECTED)
            raise

    async def _establish(self, device: DeviceInfo) -> list[Module]:
        await self._transport.connect(device)
        self._device = device
        modules = await self._transport.list_modules()
        await self._set_state(ConnectionState.CONNECTED)
        await self._bus.publish(DeviceConnected(device))
        await self._bus.publish(ModulesChanged(tuple(modules)))
        self._pump = asyncio.create_task(self._relay_input(device))
        self._watch = asyncio.create_task(self._relay_module_changes())
        return modules

    async def _reconnect(self, device: DeviceInfo) -> None:
        """Retry with backoff after an unexpected drop."""
        attempt = 0
        while True:
            delay = self._delays[min(attempt, len(self._delays) - 1)]
            attempt += 1
            await self._set_state(ConnectionState.RECONNECTING, attempt)
            await asyncio.sleep(delay)
            try:
                await self._cancel_tasks(skip_current=True)
                await self._establish(device)
                self._retry = None
                return
            except (TransportError, OSError):
                continue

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
        if self._retry is not None and self._retry is not asyncio.current_task():
            self._retry.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._retry
        self._retry = None
        await self._cancel_tasks()
        if self._device is not None:
            serial = self._device.serial
            self._device = None
            await self._transport.disconnect()
            await self._bus.publish(DeviceDisconnected(serial))
            await self._set_state(ConnectionState.DISCONNECTED)

    async def _cancel_tasks(self, *, skip_current: bool = False) -> None:
        for attr in ("_pump", "_watch"):
            task = getattr(self, attr)
            if task is not None and not (skip_current and task is asyncio.current_task()):
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await task
            setattr(self, attr, None)

    def _on_stream_ended(self, device: DeviceInfo) -> None:
        """The input stream ended while still connected: the link dropped."""
        self._retry = asyncio.create_task(self._reconnect(device))

    async def _relay_input(self, device: DeviceInfo) -> None:
        async for event in self._transport.input_events():
            await self._bus.publish(InputReceived(event))
        self._on_stream_ended(device)

    async def _relay_module_changes(self) -> None:
        async for _ in self._transport.module_changes():
            await self.refresh_modules()
