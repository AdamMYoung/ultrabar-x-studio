"""View-model of the scene editor. Every change goes through ``SceneService`` (undoable)."""

from __future__ import annotations

import shlex
from collections.abc import Callable
from dataclasses import replace
from typing import Any

from PySide6.QtCore import Property, QObject, Signal, Slot

from ultrabarx_studio.app import Studio
from ultrabarx_studio.domain.models import ActionRequest
from ultrabarx_studio.domain.scenes import (
    LAYER_FIELDS,
    SCENE_TEMPLATES,
    TRIGGER_KINDS,
    Layer,
    Scene,
    resolve,
    validate_trigger,
)
from ultrabarx_studio.ui.params import parse_params


class SceneEditorViewModel(QObject):
    """Edits one selected scene."""

    changed = Signal()

    def __init__(self, studio: Studio, notify: Callable[[], None]) -> None:
        """``notify`` tells the UI that state changed (it ends up emitting :attr:`changed`)."""
        super().__init__()
        self._studio = studio
        self._notify = notify
        self._id = ""
        self._error = ""
        self._shown: tuple[dict[str, Any], str] = ({}, "")

    @Slot()
    def refresh(self) -> None:
        """Emit :attr:`changed` only if what the editor shows differs.

        Re-evaluating the bindings rebuilds the form, which would discard half-typed text,
        and app-wide updates arrive every few seconds.
        """
        shown = (self.scene, self._error)
        if shown != self._shown:
            self._shown = shown
            self.changed.emit()

    @Property(str, notify=changed)  # type: ignore[arg-type]
    def error(self) -> str:
        """Why the last change was refused, or empty."""
        return self._error

    @Property("QVariantList", constant=True)  # type: ignore[arg-type]
    def triggerKinds(self) -> list[str]:
        """Kinds a trigger can have."""
        return list(TRIGGER_KINDS)

    @Property("QVariantList", constant=True)  # type: ignore[arg-type]
    def templates(self) -> list[str]:
        """Starting points offered for a new scene."""
        return list(SCENE_TEMPLATES)

    @Property("QVariantMap", notify=changed)  # type: ignore[arg-type]
    def scene(self) -> dict[str, Any]:
        """The selected scene for display; empty when none is selected."""
        scene = self._selected()
        if scene is None:
            return {}
        layer = resolve(self._studio.scenes.base, scene)
        return {
            "id": scene.id,
            "name": scene.name,
            "hold": scene.hold_minutes,
            "fields": [
                {
                    "field": name,
                    "overridden": scene.overrides_field(name),
                    "value": _field_text(layer, name),
                    "editable": name != "keys",
                }
                for name in LAYER_FIELDS
            ],
            "triggers": [
                {"kind": t.kind, "value": t.value, "enabled": t.enabled} for t in scene.triggers
            ],
            "enter": [_request_text(r) for r in scene.enter],
        }

    @Slot(str, result="QVariantMap")
    def thumbnail(self, scene_id: str) -> dict[str, Any]:
        """What the bar would show for a scene (Base plus its overrides)."""
        scenes = {s.id: s for s in self._studio.scenes.scenes}
        layer = resolve(self._studio.scenes.base, scenes.get(scene_id))
        return {"slots": list(layer.slots), "face": layer.face, "knob": layer.knob_target}

    @Slot(str)
    def select(self, scene_id: str) -> None:
        """Choose which scene to edit."""
        self._id, self._error = scene_id, ""
        self._notify()

    @Slot(str, str)
    def create(self, template: str, name: str) -> None:
        """Add a scene from a template and select it."""
        source = SCENE_TEMPLATES.get(template, SCENE_TEMPLATES["blank"])
        name = name.strip() or self.tr("New scene")
        base = "-".join(name.lower().split())
        taken = {s.id for s in self._studio.scenes.scenes}
        scene_id, number = base, 2
        while scene_id in taken:
            scene_id, number = f"{base}-{number}", number + 1
        self._studio.scenes.add(replace(source, id=scene_id, name=name))
        self.select(scene_id)

    @Slot(str)
    def rename(self, name: str) -> None:
        """Give the scene a new, non-empty name."""
        self._change(lambda s: s.renamed(_required(name, self.tr("A scene needs a name."))))

    @Slot(int)
    def setHold(self, minutes: int) -> None:
        """Minimum minutes the scene stays once active."""
        self._change(lambda s: replace(s, hold_minutes=max(0, minutes)))

    @Slot(str)
    def override(self, field: str) -> None:
        """Start overriding a field, beginning with the Base value."""
        base = self._studio.scenes.base
        self._change(lambda s: s.with_override(field, getattr(base, field)))

    @Slot(str)
    def reset(self, field: str) -> None:
        """Inherit a field from the Base again."""
        self._change(lambda s: s.without_override(field))

    @Slot(str, str)
    def setValue(self, field: str, text: str) -> None:
        """Override ``slots``, ``face``, ``knob_target`` or ``knob_press`` from typed text.

        Slots are comma separated; a knob press is ``action-id key=value ...`` or empty.
        """

        def apply(scene: Scene) -> Scene:
            if field == "slots":
                return scene.with_override(
                    field, tuple(p.strip() for p in text.split(",") if p.strip())
                )
            if field == "knob_press":
                request = self._request(*_split_request(text)) if text.strip() else None
                return scene.with_override(field, request)
            if field not in ("face", "knob_target"):
                raise ValueError(self.tr("This setting cannot be typed."))
            return scene.with_override(
                field, _required(text, self.tr("This setting cannot be empty."))
            )

        self._change(apply)

    @Slot(str, str)
    def addTrigger(self, kind: str, value: str) -> None:
        """Add a trigger."""
        self._change(lambda s: replace(s, triggers=(*s.triggers, validate_trigger(kind, value))))

    @Slot(int, bool)
    def setTriggerEnabled(self, index: int, enabled: bool) -> None:
        """Turn one trigger on or off."""
        self._change(
            lambda s: replace(
                s,
                triggers=tuple(
                    replace(t, enabled=enabled) if i == index else t
                    for i, t in enumerate(s.triggers)
                ),
            )
        )

    @Slot(int)
    def removeTrigger(self, index: int) -> None:
        """Delete one trigger."""
        self._change(
            lambda s: replace(s, triggers=tuple(t for i, t in enumerate(s.triggers) if i != index))
        )

    @Slot(str, str)
    def addEnterAction(self, action_id: str, params_text: str) -> None:
        """Run an action whenever the scene becomes active."""
        self._change(lambda s: replace(s, enter=(*s.enter, self._request(action_id, params_text))))

    @Slot(int)
    def removeEnterAction(self, index: int) -> None:
        """Delete one enter action."""
        self._change(
            lambda s: replace(s, enter=tuple(a for i, a in enumerate(s.enter) if i != index))
        )

    def _request(self, action_id: str, params_text: str) -> ActionRequest:
        request = ActionRequest(action_id, parse_params(params_text))
        self._studio.action_registry.get(action_id)
        self._studio.action_registry.validate(request)
        return request

    def _selected(self) -> Scene | None:
        return next((s for s in self._studio.scenes.scenes if s.id == self._id), None)

    def _change(self, edit: Callable[[Scene], Scene]) -> None:
        scene = self._selected()
        if scene is None:
            return
        try:
            self._studio.scenes.update(edit(scene))
        except Exception as exc:
            self._error = str(exc)
        else:
            self._error = ""
        self._notify()


def _required(text: str, message: str) -> str:
    if not text.strip():
        raise ValueError(message)
    return text.strip()


def _split_request(text: str) -> tuple[str, str]:
    action_id, *rest = shlex.split(text)
    return action_id, shlex.join(rest)


def _request_text(request: ActionRequest | None) -> str:
    if request is None:
        return ""
    return shlex.join([request.action_id, *(f"{k}={v}" for k, v in request.params.items())])


def _field_text(layer: Layer, field: str) -> str:
    if field == "slots":
        return ", ".join(layer.slots)
    if field == "knob_press":
        return _request_text(layer.knob_press)
    if field == "keys":
        return str(sum(1 for row in layer.keys.values() for r in row if r is not None))
    return str(getattr(layer, field))
