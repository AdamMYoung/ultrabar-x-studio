"""QObject view-model exposing application state to QML. No business logic lives here."""

from __future__ import annotations

import asyncio
from collections.abc import Coroutine
from typing import Any

import structlog
from PySide6.QtCore import Property, QObject, Signal, Slot

from ultrabarx_studio.app import Studio
from ultrabarx_studio.domain.events import (
    DeviceConnected,
    DeviceDisconnected,
    MetricsSampled,
    ModulesChanged,
    SceneChanged,
)
from ultrabarx_studio.domain.models import ActionRequest, Module
from ultrabarx_studio.ui.params import parse_params

PAGES = ("Device", "Metrics", "Actions", "Plugins")
"""Page names in navigation order; Main.qml reads them from here."""

_log = structlog.get_logger(__name__)


class StudioViewModel(QObject):
    """What the QML pages bind to; every user intent forwards to an application service."""

    changed = Signal()

    def __init__(self, studio: Studio) -> None:
        """Subscribe to the event bus."""
        super().__init__()
        self._studio = studio
        self._connected = False
        self._status = "Not connected"
        self._modules: list[dict[str, Any]] = []
        self._metrics: list[dict[str, Any]] = []
        self._plugins: list[dict[str, Any]] = []
        self._actions: list[dict[str, Any]] = []
        self._action_result = ""
        self._tasks: set[asyncio.Future[None]] = set()
        bus = studio.bus
        bus.subscribe(DeviceConnected, self._on_connected)
        bus.subscribe(DeviceDisconnected, self._on_disconnected)
        bus.subscribe(ModulesChanged, self._on_modules)
        bus.subscribe(MetricsSampled, self._on_metrics)
        bus.subscribe(SceneChanged, self._on_scene)

    # --- properties QML reads ---------------------------------------------------------
    @Property("QVariantList", constant=True)  # type: ignore[arg-type]
    def pages(self) -> list[str]:
        """Page names in navigation order."""
        return list(PAGES)

    @Property(bool, notify=changed)  # type: ignore[arg-type]
    def connected(self) -> bool:
        """True while a Core is connected."""
        return self._connected

    @Property(str, notify=changed)  # type: ignore[arg-type]
    def status(self) -> str:
        """Human text for the connection state or the last error."""
        return self._status

    @Property("QVariantList", notify=changed)  # type: ignore[arg-type]
    def modules(self) -> list[dict[str, Any]]:
        """Attached modules as ``{name, serial, online}`` rows."""
        return self._modules

    @Property("QVariantList", notify=changed)  # type: ignore[arg-type]
    def metrics(self) -> list[dict[str, Any]]:
        """Latest readings as ``{key, value}`` rows."""
        return self._metrics

    @Property("QVariantList", notify=changed)  # type: ignore[arg-type]
    def plugins(self) -> list[dict[str, Any]]:
        """Plugin statuses as ``{name, version, running, detail}`` rows."""
        return self._plugins

    @Property("QVariantList", notify=changed)  # type: ignore[arg-type]
    def actions(self) -> list[dict[str, Any]]:
        """Runnable actions as ``{id, title, params}`` rows (``params`` lists parameter specs)."""
        return self._actions

    @Property(str, notify=changed)  # type: ignore[arg-type]
    def actionResult(self) -> str:
        """Outcome of the last action run from the Actions page."""
        return self._action_result

    @Property("QVariantList", notify=changed)  # type: ignore[arg-type]
    def scenes(self) -> list[dict[str, Any]]:
        """Scenes as ``{id, name, active}`` rows; the Base is first with an empty id."""
        active = self._studio.scenes.active_id
        rows = [{"id": "", "name": "Base", "active": active is None}]
        rows += [
            {"id": s.id, "name": s.name, "active": s.id == active}
            for s in self._studio.scenes.scenes
        ]
        return rows

    @Property(bool, notify=changed)  # type: ignore[arg-type]
    def previewing(self) -> bool:
        """True while a scene is being previewed and will revert on its own."""
        return self._studio.scenes.previewing

    @Property("QVariantList", notify=changed)  # type: ignore[arg-type]
    def commands(self) -> list[dict[str, str]]:
        """Command bar entries: pages, scenes and actions as ``{kind, id, title}``."""
        rows = [{"kind": "page", "id": str(i), "title": f"Go to {n}"} for i, n in enumerate(PAGES)]
        rows += [
            {"kind": "scene", "id": s["id"], "title": f"Scene: {s['name']}"} for s in self.scenes
        ]
        rows += [{"kind": "action", "id": a["id"], "title": a["title"]} for a in self._actions]
        return rows

    # --- intents QML calls ----------------------------------------------------------------
    @Slot()
    def connectDevice(self) -> None:
        """Discover and connect to the first Core found."""
        self._spawn(self.connect_device())

    @Slot()
    def disconnectDevice(self) -> None:
        """Disconnect from the Core."""
        self._spawn(self.disconnect_device())

    @Slot(str)
    def activateScene(self, scene_id: str) -> None:
        """Make a scene active (empty id means the Base)."""
        self._spawn(self.activate_scene(scene_id))

    @Slot()
    def keepPreview(self) -> None:
        """Keep the previewed scene."""
        self._spawn(self._studio.scenes.keep_preview())

    @Slot()
    def revertPreview(self) -> None:
        """Go back to the scene that was active before the preview."""
        self._spawn(self._studio.scenes.revert_preview())

    async def activate_scene(self, scene_id: str) -> None:
        """Awaitable form of :meth:`activateScene`."""
        try:
            await self._studio.scenes.activate(scene_id or None)
        except Exception as exc:
            _log.exception("scene_failed")
            self._set_status(f"Could not switch scene: {exc}")

    @Slot(str, str)
    def runAction(self, action_id: str, params_text: str) -> None:
        """Run an action with ``key=value`` parameters typed by the user."""
        self._spawn(self.run_action(action_id, params_text))

    async def run_action(self, action_id: str, params_text: str) -> None:
        """Awaitable form of :meth:`runAction`."""
        try:
            request = ActionRequest(action_id, parse_params(params_text))
            await self._studio.controls.run(request)
        except Exception as exc:
            self._action_result = f"Failed: {exc}"
        else:
            self._action_result = f"Ran {action_id}"
        self.changed.emit()

    def _spawn(self, coro: Coroutine[Any, Any, None]) -> None:
        task = asyncio.ensure_future(coro)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def connect_device(self) -> None:
        """Awaitable form of :meth:`connectDevice` (also used by tests)."""
        try:
            devices = await self._studio.devices.discover()
            if not devices:
                self._set_status("No devices found")
                return
            await self._studio.devices.connect(devices[0])
        except Exception as exc:
            _log.exception("connect_failed")
            self._set_status(f"Could not connect: {exc}")

    async def disconnect_device(self) -> None:
        """Awaitable form of :meth:`disconnectDevice`."""
        try:
            await self._studio.devices.disconnect()
        except Exception as exc:
            _log.exception("disconnect_failed")
            self._set_status(f"Could not disconnect: {exc}")

    def refresh_plugins(self) -> None:
        """Re-read plugin statuses (they change only when plugins start or stop)."""
        self._plugins = [
            {"name": s.name, "version": s.version, "running": s.running, "detail": s.detail}
            for s in self._studio.plugins.statuses()
        ]
        self._actions = [
            {
                "id": a.id,
                "title": a.title,
                "params": ", ".join(p.name for p in self._studio.action_registry.params_for(a.id)),
            }
            for a in self._studio.action_registry.all()
        ]
        self.changed.emit()

    # --- event handlers -----------------------------------------------------------------------
    def _set_status(self, text: str) -> None:
        self._status = text
        self.changed.emit()

    def _on_scene(self, _: SceneChanged) -> None:
        self.changed.emit()

    def _on_connected(self, event: DeviceConnected) -> None:
        self._connected = True
        self._set_status(f"Connected to {event.device.name}")

    def _on_disconnected(self, _: DeviceDisconnected) -> None:
        self._connected = False
        self._modules = []
        self._set_status("Not connected")

    def _on_modules(self, event: ModulesChanged) -> None:
        self._modules = [_module_row(m) for m in event.modules]
        self.changed.emit()

    def _on_metrics(self, event: MetricsSampled) -> None:
        self._metrics = [{"key": s.key, "value": f"{s.value:.1f}{s.unit}"} for s in event.samples]
        self.changed.emit()


def _module_row(module: Module) -> dict[str, Any]:
    return {
        "name": module.kind.value.replace("_", " ").title(),
        "serial": module.serial,
        "online": module.online,
    }
