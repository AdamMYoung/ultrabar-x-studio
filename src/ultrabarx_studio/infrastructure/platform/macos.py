"""macOS (AppleScript)."""

from __future__ import annotations

from ultrabarx_studio.infrastructure.platform.base import SubprocessPlatform


class MacPlatform(SubprocessPlatform):
    """Volume control through ``osascript``."""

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
