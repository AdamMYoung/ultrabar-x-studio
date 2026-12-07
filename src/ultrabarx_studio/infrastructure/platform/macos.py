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

    async def set_volume(self, percent: int, device: str = "", *, mic: bool = False) -> None:
        """Set output or input volume of the default device."""
        self._default_only(device)
        which = "input" if mic else "output"
        await self._run("osascript", "-e", f"set volume {which} volume {int(percent)}")

    async def change_volume(self, step: int, device: str = "", *, mic: bool = False) -> None:
        """Step the volume (macOS keeps it within range)."""
        self._default_only(device)
        which = "input" if mic else "output"
        current = f"({which} volume of (get volume settings))"
        await self._run("osascript", "-e", f"set volume {which} volume ({current} + {int(step)})")

    async def toggle_mute(self, device: str = "", *, mic: bool = False) -> None:
        """Toggle output mute; macOS has no input mute."""
        self._default_only(device, mic, no_mic=True)
        await self._run(
            "osascript",
            "-e",
            "set volume output muted (not (output muted of (get volume settings)))",
        )
