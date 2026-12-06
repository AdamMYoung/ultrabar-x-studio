"""Focused window on Windows through the Win32 API and psutil."""

from __future__ import annotations

import asyncio


class WindowsFocus:
    """Reports the executable name (without ``.exe``) of the foreground window."""

    async def current(self) -> str | None:  # pragma: no cover - needs Windows
        """Lowercase process name of the foreground window, or ``None``."""
        return await asyncio.to_thread(self._read)

    def _read(self) -> str | None:  # pragma: no cover - needs Windows
        import ctypes
        from ctypes import wintypes

        import psutil

        user32 = ctypes.windll.user32  # ty: ignore[unresolved-attribute]
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return None
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        try:
            name = psutil.Process(pid.value).name()
        except psutil.Error:
            return None
        return name.lower().removesuffix(".exe")
