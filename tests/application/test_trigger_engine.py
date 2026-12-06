import asyncio
from datetime import UTC, datetime, timedelta

import pytest

from ultrabarx_studio.application.scene_service import SceneService
from ultrabarx_studio.application.trigger_engine import TriggerEngine
from ultrabarx_studio.domain.scenes import Scene, Trigger


class FakeClock:
    def __init__(self):
        self.t = datetime(2026, 1, 1, 12, tzinfo=UTC)

    def now(self):
        return self.t


@pytest.fixture
def clock():
    return FakeClock()


@pytest.fixture
async def engine(bus, settings, clock):
    async def run(request):
        return None

    scenes = SceneService(bus, settings, run)
    scenes.add(Scene("dev", "Dev", triggers=(Trigger("app", "code"),)))
    scenes.add(Scene("home", "Home", triggers=(Trigger("presence", "seated"),), hold_minutes=5))
    eng = TriggerEngine(bus, scenes, clock)
    eng.scenes = scenes
    yield eng
    await eng.stop()


async def test_fact_activates_matching_scene_and_clears(engine):
    decision = await engine.set_fact("app", "code")
    assert decision.changed and engine.scenes.active_id == "dev"
    assert engine.context == {"app": "code"}
    await engine.set_fact("app", None)
    assert engine.scenes.active_id == "dev"  # no match: stays
    assert engine.context == {}


async def test_hold_delays_switch_until_time_passes(engine, clock):
    await engine.set_fact("presence", "seated")
    assert engine.scenes.active_id == "home"
    held = await engine.set_fact("app", "code")
    assert not held.changed and engine.scenes.active_id == "home"
    clock.t += timedelta(minutes=6)
    assert (await engine.set_fact("app", "code")).changed
    assert engine.scenes.active_id == "dev"


async def test_previews_do_not_start_hold_and_simulate_has_no_side_effects(engine, clock):
    await engine.scenes.preview("home")
    assert engine.simulate({"app": "code"}).scene_id == "dev"
    assert engine.scenes.active_id == "home"
    await engine.scenes.stop()


class Focus:
    def __init__(self, *apps):
        self.apps = list(apps)

    async def current(self):
        if not self.apps:
            return None
        app = self.apps[0] if len(self.apps) == 1 else self.apps.pop(0)
        if app == "boom":
            raise RuntimeError
        return app


async def test_focus_polling_sets_app_fact_and_survives_errors(engine):
    engine.watch_focus(Focus("boom", "code"), interval=0.01)
    engine.watch_focus(Focus("x"), interval=0.01)  # second call ignored
    for _ in range(100):
        if engine.scenes.active_id == "dev":
            break
        await asyncio.sleep(0.01)
    assert engine.scenes.active_id == "dev"
