from ultrabarx_studio import __version__
from ultrabarx_studio.app import build_studio
from ultrabarx_studio.infrastructure.transport.mock import MockTransport
from ultrabarx_studio.plugins.builtin.pc_actions import PcActionsPlugin
from ultrabarx_studio.plugins.builtin.system_metrics import SystemMetricsPlugin


async def test_composition_root_wires_a_working_studio(settings, secrets, platform, tmp_path):
    transport = MockTransport()
    studio = build_studio(
        transport=transport,
        settings=settings,
        secrets=secrets,
        platform=platform,
        plugin_classes=[SystemMetricsPlugin, PcActionsPlugin],
    )
    await studio.start()
    assert studio.plugins.running == ["pc_actions", "system_metrics"]
    await studio.stop()


def test_default_wiring_builds(monkeypatch, tmp_path):
    monkeypatch.setattr("ultrabarx_studio.app.config_dir", lambda: tmp_path)
    assert build_studio(plugin_classes=[]).plugin_classes == []


def test_version_is_a_string():
    assert isinstance(__version__, str)
