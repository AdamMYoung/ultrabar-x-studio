"""Focused window on X11, read with ``xprop`` (no extra Python dependency)."""

from __future__ import annotations

import asyncio
import asyncio.subprocess
import re

_ACTIVE = re.compile(r"window id # (0x[0-9a-fA-F]+)")
_CLASS = re.compile(r'"([^"]*)"')


class X11Focus:
    """Reports the ``WM_CLASS`` application name of the active window."""

    async def _xprop(self, *args: str) -> str:
        try:
            proc = await asyncio.create_subprocess_exec(
                "xprop",
                *args,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL,
                stdin=asyncio.subprocess.DEVNULL,
            )
        except OSError:
            return ""
        out, _ = await proc.communicate()
        return out.decode(errors="replace") if proc.returncode == 0 else ""

    async def current(self) -> str | None:
        """Lowercase application class of the focused window, or ``None``."""
        active = _ACTIVE.search(await self._xprop("-root", "_NET_ACTIVE_WINDOW"))
        if not active or int(active.group(1), 16) == 0:
            return None
        classes = _CLASS.findall(await self._xprop("-id", active.group(1), "WM_CLASS"))
        return classes[-1].lower() if classes else None
