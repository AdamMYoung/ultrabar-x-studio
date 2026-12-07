"""Versioned JSON export and import of a scene."""

from __future__ import annotations

import json
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Any

from ultrabarx_studio.domain.errors import StudioError
from ultrabarx_studio.domain.scenes import Scene

FORMAT = "ubx-scene"
CURRENT_VERSION = 1

Migration = Callable[[dict[str, Any]], dict[str, Any]]
MIGRATIONS: dict[int, Migration] = {}
"""``MIGRATIONS[n]`` upgrades a version-``n`` document to ``n + 1``. Add one per format change."""


class SceneFormatError(StudioError):
    """The text is not a scene this version of Studio can read."""


@dataclass(frozen=True, slots=True)
class ImportResult:
    """An imported scene plus anything the user should look at."""

    scene: Scene
    missing_actions: tuple[str, ...] = ()
    """Action ids the scene uses that no installed plugin provides."""


def export_scene(scene: Scene) -> str:
    """Serialise ``scene`` to a self-describing JSON document."""
    document = {"format": FORMAT, "version": CURRENT_VERSION, "scene": scene.to_json()}
    return json.dumps(document, indent=2, sort_keys=True)


def actions_used(scene: Scene) -> list[str]:
    """Ids of every action the scene runs or binds."""
    ids = [r.action_id for r in scene.enter]
    for value in scene.overrides.values():
        if hasattr(value, "action_id"):
            ids.append(value.action_id)
        elif isinstance(value, dict):
            ids.extend(r.action_id for row in value.values() for r in row if r is not None)
    return ids


def import_scene(text: str, known_actions: Iterable[str] | None = None) -> ImportResult:
    """Parse and migrate ``text``; actions not in ``known_actions`` are reported, not dropped.

    Pass ``known_actions=None`` to skip the check.
    """
    try:
        document = json.loads(text)
    except ValueError as exc:
        raise SceneFormatError("This is not valid JSON.") from exc
    if not isinstance(document, dict) or document.get("format") != FORMAT:
        raise SceneFormatError("This file is not a Studio scene.")
    version = document.get("version")
    if not isinstance(version, int) or version < 1:
        raise SceneFormatError("The scene has no valid version.")
    if version > CURRENT_VERSION:
        raise SceneFormatError(
            f"This scene was made by a newer Studio (format {version}); please update Studio."
        )
    while version < CURRENT_VERSION:
        document = MIGRATIONS[version](document)
        version += 1
    try:
        scene = Scene.from_json(document["scene"])
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        raise SceneFormatError(f"The scene is damaged: {exc}") from exc
    if known_actions is None:
        return ImportResult(scene)
    known = set(known_actions)
    missing = tuple(sorted({a for a in actions_used(scene) if a not in known}))
    return ImportResult(scene, missing)
