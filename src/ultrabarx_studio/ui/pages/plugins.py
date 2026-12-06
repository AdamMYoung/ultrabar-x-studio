"""Installed plugins and whether they started."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QAbstractItemView,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ultrabarx_studio.application.plugin_host import PluginStatus


class PluginsPage(QWidget):
    """Read-only plugin list; failures show their reason."""

    def __init__(self) -> None:
        """Build the widgets."""
        super().__init__()
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(
            [self.tr("Plugin"), self.tr("Version"), self.tr("Status"), self.tr("Details")]
        )
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setAccessibleName(self.tr("Installed plugins"))
        QVBoxLayout(self).addWidget(self.table)

    def show_plugins(self, statuses: list[PluginStatus]) -> None:
        """Replace the rows."""
        self.table.setRowCount(len(statuses))
        for row, status in enumerate(statuses):
            state = self.tr("running") if status.running else self.tr("not running")
            for column, text in enumerate((status.name, status.version, state, status.detail)):
                self.table.setItem(row, column, QTableWidgetItem(text))
