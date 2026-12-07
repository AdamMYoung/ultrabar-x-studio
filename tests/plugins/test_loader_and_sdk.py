from ultrabarx_studio.plugins import loader
from ultrabarx_studio.plugins.api import API_VERSION, Plugin, PluginManifest
from ultrabarx_studio.plugins.api.testing import check_plugin_conformance
from ultrabarx_studio.plugins.builtin.home_assistant import HomeAssistantPlugin
from ultrabarx_studio.plugins.builtin.pc_actions import PcActionsPlugin
from ultrabarx_studio.plugins.builtin.system_metrics import SystemMetricsPlugin


def test_builtin_plugins_are_discovered_through_entry_points():
    found = {p.manifest.id for p in loader.discover_plugins()}
    assert {"system_metrics", "home_assistant", "pc_actions", "spotify"} <= found


def test_builtin_plugins_conform():
    for cls in (SystemMetricsPlugin, HomeAssistantPlugin, PcActionsPlugin):
        assert check_plugin_conformance(cls) == []


def test_conformance_reports_problems():
    class NoManifest(Plugin):
        async def start(self, ctx):
            return None

    class Bad(NoManifest):
        manifest = PluginManifest("Bad Id", " ", "", api_version=API_VERSION + 1)

    assert check_plugin_conformance(NoManifest) == ["Plugin has no `manifest` class attribute."]
    assert len(check_plugin_conformance(Bad)) == 4


async def test_plugin_stop_default_is_noop():
    class P(Plugin):
        manifest = PluginManifest("p", "P", "1")

        async def start(self, ctx):
            return None

    await P().stop()


def test_loader_skips_broken_and_non_plugin_entry_points(monkeypatch):
    class EP:
        def __init__(self, name, target):
            self.name, self._t = name, target

        def load(self):
            if isinstance(self._t, Exception):
                raise self._t
            return self._t

    monkeypatch.setattr(
        loader,
        "entry_points",
        lambda group: [
            EP("broken", ImportError("x")),
            EP("wrong", object()),
            EP("ok", SystemMetricsPlugin),
        ],
    )
    assert loader.discover_plugins() == [SystemMetricsPlugin]
