import pytest

from contracts.transport import TransportContract
from ultrabarx_studio.infrastructure.transport.mock import MOCK_DEVICE, MockTransport


class TestMockTransport(TransportContract):
    @pytest.fixture
    def transport(self):
        return MockTransport()

    @pytest.fixture
    def device(self):
        return MOCK_DEVICE

    async def trigger_input(self, transport, event):
        await transport.emit(event)

    async def trigger_module_change(self, transport, serial):
        await transport.set_module_online(serial, False)
