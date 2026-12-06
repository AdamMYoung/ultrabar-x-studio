import asyncio

import pytest

from ultrabarx_studio.application.device_manager import DeviceManager
from ultrabarx_studio.domain.errors import TransportError
from ultrabarx_studio.domain.events import ConnectionState, ConnectionStateChanged
from ultrabarx_studio.infrastructure.transport.mock import MOCK_DEVICE, MockDiscovery, MockTransport


async def _until(predicate, timeout=2.0):
    for _ in range(int(timeout / 0.01)):
        if predicate():
            return
        await asyncio.sleep(0.01)
    raise AssertionError("condition not reached")


async def test_state_machine_connect_and_disconnect(bus):
    transport = MockTransport()
    manager = DeviceManager(MockDiscovery(), transport, bus)
    states = []
    bus.subscribe(ConnectionStateChanged, lambda e: states.append(e.state))
    await manager.connect(MOCK_DEVICE)
    assert manager.state is ConnectionState.CONNECTED
    await manager.disconnect()
    assert states == [
        ConnectionState.CONNECTING,
        ConnectionState.CONNECTED,
        ConnectionState.DISCONNECTED,
    ]


async def test_failed_connect_returns_to_disconnected(bus):
    transport = MockTransport()
    transport.fail_next_connects = 1
    manager = DeviceManager(MockDiscovery(), transport, bus)
    with pytest.raises(TransportError):
        await manager.connect(MOCK_DEVICE)
    assert manager.state is ConnectionState.DISCONNECTED


async def test_drop_triggers_backoff_reconnect_until_it_succeeds(bus):
    transport = MockTransport()
    manager = DeviceManager(MockDiscovery(), transport, bus, reconnect_delays=(0.01, 0.02))
    attempts = []
    bus.subscribe(
        ConnectionStateChanged,
        lambda e: attempts.append(e.attempt) if e.state is ConnectionState.RECONNECTING else None,
    )
    await manager.connect(MOCK_DEVICE)
    transport.fail_next_connects = 2
    await transport.drop()
    await _until(lambda: manager.state is ConnectionState.CONNECTED and attempts)
    assert attempts == [1, 2, 3]
    # a second drop is handled too
    await transport.drop()
    await _until(lambda: len(attempts) > 3 and manager.state is ConnectionState.CONNECTED)
    await manager.disconnect()
    assert manager.state is ConnectionState.DISCONNECTED


async def test_disconnect_cancels_pending_reconnect(bus):
    transport = MockTransport()
    manager = DeviceManager(MockDiscovery(), transport, bus, reconnect_delays=(10.0,))
    await manager.connect(MOCK_DEVICE)
    await transport.drop()
    await _until(lambda: manager.state is ConnectionState.RECONNECTING)
    await manager.disconnect()
    assert manager.state is ConnectionState.DISCONNECTED
