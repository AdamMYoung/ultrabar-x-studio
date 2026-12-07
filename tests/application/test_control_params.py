import asyncio

import pytest

from ultrabarx_studio.application.control_service import ActionRegistry, ControlService
from ultrabarx_studio.domain.errors import ActionError
from ultrabarx_studio.domain.events import InputReceived
from ultrabarx_studio.domain.models import ActionRequest, InputEvent, InputKind, ParamSpec
from ultrabarx_studio.infrastructure.storage.settings import JsonSettingsStore


class Spec:
    id = "t.spec"
    title = "Spec"
    params = (ParamSpec("name"), ParamSpec("mode", required=False, choices=("a", "b")))

    def __init__(self):
        self.ran = []

    async def run(self, params):
        self.ran.append(params)


class Plain:
    id = "t.plain"
    title = "Plain"

    async def run(self, params):
        return None


@pytest.fixture
def setup(bus, tmp_path):
    registry = ActionRegistry()
    action = Spec()
    registry.register(action)
    registry.register(Plain())
    return registry, action, ControlService(registry, JsonSettingsStore(tmp_path / "s.json"), bus)


def test_params_for_returns_specs_or_empty(setup):
    registry, _, _ = setup
    assert [p.name for p in registry.params_for("t.spec")] == ["name", "mode"]
    assert registry.params_for("t.plain") == ()


async def test_missing_required_param_rejected_before_running(setup):
    _, action, controls = setup
    with pytest.raises(ActionError, match="Missing parameter: name"):
        await controls.run(ActionRequest("t.spec"))
    assert action.ran == []


async def test_invalid_choice_rejected_and_valid_runs(setup):
    _, action, controls = setup
    with pytest.raises(ActionError, match="Invalid value for mode"):
        await controls.run(ActionRequest("t.spec", {"name": "x", "mode": "z"}))
    await controls.run(ActionRequest("t.spec", {"name": "x", "mode": "a"}))
    assert len(action.ran) == 1


def test_bind_validates_params(setup):
    _, _, controls = setup
    event = InputEvent("M", "k1", InputKind.PRESS)
    with pytest.raises(ActionError):
        controls.bind(event, ActionRequest("t.spec"))
    controls.bind(event, ActionRequest("t.spec", {"name": "x"}))
    assert controls.binding_for(event) is not None


async def test_suggestions_are_optional_and_never_raise():
    from ultrabarx_studio.application.control_service import ActionRegistry

    class Plain:
        id, title = "a.plain", "Plain"

    class Suggests:
        id, title = "a.suggests", "Suggests"

        async def suggest(self, param):
            if param == "boom":
                raise RuntimeError
            return [1, 2]

    registry = ActionRegistry()
    registry.register(Plain())
    registry.register(Suggests())
    assert await registry.suggestions("a.plain", "x") == []
    assert await registry.suggestions("a.suggests", "x") == ["1", "2"]
    assert await registry.suggestions("a.suggests", "boom") == []


async def test_capture_takes_the_gesture_without_running_its_binding(bus, settings):
    ran = []

    class Act:
        id, title = "a.run", "Run"

        async def run(self, params):
            ran.append(1)

    registry = ActionRegistry()
    registry.register(Act())
    controls = ControlService(registry, settings, bus)
    event = InputEvent("M", "key1", InputKind.PRESS)
    controls.bind(event, ActionRequest("a.run"))

    task = asyncio.create_task(controls.capture())
    await asyncio.sleep(0)
    assert controls.capturing
    await bus.publish(InputReceived(event))
    assert await task == event and ran == [] and not controls.capturing

    await bus.publish(InputReceived(event))
    assert ran == [1]


async def test_capture_times_out_cancels_and_is_replaced(bus, settings):
    controls = ControlService(ActionRegistry(), settings, bus)
    assert await controls.capture(timeout=0.01) is None and not controls.capturing
    controls.cancel_capture()

    first = asyncio.create_task(controls.capture())
    await asyncio.sleep(0)
    second = asyncio.create_task(controls.capture())
    await asyncio.sleep(0)
    assert await first is None and controls.capturing
    controls.cancel_capture()
    assert await second is None and not controls.capturing
