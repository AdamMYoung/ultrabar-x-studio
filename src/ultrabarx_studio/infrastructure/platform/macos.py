"""macOS (AppleScript)."""

from __future__ import annotations

import shlex
from pathlib import Path

from ultrabarx_studio.infrastructure.platform.base import SubprocessPlatform


class MacPlatform(SubprocessPlatform):
    """Volume control through ``osascript``; programs from the Applications folders."""

    app_dirs = (Path("/Applications"), Path("/System/Applications"))

    def _find_applications(self) -> dict[str, str]:
        return {
            app.stem: shlex.join(["open", "-a", app.stem])
            for folder in self.app_dirs
            for app in folder.glob("*.app")
        }

    async def set_volume(self, percent: int) -> None:
        """Set output volume."""
        await self._run("osascript", "-e", f"set volume output volume {int(percent)}")

    async def change_volume(self, step: int) -> None:
        """Step output volume (macOS keeps it within range)."""
        current = "(output volume of (get volume settings))"
        await self._run("osascript", "-e", f"set volume output volume ({current} + {int(step)})")

    async def toggle_mute(self) -> None:
        """Toggle output mute."""
        await self._run(
            "osascript",
            "-e",
            "set volume output muted (not (output muted of (get volume settings)))",
        )
