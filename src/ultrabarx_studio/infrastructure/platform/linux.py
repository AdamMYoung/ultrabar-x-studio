"""Linux (PipeWire/PulseAudio via ``pactl``; works in Flatpak with the audio socket)."""

from __future__ import annotations

import configparser
import os
import re
import shlex
from pathlib import Path

from ultrabarx_studio.domain.errors import ActionError
from ultrabarx_studio.infrastructure.platform.base import SubprocessPlatform


def application_dirs() -> list[Path]:
    """Folders holding ``.desktop`` files, the user's own first."""
    home = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local/share")
    system = os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share"
    roots = [home, *system.split(":"), f"{home}/flatpak/exports/share"]
    roots.append("/var/lib/flatpak/exports/share")
    return [Path(root) / "applications" for root in dict.fromkeys(roots) if root]


def desktop_command(line: str) -> str:
    """An ``Exec`` line without the placeholders for files to open."""
    words = [
        word.replace("%%", "%")
        for word in shlex.split(line)
        if not re.fullmatch(r"%[a-zA-Z]|@@[a-z]?|--file-forwarding", word)
    ]
    return shlex.join(words)


def desktop_entry(path: Path) -> tuple[str, str] | None:
    """``(name, command)`` of a program meant to be shown in menus, else ``None``."""
    parser = configparser.ConfigParser(interpolation=None, strict=False)
    try:
        parser.read(path, encoding="utf-8")
        entry = parser["Desktop Entry"]
        hidden = any(entry.get(key, "") == "true" for key in ("NoDisplay", "Hidden", "Terminal"))
        if entry.get("Type") != "Application" or hidden:
            return None
        command = desktop_command(entry["Exec"])
        return (entry["Name"], command) if command else None
    except (OSError, configparser.Error, KeyError, ValueError):
        return None


class LinuxPlatform(SubprocessPlatform):
    """Volume control through ``pactl``; programs from the desktop menu entries."""

    def _find_applications(self) -> dict[str, str]:
        found: dict[str, str] = {}
        seen: set[str] = set()
        for folder in application_dirs():
            for path in sorted(folder.glob("*.desktop")):
                if path.name in seen:  # an earlier folder overrides it
                    continue
                seen.add(path.name)
                if entry := desktop_entry(path):
                    found.setdefault(*entry)
        return found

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
