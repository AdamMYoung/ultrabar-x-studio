"""Desktop app entry point (Qt Quick, ADR 0006): ``ubx-gui`` and the frozen builds."""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QLocale, QTranslator, QUrl
from PySide6.QtGui import QFont, QFontDatabase, QGuiApplication, QWindow
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuickControls2 import QQuickStyle
from PySide6.QtWidgets import QApplication

from ultrabarx_studio.app import Studio, build_studio
from ultrabarx_studio.ui.bar import BarViewModel
from ultrabarx_studio.ui.event_loop import run_app
from ultrabarx_studio.ui.forms import FormsViewModel
from ultrabarx_studio.ui.pairing import PairingViewModel
from ultrabarx_studio.ui.scene_editor import SceneEditorViewModel
from ultrabarx_studio.ui.settings_model import SettingsViewModel
from ultrabarx_studio.ui.tray import TrayController
from ultrabarx_studio.ui.viewmodel import StudioViewModel

APP_ID = "io.github.AdamMYoung.UltraBarXStudio"
QML_DIR = Path(__file__).parent / "qml"
STYLE = "UbxStyle"
I18N_DIR = Path(__file__).parent / "i18n"


def load_translator(locale: QLocale, directory: Path = I18N_DIR) -> QTranslator | None:
    """The compiled ``ubx_<language>.qm`` for ``locale``, or ``None`` to stay in English."""
    translator = QTranslator()
    return translator if translator.load(locale, "ubx", "_", str(directory)) else None


def apply_design() -> None:
    """Load the bundled fonts and select the app's Qt Quick Controls style (once per process)."""
    if QQuickStyle.name() == STYLE:
        return
    for font in sorted((QML_DIR / "fonts").glob("*.ttf")):
        QFontDatabase.addApplicationFont(str(font))
    default = QFont("Inter Tight")
    default.setPixelSize(14)
    QGuiApplication.setFont(default)
    QQuickStyle.setStyle(STYLE)
    QQuickStyle.setFallbackStyle("Basic")


def load_engine(studio: Studio) -> tuple[QQmlApplicationEngine, StudioViewModel]:
    """Create the QML engine with the view-model exposed as ``studio`` and load ``Main.qml``."""
    apply_design()
    viewmodel = StudioViewModel(studio)
    engine = QQmlApplicationEngine()
    viewmodel.setParent(engine)  # the view-model must outlive every QML binding
    engine.addImportPath(str(QML_DIR))
    forms = FormsViewModel(studio)
    forms.setParent(engine)
    engine.rootContext().setContextProperty("forms", forms)
    pairing = PairingViewModel(studio, viewmodel)
    pairing.setParent(engine)
    engine.rootContext().setContextProperty("pairing", pairing)
    editor = SceneEditorViewModel(studio, viewmodel.changed.emit)
    editor.setParent(engine)
    viewmodel.changed.connect(editor.refresh)
    bar = BarViewModel(studio, viewmodel.changed.emit)
    bar.setParent(engine)
    viewmodel.changed.connect(bar.refresh)
    engine.rootContext().setContextProperty("studio", viewmodel)
    engine.rootContext().setContextProperty("barModel", bar)
    settings = SettingsViewModel(studio, viewmodel.changed.emit)
    settings.setParent(engine)
    viewmodel.changed.connect(settings.changed)
    engine.rootContext().setContextProperty("settingsModel", settings)
    engine.rootContext().setContextProperty("sceneEditor", editor)
    engine.load(QUrl.fromLocalFile(str(QML_DIR / "Main.qml")))
    return engine, viewmodel


def run() -> None:  # pragma: no cover - needs a real display and event loop
    """Launch Studio with the Qt Quick UI (``--self-test`` only checks the installation)."""
    if "--self-test" in sys.argv:
        from ultrabarx_studio.ui import selftest

        selftest.run_from(sys.argv)
    app = QApplication(sys.argv)  # the tray menu needs the widgets application
    app.setDesktopFileName(APP_ID)  # lets Wayland match the window to its icon
    translator = load_translator(QLocale())
    if translator is not None:
        app.installTranslator(translator)
    studio = build_studio(real_device="--demo" not in sys.argv)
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
        await viewmodel.reconnect_last()

    run_app(app, start, studio.stop)


if __name__ == "__main__":  # pragma: no cover - start-at-login runs ``-m`` this module
    run()
