"""Shared behaviour for OS adapters."""

from __future__ import annotations

import asyncio
import asyncio.subprocess
import webbrowser

from ultrabarx_studio.domain.errors import ActionError
from ultrabarx_studio.domain.models import NowPlaying

NO_MEDIA = "Media control is not supported on this system yet."


def not_running(player: str) -> ActionError:
    """The player has to be open first; Studio does not start it."""
    return ActionError(f"{player.capitalize()} is not running.")


class SubprocessPlatform:
    """Opens URLs and launches programs portably; volume is OS-specific."""

    async def open_url(self, url: str) -> None:
        """Open ``url`` in the default browser."""
        await asyncio.to_thread(webbrowser.open, url)

    async def launch_program(self, command: str, args: list[str]) -> None:
        """Start a program without waiting for it."""
        try:
            await asyncio.create_subprocess_exec(
                command,
                *args,
                stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
                start_new_session=True,
            )
        except OSError as exc:
            raise ActionError(f"Could not start {command!r}: {exc}") from exc

    async def applications(self) -> list[tuple[str, str]]:
        """Installed programs; none are listed where the platform has no way to."""
        found = await asyncio.to_thread(self._find_applications)
        return sorted(found.items(), key=lambda item: item[0].casefold())

    def _find_applications(self) -> dict[str, str]:
        return {}

    async def now_playing(self, player: str) -> NowPlaying | None:
        """Unsupported on this platform."""
        raise ActionError(NO_MEDIA)

    async def media_command(self, player: str, command: str) -> None:
        """Unsupported on this platform."""
        raise ActionError(NO_MEDIA)

    async def media_change_volume(self, player: str, step: int) -> None:
        """Unsupported on this platform."""
        raise ActionError(NO_MEDIA)

    async def audio_devices(self, *, mic: bool = False) -> list[tuple[str, str]]:
        """Devices cannot be chosen here."""
        return []

    @staticmethod
    def _default_only(device: str, mic: bool = False, *, no_mic: bool = False) -> None:
        """Refuse what this system cannot do rather than change the wrong thing."""
        if device:
            raise ActionError("Choosing an audio device is not supported on this system.")
        if mic and no_mic:
            raise ActionError("This microphone control is not supported on this system.")

    async def set_volume(self, percent: int, device: str = "", *, mic: bool = False) -> None:
        """Unsupported on this platform."""
        raise ActionError("Volume control is not supported on this platform.")

    async def toggle_mute(self, device: str = "", *, mic: bool = False) -> None:
        """Unsupported on this platform."""
        raise ActionError("Mute is not supported on this platform.")

    async def change_volume(self, step: int, device: str = "", *, mic: bool = False) -> None:
        """Unsupported on this platform."""
        raise ActionError("Volume control is not supported on this platform.")

    async def _run(self, *argv: str) -> str:
        try:
            proc = await asyncio.create_subprocess_exec(
                *argv,
                stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
        except OSError as exc:
            raise ActionError(f"{argv[0]} is unavailable: {exc}") from exc
        stdout, stderr = await proc.communicate()
        if proc.returncode:
            raise ActionError(f"{argv[0]} failed: {stderr.decode(errors='replace').strip()}")
        return stdout.decode(errors="replace")
