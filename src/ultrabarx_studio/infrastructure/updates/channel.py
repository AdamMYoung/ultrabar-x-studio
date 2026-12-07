"""Works out which :class:`InstallChannel` the running copy came from."""

from __future__ import annotations

import os
import sys
from collections.abc import Mapping
from pathlib import Path

from ultrabarx_studio.domain.models import InstallChannel

_FLATPAK_INFO = Path("/.flatpak-info")
_PACKAGE = Path(__file__).resolve().parents[2]


def detect_channel(
    *,
    env: Mapping[str, str] | None = None,
    frozen: bool | None = None,
    flatpak_info: Path = _FLATPAK_INFO,
    package_dir: Path = _PACKAGE,
) -> InstallChannel:
    """Flatpak, then frozen installer, then source checkout (``src/`` layout), else PyPI."""
    environment = os.environ if env is None else env
    if environment.get("FLATPAK_ID") or flatpak_info.exists():
        return InstallChannel.FLATPAK
    if getattr(sys, "frozen", False) if frozen is None else frozen:
        return InstallChannel.FROZEN_INSTALLER
    if package_dir.parent.name == "src" and (package_dir.parents[1] / "pyproject.toml").exists():
        return InstallChannel.DEV
    return InstallChannel.PYPI
