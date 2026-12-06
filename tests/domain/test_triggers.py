from datetime import UTC, datetime, timedelta

import pytest

from ultrabarx_studio.domain.scenes import Scene, Trigger
from ultrabarx_studio.domain.triggers import decide

NOW = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)


def scene(sid, name, *triggers, hold=0):
    return Scene(sid, name, triggers=tuple(Trigger(*t) for t in triggers), hold_minutes=hold)


DEV = scene("dev", "Developer", ("app", "code"), ("key", "C"))
GAME = scene("game", "Gamer", ("app", "steam"), ("app", "code", False))
HOME = scene("home", "Smart Home", ("presence", "seated"))


def test_single_match_switches():
    d = decide([DEV, GAME], {"app": "Code"}, None, None, NOW)
    assert (d.scene_id, d.changed, d.matching) == ("dev", True, ("dev",))
    assert "Developer matches" in d.reason


def test_priority_wins_and_is_explained():
    d = decide([DEV, HOME], {"app": "code", "presence": "seated"}, None, None, NOW)
    assert d.scene_id == "dev" and d.matching == ("dev", "home")
    assert "wins over Smart Home" in d.reason and "priority" in d.reason
    swapped = decide([HOME, DEV], {"app": "code", "presence": "seated"}, None, None, NOW)
    assert swapped.scene_id == "home"


def test_disabled_trigger_never_matches():
    assert decide([GAME], {"app": "code"}, None, None, NOW).changed is False


def test_no_match_keeps_current_scene():
    d = decide([DEV], {"app": "other"}, "home", NOW, NOW)
    assert (d.scene_id, d.changed) == ("home", False) and "nothing changes" in d.reason


def test_already_active_is_not_a_change():
    d = decide([DEV], {"app": "code"}, "dev", NOW, NOW)
    assert d.changed is False and "already active" in d.reason


@pytest.mark.parametrize(
    ("elapsed", "switches"),
    [(timedelta(minutes=2), False), (timedelta(minutes=5), True), (timedelta(minutes=9), True)],
)
def test_hold_blocks_switching_until_elapsed(elapsed, switches):
    held = scene("home", "Smart Home", ("presence", "seated"), hold=5)
    d = decide([DEV, held], {"app": "code"}, "home", NOW - elapsed, NOW)
    assert d.changed is switches
    if not switches:
        assert d.scene_id == "home" and "held for 3 more minutes" in d.reason


def test_hold_message_singular_and_unknown_start():
    held = scene("home", "Smart Home", ("presence", "seated"), hold=5)
    d = decide([DEV, held], {"app": "code"}, "home", NOW - timedelta(minutes=4, seconds=20), NOW)
    assert "1 more minute." in d.reason
    assert decide([DEV, held], {"app": "code"}, "home", None, NOW).changed is True


def test_trigger_json_round_trip_and_validation():
    s = scene("x", "X", ("app", "code"), ("time", "07:30", False), hold=15)
    assert Scene.from_json(s.to_json()) == s
    with pytest.raises(ValueError, match="Unknown trigger kind"):
        Trigger.from_json({"kind": "weather", "value": "rain"})
    assert Trigger.from_json({"kind": "key", "value": "A"}).enabled is True
