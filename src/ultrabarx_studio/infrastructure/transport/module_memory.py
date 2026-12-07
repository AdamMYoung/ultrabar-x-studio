"""Keeps which module was at which bus address, per Core, so a restart need not relearn it."""

from __future__ import annotations

from ultrabarx_studio.domain.ports import SettingsStore

_NAMESPACE = "modules"
MAX_ADDRESS = 0x3FF
MAX_MODULES = 64


class ModuleMemory:
    """Stores ``address -> (serial, product id)``; anything malformed is ignored."""

    def __init__(self, settings: SettingsStore) -> None:
        """Keep it in ``settings``."""
        self._settings = settings

    def recall(self, core: str) -> dict[int, tuple[str, int]]:
        """What was learnt about the Core with serial ``core``."""
        raw = self._settings.get(_NAMESPACE, core, {})
        found: dict[int, tuple[str, int]] = {}
        if not isinstance(raw, dict):
            return found
        for key, value in list(raw.items())[:MAX_MODULES]:
            match value:
                case [str(serial), int(product)] if str(key).isdecimal() and serial:
                    if int(key) <= MAX_ADDRESS:
                        found[int(key)] = (serial, product)
        return found

    def remember(self, core: str, known: dict[int, tuple[str, int]]) -> None:
        """Replace what is stored for ``core``."""
        stored = {str(address): list(entry) for address, entry in known.items()}
        self._settings.set(_NAMESPACE, core, stored)
