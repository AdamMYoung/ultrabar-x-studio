import pytest

from ultrabarx_studio.application.control_service import ActionRegistry, ControlService
from ultrabarx_studio.application.scene_actions import scene_actions
from ultrabarx_studio.application.scene_service import SceneService
from ultrabarx_studio.domain.errors import ActionError
from ultrabarx_studio.domain.events import InputReceived
from ultrabarx_studio.domain.models import ActionRequest, InputEvent, InputKind
from ultrabarx_studio.domain.scenes import Scene

KEY = InputEvent("M1", "key1", InputKind.PRESS)


@pytest.fixture
def wired(bus, settings):
    registry = ActionRegistry()
    controls = ControlService(registry, settings, bus)
    scenes = SceneService(bus, settings, controls.run)
    controls.use_override(scenes.request_for)
    for handler in scene_actions(scenes):
        registry.register(handler)
    scenes.add(Scene("work", "Work"))
    scenes.add(Scene("play", "Play time"))
    return registry, controls, scenes


async def run(controls, action, **params):
    await controls.run(ActionRequest(action, params))


async def test_switching_forwards_back_and_by_name(wired):
    _, controls, scenes = wired
    seen = []
    for action in ("scene.next", "scene.next", "scene.next", "scene.previous"):
        await run(controls, action)
        seen.append(scenes.active_id)
    assert seen == ["work", "play", None, "play"]
    await run(controls, "scene.activate", scene="work")
    assert scenes.active_id == "work"
    await run(controls, "scene.base")
    assert scenes.active_id is None


async def test_a_missing_scene_says_so_and_choices_have_names(wired):
    registry, controls, _ = wired
    with pytest.raises(ActionError, match="no longer exists"):
        await run(controls, "scene.activate", scene="gone")
    assert await registry.suggestions("scene.activate", "scene") == ["work", "play"]
    assert await registry.suggestions("scene.activate", "other") == []
    assert registry.label("scene.activate", "scene", "play") == "Play time"
    assert registry.label("scene.activate", "scene", "gone") == "gone"
    assert registry.label("scene.next", "x", "y") == "y"
    request = ActionRequest("scene.activate", {"scene": "play"})
    assert registry.describe(request) == "Switch to Play time"
    assert "deleted" in registry.describe(ActionRequest("scene.activate", {"scene": "gone"}))
    assert registry.describe(ActionRequest("scene.next")) == "Next scene"


async def test_start_actions_cannot_bounce_between_scenes(wired):
    _, controls, scenes = wired
    for here, there in (("work", "play"), ("play", "work")):
        enter = (ActionRequest("scene.activate", {"scene": there}),)
        scenes.update(Scene(here, here, enter=enter))
    await scenes.activate("work")  # one hop is allowed, the way back is refused
    assert scenes.active_id == "play"
    await run(controls, "scene.activate", scene="work")  # from a key: no hop at all
    assert scenes.active_id == "work"


async def test_a_scene_cannot_replace_the_way_out(bus, wired):
    _, controls, scenes = wired
    controls.bind(KEY, ActionRequest("scene.next"))
    other = ActionRequest("test.other")
    scenes.update(Scene("work", "Work", {"keys": {"M1": (other,)}}))
    await scenes.activate("work")
    assert controls.resolve(KEY) == ActionRequest("scene.next")
    await bus.publish(InputReceived(KEY))
    assert scenes.active_id == "play"
    back = ActionRequest("scene.base")
    scenes.update(Scene("play", "Play", {"keys": {"M1": (back,)}}))
    assert controls.resolve(KEY) == back  # another switch is fine
