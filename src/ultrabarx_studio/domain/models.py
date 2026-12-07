"""Value objects describing the device, its modules, metrics and actions."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum


class ModuleKind(StrEnum):
    """Kinds of hardware module that can attach to a Core."""

    EXTERNAL_SCREEN = "external_screen"
    DOT_KEY = "dot_key"
    KNOB_KEY = "knob_key"
    VIVO_CUBE = "vivo_cube"
    SENSE_CUBE = "sense_cube"
    PC_BOOT_CARD = "pc_boot_card"
    UNKNOWN = "unknown"


@dataclass(frozen=True, slots=True)
class ModuleCapabilities:
    """What a kind of module physically offers."""

    buttons: int = 0
    has_knob: bool = False
    has_screen: bool = False
    has_presence_sensor: bool = False


#: Capabilities per module kind. Button counts follow the public product pages.
MODULE_CAPABILITIES: dict[ModuleKind, ModuleCapabilities] = {
    ModuleKind.EXTERNAL_SCREEN: ModuleCapabilities(has_screen=True),
    ModuleKind.DOT_KEY: ModuleCapabilities(buttons=3),
    ModuleKind.KNOB_KEY: ModuleCapabilities(buttons=1, has_knob=True),
    ModuleKind.VIVO_CUBE: ModuleCapabilities(has_screen=True),
    ModuleKind.SENSE_CUBE: ModuleCapabilities(has_presence_sensor=True),
    ModuleKind.PC_BOOT_CARD: ModuleCapabilities(),
    ModuleKind.UNKNOWN: ModuleCapabilities(),
}

#: Product id -> kind, only for ids seen on real modules (docs/protocols.md); others are UNKNOWN.
PRODUCT_IDS: dict[int, ModuleKind] = {
    0x10000001: ModuleKind.DOT_KEY,
    0x10000002: ModuleKind.KNOB_KEY,
}


def kind_for_product_id(product_id: int, table: dict[int, ModuleKind] | None = None) -> ModuleKind:
    """Map a CAN product id to a module kind, ``UNKNOWN`` when not recognised."""
    return (PRODUCT_IDS if table is None else table).get(product_id, ModuleKind.UNKNOWN)


@dataclass(frozen=True, slots=True)
class Module:
    """A hardware module reported by the Core."""

    serial: str
    kind: ModuleKind
    online: bool = True
    firmware: str | None = None
    product_id: int | None = None

    @property
    def capabilities(self) -> ModuleCapabilities:
        """Physical capabilities implied by this module's kind."""
        return MODULE_CAPABILITIES[self.kind]


@dataclass(frozen=True, slots=True)
class DeviceInfo:
    """Identity of a discovered Core."""

    serial: str
    address: str
    name: str = "CoreBAR"
    version: str | None = None


@dataclass(frozen=True, slots=True)
class MetricSample:
    """One reading of a metric, e.g. ``cpu.usage`` = 42.0 percent."""

    key: str
    value: float
    unit: str = ""
    taken_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    name: str = ""
    """What to call it on screen; leave empty for a name made from ``key``."""
    text: str = ""
    """Words to show instead of the number, for readings that are not a quantity."""

    def display(self, decimals: int = 0) -> str:
        """The reading as shown to people."""
        return self.text or f"{self.value:.{decimals}f}{self.unit}"


@dataclass(frozen=True, slots=True)
class NowPlaying:
    """What a media player is doing."""

    playing: bool
    title: str = ""
    artist: str = ""


class InputKind(StrEnum):
    """Physical gestures a module can emit."""

    PRESS = "press"
    LONG_PRESS = "long_press"
    DOUBLE_PRESS = "double_press"
    TURN_CW = "turn_cw"
    TURN_CCW = "turn_ccw"


@dataclass(frozen=True, slots=True)
class InputEvent:
    """A gesture performed on a module control."""

    module_serial: str
    control: str
    kind: InputKind


@dataclass(frozen=True, slots=True)
class ParamSpec:
    """Describes one parameter of an action so a UI can render a form and Studio can validate it."""

    name: str
    label: str = ""
    required: bool = True
    secret: bool = False
    choices: tuple[str, ...] = ()
    help: str = ""
    kind: str = "text"
    """``text``, ``number`` (whole, within ``minimum``-``maximum``) or ``choice`` (only the
    values the action suggests)."""
    default: str = ""
    minimum: int = 0
    maximum: int = 100
    presets: tuple[str, ...] = ()
    """Ready-made values offered next to free text."""


SCENE_ACTIONS = "scene."
"""Id prefix of the built-in actions that switch scenes."""


@dataclass(frozen=True, slots=True)
class ActionRequest:
    """A request to run a registered action with parameters."""

    action_id: str
    params: dict[str, str] = field(default_factory=dict)


class CoreCommandKind(StrEnum):
    """Commands the Core itself understands."""

    WAKE_SCREEN = "wake_screen"
    LAUNCH_APP = "launch_app"


@dataclass(frozen=True, slots=True)
class CoreCommand:
    """A command sent to the Core through a transport."""

    kind: CoreCommandKind
    argument: str | None = None


@dataclass(frozen=True, slots=True)
class ReleaseAsset:
    """One downloadable file of a release."""

    name: str
    url: str
    size: int = 0
    sha256: str | None = None


@dataclass(frozen=True, slots=True)
class ReleaseInfo:
    """A published Studio release."""

    version: str
    notes: str = ""
    assets: tuple[ReleaseAsset, ...] = ()
    prerelease: bool = False
    url: str = ""


class InstallChannel(StrEnum):
    """How this copy of Studio was installed, which decides how it can be updated."""

    FLATPAK = "flatpak"
    FROZEN_INSTALLER = "installer"
    PYPI = "pypi"
    DEV = "dev"

    @property
    def can_self_install(self) -> bool:
        """True only for the packaged installers; everything else is notify-only."""
        return self is InstallChannel.FROZEN_INSTALLER

    @property
    def upgrade_hint(self) -> str:
        """What to tell the user when a newer version exists (empty for dev checkouts)."""
        return {
            InstallChannel.FLATPAK: "Run: flatpak update",
            InstallChannel.FROZEN_INSTALLER: "Download the new installer from the release page.",
            InstallChannel.PYPI: "Run: uv tool upgrade ultrabarx-studio",
            InstallChannel.DEV: "",
        }[self]


_BUTTON_GESTURES = (InputKind.PRESS, InputKind.LONG_PRESS, InputKind.DOUBLE_PRESS)
_KNOB_GESTURES = (InputKind.TURN_CW, InputKind.TURN_CCW)  # the dial does not click


def controls_for(kind: ModuleKind) -> dict[str, tuple[InputKind, ...]]:
    """Controls a module kind offers (``key1``.., ``knob``) and the gestures each can make.

    The names are provisional until the real device's events are decoded (tickets L01/L06).
    """
    capabilities = MODULE_CAPABILITIES[kind]
    controls = {f"key{n}": _BUTTON_GESTURES for n in range(1, capabilities.buttons + 1)}
    if capabilities.has_knob:
        controls["knob"] = _KNOB_GESTURES
    return controls


@dataclass(frozen=True, slots=True)
class IntegrationStatus:
    """Health of a connection to an outside service."""

    configured: bool = False
    connected: bool = False
    needs_attention: bool = False
    """The user must act (for example the token was rejected); retrying will not help."""
    message: str = ""


@dataclass(frozen=True, slots=True)
class Resource:
    """Something an integration can control, offered for the allow-list."""

    id: str
    name: str
