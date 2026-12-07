import pytest

from ultrabarx_studio.domain.models import ActionRequest
from ultrabarx_studio.domain.scenes import LAYER_FIELDS, Layer, Scene, capture, resolve

LAMP = ActionRequest("ha.toggle", {"entity_id": "light.a"})
BASE = Layer(
    slots=("flip", "metrics", "lights"),
    face="clock",
    keys={"DOT1": (LAMP, None, None)},
    knob_target="volume",
)


def test_scene_without_overrides_equals_base():
    assert resolve(BASE, Scene("s", "Empty")) == BASE
    assert resolve(BASE, None) is BASE


def test_overrides_replace_only_their_fields():
    scene = Scene("s", "Dev").with_override("face", "ring").with_override("slots", ("metrics",))
    layer = resolve(BASE, scene)
    assert layer.face == "ring" and layer.slots == ("metrics",)
    assert layer.keys == BASE.keys and layer.knob_target == "volume"
    assert scene.overrides_field("face") and not scene.overrides_field("keys")


def test_editing_base_flows_into_scenes_that_do_not_override():
    scene = Scene("s", "Dev").with_override("face", "ring")
    changed = Layer(**{**{f: getattr(BASE, f) for f in LAYER_FIELDS}, "knob_target": "brightness"})
    assert resolve(changed, scene).knob_target == "brightness"
    assert resolve(changed, scene).face == "ring"


def test_reset_removes_the_override_and_is_idempotent():
    scene = Scene("s", "Dev").with_override("face", "ring")
    reset = scene.without_override("face")
    assert resolve(BASE, reset).face == "clock"
    assert reset.without_override("face") == reset
    assert scene.overrides == {"face": "ring"}  # original untouched


def test_unknown_field_rejected():
    with pytest.raises(ValueError, match="Unknown scene setting"):
        Scene("s", "x").with_override("colour", 1)
    with pytest.raises(ValueError, match="Unknown scene setting"):
        Scene("s", "x").without_override("colour")
    with pytest.raises(ValueError, match="Unknown scene setting"):
        Scene.from_json({"id": "s", "name": "x", "overrides": {"colour": 1}})


def test_rename_returns_copy():
    scene = Scene("s", "A")
    assert scene.renamed("B").name == "B" and scene.name == "A"


def test_layer_and_scene_round_trip_through_json():
    assert Layer.from_json(BASE.to_json()) == BASE
    scene = (
        Scene("s", "Dev")
        .with_override("keys", {"DOT1": (None, LAMP, None)})
        .with_override("slots", ("a", "b"))
        .with_override("face", "ring")
        .with_override("knob_target", "none")
    )
    data = scene.to_json()
    assert set(data["overrides"]) == set(scene.overrides)
    assert Scene.from_json(data) == scene
    assert Layer.from_json({}) == Layer()


def test_capture_keeps_only_differences():
    current = Layer(**{**{f: getattr(BASE, f) for f in LAYER_FIELDS}, "face": "ring"})
    scene = capture(BASE, current, "c1", "Captured")
    assert scene.overrides == {"face": "ring"}
    assert resolve(BASE, scene) == current
    assert capture(BASE, BASE, "c2", "Same").overrides == {}


def test_layer_request_only_covers_single_presses_of_known_controls():
    from ultrabarx_studio.domain.models import ActionRequest, InputEvent, InputKind
    from ultrabarx_studio.domain.scenes import Layer, layer_request, with_key, with_slot

    act = ActionRequest("a.b")
    keys = with_key(Layer(), "S", 1, act)
    layer = Layer(keys=keys)
    assert keys == {"S": (None, act)}
    assert layer_request(layer, InputEvent("S", "key2", InputKind.PRESS)) == act
    for serial, control, kind in (
        ("S", "key1", InputKind.PRESS),
        ("S", "key3", InputKind.PRESS),
        ("X", "key2", InputKind.PRESS),
        ("S", "knob", InputKind.PRESS),
        ("S", "key2", InputKind.LONG_PRESS),
    ):
        assert layer_request(layer, InputEvent(serial, control, kind)) is None
    assert with_slot(Layer(slots=("a",)), 2, "c") == ("a", "", "c")


def test_a_saved_knob_press_from_early_builds_is_dropped():
    saved = {"id": "s", "name": "S", "overrides": {"knob_press": None, "face": "ring"}}
    assert Scene.from_json(saved).overrides == {"face": "ring"}
