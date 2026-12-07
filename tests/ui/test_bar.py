"""The Bar page: preview, inspector edits to Base or scene, and the activity log."""

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import QObject, qInstallMessageHandler
from PySide6.QtWidgets import QApplication

from ultrabarx_studio.app import build_studio
from ultrabarx_studio.domain.errors import ActionError
from ultrabarx_studio.domain.events import InputReceived, MetricsSampled, ModulesChanged
from ultrabarx_studio.domain.models import (
    ActionRequest,
    InputEvent,
    InputKind,
    MetricSample,
    Module,
    ModuleKind,
)
from ultrabarx_studio.domain.scenes import Scene
from ultrabarx_studio.ui.bar import BarViewModel
from ultrabarx_studio.ui.qml_app import load_engine

DOT, KNOB = "MOD00001", "MOD00002"


@pytest.fixture
async def studio(settings, secrets, platform):
    studio = build_studio(settings=settings, secrets=secrets, platform=platform)
    await studio.plugins.start(studio.plugin_classes)
    yield studio
    await studio.stop()


@pytest.fixture
async def bar(studio):
    model = BarViewModel(studio, lambda: None)
    await studio.devices.connect((await studio.devices.discover())[0])
    return model


async def press(studio, serial, control, kind=InputKind.PRESS):
    await studio.bus.publish(InputReceived(InputEvent(serial, control, kind)))


async def test_preview_follows_modules_and_live_metrics(studio, bar):
    assert [m["name"] for m in bar.modules] == ["DotKey", "KnobKey"]
    assert len(bar.modules[0]["keys"]) == 3 and bar.modules[1]["hasKnob"]
    assert bar.context == {"scene": "", "name": "Base"}
    bar.select("slot", "", 1)
    bar.setWidget("cpu.usage")
    await studio.bus.publish(MetricsSampled((MetricSample("cpu.usage", 41.6, "%"),)))
    assert bar.slots[1] == {"widget": "cpu.usage", "name": "CPU usage", "value": "42%"}
    assert bar.slots[0] == {"widget": "", "name": "", "value": ""}
    assert bar.inspector["choices"] == ["", "clock.time", "clock.datetime", "cpu.usage"]
    assert bar.inspector["choiceNames"] == ["Nothing", "Clock", "Clock and date", "CPU usage"]


async def test_base_press_edits_are_bindings(studio, bar):
    bar.select("key", DOT, 0)
    assert bar.inspector["title"] == "DotKey tall key" and bar.inspector["action"] == ""
    bar.setAction("pc.toggle_mute", "")
    assert bar.inspector["action"] == "pc.toggle_mute"
    assert studio.controls.binding_for(InputEvent(DOT, "key1", InputKind.PRESS)) is not None
    assert bar.modules[0]["keys"][0]
    bar.setAction("", "")
    assert studio.controls.bindings() == {}


async def test_a_scene_edit_wins_only_while_the_scene_is_active(studio, bar, monkeypatch):
    ran = []

    async def run(request):
        ran.append((request.action_id, dict(request.params)))

    bar.select("key", DOT, 1)
    bar.setAction("pc.toggle_mute", "")
    studio.scenes.add(Scene("dev", "Developer"))
    await studio.scenes.activate("dev")
    bar.refresh()
    bar.setAction("pc.open_url", "url=https://example.com")
    assert bar.inspector["overridden"] and bar.inspector["scene"] == "Developer"
    monkeypatch.setattr(studio.controls, "run", run)

    await press(studio, DOT, "key2")
    await studio.scenes.activate(None)
    await press(studio, DOT, "key2")
    assert [a for a, _ in ran] == ["pc.open_url", "pc.toggle_mute"]

    await studio.scenes.activate("dev")
    bar.resetToBase()
    assert not bar.inspector["overridden"] and bar.inspector["action"] == "pc.toggle_mute"


async def test_slots_follow_the_scene(studio, bar):
    studio.scenes.add(Scene("dev", "Developer"))
    await studio.scenes.activate("dev")
    bar.select("slot", "", 2)
    bar.setWidget("memory.usage")
    assert studio.scenes.get("dev").overrides["slots"] == ("", "", "memory.usage")
    bar.resetToBase()
    assert "slots" not in studio.scenes.get("dev").overrides


async def test_the_dial_turns_but_cannot_be_pressed(studio, bar):
    studio.scenes.add(Scene("dev", "Developer"))
    await studio.scenes.activate("dev")
    bar.select("knob", KNOB, 0)
    assert bar.inspector["title"] == "KnobKey dial" and "action" not in bar.inspector
    assert not bar.inspector["overridden"]
    bar.setAction("pc.toggle_mute", "")  # nothing to set here
    bar.resetToBase()
    assert studio.controls.bindings() == {} and studio.scenes.get("dev").overrides == {}

    assert bar.modules[1]["knob"] == "" and bar.miniature("")["modules"][1]["knob"] is False
    turn = InputEvent(KNOB, "knob", InputKind.TURN_CCW)
    studio.controls.bind(turn, ActionRequest("pc.toggle_mute"))
    assert bar.modules[1]["knob"] == "Mute / unmute"
    assert bar.miniature("")["modules"][1]["knob"] is True


async def test_bad_input_is_explained_and_nothing_changes(studio, bar):
    bar.setWidget("cpu.usage")  # nothing selected
    bar.setAction("pc.toggle_mute", "")
    bar.resetToBase()
    assert bar.inspector == {}
    bar.select("key", DOT, 0)
    bar.setWidget("cpu.usage")  # not a slot
    bar.setAction("pc.open_url", "")
    assert "url" in bar.inspector["error"]
    assert studio.controls.bindings() == {} and studio.scenes.undo_depth == 0


async def test_activity_log_reports_what_each_gesture_did(studio, bar, monkeypatch):
    bar.select("key", DOT, 0)
    bar.setAction("pc.toggle_mute", "")

    async def boom(_):
        raise RuntimeError("no mixer")

    monkeypatch.setattr(studio.controls, "run", boom)
    await press(studio, DOT, "key1")
    await press(studio, KNOB, "knob", InputKind.TURN_CW)
    newest, older = bar.activity
    assert newest["control"] == "KnobKey · knob · turn cw" and newest["result"] == "nothing bound"
    assert older["failed"] and "no mixer" in older["result"]


async def test_disconnect_clears_modules_and_key_selection(studio, bar):
    bar.select("key", DOT, 0)
    await studio.devices.disconnect()
    assert bar.modules == [] and bar.inspector == {}


async def test_modules_without_controls_and_missing_plugins(studio, bar):
    modules = (Module("V1", ModuleKind.VIVO_CUBE), Module("U1", ModuleKind.UNKNOWN))
    await studio.bus.publish(ModulesChanged(modules))
    assert [m["name"] for m in bar.modules] == ["VivoCube", "Unknown"]
    assert bar.modules[0]["keys"] == [] and bar.modules[0]["knob"] == ""
    assert bar._title(ActionRequest("gone.x")) == "gone.x"


async def test_bar_page_is_first_and_editable(qtbot, studio):
    engine, vm = load_engine(studio)
    try:
        root = engine.rootObjects()[0]
        assert vm.pageKeys[0] == "bar" and root.property("page") == 0
        await vm.connect_device()
        model = engine.rootContext().contextProperty("barModel")
        model.select("slot", "", 0)
        assert root.findChild(QObject, "inspectorTitle").property("text") == "Core slot 1"
        studio.scenes.add(Scene("dev", "Developer"))
        await vm.activate_scene("dev")
        assert root.findChild(QObject, "editingContext").property("text") == "Editing Developer"
    finally:
        engine.deleteLater()


async def test_readings_are_named_and_listed_by_name(studio, bar):
    await studio.bus.publish(
        MetricsSampled(
            (
                MetricSample("gpu0.temperature", 50, "°C"),
                MetricSample("x.fan", 900, "rpm", name="Case <b>fan</b>"),
            )
        )
    )
    bar.select("slot", "", 0)
    assert bar.inspector["choiceNames"][1] == "Case bfan/b"
    assert bar.inspector["choices"][-1] == "gpu0.temperature"  # keys are stored


async def test_a_scene_cannot_take_over_the_key_that_switches_scenes(studio, bar):
    bar.select("key", DOT, 0)
    bar.setAction("scene.next", "")
    studio.scenes.add(Scene("work", "Work"))
    await studio.scenes.activate("work")
    bar.setAction("pc.toggle_mute", "")
    assert "only give it" in bar.inspector["error"]
    assert bar.inspector["action"] == "scene.next"
    bar.setAction("scene.activate", "scene=work")
    assert bar.inspector["error"] == "" and bar.modules[0]["keys"][0] == "Switch to Work"


async def test_one_choice_makes_the_dial_a_volume_wheel(studio, bar, platform):
    bar.select("knob", KNOB, 0)
    assert bar.inspector["dial"] == "" and bar.inspector["step"] == 5
    bar.setDial("volume", 2)
    assert (bar.inspector["dial"], bar.inspector["step"]) == ("volume", 2)
    assert bar.modules[1]["knob"] == "Volume"
    for kind in (InputKind.TURN_CW, InputKind.TURN_CCW):
        await press(studio, KNOB, "knob", kind)
    assert platform.calls[-2:] == [("step", 2), ("step", -2)]
    bar.setDial("scenes", 2)
    assert bar.inspector["dial"] == "scenes" and bar.modules[1]["knob"] == "Scenes"
    studio.controls.unbind(InputEvent(KNOB, "knob", InputKind.TURN_CCW))
    bar.refresh()
    assert bar.inspector["dial"] == "custom"
    bar.setDial("nonsense", 2)
    assert bar.inspector["dial"] == "custom"
    bar.setDial("", 5)
    assert bar.inspector["dial"] == ""
    bar.select("key", DOT, 0)
    bar.setDial("volume", 5)  # not a dial
    assert studio.controls.binding_for(InputEvent(DOT, "knob", InputKind.TURN_CW)) is None


@pytest.mark.parametrize("step", ["x", "0", "101"])
async def test_a_bad_volume_step_is_refused(studio, step):
    with pytest.raises(ActionError):
        await studio.controls.run(ActionRequest("pc.volume_up", {"step": step}))


async def test_modules_can_be_arranged_and_the_order_is_kept(studio, bar, settings):
    def order():
        names = [m["serial"] for m in bar.modules]
        names.insert(bar.coreIndex, "core")
        return names

    assert order() == ["core", DOT, KNOB]
    bar.moveModule(-1)  # nothing selected
    bar.select("knob", KNOB, 0)
    assert bar.inspector["canMoveLeft"] and not bar.inspector["canMoveRight"]
    bar.moveModule(-1)
    bar.moveModule(-1)
    assert order() == [KNOB, "core", DOT]
    assert bar.miniature("")["coreIndex"] == 1 and bar.miniature("")["modules"][0]["hasKnob"]
    assert BarViewModel(studio, lambda: None).coreIndex == 0  # before any module is known
    assert settings.get("layout", "order") == [KNOB, "", DOT]
    settings.set("layout", "order", "nonsense")
    assert order() == ["core", DOT, KNOB]


async def test_using_a_module_says_which_one(studio, bar):
    used = []
    bar.touched.connect(used.append)
    await press(studio, KNOB, "key1")
    assert used == [KNOB]


async def test_the_page_draws_the_chosen_order_without_warnings(studio, qtbot):
    messages = []
    qInstallMessageHandler(lambda mode, context, message: messages.append(message))
    try:
        studio.settings.set("ui", "onboarded", True)
        engine, _vm = load_engine(studio)
        model = engine.rootContext().contextProperty("barModel")
        await studio.devices.connect((await studio.devices.discover())[0])
        model.select("knob", KNOB, 0)
        for by in (-1, -1, 1):
            model.moveModule(by)
            QApplication.processEvents()
        await press(studio, KNOB, "key1")
        QApplication.processEvents()
        engine.deleteLater()
    finally:
        qInstallMessageHandler(None)
    assert [m for m in messages if ".qml" in m] == []
