"""Linux (PipeWire/PulseAudio via ``pactl``; works in Flatpak with the audio socket)."""

from __future__ import annotations

import re

from ultrabarx_studio.domain.errors import ActionError
from ultrabarx_studio.infrastructure.platform.base import SubprocessPlatform


class LinuxPlatform(SubprocessPlatform):
    """Volume control through ``pactl``."""

    async def set_volume(self, percent: int) -> None:
        """Set the default sink volume."""
        await self._run("pactl", "set-sink-volume", "@DEFAULT_SINK@", f"{percent}%")

    async def change_volume(self, step: int) -> None:
        """Step the default sink volume; ``pactl``'s own steps would go past 100 %."""
        report = await self._run("pactl", "get-sink-volume", "@DEFAULT_SINK@")
        found = re.search(r"(\d+)%", report or "")
        if found is None:
            raise ActionError("Could not read the current volume.")
        current = int(found[1])
        if step > 0 and current >= 100:
            return  # already louder than full: turning up must not make it quieter
        await self.set_volume(max(0, min(100, current + step)))

    async def toggle_mute(self) -> None:
        """Toggle the default sink mute."""
        await self._run("pactl", "set-sink-mute", "@DEFAULT_SINK@", "toggle")
