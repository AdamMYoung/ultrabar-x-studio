"""Per-OS implementations of :class:`PlatformServices`, chosen by :func:`detect_platform`."""

from __future__ import annotations

import sys

from ultrabarx_studio.domain.ports import PlatformServices
from ultrabarx_studio.infrastructure.platform.base import SubprocessPlatform
from ultrabarx_studio.infrastructure.platform.linux import LinuxPlatform
from ultrabarx_studio.infrastructure.platform.macos import MacPlatform
from ultrabarx_studio.infrastructure.platform.windows import WindowsPlatform


def detect_platform(platform_name: str | None = None) -> PlatformServices:
    """Return the adapter for ``platform_name`` (default: ``sys.platform``)."""
    name = platform_name or sys.platform
    if name.startswith("linux"):
        return LinuxPlatform()
    if name == "darwin":
        return MacPlatform()
    if name in {"win32", "cygwin"}:
        return WindowsPlatform()
    return SubprocessPlatform()


__all__ = [
    "LinuxPlatform",
    "MacPlatform",
    "SubprocessPlatform",
    "WindowsPlatform",
    "detect_platform",
]
