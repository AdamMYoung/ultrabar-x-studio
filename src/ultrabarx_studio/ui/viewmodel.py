"""QObject view-model exposing application state to QML. No business logic lives here."""

from __future__ import annotations

import asyncio
import shlex
from collections.abc import Coroutine
from dataclasses import replace
from typing import Any

import structlog
from PySide6.QtCore import QT_TRANSLATE_NOOP, Property, QObject, Signal, Slot

from ultrabarx_studio import __version__
from ultrabarx_studio.app import Studio
from ultrabarx_studio.application.integration_usage import Usage, usage_of
from ultrabarx_studio.application.plugin_host import PluginStatus
from ultrabarx_studio.domain.errors import ActionError
from ultrabarx_studio.domain.events import (
    ConnectionState,
    ConnectionStateChanged,
    DeviceConnected,
    DeviceDisconnected,
    MetricsSampled,
    ModulesChanged,
    SceneChanged,
    UpdateAvailable,
)
from ultrabarx_studio.domain.models import (
    ActionRequest,
    DeviceInfo,
    InputEvent,
    InputKind,
    InstallChannel,
    IntegrationStatus,
    MetricSample,
    Module,
    controls_for,
)
from ultrabarx_studio.domain.scenes import LAYER_FIELDS, Scene
from ultrabarx_studio.ui.names import module_name, reading_name
from ultrabarx_studio.ui.params import parse_params

PLANNED = ("Philips Hue", "Sonos", "Spotify", "OBS Studio")
"""Services Studio does not support yet; listed so nobody assumes it does."""

PAGES = (
    ("bar", QT_TRANSLATE_NOOP("StudioViewModel", "Bar")),
    ("scenes", QT_TRANSLATE_NOOP("StudioViewModel", "Scenes")),
    ("automate", QT_TRANSLATE_NOOP("StudioViewModel", "Automate")),
    ("integrations", QT_TRANSLATE_NOOP("StudioViewModel", "Integrations")),
    ("library", QT_TRANSLATE_NOOP("StudioViewModel", "Library")),
    ("monitor", QT_TRANSLATE_NOOP("StudioViewModel", "Monitor")),
    ("device", QT_TRANSLATE_NOOP("StudioViewModel", "Device")),
    ("settings", QT_TRANSLATE_NOOP("StudioViewModel", "Settings")),
)
"""``(key, name)`` in navigation order; Main.qml's StackLayout follows the same order."""

_log = structlog.get_logger(__name__)


class StudioViewModel(QObject):
    """What the QML pages bind to; every user intent forwards to an application service."""

    changed = Signal()
    metricsChanged = Signal()
    """Only the readings moved. Kept apart from :attr:`changed`, which rebuilds open forms."""
    actionsChanged = Signal()
    captured = Signal(int)
    """A control was touched; the argument is its row in ``bindableControls``."""

    def __init__(self, studio: Studio) -> None:
        """Subscribe to the event bus."""
        super().__init__()
        self._studio = studio
        self._connected = False
        self._status = self.tr("Not connected")
        self._modules: list[dict[str, Any]] = []
        self._metrics: list[dict[str, Any]] = []
        self._samples: tuple[MetricSample, ...] = ()
        self._device_name = ""
        self._device: DeviceInfo | None = None
        self._connecting = False
        self._connect_failed = False
        self._found: list[DeviceInfo] = []
        self._searched = False
        self._checking = False
        self._update_failed = False
        self._reconnecting = False
        self._plugins: list[dict[str, Any]] = []
        self._actions: list[dict[str, Any]] = []
        self._health: list[dict[str, Any]] = []
        self._action_result = ""
        self._simulation = ""
        self._binding_status = ""
        self._captured = -1
        self._integration_status = ""
        self._integration_busy = False
        self._integration_failed = False
        self._binding_failed = False
        self._action_failed = False
        self._resources: list[dict[str, Any]] = []
        self._resources_state = "idle"
        self._capturing = False
        self._suggestions: dict[str, list[str]] = {}
        self._suggestion_labels: dict[str, list[str]] = {}
        self._kinds: dict[str, Module] = {}
        self._update_status = ""
        self._tasks: set[asyncio.Future[None]] = set()
        bus = studio.bus
        self.changed.connect(self.metricsChanged)  # pins and alert levels redraw tiles
        bus.subscribe(DeviceConnected, self._on_connected)
        bus.subscribe(DeviceDisconnected, self._on_disconnected)
        bus.subscribe(ConnectionStateChanged, self._on_state)
        bus.subscribe(ModulesChanged, self._on_modules)
        bus.subscribe(MetricsSampled, self._on_metrics)
        bus.subscribe(SceneChanged, self._on_scene)
        bus.subscribe(UpdateAvailable, self._on_update)

    # --- properties QML reads ---------------------------------------------------------
    @Property("QVariantList", constant=True)  # type: ignore[arg-type]
    def pages(self) -> list[str]:
        """Page names in navigation order."""
        return [self.tr(name) for _, name in PAGES]

    @Property("QVariantList", constant=True)  # type: ignore[arg-type]
    def pageKeys(self) -> list[str]:
        """Stable ids of the pages, in the same order."""
        return [key for key, _ in PAGES]

    @Property(str, notify=changed)  # type: ignore[arg-type]
    def deviceName(self) -> str:
        """Name of the connected Core, or empty."""
        return self._device_name

    @Property(bool, constant=True)  # type: ignore[arg-type]
    def demoDevice(self) -> bool:
        """True when the device is the built-in stand-in, not real hardware."""
        return self._studio.demo_device

    @Property("QVariantList", notify=changed)  # type: ignore[arg-type]
    def foundDevices(self) -> list[dict[str, str]]:
        """Cores that answered the last search, as ``{serial, name, address}``."""
        return [{"serial": d.serial, "name": d.name, "address": d.address} for d in self._found]

    @Property(bool, notify=changed)  # type: ignore[arg-type]
    def searched(self) -> bool:
        """True once a search has finished, so an empty list means nothing answered."""
        return self._searched

    @Slot()
    def searchDevices(self) -> None:
        """Look for Cores without connecting to one."""
        self._spawn(self.search_devices())

    async def search_devices(self) -> None:
        """Awaitable form of :meth:`searchDevices`."""
        self._connecting, self._connect_failed, self._searched = True, False, False
        self._set_status(self.tr("Searching..."))
        try:
            self._found = await self._studio.devices.discover()
        except Exception as exc:
            _log.exception("discovery_failed")
            self._found, self._connect_failed = [], True
            self._set_status(self.tr("Could not search: {}").format(exc))
        else:
            self._set_status("" if self._found else self.tr("No devices found"))
        self._connecting, self._searched = False, True
        self.changed.emit()

    @Slot(str)
    def connectTo(self, serial: str) -> None:
        """Connect to one of the found Cores."""
        self._spawn(self.connect_to(serial))

    async def connect_to(self, serial: str) -> None:
        """Awaitable form of :meth:`connectTo`."""
        device = next((d for d in self._found if d.serial == serial), None)
        if device is None:
            return
        self._connecting, self._connect_failed = True, False
        self.changed.emit()
        await self._connect(device)

    @Slot(str)
    def connectAddress(self, address: str) -> None:
        """Connect to a Core at a typed address, for when a search finds nothing."""
        self._spawn(self.connect_address(address))

    async def connect_address(self, address: str) -> None:
        """Awaitable form of :meth:`connectAddress`."""
        address = address.strip()
        if not address:
            return
        known = next((d for d in self._found if d.address == address), None)
        await self._connect(known or DeviceInfo(address, address))

    async def reconnect_last(self) -> None:
        """At startup, go back to the Core used last time, if setup is done."""
        if not self.demoDevice and self.onboarded and self._last_device() is not None:
            await self.connect_device()

    async def _connect(self, device: DeviceInfo) -> bool:
        self._connecting, self._connect_failed = True, False
        self.changed.emit()
        try:
            await self._studio.devices.connect(device)
        except Exception as exc:
            _log.warning("connect_failed", error=str(exc))
            self._connect_failed = True
            self._set_status(self.tr("Could not connect: {}").format(exc))
        else:
            if not self.demoDevice:
                self._studio.settings.set(
                    "device",
                    "last",
                    {"serial": device.serial, "address": device.address, "name": device.name},
                )
        self._connecting = False
        self.changed.emit()
        return not self._connect_failed

    def _last_device(self) -> DeviceInfo | None:
        raw = self._studio.settings.get("device", "last")
        if self.demoDevice or not isinstance(raw, dict):
            return None
        serial, address = str(raw.get("serial", "")), str(raw.get("address", ""))
        if not serial or not address:
            return None
        return DeviceInfo(serial, address, name=str(raw.get("name") or "CoreBAR"))

    @Property(bool, notify=changed)  # type: ignore[arg-type]
    def onboarded(self) -> bool:
        """True once the first-run setup was finished."""
        return self._studio.settings.get("ui", "onboarded", False) is True

    @Slot()
    def finishOnboarding(self) -> None:
        """Remember that setup is done."""
        self._studio.settings.set("ui", "onboarded", True)
        self.changed.emit()

    @Slot()
    def restartOnboarding(self) -> None:
        """Show setup again; nothing already configured is lost."""
        self._studio.settings.set("ui", "onboarded", False)
        self._found, self._searched = [], False
        self.changed.emit()

    @Property(bool, notify=changed)  # type: ignore[arg-type]
    def connecting(self) -> bool:
        """True while searching for and opening a Core."""
        return self._connecting

    @Property(bool, notify=changed)  # type: ignore[arg-type]
    def connectFailed(self) -> bool:
        """True when the last attempt to connect or disconnect did not work."""
        return self._connect_failed

    @Property("QVariantList", notify=changed)  # type: ignore[arg-type]
    def deviceFacts(self) -> list[dict[str, str]]:
        """What the connected Core reported, as ``{label, value}`` rows."""
        device = self._device
        if device is None:
            return []
        rows = [
            (self.tr("Name"), device.name),
            (self.tr("Serial"), device.serial),
            (self.tr("Address"), device.address),
            (self.tr("Version"), device.version or ""),
        ]
        return [{"label": label, "value": value} for label, value in rows if value]

    @Property(bool, notify=changed)  # type: ignore[arg-type]
    def reconnecting(self) -> bool:
        """True while Studio retries a link that dropped on its own."""
        return self._reconnecting

    @Property(int, notify=changed)  # type: ignore[arg-type]
    def undoDepth(self) -> int:
        """How many scene edits can be undone."""
        return self._studio.scenes.undo_depth

    @Slot()
    def undoScene(self) -> None:
        """Revert the last scene edit."""
        if self._studio.scenes.undo():
            self.changed.emit()

    @Property("QVariantList", notify=changed)  # type: ignore[arg-type]
    def alerts(self) -> list[dict[str, str]]:
        """Things needing attention, as ``{label, page}`` rows for the header."""
        rows = [
            {"label": self.tr("Reconnect {}").format(r["name"]), "page": "integrations"}
            for r in self.integrations
            if r["attention"]
        ]
        waiting = [p for p in self._plugins if p["needsReview"]]
        if waiting:
            label = self.tr("Review {}").format(waiting[0]["name"])
            rows.append({"label": label, "page": "library"})
        release = self._studio.updates.latest
        if release is not None:
            label = self.tr("Update {} available").format(release.version)
            rows.append({"label": label, "page": "settings"})
        return rows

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

    @Property("QVariantList", notify=metricsChanged)  # type: ignore[arg-type]
    def metrics(self) -> list[dict[str, Any]]:
        """Latest readings with source plugin, bar slot, history (0..1) and alert flag."""
        return self._metrics

    @Property("QVariantList", notify=changed)  # type: ignore[arg-type]
    def plugins(self) -> list[dict[str, Any]]:
        """Plugins with status, permissions in plain language and what depends on them."""
        return self._plugins

    @Property("QVariantList", notify=actionsChanged)  # type: ignore[arg-type]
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
        rows = [{"id": "", "name": self.tr("Base"), "active": active is None}]
        rows += [
            {"id": s.id, "name": s.name, "active": s.id == active}
            for s in self._studio.scenes.scenes
        ]
        return rows

    @Property("QVariantList", notify=changed)  # type: ignore[arg-type]
    def sceneDetails(self) -> list[dict[str, Any]]:
        """Scenes in priority order with trigger summary and per-field Overridden/Inherited."""
        return [_scene_row(s) for s in self._studio.scenes.scenes]

    @Property(str, notify=changed)  # type: ignore[arg-type]
    def simulation(self) -> str:
        """Plain-language result of the last trigger simulation."""
        return self._simulation

    @Property("QVariantMap", notify=changed)  # type: ignore[arg-type]
    def updates(self) -> dict[str, Any]:
        """Everything the Updates page shows."""
        service = self._studio.updates
        release = service.latest
        return {
            "current": __version__,
            "channel": service.channel.value,
            "development": service.channel is InstallChannel.DEV,
            "status": self._update_status,
            "available": release.version if release else "",
            "notes": release.notes if release else "",
            "url": release.url if release else "",
            "hint": service.channel.upgrade_hint if release else "",
            "checking": self._checking,
            "failed": self._update_failed,
            "automatic": bool(service.enabled),
            "prerelease": service.prerelease,
        }

    @Property("QVariantList", notify=changed)  # type: ignore[arg-type]
    def bindableControls(self) -> list[dict[str, Any]]:
        """One row per control and gesture of the attached modules, with its current binding."""
        rows = []
        for module in self._kinds.values():
            name = module_name(module.kind)
            active = self._studio.scenes.active_id
            for control, gestures in controls_for(module.kind).items():
                for gesture in gestures:
                    event = InputEvent(module.serial, control, gesture)
                    request = self._studio.controls.binding_for(event)
                    rows.append(
                        {
                            "serial": module.serial,
                            "control": control,
                            "gesture": gesture.value,
                            "label": f"{name} · {control} · {gesture.value.replace('_', ' ')}",
                            "action": request.action_id if request else "",
                            "params": _format_params(request.params) if request else "",
                            "who": f"{name} · {control}",
                            "gestureText": gesture.value.replace("_", " "),
                            "title": self._describe(request) if request else "",
                            "replacedBy": self._studio.scenes.get(active).name
                            if active and self._replaces(event)
                            else "",
                        }
                    )
        return rows

    def _replaces(self, event: InputEvent) -> bool:
        """True when the active scene's choice for a gesture is what actually runs."""
        override = self._studio.scenes.request_for(event)
        return override is not None and self._studio.controls.resolve(event) == override

    def _describe(self, request: ActionRequest) -> str:
        try:
            return self._studio.action_registry.describe(request)
        except ActionError:  # its plugin is not loaded
            return request.action_id

    def _action_title(self, action_id: str) -> str:
        return next((a["title"] for a in self._actions if a["id"] == action_id), action_id)

    @Property(bool, notify=changed)  # type: ignore[arg-type]
    def bindingFailed(self) -> bool:
        """True when :attr:`bindingStatus` reports a failure."""
        return self._binding_failed

    @Property(bool, notify=changed)  # type: ignore[arg-type]
    def actionFailed(self) -> bool:
        """True when the last one-off action failed."""
        return self._action_failed

    @Property(bool, notify=changed)  # type: ignore[arg-type]
    def integrationBusy(self) -> bool:
        """True while a connection test or search is running."""
        return self._integration_busy or self._resources_state == "loading"

    @Property(bool, notify=changed)  # type: ignore[arg-type]
    def integrationFailed(self) -> bool:
        """True when :attr:`integrationStatus` reports a failure."""
        return self._integration_failed

    @Property(str, notify=changed)  # type: ignore[arg-type]
    def resourcesState(self) -> str:
        """``idle``, ``loading``, ``empty``, ``results`` or ``error``."""
        return self._resources_state

    @Slot()
    def clearIntegrationState(self) -> None:
        """Forget the last result and search; another integration was chosen."""
        self._integration_status, self._integration_failed = "", False
        self._resources, self._resources_state = [], "idle"
        self.changed.emit()

    @Property(str, notify=changed)  # type: ignore[arg-type]
    def bindingStatus(self) -> str:
        """Outcome of the last save, removal or test on the Bindings page."""
        return self._binding_status

    @Property("QVariantMap", notify=changed)  # type: ignore[arg-type]
    def suggestions(self) -> dict[str, list[str]]:
        """Proposed values per parameter name for the action last asked about."""
        return self._suggestions

    @Property("QVariantMap", notify=changed)  # type: ignore[arg-type]
    def suggestionLabels(self) -> dict[str, list[str]]:
        """What to show for each of :attr:`suggestions`, in the same order."""
        return self._suggestion_labels

    @Property(bool, notify=changed)  # type: ignore[arg-type]
    def capturing(self) -> bool:
        """True while waiting for the user to press or turn something."""
        return self._capturing

    @Property("QVariantList", notify=changed)  # type: ignore[arg-type]
    def integrations(self) -> list[dict[str, Any]]:
        """Catalogue: running integrations with health and usage, then unsupported services."""
        rows = []
        for status in self._studio.plugins.statuses():
            integration = self._studio.plugins.integration(status.id)
            if integration is None:
                continue
            health = integration.integration_status()
            usage = self._usage(status.id)
            rows.append(
                {
                    "id": status.id,
                    "name": status.name,
                    "available": True,
                    "state": self._state_text(health),
                    "attention": health.needs_attention,
                    "configured": health.configured,
                    "message": health.message,
                    "fields": [
                        {"name": f.name, "label": f.label, "secret": f.secret, "help": f.help}
                        for f in integration.setup_fields
                    ],
                    "usedByScenes": list(usage.scenes),
                    "usedByBindings": list(usage.bindings),
                    "allowed": sorted(integration.allowed()),
                }
            )
        rows += [
            {
                "id": "",
                "name": name,
                "available": False,
                "state": self.tr("Not in this build"),
                "attention": False,
            }
            for name in PLANNED
        ]
        return rows

    @Property("QVariantList", notify=changed)  # type: ignore[arg-type]
    def attentionActions(self) -> list[str]:
        """Ids of actions whose integration needs the user to reconnect."""
        registry = self._studio.action_registry
        broken = [r["id"] for r in self.integrations if r["attention"]]
        return sorted(a for plugin_id in broken for a in registry.owned_by(plugin_id))

    @Property("QVariantList", notify=changed)  # type: ignore[arg-type]
    def attentionScenes(self) -> list[str]:
        """Names of scenes that depend on an integration needing attention."""
        return [n for r in self.integrations if r["attention"] for n in r["usedByScenes"]]

    @Property(str, notify=changed)  # type: ignore[arg-type]
    def integrationStatus(self) -> str:
        """Outcome of the last integration step."""
        return self._integration_status

    @Property("QVariantList", notify=changed)  # type: ignore[arg-type]
    def resources(self) -> list[dict[str, Any]]:
        """Search results for the allow-list as ``{id, name, allowed}``."""
        return self._resources

    @Property(bool, notify=changed)  # type: ignore[arg-type]
    def previewing(self) -> bool:
        """True while a scene is being previewed and will revert on its own."""
        return self._studio.scenes.previewing

    @Property("QVariantList", notify=changed)  # type: ignore[arg-type]
    def commands(self) -> list[dict[str, str]]:
        """Command bar entries: pages, scenes and actions as ``{kind, id, title}``."""
        rows = [
            {"kind": "page", "id": key, "title": self.tr("Go to {}").format(n)}
            for key, n in zip(self.pageKeys, self.pages, strict=True)
        ]
        rows += [
            {"kind": "scene", "id": s["id"], "title": self.tr("Scene: {}").format(s["name"])}
            for s in self.scenes
        ]
        rows += [{"kind": "action", "id": a["id"], "title": a["title"]} for a in self._actions]
        return rows

    @Property(bool, notify=changed)  # type: ignore[arg-type]
    def highContrast(self) -> bool:
        """True when the user asked for the high-contrast palette."""
        return bool(self._studio.settings.get("ui", "high_contrast", False))

    @Property(bool, notify=changed)  # type: ignore[arg-type]
    def reduceMotion(self) -> bool:
        """True when the user turned animation off (Qt exposes no system preference)."""
        return self._studio.settings.get("ui", "reduce_motion", False) is True

    @Slot(bool)
    def setReduceMotion(self, reduce: bool) -> None:
        """Save the motion preference."""
        self._studio.settings.set("ui", "reduce_motion", reduce)
        self.changed.emit()

    @Slot(bool)
    def setHighContrast(self, enabled: bool) -> None:
        """Switch the high-contrast palette on or off."""
        self._studio.settings.set("ui", "high_contrast", enabled)
        self.changed.emit()

    @Property(int, notify=changed)  # type: ignore[arg-type]
    def cpuThreshold(self) -> int:
        """CPU usage percentage at which the CPU tile is highlighted."""
        raw = self._studio.settings.get("monitor", "cpu_threshold", 90)
        return max(1, min(100, raw)) if isinstance(raw, int) else 90

    @Slot(int)
    def setCpuThreshold(self, percent: int) -> None:
        """Save the CPU alert level (1-100)."""
        self._studio.settings.set("monitor", "cpu_threshold", max(1, min(100, percent)))
        self._metrics = self._metric_rows()
        self.changed.emit()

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
            self._set_status(self.tr("Could not switch scene: {}").format(exc))

    @Slot(str)
    def previewScene(self, scene_id: str) -> None:
        """Try a scene for a few seconds; it reverts unless kept."""
        self._spawn(self._studio.scenes.preview(scene_id))

    @Slot(str, int)
    def moveScene(self, scene_id: str, offset: int) -> None:
        """Change a scene's priority (negative moves it up)."""
        self._studio.scenes.move(scene_id, offset)
        self.changed.emit()

    @Slot(str)
    def deleteScene(self, scene_id: str) -> None:
        """Remove a scene (undoable in the service)."""
        self._studio.scenes.remove(scene_id)
        self.changed.emit()

    @Slot(str, result=str)
    def duplicateScene(self, scene_id: str) -> str:
        """Copy a scene under a new id with ``copy`` in its name."""
        source = self._studio.scenes.get(scene_id)
        taken = {s.id for s in self._studio.scenes.scenes}
        new_id, n = f"{source.id}-copy", 2
        while new_id in taken:
            new_id, n = f"{source.id}-copy-{n}", n + 1
        self._studio.scenes.add(
            replace(source, id=new_id, name=self.tr("{} copy").format(source.name))
        )
        self.changed.emit()
        return new_id

    @Slot(str, result=str)
    def captureScene(self, name: str) -> str:
        """New scene holding what the current setup changes (blank name gets a default)."""
        name = name.strip() or self.tr("New scene")
        taken = {s.id for s in self._studio.scenes.scenes}
        base, new_id, n = name.lower().replace(" ", "-"), "", 1
        new_id = base
        while new_id in taken:
            n += 1
            new_id = f"{base}-{n}"
        self._studio.scenes.capture_current(new_id, name)
        self.changed.emit()
        return new_id

    @Slot(str, str)
    def simulate(self, kind: str, value: str) -> None:
        """Explain which scene would win if ``kind`` were ``value``."""
        self._simulation = self._studio.triggers.simulate({kind: value}).reason
        self.changed.emit()

    @Slot()
    def checkForUpdates(self) -> None:
        """Look for a newer release now."""
        self._spawn(self.check_for_updates())

    async def check_for_updates(self) -> None:
        """Awaitable form of :meth:`checkForUpdates`."""
        service = self._studio.updates
        if service.channel is InstallChannel.DEV:
            self._update_status = self.tr("Development checkout: update it with git.")
        else:
            self._update_status = self.tr("Checking...")
            self._checking, self._update_failed = True, False
            self.changed.emit()
            try:
                release = await service.check(requested=True)
            finally:
                self._checking = False
            self._update_failed = bool(service.last_error)
            if service.last_error:
                self._update_status = self.tr("Could not check: {}").format(service.last_error)
            elif release is None:
                self._update_status = self.tr("You are up to date.")
            else:
                self._update_status = self.tr("{} is available.").format(release.version)
        self.changed.emit()

    @Slot(bool)
    def setAutomaticUpdates(self, enabled: bool) -> None:
        """Turn automatic checks on or off."""
        self._studio.updates.set_enabled(enabled)
        self.changed.emit()

    @Slot(bool)
    def setPrereleases(self, enabled: bool) -> None:
        """Opt in or out of pre-releases."""
        self._studio.updates.set_prerelease(enabled)
        self.changed.emit()

    @Slot(str)
    def loadSuggestions(self, action_id: str) -> None:
        """Fetch proposed parameter values for an action."""
        self._spawn(self.load_suggestions(action_id))

    async def load_suggestions(self, action_id: str) -> None:
        """Awaitable form of :meth:`loadSuggestions`."""
        found: dict[str, list[str]] = {}
        labels: dict[str, list[str]] = {}
        registry = self._studio.action_registry
        if action_id:
            for spec in registry.params_for(action_id):
                values = list(spec.choices) or await registry.suggestions(action_id, spec.name)
                if values:
                    found[spec.name] = values
                    labels[spec.name] = [registry.label(action_id, spec.name, v) for v in values]
        self._suggestions, self._suggestion_labels = found, labels
        self.changed.emit()

    @Slot(str, str, str, str, str)
    def saveBinding(
        self, serial: str, control: str, gesture: str, action_id: str, params_text: str
    ) -> None:
        """Bind a gesture to an action with ``key=value`` parameters."""
        try:
            event = InputEvent(serial, control, InputKind(gesture))
            self._studio.controls.bind(event, ActionRequest(action_id, parse_params(params_text)))
        except Exception as exc:
            self._binding_status = self.tr("Could not save: {}").format(exc)
            self._binding_failed = True
        else:
            self._binding_status, self._binding_failed = self.tr("Saved."), False
        self.changed.emit()

    @Slot(str, str, str)
    def removeBinding(self, serial: str, control: str, gesture: str) -> None:
        """Remove a gesture's binding."""
        self._studio.controls.unbind(InputEvent(serial, control, InputKind(gesture)))
        self._binding_status, self._binding_failed = self.tr("Removed."), False
        self.changed.emit()

    @Slot()
    def captureControl(self) -> None:
        """Select a control by pressing or turning it on the device."""
        self._spawn(self.capture_control())

    @Slot()
    def cancelCapture(self) -> None:
        """Stop waiting for a control."""
        self._studio.controls.cancel_capture()

    async def capture_control(self, timeout: float = 10.0) -> None:
        """Awaitable form of :meth:`captureControl`."""
        self._capturing = True
        self._binding_status = self.tr("Press or turn a control on the device...")
        self._binding_failed = False
        self.changed.emit()
        event = await self._studio.controls.capture(timeout)
        if self._studio.controls.capturing:
            return  # a newer capture took over
        self._capturing = False
        index = -1
        if event is not None:
            wanted = (event.module_serial, event.control, event.kind.value)
            for number, row in enumerate(self.bindableControls):
                if (row["serial"], row["control"], row["gesture"]) == wanted:
                    index = number
                    break
        if event is None:
            self._binding_status = self.tr("Nothing was pressed. Pick a control from the list.")
        elif index < 0:
            self._binding_status = self.tr("That control is not in the list.")
        else:
            self._binding_status = self.tr("Control selected.")
            self.captured.emit(index)
        self.changed.emit()

    @Slot(str, str)
    def testBinding(self, action_id: str, params_text: str) -> None:
        """Run the action being edited without saving it."""
        self._spawn(self.test_binding(action_id, params_text))

    async def test_binding(self, action_id: str, params_text: str) -> None:
        """Awaitable form of :meth:`testBinding`."""
        try:
            await self._studio.controls.run(ActionRequest(action_id, parse_params(params_text)))
        except Exception as exc:
            self._binding_status = self.tr("Test failed: {}").format(exc)
            self._binding_failed = True
        else:
            self._binding_status, self._binding_failed = self.tr("Test ran."), False
        self.changed.emit()

    @Slot()
    def refreshIntegrations(self) -> None:
        """Re-read integration health (it changes on its own)."""
        self.changed.emit()

    @Slot(str, "QVariantMap")
    def connectIntegration(self, plugin_id: str, values: dict[str, Any]) -> None:
        """Save the setup form and test the connection."""
        self._spawn(self.connect_integration(plugin_id, values))

    async def connect_integration(self, plugin_id: str, values: dict[str, Any]) -> None:
        """Awaitable form of :meth:`connectIntegration`."""
        integration = self._studio.plugins.integration(plugin_id)
        if integration is None:
            return
        try:
            integration.configure_fields({k: str(v) for k, v in values.items()})
        except Exception as exc:
            self._integration_status = self.tr("Could not save: {}").format(exc)
            self._integration_failed = True
        else:
            self._integration_status = self.tr("Testing...")
            self._integration_busy, self._integration_failed = True, False
            self.changed.emit()
            try:
                problem = await integration.test_connection()
            finally:
                self._integration_busy = False
            self._integration_failed = bool(problem)
            self._integration_status = (
                self.tr("Test failed: {}").format(problem) if problem else self.tr("Connected.")
            )
        self.changed.emit()

    @Slot(str)
    def disconnectIntegration(self, plugin_id: str) -> None:
        """Forget an integration's credentials."""
        integration = self._studio.plugins.integration(plugin_id)
        if integration is None:
            return
        integration.disconnect_service()
        self._resources, self._resources_state = [], "idle"
        self._integration_failed = False
        self._integration_status = self.tr("Disconnected.")
        self.changed.emit()

    @Slot(str, str)
    def searchResources(self, plugin_id: str, query: str) -> None:
        """Look up things that can be allowed."""
        self._spawn(self.search_resources(plugin_id, query))

    async def search_resources(self, plugin_id: str, query: str) -> None:
        """Awaitable form of :meth:`searchResources`."""
        integration = self._studio.plugins.integration(plugin_id)
        if integration is None:
            return
        self._resources_state = "loading"
        self.changed.emit()
        try:
            found = await integration.resources(query)
        except Exception as exc:
            self._integration_status = self.tr("Search failed: {}").format(exc)
            self._integration_failed = True
            self._resources, self._resources_state = [], "error"
        else:
            self._resources_state = "results" if found else "empty"
            allowed = integration.allowed()
            self._resources = [
                {"id": r.id, "name": r.name, "allowed": r.id in allowed} for r in found
            ]
        self.changed.emit()

    @Slot(str, str, bool)
    def allowResource(self, plugin_id: str, resource_id: str, allowed: bool) -> None:
        """Add or remove one thing on the allow-list."""
        integration = self._studio.plugins.integration(plugin_id)
        if integration is None:
            return
        current = integration.allowed()
        integration.set_allowed(current | {resource_id} if allowed else current - {resource_id})
        self._resources = [
            {**r, "allowed": allowed} if r["id"] == resource_id else r for r in self._resources
        ]
        self.changed.emit()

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
            self._action_result = self.tr("Failed: {}").format(exc)
            self._action_failed = True
        else:
            self._action_failed = False
            self._action_result = self.tr("Ran {}").format(action_id)
        self.changed.emit()

    def _spawn(self, coro: Coroutine[Any, Any, None]) -> None:
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:  # asked before the app's loop started, or after it ended
            coro.close()
            _log.warning("no_event_loop", task=coro.__qualname__)
            return
        task = loop.create_task(coro)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def connect_device(self) -> None:
        """Awaitable form of :meth:`connectDevice` (also used by tests).

        The last Core's address is tried before searching: anything on the network can answer
        a search, so a reply is only followed when the known address no longer works.
        """
        last = self._last_device()
        if last is not None and await self._connect(last):
            return
        await self.search_devices()
        if self._connect_failed:
            return
        if last is not None:
            moved = [d for d in self._found if d.serial == last.serial]
        else:
            moved = self._found
        if len(moved) == 1:
            await self._connect(moved[0])
            return
        self._connect_failed = True
        if self._found:
            self._set_status(self.tr("Choose which Core to connect to."))
        else:
            self._set_status(self.tr("No devices found"))
        self.changed.emit()

    async def disconnect_device(self) -> None:
        """Awaitable form of :meth:`disconnectDevice`."""
        try:
            await self._studio.devices.disconnect()
        except Exception as exc:
            _log.exception("disconnect_failed")
            self._connect_failed = True
            self._set_status(self.tr("Could not disconnect: {}").format(exc))

    def refresh_plugins(self) -> None:
        """Re-read plugin statuses (they change only when plugins start or stop)."""
        self._plugins = [self._plugin_row(s) for s in self._studio.plugins.statuses()]
        actions = [
            {
                "id": a.id,
                "title": a.title,
                "params": ", ".join(p.name for p in self._studio.action_registry.params_for(a.id)),
            }
            for a in self._studio.action_registry.all()
        ]
        if actions != self._actions:  # replacing the list would empty every action picker
            self._actions = actions
            self.actionsChanged.emit()
        self._health = self.integrations
        self.changed.emit()

    # --- event handlers -----------------------------------------------------------------------
    def _usage(self, plugin_id: str) -> Usage:
        studio = self._studio
        return usage_of(plugin_id, studio.scenes, studio.controls, studio.action_registry)

    def _plugin_row(self, status: PluginStatus) -> dict[str, Any]:
        usage = self._usage(status.id)
        meanings = {
            "metrics": self.tr("Report measurements about this computer"),
            "actions": self.tr("Add actions you can bind to controls"),
            "device:read": self.tr("See your device and its modules"),
            "device:control": self.tr("Send commands to your device"),
            "network:lan": self.tr("Connect to computers on your local network"),
            "secrets": self.tr("Store its own passwords and tokens"),
            "platform": self.tr("Control this computer: open programs and change volume"),
        }
        return {
            "id": status.id,
            "name": status.name,
            "version": status.version,
            "description": status.description,
            "running": status.running,
            "detail": status.detail,
            "enabled": status.enabled,
            "needsReview": status.needs_review,
            "permissions": [meanings.get(c, c) for c in status.capabilities],
            "usedBy": [*usage.scenes, *usage.bindings],
        }

    @Slot(str, bool)
    def setPluginEnabled(self, plugin_id: str, enabled: bool) -> None:
        """Save whether a plugin should run; applies the next time Studio starts."""
        self._studio.plugins.set_enabled(plugin_id, enabled)
        self.refresh_plugins()

    def _state_text(self, health: IntegrationStatus) -> str:
        if health.needs_attention:
            return self.tr("Needs attention")
        if health.connected:
            return self.tr("Connected")
        return self.tr("Connecting") if health.configured else self.tr("Not connected")

    def _set_status(self, text: str) -> None:
        self._status = text
        self.changed.emit()

    def _on_update(self, event: UpdateAvailable) -> None:
        self._update_status = self.tr("{} is available.").format(event.release.version)
        self.changed.emit()

    def _on_scene(self, _: SceneChanged) -> None:
        self.changed.emit()

    def _on_state(self, event: ConnectionStateChanged) -> None:
        self._reconnecting = event.state is ConnectionState.RECONNECTING
        self.changed.emit()

    def _on_connected(self, event: DeviceConnected) -> None:
        self._connected = True
        self._device_name = event.device.name
        self._device, self._connect_failed = event.device, False
        self._set_status(self.tr("Connected to {}").format(event.device.name))

    def _on_disconnected(self, _: DeviceDisconnected) -> None:
        self._connected = False
        self._device_name = ""
        self._device = None
        self._modules = []
        self._kinds = {}
        self._set_status(self.tr("Not connected"))

    def _on_modules(self, event: ModulesChanged) -> None:
        self._modules = [_module_row(m) for m in event.modules]
        self._kinds = {m.serial: m for m in event.modules}
        self.changed.emit()

    def _on_metrics(self, event: MetricsSampled) -> None:
        self._samples = event.samples
        self._metrics = self._metric_rows()
        self.metricsChanged.emit()
        # Integrations report their health when asked, so ask along with each reading.
        health = self.integrations
        if health != self._health:
            self._health = health
            self.changed.emit()

    def _metric_rows(self) -> list[dict[str, Any]]:
        names = {s.id: s.name for s in self._studio.plugins.statuses()}
        slots = self._studio.scenes.effective().slots
        threshold = self.cpuThreshold
        rows = []
        for sample in self._samples:
            history = self._studio.metrics.history(sample.key)
            top = 100.0 if sample.unit == "%" else max([*history, 1.0])
            origin = self._studio.metrics.origin(sample.key)
            rows.append(
                {
                    "key": sample.key,
                    "name": reading_name(sample.key, sample.name),
                    "value": f"{sample.value:.1f}{sample.unit}",
                    "source": names.get(origin, origin),
                    "slot": slots.index(sample.key) + 1 if sample.key in slots else 0,
                    "history": [max(0.0, min(1.0, v / top)) for v in history],
                    "alert": sample.key == "cpu.usage" and sample.value >= threshold,
                }
            )
        return rows


def _module_row(module: Module) -> dict[str, Any]:
    return {
        "name": module_name(module.kind),
        "serial": module.serial,
        "online": module.online,
        "firmware": module.firmware or "",
    }


def _scene_row(scene: Scene) -> dict[str, Any]:
    triggers = ", ".join(f"{t.kind}: {t.value}" for t in scene.triggers if t.enabled)
    return {
        "id": scene.id,
        "name": scene.name,
        "triggers": triggers,
        "hold": scene.hold_minutes,
        "fields": [{"field": f, "overridden": f in scene.overrides} for f in LAYER_FIELDS],
    }


def _format_params(params: dict[str, str]) -> str:
    return shlex.join(f"{key}={value}" for key, value in params.items())
