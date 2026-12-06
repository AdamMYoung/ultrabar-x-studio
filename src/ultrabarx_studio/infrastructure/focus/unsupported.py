"""Fallback where focus detection is not available (Wayland, macOS for now)."""

from __future__ import annotations


class UnsupportedFocus:
    """Never knows the focused app, so app-focus triggers simply never fire."""

    async def current(self) -> str | None:
        """Always ``None``."""
        return None
