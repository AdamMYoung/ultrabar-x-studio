"""System tray icon: status, show window, start at login, quit, and close-to-tray."""

from __future__ import annotations

import structlog
from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtGui import QAction, QColor, QIcon, QPainter, QPixmap, QWindow
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from ultrabarx_studio.app import Studio
from ultrabarx_studio.domain.events import DeviceConnected, DeviceDisconnected, UpdateAvailable

_log = structlog.get_logger(__name__)

TITLE = "UltraBar X Studio"


def _icon() -> QIcon:
    pixmap = QPixmap(64, 64)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor("#ffb454"))
    painter.drawRoundedRect(4, 22, 56, 20, 8, 8)
    painter.end()
    return QIcon(pixmap)


class TrayController(QObject):
    """Owns the tray icon and decides whether closing the window only hides it."""

    def __init__(
        self,
        studio: Studio,
        window: QWindow,
        quit_app,  # noqa: ANN001 - any zero-argument callable
        *,
        available: bool | None = None,
    ) -> None:
        """``available`` overrides tray detection (used by tests)."""
        super().__init__()
        self._studio = studio
        self._window = window
        self.available = QSystemTrayIcon.isSystemTrayAvailable() if available is None else available
        self._connection = self.tr("Not connected")
        self._update = ""

        self.menu = QMenu()
        self.open_action = QAction(self.tr("Open"), self.menu)
        self.open_action.triggered.connect(self.show_window)
        self.autostart_action = QAction(self.tr("Start at login"), self.menu)
        self.autostart_action.setCheckable(True)
        self.autostart_action.setEnabled(studio.autostart.supported)
        self.autostart_action.setChecked(studio.autostart.is_enabled())
        self.autostart_action.toggled.connect(self._set_autostart)
        self.quit_action = QAction(self.tr("Quit"), self.menu)
        self.quit_action.triggered.connect(lambda: quit_app())
        for action in (self.open_action, self.autostart_action, self.quit_action):
            self.menu.addAction(action)
        self.menu.aboutToShow.connect(self._show_autostart)  # Settings can change it too

        self.icon = QSystemTrayIcon(_icon(), self)
        self.icon.setContextMenu(self.menu)
        self.icon.activated.connect(self._on_activated)
        self._refresh()
        if self.available:
            self.icon.show()
        window.installEventFilter(self)

        studio.bus.subscribe(DeviceConnected, self._on_connected)
        studio.bus.subscribe(DeviceDisconnected, self._on_disconnected)
        studio.bus.subscribe(UpdateAvailable, self._on_update)

    @property
    def close_to_tray(self) -> bool:
        """True when closing the window should keep Studio running."""
        return self.available and bool(self._studio.settings.get("ui", "close_to_tray", True))

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        """Turn a window close into a hide when close-to-tray applies."""
        if watched is self._window and event.type() == QEvent.Type.Close and self.close_to_tray:
            event.ignore()
            self._window.hide()
            return True
        return False

    def show_window(self) -> None:
        """Bring the main window back."""
        self._window.show()
        self._window.raise_()
        self._window.requestActivate()

    def _on_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self.show_window()

    def _set_autostart(self, enabled: bool) -> None:
        try:
            self._studio.autostart.set_enabled(enabled)
        except OSError:
            _log.exception("autostart_failed")
        self._show_autostart()

    def _show_autostart(self) -> None:
        actual = self._studio.autostart.is_enabled()
        self.autostart_action.blockSignals(True)
        self.autostart_action.setChecked(actual)
        self.autostart_action.blockSignals(False)

    def _refresh(self) -> None:
        lines = [TITLE, self._connection, self._update]
        self.icon.setToolTip("\n".join(line for line in lines if line))

    def _on_connected(self, event: DeviceConnected) -> None:
        self._connection = self.tr("Connected to {}").format(event.device.name)
        self._refresh()

    def _on_disconnected(self, _: DeviceDisconnected) -> None:
        self._connection = self.tr("Not connected")
        self._refresh()

    def _on_update(self, event: UpdateAvailable) -> None:
        self._update = self.tr("Update available: {}").format(event.release.version)
        self._refresh()
