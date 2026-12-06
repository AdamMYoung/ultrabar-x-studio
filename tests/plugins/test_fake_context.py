import pytest

from ultrabarx_studio.domain.errors import PluginError
from ultrabarx_studio.domain.events import DeviceDisconnected, DomainEvent
from ultrabarx_studio.plugins.api import Capability, Plugin, PluginManifest
from ultrabarx_studio.plugins.api.testing import FakeContext, run_plugin


class Act:
    id, title = "x.a", "A"

    async def run(self, params):
        return None


class Src:
    id = "s"

    async def sample(self):
        return []


class Good(Plugin):
    manifest = PluginManifest(
        "good", "Good", "1", capabilities=frozenset({Capability.ACTIONS, Capability.METRICS})
    )

    async def start(self, ctx):
        ctx.register_action(Act())
        ctx.register_metric_source(Src())
        ctx.settings.set("k", 1)


class Greedy(Plugin):
    manifest = PluginManifest("greedy", "Greedy", "1")

    async def start(self, ctx):
        ctx.register_action(Act())


async def test_run_plugin_records_registrations():
    ctx = await run_plugin(Good)
    assert len(ctx.actions) == 1 and len(ctx.metric_sources) == 1
    assert ctx.settings.get("k") == 1


async def test_undeclared_capability_raises():
    with pytest.raises(PluginError):
        await run_plugin(Greedy)


async def test_secrets_gated_and_bus_works():
    with pytest.raises(PluginError):
        FakeContext().secrets  # noqa: B018
    ctx = FakeContext({Capability.SECRETS})
    ctx.secrets.set("t", "v")
    ctx.secrets.delete("t")
    assert ctx.secrets.get("t") is None
    seen = []

    async def handler(event):
        seen.append(event)

    off = ctx.bus.subscribe(DomainEvent, handler)
    await ctx.bus.publish(DeviceDisconnected("A"))
    off()
    off()
    await ctx.bus.publish(DeviceDisconnected("B"))
    assert len(seen) == 1 and len(ctx.bus.published) == 2
