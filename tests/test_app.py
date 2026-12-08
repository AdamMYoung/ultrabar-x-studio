from pathlib import Path

import pytest

from ultrabarx_studio import __version__
from ultrabarx_studio.app import build_studio
from ultrabarx_studio.domain.errors import PairingRequiredError, TransportError
from ultrabarx_studio.domain.models import DeviceInfo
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


async def test_real_hardware_is_only_used_when_asked(settings, secrets, platform, monkeypatch):
    options = {"settings": settings, "secrets": secrets, "platform": platform}
    assert build_studio(**options).demo_device
    studio = build_studio(**options, real_device=True)
    assert not studio.demo_device and studio.pairing is not None
    with pytest.raises(PairingRequiredError):
        await studio.devices.connect(DeviceInfo("S", "192.168.1.20"))
    settings.set("device", "link", "adb")
    studio = build_studio(**options, real_device=True)
    assert studio.pairing is None
    monkeypatch.setattr("ultrabarx_studio.app.find_adb", lambda configured="": None)
    with pytest.raises(TransportError, match="adb was not found"):
        await studio.devices.connect(DeviceInfo("S", "192.168.1.20"))
    monkeypatch.setattr("ultrabarx_studio.app.find_adb", lambda configured="": Path("adb"))
    with pytest.raises(TransportError, match="local network"):
        await studio.devices.connect(DeviceInfo("S", "8.8.8.8"))
