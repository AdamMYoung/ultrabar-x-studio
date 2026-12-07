"""The current user's Windows ``Run`` registry value."""

from __future__ import annotations

import importlib
import subprocess
from collections.abc import Sequence
from typing import Any

KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE = "UltraBarXStudio"


class RunKeyAutostart:
    """Login entry for the current Windows user."""

    supported = True

    def __init__(self, command: Sequence[str], registry: Any | None = None) -> None:
        """``registry`` is the ``winreg`` module, replaceable in tests."""
        self._command = list(command)
        self._registry = registry

    def _winreg(self) -> Any:
        return self._registry or importlib.import_module("winreg")

    def is_enabled(self) -> bool:
        """True when our value exists."""
        reg = self._winreg()
        try:
            with reg.OpenKey(reg.HKEY_CURRENT_USER, KEY) as key:
                reg.QueryValueEx(key, VALUE)
        except OSError:
            return False
        return True

    def set_enabled(self, enabled: bool) -> None:
        """Set or delete the value."""
        reg = self._winreg()
        with reg.CreateKey(reg.HKEY_CURRENT_USER, KEY) as key:
            if enabled:
                command = subprocess.list2cmdline(self._command)
                reg.SetValueEx(key, VALUE, 0, reg.REG_SZ, command)
            elif self.is_enabled():
                reg.DeleteValue(key, VALUE)
