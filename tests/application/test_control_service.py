import asyncio

import pytest

from ultrabarx_studio.application.control_service import ActionRegistry, ControlService
from ultrabarx_studio.domain.errors import ActionError
from ultrabarx_studio.domain.events import InputReceived
from ultrabarx_studio.domain.models import ActionRequest, InputEvent, InputKind


class Recorder:
    id = "test.record"
    title = "Record"

    def __init__(self, fail=False):
        self.runs: list[dict[str, str]] = []
        self.fail = fail

    async def run(self, params):
        if self.fail:
            raise RuntimeError
        self.runs.append(params)


GESTURE = InputEvent("M1", "knob", InputKind.TURN_CW)


def make(bus, settings, handler):
    registry = ActionRegistry()
    registry.register(handler)
    return registry, ControlService(registry, settings, bus)


def test_registry_rejects_duplicates_and_unknown():
    registry = ActionRegistry()
    registry.register(Recorder())
    with pytest.raises(ActionError):
        registry.register(Recorder())
    with pytest.raises(ActionError):
        registry.get("nope")
    assert [a.id for a in registry.all()] == ["test.record"]


async def test_bound_gesture_runs_action(bus, settings):
    handler = Recorder()
    _, service = make(bus, settings, handler)
    service.bind(GESTURE, ActionRequest("test.record", {"a": "1"}))
    await bus.publish(InputReceived(GESTURE))
    assert handler.runs == [{"a": "1"}]


async def test_unbound_gesture_is_ignored(bus, settings):
    handler = Recorder()
    make(bus, settings, handler)
    await bus.publish(InputReceived(GESTURE))
    assert handler.runs == []


async def test_failing_action_is_contained(bus, settings):
    handler = Recorder(fail=True)
    _, service = make(bus, settings, handler)
    service.bind(GESTURE, ActionRequest("test.record"))
    await bus.publish(InputReceived(GESTURE))
    await asyncio.sleep(0)


def test_bind_requires_known_action_and_corrupt_binding_is_none(bus, settings):
    _, service = make(bus, settings, Recorder())
    with pytest.raises(ActionError):
        service.bind(GESTURE, ActionRequest("missing"))
    settings.set("bindings", "M1/knob/turn_cw", "garbage")
    assert service.binding_for(GESTURE) is None


async def test_run_directly(bus, settings):
    handler = Recorder()
    _, service = make(bus, settings, handler)
    await service.run(ActionRequest("test.record", {"x": "y"}))
    assert handler.runs == [{"x": "y"}]


async def test_wants_only_gestures_that_mean_something(bus, settings):
    _, service = make(bus, settings, Recorder())
    assert not service.wants(GESTURE)
    service.bind(GESTURE, ActionRequest("test.record"))
    assert service.wants(GESTURE)
    service.unbind(GESTURE)
    service.use_override(lambda _: ActionRequest("test.record"))
    assert service.wants(GESTURE)
    service.use_override(lambda _: None)
    waiting = asyncio.create_task(service.capture())
    await asyncio.sleep(0)
    assert service.wants(GESTURE)  # so a double press can be captured
    service.cancel_capture()
    await waiting
