import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import QObject, qInstallMessageHandler
from PySide6.QtWidgets import QApplication

from ultrabarx_studio.app import build_studio
from ultrabarx_studio.domain.models import ActionRequest
from ultrabarx_studio.plugins.builtin.home_assistant import HomeAssistantPlugin
from ultrabarx_studio.plugins.builtin.pc_actions import PcActionsPlugin
from ultrabarx_studio.ui.bar import BarViewModel, dial_mode, dial_requests
from ultrabarx_studio.ui.qml_app import load_engine

KNOB = "MOD00002"


@pytest.fixture
async def studio(settings, secrets, platform):
    s = build_studio(
        settings=settings,
        secrets=secrets,
        platform=platform,
        plugin_classes=[PcActionsPlugin, HomeAssistantPlugin],
    )
    await s.plugins.start(s.plugin_classes)
    yield s
    await s.stop()


@pytest.mark.parametrize(
    ("mode", "target"),
    [("volume", "default"), ("volume", "hdmi"), ("microphone", ""), ("brightness", "light.a")],
)
def test_jobs_are_recognised_from_their_bindings(mode, target):
    assert dial_mode(*dial_requests(mode, 10, target)) == mode


def test_other_bindings_are_the_users_own():
    up, down = dial_requests("volume", 5, "")
    assert dial_mode(None, None) == ""
    assert dial_mode(up, None) == "custom"
    assert dial_mode(down, up) == "custom"
    assert dial_mode(up, ActionRequest("pc.volume_down", {"step": "1"})) == "custom"
    assert dial_mode(ActionRequest("pc.volume_up", {"step": "x"}), down) == "custom"
    assert dial_mode(*dial_requests("scenes", 5, "")) == "scenes"


async def test_microphone_light_and_chosen_output(studio, platform):
    bar = BarViewModel(studio, lambda: None)
    await studio.devices.connect((await studio.devices.discover())[0])
    bar.select("knob", KNOB, 0)
    assert [j["id"] for j in bar.inspector["jobs"]] == [
        "", "volume", "microphone", "brightness", "scenes"
    ]  # fmt: skip

    bar.setDial("volume", 5, "hdmi")
    assert (bar.inspector["target"], bar.inspector["targetParam"]) == ("hdmi", "device")
    up, _ = bar._turns(KNOB)
    await studio.controls.run(up)
    assert platform.calls[-1] == ("step", 5, "hdmi")

    bar.setDial("microphone", 2)
    assert (bar.inspector["dial"], bar.inspector["target"]) == ("microphone", "default")
    _, down = bar._turns(KNOB)
    await studio.controls.run(down)
    assert platform.calls[-1] == ("step", -2, "mic")
    await studio.controls.run(ActionRequest("pc.toggle_mic_mute", {"device": "mic1"}))
    assert platform.calls[-1] == ("mute", "mic1", "mic")

    bar.setDial("brightness", 10)  # needs a light first: nothing is bound yet
    assert bar.inspector["dial"] == "brightness" and bar.inspector["target"] == ""
    assert bar._turns(KNOB)[0].action_id == "pc.mic_volume_up"
    bar.setDial("brightness", 10, "light.a")
    cw, ccw = bar._turns(KNOB)
    assert (cw.params["step"], ccw.params["step"]) == ("10", "-10")
    assert bar.modules[1]["knob"] == "Brightness"
    bar.setDial("brightness", 10)
    bar.select("knob", KNOB, 0)  # leaving forgets the unfinished choice
    assert bar.inspector["target"] == "light.a"


async def test_the_dial_panel_offers_devices_without_warnings(studio, qtbot):
    messages = []
    qInstallMessageHandler(lambda mode, context, message: messages.append(message))
    try:
        studio.settings.set("ui", "onboarded", True)
        engine, vm = load_engine(studio)
        vm.refresh_plugins()
        bar = engine.rootContext().contextProperty("barModel")
        forms = engine.rootContext().contextProperty("forms")
        await studio.devices.connect((await studio.devices.discover())[0])
        bar.select("knob", KNOB, 0)
        for mode in ("volume", "brightness", "microphone", "scenes", ""):
            bar.setDial(mode, 5)
            QApplication.processEvents()
        bar.setDial("volume", 5)
        await forms.load("pc.volume_up")
        QApplication.processEvents()
        window = engine.rootObjects()[0]  # keep a reference while its children are used
        picker = window.findChild(QObject, "dialTarget")
        assert (picker.property("count"), picker.property("currentText")) == (2, "System default")
        engine.deleteLater()
    finally:
        qInstallMessageHandler(None)
    assert [m for m in messages if ".qml" in m] == []
