"""Where an integration is used, so disconnecting or breaking it is never a surprise."""

from __future__ import annotations

from dataclasses import dataclass

from ultrabarx_studio.application.control_service import ActionRegistry, ControlService
from ultrabarx_studio.application.scene_service import SceneService
from ultrabarx_studio.domain.scene_io import actions_used


@dataclass(frozen=True, slots=True)
class Usage:
    """Scenes (by name) and bindings (by key) that run an integration's actions."""

    scenes: tuple[str, ...] = ()
    bindings: tuple[str, ...] = ()

    @property
    def in_use(self) -> bool:
        """True when anything depends on the integration."""
        return bool(self.scenes or self.bindings)


def usage_of(
    plugin_id: str, scenes: SceneService, controls: ControlService, registry: ActionRegistry
) -> Usage:
    """What runs any action the plugin registered.

    Widgets are not listed: Studio has no widget model that references plugins yet.
    """
    owned = registry.owned_by(plugin_id)
    return Usage(
        tuple(s.name for s in scenes.scenes if owned.intersection(actions_used(s))),
        tuple(k for k, r in controls.bindings().items() if r.action_id in owned),
    )
