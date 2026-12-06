import httpx
import pytest

from ultrabarx_studio.application.control_service import ActionRegistry
from ultrabarx_studio.application.device_manager import DeviceManager
from ultrabarx_studio.application.metrics_service import MetricRegistry
from ultrabarx_studio.application.plugin_host import HostServices, PluginHost
from ultrabarx_studio.domain.errors import ActionError
from ultrabarx_studio.infrastructure.transport.mock import MockDiscovery, MockTransport
from ultrabarx_studio.plugins.builtin.home_assistant import HomeAssistantPlugin
from ultrabarx_studio.plugins.builtin.home_assistant.client import HomeAssistantClient
from ultrabarx_studio.plugins.builtin.pc_actions import PcActionsPlugin
from ultrabarx_studio.plugins.builtin.system_metrics import SystemMetricsPlugin, SystemMetricsSource


@pytest.fixture
async def running(bus, settings, secrets, platform):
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
    await host.start([SystemMetricsPlugin, PcActionsPlugin, HomeAssistantPlugin])
    assert host.failed == {}
    yield services
    await host.stop()


async def test_system_metrics(running):
    samples = await running.metrics.all()[0].sample()
    assert {"cpu.usage", "memory.usage", "disk.usage"} <= {s.key for s in samples}
    assert await SystemMetricsSource("/").sample()


async def test_pc_actions(running, platform):
    run = lambda aid, **p: running.actions.get(aid).run(p)  # noqa: E731
    await run("pc.open_url", url="https://example.com")
    await run("pc.launch_program", command="firefox --private")
    await run("pc.set_volume", percent="40")
    await run("pc.toggle_mute")
    assert platform.calls == [
        ("open_url", "https://example.com"),
        ("launch", "firefox", ["--private"]),
        ("volume", 40),
        ("mute",),
    ]


@pytest.mark.parametrize(
    ("aid", "params"),
    [
        ("pc.open_url", {"url": "javascript:alert(1)"}),
        ("pc.launch_program", {}),
        ("pc.set_volume", {"percent": "abc"}),
        ("pc.set_volume", {"percent": "101"}),
    ],
)
async def test_pc_actions_validate_input(running, aid, params):
    with pytest.raises(ActionError):
        await running.actions.get(aid).run(params)


async def test_home_assistant_requires_configuration(running):
    with pytest.raises(ActionError, match="not configured"):
        await running.actions.get("home_assistant.call_service").run({"entity_id": "light.a"})


async def test_home_assistant_action_calls_service_when_configured(running, settings, secrets):
    settings.set("plugin.home_assistant", "url", "http://ha.local:8123")
    secrets.set("plugin.home_assistant", "token", "tok")
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append((request.url.path, request.headers["authorization"]))
        return httpx.Response(200, json=[])

    action = running.actions.get("home_assistant.call_service")
    plugin = action._plugin
    plugin._client = HomeAssistantClient(
        "http://ha.local:8123", "tok", httpx.AsyncClient(transport=httpx.MockTransport(handler))
    )
    await action.run({"entity_id": "light.desk", "service": "toggle"})
    assert calls == [("/api/services/light/toggle", "Bearer tok")]
    assert plugin.client() is plugin._client


async def test_home_assistant_builds_client_from_settings(running, settings, secrets):
    settings.set("plugin.home_assistant", "url", "http://ha.local:8123/")
    secrets.set("plugin.home_assistant", "token", "tok")
    plugin = running.actions.get("home_assistant.call_service")._plugin
    assert plugin.client() is plugin.client()


async def test_ha_client_lists_entities_and_validates_calls():
    def handler(request):
        return httpx.Response(
            200,
            json=[
                {"entity_id": "light.a", "state": "on", "attributes": {"friendly_name": "Lamp"}},
                {"entity_id": "sensor.b", "state": "1"},
            ],
        )

    client = HomeAssistantClient(
        "http://ha", "t", httpx.AsyncClient(transport=httpx.MockTransport(handler))
    )
    entities = await client.entities()
    assert [(e.name, e.domain) for e in entities] == [("Lamp", "light"), ("sensor.b", "sensor")]
    for entity, service in [
        ("BAD", "toggle"),
        ("light.a", "Bad;"),
        ("sensor.b", "turn_on"),
        ("light.a", "open_cover"),
    ]:
        with pytest.raises(ActionError):
            await client.call_service(entity, service)
    await client.aclose()
    default = HomeAssistantClient("http://ha", "t")
    await default.aclose()


def test_home_assistant_client_before_start_raises():
    with pytest.raises(ActionError, match="not been started"):
        HomeAssistantPlugin().client()


async def test_delay_and_sequence_actions(running, platform):
    actions = {a.id: a for a in running.actions.all()}
    await actions["pc.delay"].run({"seconds": "0"})
    for bad in ("x", "-1", "61"):
        with pytest.raises(ActionError):
            await actions["pc.delay"].run({"seconds": bad})
    steps = (
        '[{"action": "pc.set_volume", "params": {"percent": "20"}},'
        ' {"action": "pc.delay", "params": {"seconds": 0}}, {"action": "pc.toggle_mute"}]'
    )
    await actions["pc.sequence"].run({"steps": steps})
    assert platform.calls == [("volume", 20), ("mute",)]
    for bad_steps in ("nope", "[]", "{}", '[{"action": "pc.sequence"}]', "[1]", "[{}]"):
        with pytest.raises(ActionError):
            await actions["pc.sequence"].run({"steps": bad_steps})
    with pytest.raises(ActionError):
        await actions["pc.sequence"].run(
            {"steps": "[" + ",".join(['{"action":"pc.delay"}'] * 21) + "]"}
        )
