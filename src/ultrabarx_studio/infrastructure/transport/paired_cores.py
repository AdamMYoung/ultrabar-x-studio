"""What Studio remembers about each Core it has paired with; the token is kept elsewhere."""

from __future__ import annotations

from ultrabarx_studio.domain.models import ModuleKind
from ultrabarx_studio.domain.ports import SettingsStore

_NAMESPACE = "paired"
MAX_MODULES = 64


class PairedCores:
    """The certificate seen while pairing and the modules set up; malformed data is ignored."""

    def __init__(self, settings: SettingsStore) -> None:
        """Keep it in ``settings``."""
        self._settings = settings

    def _entry(self, core: str) -> dict[str, object]:
        raw = self._settings.get(_NAMESPACE, core, {})
        return dict(raw) if isinstance(raw, dict) else {}

    def pin(self, core: str) -> str | None:
        """The certificate fingerprint of the Core with serial ``core``."""
        pin = self._entry(core).get("pin")
        return pin if isinstance(pin, str) and pin else None

    def set_pin(self, core: str, pin: str) -> None:
        """Remember the certificate."""
        self._settings.set(_NAMESPACE, core, self._entry(core) | {"pin": pin})

    def modules(self, core: str) -> list[tuple[str, ModuleKind]]:
        """``(serial, kind)`` of the modules set up, in the order they were written."""
        raw = self._entry(core).get("modules")
        found = []
        for item in raw[:MAX_MODULES] if isinstance(raw, list) else []:
            match item:
                case [str(serial), str(kind)] if serial and kind in set(ModuleKind):
                    found.append((serial, ModuleKind(kind)))
        return found

    def set_modules(self, core: str, modules: list[tuple[str, ModuleKind]]) -> None:
        """Replace the modules."""
        stored = [[serial, kind.value] for serial, kind in modules]
        self._settings.set(_NAMESPACE, core, self._entry(core) | {"modules": stored})
