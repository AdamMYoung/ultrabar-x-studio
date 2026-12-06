"""Turns facts about the computer (focused app, presence, time...) into scene changes."""

from __future__ import annotations

import asyncio
import contextlib

import structlog

from ultrabarx_studio.application.scene_service import SceneService
from ultrabarx_studio.domain.events import SceneChanged
from ultrabarx_studio.domain.ports import Clock, EventBus, FocusSource
from ultrabarx_studio.domain.triggers import Context, Decision, decide

_log = structlog.get_logger(__name__)


class TriggerEngine:
    """Keeps the current context and activates the winning scene when it changes."""

    def __init__(self, bus: EventBus, scenes: SceneService, clock: Clock) -> None:
        """Subscribe to scene changes so hold times start when a scene becomes active."""
        self._scenes = scenes
        self._clock = clock
        self._context: Context = {}
        self._active_since = None
        self._poller: asyncio.Task[None] | None = None
        bus.subscribe(SceneChanged, self._on_scene_changed)

    @property
    def context(self) -> Context:
        """A copy of the current context."""
        return dict(self._context)

    def _on_scene_changed(self, event: SceneChanged) -> None:
        if event.reason != "preview":
            self._active_since = self._clock.now()

    def simulate(self, context: Context) -> Decision:
        """What would happen for ``context``, without changing anything."""
        return decide(
            self._scenes.scenes,
            context,
            self._scenes.active_id,
            self._active_since,
            self._clock.now(),
        )

    async def set_fact(self, kind: str, value: str | None) -> Decision:
        """Record that ``kind`` is now ``value`` (``None`` clears it) and apply the result."""
        if value is None:
            self._context.pop(kind, None)
        else:
            self._context[kind] = value
        decision = self.simulate(self._context)
        if decision.changed:
            await self._scenes.activate(decision.scene_id, f"trigger: {kind} {value or ''}".strip())
        return decision

    def watch_focus(self, source: FocusSource, interval: float = 1.0) -> None:
        """Poll ``source`` and publish focus changes as the ``app`` fact."""
        if self._poller is None:
            self._poller = asyncio.create_task(self._poll(source, interval))

    async def _poll(self, source: FocusSource, interval: float) -> None:
        last: str | None = None
        while True:
            try:
                app = await source.current()
            except Exception:
                _log.exception("focus_poll_failed")
                app = None
            if app != last:
                last = app
                await self.set_fact("app", app)
            await asyncio.sleep(interval)

    async def stop(self) -> None:
        """Stop focus polling."""
        poller, self._poller = self._poller, None
        if poller is not None:
            poller.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await poller
