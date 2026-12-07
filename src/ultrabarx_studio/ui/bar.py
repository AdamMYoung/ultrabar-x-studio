"""View-model of the Bar page: the preview, the inspector and the activity log."""

from __future__ import annotations

import shlex
import time
from collections.abc import Callable
from typing import Any

from PySide6.QtCore import Property, QDateTime, QLocale, QObject, QTimer, Signal, Slot

from ultrabarx_studio.app import Studio
from ultrabarx_studio.domain.events import (
    DeviceDisconnected,
    GestureHandled,
    MetricsSampled,
    ModulesChanged,
)
from ultrabarx_studio.domain.layout import CORE, arrange, move
from ultrabarx_studio.domain.models import (
    SCENE_ACTIONS,
    ActionRequest,
    InputEvent,
    InputKind,
    MetricSample,
    Module,
    ModuleKind,
)
from ultrabarx_studio.domain.scenes import (
    CORE_SLOTS,
    Layer,
    layer_request,
    resolve,
    with_key,
    with_slot,
)
from ultrabarx_studio.domain.widgets import CLOCK_WIDGETS
from ultrabarx_studio.ui.clock import clock_text, ms_to_next_minute
from ultrabarx_studio.ui.names import module_name, reading_name
from ultrabarx_studio.ui.params import parse_params

LOG_LENGTH = 20


DIAL_JOBS = {
    "volume": ("pc.volume_up", "pc.volume_down", "device"),
    "microphone": ("pc.mic_volume_up", "pc.mic_volume_down", "device"),
    "brightness": ("home_assistant.adjust_level", "home_assistant.adjust_level", "entity_id"),
    "scenes": ("scene.next", "scene.previous", ""),
}
"""Ready-made jobs for a dial: clockwise action, anticlockwise action, what it needs to act on."""


def dial_requests(mode: str, step: int, target: str) -> tuple[ActionRequest, ActionRequest]:
    """The clockwise and anticlockwise requests of a ready-made job."""
    cw, ccw, _ = DIAL_JOBS[mode]
    if mode == "brightness":
        return (
            ActionRequest(cw, {"entity_id": target, "step": str(step)}),
            ActionRequest(ccw, {"entity_id": target, "step": str(-step)}),
        )
    params = {"step": str(step)} if mode != "scenes" else {}
    if mode != "scenes" and target not in ("", "default"):
        params["device"] = target
    return ActionRequest(cw, dict(params)), ActionRequest(ccw, dict(params))


def dial_mode(cw: ActionRequest | None, ccw: ActionRequest | None) -> str:
    """Which job two bindings make up: a :data:`DIAL_JOBS` key, ``""`` or ``custom``."""
    if cw is None or ccw is None:
        return "" if cw is ccw else "custom"
    for mode, (up, down, needs) in DIAL_JOBS.items():
        if (cw.action_id, ccw.action_id) != (up, down):
            continue
        step = cw.params.get("step", "5")
        if not step.isdecimal() and needs:
            break
        expected = dial_requests(mode, int(step) if needs else 0, cw.params.get(needs, ""))
        if mode != "scenes" and expected[1].params != ccw.params:
            break  # the two directions differ: the user's own setup
        return mode
    return "custom"


class BarViewModel(QObject):
    """What the bar shows and the one item being edited.

    Edits go to the active scene, or to the Base when none is active. The preview changes with
    every metric sample, so it has its own signal and never disturbs the inspector.
    """

    previewChanged = Signal()
    inspectorChanged = Signal()
    activityChanged = Signal()
    touched = Signal(str)
    """A module's control was used: its serial."""

    def __init__(
        self,
        studio: Studio,
        notify: Callable[[], None],
        *,
        now: Callable[[], QDateTime] = QDateTime.currentDateTime,
    ) -> None:
        """``notify`` tells the rest of the UI that saved setups changed."""
        super().__init__()
        self._studio = studio
        self._notify = notify
        self._modules: tuple[Module, ...] = ()
        self._samples: tuple[MetricSample, ...] = ()
        self._activity: list[dict[str, Any]] = []
        self._selection: tuple[str, str, int] = ("", "", 0)  # kind, module serial, index
        self._error = ""
        self._pending_dial = ""
        self._shown: tuple[Any, Any] = (None, None)
        self._now = now
        self._minute = QTimer(self)
        self._minute.setSingleShot(True)
        self._minute.timeout.connect(self._tick)
        self._minute.start(ms_to_next_minute(now()))
        bus = studio.bus
        bus.subscribe(ModulesChanged, self._on_modules)
        bus.subscribe(DeviceDisconnected, self._on_disconnected)
        bus.subscribe(MetricsSampled, self._on_metrics)
        bus.subscribe(GestureHandled, self._on_gesture)

    @Slot()
    def refresh(self) -> None:
        """Re-read the setup, emitting only what actually differs (keeps half-typed text)."""
        preview = (self.context, self.slots, self.modules, self.coreIndex)
        inspector = self.inspector
        if preview != self._shown[0]:
            self.previewChanged.emit()
        if inspector != self._shown[1]:
            self.inspectorChanged.emit()
        self._shown = (preview, inspector)

    # --- preview ------------------------------------------------------------------------------
    @Property("QVariantMap", notify=previewChanged)  # type: ignore[arg-type]
    def context(self) -> dict[str, Any]:
        """Where edits go: ``{scene, name}``; ``scene`` is empty for the Base."""
        active = self._studio.scenes.active_id
        if active is None:
            return {"scene": "", "name": self.tr("Base")}
        return {"scene": active, "name": self._studio.scenes.get(active).name}

    @Property("QVariantList", notify=previewChanged)  # type: ignore[arg-type]
    def slots(self) -> list[dict[str, Any]]:
        """The Core's slots as ``{widget, name, value}``; ``value`` is the live reading if any."""
        widgets = self._studio.scenes.effective().slots
        readings = {s.key: f"{s.value:.0f}{s.unit}" for s in self._samples}
        rows = []
        for index in range(CORE_SLOTS):
            widget = widgets[index] if index < len(widgets) else ""
            name = self._reading_name(widget) if widget else ""
            if widget in CLOCK_WIDGETS:
                hours = str(self._studio.settings.get("ui", "clock_hours", "auto"))
                readings[widget] = clock_text(widget, self._now(), QLocale(), hours)
            rows.append({"widget": widget, "name": name, "value": readings.get(widget, "")})
        return rows

    @Property("QVariantList", notify=previewChanged)  # type: ignore[arg-type]
    def modules(self) -> list[dict[str, Any]]:
        """Attached modules, left to right: ``{serial, kind, name, online, keys, knob}``."""
        layer = self._studio.scenes.effective()
        rows = []
        for module in self._ordered():
            keys = [
                self._title(self._request_for(layer, module.serial, f"key{n}"))
                for n in range(1, module.capabilities.buttons + 1)
            ]
            knob = module.capabilities.has_knob
            rows.append(
                {
                    "serial": module.serial,
                    "kind": module.kind.value,
                    "name": module_name(module.kind),
                    "online": module.online,
                    "keys": keys,
                    "knob": self._dial_text(module.serial) if knob else "",
                    "hasKnob": knob,
                }
            )
        return rows

    @Property(int, notify=previewChanged)  # type: ignore[arg-type]
    def coreIndex(self) -> int:
        """How many of :attr:`modules` sit to the left of the Core."""
        return self._arrangement().index(CORE)

    @Slot(int)
    def moveModule(self, by: int) -> None:
        """Move the module being edited one place left (-1) or right (+1)."""
        kind, serial, _ = self._selection
        if kind not in ("key", "knob") or by not in (-1, 1):
            return
        present = [m.serial for m in self._modules]
        order = move(self._saved_order(), present, serial, by)
        self._studio.settings.set("layout", "order", order)
        self.refresh()
        self._notify()

    def _saved_order(self) -> list[str]:
        raw = self._studio.settings.get("layout", "order", [])
        return [str(item) for item in raw] if isinstance(raw, list) else []

    def _arrangement(self) -> list[str]:
        return arrange(self._saved_order(), [m.serial for m in self._modules])

    def _ordered(self) -> list[Module]:
        by_serial = {m.serial: m for m in self._modules}
        return [by_serial[s] for s in self._arrangement() if s != CORE]

    @Slot(str, result="QVariantMap")
    def miniature(self, scene_id: str) -> dict[str, Any]:
        """Which spots a scene (``""`` for the Base) would fill: ``{slots, modules}``."""
        scene = next((s for s in self._studio.scenes.scenes if s.id == scene_id), None)
        layer = resolve(self._studio.scenes.base, scene)

        def filled(serial: str, control: str) -> bool:
            event = _press(serial, control)
            return bool(layer_request(layer, event) or self._studio.controls.binding_for(event))

        slots = layer.slots
        return {
            "coreIndex": self.coreIndex,
            "slots": [i < len(slots) and bool(slots[i]) for i in range(CORE_SLOTS)],
            "modules": [
                {
                    "keys": [
                        filled(m.serial, f"key{n}") for n in range(1, m.capabilities.buttons + 1)
                    ],
                    "hasKnob": m.capabilities.has_knob,
                    "knob": m.capabilities.has_knob and self._turn_request(m.serial) is not None,
                }
                for m in self._ordered()
            ],
        }

    # --- inspector ----------------------------------------------------------------------------
    @Property("QVariantMap", notify=inspectorChanged)  # type: ignore[arg-type]
    def inspector(self) -> dict[str, Any]:
        """The selected item; empty when nothing is selected."""
        kind, serial, index = self._selection
        if not kind:
            return {}
        scene = self._studio.scenes.active_id
        layer = self._studio.scenes.effective()
        field = {"slot": "slots", "key": "keys"}.get(kind)
        row: dict[str, Any] = {
            "kind": kind,
            "serial": serial,
            "index": index,
            "scene": self.context["name"] if scene else "",
            "overridden": scene is not None
            and field is not None
            and self._studio.scenes.get(scene).overrides_field(field),
            "error": self._error,
        }
        shown = self._arrangement()
        if kind in ("key", "knob") and serial in shown:
            row["canMoveLeft"] = shown.index(serial) > 0
            row["canMoveRight"] = shown.index(serial) < len(shown) - 1
        if kind == "slot":
            widget = layer.slots[index] if index < len(layer.slots) else ""
            keys = {s.key for s in self._samples} | ({widget} - {""}) | set(CLOCK_WIDGETS)
            choices = sorted(keys, key=lambda k: self._reading_name(k).casefold())
            return {
                **row,
                "title": self.tr("Core slot {}").format(index + 1),
                "widget": widget,
                "choices": ["", *choices],
                "choiceNames": [self.tr("Nothing"), *map(self._reading_name, choices)],
            }
        module = next((m for m in self._modules if m.serial == serial), None)
        name = module_name(module.kind) if module else serial
        if kind == "knob":
            return {**row, "title": self.tr("{} dial").format(name), **self._dial_row(serial)}
        request = self._request_for(layer, serial, f"key{index + 1}")
        if module is not None and module.kind is ModuleKind.DOT_KEY:
            dot = (self.tr("tall key"), self.tr("bottom key"), self.tr("top key"))
            title = f"{name} {dot[index]}"
        elif module is not None and module.capabilities.has_knob:
            title = self.tr("{} key").format(name)
        else:
            title = self.tr("{} key {}").format(name, index + 1)
        return {
            **row,
            "title": title,
            "action": request.action_id if request else "",
            "params": shlex.join(f"{k}={v}" for k, v in request.params.items()) if request else "",
        }

    @Slot(str, str, int)
    def select(self, kind: str, serial: str, index: int) -> None:
        """Choose a ``slot``, ``key`` or ``knob`` to edit."""
        self._selection, self._error = (kind, serial, index), ""
        self._pending_dial = ""
        self.refresh()

    @Slot(str)
    def setWidget(self, widget: str) -> None:
        """Put a metric in the selected slot (empty clears it)."""
        kind, _, index = self._selection
        if kind != "slot":
            return
        layer = self._studio.scenes.effective()
        self._apply(lambda: self._studio.scenes.set_field("slots", with_slot(layer, index, widget)))

    @Slot(str, str)
    def setAction(self, action_id: str, params_text: str) -> None:
        """Give the selected key an action (empty id removes it)."""
        kind, serial, index = self._selection
        if kind != "key":
            return

        def apply() -> None:
            request = None
            if action_id:
                request = ActionRequest(action_id, parse_params(params_text))
                self._studio.action_registry.get(action_id)
                self._studio.action_registry.validate(request)
            scenes = self._studio.scenes
            if scenes.active_id is None:  # the Base's presses are the ordinary bindings
                event = _press(serial, f"key{index + 1}")
                if request is None:
                    self._studio.controls.unbind(event)
                else:
                    self._studio.controls.bind(event, request)
            else:
                bound = self._studio.controls.binding_for(_press(serial, f"key{index + 1}"))
                if (
                    bound is not None
                    and request is not None
                    and bound.action_id.startswith(SCENE_ACTIONS)
                    and not request.action_id.startswith(SCENE_ACTIONS)
                ):
                    raise ValueError(
                        self.tr(
                            "This key switches scenes in the Base, so a scene can only give it "
                            "another scene action."
                        )
                    )
                scenes.set_field("keys", with_key(scenes.effective(), serial, index, request))

        self._apply(apply)

    @Slot()
    def resetToBase(self) -> None:
        """Let the active scene follow the Base again for the selected kind of setting."""
        field = {"slot": "slots", "key": "keys"}.get(self._selection[0])
        if field:
            self._apply(lambda: self._studio.scenes.reset_field(field))

    # --- activity -----------------------------------------------------------------------------
    @Property("QVariantList", notify=activityChanged)  # type: ignore[arg-type]
    def activity(self) -> list[dict[str, Any]]:
        """Newest first: ``{time, control, result, failed}``."""
        return self._activity

    # --- helpers ------------------------------------------------------------------------------
    def _apply(self, change: Callable[[], None]) -> None:
        try:
            change()
        except Exception as exc:
            self._error = str(exc)
        else:
            self._error = ""
        self._notify()
        self.refresh()

    def _request_for(self, layer: Layer, serial: str, control: str) -> ActionRequest | None:
        event = _press(serial, control)
        return self._studio.controls.resolve(event)

    def _turns(self, serial: str) -> tuple[ActionRequest | None, ActionRequest | None]:
        cw, ccw = (
            self._studio.controls.binding_for(InputEvent(serial, "knob", kind))
            for kind in (InputKind.TURN_CW, InputKind.TURN_CCW)
        )
        return cw, ccw

    def _dial_mode(self, serial: str) -> str:
        return dial_mode(*self._turns(serial))

    def _dial_jobs(self) -> list[str]:
        """The jobs whose actions are available."""
        available = {a.id for a in self._studio.action_registry.all()}
        return [m for m, (up, down, _) in DIAL_JOBS.items() if {up, down} <= available]

    def _dial_row(self, serial: str) -> dict[str, Any]:
        names = {
            "volume": self.tr("Changes the PC volume"),
            "microphone": self.tr("Changes the microphone level"),
            "brightness": self.tr("Dims a light"),
            "scenes": self.tr("Switches scenes"),
        }
        cw, _ = self._turns(serial)
        mode = self._pending_dial or self._dial_mode(serial)
        needs = DIAL_JOBS[mode][2] if mode in DIAL_JOBS else ""
        saved = cw.params if cw and not self._pending_dial else {}
        step = saved.get("step", "")
        return {
            "dial": mode,
            "jobs": [{"id": "", "name": self.tr("Does nothing")}]
            + [{"id": m, "name": names[m]} for m in self._dial_jobs()],
            "step": int(step) if step.isdecimal() else 5,
            "targetParam": needs,
            "targetAction": DIAL_JOBS[mode][0] if needs else "",
            "target": saved.get(needs, "default" if needs == "device" else ""),
        }

    @Slot(str, int)
    @Slot(str, int, str)
    def setDial(self, mode: str, step: int, target: str = "") -> None:
        """Give the selected dial a job, binding both directions (``""`` clears them)."""
        kind, serial, _ = self._selection
        if kind != "knob" or (mode and mode not in DIAL_JOBS):
            return
        self._pending_dial = ""
        if mode and DIAL_JOBS[mode][2] == "entity_id" and not target:
            self._pending_dial = mode  # nothing to bind until a light is picked
            self.refresh()
            return

        def apply() -> None:
            events = [
                InputEvent(serial, "knob", k) for k in (InputKind.TURN_CW, InputKind.TURN_CCW)
            ]
            if not mode:
                for event in events:
                    self._studio.controls.unbind(event)
                return
            requests = dial_requests(mode, step, target)
            for request in requests:  # check both before changing either
                self._studio.action_registry.get(request.action_id)
                self._studio.action_registry.validate(request)
            for event, request in zip(events, requests, strict=True):
                self._studio.controls.bind(event, request)

        self._apply(apply)

    def _turn_request(self, serial: str) -> ActionRequest | None:
        events = (InputEvent(serial, "knob", k) for k in (InputKind.TURN_CW, InputKind.TURN_CCW))
        found = (self._studio.controls.binding_for(event) for event in events)
        return next((request for request in found if request is not None), None)

    def _dial_text(self, serial: str) -> str:
        names = {
            "volume": self.tr("Volume"),
            "microphone": self.tr("Microphone"),
            "brightness": self.tr("Brightness"),
            "scenes": self.tr("Scenes"),
        }
        return names.get(self._dial_mode(serial)) or self._title(self._turn_request(serial))

    def _title(self, request: ActionRequest | None) -> str:
        if request is None:
            return ""
        try:
            return self._studio.action_registry.describe(request)
        except Exception:  # its plugin is not loaded
            return request.action_id

    def _on_modules(self, event: ModulesChanged) -> None:
        self._modules = tuple(event.modules)
        self.refresh()

    def _on_disconnected(self, _: DeviceDisconnected) -> None:
        self._modules = ()
        if self._selection[0] in ("key", "knob"):
            self._selection = ("", "", 0)
        self.refresh()

    def _tick(self) -> None:
        self.refresh()
        self._minute.start(ms_to_next_minute(self._now()))

    def _reading_name(self, key: str) -> str:
        supplied = next((s.name for s in self._samples if s.key == key), "")
        return reading_name(key, supplied)

    def _on_metrics(self, event: MetricsSampled) -> None:
        self._samples = event.samples
        self.refresh()

    def _on_gesture(self, handled: GestureHandled) -> None:
        event = handled.event
        self.touched.emit(event.module_serial)
        module = next((m for m in self._modules if m.serial == event.module_serial), None)
        name = module_name(module.kind) if module else event.module_serial
        if not handled.action_id:
            result = self.tr("nothing bound")
        elif handled.error:
            result = self.tr("{} failed: {}").format(handled.action_id, handled.error)
        else:
            result = self._title(ActionRequest(handled.action_id))
        row = {
            "time": time.strftime("%H:%M:%S"),
            "control": f"{name} · {event.control} · {event.kind.value.replace('_', ' ')}",
            "result": result,
            "failed": bool(handled.error),
        }
        self._activity = [row, *self._activity][:LOG_LENGTH]
        self.activityChanged.emit()


def _press(serial: str, control: str) -> InputEvent:
    return InputEvent(serial, control, InputKind.PRESS)
