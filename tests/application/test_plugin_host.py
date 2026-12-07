import pytest

from ultrabarx_studio.application.control_service import ActionRegistry
from ultrabarx_studio.application.device_manager import DeviceManager
from ultrabarx_studio.application.metrics_service import MetricRegistry
from ultrabarx_studio.application.plugin_host import HostServices, PluginHost, _Device
from ultrabarx_studio.domain.errors import PluginError
from ultrabarx_studio.domain.models import CoreCommand, CoreCommandKind
from ultrabarx_studio.infrastructure.transport.mock import MOCK_DEVICE, MockDiscovery, MockTransport
from ultrabarx_studio.plugins.api import Capability, Plugin, PluginManifest


def manifest(pid="t", caps=(), api=1):
    return PluginManifest(pid, "T", "1.0", api_version=api, capabilities=frozenset(caps))


@pytest.fixture
def host(bus, settings, secrets, platform):
    devices = DeviceManager(MockDiscovery(), MockTransport(), bus)
    services = HostServices(
        bus, settings, secrets, platform, devices, ActionRegistry(), MetricRegistry()
    )
    return PluginHost(services), services


def plugin(m, body):
    class P(Plugin):
        manifest = m

        async def start(self, ctx):
            await body(ctx)

    return P


async def test_granted_capabilities_work(host):
    plugin_host, services = host
    seen = {}

    async def body(ctx):
        ctx.settings.set("k", 1)
        seen["k"] = ctx.settings.get("k")
        ctx.secrets.set("s", "v")
        seen["s"] = ctx.secrets.get("s")
        ctx.secrets.delete("s")
        seen["deleted"] = ctx.secrets.get("s")
        seen["platform"] = ctx.platform is not None
        assert ctx.bus is services.bus
        assert ctx.device.device is None
        await services.devices.connect(MOCK_DEVICE)
        assert len(await ctx.device.modules()) == 2
        await ctx.device.send(CoreCommand(CoreCommandKind.WAKE_SCREEN))

    caps = {
        Capability.SECRETS,
        Capability.PLATFORM,
        Capability.DEVICE_READ,
        Capability.DEVICE_CONTROL,
    }
    await plugin_host.start([plugin(manifest(caps=caps), body)])
    assert plugin_host.running == ["t"] and plugin_host.failed == {}
    assert seen == {"k": 1, "s": "v", "deleted": None, "platform": True}
    await plugin_host.stop()
    assert plugin_host.running == []
    await services.devices.disconnect()


@pytest.mark.parametrize(
    "attempt",
    [
        lambda c: c.secrets,
        lambda c: c.platform,
        lambda c: c.device.device,
        lambda c: c.register_action(object()),
        lambda c: c.register_metric_source(object()),
    ],
)
async def test_undeclared_capabilities_fail_the_plugin_not_the_host(host, attempt):
    plugin_host, _ = host

    async def body(ctx):
        attempt(ctx)

    await plugin_host.start([plugin(manifest(), body)])
    assert plugin_host.running == [] and "t" in plugin_host.failed


async def test_device_control_requires_capability(host):
    plugin_host, _ = host

    async def body(ctx):
        await ctx.device.send(CoreCommand(CoreCommandKind.WAKE_SCREEN))

    await plugin_host.start([plugin(manifest(caps={Capability.DEVICE_READ}), body)])
    assert "t" in plugin_host.failed
    no_caps = _Device(host[1].devices, frozenset(), "x")
    with pytest.raises(PluginError):
        await no_caps.modules()


async def test_incompatible_api_and_duplicate_ids_are_refused(host):
    plugin_host, _ = host

    async def noop(ctx):
        return None

    await plugin_host.start(
        [
            plugin(manifest("old", api=99), noop),
            plugin(manifest("dup"), noop),
            plugin(manifest("dup"), noop),
        ]
    )
    assert plugin_host.running == ["dup"]
    assert (
        "plugin API" in plugin_host.failed["old"]
        and plugin_host.failed["dup"] == "duplicate plugin id"
    )


async def test_registrations_reach_registries(host):
    plugin_host, services = host

    class A:
        id, title = "a.x", "A"

        async def run(self, params):
            return None

    class S:
        id = "s"

        async def sample(self):
            return []

    async def body(ctx):
        ctx.register_action(A())
        ctx.register_metric_source(S())

    await plugin_host.start([plugin(manifest(caps={Capability.ACTIONS, Capability.METRICS}), body)])
    assert [a.id for a in services.actions.all()] == ["a.x"]
    assert [s.id for s in services.metrics.all()] == ["s"]


async def test_stop_survives_failing_plugin(host):
    plugin_host, _ = host

    async def noop(ctx):
        return None

    cls = plugin(manifest(), noop)

    async def bad_stop(self):
        raise RuntimeError

    cls.stop = bad_stop
    await plugin_host.start([cls])
    await plugin_host.stop()
    assert plugin_host.running == []


async def test_statuses_report_running_failed_and_stopped(host):
    plugin_host, _ = host

    async def noop(ctx):
        return None

    async def boom(ctx):
        raise RuntimeError("nope")

    await plugin_host.start(
        [
            plugin(manifest("ok"), noop),
            plugin(manifest("bad"), boom),
            plugin(manifest("old", api=9), noop),
        ]
    )
    by_id = {s.id: s for s in plugin_host.statuses()}
    assert by_id["ok"].running
    assert by_id["bad"].detail == "nope"
    assert "plugin API" in by_id["old"].detail
    await plugin_host.stop()
    assert {s.id: s.detail for s in plugin_host.statuses()}["ok"] == "stopped"


async def test_hanging_plugin_times_out_without_blocking_others(host):
    import asyncio

    _, services = host
    fast = PluginHost(services, start_timeout=0.01)

    async def hang(ctx):
        await asyncio.sleep(5)

    async def noop(ctx):
        return None

    await fast.start([plugin(manifest("slow"), hang), plugin(manifest("ok"), noop)])
    assert fast.running == ["ok"]
    assert "timed out" in fast.failed["slow"]


async def test_disabled_plugins_are_not_started_and_flag_persists(host):
    plugin_host, _ = host
    started = []

    async def body(ctx):
        started.append(1)

    plugin_host.set_enabled("off", False)
    plugin_host.set_enabled("other", False)
    plugin_host.set_enabled("other", True)
    assert plugin_host.disabled_ids() == {"off"}
    await plugin_host.start([plugin(manifest("off"), body)])
    assert started == [] and plugin_host.failed["off"] == "disabled in settings"


@pytest.mark.parametrize(
    ("host_name", "ok"),
    [
        ("192.168.1.5", True),
        ("10.0.0.1", True),
        ("127.0.0.1", True),
        ("homeassistant.local", True),
        ("localhost", True),
        ("nas", True),
        ("[::1]", True),
        ("8.8.8.8", False),
        ("example.com", False),
    ],
)
def test_is_lan_host(host_name, ok):
    from ultrabarx_studio.application.plugin_host import is_lan_host

    assert is_lan_host(host_name) is ok


async def test_lan_client_requires_capability_and_blocks_public_hosts(host):
    plugin_host, _ = host
    seen = {}

    async def body(ctx):
        client = ctx.lan_client()
        seen["blocked"] = False
        try:
            await client.get("http://example.com/")
        except PluginError:
            seen["blocked"] = True
        await client.aclose()

    await plugin_host.start([plugin(manifest(caps={Capability.NETWORK_LAN}), body)])
    assert seen["blocked"] is True


async def test_lan_client_without_capability_fails_plugin(host):
    plugin_host, _ = host

    async def body(ctx):
        ctx.lan_client()

    await plugin_host.start([plugin(manifest(), body)])
    assert "t" in plugin_host.failed


async def test_actions_remember_their_plugin_and_status_describes_it(host):
    plugin_host, services = host

    class Act:
        id, title = "short.name", "A"

        async def run(self, params):
            return None

    async def body(ctx):
        ctx.register_action(Act())

    await plugin_host.start([plugin(manifest("long_plugin_id", {Capability.ACTIONS}), body)])
    assert services.actions.owned_by("long_plugin_id") == {"short.name"}
    assert services.actions.owned_by("short") == set()
    status = plugin_host.statuses()[0]
    assert status.capabilities == ("actions",) and status.enabled
    plugin_host.set_enabled("long_plugin_id", False)
    assert plugin_host.statuses()[0].enabled is False


async def test_metric_history_is_bounded_and_remembers_origin(host, bus):
    from ultrabarx_studio.application.metrics_service import HISTORY, MetricsService
    from ultrabarx_studio.domain.models import MetricSample

    plugin_host, services = host

    class Source:
        id = "s"

        async def sample(self):
            return [MetricSample("x", 1.0, "%")]

    async def body(ctx):
        ctx.register_metric_source(Source())

    await plugin_host.start([plugin(manifest("p", {Capability.METRICS}), body)])
    metrics = MetricsService(services.metrics, bus)
    for _ in range(HISTORY + 5):
        await metrics.sample_once()
    assert len(metrics.history("x")) == HISTORY and metrics.origin("x") == "p"
    assert metrics.history("none") == [] and metrics.origin("none") == ""


async def test_unreviewed_plugins_wait_until_accepted(host):
    services = host[1]
    started = []

    async def body(ctx):
        started.append(1)

    third = plugin(manifest("third", {Capability.ACTIONS}), body)

    def fresh():
        return PluginHost(services, needs_review=lambda _: True)

    first = fresh()
    await first.start([third])
    status = first.statuses()[0]
    assert not started and not first.running
    assert status.needs_review and not status.enabled and "review" in status.detail
    first.set_enabled("third", True)
    status = first.statuses()[0]
    assert not status.needs_review and status.enabled and "next time" in status.detail

    second = fresh()
    await second.start([third])
    assert started == [1] and second.running == ["third"]

    # More permissions than were accepted, or a different class using the same id: ask again.
    greedy = plugin(manifest("third", {Capability.ACTIONS, Capability.SECRETS}), body)
    greedy.__qualname__ = third.__qualname__
    impostor = plugin(manifest("third", {Capability.ACTIONS}), body)
    impostor.__qualname__ = "Other"
    for cls in (greedy, impostor):
        again = fresh()
        await again.start([cls])
        assert not again.running and again.statuses()[0].needs_review
    services.settings.set("plugins", "approved", "junk")
    broken = fresh()
    await broken.start([third])
    assert not broken.running
