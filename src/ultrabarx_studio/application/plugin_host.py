"""Loads plugins, hands each a capability-checked context and isolates their failures."""

from __future__ import annotations

import asyncio
import ipaddress
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import httpx
import structlog

from ultrabarx_studio.application.control_service import ActionRegistry
from ultrabarx_studio.application.device_manager import DeviceManager
from ultrabarx_studio.application.metrics_service import MetricRegistry
from ultrabarx_studio.domain.errors import PluginError
from ultrabarx_studio.domain.models import CoreCommand, DeviceInfo, Module
from ultrabarx_studio.domain.ports import (
    ActionHandler,
    EventBus,
    Integration,
    MetricSource,
    PlatformServices,
    SecretStore,
    SettingsStore,
)
from ultrabarx_studio.plugins.api import (
    API_VERSION,
    Capability,
    Plugin,
    PluginContext,
    PluginManifest,
)

_log = structlog.get_logger(__name__)


def is_lan_host(host: str) -> bool:
    """True for private/loopback/link-local IPs and local-only names (no DNS lookup is done)."""
    name = host.rstrip(".").lower()
    try:
        ip = ipaddress.ip_address(name.strip("[]"))
    except ValueError:
        return (
            name == "localhost"
            or "." not in name
            or name.endswith((".local", ".lan", ".home.arpa"))
        )
    return ip.is_private or ip.is_loopback or ip.is_link_local


async def _lan_only(request: httpx.Request) -> None:
    if not is_lan_host(request.url.host):
        raise PluginError(f"Plugin may only reach the local network, not {request.url.host!r}")


class _ScopedSettings:
    def __init__(self, store: SettingsStore, namespace: str) -> None:
        self._store, self._ns = store, namespace

    def get(self, key: str, default: object = None) -> object:
        return self._store.get(self._ns, key, default)

    def set(self, key: str, value: object) -> None:
        self._store.set(self._ns, key, value)


class _ScopedSecrets:
    def __init__(self, store: SecretStore, namespace: str) -> None:
        self._store, self._ns = store, namespace

    def get(self, key: str) -> str | None:
        return self._store.get(self._ns, key)

    def set(self, key: str, value: str) -> None:
        self._store.set(self._ns, key, value)

    def delete(self, key: str) -> None:
        self._store.delete(self._ns, key)


@dataclass(frozen=True, slots=True)
class PluginStatus:
    """What the UI shows for one plugin."""

    id: str
    name: str
    version: str
    running: bool
    detail: str = ""
    description: str = ""
    capabilities: tuple[str, ...] = ()
    """Declared permissions (``Capability`` values), sorted."""
    enabled: bool = True
    """The saved choice; differs from ``running`` until Studio restarts."""
    needs_review: bool = False
    """The user has not yet accepted this plugin's permissions, so it was not started."""


@dataclass(slots=True)
class HostServices:
    """Everything the host can offer plugins; the composition root builds this once."""

    bus: EventBus
    settings: SettingsStore
    secrets: SecretStore
    platform: PlatformServices
    devices: DeviceManager
    actions: ActionRegistry
    metrics: MetricRegistry


class _Context:
    """The concrete :class:`PluginContext`; every gated member checks the manifest."""

    def __init__(self, plugin_id: str, granted: frozenset[Capability], host: HostServices) -> None:
        self._id, self._granted, self._host = plugin_id, granted, host
        self._settings = _ScopedSettings(host.settings, f"plugin.{plugin_id}")
        self._secrets = _ScopedSecrets(host.secrets, f"plugin.{plugin_id}")

    def _require(self, capability: Capability) -> None:
        if capability not in self._granted:
            raise PluginError(
                f"Plugin {self._id!r} did not declare capability {capability.value!r}"
            )

    @property
    def settings(self) -> _ScopedSettings:
        return self._settings

    @property
    def secrets(self) -> _ScopedSecrets:
        self._require(Capability.SECRETS)
        return self._secrets

    @property
    def bus(self) -> EventBus:
        return self._host.bus

    @property
    def platform(self) -> PlatformServices:
        self._require(Capability.PLATFORM)
        return self._host.platform

    @property
    def device(self) -> _Device:
        return _Device(self._host.devices, self._granted, self._id)

    def lan_client(self) -> httpx.AsyncClient:
        self._require(Capability.NETWORK_LAN)
        return httpx.AsyncClient(timeout=5.0, event_hooks={"request": [_lan_only]})

    def register_metric_source(self, source: MetricSource) -> None:
        self._require(Capability.METRICS)
        self._host.metrics.register(source, self._id)

    def register_action(self, action: ActionHandler) -> None:
        self._require(Capability.ACTIONS)
        self._host.actions.register(action, self._id)


class _Device:
    def __init__(self, devices: DeviceManager, granted: frozenset[Capability], pid: str) -> None:
        self._devices, self._granted, self._id = devices, granted, pid

    def _require(self, capability: Capability) -> None:
        if capability not in self._granted:
            raise PluginError(
                f"Plugin {self._id!r} did not declare capability {capability.value!r}"
            )

    @property
    def device(self) -> DeviceInfo | None:
        self._require(Capability.DEVICE_READ)
        return self._devices.device

    async def modules(self) -> list[Module]:
        self._require(Capability.DEVICE_READ)
        return await self._devices.refresh_modules()

    async def send(self, command: CoreCommand) -> None:
        self._require(Capability.DEVICE_CONTROL)
        await self._devices.send(command)


def _class_path(cls: type[Plugin]) -> str:
    return f"{cls.__module__}:{cls.__qualname__}"


class PluginHost:
    """Starts and stops plugins; a plugin that raises is disabled, never fatal."""

    def __init__(
        self,
        host: HostServices,
        start_timeout: float = 10.0,
        needs_review: Callable[[type[Plugin]], bool] = lambda _: False,
    ) -> None:
        """Create a host.

        ``start_timeout`` bounds each plugin's ``start``. A plugin for which ``needs_review``
        is true is only started once the user has accepted its permissions.
        """
        self._host = host
        self._needs_review = needs_review
        self._classes: dict[str, type[Plugin]] = {}
        self._start_timeout = start_timeout
        self._running: dict[str, Plugin] = {}
        self._failed: dict[str, str] = {}
        self._manifests: dict[str, PluginManifest] = {}

    def statuses(self) -> list[PluginStatus]:
        """Every plugin the host has seen, running or refused, sorted by id."""
        rows = []
        disabled = self.disabled_ids()
        for plugin_id, manifest in sorted(self._manifests.items()):
            unreviewed = not self._reviewed(self._classes[plugin_id])
            running = plugin_id in self._running
            detail = "" if running else self._failed.get(plugin_id, "stopped")
            rows.append(
                PluginStatus(
                    plugin_id,
                    manifest.name,
                    manifest.version,
                    running,
                    detail,
                    manifest.description,
                    tuple(sorted(c.value for c in manifest.capabilities)),
                    plugin_id not in disabled and not unreviewed,
                    unreviewed,
                )
            )
        return rows

    def disabled_ids(self) -> set[str]:
        """Plugin ids the user disabled (``plugins/disabled`` in settings)."""
        raw = self._host.settings.get("plugins", "disabled", [])
        return {str(i) for i in raw} if isinstance(raw, list) else set()

    def inspect(self, plugin_classes: list[type[Plugin]]) -> None:
        """Record what is installed without starting anything."""
        for cls in plugin_classes:
            self._manifests.setdefault(cls.manifest.id, cls.manifest)
            self._classes.setdefault(cls.manifest.id, cls)

    def set_enabled(self, plugin_id: str, enabled: bool) -> None:
        """Persist the enable flag; takes effect on the next start.

        Enabling also records that the user accepted the plugin's current permissions.
        """
        cls = self._classes.get(plugin_id)
        if enabled and cls is not None and not self._reviewed(cls):
            self._approve(cls)
            self._failed[plugin_id] = "reviewed; starts the next time Studio runs"
        disabled = self.disabled_ids()
        disabled.discard(plugin_id) if enabled else disabled.add(plugin_id)
        self._host.settings.set("plugins", "disabled", sorted(disabled))

    def _approvals(self) -> dict[str, Any]:
        raw = self._host.settings.get("plugins", "approved", {})
        return raw if isinstance(raw, dict) else {}

    def _reviewed(self, cls: type[Plugin]) -> bool:
        """True if no review is needed, or this exact class was accepted with these permissions."""
        if not self._needs_review(cls):
            return True
        record = self._approvals().get(cls.manifest.id)
        if not isinstance(record, dict) or record.get("class") != _class_path(cls):
            return False
        accepted = record.get("capabilities")
        return isinstance(accepted, list) and {c.value for c in cls.manifest.capabilities} <= set(
            accepted
        )

    def _approve(self, cls: type[Plugin]) -> None:
        record = {
            "class": _class_path(cls),
            "capabilities": sorted(c.value for c in cls.manifest.capabilities),
        }
        self._host.settings.set(
            "plugins", "approved", {**self._approvals(), cls.manifest.id: record}
        )

    def integration(self, plugin_id: str) -> Integration | None:
        """The running plugin as an integration, if it is one."""
        plugin = self._running.get(plugin_id)
        return plugin if isinstance(plugin, Integration) else None

    @property
    def running(self) -> list[str]:
        """Ids of plugins that started successfully."""
        return sorted(self._running)

    @property
    def failed(self) -> dict[str, str]:
        """Plugin id → reason for plugins that were refused or crashed."""
        return dict(self._failed)

    async def start(self, plugin_classes: list[type[Plugin]]) -> None:
        """Start every compatible plugin."""
        self.inspect(plugin_classes)
        for cls in plugin_classes:
            manifest = cls.manifest
            if manifest.api_version != API_VERSION:
                self._failed[manifest.id] = (
                    f"built for plugin API {manifest.api_version}, host is {API_VERSION}"
                )
                continue
            if manifest.id in self._running:
                self._failed[manifest.id] = "duplicate plugin id"
                continue
            if manifest.id in self.disabled_ids():
                self._failed[manifest.id] = "disabled in settings"
                continue
            if not self._reviewed(cls):
                self._failed[manifest.id] = "waiting for you to review its permissions"
                continue
            plugin = cls()
            ctx: PluginContext = _Context(manifest.id, manifest.capabilities, self._host)  # ty: ignore[invalid-assignment]
            try:
                await asyncio.wait_for(plugin.start(ctx), self._start_timeout)
            except TimeoutError:
                _log.error("plugin_start_timeout", plugin=manifest.id)
                self._failed[manifest.id] = f"start timed out after {self._start_timeout:g}s"
                continue
            except Exception as exc:
                _log.exception("plugin_start_failed", plugin=manifest.id)
                self._failed[manifest.id] = str(exc) or type(exc).__name__
                continue
            self._running[manifest.id] = plugin

    async def stop(self) -> None:
        """Stop every running plugin."""
        for plugin_id, plugin in list(self._running.items()):
            try:
                await plugin.stop()
            except Exception:
                _log.exception("plugin_stop_failed", plugin=plugin_id)
            del self._running[plugin_id]
