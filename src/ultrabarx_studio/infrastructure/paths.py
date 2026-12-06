"""Per-user directories (XDG on Linux/Flatpak, Application Support, AppData)."""

from __future__ import annotations

from pathlib import Path

from platformdirs import user_config_path, user_data_path

APP_NAME = "ultrabarx-studio"


def config_dir() -> Path:
    """Directory for settings."""
    return user_config_path(APP_NAME, appauthor=False)


def data_dir() -> Path:
    """Directory for drafts, backups and caches."""
    return user_data_path(APP_NAME, appauthor=False)
