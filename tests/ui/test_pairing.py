"""Pairing and bar setup in the UI, against a stand-in for the paired link."""

import asyncio
import os

import pytest
from PySide6.QtCore import QObject, qInstallMessageHandler

from ultrabarx_studio.app import build_studio
from ultrabarx_studio.domain.errors import PairingRequiredError, TransportError
from ultrabarx_studio.domain.models import Module, ModuleKind
from ultrabarx_studio.infrastructure.transport.mock import MockDiscovery, MockTransport
from ultrabarx_studio.ui.pairing import PairingViewModel
from ultrabarx_studio.ui.qml_app import load_engine
from ultrabarx_studio.ui.viewmodel import StudioViewModel


class Pairable(MockTransport):
    def __init__(self):
        super().__init__()
        self.paired = False
        self.error = ""
        self.set_ups = 0

    async def connect(self, device):
        if not self.paired:
            raise PairingRequiredError("not yet")
        await super().connect(device)

    async def pair(self, device):
        if self.error:
            raise TransportError(self.error)
        self.paired = True

    async def set_up(self, device):
        if self.error:
            raise TransportError(self.error)
        self.set_ups += 1
        return [Module("K", ModuleKind.KNOB_KEY), Module("D", ModuleKind.DOT_KEY)]


@pytest.fixture
def transport():
    return Pairable()


@pytest.fixture
async def studio(settings, secrets, platform, transport):
    studio = build_studio(
        settings=settings,
        secrets=secrets,
        platform=platform,
        plugin_classes=[],
        transport=transport,
        discovery=MockDiscovery(),
    )
    # A stand-in that can be paired is treated like real hardware.
    studio.demo_device = False
    yield studio
    await studio.stop()


async def test_pairing_connects_and_setup_reports_what_it_found(studio, transport):
    main = StudioViewModel(studio)
    model = PairingViewModel(studio, main)
    assert model.link == "paired" and not model.needed
    await model.pair_bar()  # nothing to pair yet
    await model.set_up_bar()
    assert transport.set_ups == 0

    await main.connect_device()
    assert model.needed and main.status == "Could not connect: not yet"
    transport.error = "nobody there"
    await model.pair_bar()
    assert model.failed and "nobody there" in model.message and not main.connected

    transport.error = ""
    await model.pair_bar()
    assert main.connected and not model.needed and model.message == "Paired."
    await model.set_up_bar()
    assert "1 KnobKey(s) and 1 DotKey(s)" in model.message and "off and on" in model.message
    transport.error = "gone"
    await model.set_up_bar()
    assert model.failed and "gone" in model.message and model.busy == ""


def test_choosing_adb_is_saved_for_next_time(studio):
    model = PairingViewModel(studio, StudioViewModel(studio))
    assert not model.useAdb
    model.setUseAdb(True)
    assert model.useAdb and model.link == "paired" and model.switchPending
    assert not model.waitingForApproval and not model.settingUp
    model.setUseAdb(False)
    assert not model.useAdb
    model.pair()  # without an event loop these only log
    model.setUp()


@pytest.mark.parametrize(("link", "paired"), [("paired", True), ("adb", False)])
def test_the_saved_choice_picks_the_connection(settings, secrets, platform, link, paired):
    settings.set("device", "link", link)
    studio = build_studio(
        settings=settings, secrets=secrets, platform=platform, plugin_classes=[], real_device=True
    )
    assert (studio.pairing is not None) is paired and not studio.demo_device


async def test_the_device_page_offers_pairing_then_a_confirmed_setup(qtbot, studio, transport):
    warnings = []
    before = qInstallMessageHandler(lambda _t, _c, message: warnings.append(message))
    studio.settings.set("ui", "onboarded", True)
    engine, main = load_engine(studio)
    try:
        root = engine.rootObjects()[0]
        root.setProperty("page", main.pageKeys.index("device"))

        def shown(name):
            return root.findChild(QObject, name).property("visible")

        def click(name):
            root.findChild(QObject, name).clicked.emit()

        async def until(check):
            for _ in range(100):
                if check():
                    return
                await asyncio.sleep(0.01)
            raise AssertionError("did not happen")

        assert not shown("pairButton") and not shown("adbNotice")
        await main.connect_device()
        assert shown("pairButton") and not shown("setupButton")
        click("pairButton")
        await until(lambda: main.connected)
        assert not shown("pairButton") and shown("setupButton") and not shown("setupWarning")
        click("setupButton")
        assert shown("setupWarning") and transport.set_ups == 0  # asking is not agreeing
        click("setupCancel")
        assert not shown("setupWarning")
        click("setupButton")
        click("setupConfirm")
        await until(lambda: transport.set_ups == 1)
        await until(lambda: shown("pairingMessage"))
        if shot := os.environ.get("UBX_SHOT"):
            click("setupButton")
            qtbot.wait(400)
            root.grabWindow().save(shot)
    finally:
        engine.deleteLater()
        qInstallMessageHandler(before)
    assert [w for w in warnings if "qml" in w.lower()] == []
