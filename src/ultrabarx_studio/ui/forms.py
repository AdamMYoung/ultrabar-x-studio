"""Action parameters as form fields: a list, a number or a text box per parameter."""

from __future__ import annotations

import asyncio
import shlex
from collections.abc import Sequence
from typing import Any

from PySide6.QtCore import QObject, Signal, Slot

from ultrabarx_studio.app import Studio
from ultrabarx_studio.domain.errors import ActionError
from ultrabarx_studio.domain.models import ParamSpec
from ultrabarx_studio.ui.params import parse_params


def field_for(spec: ParamSpec, value: str, suggested: Sequence[str]) -> dict[str, Any]:
    """How to show one parameter holding ``value`` (the spec's default when empty)."""
    value = value or spec.default
    options = list(spec.choices or dict.fromkeys([*spec.presets, *suggested]))
    closed = bool(spec.choices) or spec.kind == "choice"
    kind = "text"
    if spec.kind == "number" and (not value or value.lstrip("-").isdecimal()):
        kind = "number"
        value = value or str(spec.minimum)
    elif options:
        kind = "list"
        if closed and value and value not in options:
            options.append(value)  # keep what is saved even if it is no longer offered
    return {
        "name": spec.name,
        "label": spec.label or spec.name,
        "help": spec.help,
        "type": kind,
        "value": value,
        "options": options,
        "other": kind == "list" and not closed,
        "secret": spec.secret,
        "minimum": spec.minimum,
        "maximum": spec.maximum,
    }


class FormsViewModel(QObject):
    """Describes an action's parameters to ``ParamForm.qml`` and reads the answers back."""

    suggested = Signal(str)
    """Choices for this action id have arrived."""

    def __init__(self, studio: Studio) -> None:
        """Nothing is fetched until a form asks."""
        super().__init__()
        self._studio = studio
        self._suggestions: dict[tuple[str, str], list[str]] = {}
        self._tasks: set[asyncio.Task[None]] = set()

    @Slot(str, str, result="QVariantList")
    def fields(self, action_id: str, params_text: str) -> list[dict[str, Any]]:
        """One field per declared parameter, filled from ``params_text``."""
        registry = self._studio.action_registry
        try:
            specs = registry.params_for(action_id) if action_id else ()
            current = parse_params(params_text)
        except (ActionError, ValueError):  # plugin not loaded, or a damaged saved value
            return []
        rows = []
        for spec in specs:
            found = self._suggestions.get((action_id, spec.name), [])
            row = field_for(spec, current.get(spec.name, ""), found)
            row["labels"] = [registry.label(action_id, spec.name, v) for v in row["options"]]
            rows.append(row)
        return rows

    @Slot("QVariantMap", result=str)
    def text(self, values: dict[str, Any]) -> str:
        """The answers in the form bindings are saved from; empty ones are left out."""
        return shlex.join(f"{name}={value}" for name, value in values.items() if value != "")

    @Slot(str)
    def request(self, action_id: str) -> None:
        """Fetch the action's suggestions in the background."""
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:  # the window is still being built
            return
        task = loop.create_task(self.load(action_id))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def load(self, action_id: str) -> None:
        """Awaitable form of :meth:`request`; signals only when something changed."""
        registry = self._studio.action_registry
        try:
            specs = registry.params_for(action_id) if action_id else ()
        except ActionError:
            return
        changed = False
        for spec in specs:
            found = await registry.suggestions(action_id, spec.name)
            changed |= found != self._suggestions.get((action_id, spec.name), [])
            self._suggestions[action_id, spec.name] = found
        if changed:
            self.suggested.emit(action_id)
