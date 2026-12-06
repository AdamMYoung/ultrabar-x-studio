import json

import pytest

from ultrabarx_studio.domain.models import ActionRequest
from ultrabarx_studio.domain.scene_io import (
    CURRENT_VERSION,
    MIGRATIONS,
    SceneFormatError,
    export_scene,
    import_scene,
)
from ultrabarx_studio.domain.scenes import Scene, Trigger

LAMP = ActionRequest("ha.toggle", {"entity_id": "light.a"})
SCENE = Scene(
    "dev",
    "Dev",
    {"face": "ring", "keys": {"DOT1": (LAMP, None)}, "knob_press": ActionRequest("pc.mute")},
    enter=(ActionRequest("pc.open_url", {"url": "https://x"}),),
    triggers=(Trigger("app", "code"),),
    hold_minutes=5,
)


def test_round_trip():
    result = import_scene(export_scene(SCENE))
    assert result.scene == SCENE and result.missing_actions == ()
    assert json.loads(export_scene(SCENE))["format"] == "ubx-scene"


def test_unknown_actions_are_reported_not_dropped():
    result = import_scene(export_scene(SCENE), known_actions={"pc.mute", "pc.open_url"})
    assert result.missing_actions == ("ha.toggle",)
    assert result.scene == SCENE
    plain = Scene("p", "Plain", {"face": "x"})
    assert import_scene(export_scene(plain), known_actions=[]).missing_actions == ()


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("{nope", "not valid JSON"),
        ("[1]", "not a Studio scene"),
        ('{"format": "other"}', "not a Studio scene"),
        ('{"format": "ubx-scene", "version": "1"}', "valid version"),
        ('{"format": "ubx-scene", "version": 0}', "valid version"),
        ('{"format": "ubx-scene", "version": 99}', "newer Studio"),
        ('{"format": "ubx-scene", "version": 1}', "damaged"),
        (
            '{"format": "ubx-scene", "version": 1, "scene": {"id": "a", "name": "b", "overrides": {"x": 1}}}',
            "damaged",
        ),
        ('{"format": "ubx-scene", "version": 1, "scene": 5}', "damaged"),
    ],
)
def test_bad_input_is_rejected_with_a_helpful_message(text, message):
    with pytest.raises(SceneFormatError, match=message):
        import_scene(text)


def test_migrations_run_in_order(monkeypatch):
    old_text = export_scene(SCENE)
    monkeypatch.setattr("ultrabarx_studio.domain.scene_io.CURRENT_VERSION", CURRENT_VERSION + 1)

    def upgrade(doc):
        scene = dict(doc["scene"], name="Migrated")
        return {**doc, "version": CURRENT_VERSION + 1, "scene": scene}

    monkeypatch.setitem(MIGRATIONS, CURRENT_VERSION, upgrade)
    assert import_scene(old_text).scene.name == "Migrated"
