"""Main window: a sidebar of pages plus a status bar. A passive view; see ``presenter.py``."""

from __future__ import annotations

from PySide6.QtWidgets import QListWidget, QMainWindow, QSplitter, QStackedWidget

from ultrabarx_studio.application.plugin_host import PluginStatus
from ultrabarx_studio.domain.models import MetricSample, Module
from ultrabarx_studio.ui.pages.actions import ActionsPage
from ultrabarx_studio.ui.pages.devices import DevicesPage
from ultrabarx_studio.ui.pages.metrics import MetricsPage
from ultrabarx_studio.ui.pages.plugins import PluginsPage


class MainWindow(QMainWindow):
    """Sidebar navigation over a stack of pages."""

    def __init__(self) -> None:
        """Build the shell and its pages."""
        super().__init__()
        self.setWindowTitle("UltraBar X Studio")
        self.resize(900, 600)
        self.devices_page = DevicesPage()
        self.metrics_page = MetricsPage()
        self.actions_page = ActionsPage()
        self.plugins_page = PluginsPage()
        self._pages = [
            (self.tr("Device"), self.devices_page),
            (self.tr("Metrics"), self.metrics_page),
            (self.tr("Actions"), self.actions_page),
            (self.tr("Plugins"), self.plugins_page),
        ]
        self.sidebar = QListWidget()
        self.sidebar.setAccessibleName(self.tr("Navigation"))
        self.sidebar.setMaximumWidth(180)
        self.stack = QStackedWidget()
        for title, page in self._pages:
            self.sidebar.addItem(title)
            self.stack.addWidget(page)
        self.sidebar.currentRowChanged.connect(self.stack.setCurrentIndex)
        self.sidebar.setCurrentRow(0)
        splitter = QSplitter()
        splitter.addWidget(self.sidebar)
        splitter.addWidget(self.stack)
        self.setCentralWidget(splitter)
        self.statusBar().showMessage(self.tr("Ready"))

    def page_titles(self) -> list[str]:
        """Sidebar entries, in order."""
        return [title for title, _ in self._pages]

    def show_page(self, index: int) -> None:
        """Navigate to a page."""
        self.sidebar.setCurrentRow(index)

    def show_message(self, text: str) -> None:
        """Show a transient message in the status bar."""
        self.statusBar().showMessage(text, 8000)

    def show_connection(self, text: str, *, connected: bool) -> None:
        """Update the connection state."""
        self.devices_page.show_connection(text, connected=connected)

    def show_modules(self, modules: tuple[Module, ...]) -> None:
        """Update the module table."""
        self.devices_page.show_modules(modules)

    def show_metrics(self, samples: tuple[MetricSample, ...]) -> None:
        """Update the metrics page."""
        self.metrics_page.show_metrics(samples)

    def show_plugins(self, statuses: list[PluginStatus]) -> None:
        """Update the plugins page."""
        self.plugins_page.show_plugins(statuses)

    def show_actions(self, actions: list[tuple[str, str]]) -> None:
        """Update the action picker."""
        self.actions_page.show_actions(actions)
