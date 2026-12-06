import pytest

pytest.importorskip("PySide6")

from ultrabarx_studio.app import build_studio
from ultrabarx_studio.domain.events import DeviceConnected, MetricsSampled, ModulesChanged
from ultrabarx_studio.domain.models import MetricSample, Module, ModuleKind
from ultrabarx_studio.infrastructure.transport.mock import MOCK_DEVICE
from ultrabarx_studio.ui.main import bind
from ultrabarx_studio.ui.main_window import MainWindow


def test_window_renders_state(qtbot):
    window = MainWindow()
    qtbot.addWidget(window)
    window.show_status("Connected")
    window.show_modules(
        (Module("S1", ModuleKind.DOT_KEY), Module("S2", ModuleKind.KNOB_KEY, online=False))
    )
    window.show_metrics((MetricSample("cpu.usage", 12.34, "%"),))
    assert window.status.text() == "Connected"
    assert window.modules.item(1).text() == "knob_key S2 (offline)"
    assert window.metrics.item(0).text() == "cpu.usage: 12.3%"


async def test_events_drive_the_view(qtbot, tmp_path, monkeypatch):
    monkeypatch.setattr("ultrabarx_studio.app.config_dir", lambda: tmp_path)
    studio = build_studio(plugin_classes=[])
    window = MainWindow()
    qtbot.addWidget(window)
    bind(studio, window)
    await studio.bus.publish(DeviceConnected(MOCK_DEVICE))
    await studio.bus.publish(ModulesChanged((Module("S1", ModuleKind.DOT_KEY),)))
    await studio.bus.publish(MetricsSampled((MetricSample("m", 1.0),)))
    assert "Mock CoreBAR" in window.status.text() and window.modules.count() == 1
    assert window.metrics.count() == 1
