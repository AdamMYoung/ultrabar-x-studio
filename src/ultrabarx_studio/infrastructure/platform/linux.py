"""Linux (PipeWire/PulseAudio via ``pactl``; works in Flatpak with the audio socket)."""

from __future__ import annotations

import ast
import configparser
import json
import os
import re
import shlex
from pathlib import Path

from ultrabarx_studio.domain.errors import ActionError
from ultrabarx_studio.domain.models import NowPlaying
from ultrabarx_studio.infrastructure.platform.base import SubprocessPlatform, not_running

_PLAYER = "org.mpris.MediaPlayer2.Player"
_METHODS = {"play_pause": "PlayPause", "next": "Next", "previous": "Previous"}
_QUOTED = r"""'(?:[^'\\]|\\.)*'|"(?:[^"\\]|\\.)*\""""


def variant_text(output: str, key: str) -> str:
    """The first string stored under ``key`` in ``gdbus``'s printed dictionary."""
    found = re.search(rf"'{re.escape(key)}': <\[?({_QUOTED})", output)
    try:
        return str(ast.literal_eval(found[1])) if found else ""
    except (SyntaxError, ValueError):
        return ""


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


def _target(device: str, mic: bool) -> tuple[str, str]:
    """``pactl``'s word for the kind of device, and which one."""
    if device.startswith("-"):  # would be read as an option
        raise ActionError("Not an audio device name.")
    kind = "source" if mic else "sink"
    return kind, device or f"@DEFAULT_{kind.upper()}@"


class LinuxPlatform(SubprocessPlatform):
    """Volume through ``pactl``, players over MPRIS, programs from the menu entries."""

    async def now_playing(self, player: str) -> NowPlaying | None:
        """Read the player's status and track over MPRIS."""
        status = await self._property(player, "PlaybackStatus")
        if status is None:
            return None
        track = await self._property(player, "Metadata") or ""
        return NowPlaying(
            "'Playing'" in status,
            variant_text(track, "xesam:title"),
            variant_text(track, "xesam:artist"),
        )

    async def media_command(self, player: str, command: str) -> None:
        """Call the matching MPRIS method."""
        if await self._mpris(player, f"{_PLAYER}.{_METHODS[command]}") is None:
            raise not_running(player)

    async def media_change_volume(self, player: str, step: int) -> None:
        """Move the MPRIS ``Volume`` property, which runs from 0 to 1."""
        report = await self._property(player, "Volume")
        if report is None:
            raise not_running(player)
        found = re.search(r"<(\d+(?:\.\d+)?(?:e-?\d+)?)>", report)
        if found is None:
            raise ActionError(f"Could not read {player.capitalize()}'s volume.")
        level = max(0.0, min(1.0, float(found[1]) + step / 100))
        await self._mpris(
            player, "org.freedesktop.DBus.Properties.Set", _PLAYER, "Volume", f"<{level:.3f}>"
        )

    async def _property(self, player: str, name: str) -> str | None:
        return await self._mpris(player, "org.freedesktop.DBus.Properties.Get", _PLAYER, name)

    async def _mpris(self, player: str, method: str, *args: str) -> str | None:
        """Call the player over the session bus; ``None`` means it is not there."""
        try:
            return await self._run(
                "gdbus",
                "call",
                "--session",
                "--timeout=3",
                f"--dest=org.mpris.MediaPlayer2.{player}",
                "--object-path=/org/mpris/MediaPlayer2",
                f"--method={method}",
                *args,
            )
        except ActionError as exc:
            if "ServiceUnknown" in str(exc) or "was not provided" in str(exc):
                return None
            raise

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

    async def audio_devices(self, *, mic: bool = False) -> list[tuple[str, str]]:
        """What PipeWire/PulseAudio lists, without the monitors of outputs."""
        kind = "sources" if mic else "sinks"
        try:
            listed = json.loads(await self._run("pactl", "--format=json", "list", kind))
            return [
                (str(d["name"]), str(d.get("description") or d["name"]))
                for d in listed
                if not str(d["name"]).endswith(".monitor")
            ]
        except (ActionError, ValueError, KeyError, TypeError):
            return []

    async def set_volume(self, percent: int, device: str = "", *, mic: bool = False) -> None:
        """Set a volume, the default output unless told otherwise."""
        kind, target = _target(device, mic)
        await self._run("pactl", f"set-{kind}-volume", target, f"{percent}%")

    async def change_volume(self, step: int, device: str = "", *, mic: bool = False) -> None:
        """Step a volume; ``pactl``'s own steps would go past 100 %."""
        kind, target = _target(device, mic)
        report = await self._run("pactl", f"get-{kind}-volume", target)
        found = re.search(r"(\d+)%", report or "")
        if found is None:
            raise ActionError("Could not read the current volume.")
        current = int(found[1])
        if step > 0 and current >= 100:
            return  # already louder than full: turning up must not make it quieter
        await self.set_volume(max(0, min(100, current + step)), device, mic=mic)

    async def toggle_mute(self, device: str = "", *, mic: bool = False) -> None:
        """Mute or unmute."""
        kind, target = _target(device, mic)
        await self._run("pactl", f"set-{kind}-mute", target, "toggle")
