"""Scenes: named setups stored as overrides on top of a Base layer."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Any

from ultrabarx_studio.domain.models import ActionRequest, InputEvent, InputKind

LAYER_FIELDS = ("slots", "face", "keys", "knob_target", "knob_press")
"""Every setting a scene may override; also the order they appear in the UI."""


def _request_to_json(request: ActionRequest | None) -> dict[str, Any] | None:
    return (
        None if request is None else {"action": request.action_id, "params": dict(request.params)}
    )


def _request_from_json(data: dict[str, Any] | None) -> ActionRequest | None:
    if data is None:
        return None
    return ActionRequest(
        str(data["action"]), {str(k): str(v) for k, v in data.get("params", {}).items()}
    )


@dataclass(frozen=True, slots=True)
class Layer:
    """A complete setup. The Base is a Layer; a scene resolves to one."""

    slots: tuple[str, ...] = ()
    """Widget id per CoreBar slot, left to right."""
    face: str = "clock"
    """VivoCube face id."""
    keys: dict[str, tuple[ActionRequest | None, ...]] = field(default_factory=dict)
    """Module serial -> action bound to each key."""
    knob_target: str = "none"
    """What turning the knob controls (an id such as ``volume``)."""
    knob_press: ActionRequest | None = None

    def to_json(self) -> dict[str, Any]:
        """Plain-JSON form."""
        return {
            "slots": list(self.slots),
            "face": self.face,
            "keys": {k: [_request_to_json(r) for r in v] for k, v in self.keys.items()},
            "knob_target": self.knob_target,
            "knob_press": _request_to_json(self.knob_press),
        }

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> Layer:
        """Inverse of :meth:`to_json`; missing fields take defaults."""
        return cls(**_decode(data))


def _decode(data: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    if "slots" in data:
        out["slots"] = tuple(str(s) for s in data["slots"])
    if "face" in data:
        out["face"] = str(data["face"])
    if "keys" in data:
        out["keys"] = {
            str(k): tuple(_request_from_json(r) for r in v) for k, v in data["keys"].items()
        }
    if "knob_target" in data:
        out["knob_target"] = str(data["knob_target"])
    if "knob_press" in data:
        out["knob_press"] = _request_from_json(data["knob_press"])
    return out


TRIGGER_KINDS = ("app", "presence", "time", "ha", "key")
"""Ways a scene can start by itself (``manual`` needs no trigger)."""


@dataclass(frozen=True, slots=True)
class Trigger:
    """One reason a scene should activate, e.g. ``app`` = ``code`` (the focused program)."""

    kind: str
    value: str
    enabled: bool = True

    def matches(self, context: dict[str, str]) -> bool:
        """True when enabled and the current ``context`` has the same value for this kind."""
        current = context.get(self.kind)
        return self.enabled and current is not None and current.lower() == self.value.lower()

    def to_json(self) -> dict[str, Any]:
        """Plain-JSON form."""
        return {"kind": self.kind, "value": self.value, "enabled": self.enabled}

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> Trigger:
        """Inverse of :meth:`to_json`; an unknown kind is rejected."""
        kind = str(data["kind"])
        if kind not in TRIGGER_KINDS:
            raise ValueError(f"Unknown trigger kind: {kind!r}")
        return cls(kind, str(data["value"]), bool(data.get("enabled", True)))


@dataclass(frozen=True, slots=True)
class Scene:
    """A named set of overrides; anything not overridden follows the Base."""

    id: str
    name: str
    overrides: dict[str, Any] = field(default_factory=dict)
    """Only the fields (from :data:`LAYER_FIELDS`) this scene changes."""
    enter: tuple[ActionRequest, ...] = ()
    """Actions to run each time the scene becomes active."""
    triggers: tuple[Trigger, ...] = ()
    """Any enabled trigger that matches can start the scene."""
    hold_minutes: int = 0
    """Minimum time the scene stays active before a trigger may switch away from it."""

    def overrides_field(self, name: str) -> bool:
        """True if this scene sets ``name`` itself instead of inheriting it."""
        return name in self.overrides

    def with_override(self, name: str, value: Any) -> Scene:
        """Return a copy that overrides ``name``."""
        _check_field(name)
        return replace(self, overrides={**self.overrides, name: value})

    def without_override(self, name: str) -> Scene:
        """Return a copy that inherits ``name`` from the Base again."""
        _check_field(name)
        return replace(self, overrides={k: v for k, v in self.overrides.items() if k != name})

    def renamed(self, name: str) -> Scene:
        """Return a copy with a new name."""
        return replace(self, name=name)

    def to_json(self) -> dict[str, Any]:
        """Plain-JSON form (only the overridden fields are written)."""
        full = replace(Layer(), **self.overrides).to_json()
        return {
            "id": self.id,
            "name": self.name,
            "overrides": {k: full[k] for k in self.overrides},
            "enter": [_request_to_json(r) for r in self.enter],
            "triggers": [x.to_json() for x in self.triggers],
            "hold_minutes": self.hold_minutes,
        }

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> Scene:
        """Inverse of :meth:`to_json`; unknown fields are rejected."""
        raw = data.get("overrides", {})
        for name in raw:
            _check_field(name)
        enter = tuple(
            r for r in (_request_from_json(x) for x in data.get("enter", [])) if r is not None
        )
        triggers = tuple(Trigger.from_json(x) for x in data.get("triggers", []))
        return cls(
            str(data["id"]),
            str(data["name"]),
            _decode(raw),
            enter,
            triggers,
            int(data.get("hold_minutes", 0)),
        )


def _check_field(name: str) -> None:
    if name not in LAYER_FIELDS:
        raise ValueError(f"Unknown scene setting: {name!r}")


CORE_SLOTS = 3
"""Widget slots on the Core's screen."""


def with_slot(layer: Layer, index: int, widget: str) -> tuple[str, ...]:
    """The layer's slots with one position set (empty string clears it)."""
    slots = [*layer.slots, *[""] * CORE_SLOTS][: max(CORE_SLOTS, len(layer.slots))]
    slots[index] = widget
    return tuple(slots)


def with_key(
    layer: Layer, serial: str, index: int, request: ActionRequest | None
) -> dict[str, tuple[ActionRequest | None, ...]]:
    """The layer's keys with one key of one module set (``None`` leaves it to the binding)."""
    row = list(layer.keys.get(serial, ()))
    row += [None] * (index + 1 - len(row))
    row[index] = request
    return {**layer.keys, serial: tuple(row)}


def layer_request(layer: Layer, event: InputEvent) -> ActionRequest | None:
    """The action a layer gives a gesture, or ``None`` to use the ordinary binding.

    Layers only cover single presses: of ``keyN`` and of the knob.
    """
    if event.kind is not InputKind.PRESS:
        return None
    if event.control == "knob":
        return layer.knob_press
    number = event.control.removeprefix("key")
    if not number.isdigit():
        return None
    row = layer.keys.get(event.module_serial, ())
    index = int(number) - 1
    return row[index] if 0 <= index < len(row) else None


def resolve(base: Layer, scene: Scene | None) -> Layer:
    """The effective layer: Base with the scene's overrides applied (``None`` means Base)."""
    return base if scene is None else replace(base, **scene.overrides)


def capture(base: Layer, current: Layer, scene_id: str, name: str) -> Scene:
    """Make a scene holding only the fields where ``current`` differs from ``base``."""
    changed = {
        f: getattr(current, f) for f in LAYER_FIELDS if getattr(current, f) != getattr(base, f)
    }
    return Scene(scene_id, name, changed)


SCENE_TEMPLATES: dict[str, Scene] = {
    "blank": Scene("", ""),
    "focus": Scene("", "", {"knob_target": "volume"}),
    "monitoring": Scene("", "", {"slots": ("cpu.usage", "memory.usage")}),
}
"""Starting points for a new scene; ids and names are filled in by the caller."""


def validate_trigger(kind: str, value: str) -> Trigger:
    """A trigger from user input; raises ``ValueError`` with a message worth showing."""
    value = value.strip()
    if kind not in TRIGGER_KINDS:
        raise ValueError(f"Unknown trigger kind: {kind!r}")
    if not value:
        raise ValueError("A trigger needs a value.")
    if kind == "time":
        hours, separator, minutes = value.partition(":")
        if not (
            separator
            and len(minutes) == 2
            and hours.isdigit()
            and minutes.isdigit()
            and int(hours) < 24
            and int(minutes) < 60
        ):
            raise ValueError("Time must look like 07:30.")
    return Trigger(kind, value)
