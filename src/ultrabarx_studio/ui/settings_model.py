"""View-model of the General, Backups and Diagnostics cards on the Settings page."""

from __future__ import annotations

import platform
import shlex
from collections.abc import Callable
from pathlib import Path
from typing import Any

import structlog
from PySide6.QtCore import Property, QObject, QUrl, Signal, Slot, qVersion
from PySide6.QtGui import QGuiApplication

from ultrabarx_studio import __version__
from ultrabarx_studio.app import Studio
from ultrabarx_studio.domain.backup import MAX_BYTES, Backup, BackupFormatError, read_backup
from ultrabarx_studio.domain.models import InstallChannel
from ultrabarx_studio.domain.widgets import HOUR_FORMATS

_log = structlog.get_logger(__name__)


class SettingsViewModel(QObject):
    """Start at login, backup files and a diagnostics report."""

    changed = Signal()

    def __init__(self, studio: Studio, notify: Callable[[], None]) -> None:
        """``notify`` tells the rest of the UI that saved setups changed."""
        super().__init__()
        self._studio = studio
        self._notify = notify
        self._draft: Backup | None = None
        self._message = ""
        self._failed = False

    # --- general ------------------------------------------------------------------------------
    @Property(bool, notify=changed)  # type: ignore[arg-type]
    def autostartSupported(self) -> bool:
        """False where Studio cannot add itself to the login items."""
        return self._studio.autostart.supported

    @Property(bool, notify=changed)  # type: ignore[arg-type]
    def autostart(self) -> bool:
        """True when Studio starts at login."""
        return self._studio.autostart.is_enabled()

    @Slot(bool)
    def setAutostart(self, enabled: bool) -> None:
        """Add or remove the login entry."""
        try:
            self._studio.autostart.set_enabled(enabled)
        except OSError as exc:
            _log.exception("autostart_failed")
            self._report(self.tr("Could not change start at login: {}").format(exc), failed=True)
        else:
            self.changed.emit()

    @Property(str, notify=changed)  # type: ignore[arg-type]
    def clockHours(self) -> str:
        """``auto`` (follow the locale), ``12`` or ``24``."""
        value = str(self._studio.settings.get("ui", "clock_hours", "auto"))
        return value if value in HOUR_FORMATS else "auto"

    @Slot(str)
    def setClockHours(self, hours: str) -> None:
        """Choose how clocks show the time."""
        if hours in HOUR_FORMATS:
            self._studio.settings.set("ui", "clock_hours", hours)
            self.changed.emit()
            self._notify()

    @Property(str, constant=True)  # type: ignore[arg-type]
    def updateNote(self) -> str:
        """How this kind of installation gets new versions."""
        return {
            InstallChannel.FLATPAK: self.tr(
                "Installed with Flatpak: new versions arrive through your software centre or "
                "flatpak update."
            ),
            InstallChannel.PYPI: self.tr(
                "Installed as a Python package: Studio tells you about releases and you "
                "upgrade with your package tool."
            ),
            InstallChannel.FROZEN_INSTALLER: self.tr(
                "Studio tells you about releases and you install them from the release page. "
                "It cannot install them itself yet."
            ),
            InstallChannel.DEV: self.tr("Development checkout: update it with git."),
        }[self._studio.updates.channel]

    # --- backups ------------------------------------------------------------------------------
    @Property(str, notify=changed)  # type: ignore[arg-type]
    def message(self) -> str:
        """Outcome of the last backup step."""
        return self._message

    @Property(bool, notify=changed)  # type: ignore[arg-type]
    def failed(self) -> bool:
        """True when :attr:`message` reports a failure."""
        return self._failed

    @Property("QVariantMap", notify=changed)  # type: ignore[arg-type]
    def draft(self) -> dict[str, Any]:
        """The opened backup awaiting review; empty when there is none."""
        backup = self._draft
        if backup is None:
            return {}
        known = [a.id for a in self._studio.action_registry.all()]
        runs = sorted(
            {
                shlex.join([r.action_id, *(f"{k}={v}" for k, v in r.params.items())])
                for r in backup.requests()
            }
        )
        return {
            "scenes": [s.name for s in backup.scenes],
            "bindings": len(backup.bindings),
            "runs": runs,
            "automatic": [
                s.name for s in backup.scenes if s.enter and any(t.enabled for t in s.triggers)
            ],
            "missing": list(backup.missing_actions(known)),
        }

    @Property(bool, notify=changed)  # type: ignore[arg-type]
    def canUndoRestore(self) -> bool:
        """True after a restore, until it is undone."""
        return self._studio.backups.previous is not None

    @Slot(QUrl)
    def saveBackup(self, url: QUrl) -> None:
        """Write the current setup to a file."""
        path = Path(url.toLocalFile())
        try:
            path.write_text(self._studio.backups.export(), encoding="utf-8")
        except OSError as exc:
            self._report(self.tr("Could not save: {}").format(exc), failed=True)
        else:
            self._report(self.tr("Saved to {}").format(path.name))

    @Slot(QUrl)
    def openBackup(self, url: QUrl) -> None:
        """Read a file into a draft; nothing changes until :meth:`applyDraft`."""
        self._draft = None
        try:
            with Path(url.toLocalFile()).open("rb") as handle:
                data = handle.read(MAX_BYTES + 1)
            self._draft = read_backup(data.decode("utf-8"))
        except (OSError, UnicodeDecodeError, BackupFormatError) as exc:
            self._report(self.tr("Could not open: {}").format(exc), failed=True)
        else:
            self._report(self.tr("Review the backup, then apply or discard it."))

    @Slot()
    def applyDraft(self) -> None:
        """Replace the current setup with the reviewed backup."""
        if self._draft is None:
            return
        self._studio.backups.apply(self._draft)
        self._draft = None
        self._notify()
        self._report(self.tr("Backup restored."))

    @Slot()
    def discardDraft(self) -> None:
        """Forget the opened backup."""
        self._draft = None
        self._report("")

    @Slot()
    def undoRestore(self) -> None:
        """Put back what the last restore replaced."""
        if self._studio.backups.undo_apply():
            self._notify()
            self._report(self.tr("Restore undone."))

    # --- diagnostics --------------------------------------------------------------------------
    @Property(str, notify=changed)  # type: ignore[arg-type]
    def diagnostics(self) -> str:
        """A report safe to paste into an issue: no secrets, addresses, paths or names.

        It is written in English on purpose, for whoever reads the issue.
        """
        studio = self._studio
        lines = [
            f"UltraBar X Studio {__version__} ({studio.updates.channel.value})",
            f"{platform.system()} {platform.release()} {platform.machine()}",
            f"Python {platform.python_version()}, Qt {qVersion()}",
            f"Device: {'demo' if studio.demo_device else 'hardware'}, "
            f"{'connected' if studio.devices.device else 'not connected'}",
        ]
        for status in studio.plugins.statuses():
            state = "running" if status.running else "not running"
            lines.append(f"Plugin {status.id} {status.version}: {state}")
        return "\n".join(lines)

    @Slot()
    def copyDiagnostics(self) -> None:
        """Put the report on the clipboard."""
        QGuiApplication.clipboard().setText(self.diagnostics)
        self._report(self.tr("Diagnostics copied."))

    def _report(self, message: str, *, failed: bool = False) -> None:
        self._message, self._failed = message, failed
        self.changed.emit()
