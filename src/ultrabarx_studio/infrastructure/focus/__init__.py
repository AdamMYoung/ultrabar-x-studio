"""Focused-window detection per OS, chosen by :func:`detect_focus_source`."""

from __future__ import annotations

import os
import sys

from ultrabarx_studio.domain.ports import FocusSource
from ultrabarx_studio.infrastructure.focus.unsupported import UnsupportedFocus
from ultrabarx_studio.infrastructure.focus.windows import WindowsFocus
from ultrabarx_studio.infrastructure.focus.x11 import X11Focus


def detect_focus_source(
    platform_name: str | None = None, env: dict[str, str] | None = None
) -> FocusSource:
    """X11 on Linux sessions that have a ``DISPLAY`` and no Wayland, Windows on win32."""
    name = platform_name or sys.platform
    environment = os.environ if env is None else env
    if (
        name.startswith("linux")
        and environment.get("DISPLAY")
        and not environment.get("WAYLAND_DISPLAY")
    ):
        return X11Focus()
    if name == "win32":
        return WindowsFocus()
    return UnsupportedFocus()


__all__ = ["UnsupportedFocus", "WindowsFocus", "X11Focus", "detect_focus_source"]
