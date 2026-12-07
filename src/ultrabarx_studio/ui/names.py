"""Names shown to people, shared by every page."""

from __future__ import annotations

from ultrabarx_studio.domain.models import ModuleKind

_MODULES = {
    ModuleKind.DOT_KEY: "DotKey",
    ModuleKind.KNOB_KEY: "KnobKey",
    ModuleKind.VIVO_CUBE: "VivoCube",
    ModuleKind.SENSE_CUBE: "SenseCube",
}


def module_name(kind: ModuleKind) -> str:
    """The product name where there is one, else the kind in words."""
    return _MODULES.get(kind, kind.value.replace("_", " ").capitalize())
