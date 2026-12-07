import asyncio

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import QObject

from ultrabarx_studio.app import build_studio
from ultrabarx_studio.domain.events import MetricsSampled
from ultrabarx_studio.domain.models import InstallChannel, MetricSample, ReleaseInfo
from ultrabarx_studio.plugins.builtin.system_metrics import SystemMetricsPlugin
from ultrabarx_studio.ui.qml_app import load_engine, load_translator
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


async def test_scenes_commands_and_preview_banner(qtbot, studio):
    from ultrabarx_studio.domain.scenes import Scene

    studio.scenes.add(Scene("dev", "Developer"))
    engine, vm = load_engine(studio)
    try:
        vm.refresh_plugins()
        assert [s["name"] for s in vm.scenes] == ["Base", "Developer"] and vm.scenes[0]["active"]
        assert vm.pages == ["Device", "Metrics", "Actions", "Scenes", "Plugins", "Updates"]
        kinds = {c["kind"] for c in vm.commands}
        assert {"page", "scene"} <= kinds
        assert "Scene: Developer" in [c["title"] for c in vm.commands]
        root = engine.rootObjects()[0]
        banner = root.findChild(QObject, "previewBanner")
        assert banner.property("shown") is False
        await studio.scenes.preview("dev")
        assert vm.previewing and banner.property("shown") is True
        vm.keepPreview()
        for _ in range(100):
            if not vm.previewing:
                break
            await asyncio.sleep(0.01)
        assert not vm.previewing and studio.scenes.active_id == "dev"
        vm.activateScene("")
        for _ in range(100):
            if studio.scenes.active_id is None:
                break
            await asyncio.sleep(0.01)
        assert studio.scenes.active_id is None
        assert root.findChild(QObject, "sceneSwitcher").property("count") == 2
        vm.revertPreview()
        await asyncio.sleep(0.05)
    finally:
        engine.deleteLater()


async def test_scene_switch_error_is_reported(studio, monkeypatch):
    vm = StudioViewModel(studio)

    async def boom(*_):
        raise RuntimeError("nope")

    monkeypatch.setattr(studio.scenes, "activate", boom)
    await vm.activate_scene("x")
    assert vm.status == "Could not switch scene: nope"


async def test_scenes_page_editing_and_simulator(qtbot, studio):
    from ultrabarx_studio.domain.scenes import Scene, Trigger

    studio.scenes.add(
        Scene(
            "dev", "Developer", {"face": "ring"}, triggers=(Trigger("app", "code"),), hold_minutes=5
        )
    )
    studio.scenes.add(Scene("game", "Gamer", triggers=(Trigger("app", "steam"),)))
    engine, vm = load_engine(studio)
    try:
        rows = vm.sceneDetails
        assert [r["id"] for r in rows] == ["dev", "game"]
        assert rows[0]["triggers"] == "app: code" and rows[0]["hold"] == 5
        assert {"field": "face", "overridden": True} in rows[0]["fields"]
        assert {"field": "keys", "overridden": False} in rows[0]["fields"]
        assert rows[1]["triggers"] == "app: steam"
        vm.simulate("app", "steam")
        assert "Gamer matches" in vm.simulation
        vm.moveScene("game", -1)
        assert [r["id"] for r in vm.sceneDetails] == ["game", "dev"]
        vm.duplicateScene("dev")
        vm.duplicateScene("dev")
        ids = [r["id"] for r in vm.sceneDetails]
        assert "dev-copy" in ids and "dev-copy-2" in ids
        vm.captureScene("  ")
        vm.captureScene("New scene")
        ids = [r["id"] for r in vm.sceneDetails]
        assert "new-scene" in ids and "new-scene-2" in ids
        vm.deleteScene("dev-copy")
        assert "dev-copy" not in [r["id"] for r in vm.sceneDetails]
        vm.previewScene("dev")
        for _ in range(100):
            if vm.previewing:
                break
            await asyncio.sleep(0.01)
        assert vm.previewing
        await studio.scenes.keep_preview()
        root = engine.rootObjects()[0]
        assert root.findChild(QObject, "sceneList").property("count") == len(vm.sceneDetails)
    finally:
        engine.deleteLater()


class Releases:
    def __init__(self, *versions, error=None):
        self.versions, self.error = versions, error

    async def releases(self):
        if self.error:
            raise self.error
        return [ReleaseInfo(v, notes="<b>notes</b>", url="https://x") for v in self.versions]


@pytest.mark.parametrize(
    ("channel", "hint"),
    [
        (InstallChannel.FLATPAK, "Run: flatpak update"),
        (InstallChannel.PYPI, "Run: uv tool upgrade ultrabarx-studio"),
        (InstallChannel.FROZEN_INSTALLER, "Download the new installer from the release page."),
    ],
)
async def test_updates_page_wording_per_channel(qtbot, settings, secrets, platform, channel, hint):
    studio = build_studio(
        settings=settings,
        secrets=secrets,
        platform=platform,
        plugin_classes=[],
        update_source=Releases("999.0.0"),
        channel=channel,
    )
    engine, vm = load_engine(studio)
    try:
        await vm.check_for_updates()
        root = engine.rootObjects()[0]
        assert root.findChild(QObject, "updateStatus").property("text") == "999.0.0 is available."
        assert root.findChild(QObject, "updateHint").property("text") == hint
        assert root.findChild(QObject, "releaseNotes").property("text") == "<b>notes</b>"
        vm.setAutomaticUpdates(False)
        vm.setPrereleases(True)
        assert vm.updates["automatic"] is False and vm.updates["prerelease"] is True
    finally:
        engine.deleteLater()
        await studio.stop()


@pytest.mark.parametrize(
    ("source", "channel", "status"),
    [
        (Releases(), InstallChannel.PYPI, "You are up to date."),
        (Releases(error=RuntimeError("offline")), InstallChannel.PYPI, "Could not check: offline"),
        (Releases("999.0.0"), InstallChannel.DEV, "Development checkout: update it with git."),
    ],
)
async def test_update_status_messages(settings, secrets, platform, source, channel, status):
    studio = build_studio(
        settings=settings,
        secrets=secrets,
        platform=platform,
        plugin_classes=[],
        update_source=source,
        channel=channel,
    )
    vm = StudioViewModel(studio)
    vm.checkForUpdates()
    for _ in range(100):
        if vm.updates["status"] not in ("", "Checking..."):
            break
        await asyncio.sleep(0.01)
    assert vm.updates["status"] == status
    await studio.stop()


async def test_high_contrast_persists_and_changes_the_palette(qtbot, studio):
    engine, vm = load_engine(studio)
    try:
        window = engine.rootObjects()[0]
        assert window.property("color").name() == "#0b0c0f"
        vm.setHighContrast(True)
        assert vm.highContrast and studio.settings.get("ui", "high_contrast") is True
        assert window.property("color").name() == "#000000"
        vm.setHighContrast(False)
        assert window.property("color").name() == "#0b0c0f"
    finally:
        engine.deleteLater()


def test_translator_is_optional(tmp_path):
    from PySide6.QtCore import QLocale

    assert load_translator(QLocale("de_DE"), tmp_path) is None
