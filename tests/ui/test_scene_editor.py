import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import QObject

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


async def test_templates_names_and_thumbnails(loaded):
    studio, editor, engine = loaded
    assert editor.scene == {} and editor.templates == ["blank", "focus", "monitoring"]
    editor.create("monitoring", "My Scene")
    editor.create("monitoring", "My Scene")
    editor.create("unknown", " ")
    assert [s.id for s in studio.scenes.scenes] == ["my-scene", "my-scene-2", "new-scene"]
    assert editor.scene["id"] == "new-scene"
    assert editor.thumbnail("my-scene")["slots"] == ["cpu.usage", "memory.usage"]
    assert editor.thumbnail("missing")["slots"] == ["cpu.usage"]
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
    }
    editor.override("face")
    editor.setValue("face", "ring")
    assert studio.scenes.get("dev").overrides == {"face": "ring"}
    editor.setValue("face", "  ")
    assert "cannot be empty" in editor.error
    editor.setValue("slots", "a, b ,")
    assert field(editor, "slots")["value"] == "a, b"
    editor.setValue("knob_press", "pc.set_volume percent=20")
    assert field(editor, "knob_press")["value"] == "pc.set_volume percent=20"
    editor.setValue("knob_press", "nope.action")
    assert "Unknown action" in editor.error
    editor.setValue("knob_press", "")
    assert studio.scenes.get("dev").overrides["knob_press"] is None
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
