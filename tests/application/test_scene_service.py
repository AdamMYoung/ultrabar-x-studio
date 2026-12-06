import asyncio

import pytest

from ultrabarx_studio.application.scene_service import SceneService
from ultrabarx_studio.domain.errors import ActionError
from ultrabarx_studio.domain.events import SceneChanged
from ultrabarx_studio.domain.models import ActionRequest
from ultrabarx_studio.domain.scenes import Layer, Scene


@pytest.fixture
def ran():
    return []


@pytest.fixture
def service(bus, settings, ran):
    async def run(request):
        ran.append(request.action_id)

    svc = SceneService(bus, settings, run, preview_seconds=0.05)
    svc.set_base(Layer(slots=("flip",), face="clock"))
    svc.add(Scene("dev", "Dev", {"face": "ring"}, (ActionRequest("pc.toggle_mute"),)))
    svc.add(Scene("game", "Game", {"slots": ("metrics",)}))
    return svc


@pytest.fixture
def events(bus):
    seen = []
    bus.subscribe(SceneChanged, seen.append)
    return seen


async def test_activate_publishes_event_runs_enter_actions_and_resolves(service, events, ran):
    await service.activate("dev")
    assert service.active_id == "dev" and service.effective().face == "ring"
    assert [(e.scene_id, e.reason) for e in events] == [("dev", "manual")]
    assert ran == ["pc.toggle_mute"]
    await service.activate(None, "base")
    assert service.effective().face == "clock" and service.active_id is None


async def test_failing_enter_action_does_not_block_activation(bus, settings):
    async def boom(request):
        raise RuntimeError

    svc = SceneService(bus, settings, boom)
    svc.add(Scene("s", "S", enter=(ActionRequest("x"),)))
    await svc.activate("s")
    assert svc.active_id == "s"


async def test_unknown_scene_errors(service):
    with pytest.raises(ActionError):
        await service.activate("nope")
    with pytest.raises(ActionError):
        await service.preview("nope")
    with pytest.raises(ActionError):
        service.update(Scene("nope", "x"))
    with pytest.raises(ActionError):
        service.add(Scene("dev", "dup"))


async def test_preview_reverts_automatically(service, events):
    await service.activate("game")
    await service.preview("dev")
    assert service.previewing and service.active_id == "dev"
    await asyncio.sleep(0.15)
    assert service.active_id == "game" and not service.previewing
    assert events[-1].reason == "preview ended"


async def test_preview_keep_and_manual_revert(service):
    await service.preview("dev")
    await service.keep_preview()
    await asyncio.sleep(0.1)
    assert service.active_id == "dev" and not service.previewing

    await service.activate(None)
    await service.preview("dev")
    await service.preview("game")  # second preview still reverts to the original
    await service.revert_preview()
    assert service.active_id is None and not service.previewing
    await service.revert_preview()  # nothing to revert: no-op
    await service.preview("dev")
    await service.stop()
    assert not service.previewing


async def test_capture_current_stores_only_differences(service):
    await service.activate("dev")
    scene = service.capture_current("cap", "Captured")
    assert scene.overrides == {"face": "ring"}
    assert service.get("cap") is scene


async def test_edit_reorder_remove_and_undo(service):
    service.move("game", -1)
    assert [s.id for s in service.scenes] == ["game", "dev"]
    service.move("game", -5)  # clamped
    service.update(service.get("dev").renamed("Developer"))
    assert service.get("dev").name == "Developer"
    service.remove("dev")
    assert [s.id for s in service.scenes] == ["game"]
    assert service.undo() and service.get("dev").name == "Developer"
    while service.undo():
        pass
    assert service.scenes == [] and not service.undo()


async def test_removing_active_scene_falls_back_to_base(service):
    await service.activate("dev")
    service.remove("dev")
    assert service.active_id is None


async def test_history_is_bounded(bus, settings, ran):
    svc = SceneService(bus, settings, lambda r: asyncio.sleep(0))
    for i in range(30):
        svc.add(Scene(f"s{i}", "x"))
    undone = 0
    while svc.undo():
        undone += 1
    assert undone == 20


async def test_state_persists_and_bad_data_is_ignored(bus, settings, ran):
    async def run(request):
        ran.append(request)

    first = SceneService(bus, settings, run)
    first.set_base(Layer(face="ring"))
    first.add(Scene("a", "A", {"face": "clock"}))
    await first.activate("a")
    second = SceneService(bus, settings, run)
    assert second.base.face == "ring" and second.active_id == "a"
    assert [s.id for s in second.scenes] == ["a"]

    settings.set("scenes", "list", [{"id": "x"}])  # missing name -> corrupt
    broken = SceneService(bus, settings, run)
    assert broken.scenes == [] and broken.active_id is None
    settings.set("scenes", "active", "ghost")
    settings.set("scenes", "list", [])
    assert SceneService(bus, settings, run).active_id is None


async def test_export_and_import_assign_new_ids_and_report_missing(service):
    text = service.export("dev")
    first = service.import_text(text, known_actions=["pc.toggle_mute"])
    second = service.import_text(text)
    assert (first.scene.id, second.scene.id) == ("dev-2", "dev-3")
    assert first.missing_actions == () and second.missing_actions == ()
    missing = service.import_text(text, known_actions=[])
    assert missing.missing_actions == ("pc.toggle_mute",)
    assert service.undo() and "dev-4" not in [s.id for s in service.scenes]
    from ultrabarx_studio.domain.scene_io import SceneFormatError

    with pytest.raises(SceneFormatError):
        service.import_text("nope")
