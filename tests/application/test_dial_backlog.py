import asyncio

from ultrabarx_studio.application import control_service
from ultrabarx_studio.application.control_service import ActionRegistry, ControlService
from ultrabarx_studio.application.event_bus import InProcessEventBus
from ultrabarx_studio.domain.events import GestureHandled, InputReceived
from ultrabarx_studio.domain.models import ActionRequest, InputEvent, InputKind


class Slow:
    id = "test.slow"
    title = "Slow"

    def __init__(self):
        self.ran = []
        self.gate = asyncio.Event()

    async def run(self, params):
        self.ran.append(params["way"])
        await self.gate.wait()


def turn(kind, serial="K1"):
    return InputEvent(serial, "knob", kind)


def make(settings):
    bus, registry, action = InProcessEventBus(), ActionRegistry(), Slow()
    registry.register(action)
    controls = ControlService(registry, settings, bus)
    for serial in ("K1", "K2"):
        for kind, way in ((InputKind.TURN_CW, "up"), (InputKind.TURN_CCW, "down")):
            controls.bind(turn(kind, serial), ActionRequest("test.slow", {"way": way}))
    done = []
    bus.subscribe(GestureHandled, done.append)
    return bus, action, done


async def test_a_spin_keeps_only_the_newest_turn_waiting(settings):
    bus, action, done = make(settings)
    for kind in (InputKind.TURN_CW,) * 5 + (InputKind.TURN_CCW,):
        await bus.publish(InputReceived(turn(kind)))  # returns while the action runs
    await bus.publish(InputReceived(turn(InputKind.TURN_CW, "K2")))  # another dial
    assert action.ran == ["up", "up"]
    action.gate.set()
    for _ in range(10):
        await asyncio.sleep(0)
    assert action.ran == ["up", "up", "down"] and len(done) == 3
    await bus.publish(InputReceived(turn(InputKind.TURN_CW)))
    assert action.ran[-1] == "up" and len(done) == 4


async def test_a_stuck_turn_action_frees_the_dial(settings, monkeypatch):
    monkeypatch.setattr(control_service, "TURN_TIMEOUT", 0.01)
    bus, action, _ = make(settings)
    await bus.publish(InputReceived(turn(InputKind.TURN_CW)))
    await asyncio.sleep(0.05)
    await bus.publish(InputReceived(turn(InputKind.TURN_CCW)))
    assert action.ran == ["up", "down"]
    await asyncio.sleep(0.05)
