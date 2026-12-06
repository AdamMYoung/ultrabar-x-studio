import asyncio
import json

import pytest
import websockets

from ultrabarx_studio.plugins.builtin.home_assistant.stream import (
    AuthRejectedError,
    StateStream,
    ssl_context,
    websocket_url,
)


def test_websocket_url_and_tls():
    assert websocket_url("http://ha.local:8123/") == "ws://ha.local:8123/api/websocket"
    assert websocket_url("https://ha.example") == "wss://ha.example/api/websocket"
    assert ssl_context(True).check_hostname is True
    assert ssl_context(False).check_hostname is False


class FakeHa:
    """A tiny Home Assistant WebSocket server for tests."""

    def __init__(self, accepted="good", drop_first=False):
        self.accepted = accepted
        self.drop_first = drop_first
        self.connections = 0
        self.push = asyncio.Queue()
        self.server = None

    async def handler(self, ws):
        self.connections += 1
        await ws.send(json.dumps({"type": "auth_required"}))
        auth = json.loads(await ws.recv())
        if auth["access_token"] != self.accepted:
            await ws.send(json.dumps({"type": "auth_invalid"}))
            return
        await ws.send(json.dumps({"type": "auth_ok"}))
        for _ in range(2):
            message = json.loads(await ws.recv())
            if message["type"] == "get_states":
                result = [{"entity_id": "light.a", "state": "off"}]
                await ws.send(json.dumps({"id": 1, "type": "result", "result": result}))
        if self.drop_first and self.connections == 1:
            return  # close: forces a reconnect
        await ws.send(json.dumps({"id": 9, "type": "pong"}))
        closed = asyncio.ensure_future(ws.wait_closed())
        while not closed.done():
            getter = asyncio.ensure_future(self.push.get())
            await asyncio.wait({getter, closed}, return_when=asyncio.FIRST_COMPLETED)
            if getter.done():
                await ws.send(json.dumps(getter.result()))
            else:
                getter.cancel()

    async def __aenter__(self):
        self.server = await websockets.serve(self.handler, "127.0.0.1", 0)
        port = self.server.sockets[0].getsockname()[1]
        self.url = f"http://127.0.0.1:{port}"
        return self

    async def __aexit__(self, *exc):
        self.server.close()
        await self.server.wait_closed()


async def until(predicate, timeout=3.0):
    for _ in range(int(timeout / 0.01)):
        if predicate():
            return
        await asyncio.sleep(0.01)
    raise AssertionError("condition not reached")


def event(entity_id, state):
    return {
        "type": "event",
        "event": {
            "data": {"entity_id": entity_id, "new_state": {"state": state} if state else None}
        },
    }


async def test_stream_loads_states_and_follows_changes():
    seen = []
    async with FakeHa() as ha:
        stream = StateStream(ha.url, "good", lambda e, s: seen.append((e, s)), backoff=(0.01,))
        stream.start()
        stream.start()  # idempotent
        await until(lambda: stream.connected and stream.states == {"light.a": "off"})
        await ha.push.put(event("light.a", "on"))
        await ha.push.put(event("switch.b", "on"))
        await ha.push.put(event("switch.b", None))
        await ha.push.put({"type": "event", "event": {"data": {}}})
        await until(lambda: ("switch.b", "on") in seen)
        await until(lambda: "switch.b" not in stream.states)
        assert stream.states == {"light.a": "on"}
        await stream.stop()
        assert not stream.connected


async def test_async_callback_is_awaited():
    seen = []

    async def cb(entity, state):
        seen.append(entity)

    async with FakeHa() as ha:
        stream = StateStream(ha.url, "good", cb, backoff=(0.01,))
        stream.start()
        await until(lambda: stream.connected)
        await ha.push.put(event("light.a", "on"))
        await until(lambda: seen == ["light.a"])
        await stream.stop()


async def test_reconnects_after_server_drops_connection():
    async with FakeHa(drop_first=True) as ha:
        stream = StateStream(ha.url, "good", backoff=(0.01, 0.02))
        stream.start()
        await until(lambda: ha.connections >= 2 and stream.connected)
        await stream.stop()


async def test_rejected_token_stops_without_retry_storm():
    async with FakeHa(accepted="other") as ha:
        stream = StateStream(ha.url, "bad", backoff=(0.01,))
        stream.start()
        await until(lambda: "rejected" in stream.error)
        await asyncio.sleep(0.05)
        assert ha.connections == 1 and not stream.connected
        await stream.stop()


async def test_unreachable_server_retries_and_reports_error():
    stream = StateStream("http://127.0.0.1:9", "t", backoff=(0.01,))
    stream.start()
    await until(lambda: bool(stream.error))
    await stream.stop()


def test_auth_rejected_is_an_action_error():
    from ultrabarx_studio.domain.errors import ActionError

    assert issubclass(AuthRejectedError, ActionError)


async def test_bad_greeting_is_reported():
    async def handler(ws):
        await ws.send(json.dumps({"type": "hello"}))
        await asyncio.sleep(1)

    server = await websockets.serve(handler, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    stream = StateStream(f"http://127.0.0.1:{port}", "t", backoff=(0.01,))
    stream.start()
    await until(lambda: "greeting" in stream.error)
    await stream.stop()
    server.close()
    await server.wait_closed()
    with pytest.raises(AssertionError):
        await until(lambda: False, timeout=0.02)


async def test_plugin_configure_stores_secret_and_streams(bus, settings, secrets, platform):
    from ultrabarx_studio.application.control_service import ActionRegistry
    from ultrabarx_studio.application.device_manager import DeviceManager
    from ultrabarx_studio.application.metrics_service import MetricRegistry
    from ultrabarx_studio.application.plugin_host import HostServices, PluginHost
    from ultrabarx_studio.domain.errors import ActionError
    from ultrabarx_studio.infrastructure.transport.mock import MockDiscovery, MockTransport
    from ultrabarx_studio.plugins.builtin.home_assistant import HomeAssistantPlugin

    services = HostServices(
        bus,
        settings,
        secrets,
        platform,
        DeviceManager(MockDiscovery(), MockTransport(), bus),
        ActionRegistry(),
        MetricRegistry(),
    )
    host = PluginHost(services)
    await host.start([HomeAssistantPlugin])
    plugin = services.actions.get("home_assistant.call_service")._plugin
    assert plugin.status() == {"configured": False, "connected": False, "error": "", "entities": 0}
    assert plugin.states() == {}
    async with FakeHa() as ha:
        plugin.configure(ha.url, "good", verify_tls=False)
        assert secrets.get("plugin.home_assistant", "token") == "good"
        assert settings.get("plugin.home_assistant", "verify_tls") is False
        await until(lambda: plugin.status()["connected"])
        assert plugin.states() == {"light.a": "off"} and plugin.status()["entities"] == 1
        plugin.configure(ha.url, "good")  # reconfigure restarts the stream
        await until(lambda: ha.connections >= 2)
        await host.stop()
    assert plugin.status()["connected"] is False
    with pytest.raises(ActionError):
        HomeAssistantPlugin().configure("http://x", "t")
