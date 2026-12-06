"""GUI entry point: wires the composition root to the main window on a qasync loop."""

from __future__ import annotations

import asyncio
import sys

import qasync
from PySide6.QtWidgets import QApplication

from ultrabarx_studio.app import Studio, build_studio
from ultrabarx_studio.domain.events import (
    DeviceConnected,
    DeviceDisconnected,
    MetricsSampled,
    ModulesChanged,
)
from ultrabarx_studio.ui.main_window import MainWindow


def bind(studio: Studio, window: MainWindow) -> None:
    """Connect domain events to the view and the view's button to the device manager."""
    studio.bus.subscribe(
        DeviceConnected, lambda e: window.show_status(f"Connected: {e.device.name}")
    )
    studio.bus.subscribe(DeviceDisconnected, lambda _: window.show_status("Not connected"))
    studio.bus.subscribe(ModulesChanged, lambda e: window.show_modules(e.modules))
    studio.bus.subscribe(MetricsSampled, lambda e: window.show_metrics(e.samples))

    async def connect() -> None:
        devices = await studio.devices.discover()
        if devices:
            await studio.devices.connect(devices[0])

    window.connect_button.clicked.connect(lambda: asyncio.ensure_future(connect()))


def run() -> None:
    """Launch Studio."""
    app = QApplication(sys.argv)
    loop = qasync.QEventLoop(app)
    asyncio.set_event_loop(loop)
    studio = build_studio()
    window = MainWindow()
    bind(studio, window)
    window.show()
    with loop:
        loop.run_until_complete(studio.start())
        loop.run_forever()
