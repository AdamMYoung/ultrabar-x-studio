"""GUI entry point: wires the composition root to the main window."""

from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

from ultrabarx_studio.app import build_studio
from ultrabarx_studio.ui.event_loop import run_app
from ultrabarx_studio.ui.main_window import MainWindow
from ultrabarx_studio.ui.presenter import Presenter


def run() -> None:
    """Launch Studio, or only check the installation with ``--self-test [report-file]``."""
    if "--self-test" in sys.argv:
        # Imported here so a normal launch does not load Qt Quick.
        from ultrabarx_studio.ui import selftest

        selftest.run_from(sys.argv)
    app = QApplication(sys.argv)
    studio = build_studio()
    window = MainWindow()
    presenter = Presenter(studio, window)
    window.show()

    async def start() -> None:
        await studio.start()
        presenter.refresh_static()

    run_app(app, start, studio.stop)


if __name__ == "__main__":
    run()
