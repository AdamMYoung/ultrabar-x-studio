"""macOS (AppleScript)."""

from __future__ import annotations

import shlex
from pathlib import Path

from ultrabarx_studio.domain.models import NowPlaying
from ultrabarx_studio.infrastructure.platform.base import SubprocessPlatform, not_running

_COMMANDS = {"play_pause": "playpause", "next": "next track", "previous": "previous track"}


class MacPlatform(SubprocessPlatform):
    """Volume control through ``osascript``; programs from the Applications folders."""

    async def now_playing(self, player: str) -> NowPlaying | None:
        """Ask the player through AppleScript, without starting it."""
        if not await self._is_running(player):
            return None
        report = await self._tell(
            player,
            "(player state as string) & linefeed & name of current track"
            " & linefeed & artist of current track",
        )
        state, title, artist, *_ = [*report.rstrip("\n").split("\n"), "", "", ""]
        return NowPlaying(state == "playing", title, artist)

    async def media_command(self, player: str, command: str) -> None:
        """Play, pause or skip."""
        if not await self._is_running(player):
            raise not_running(player)
        await self._tell(player, _COMMANDS[command])

    async def media_change_volume(self, player: str, step: int) -> None:
        """Step the player's own volume."""
        if not await self._is_running(player):
            raise not_running(player)
        await self._tell(player, f"set sound volume to (sound volume + {int(step)})")

    async def _is_running(self, player: str) -> bool:
        script = f'application "{player.capitalize()}" is running'
        return (await self._run("osascript", "-e", script) or "").strip() == "true"

    async def _tell(self, player: str, what: str) -> str:
        script = f'tell application "{player.capitalize()}" to {what}'
        return await self._run("osascript", "-e", script) or ""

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
