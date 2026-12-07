"""Domain events published on the event bus."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from ultrabarx_studio.domain.models import (
    DeviceInfo,
    InputEvent,
    MetricSample,
    Module,
    ReleaseInfo,
)


@dataclass(frozen=True, slots=True)
class DomainEvent:
    """Base class for everything published on the bus."""


@dataclass(frozen=True, slots=True)
class DeviceConnected(DomainEvent):
    """A Core connection was established."""

    device: DeviceInfo


@dataclass(frozen=True, slots=True)
class DeviceDisconnected(DomainEvent):
    """A Core connection ended."""

    serial: str


@dataclass(frozen=True, slots=True)
class ModulesChanged(DomainEvent):
    """The module inventory changed."""

    modules: tuple[Module, ...]


@dataclass(frozen=True, slots=True)
class MetricsSampled(DomainEvent):
    """New metric readings are available."""

    samples: tuple[MetricSample, ...]


@dataclass(frozen=True, slots=True)
class InputReceived(DomainEvent):
    """A module control was used."""

    event: InputEvent


@dataclass(frozen=True, slots=True)
class GestureHandled(DomainEvent):
    """A gesture was routed. ``action_id`` is empty when nothing is bound to it."""

    event: InputEvent
    action_id: str = ""
    error: str = ""


class ConnectionState(StrEnum):
    """Lifecycle of the link to a Core."""

    DISCONNECTED = "disconnected"
    CONNECTING = "connecting"
    CONNECTED = "connected"
    RECONNECTING = "reconnecting"


@dataclass(frozen=True, slots=True)
class ConnectionStateChanged(DomainEvent):
    """The connection state machine moved to ``state``."""

    state: ConnectionState
    attempt: int = 0


@dataclass(frozen=True, slots=True)
class SceneChanged(DomainEvent):
    """The active scene changed (``scene_id`` is ``None`` for the Base)."""

    scene_id: str | None
    reason: str = "manual"


@dataclass(frozen=True, slots=True)
class UpdateAvailable(DomainEvent):
    """A newer Studio release than the running one exists."""

    release: ReleaseInfo
    current: str


@dataclass(frozen=True, slots=True)
class UpdateDownloadProgress(DomainEvent):
    """Bytes of an update received so far (``total`` is 0 when unknown)."""

    name: str
    received: int
    total: int
