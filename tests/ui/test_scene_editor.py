import asyncio

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import QMetaObject, QObject

from ultrabarx_studio.app import build_studio
from ultrabarx_studio.domain.models import ActionRequest
from ultrabarx_studio.domain.scenes import Layer, Trigger
from ultrabarx_studio.plugins.builtin.pc_actions import PcActionsPlugin
from ultrabarx_studio.ui.qml_app import load_engine


@pytest.fixture
async def loaded(qtbot, settings, secrets, platform):
    studio = build_studio(
        settings=settings, secrets=secrets, platform=platform, plugin_classes=[PcActionsPlugin]
    )
    await studio.plugins.start(studio.plugin_classes)
    studio.scenes.set_base(Layer(slots=("cpu.usage",), face="clock"))
    engine, vm = load_engine(studio)
    vm.refresh_plugins()
    editor = engine.rootContext().contextProperty("sceneEditor")
    yield studio, editor, engine
    engine.deleteLater()
    await studio.stop()


def field(editor, name):
    return next(f for f in editor.scene["fields"] if f["field"] == name)


async def test_templates_names_and_miniatures(loaded):
    studio, editor, engine = loaded
    assert editor.scene == {} and editor.templates == ["blank", "focus", "monitoring"]
    editor.create("monitoring", "My Scene")
    editor.create("monitoring", "My Scene")
    editor.create("unknown", " ")
    assert [s.id for s in studio.scenes.scenes] == ["my-scene", "my-scene-2", "new-scene"]
    assert editor.scene["id"] == "new-scene"
    bar = engine.rootContext().contextProperty("barModel")
    assert bar.miniature("my-scene") == {"coreIndex": 0, "slots": [True, True, True], "modules": []}
    assert bar.miniature("")["slots"] == [True, False, False]
    root = engine.rootObjects()[0]
    assert root.findChild(QObject, "templateBox").property("count") == 3


async def test_override_edit_and_reset_follow_the_base(loaded):
    studio, editor, _ = loaded
    editor.create("blank", "Dev")
    assert field(editor, "face") == {
        "field": "face",
        "overridden": False,
        "value": "clock",
        "editable": True,
        "hint": "",
    }
    editor.override("face")
    editor.setValue("face", "ring")
    assert studio.scenes.get("dev").overrides == {"face": "ring"}
    editor.setValue("face", "  ")
    assert "cannot be empty" in editor.error
    editor.setValue("slots", "a, b ,")
    assert field(editor, "slots")["value"] == "a, b"
    editor.setValue("keys", "x")
    assert "cannot be typed" in editor.error
    assert field(editor, "keys")["value"] == "0" and field(editor, "keys")["editable"] is False
    editor.reset("face")
    assert not field(editor, "face")["overridden"] and editor.error == ""


async def test_name_hold_triggers_and_enter_actions(loaded):
    studio, editor, _ = loaded
    editor.rename("ignored without a selection")
    editor.create("blank", "Dev")
    editor.rename("Coding")
    editor.rename("")
    assert editor.error == "A scene needs a name."
    editor.setHold(-3)
    editor.setHold(15)
    editor.addTrigger("app", " code ")
    editor.addTrigger("time", "25:00")
    assert "07:30" in editor.error
    editor.addTrigger("app", "")
    assert "needs a value" in editor.error
    editor.addTrigger("weather", "rain")
    assert "Unknown trigger kind" in editor.error
    editor.addTrigger("time", "7:30")
    editor.setTriggerEnabled(0, False)
    scene = studio.scenes.get("dev")
    assert (scene.name, scene.hold_minutes) == ("Coding", 15)
    assert scene.triggers == (Trigger("app", "code", False), Trigger("time", "7:30"))
    editor.removeTrigger(0)
    assert [t["kind"] for t in editor.scene["triggers"]] == ["time"]

    editor.addEnterAction("pc.set_volume", "")
    assert "Missing parameter" in editor.error and studio.scenes.get("dev").enter == ()
    editor.addEnterAction("pc.set_volume", "percent=20")
    editor.addEnterAction("pc.toggle_mute", "")
    assert studio.scenes.get("dev").enter[-1] == ActionRequest("pc.toggle_mute")
    count = len(studio.scenes.get("dev").enter)
    editor.removeEnterAction(count - 1)
    assert len(studio.scenes.get("dev").enter) == count - 1
    assert studio.scenes.undo() and len(studio.scenes.get("dev").enter) == count


async def test_unrelated_updates_do_not_wipe_what_is_being_typed(loaded):
    studio, editor, engine = loaded
    editor.create("blank", "Dev")
    root = engine.rootObjects()[0]
    viewmodel = engine.rootContext().contextProperty("studio")
    name = root.findChild(QObject, "sceneName")
    assert name.property("text") == "Dev"
    name.setProperty("text", "half typ")
    viewmodel.changed.emit()  # e.g. a metrics sample arriving
    assert name.property("text") == "half typ"
    studio.scenes.update(studio.scenes.get("dev").renamed("Renamed elsewhere"))
    viewmodel.changed.emit()
    assert name.property("text") == "Renamed elsewhere"


async def test_scene_list_selects_creates_and_opens_the_bar(loaded):
    studio, editor, engine = loaded
    root = engine.rootObjects()[0]
    vm = engine.rootContext().contextProperty("studio")
    new_id = vm.captureScene("Focus")
    copy_id = vm.duplicateScene(new_id)
    assert (new_id, copy_id) == ("focus", "focus-copy")
    editor.select(copy_id)
    await studio.devices.connect((await studio.devices.discover())[0])
    bar = engine.rootContext().contextProperty("barModel")
    assert [m["hasKnob"] for m in bar.miniature(copy_id)["modules"]] == [False, True]

    QMetaObject.invokeMethod(root.findChild(QObject, "editOnBar"), "click")
    for _ in range(100):
        if studio.scenes.active_id == copy_id:
            break
        await asyncio.sleep(0.01)
    assert studio.scenes.active_id == copy_id and root.property("page") == 0
    assert root.findChild(QObject, "activateScene").property("enabled") is False

    QMetaObject.invokeMethod(root.findChild(QObject, "deleteScene"), "click")
    assert editor.scene == {} and [s.id for s in studio.scenes.scenes] == [new_id]


async def test_typed_slots_keep_their_positions(loaded):
    studio, editor, _ = loaded
    editor.create("blank", "Gaps")
    editor.override("slots")
    editor.setValue("slots", ", memory.usage, ,")
    assert studio.scenes.get("gaps").overrides["slots"] == ("", "memory.usage")
    assert field(editor, "slots")["value"] == ", memory.usage"


async def test_slot_keys_are_explained_in_words(loaded):
    _, editor, _ = loaded
    editor.create("blank", "Desk")
    editor.override("slots")
    editor.setValue("slots", "cpu.usage, , fan.case_front")
    field = next(f for f in editor.scene["fields"] if f["field"] == "slots")
    assert field["value"] == "cpu.usage, , fan.case_front"
    assert field["hint"] == "CPU usage · — · Fan case front"
