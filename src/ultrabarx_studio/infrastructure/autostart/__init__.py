"""Start-at-login adapters, chosen by :func:`detect_autostart`."""

from __future__ import annotations

import os
import sys
from collections.abc import Mapping
from pathlib import Path

from ultrabarx_studio.domain.ports import Autostart
from ultrabarx_studio.infrastructure.autostart.macos import LaunchAgentAutostart
from ultrabarx_studio.infrastructure.autostart.unsupported import UnsupportedAutostart
from ultrabarx_studio.infrastructure.autostart.windows import RunKeyAutostart
from ultrabarx_studio.infrastructure.autostart.xdg import XdgAutostart


def launch_command(frozen: bool | None = None, executable: str | None = None) -> list[str]:
    """How to start Studio hidden at login."""
    program = executable or sys.executable
    if getattr(sys, "frozen", False) if frozen is None else frozen:
        return [program, "--background"]
    return [program, "-m", "ultrabarx_studio.ui.qml_app", "--background"]


def detect_autostart(
    platform_name: str | None = None,
    *,
    env: Mapping[str, str] | None = None,
    home: Path | None = None,
    sandboxed: bool = False,
) -> Autostart:
    """The adapter for this OS; ``sandboxed`` (Flatpak) is unsupported for now."""
    name = platform_name or sys.platform
    environment = os.environ if env is None else env
    base = home or Path.home()
    if sandboxed:
        return UnsupportedAutostart()
    if name.startswith("linux"):
        config = Path(environment.get("XDG_CONFIG_HOME") or base / ".config")
        return XdgAutostart(config / "autostart", launch_command())
    if name == "darwin":
        return LaunchAgentAutostart(base / "Library" / "LaunchAgents", launch_command())
    if name == "win32":
        return RunKeyAutostart(launch_command())
    return UnsupportedAutostart()


__all__ = [
    "LaunchAgentAutostart",
    "RunKeyAutostart",
    "UnsupportedAutostart",
    "XdgAutostart",
    "detect_autostart",
    "launch_command",
]
