"""Actions that switch scenes, so a key or the dial can. Built in rather than a plugin."""

from __future__ import annotations

from collections.abc import Callable
from contextvars import ContextVar

from ultrabarx_studio.application.scene_service import SceneService
from ultrabarx_studio.domain.errors import ActionError
from ultrabarx_studio.domain.models import ParamSpec
from ultrabarx_studio.domain.ports import ActionHandler

# Set while a scene action is switching, so a scene's start actions cannot bounce for ever.
_switching: ContextVar[bool] = ContextVar("switching_scene", default=False)


class _SceneAction:
    params: tuple[ParamSpec, ...] = ()

    def __init__(
        self,
        action_id: str,
        title: str,
        scenes: SceneService,
        target: Callable[[dict[str, str]], str | None],
    ) -> None:
        self.id = action_id
        self.title = title
        self._scenes = scenes
        self._target = target

    async def run(self, params: dict[str, str]) -> None:
        if _switching.get():
            raise ActionError("A scene's start actions cannot switch scenes again.")
        target = self._target(params)
        token = _switching.set(True)
        try:
            await self._scenes.activate(target, "action")
        finally:
            _switching.reset(token)


class _ActivateScene(_SceneAction):
    params = (ParamSpec("scene", "Scene", kind="choice"),)

    def __init__(self, scenes: SceneService) -> None:
        super().__init__("scene.activate", "Switch to a scene", scenes, self._chosen)

    def _chosen(self, params: dict[str, str]) -> str:
        scene = params.get("scene", "")
        if all(s.id != scene for s in self._scenes.scenes):
            raise ActionError(f"That scene no longer exists: {scene}")
        return scene

    async def suggest(self, param: str) -> list[str]:
        return [s.id for s in self._scenes.scenes] if param == "scene" else []

    def label(self, param: str, value: str) -> str:
        return next((s.name for s in self._scenes.scenes if s.id == value), value)

    def describe(self, params: dict[str, str]) -> str:
        scene = params.get("scene", "")
        name = next((s.name for s in self._scenes.scenes if s.id == scene), "")
        return f"Switch to {name}" if name else "Switch to a deleted scene"


def _step(scenes: SceneService, by: int) -> Callable[[dict[str, str]], str | None]:
    def target(_: dict[str, str]) -> str | None:
        ring = [None, *(s.id for s in scenes.scenes)]  # the Base is one of the stops
        here = ring.index(scenes.active_id) if scenes.active_id in ring else 0
        return ring[(here + by) % len(ring)]

    return target


def scene_actions(scenes: SceneService) -> tuple[ActionHandler, ...]:
    """Every scene action, for registration at start-up."""
    return (
        _ActivateScene(scenes),
        _SceneAction("scene.next", "Next scene", scenes, _step(scenes, 1)),
        _SceneAction("scene.previous", "Previous scene", scenes, _step(scenes, -1)),
        _SceneAction("scene.base", "Back to the Base", scenes, lambda _: None),
    )
