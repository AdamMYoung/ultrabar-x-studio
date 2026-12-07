"""Qt Quick entry point: the QML counterpart of ``ui.main`` (see ADR 0006)."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import qasync
from PySide6.QtCore import QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine

from ultrabarx_studio.app import Studio, build_studio
from ultrabarx_studio.ui.viewmodel import StudioViewModel

QML_DIR = Path(__file__).parent / "qml"


def load_engine(studio: Studio) -> tuple[QQmlApplicationEngine, StudioViewModel]:
    """Create the QML engine with the view-model exposed as ``studio`` and load ``Main.qml``."""
    viewmodel = StudioViewModel(studio)
    engine = QQmlApplicationEngine()
    viewmodel.setParent(engine)  # the view-model must outlive every QML binding
    engine.addImportPath(str(QML_DIR))
    engine.rootContext().setContextProperty("studio", viewmodel)
    engine.load(QUrl.fromLocalFile(str(QML_DIR / "Main.qml")))
    return engine, viewmodel


def run() -> None:  # pragma: no cover - needs a real display and event loop
    """Launch Studio with the Qt Quick UI."""
    app = QGuiApplication(sys.argv)
    loop = qasync.QEventLoop(app)
    asyncio.set_event_loop(loop)
    studio = build_studio()
    engine, viewmodel = load_engine(studio)
    if not engine.rootObjects():
        sys.exit("Could not load the Qt Quick interface.")

    async def start() -> None:
        await studio.start()
        viewmodel.refresh_plugins()
        studio.updates.start()  # this UI has the switch to turn checks off

    with loop:
        loop.run_until_complete(start())
        app.aboutToQuit.connect(lambda: asyncio.ensure_future(studio.stop()))
        loop.run_forever()
