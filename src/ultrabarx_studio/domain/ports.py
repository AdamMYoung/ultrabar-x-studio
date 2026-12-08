"""Ports: the small interfaces the application depends on (Dependency Inversion)."""

from __future__ import annotations

from collections.abc import AsyncIterator, Awaitable, Callable
from datetime import datetime
from typing import Protocol, runtime_checkable

from ultrabarx_studio.domain.events import DomainEvent
from ultrabarx_studio.domain.models import (
    CoreCommand,
    DeviceInfo,
    InputEvent,
    IntegrationStatus,
    MetricSample,
    Module,
    NowPlaying,
    ParamSpec,
    ReleaseInfo,
    Resource,
)

type EventHandler[E: DomainEvent] = Callable[[E], Awaitable[None] | None]


@runtime_checkable
class DeviceDiscovery(Protocol):
    """Finds Cores on the local network."""

    async def discover(self, timeout: float = 3.0) -> list[DeviceInfo]:
        """Return every Core that answered within ``timeout`` seconds."""
        ...


@runtime_checkable
class DeviceTransport(Protocol):
    """A live link to one Core."""

    async def connect(self, device: DeviceInfo) -> None:
        """Open the link; raise ``TransportError`` or ``PairingRequiredError``."""
        ...

    async def disconnect(self) -> None:
        """Close the link. Safe to call when already closed."""
        ...

    async def list_modules(self) -> list[Module]:
        """Read the current module inventory."""
        ...

    def input_events(self) -> AsyncIterator[InputEvent]:
        """Yield gestures as modules report them."""
        ...

    def module_changes(self) -> AsyncIterator[Module]:
        """Yield a module each time it goes online/offline or its details change."""
        ...

    async def send(self, command: CoreCommand) -> None:
        """Run a command on the Core."""
        ...


@runtime_checkable
class BarPairing(Protocol):
    """A link that the user has to approve once and that needs the bar prepared for it."""

    async def pair(self, device: DeviceInfo) -> None:
        """Ask to be trusted and wait for the user to approve on the Core."""
        ...

    async def set_up(self, device: DeviceInfo) -> list[Module]:
        """Replace the Core's layouts so its modules report to Studio; returns those found.

        Destructive: only call it once the user has agreed.
        """
        ...


@runtime_checkable
class MetricSource(Protocol):
    """Produces metric samples; implemented by plugins."""

    id: str

    async def sample(self) -> list[MetricSample]:
        """Take one reading of every metric this source owns."""
        ...


@runtime_checkable
class ActionHandler(Protocol):
    """Runs a named action; implemented by plugins."""

    id: str
    title: str

    async def run(self, params: dict[str, str]) -> None:
        """Run the action with already-validated parameters."""
        ...


@runtime_checkable
class EventBus(Protocol):
    """Typed publish/subscribe."""

    def subscribe[E: DomainEvent](
        self, event_type: type[E], handler: EventHandler[E]
    ) -> Callable[[], None]:
        """Register ``handler``; the returned callable unsubscribes it."""
        ...

    async def publish(self, event: DomainEvent) -> None:
        """Deliver ``event`` to subscribers of its type (and base types)."""
        ...


@runtime_checkable
class SettingsStore(Protocol):
    """Namespaced, persisted JSON-like settings."""

    def get(self, namespace: str, key: str, default: object = None) -> object:
        """Read a value."""
        ...

    def set(self, namespace: str, key: str, value: object) -> None:
        """Write a value and persist it."""
        ...


@runtime_checkable
class SecretStore(Protocol):
    """Namespaced secret storage backed by the OS keychain."""

    def get(self, namespace: str, key: str) -> str | None:
        """Read a secret."""
        ...

    def set(self, namespace: str, key: str, value: str) -> None:
        """Store a secret."""
        ...

    def delete(self, namespace: str, key: str) -> None:
        """Remove a secret if present."""
        ...


@runtime_checkable
class PlatformServices(Protocol):
    """Operating-system capabilities, one adapter per OS."""

    async def open_url(self, url: str) -> None:
        """Open a URL in the default browser."""
        ...

    async def launch_program(self, command: str, args: list[str]) -> None:
        """Start a program detached from Studio."""
        ...

    async def now_playing(self, player: str) -> NowPlaying | None:
        """What a media player such as ``spotify`` is doing; ``None`` if it is not running.

        This and the two below raise ``ActionError`` where media control is unsupported.
        """
        ...

    async def media_command(self, player: str, command: str) -> None:
        """Send ``play_pause``, ``next`` or ``previous`` to a running player."""
        ...

    async def media_change_volume(self, player: str, step: int) -> None:
        """Step the player's own volume by ``step`` percent, within 0-100."""
        ...

    async def audio_devices(self, *, mic: bool = False) -> list[tuple[str, str]]:
        """Outputs (or microphones) as ``(id, name)``; empty if they cannot be chosen.

        Everywhere below, ``device`` is such an id (empty for the default) and ``mic``
        picks the microphone instead of the output.
        """
        ...

    async def set_volume(self, percent: int, device: str = "", *, mic: bool = False) -> None:
        """Set master volume, 0-100."""
        ...

    async def toggle_mute(self, device: str = "", *, mic: bool = False) -> None:
        """Toggle master mute."""
        ...

    async def applications(self) -> list[tuple[str, str]]:
        """Installed programs as ``(name, command)``, sorted by name; empty if unknown."""
        ...

    async def change_volume(self, step: int, device: str = "", *, mic: bool = False) -> None:
        """Raise (positive) or lower master volume by ``step`` percent, staying within 0-100."""
        ...


@runtime_checkable
class Clock(Protocol):
    """Source of the current time, replaceable in tests."""

    def now(self) -> datetime:
        """Return the current timezone-aware time."""
        ...


@runtime_checkable
class FocusSource(Protocol):
    """Tells which application window currently has focus."""

    async def current(self) -> str | None:
        """Program name of the focused window (lowercase), or ``None`` if unknown."""
        ...


@runtime_checkable
class UpdateSource(Protocol):
    """Lists published releases, newest information first not guaranteed."""

    async def releases(self) -> list[ReleaseInfo]:
        """Fetch published releases; raises on network failure."""
        ...


@runtime_checkable
class ProvenanceVerifier(Protocol):
    """Confirms who built a downloaded file."""

    async def verify(self, digest: str, tag: str) -> None:
        """Raise ``UpdateError`` unless release ``tag``'s build produced this SHA-256."""
        ...


@runtime_checkable
class UpdateInstaller(Protocol):
    """Installs a downloaded release (Windows/macOS handoff, see ticket A06)."""

    async def install(self, release: ReleaseInfo) -> None:
        """Download, verify and hand off to the installer."""
        ...


@runtime_checkable
class Autostart(Protocol):
    """Whether Studio starts when the user logs in."""

    @property
    def supported(self) -> bool:
        """False where Studio cannot set this itself."""
        ...

    def is_enabled(self) -> bool:
        """True when a login entry exists."""
        ...

    def set_enabled(self, enabled: bool) -> None:
        """Add or remove the login entry; raises ``OSError`` if that fails."""
        ...


@runtime_checkable
class Integration(Protocol):
    """A plugin that connects to a service the user sets up and grants access to."""

    setup_fields: tuple[ParamSpec, ...]

    def integration_status(self) -> IntegrationStatus:
        """Current health."""
        ...

    def configure_fields(self, values: dict[str, str]) -> None:
        """Save the values of :attr:`setup_fields` and (re)connect."""
        ...

    async def test_connection(self) -> str:
        """Empty string when the service answers, otherwise why not."""
        ...

    def disconnect_service(self) -> None:
        """Forget the credentials and stop talking to the service."""
        ...

    async def resources(self, query: str = "") -> list[Resource]:
        """Things that can be allowed, filtered by ``query``."""
        ...

    def allowed(self) -> set[str]:
        """Ids the user allowed Studio to control."""
        ...

    def set_allowed(self, entity_ids: set[str] | list[str]) -> None:
        """Replace the allow-list."""
        ...
