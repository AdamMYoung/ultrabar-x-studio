import pytest

from ultrabarx_studio.domain.errors import ActionError
from ultrabarx_studio.domain.ports import Integration
from ultrabarx_studio.plugins.api.testing import FakeContext
from ultrabarx_studio.plugins.builtin.home_assistant import HomeAssistantPlugin


async def test_unstarted_plugin_cannot_disconnect():
    with pytest.raises(ActionError):
        HomeAssistantPlugin().disconnect_service()


async def test_integration_surface(monkeypatch):
    plugin = HomeAssistantPlugin()
    assert isinstance(plugin, Integration)
    context = FakeContext(HomeAssistantPlugin.manifest.capabilities)
    await plugin.start(context)
    status = plugin.integration_status()
    assert not status.configured and not status.connected and not status.needs_attention
    assert "not configured" in await plugin.test_connection()
    with pytest.raises(ActionError, match="address"):
        plugin.configure_fields({"url": "ftp://x", "token": "t"})

    class Client:
        async def entities(self):
            return []

        async def aclose(self):
            return None

    monkeypatch.setattr(plugin, "_start_stream", lambda **_: None)
    plugin.configure_fields({"url": " http://ha.local ", "token": " t "})
    monkeypatch.setattr(plugin, "client", lambda: Client())
    assert await plugin.test_connection() == ""
    assert await plugin.resources() == []
    plugin.disconnect_service()
    assert plugin.integration_status().configured is False
    await plugin.stop()
