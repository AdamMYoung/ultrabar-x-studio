"""Settings page: start at login, backup files with review, diagnostics."""

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import QObject, QUrl
from PySide6.QtGui import QGuiApplication

from ultrabarx_studio.app import build_studio
from ultrabarx_studio.domain.models import ActionRequest, InputEvent, InputKind, InstallChannel
from ultrabarx_studio.domain.scenes import Scene, Trigger
from ultrabarx_studio.ui.qml_app import load_engine
from ultrabarx_studio.ui.settings_model import SettingsViewModel


class Login:
    supported = True

    def __init__(self):
        self.on, self.fail = False, False

    def is_enabled(self):
        return self.on

    def set_enabled(self, enabled):
        if self.fail:
            raise OSError("read-only")
        self.on = enabled


@pytest.fixture
async def studio(settings, secrets, platform):
    studio = build_studio(settings=settings, secrets=secrets, platform=platform, autostart=Login())
    await studio.plugins.start(studio.plugin_classes)
    yield studio
    await studio.stop()


def test_start_at_login_reports_failure(qapp, studio):
    model = SettingsViewModel(studio, lambda: None)
    assert model.autostartSupported and not model.autostart
    model.setAutostart(True)
    assert model.autostart
    studio.autostart.fail = True
    model.setAutostart(False)
    assert model.autostart and model.failed and "read-only" in model.message


def test_each_install_channel_has_its_own_update_wording(qapp, studio):
    model = SettingsViewModel(studio, lambda: None)
    notes = []
    for channel in InstallChannel:
        studio.updates.channel = channel
        notes.append(model.updateNote)
    assert len(set(notes)) == len(InstallChannel) and all(notes)


def test_backup_is_reviewed_before_anything_changes(qapp, studio, tmp_path):
    notified = []
    model = SettingsViewModel(studio, lambda: notified.append(1))
    press = InputEvent("S", "key1", InputKind.PRESS)
    studio.controls.bind(press, ActionRequest("pc.open_url", {"url": "https://example.com"}))
    studio.scenes.add(Scene("a", "Alpha"))
    file = QUrl.fromLocalFile(str(tmp_path / "backup.json"))
    model.saveBackup(file)
    assert model.message == "Saved to backup.json" and not model.failed

    studio.controls.unbind(press)
    studio.scenes.remove("a")
    model.openBackup(file)
    assert model.draft == {
        "scenes": ["Alpha"],
        "bindings": 1,
        "runs": ["pc.open_url url=https://example.com"],
        "automatic": [],
        "missing": [],
    }
    assert studio.controls.bindings() == {} and studio.scenes.scenes == []  # still a draft
    model.discardDraft()
    model.applyDraft()  # nothing to apply
    assert model.draft == {} and studio.scenes.scenes == [] and not notified

    model.openBackup(file)
    model.applyDraft()
    assert [s.id for s in studio.scenes.scenes] == ["a"] and model.canUndoRestore and notified
    model.undoRestore()
    assert studio.scenes.scenes == [] and not model.canUndoRestore
    model.undoRestore()  # nothing left to undo


def test_unreadable_files_are_explained(qapp, studio, tmp_path):
    model = SettingsViewModel(studio, lambda: None)
    (tmp_path / "bad.json").write_bytes(b"\xff\xfe")
    for name in ("bad.json", "missing.json"):
        model.openBackup(QUrl.fromLocalFile(str(tmp_path / name)))
        assert model.failed and model.message.startswith("Could not open") and model.draft == {}
    model.saveBackup(QUrl.fromLocalFile(str(tmp_path / "no-such-folder" / "x.json")))
    assert model.message.startswith("Could not save")


def test_diagnostics_has_no_private_details(qapp, studio, settings, secrets):
    settings.set("plugin.home_assistant", "url", "http://my-house.local")
    secrets.set("home_assistant", "token", "sekrit")
    model = SettingsViewModel(studio, lambda: None)
    model.copyDiagnostics()
    report = QGuiApplication.clipboard().text()
    assert report == model.diagnostics
    assert "Device: demo, not connected" in report and "Plugin pc_actions" in report
    assert "my-house" not in report and "sekrit" not in report and "/home" not in report


async def test_settings_page_shows_the_cards(qtbot, studio):
    engine, vm = load_engine(studio)
    try:
        root = engine.rootObjects()[0]
        vm.finishOnboarding()
        assert root.findChild(QObject, "startAtLogin").property("enabled") is True
        assert root.findChild(QObject, "diagnostics").property("text").startswith("UltraBar X")
        assert root.findChild(QObject, "backupDraft").property("visible") is False
        assert root.findChild(QObject, "updateNote").property("text")
    finally:
        engine.deleteLater()


def test_scenes_that_run_actions_by_themselves_are_called_out(qapp, studio, tmp_path):
    scene = Scene(
        "n",
        "Night",
        enter=(ActionRequest("pc.toggle_mute"),),
        triggers=(Trigger("time", "22:00"),),
    )
    studio.scenes.add(scene)
    model = SettingsViewModel(studio, lambda: None)
    file = QUrl.fromLocalFile(str(tmp_path / "b.json"))
    model.saveBackup(file)
    model.openBackup(file)
    assert model.draft["automatic"] == ["Night"]
