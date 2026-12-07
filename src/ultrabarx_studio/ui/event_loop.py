"""Runs the Qt application and asyncio together (qasync).

Startup must happen *inside* the running loop. qasync's ``run_until_complete`` processes events
once more after clearing the running loop, so a background task created during a
``run_until_complete(startup())`` takes its first step outside any loop and dies.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Coroutine
from typing import Any

import qasync
import structlog
from PySide6.QtWidgets import QApplication

_log = structlog.get_logger(__name__)


def run_app(
    app: QApplication,
    startup: Callable[[], Coroutine[Any, Any, None]],
    shutdown: Callable[[], Awaitable[None]],
) -> None:
    """Block until the application quits, running ``startup`` first and ``shutdown`` last."""
    loop = qasync.QEventLoop(app)
    asyncio.set_event_loop(loop)

    def report(task: asyncio.Task[None]) -> None:
        if not task.cancelled() and task.exception() is not None:
            _log.error("startup_failed", exc_info=task.exception())

    with loop:
        starting = loop.create_task(startup())
        starting.add_done_callback(report)
        loop.run_forever()
        starting.cancel()
        loop.run_until_complete(shutdown())
