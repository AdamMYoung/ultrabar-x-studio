"""Linux (PipeWire/PulseAudio via ``pactl``; works in Flatpak with the audio socket)."""

from __future__ import annotations

from ultrabarx_studio.infrastructure.platform.base import SubprocessPlatform


class LinuxPlatform(SubprocessPlatform):
    """Volume control through ``pactl``."""

    async def set_volume(self, percent: int) -> None:
        """Set the default sink volume."""
        await self._run("pactl", "set-sink-volume", "@DEFAULT_SINK@", f"{percent}%")

    async def toggle_mute(self) -> None:
        """Toggle the default sink mute."""
        await self._run("pactl", "set-sink-mute", "@DEFAULT_SINK@", "toggle")
