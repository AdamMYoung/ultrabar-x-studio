"""Shared behaviour for OS adapters."""

from __future__ import annotations

import asyncio
import asyncio.subprocess
import webbrowser

from ultrabarx_studio.domain.errors import ActionError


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

    async def set_volume(self, percent: int) -> None:
        """Unsupported on this platform."""
        raise ActionError("Volume control is not supported on this platform.")

    async def toggle_mute(self) -> None:
        """Unsupported on this platform."""
        raise ActionError("Mute is not supported on this platform.")

    async def change_volume(self, step: int) -> None:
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
