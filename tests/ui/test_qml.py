import asyncio
from types import SimpleNamespace

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import Q_ARG, QMetaObject, QObject
from PySide6.QtGui import QFontDatabase
from PySide6.QtQuickControls2 import QQuickStyle

from ultrabarx_studio.app import build_studio
from ultrabarx_studio.domain.events import (
    ConnectionState,
    ConnectionStateChanged,
    MetricsSampled,
)
from ultrabarx_studio.domain.models import (
    ActionRequest,
    InputEvent,
    InputKind,
    InstallChannel,
    IntegrationStatus,
    MetricSample,
    ReleaseInfo,
    Resource,
)
from ultrabarx_studio.domain.scenes import Layer, Scene
from ultrabarx_studio.infrastructure.transport.mock import MockTransport
from ultrabarx_studio.plugins.builtin.home_assistant import HomeAssistantPlugin
from ultrabarx_studio.plugins.builtin.pc_actions import PcActionsPlugin
from ultrabarx_studio.plugins.builtin.system_metrics import SystemMetricsPlugin
from ultrabarx_studio.ui.qml_app import apply_design, load_engine, load_translator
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
    assert [(m["key"], m["value"]) for m in vm.metrics] == [("cpu.usage", "12.3%")]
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
    assert vm.status == "Could not search: nope"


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
        assert vm.pageKeys == [
            "bar",
            "scenes",
            "automate",
            "integrations",
            "library",
            "monitor",
            "device",
            "settings",
        ]
        assert len(vm.pages) == len(vm.pageKeys)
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


async def test_bindings_editor_round_trips_through_the_control_service(
    qtbot, settings, secrets, platform
):
    studio = build_studio(
        settings=settings,
        secrets=secrets,
        platform=platform,
        plugin_classes=[PcActionsPlugin, HomeAssistantPlugin],
    )
    await studio.plugins.start(studio.plugin_classes)
    engine, vm = load_engine(studio)
    try:
        assert vm.bindableControls == []
        vm.refresh_plugins()
        await vm.connect_device()
        rows = vm.bindableControls
        assert {r["control"] for r in rows} == {"key1", "key2", "key3", "knob"}
        row = next(r for r in rows if r["control"] == "key1" and r["gesture"] == "press")
        target = (row["serial"], row["control"], row["gesture"])
        event = InputEvent(row["serial"], "key1", InputKind.PRESS)

        vm.saveBinding(*target, "pc.set_volume", "percent=300")
        vm.saveBinding(*target, "pc.set_volume", "bad")
        assert vm.bindingStatus.startswith("Could not save")
        vm.saveBinding(*target, "pc.set_volume", "percent=40")
        assert vm.bindingStatus == "Saved."
        assert studio.controls.binding_for(event).params == {"percent": "40"}
        saved = next(r for r in vm.bindableControls if r["label"] == row["label"])
        assert (saved["action"], saved["params"]) == ("pc.set_volume", "percent=40")
        vm.removeBinding(*target)
        assert studio.controls.binding_for(event) is None and vm.bindingStatus == "Removed."

        await vm.test_binding("pc.set_volume", "percent=10")
        assert vm.bindingStatus == "Test ran." and ("volume", 10) in platform.calls
        vm.testBinding("pc.set_volume", "")
        for _ in range(100):
            if vm.bindingStatus.startswith("Test failed"):
                break
            await asyncio.sleep(0.01)
        assert vm.bindingStatus.startswith("Test failed")
        assert vm.bindingFailed

        studio.settings.set("plugin.home_assistant", "allowed", ["light.b", "light.a"])
        await vm.load_suggestions("home_assistant.call_service")
        assert vm.suggestions["entity_id"] == ["light.a", "light.b"]
        assert vm.suggestions["service"] == ["toggle", "turn_on", "turn_off"]
        vm.loadSuggestions("")
        await asyncio.sleep(0.05)
        assert vm.suggestions == {}
        root = engine.rootObjects()[0]
        assert root.findChild(QObject, "controlList").property("count") == len(rows)
        await vm.disconnect_device()
        assert vm.bindableControls == []
    finally:
        engine.deleteLater()
        await studio.stop()


async def test_background_updates_do_not_reset_dropdown_selections(
    qtbot, settings, secrets, platform
):
    studio = build_studio(
        settings=settings, secrets=secrets, platform=platform, plugin_classes=[PcActionsPlugin]
    )
    await studio.plugins.start(studio.plugin_classes)
    studio.scenes.add(Scene("dev", "Developer"))
    engine, vm = load_engine(studio)
    try:
        vm.refresh_plugins()
        await vm.connect_device()
        root = engine.rootObjects()[0]
        boxes = [root.findChild(QObject, n) for n in ("actionPicker", "bindingAction")]
        for box in boxes:
            box.setProperty("currentIndex", 2)
        await studio.bus.publish(MetricsSampled((MetricSample("cpu.usage", 1.0, "%"),)))
        await vm.load_suggestions("pc.set_volume")
        row = vm.bindableControls[0]
        vm.saveBinding(row["serial"], row["control"], row["gesture"], "pc.toggle_mute", "")
        await studio.scenes.activate("dev")
        assert [box.property("currentIndex") for box in boxes] == [2, 2]
    finally:
        engine.deleteLater()
        await studio.stop()


async def test_pick_control_by_pressing_it(qtbot, settings, secrets, platform):
    transport = MockTransport()
    studio = build_studio(
        settings=settings,
        secrets=secrets,
        platform=platform,
        plugin_classes=[],
        transport=transport,
    )
    engine, vm = load_engine(studio)
    try:
        await vm.connect_device()
        picked = []
        vm.captured.connect(picked.append)
        task = asyncio.create_task(vm.capture_control())
        await asyncio.sleep(0.01)
        assert vm.capturing and "Press or turn" in vm.bindingStatus
        row = vm.bindableControls[4]
        await transport.emit(InputEvent(row["serial"], row["control"], InputKind(row["gesture"])))
        await asyncio.wait_for(task, 2)
        assert picked == [4] and not vm.capturing and vm.bindingStatus == "Control selected."

        await vm.capture_control(timeout=0.01)
        assert vm.bindingStatus.startswith("Nothing was pressed")

        task = asyncio.create_task(vm.capture_control())
        await asyncio.sleep(0.01)
        await transport.emit(InputEvent("unknown", "key9", InputKind.PRESS))
        await asyncio.wait_for(task, 2)
        assert vm.bindingStatus == "That control is not in the list."

        vm.captureControl()
        await asyncio.sleep(0.01)
        replacement = asyncio.create_task(vm.capture_control())
        await asyncio.sleep(0.01)
        assert vm.capturing
        vm.cancelCapture()
        await asyncio.wait_for(replacement, 2)
        assert not vm.capturing
    finally:
        engine.deleteLater()
        await studio.stop()


class FakeHomeAssistant(HomeAssistantPlugin):
    broken = False

    def _start_stream(self, *, restart=False):
        return None

    async def test_connection(self):
        return "token expired" if self.broken else ""

    async def resources(self, query=""):
        if self.broken:
            raise RuntimeError("offline")
        return [Resource("light.desk", "Desk lamp"), Resource("light.hall", "Hall")]

    def integration_status(self):
        configured = self._configuration() is not None
        return IntegrationStatus(configured, configured and not self.broken, self.broken)


async def test_integrations_catalogue_allow_list_usage_and_reconnect(
    qtbot, settings, secrets, platform
):
    studio = build_studio(
        settings=settings,
        secrets=secrets,
        platform=platform,
        plugin_classes=[FakeHomeAssistant, PcActionsPlugin],
    )
    await studio.plugins.start(studio.plugin_classes)
    engine, vm = load_engine(studio)
    try:
        vm.refresh_plugins()
        ha, *others = vm.integrations
        assert ha["id"] == "home_assistant" and ha["state"] == "Not connected"
        assert [f["name"] for f in ha["fields"]] == ["url", "token"]
        assert others and all(
            not o["available"] and o["state"] == "Not in this build" for o in others
        )

        await vm.connect_integration("home_assistant", {"url": "nope", "token": ""})
        assert vm.integrationStatus.startswith("Could not save")
        await vm.connect_integration("home_assistant", {"url": "http://ha.local", "token": "t"})
        assert vm.integrationStatus == "Connected." and vm.integrations[0]["state"] == "Connected"

        await vm.search_resources("home_assistant", "")
        vm.allowResource("home_assistant", "light.desk", True)
        assert [r["allowed"] for r in vm.resources] == [True, False]
        assert vm.integrations[0]["allowed"] == ["light.desk"]
        vm.allowResource("home_assistant", "light.desk", False)
        assert vm.integrations[0]["allowed"] == []

        toggle = ActionRequest("home_assistant.call_service", {"entity_id": "light.desk"})
        studio.controls.bind(InputEvent("M", "key1", InputKind.PRESS), toggle)
        studio.scenes.add(Scene("eve", "Evening", enter=(toggle,)))
        row = vm.integrations[0]
        assert row["usedByScenes"] == ["Evening"] and row["usedByBindings"] == ["M/key1/press"]
        assert vm.attentionActions == [] and vm.attentionScenes == []

        FakeHomeAssistant.broken = True
        vm.refreshIntegrations()
        assert vm.integrations[0]["state"] == "Needs attention"
        assert "home_assistant.call_service" in vm.attentionActions
        assert vm.attentionScenes == ["Evening"]
        await vm.connect_integration("home_assistant", {"url": "http://ha.local", "token": "t2"})
        assert vm.integrationStatus == "Test failed: token expired"
        await vm.search_resources("home_assistant", "x")
        assert vm.integrationStatus == "Search failed: offline" and vm.resources == []
        assert vm.integrationFailed and vm.resourcesState == "error" and not vm.integrationBusy
        vm.clearIntegrationState()
        assert vm.integrationStatus == "" and vm.resourcesState == "idle"

        vm.disconnectIntegration("home_assistant")
        assert vm.integrationStatus == "Disconnected."
        assert vm.integrations[0]["configured"] is False

        vm.disconnectIntegration("pc_actions")
        vm.allowResource("missing", "x", True)
        await vm.search_resources("missing", "")
        await vm.connect_integration("missing", {})
        vm.connectIntegration("missing", {})
        vm.searchResources("missing", "")
        await asyncio.sleep(0.02)
        root = engine.rootObjects()[0]
        assert root.findChild(QObject, "integrationList").property("count") == len(vm.integrations)
    finally:
        FakeHomeAssistant.broken = False
        engine.deleteLater()
        await studio.stop()


async def test_plugin_permissions_enable_disable_and_dependents(qtbot, settings, secrets, platform):
    studio = build_studio(
        settings=settings, secrets=secrets, platform=platform, plugin_classes=[PcActionsPlugin]
    )
    await studio.plugins.start(studio.plugin_classes)
    engine, vm = load_engine(studio)
    try:
        studio.controls.bind(
            InputEvent("M", "key1", InputKind.PRESS), ActionRequest("pc.toggle_mute")
        )
        studio.scenes.add(Scene("q", "Quiet", enter=(ActionRequest("pc.toggle_mute"),)))
        vm.refresh_plugins()
        row = vm.plugins[0]
        assert row["enabled"] and row["running"] and row["usedBy"] == ["Quiet", "M/key1/press"]
        assert "Add actions you can bind to controls" in row["permissions"]
        assert any("Control this computer" in p for p in row["permissions"])
        vm.setPluginEnabled(row["id"], False)
        assert vm.plugins[0]["enabled"] is False and vm.plugins[0]["running"] is True
        vm.setPluginEnabled(row["id"], True)
        assert vm.plugins[0]["enabled"] is True
    finally:
        engine.deleteLater()
        await studio.stop()


async def test_monitor_shows_source_slot_history_and_cpu_alert(qtbot, settings, secrets, platform):
    class Source:
        id = "fake"
        value = 50.0

        async def sample(self):
            return [
                MetricSample("cpu.usage", self.value, "%"),
                MetricSample("net.speed", 20.0, " MB/s"),
            ]

    source = Source()

    class Fake(SystemMetricsPlugin):
        async def start(self, ctx):
            ctx.register_metric_source(source)

    studio = build_studio(
        settings=settings, secrets=secrets, platform=platform, plugin_classes=[Fake]
    )
    await studio.plugins.start(studio.plugin_classes)
    studio.scenes.set_base(Layer(slots=("net.speed", "cpu.usage")))
    engine, vm = load_engine(studio)
    try:
        await studio.metrics.sample_once()
        source.value = 95.0
        await studio.metrics.sample_once()
        cpu, net = vm.metrics
        assert (cpu["source"], cpu["slot"], net["slot"]) == ("System metrics", 2, 1)
        assert cpu["history"] == [0.5, 0.95] and net["history"] == [1.0, 1.0]
        assert cpu["alert"] is True and net["alert"] is False
        vm.setCpuThreshold(99)
        assert vm.metrics[0]["alert"] is False
        assert settings.get("monitor", "cpu_threshold") == 99
        vm.setCpuThreshold(500)
        assert vm.cpuThreshold == 100
        settings.set("monitor", "cpu_threshold", "junk")
        assert vm.cpuThreshold == 90
        root = engine.rootObjects()[0]
        assert root.findChild(QObject, "metricList").property("count") == 2
    finally:
        engine.deleteLater()
        await studio.stop()


async def test_design_system_loads_fonts_style_and_motion_setting(
    qtbot, settings, secrets, platform
):
    studio = build_studio(settings=settings, secrets=secrets, platform=platform, plugin_classes=[])
    engine, vm = load_engine(studio)
    try:
        assert QQuickStyle.name() == "UbxStyle"
        assert {"Inter Tight", "JetBrains Mono"} <= set(QFontDatabase.families())
        apply_design()  # a second call changes nothing
        assert vm.reduceMotion is False
        vm.setReduceMotion(True)
        assert vm.reduceMotion is True and settings.get("ui", "reduce_motion") is True
        root = engine.rootObjects()[0]
        assert root.findChild(QObject, "reduceMotion").property("checked") is True
    finally:
        engine.deleteLater()
        await studio.stop()


async def test_shell_navigates_by_key_and_rail(qtbot, studio):
    engine, vm = load_engine(studio)
    try:
        root = engine.rootObjects()[0]
        assert root.property("page") == 0
        for key in vm.pageKeys:
            rail_item = _visual_child(root.contentItem(), f"nav_{key}")
            assert rail_item is not None, key
            QMetaObject.invokeMethod(rail_item, "click")
            assert root.property("page") == vm.pageKeys.index(key)
        pill = root.findChild(QObject, "devicePill")
        QMetaObject.invokeMethod(pill, "click")
        assert root.property("page") == vm.pageKeys.index("device")
    finally:
        engine.deleteLater()


async def test_header_shows_device_undo_and_alerts(qtbot, studio):
    from ultrabarx_studio.domain.scenes import Scene

    engine, vm = load_engine(studio)
    try:
        root = engine.rootObjects()[0]
        pill = root.findChild(QObject, "devicePill")
        undo = root.findChild(QObject, "undoButton")
        assert pill.property("text") == "No device" and vm.alerts == []
        assert undo.property("enabled") is False
        vm.undoScene()  # nothing to undo is not an error
        await vm.connect_device()
        assert vm.deviceName and pill.property("text") == vm.deviceName
        studio.scenes.add(Scene("dev", "Developer"))
        vm.refresh_plugins()
        assert vm.undoDepth == 1 and undo.property("enabled") is True
        vm.undoScene()
        assert vm.undoDepth == 0 and [s["name"] for s in vm.scenes] == ["Base"]
        await studio.devices.disconnect()
        assert vm.deviceName == ""
    finally:
        engine.deleteLater()


async def test_alerts_point_at_the_page_that_fixes_them(studio, monkeypatch):
    vm = StudioViewModel(studio)
    broken = [{"id": "x", "name": "Home Assistant", "attention": True}]
    monkeypatch.setattr(StudioViewModel, "integrations", property(lambda _: broken))
    vm._plugins = [{"name": "Extra", "needsReview": True}]
    release = SimpleNamespace(version="9.9.9")
    monkeypatch.setattr(type(studio.updates), "latest", property(lambda _: release))
    assert vm.alerts == [
        {"label": "Reconnect Home Assistant", "page": "integrations"},
        {"label": "Review Extra", "page": "library"},
        {"label": "Update 9.9.9 available", "page": "settings"},
    ]


def _visual_child(item, name):
    """Find by objectName in the visual tree (Repeater delegates are not QObject children)."""
    if item.objectName() == name:
        return item
    for child in item.childItems():
        found = _visual_child(child, name)
        if found is not None:
            return found
    return None


async def test_a_dropped_link_shows_the_offline_banner(studio):
    engine, vm = load_engine(studio)
    try:
        root = engine.rootObjects()[0]  # keep the wrapper alive
        banner = root.findChild(QObject, "offlineBanner")
        assert banner.property("shown") is False
        await studio.bus.publish(ConnectionStateChanged(ConnectionState.RECONNECTING, 1))
        assert vm.reconnecting and banner.property("shown") is True
        await studio.bus.publish(ConnectionStateChanged(ConnectionState.CONNECTED))
        assert not vm.reconnecting and banner.property("shown") is False
    finally:
        engine.deleteLater()


async def test_binding_rows_say_what_runs_and_what_a_scene_replaces(settings, secrets, platform):
    studio = build_studio(
        settings=settings, secrets=secrets, platform=platform, plugin_classes=[PcActionsPlugin]
    )
    await studio.plugins.start(studio.plugin_classes)
    vm = StudioViewModel(studio)
    try:
        vm.refresh_plugins()
        await vm.connect_device()
        row = vm.bindableControls[0]
        assert (row["title"], row["replacedBy"], row["gestureText"]) == ("", "", "press")
        vm.saveBinding(row["serial"], row["control"], row["gesture"], "pc.toggle_mute", "")
        assert vm.bindableControls[0]["title"] and not vm.bindingFailed
        studio.scenes.add(
            Scene("q", "Quiet", {"keys": {row["serial"]: (ActionRequest("pc.toggle_mute"),)}})
        )
        await studio.scenes.activate("q")
        assert vm.bindableControls[0]["replacedBy"] == "Quiet"
        await vm.run_action("pc.open_url", "")
        assert vm.actionFailed
        await vm.run_action("nope", "x")
        assert vm.actionFailed
    finally:
        await studio.stop()


class SlowIntegration:
    """Answers only when told to, so the in-progress states can be observed."""

    def __init__(self):
        self.release = asyncio.Event()

    def configure_fields(self, values):
        pass

    async def test_connection(self):
        await self.release.wait()
        return ""

    async def resources(self, query):
        await self.release.wait()
        return []

    def allowed(self):
        return set()


async def test_integration_tests_and_searches_show_progress_then_a_result(studio, monkeypatch):
    slow = SlowIntegration()
    monkeypatch.setattr(studio.plugins, "integration", lambda _: slow)
    vm = StudioViewModel(studio)
    testing = asyncio.create_task(vm.connect_integration("x", {}))
    await asyncio.sleep(0.01)
    assert vm.integrationBusy and vm.integrationStatus == "Testing..."
    slow.release.set()
    await testing
    assert not vm.integrationBusy and not vm.integrationFailed
    slow.release.clear()
    searching = asyncio.create_task(vm.search_resources("x", ""))
    await asyncio.sleep(0.01)
    assert vm.integrationBusy and vm.resourcesState == "loading"
    slow.release.set()
    await searching
    assert vm.resourcesState == "empty" and not vm.integrationBusy


async def test_device_page_shows_progress_failure_and_facts(settings, secrets, platform):
    transport = MockTransport()
    studio = build_studio(
        settings=settings,
        secrets=secrets,
        platform=platform,
        plugin_classes=[],
        transport=transport,
    )
    vm = StudioViewModel(studio)
    seen = []
    vm.changed.connect(lambda: seen.append((vm.connecting, vm.status)))
    try:
        assert vm.deviceFacts == [] and not vm.connecting
        await vm.connect_device()
        assert (True, "Searching...") in seen and not vm.connecting and not vm.connectFailed
        facts = {row["label"]: row["value"] for row in vm.deviceFacts}
        assert facts["Name"] == vm.deviceName and facts["Serial"] and facts["Address"]
        await vm.disconnect_device()
        assert vm.deviceFacts == []

        async def nothing(timeout=3.0):
            return []

        studio.devices.discover = nothing
        await vm.connect_device()
        assert vm.connectFailed and vm.status == "No devices found" and not vm.connecting
    finally:
        await studio.stop()


async def test_update_check_reports_progress_and_failure(settings, secrets, platform, monkeypatch):
    studio = build_studio(settings=settings, secrets=secrets, platform=platform, plugin_classes=[])
    studio.updates.channel = InstallChannel.PYPI
    seen = []

    async def check(requested=False):
        seen.append((vm.updates["checking"], vm.updates["failed"]))
        studio.updates.last_error = "offline"

    vm = StudioViewModel(studio)
    monkeypatch.setattr(studio.updates, "check", check)
    try:
        await vm.check_for_updates()
        assert seen == [(True, False)]
        assert vm.updates["failed"] and not vm.updates["checking"]
        assert vm.updates["status"] == "Could not check: offline"
    finally:
        await studio.stop()


async def test_plugin_review_confirm_button_applies_the_choice(qtbot, settings, secrets, platform):
    studio = build_studio(
        settings=settings, secrets=secrets, platform=platform, plugin_classes=[PcActionsPlugin]
    )
    await studio.plugins.start(studio.plugin_classes)
    engine, vm = load_engine(studio)
    try:
        studio.scenes.add(Scene("q", "Quiet", enter=(ActionRequest("pc.toggle_mute"),)))
        vm.refresh_plugins()
        root = engine.rootObjects()[0]
        dialog = root.findChild(QObject, "pluginReview")
        page = dialog.parent()
        QMetaObject.invokeMethod(
            page, "ask", Q_ARG("QVariant", vm.plugins[0]), Q_ARG("QVariant", False)
        )
        assert dialog.property("visible") is True and vm.plugins[0]["enabled"] is True
        QMetaObject.invokeMethod(dialog, "accept")
        assert vm.plugins[0]["enabled"] is False
    finally:
        engine.deleteLater()
        await studio.stop()


async def test_a_sensor_reading_does_not_empty_the_action_pickers(studio, qtbot):
    studio.settings.set("ui", "onboarded", True)
    studio.action_registry.register(_Noop())
    engine, vm = load_engine(studio)
    window = engine.rootObjects()[0]
    vm.refresh_plugins()
    box = window.findChild(QObject, "actionPicker")
    box.setProperty("currentIndex", 0)
    bindings = window.findChild(QObject, "bindingAction")
    bindings.setProperty("currentIndex", 0)
    rebuilt, readings = [], []
    vm.changed.connect(lambda: rebuilt.append(1))
    vm.metricsChanged.connect(lambda: readings.append(1))
    await studio.bus.publish(MetricsSampled((MetricSample("cpu.usage", 1.0, "%"),)))
    assert (rebuilt, len(readings)) == ([], 1)
    vm.refresh_plugins()  # nothing about the actions changed
    assert box.property("currentIndex") == 0 and bindings.property("currentIndex") == 0
    engine.deleteLater()


async def test_integration_health_changes_are_still_noticed(studio, monkeypatch):
    vm = StudioViewModel(studio)
    rebuilt = []
    vm.changed.connect(lambda: rebuilt.append(1))
    monkeypatch.setattr(StudioViewModel, "integrations", property(lambda self: [{"id": "x"}]))
    for _ in range(2):
        await studio.bus.publish(MetricsSampled(()))
    assert rebuilt == [1]


class _Noop:
    id = "test.noop"
    title = "Do nothing"

    async def run(self, params):
        """Nothing."""
