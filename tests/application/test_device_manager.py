import asyncio

import pytest

from ultrabarx_studio.application.device_manager import DeviceManager
from ultrabarx_studio.domain.events import (
    DeviceConnected,
    DeviceDisconnected,
    InputReceived,
    ModulesChanged,
)
from ultrabarx_studio.domain.models import CoreCommand, CoreCommandKind, InputEvent, InputKind
from ultrabarx_studio.infrastructure.transport.mock import MOCK_DEVICE, MockDiscovery, MockTransport


@pytest.fixture
def transport() -> MockTransport:
    return MockTransport()


@pytest.fixture
def manager(bus, transport) -> DeviceManager:
    return DeviceManager(MockDiscovery(), transport, bus)


async def test_connect_publishes_inventory_and_relays_input(manager, transport, bus):
    events = []
    for kind in (DeviceConnected, ModulesChanged, InputReceived, DeviceDisconnected):
        bus.subscribe(kind, events.append)
    assert await manager.discover() == [MOCK_DEVICE]

    modules = await manager.connect(MOCK_DEVICE)
    assert len(modules) == 2 and manager.device == MOCK_DEVICE
    gesture = InputEvent("MOD00001", "button", InputKind.PRESS)
    await transport.emit(gesture)
    await asyncio.sleep(0)
    await asyncio.sleep(0)
    assert InputReceived(gesture) in events

    await manager.disconnect()
    assert manager.device is None
    assert any(isinstance(e, DeviceDisconnected) for e in events)
    await manager.disconnect()  # idempotent


async def test_reconnect_disconnects_first(manager, transport):
    await manager.connect(MOCK_DEVICE)
    await manager.connect(MOCK_DEVICE)
    assert transport.connected


async def test_refresh_and_send(manager, transport):
    await manager.connect(MOCK_DEVICE)
    assert len(await manager.refresh_modules()) == 2
    command = CoreCommand(CoreCommandKind.WAKE_SCREEN)
    await manager.send(command)
    assert transport.sent == [command]
    await manager.disconnect()


async def test_module_going_offline_republishes_inventory(manager, transport, bus):
    seen: list[ModulesChanged] = []
    await manager.connect(MOCK_DEVICE)
    bus.subscribe(ModulesChanged, seen.append)
    await transport.set_module_online("MOD00001", False)
    for _ in range(50):
        if seen:
            break
        await asyncio.sleep(0.01)
    await manager.disconnect()
    assert seen
    assert next(m for m in seen[0].modules if m.serial == "MOD00001").online is False
