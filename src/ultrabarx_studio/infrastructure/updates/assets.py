"""The release file names the updater expects (kept in step with ``deploy.yml``)."""

from __future__ import annotations

import platform
import sys

_ARCHES = {"x86_64": "x64", "amd64": "x64", "arm64": "arm64", "aarch64": "arm64"}


def installer_asset_name(system: str | None = None, machine: str | None = None) -> str | None:
    """File to download for this computer, or ``None`` if no installer is published for it."""
    system = system or sys.platform
    arch = _ARCHES.get((machine or platform.machine()).lower())
    if system == "win32" and arch == "x64":
        return "UltraBarXStudio-windows-x64.exe"
    if system == "darwin" and arch == "arm64":
        return "UltraBarXStudio-macos-arm64"
    return None
