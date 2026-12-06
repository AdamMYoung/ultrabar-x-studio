"""What the host hands a plugin: a narrow, permission-checked facade."""

from __future__ import annotations

from typing import Protocol

import httpx

from ultrabarx_studio.domain.models import CoreCommand, DeviceInfo, Module
from ultrabarx_studio.domain.ports import (
    ActionHandler,
    EventBus,
    MetricSource,
    PlatformServices,
)


class ScopedSettings(Protocol):
    """Settings private to one plugin."""

    def get(self, key: str, default: object = None) -> object:
        """Read a value."""
        ...

    def set(self, key: str, value: object) -> None:
        """Write a value."""
        ...


class ScopedSecrets(Protocol):
    """Secrets private to one plugin (requires ``Capability.SECRETS``)."""

    def get(self, key: str) -> str | None:
        """Read a secret."""
        ...

    def set(self, key: str, value: str) -> None:
        """Store a secret."""
        ...

    def delete(self, key: str) -> None:
        """Remove a secret."""
        ...


class DeviceFacade(Protocol):
    """Device access for plugins; control needs ``Capability.DEVICE_CONTROL``."""

    @property
    def device(self) -> DeviceInfo | None:
        """The connected device, if any (``DEVICE_READ``)."""
        ...

    async def modules(self) -> list[Module]:
        """Current module inventory (``DEVICE_READ``)."""
        ...

    async def send(self, command: CoreCommand) -> None:
        """Send a command to the Core (``DEVICE_CONTROL``)."""
        ...


class PluginContext(Protocol):
    """Everything a plugin may touch. Each member is gated by a declared capability."""

    @property
    def settings(self) -> ScopedSettings:
        """Plugin-private settings (always available)."""
        ...

    @property
    def secrets(self) -> ScopedSecrets:
        """Plugin-private secrets (``SECRETS``)."""
        ...

    @property
    def bus(self) -> EventBus:
        """Event bus for publishing and subscribing (always available)."""
        ...

    @property
    def device(self) -> DeviceFacade:
        """Device facade (``DEVICE_READ`` / ``DEVICE_CONTROL``)."""
        ...

    @property
    def platform(self) -> PlatformServices:
        """OS services (``PLATFORM``)."""
        ...

    def lan_client(self) -> httpx.AsyncClient:
        """HTTP client restricted to local-network hosts (``NETWORK_LAN``)."""
        ...

    def register_metric_source(self, source: MetricSource) -> None:
        """Contribute a metric source (``METRICS``)."""
        ...

    def register_action(self, action: ActionHandler) -> None:
        """Contribute an action modules can be bound to (``ACTIONS``)."""
        ...
