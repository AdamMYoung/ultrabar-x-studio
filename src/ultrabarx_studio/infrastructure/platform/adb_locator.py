"""Finds the ``adb`` program. Studio never downloads it: there is no fixed release to verify."""

from __future__ import annotations

import os
import shutil
import sys
from collections.abc import Callable, Mapping
from pathlib import Path

FLATPAK_ADB = Path("/app/bin/adb")
"""Where a Flatpak that bundles platform-tools puts it."""


def candidates(platform_name: str, env: Mapping[str, str], home: Path) -> list[Path]:
    """Usual install places, most deliberate first."""
    name = "adb.exe" if platform_name == "win32" else "adb"
    folders = [
        Path(env[variable]) / "platform-tools"
        for variable in ("ANDROID_HOME", "ANDROID_SDK_ROOT")
        if env.get(variable)
    ]
    if platform_name == "win32":
        local = Path(env.get("LOCALAPPDATA") or home / "AppData" / "Local")
        folders += [local / "Android" / "Sdk" / "platform-tools"]
    elif platform_name == "darwin":
        folders += [
            home / "Library" / "Android" / "sdk" / "platform-tools",
            Path("/opt/homebrew/bin"),
            Path("/usr/local/bin"),
        ]
    else:
        folders += [
            home / ".local" / "share" / "android" / "platform-tools",
            home / "Android" / "Sdk" / "platform-tools",
        ]
    return [folder / name for folder in folders]


def find_adb(
    configured: str = "",
    *,
    platform_name: str = sys.platform,
    env: Mapping[str, str] | None = None,
    home: Path | None = None,
    which: Callable[[str], str | None] = shutil.which,
    bundled: Path = FLATPAK_ADB,
) -> Path | None:
    """The ``adb`` to use, or ``None``.

    A ``configured`` path is used as given or not at all, so a mistake in it is noticed rather
    than silently replaced by another copy.
    """
    environment = os.environ if env is None else env
    if configured:
        path = Path(configured)
        return path if path.is_file() else None
    if bundled.is_file():
        return bundled
    on_path = which("adb")
    if on_path:
        return Path(on_path)
    places = candidates(platform_name, environment, home or Path.home())
    return next((p for p in places if p.is_file()), None)
