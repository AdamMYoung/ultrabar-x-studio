"""Owns the Base layer and scenes: activation, preview with auto-revert, capture, undo."""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass, replace
from typing import Any

import structlog

from ultrabarx_studio.domain.errors import ActionError
from ultrabarx_studio.domain.events import SceneChanged
from ultrabarx_studio.domain.models import ActionRequest, InputEvent
from ultrabarx_studio.domain.ports import EventBus, SettingsStore
from ultrabarx_studio.domain.scene_io import ImportResult, export_scene, import_scene
from ultrabarx_studio.domain.scenes import Layer, Scene, capture, layer_request, resolve

_log = structlog.get_logger(__name__)
_NAMESPACE = "scenes"
_HISTORY = 20
ActionRunner = Callable[[ActionRequest], Awaitable[None]]


@dataclass(frozen=True, slots=True)
class _Snapshot:
    base: Layer
    scenes: tuple[Scene, ...]
    active: str | None


class SceneService:
    """Single source of truth for the Base layer, scenes and which one is active."""

    def __init__(
        self,
        bus: EventBus,
        settings: SettingsStore,
        run_action: ActionRunner,
        *,
        preview_seconds: float = 10.0,
    ) -> None:
        """Load saved scenes from ``settings``; ``run_action`` runs a scene's enter actions."""
        self._bus = bus
        self._settings = settings
        self._run = run_action
        self._preview_seconds = preview_seconds
        self._base = Layer()
        self._scenes: list[Scene] = []
        self._active: str | None = None
        self._history: list[_Snapshot] = []
        self._preview_task: asyncio.Task[None] | None = None
        self._before_preview: str | None = None
        self._load()

    # --- reading -----------------------------------------------------------------------
    @property
    def base(self) -> Layer:
        """The Base layer."""
        return self._base

    @property
    def scenes(self) -> list[Scene]:
        """Scenes in priority order (first wins when triggers conflict)."""
        return list(self._scenes)

    @property
    def active_id(self) -> str | None:
        """Id of the active scene, or ``None`` when the Base is active."""
        return self._active

    @property
    def previewing(self) -> bool:
        """True while a preview is waiting to revert."""
        return self._preview_task is not None

    def get(self, scene_id: str) -> Scene:
        """Return a scene or raise ``ActionError``."""
        for scene in self._scenes:
            if scene.id == scene_id:
                return scene
        raise ActionError(f"Unknown scene: {scene_id}")

    def effective(self) -> Layer:
        """The layer currently in force."""
        return resolve(self._base, None if self._active is None else self.get(self._active))

    def request_for(self, event: InputEvent) -> ActionRequest | None:
        """What the setup in force gives a gesture, if it overrides the ordinary binding."""
        return layer_request(self.effective(), event)

    def set_field(self, name: str, value: Any) -> None:
        """Set a layer field where the user is working: the active scene, else the Base."""
        if self._active is None:
            self.set_base(replace(self._base, **{name: value}))
        else:
            self.update(self.get(self._active).with_override(name, value))

    def reset_field(self, name: str) -> None:
        """Make the active scene follow the Base for ``name`` again."""
        if self._active is not None:
            self.update(self.get(self._active).without_override(name))

    # --- activation --------------------------------------------------------------------
    async def activate(self, scene_id: str | None, reason: str = "manual") -> None:
        """Make ``scene_id`` (or the Base for ``None``) active and run its enter actions."""
        await self._cancel_preview()
        await self._switch(scene_id, reason)

    async def _switch(self, scene_id: str | None, reason: str) -> None:
        scene = None if scene_id is None else self.get(scene_id)
        self._active = scene_id
        self._save()
        await self._bus.publish(SceneChanged(scene_id, reason))
        for request in () if scene is None else scene.enter:
            try:
                await self._run(request)
            except Exception:
                _log.exception("scene_enter_action_failed", action=request.action_id)

    async def preview(self, scene_id: str) -> None:
        """Activate ``scene_id`` temporarily; it reverts after the preview time unless kept."""
        self.get(scene_id)
        if self._preview_task is None:
            self._before_preview = self._active
        await self._cancel_preview(keep_origin=True)
        self._preview_task = asyncio.create_task(self._revert_later())
        await self._switch(scene_id, "preview")  # listeners already see ``previewing``

    async def keep_preview(self) -> None:
        """Make the previewed scene permanent."""
        await self._cancel_preview()

    async def revert_preview(self) -> None:
        """End a preview now and go back to what was active before it."""
        if self._preview_task is None:
            return
        origin = self._before_preview
        await self._cancel_preview()
        await self._switch(origin, "preview ended")

    async def _revert_later(self) -> None:
        await asyncio.sleep(self._preview_seconds)
        origin = self._before_preview
        self._preview_task = None
        await self._switch(origin, "preview ended")

    async def _cancel_preview(self, *, keep_origin: bool = False) -> None:
        task, self._preview_task = self._preview_task, None
        if task is not None:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
        if not keep_origin:
            self._before_preview = None

    async def stop(self) -> None:
        """Cancel any pending preview (call on shutdown)."""
        await self._cancel_preview()

    # --- editing (every change is undoable) -----------------------------------------------
    def add(self, scene: Scene) -> None:
        """Add a scene at the end of the priority list."""
        if any(s.id == scene.id for s in self._scenes):
            raise ActionError(f"Scene id already exists: {scene.id}")
        self._edit(lambda: self._scenes.append(scene))

    def capture_current(self, scene_id: str, name: str) -> Scene:
        """Create and add a scene holding what differs between the Base and ``effective()``."""
        scene = capture(self._base, self.effective(), scene_id, name)
        self.add(scene)
        return scene

    def export(self, scene_id: str) -> str:
        """The scene as shareable JSON."""
        return export_scene(self.get(scene_id))

    def import_text(self, text: str, known_actions: Iterable[str] | None = None) -> ImportResult:
        """Add a scene from exported JSON, giving it a new id if that one is taken.

        Raises ``SceneFormatError`` for unreadable input; unknown actions are listed in the
        result (the scene is still added, so nothing is silently lost).
        """
        result = import_scene(text, known_actions)
        scene = result.scene
        existing = {s.id for s in self._scenes}
        new_id, n = scene.id, 2
        while new_id in existing:
            new_id, n = f"{scene.id}-{n}", n + 1
        self.add(replace(scene, id=new_id))
        return ImportResult(self.get(new_id), result.missing_actions)

    def update(self, scene: Scene) -> None:
        """Replace the scene with the same id."""
        self.get(scene.id)
        self._edit(lambda: self._replace(scene))

    def _replace(self, scene: Scene) -> None:
        self._scenes = [scene if s.id == scene.id else s for s in self._scenes]

    def remove(self, scene_id: str) -> None:
        """Delete a scene; if it was active the Base becomes active."""
        self.get(scene_id)

        def apply() -> None:
            self._scenes = [s for s in self._scenes if s.id != scene_id]
            if self._active == scene_id:
                self._active = None

        self._edit(apply)

    def move(self, scene_id: str, offset: int) -> None:
        """Move a scene up (negative) or down (positive) in priority."""
        index = self._scenes.index(self.get(scene_id))
        target = max(0, min(len(self._scenes) - 1, index + offset))

        def apply() -> None:
            self._scenes.insert(target, self._scenes.pop(index))

        self._edit(apply)

    def set_base(self, base: Layer) -> None:
        """Replace the Base layer."""
        self._edit(lambda: setattr(self, "_base", base))

    def replace_all(self, base: Layer, scenes: Iterable[Scene]) -> None:
        """Swap in a whole setup (one undo step); the Base stays active if the scene is gone."""
        new = list(scenes)

        def apply() -> None:
            self._base, self._scenes = base, new
            if self._active not in {s.id for s in new}:
                self._active = None

        self._edit(apply)

    @property
    def undo_depth(self) -> int:
        """Number of edits that can be undone."""
        return len(self._history)

    def undo(self) -> bool:
        """Revert the last edit; returns False when there is nothing to undo."""
        if not self._history:
            return False
        snap = self._history.pop()
        self._base, self._scenes, self._active = snap.base, list(snap.scenes), snap.active
        self._save()
        return True

    def _edit(self, change: Callable[[], object]) -> None:
        self._history = [
            *self._history[-(_HISTORY - 1) :],
            _Snapshot(self._base, tuple(self._scenes), self._active),
        ]
        change()
        self._save()

    # --- persistence -----------------------------------------------------------------------
    def _save(self) -> None:
        self._settings.set(_NAMESPACE, "base", self._base.to_json())
        self._settings.set(_NAMESPACE, "list", [s.to_json() for s in self._scenes])
        self._settings.set(_NAMESPACE, "active", self._active)

    def _load(self) -> None:
        try:
            base = self._settings.get(_NAMESPACE, "base")
            scenes = self._settings.get(_NAMESPACE, "list", [])
            if isinstance(base, dict):
                self._base = Layer.from_json(base)
            if isinstance(scenes, list):
                self._scenes = [Scene.from_json(s) for s in scenes]
            active = self._settings.get(_NAMESPACE, "active")
            self._active = active if any(s.id == active for s in self._scenes) else None
        except (KeyError, TypeError, ValueError):
            _log.exception("scenes_load_failed")
            self._base, self._scenes, self._active = Layer(), [], None
