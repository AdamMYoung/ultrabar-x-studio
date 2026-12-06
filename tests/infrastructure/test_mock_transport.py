import pytest

from ultrabarx_studio.domain.errors import TransportError
from ultrabarx_studio.domain.models import CoreCommand, CoreCommandKind
from ultrabarx_studio.domain.ports import DeviceDiscovery, DeviceTransport
from ultrabarx_studio.infrastructure.transport.mock import MOCK_DEVICE, MockDiscovery, MockTransport


def test_mock_satisfies_ports():
    assert isinstance(MockTransport(), DeviceTransport)
    assert isinstance(MockDiscovery(), DeviceDiscovery)


async def test_requires_connection():
    transport = MockTransport()
    with pytest.raises(TransportError):
        await transport.list_modules()
    with pytest.raises(TransportError):
        await transport.send(CoreCommand(CoreCommandKind.WAKE_SCREEN))
    await transport.connect(MOCK_DEVICE)
    assert await transport.list_modules()
    await transport.disconnect()
    assert [e async for e in transport.input_events()] == []
