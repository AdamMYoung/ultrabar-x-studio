"""Main window: connection status, module inventory and live metrics."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QLabel,
    QListWidget,
    QMainWindow,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ultrabarx_studio.domain.models import MetricSample, Module


class MainWindow(QMainWindow):
    """Passive view: the presenter in :mod:`ultrabarx_studio.ui.main` pushes state into it."""

    def __init__(self) -> None:
        """Build the widgets."""
        super().__init__()
        self.setWindowTitle("UltraBar X Studio")
        self.status = QLabel("Not connected")
        self.connect_button = QPushButton("Connect")
        self.modules = QListWidget()
        self.metrics = QListWidget()
        body = QWidget()
        layout = QVBoxLayout(body)
        for widget in (
            self.status,
            self.connect_button,
            QLabel("Modules"),
            self.modules,
            QLabel("Metrics"),
            self.metrics,
        ):
            layout.addWidget(widget)
        self.setCentralWidget(body)

    def show_status(self, text: str) -> None:
        """Update the connection line."""
        self.status.setText(text)

    def show_modules(self, modules: tuple[Module, ...]) -> None:
        """Replace the module list."""
        self.modules.clear()
        for module in modules:
            state = "online" if module.online else "offline"
            self.modules.addItem(f"{module.kind.value} {module.serial} ({state})")

    def show_metrics(self, samples: tuple[MetricSample, ...]) -> None:
        """Replace the metric list."""
        self.metrics.clear()
        for sample in samples:
            self.metrics.addItem(f"{sample.key}: {sample.value:.1f}{sample.unit}")
