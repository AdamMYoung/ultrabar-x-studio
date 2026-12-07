"""Backup documents: scenes, bindings and a few preferences, as versioned JSON.

A backup file may come from anyone, so it deliberately carries no secrets, integration
addresses, allow-lists or plugin approvals: restoring one must not widen what Studio may
reach. What it does carry can run actions, so it is read into a draft the user reviews.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

from ultrabarx_studio.domain.errors import StudioError
from ultrabarx_studio.domain.models import ActionRequest, InputKind
from ultrabarx_studio.domain.scene_io import actions_used
from ultrabarx_studio.domain.scenes import Layer, Scene

FORMAT = "ubx-backup"
CURRENT_VERSION = 1
MAX_BYTES = 1_000_000


class BackupFormatError(StudioError):
    """The text is not a backup this version of Studio can read."""


@dataclass(frozen=True, slots=True)
class Backup:
    """Everything a backup holds."""

    base: Layer = field(default_factory=Layer)
    scenes: tuple[Scene, ...] = ()
    bindings: Mapping[str, ActionRequest] = field(default_factory=dict)
    """``serial/control/gesture`` -> action."""
    preferences: Mapping[str, Any] = field(default_factory=dict)

    def requests(self) -> list[ActionRequest]:
        """Every action the backup would be able to run, with its parameters."""
        found = list(self.bindings.values())
        layers = [self.base.to_json()] + [s.to_json()["overrides"] for s in self.scenes]
        for layer in layers:
            rows = [r for row in layer.get("keys", {}).values() for r in row]
            for raw in [*rows, layer.get("knob_press")]:
                if raw is not None:
                    found.append(ActionRequest(raw["action"], dict(raw["params"])))
        found += [r for s in self.scenes for r in s.enter]
        return found

    def missing_actions(self, known: Iterable[str]) -> tuple[str, ...]:
        """Action ids used here that no installed plugin provides."""
        used = {r.action_id for r in self.requests()}
        used.update(a for s in self.scenes for a in actions_used(s))
        return tuple(sorted(used - set(known)))


def export_backup(backup: Backup) -> str:
    """Serialise to a self-describing JSON document."""
    document = {
        "format": FORMAT,
        "version": CURRENT_VERSION,
        "base": backup.base.to_json(),
        "scenes": [s.to_json() for s in backup.scenes],
        "bindings": {
            key: {"action": r.action_id, "params": dict(r.params)}
            for key, r in backup.bindings.items()
        },
        "preferences": dict(backup.preferences),
    }
    return json.dumps(document, indent=2, sort_keys=True)


def read_backup(text: str) -> Backup:
    """Parse ``text``, rejecting anything damaged rather than restoring part of it."""
    if len(text) > MAX_BYTES:
        raise BackupFormatError("The file is too large to be a Studio backup.")
    try:
        document = json.loads(text)
    except (ValueError, RecursionError) as exc:
        raise BackupFormatError("This is not valid JSON.") from exc
    if not isinstance(document, dict) or document.get("format") != FORMAT:
        raise BackupFormatError("This file is not a Studio backup.")
    version = document.get("version")
    if not isinstance(version, int) or version < 1:
        raise BackupFormatError("The backup has no valid version.")
    if version > CURRENT_VERSION:
        raise BackupFormatError("This backup was made by a newer Studio; please update Studio.")
    try:
        for part in ("base", "bindings", "preferences"):
            if not isinstance(document[part], dict):
                raise TypeError(f"{part} is not an object")
        if not isinstance(document["scenes"], list):
            raise TypeError("scenes is not a list")
        scenes = tuple(Scene.from_json(s) for s in document["scenes"])
        if len({s.id for s in scenes}) != len(scenes):
            raise ValueError("two scenes share an id")
        bindings = {
            _binding_key(str(key)): ActionRequest(
                str(raw["action"]), {str(k): str(v) for k, v in raw.get("params", {}).items()}
            )
            for key, raw in document["bindings"].items()
        }
        return Backup(
            Layer.from_json(document["base"]), scenes, bindings, dict(document["preferences"])
        )
    except (KeyError, TypeError, ValueError, AttributeError, OverflowError) as exc:
        raise BackupFormatError(f"The backup is damaged: {exc}") from exc


def _binding_key(key: str) -> str:
    parts = key.split("/")
    if len(parts) != 3 or not all(parts):
        raise ValueError(f"bad binding: {key}")
    InputKind(parts[2])
    return key
