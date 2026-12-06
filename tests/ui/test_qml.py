import asyncio

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import QObject

from ultrabarx_studio.app import build_studio
from ultrabarx_studio.domain.events import MetricsSampled
from ultrabarx_studio.domain.models import MetricSample
from ultrabarx_studio.plugins.builtin.system_metrics import SystemMetricsPlugin
from ultrabarx_studio.ui.qml_app import load_engine
from ultrabarx_studio.ui.viewmodel import StudioViewModel


@pytest.fixture
async def studio(settings, secrets, platform):
    s = build_studio(
        settings=settings, secrets=secrets, platform=platform, plugin_classes=[SystemMetricsPlugin]
    )
    await s.plugins.start(s.plugin_classes)
    yield s
    await s.stop()


async def test_viewmodel_follows_connection_and_events(studio):
    vm = StudioViewModel(studio)
    changes = []
    vm.changed.connect(lambda: changes.append(1))
    assert not vm.connected and vm.status == "Not connected"
    await vm.connect_device()
    assert vm.connected and vm.status.startswith("Connected to")
    assert len(vm.modules) == 2 and {"name", "serial", "online"} <= set(vm.modules[0])
    await studio.bus.publish(MetricsSampled((MetricSample("cpu.usage", 12.34, "%"),)))
    assert vm.metrics == [{"key": "cpu.usage", "value": "12.3%"}]
    vm.refresh_plugins()
    assert vm.plugins[0]["name"] == "System metrics" and vm.plugins[0]["running"]
    await vm.disconnect_device()
    assert not vm.connected and vm.modules == [] and changes


async def test_viewmodel_reports_errors_and_missing_devices(studio, monkeypatch):
    vm = StudioViewModel(studio)

    async def none(timeout=3.0):
        return []

    monkeypatch.setattr(studio.devices, "discover", none)
    await vm.connect_device()
    assert vm.status == "No devices found"

    async def boom(*_):
        raise RuntimeError("nope")

    monkeypatch.setattr(studio.devices, "disconnect", boom)
    await vm.disconnect_device()
    assert vm.status == "Could not disconnect: nope"
    monkeypatch.setattr(studio.devices, "discover", boom)
    await vm.connect_device()
    assert vm.status == "Could not connect: nope"


async def test_slots_schedule_work_on_the_loop(studio):
    vm = StudioViewModel(studio)
    vm.connectDevice()
    for _ in range(100):
        if vm.connected:
            break
        await asyncio.sleep(0.01)
    assert vm.connected
    vm.disconnectDevice()
    for _ in range(100):
        if not vm.connected:
            break
        await asyncio.sleep(0.01)
    assert not vm.connected


async def test_qml_loads_and_binds_to_the_viewmodel(qtbot, studio):
    engine, vm = load_engine(studio)
    try:
        assert engine.rootObjects(), "Main.qml failed to load"
        root = engine.rootObjects()[0]
        status = root.findChild(QObject, "statusText")
        assert status.property("text") == "Not connected"
        await vm.connect_device()
        assert status.property("text").startswith("Connected to")
        modules = root.findChild(QObject, "moduleList")
        assert modules.property("count") == 2
        vm.refresh_plugins()
        assert root.findChild(QObject, "pluginList").property("count") == 1
    finally:
        engine.deleteLater()


async def test_actions_page_runs_actions_and_reports_failures(qtbot, settings, secrets, platform):
    from ultrabarx_studio.plugins.builtin.pc_actions import PcActionsPlugin

    studio = build_studio(
        settings=settings, secrets=secrets, platform=platform, plugin_classes=[PcActionsPlugin]
    )
    await studio.plugins.start(studio.plugin_classes)
    engine, vm = load_engine(studio)
    try:
        vm.refresh_plugins()
        ids = [a["id"] for a in vm.actions]
        assert "pc.set_volume" in ids and "pc.toggle_mute" in ids
        row = next(a for a in vm.actions if a["id"] == "pc.set_volume")
        assert row["params"] == "percent"
        root = engine.rootObjects()[0]
        assert root.findChild(QObject, "actionPicker").property("count") == len(ids)
        await vm.run_action("pc.set_volume", "percent=30")
        assert vm.actionResult == "Ran pc.set_volume" and platform.calls == [("volume", 30)]
        await vm.run_action("pc.set_volume", "percent=300")
        assert vm.actionResult.startswith("Failed:")
        await vm.run_action("pc.set_volume", "bad token")
        assert "key=value" in vm.actionResult
        vm.runAction("pc.toggle_mute", "")
        for _ in range(100):
            if ("mute",) in platform.calls:
                break
            await asyncio.sleep(0.01)
        assert ("mute",) in platform.calls
    finally:
        engine.deleteLater()
        await studio.stop()
