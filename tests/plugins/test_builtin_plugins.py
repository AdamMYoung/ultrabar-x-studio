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
    running.actions.get("home_assistant.call_service")._plugin.set_allowed(["light.a"])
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
    plugin.set_allowed(["light.desk"])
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


def _ha(running, handler):
    plugin = running.actions.get("home_assistant.call_service")._plugin
    plugin._client = HomeAssistantClient(
        "http://ha", "t", httpx.AsyncClient(transport=httpx.MockTransport(handler))
    )
    return plugin


async def test_non_allowed_entities_are_rejected_before_any_request(running):
    requests = []
    plugin = _ha(running, lambda r: requests.append(r) or httpx.Response(200, json=[]))
    for action, params in [
        ("home_assistant.call_service", {"entity_id": "light.a"}),
        ("home_assistant.set_level", {"entity_id": "light.a", "percent": "5"}),
        ("home_assistant.call_service", {}),
    ]:
        with pytest.raises(ActionError, match="allowed"):
            await running.actions.get(action).run(params)
    assert requests == []
    plugin.set_allowed({"light.a"})
    assert plugin.allowed() == {"light.a"}
    plugin._ctx.settings.set("allowed", "garbage")
    assert plugin.allowed() == set()


async def test_search_entities_filters_by_id_or_name(running):
    rows = [
        {"entity_id": "light.desk", "state": "on", "attributes": {"friendly_name": "Desk Lamp"}},
        {"entity_id": "switch.fan", "state": "off", "attributes": {}},
    ]
    plugin = _ha(running, lambda r: httpx.Response(200, json=rows))
    assert len(await plugin.search_entities()) == 2
    assert [e.entity_id for e in await plugin.search_entities("lamp")] == ["light.desk"]
    assert [e.entity_id for e in await plugin.search_entities("FAN")] == ["switch.fan"]


async def test_set_level_is_capability_aware(running):
    posts = []
    states = {
        "light.dim": {
            "entity_id": "light.dim",
            "state": "on",
            "attributes": {"supported_color_modes": ["brightness"]},
        },
        "light.plain": {
            "entity_id": "light.plain",
            "state": "on",
            "attributes": {"supported_color_modes": ["onoff"]},
        },
        "cover.pos": {
            "entity_id": "cover.pos",
            "state": "open",
            "attributes": {"supported_features": 15},
        },
        "cover.basic": {
            "entity_id": "cover.basic",
            "state": "open",
            "attributes": {"supported_features": 3},
        },
        "sensor.x": {"entity_id": "sensor.x", "state": "1", "attributes": {}},
    }

    def handler(request):
        if request.method == "POST":
            posts.append((request.url.path, request.content.decode()))
            return httpx.Response(200, json=[])
        return httpx.Response(200, json=states[request.url.path.rsplit("/", 1)[1]])

    plugin = _ha(running, handler)
    plugin.set_allowed(list(states))
    run = lambda e, p: running.actions.get("home_assistant.set_level").run(  # noqa: E731
        {"entity_id": e, "percent": p}
    )
    await run("light.dim", "40")
    await run("cover.pos", "70")
    assert posts[0][0] == "/api/services/light/turn_on" and '"brightness_pct":40' in posts[0][
        1
    ].replace(" ", "")
    assert posts[1][0] == "/api/services/cover/set_cover_position" and '"position":70' in posts[1][
        1
    ].replace(" ", "")
    for entity, level in [
        ("light.plain", "5"),
        ("cover.basic", "5"),
        ("sensor.x", "5"),
        ("light.dim", "x"),
        ("light.dim", "101"),
    ]:
        with pytest.raises(ActionError):
            await run(entity, level)
    with pytest.raises(ActionError):
        await plugin.client().entity("BAD")


async def test_knob_turn_adjusts_brightness_end_to_end(running, bus, settings):
    from ultrabarx_studio.application.control_service import ControlService
    from ultrabarx_studio.domain.events import InputReceived
    from ultrabarx_studio.domain.models import ActionRequest, InputEvent, InputKind

    posts = []
    state = {
        "entity_id": "light.desk",
        "state": "on",
        "attributes": {"supported_color_modes": ["brightness"], "brightness": 128},
    }

    def handler(request):
        if request.method == "POST":
            posts.append(request.content.decode().replace(" ", ""))
            return httpx.Response(200, json=[])
        return httpx.Response(200, json=state)

    plugin = _ha(running, handler)
    plugin.set_allowed(["light.desk"])
    controls = ControlService(running.actions, settings, bus)
    up = InputEvent("KNOB1", "knob", InputKind.TURN_CW)
    down = InputEvent("KNOB1", "knob", InputKind.TURN_CCW)
    controls.bind(
        up, ActionRequest("home_assistant.adjust_level", {"entity_id": "light.desk", "step": "10"})
    )
    controls.bind(
        down,
        ActionRequest("home_assistant.adjust_level", {"entity_id": "light.desk", "step": "-10"}),
    )
    await bus.publish(InputReceived(up))
    await bus.publish(InputReceived(down))
    assert '"brightness_pct":60' in posts[0] and '"brightness_pct":40' in posts[1]

    state["attributes"] = {"current_position": 95, "supported_features": 15}
    state["entity_id"] = "cover.blind"
    plugin.set_allowed(["cover.blind", "sensor.x"])
    await running.actions.get("home_assistant.adjust_level").run(
        {"entity_id": "cover.blind", "step": "50"}
    )
    assert '"position":100' in posts[2]
    for entity, step in [("sensor.x", "5"), ("cover.blind", "x"), ("cover.blind", "500")]:
        with pytest.raises(ActionError):
            await running.actions.get("home_assistant.adjust_level").run(
                {"entity_id": entity, "step": step}
            )
