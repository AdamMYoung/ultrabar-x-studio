import pytest

pytest.importorskip("PySide6")

from PySide6.QtGui import QWindow
from PySide6.QtWidgets import QSystemTrayIcon

from ultrabarx_studio.app import build_studio
from ultrabarx_studio.domain.events import UpdateAvailable
from ultrabarx_studio.domain.models import ReleaseInfo
from ultrabarx_studio.infrastructure.transport.mock import MOCK_DEVICE
from ultrabarx_studio.ui.tray import TrayController


class FakeAutostart:
    supported = True

    def __init__(self):
        self.enabled, self.fail = False, False

    def is_enabled(self):
        return self.enabled

    def set_enabled(self, enabled):
        if self.fail:
            raise OSError("read only")
        self.enabled = enabled


@pytest.fixture
async def studio(settings, secrets, platform):
    s = build_studio(
        settings=settings,
        secrets=secrets,
        platform=platform,
        plugin_classes=[],
        autostart=FakeAutostart(),
    )
    yield s
    await s.stop()


async def test_tooltip_follows_connection_and_updates(qtbot, studio):
    tray = TrayController(studio, QWindow(), lambda: None, available=False)
    assert "Not connected" in tray.icon.toolTip()
    await studio.devices.connect(MOCK_DEVICE)
    assert "Connected to" in tray.icon.toolTip()
    await studio.bus.publish(UpdateAvailable(ReleaseInfo("2.0"), "1.0"))
    assert "Update available: 2.0" in tray.icon.toolTip()
    await studio.devices.disconnect()
    assert "Not connected" in tray.icon.toolTip()


async def test_close_hides_to_tray_unless_turned_off(qtbot, studio):
    window = QWindow()
    tray = TrayController(studio, window, lambda: None, available=True)
    window.show()
    assert window.close() is False and not window.isVisible()
    tray.open_action.trigger()
    assert window.isVisible()
    window.hide()
    tray.icon.activated.emit(QSystemTrayIcon.ActivationReason.Context)
    assert not window.isVisible()
    tray.icon.activated.emit(QSystemTrayIcon.ActivationReason.Trigger)
    assert window.isVisible()
    studio.settings.set("ui", "close_to_tray", False)
    assert tray.close_to_tray is False and window.close() is True


async def test_autostart_toggle_reflects_reality_and_quit(qtbot, studio):
    quits = []
    tray = TrayController(studio, QWindow(), lambda: quits.append(1), available=False)
    tray.autostart_action.setChecked(True)
    assert studio.autostart.enabled
    studio.autostart.fail = True
    tray.autostart_action.setChecked(False)
    assert tray.autostart_action.isChecked() and studio.autostart.enabled
    tray.quit_action.trigger()
    assert quits == [1]
