import asyncio

import pytest

pytest.importorskip("PySide6")

from ultrabarx_studio.app import build_studio
from ultrabarx_studio.domain.events import DeviceConnected, MetricsSampled, ModulesChanged
from ultrabarx_studio.domain.models import MetricSample, Module, ModuleKind
from ultrabarx_studio.infrastructure.transport.mock import MOCK_DEVICE
from ultrabarx_studio.plugins.builtin.pc_actions import PcActionsPlugin
from ultrabarx_studio.plugins.builtin.system_metrics import SystemMetricsPlugin
from ultrabarx_studio.ui.main_window import MainWindow
from ultrabarx_studio.ui.presenter import Presenter, parse_params


@pytest.fixture
async def ui(qtbot, tmp_path, monkeypatch, settings, secrets, platform):
    studio = build_studio(
        settings=settings,
        secrets=secrets,
        platform=platform,
        plugin_classes=[SystemMetricsPlugin, PcActionsPlugin],
    )
    window = MainWindow()
    qtbot.addWidget(window)
    presenter = Presenter(studio, window)
    await studio.plugins.start(studio.plugin_classes)
    presenter.refresh_static()
    yield studio, window, presenter
    await studio.stop()


def test_navigation_switches_pages(qtbot):
    window = MainWindow()
    qtbot.addWidget(window)
    assert window.page_titles() == ["Device", "Metrics", "Actions", "Plugins"]
    window.show_page(3)
    assert window.stack.currentWidget() is window.plugins_page


def test_parse_params():
    assert parse_params('a=1 b="two words"') == {"a": "1", "b": "two words"}
    assert parse_params("") == {}
    for bad in ("novalue", "=x"):
        with pytest.raises(ValueError, match="key=value"):
            parse_params(bad)


async def test_connect_and_disconnect_flow(ui):
    _studio, window, presenter = ui
    devices = window.devices_page
    assert devices.connect_button.isEnabled() and not devices.disconnect_button.isEnabled()

    await presenter.connect()
    assert "Mock CoreBAR" in devices.status.text()
    assert devices.table.rowCount() == 2
    assert devices.table.item(0, 0).text() == "dot_key"
    assert not devices.connect_button.isEnabled() and devices.disconnect_button.isEnabled()

    await presenter.disconnect()
    assert devices.status.text() == "Not connected"
    assert devices.table.rowCount() == 0
    assert devices.connect_button.isEnabled()


async def test_connect_reports_no_devices_and_errors(ui):
    studio, window, presenter = ui

    async def none(timeout=3.0):
        return []

    studio.devices.discover = none
    await presenter.connect()
    assert window.statusBar().currentMessage() == "No devices found"

    async def boom(timeout=3.0):
        raise RuntimeError("radio off")

    studio.devices.discover = boom
    await presenter.connect()
    assert "radio off" in window.statusBar().currentMessage()

    async def bad_disconnect():
        raise RuntimeError("stuck")

    real_disconnect = studio.devices.disconnect
    studio.devices.disconnect = bad_disconnect
    await presenter.disconnect()
    assert "stuck" in window.statusBar().currentMessage()
    studio.devices.disconnect = real_disconnect


async def test_metrics_page_updates_rows_in_place(ui):
    studio, window, _ = ui
    await studio.bus.publish(MetricsSampled((MetricSample("cpu.usage", 12.34, "%"),)))
    await studio.bus.publish(
        MetricsSampled((MetricSample("cpu.usage", 80.0, "%"), MetricSample("temp", 41.0, "C")))
    )
    table = window.metrics_page.table
    assert table.rowCount() == 2
    assert table.item(0, 1).text() == "80.0%"
    assert table.cellWidget(0, 2).value() == 80
    assert table.cellWidget(1, 2) is None


async def test_plugins_page_lists_status(ui):
    _, window, _ = ui
    table = window.plugins_page.table
    assert table.rowCount() == 2
    assert {table.item(r, 0).text() for r in range(2)} == {"PC actions", "System metrics"}
    assert table.item(0, 2).text() == "running"


async def test_run_action_with_params_and_errors(ui, platform):
    _, window, presenter = ui
    page = window.actions_page
    assert page.run_button.isEnabled()
    index = page.action.findData("pc.open_url")
    page.action.setCurrentIndex(index)
    page.params.setText("url=https://example.com")
    await presenter.run_selected_action()
    assert page.result.text() == "Ran pc.open_url"
    assert platform.calls == [("open_url", "https://example.com")]

    page.params.setText("url=javascript:alert(1)")
    await presenter.run_selected_action()
    assert page.result.text().startswith("Failed:")

    page.params.setText("garbage")
    await presenter.run_selected_action()
    assert "key=value" in page.result.text()


async def test_run_without_actions_is_a_noop(qtbot):
    studio = build_studio(plugin_classes=[])
    window = MainWindow()
    qtbot.addWidget(window)
    presenter = Presenter(studio, window)
    presenter.refresh_static()
    assert not window.actions_page.run_button.isEnabled()
    await presenter.run_selected_action()
    assert window.actions_page.result.text() == ""


async def _until(condition):
    for _ in range(50):
        if condition():
            return
        await asyncio.sleep(0.01)
    raise AssertionError("condition not reached")


async def test_buttons_schedule_presenter_work(ui):
    studio, window, _ = ui
    window.devices_page.connect_button.click()
    await _until(lambda: studio.devices.device is not None)
    assert studio.devices.device == MOCK_DEVICE
    window.devices_page.disconnect_button.click()
    await _until(lambda: studio.devices.device is None)


def test_modules_render_offline_and_firmware(qtbot):
    window = MainWindow()
    qtbot.addWidget(window)
    window.show_modules((Module("S1", ModuleKind.KNOB_KEY, online=False, firmware="1.2"),))
    table = window.devices_page.table
    assert [table.item(0, c).text() for c in range(4)] == ["knob_key", "S1", "offline", "1.2"]
    window.show_modules(())
    assert table.rowCount() == 0


async def test_events_drive_the_connection_view(ui):
    studio, window, _ = ui
    await studio.bus.publish(DeviceConnected(MOCK_DEVICE))
    assert window.devices_page.status.text() == "Connected to Mock CoreBAR"
    await studio.bus.publish(ModulesChanged((Module("S1", ModuleKind.DOT_KEY),)))
    assert window.devices_page.table.rowCount() == 1
