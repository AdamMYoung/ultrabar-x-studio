import asyncio

import pytest

pytest.importorskip("PySide6")

from ultrabarx_studio.ui.event_loop import run_app


@pytest.fixture
def restore_loop_policy():
    yield
    asyncio.set_event_loop(None)


def test_tasks_created_during_startup_run_inside_the_loop(qapp, restore_loop_policy):
    seen: list[str] = []
    tasks = []

    async def background() -> None:
        await asyncio.sleep(0.01)  # raises "no running event loop" if started outside one
        seen.append("background ran")
        qapp.quit()

    async def startup() -> None:
        tasks.append(asyncio.create_task(background()))

    async def shutdown() -> None:
        await asyncio.sleep(0)
        seen.append("shut down")

    run_app(qapp, startup, shutdown)
    assert seen == ["background ran", "shut down"]


def test_a_failing_startup_is_logged_and_shutdown_still_runs(qapp, restore_loop_policy):
    seen: list[str] = []

    async def startup() -> None:
        asyncio.get_running_loop().call_later(0.05, qapp.quit)
        raise RuntimeError("boom")

    async def shutdown() -> None:
        seen.append("shut down")

    run_app(qapp, startup, shutdown)
    assert seen == ["shut down"]
