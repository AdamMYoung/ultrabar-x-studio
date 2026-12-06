"""Connection status and the module inventory."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ultrabarx_studio.domain.models import Module


class DevicesPage(QWidget):
    """Connect/disconnect buttons above a table of modules."""

    def __init__(self) -> None:
        """Build the widgets."""
        super().__init__()
        self.status = QLabel(self.tr("Not connected"))
        self.connect_button = QPushButton(self.tr("Connect"))
        self.disconnect_button = QPushButton(self.tr("Disconnect"))
        self.disconnect_button.setEnabled(False)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(
            [self.tr("Module"), self.tr("Serial"), self.tr("State"), self.tr("Firmware")]
        )
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setAccessibleName(self.tr("Connected modules"))
        buttons = QHBoxLayout()
        buttons.addWidget(self.connect_button)
        buttons.addWidget(self.disconnect_button)
        buttons.addStretch()
        layout = QVBoxLayout(self)
        layout.addWidget(self.status)
        layout.addLayout(buttons)
        layout.addWidget(self.table)

    def show_connection(self, text: str, *, connected: bool) -> None:
        """Update the status line and which button is usable."""
        self.status.setText(text)
        self.connect_button.setEnabled(not connected)
        self.disconnect_button.setEnabled(connected)

    def show_modules(self, modules: tuple[Module, ...]) -> None:
        """Replace the table rows."""
        self.table.setRowCount(len(modules))
        for row, module in enumerate(modules):
            state = self.tr("online") if module.online else self.tr("offline")
            cells = (module.kind.value, module.serial, state, module.firmware or "-")
            for column, text in enumerate(cells):
                self.table.setItem(row, column, QTableWidgetItem(text))
