"""Qt Quick entry point: the QML counterpart of ``ui.main`` (see ADR 0006)."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import qasync
from PySide6.QtCore import QLocale, QTranslator, QUrl
from PySide6.QtGui import QWindow
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtWidgets import QApplication

from ultrabarx_studio.app import Studio, build_studio
from ultrabarx_studio.ui.scene_editor import SceneEditorViewModel
from ultrabarx_studio.ui.tray import TrayController
from ultrabarx_studio.ui.viewmodel import StudioViewModel

QML_DIR = Path(__file__).parent / "qml"
I18N_DIR = Path(__file__).parent / "i18n"


def load_translator(locale: QLocale, directory: Path = I18N_DIR) -> QTranslator | None:
    """The compiled ``ubx_<language>.qm`` for ``locale``, or ``None`` to stay in English."""
    translator = QTranslator()
    return translator if translator.load(locale, "ubx", "_", str(directory)) else None


def load_engine(studio: Studio) -> tuple[QQmlApplicationEngine, StudioViewModel]:
    """Create the QML engine with the view-model exposed as ``studio`` and load ``Main.qml``."""
    viewmodel = StudioViewModel(studio)
    engine = QQmlApplicationEngine()
    viewmodel.setParent(engine)  # the view-model must outlive every QML binding
    engine.addImportPath(str(QML_DIR))
    editor = SceneEditorViewModel(studio, viewmodel.changed.emit)
    editor.setParent(engine)
    viewmodel.changed.connect(editor.refresh)
    engine.rootContext().setContextProperty("studio", viewmodel)
    engine.rootContext().setContextProperty("sceneEditor", editor)
    engine.load(QUrl.fromLocalFile(str(QML_DIR / "Main.qml")))
    return engine, viewmodel


def run() -> None:  # pragma: no cover - needs a real display and event loop
    """Launch Studio with the Qt Quick UI."""
    app = QApplication(sys.argv)  # the tray menu needs the widgets application
    loop = qasync.QEventLoop(app)
    asyncio.set_event_loop(loop)
    translator = load_translator(QLocale())
    if translator is not None:
        app.installTranslator(translator)
    studio = build_studio()
    engine, viewmodel = load_engine(studio)
    if not engine.rootObjects():
        sys.exit("Could not load the Qt Quick interface.")
    window = engine.rootObjects()[0]
    assert isinstance(window, QWindow)  # noqa: S101 - Main.qml's root is an ApplicationWindow
    tray = TrayController(studio, window, app.quit)
    app.setQuitOnLastWindowClosed(not tray.available)
    if tray.available and "--background" in sys.argv:
        window.hide()

    async def start() -> None:
        await studio.start()
        viewmodel.refresh_plugins()
        studio.updates.start()  # this UI has the switch to turn checks off

    with loop:
        loop.run_until_complete(start())
        app.aboutToQuit.connect(lambda: asyncio.ensure_future(studio.stop()))
        loop.run_forever()


if __name__ == "__main__":  # pragma: no cover - used by start-at-login
    run()
