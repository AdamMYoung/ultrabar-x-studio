"""Saves the user's setup and restores it after review."""

from __future__ import annotations

from ultrabarx_studio.application.control_service import ControlService
from ultrabarx_studio.application.scene_service import SceneService
from ultrabarx_studio.domain.backup import Backup, export_backup
from ultrabarx_studio.domain.ports import SettingsStore

_PREFERENCES: dict[tuple[str, str], type] = {
    ("monitor", "cpu_threshold"): int,
    ("ui", "high_contrast"): bool,
    ("ui", "reduce_motion"): bool,
}
"""The only settings a backup may carry, with the type each must have."""


class BackupService:
    """Builds backups of the current setup and applies reviewed ones."""

    def __init__(
        self, scenes: SceneService, controls: ControlService, settings: SettingsStore
    ) -> None:
        """Wire the services whose state a backup holds."""
        self._scenes = scenes
        self._controls = controls
        self._settings = settings
        self.previous: Backup | None = None
        """What was replaced by the last :meth:`apply`, so it can be put back."""

    def current(self) -> Backup:
        """The setup as it is now."""
        preferences = {}
        for (namespace, key), kind in _PREFERENCES.items():
            value = self._settings.get(namespace, key)
            if type(value) is kind:
                preferences[f"{namespace}.{key}"] = value
        return Backup(
            self._scenes.base,
            tuple(self._scenes.scenes),
            self._controls.bindings(),
            preferences,
        )

    def export(self) -> str:
        """The current setup as backup text."""
        return export_backup(self.current())

    def apply(self, backup: Backup) -> None:
        """Replace scenes, bindings and preferences with the backup's."""
        before = self.current()
        self._write(backup)
        self.previous = before

    def undo_apply(self) -> bool:
        """Put back what the last :meth:`apply` replaced; False if there is nothing to."""
        if self.previous is None:
            return False
        previous, self.previous = self.previous, None
        self._write(previous)
        return True

    def _write(self, backup: Backup) -> None:
        self._scenes.replace_all(backup.base, backup.scenes)
        self._controls.replace_all(dict(backup.bindings))
        for (namespace, key), kind in _PREFERENCES.items():
            value = backup.preferences.get(f"{namespace}.{key}")
            if type(value) is kind:
                self._settings.set(namespace, key, value)
