"""GUI entry point: wires the composition root to the main window on a qasync loop."""

from __future__ import annotations

import asyncio
import sys

import qasync
from PySide6.QtWidgets import QApplication

from ultrabarx_studio.app import build_studio
from ultrabarx_studio.ui.main_window import MainWindow
from ultrabarx_studio.ui.presenter import Presenter


def run() -> None:
    """Launch Studio."""
    app = QApplication(sys.argv)
    loop = qasync.QEventLoop(app)
    asyncio.set_event_loop(loop)
    studio = build_studio()
    window = MainWindow()
    presenter = Presenter(studio, window)
    window.show()

    async def start() -> None:
        await studio.start()
        presenter.refresh_static()

    with loop:
        loop.run_until_complete(start())
        app.aboutToQuit.connect(lambda: asyncio.ensure_future(studio.stop()))
        loop.run_forever()
