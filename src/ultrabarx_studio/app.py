"""Composition root: the only module that knows which concrete classes implement which ports."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from ultrabarx_studio import __version__
from ultrabarx_studio.application.backup_service import BackupService
from ultrabarx_studio.application.control_service import ActionRegistry, ControlService
from ultrabarx_studio.application.device_manager import DeviceManager
from ultrabarx_studio.application.event_bus import InProcessEventBus
from ultrabarx_studio.application.metrics_service import MetricRegistry, MetricsService
from ultrabarx_studio.application.plugin_host import HostServices, PluginHost
from ultrabarx_studio.application.scene_actions import scene_actions
from ultrabarx_studio.application.scene_service import SceneService
from ultrabarx_studio.application.trigger_engine import TriggerEngine
from ultrabarx_studio.application.update_service import UpdateService
from ultrabarx_studio.domain.errors import TransportError
from ultrabarx_studio.domain.models import InputEvent, InstallChannel
from ultrabarx_studio.domain.ports import (
    Autostart,
    BarPairing,
    DeviceDiscovery,
    DeviceTransport,
    FocusSource,
    PlatformServices,
    SecretStore,
    SettingsStore,
    UpdateSource,
)
from ultrabarx_studio.infrastructure.autostart import detect_autostart
from ultrabarx_studio.infrastructure.clock import SystemClock
from ultrabarx_studio.infrastructure.focus import detect_focus_source
from ultrabarx_studio.infrastructure.paths import config_dir
from ultrabarx_studio.infrastructure.platform import detect_platform
from ultrabarx_studio.infrastructure.platform.adb_locator import find_adb
from ultrabarx_studio.infrastructure.storage.secrets import default_secret_store
from ultrabarx_studio.infrastructure.storage.settings import JsonSettingsStore
from ultrabarx_studio.infrastructure.transport.adb import AdbClient
from ultrabarx_studio.infrastructure.transport.adb_bus import AdbBusTransport
from ultrabarx_studio.infrastructure.transport.core_link import TlsLink
from ultrabarx_studio.infrastructure.transport.corebridge import CoreBridgeTransport
from ultrabarx_studio.infrastructure.transport.discovery import UdpDiscovery
from ultrabarx_studio.infrastructure.transport.mock import MockDiscovery, MockTransport
from ultrabarx_studio.infrastructure.transport.module_memory import ModuleMemory
from ultrabarx_studio.infrastructure.transport.paired_cores import PairedCores
from ultrabarx_studio.infrastructure.updates import (
    GitHubReleaseSource,
    detect_channel,
    verifier_problem,
)
from ultrabarx_studio.plugins.api import Plugin
from ultrabarx_studio.plugins.loader import discover_plugins


@dataclass(slots=True)
class Studio:
    """The assembled application; front-ends talk to this and nothing deeper."""

    bus: InProcessEventBus
    devices: DeviceManager
    controls: ControlService
    scenes: SceneService
    triggers: TriggerEngine
    focus: FocusSource
    autostart: Autostart
    settings: SettingsStore
    updates: UpdateService
    """Not started by :meth:`start`: only a front-end that can show the opt-out starts it."""
    metrics: MetricsService
    plugins: PluginHost
    action_registry: ActionRegistry
    plugin_classes: list[type[Plugin]]
    backups: BackupService
    demo_device: bool = False
    """True when the Core shown is the built-in stand-in rather than a link to real hardware."""
    pairing: BarPairing | None = None
    """Set when the link in use has to be approved on the Core."""

    async def start(self) -> None:
        """Start plugins, then metric polling."""
        await self.plugins.start(self.plugin_classes)
        self.metrics.start()
        self.triggers.watch_focus(self.focus)

    async def stop(self) -> None:
        """Stop everything in reverse order."""
        await self.updates.stop()
        await self.triggers.stop()
        await self.scenes.stop()
        await self.metrics.stop()
        await self.devices.disconnect()
        await self.plugins.stop()


def _third_party(cls: type[Plugin]) -> bool:
    return not cls.__module__.startswith("ultrabarx_studio.plugins.builtin.")


def update_verification_problem() -> str | None:
    """Why an installer build could not verify an update, or ``None``."""
    return verifier_problem()


def network_discovery() -> DeviceDiscovery:
    """Real discovery on the local network."""
    return UdpDiscovery()


def _adb_transport(
    settings: SettingsStore, wants_double: Callable[[InputEvent], bool]
) -> AdbBusTransport:
    def link_to(address: str) -> AdbClient:
        # Looked up at each connection, so installing adb needs no restart.
        adb = find_adb(str(settings.get("device", "adb_path", "") or ""))
        if adb is None:
            raise TransportError(
                "adb was not found. Install Android SDK platform-tools, then connect again."
            )
        return AdbClient([str(adb)], address)

    memory = ModuleMemory(settings)
    return AdbBusTransport(
        link_to, wants_double=wants_double, recall=memory.recall, remember=memory.remember
    )


_CORE_READINGS = {"CPU": "cpu.usage", "MEMORY": "memory.usage", "STORAGE": "disk.usage"}


def _paired_transport(
    settings: SettingsStore, secrets: SecretStore, metrics: MetricsService
) -> CoreBridgeTransport:
    def reading(kind: str) -> float | None:
        sample = metrics.latest.get(_CORE_READINGS.get(kind, ""))
        return None if sample is None else sample.value

    return CoreBridgeTransport(TlsLink.open, secrets, PairedCores(settings), reading=reading)


def build_studio(
    *,
    discovery: DeviceDiscovery | None = None,
    transport: DeviceTransport | None = None,
    settings: SettingsStore | None = None,
    secrets: SecretStore | None = None,
    platform: PlatformServices | None = None,
    focus: FocusSource | None = None,
    plugin_classes: list[type[Plugin]] | None = None,
    update_source: UpdateSource | None = None,
    channel: InstallChannel | None = None,
    autostart: Autostart | None = None,
    data_dir: Path | None = None,
    real_device: bool = False,
) -> Studio:
    """Wire the application. Every argument overrides one default adapter (used by tests)."""
    bus = InProcessEventBus()
    root = data_dir or config_dir()
    settings = settings or JsonSettingsStore(root / "settings.json")
    secrets = secrets or default_secret_store(root / "secrets.json")
    action_registry = ActionRegistry()
    metric_registry = MetricRegistry()
    controls = ControlService(action_registry, settings, bus)
    metrics = MetricsService(metric_registry, bus)
    scenes = SceneService(bus, settings, controls.run)
    controls.use_override(scenes.request_for)
    for handler in scene_actions(scenes):
        action_registry.register(handler)
    triggers = TriggerEngine(bus, scenes, SystemClock())
    # Front-ends ask for real hardware; the default is the stand-in so nothing touches the
    # network by accident.
    if real_device:
        discovery = discovery or UdpDiscovery()
        if transport is None:
            # Pairing is the normal link; ADB reports each knob separately but is riskier.
            transport = (
                _adb_transport(settings, controls.wants)
                if settings.get("device", "link", "paired") == "adb"
                else _paired_transport(settings, secrets, metrics)
            )
    transport = transport or MockTransport()
    devices = DeviceManager(discovery or MockDiscovery(), transport, bus)
    host = HostServices(
        bus=bus,
        settings=settings,
        secrets=secrets,
        platform=platform or detect_platform(),
        devices=devices,
        actions=action_registry,
        metrics=metric_registry,
    )
    channel = channel or detect_channel()
    # Classes passed in by the caller are trusted; only discovered third parties are reviewed.
    discovered = plugin_classes is None
    return Studio(
        bus=bus,
        devices=devices,
        controls=controls,
        backups=BackupService(scenes, controls, settings),
        scenes=scenes,
        triggers=triggers,
        focus=focus or detect_focus_source(),
        autostart=autostart or detect_autostart(sandboxed=channel is InstallChannel.FLATPAK),
        settings=settings,
        updates=UpdateService(
            update_source or GitHubReleaseSource(__version__),
            settings,
            bus,
            __version__,
            channel,
        ),
        metrics=metrics,
        plugins=PluginHost(host, needs_review=_third_party if discovered else lambda _: False),
        action_registry=action_registry,
        plugin_classes=discover_plugins() if plugin_classes is None else plugin_classes,
        demo_device=isinstance(transport, MockTransport),
        pairing=transport if isinstance(transport, BarPairing) else None,
    )
