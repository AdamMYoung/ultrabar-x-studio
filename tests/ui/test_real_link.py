"""Connecting to real hardware from the UI; the link itself is stood in for."""

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import QObject, qInstallMessageHandler

from ultrabarx_studio.app import build_studio
from ultrabarx_studio.domain.errors import TransportError
from ultrabarx_studio.domain.models import DeviceInfo
from ultrabarx_studio.infrastructure.transport.mock import MockTransport
from ultrabarx_studio.ui.qml_app import load_engine
from ultrabarx_studio.ui.viewmodel import StudioViewModel


class Link(MockTransport):
    def __init__(self, *reachable):
        super().__init__()
        self.reachable = set(reachable)
        self.tried = []

    async def connect(self, device):
        self.tried.append(device.address)
        if device.address not in self.reachable:
            raise TransportError("Could not reach the Core")
        await super().connect(device)


class Found:
    def __init__(self, *devices):
        self.devices = list(devices)

    async def discover(self, timeout=3.0):
        return self.devices


def real(settings, secrets, platform, link, found):
    studio = build_studio(
        discovery=found,
        transport=link,
        settings=settings,
        secrets=secrets,
        platform=platform,
        plugin_classes=[],
    )
    studio.demo_device = False
    return studio


ONE = DeviceInfo("CORE1", "192.168.1.20")


async def test_a_typed_address_connects_and_is_remembered(settings, secrets, platform, qtbot):
    link = Link("192.168.1.20")
    studio = real(settings, secrets, platform, link, Found())
    vm = StudioViewModel(studio)
    await vm.connect_address("   ")
    assert link.tried == []
    await vm.connect_address(" 192.168.1.20 ")
    assert vm.deviceName and not vm.connectFailed
    assert settings.get("device", "last")["address"] == "192.168.1.20"
    await studio.stop()


async def test_the_known_address_is_tried_before_searching(settings, secrets, platform, qtbot):
    settings.set("device", "last", {"serial": "CORE1", "address": "192.168.1.20"})
    impostor = DeviceInfo("CORE1", "192.168.1.66")
    link = Link("192.168.1.20", "192.168.1.66")
    studio = real(settings, secrets, platform, link, Found(impostor))
    vm = StudioViewModel(studio)
    await vm.connect_device()
    assert link.tried == ["192.168.1.20"]
    await studio.stop()


async def test_a_core_that_moved_is_found_by_its_serial(settings, secrets, platform, qtbot):
    settings.set("device", "last", {"serial": "CORE1", "address": "192.168.1.9"})
    link = Link("192.168.1.20")
    other = DeviceInfo("CORE2", "192.168.1.30")
    studio = real(settings, secrets, platform, link, Found(other, ONE))
    vm = StudioViewModel(studio)
    await vm.connect_device()
    assert link.tried == ["192.168.1.9", "192.168.1.20"]
    assert settings.get("device", "last")["address"] == "192.168.1.20"
    await studio.stop()


async def test_several_new_cores_are_offered_not_guessed(settings, secrets, platform, qtbot):
    link = Link()
    found = Found(ONE, DeviceInfo("CORE2", "192.168.1.30"))
    studio = real(settings, secrets, platform, link, found)
    vm = StudioViewModel(studio)
    await vm.connect_device()
    assert link.tried == [] and "Choose" in vm.status and len(vm.foundDevices) == 2
    found.devices = []
    await vm.connect_device()
    assert vm.status == "No devices found" and vm.connectFailed
    await studio.stop()


@pytest.mark.parametrize(
    ("onboarded", "remembered", "tries"),
    [(True, True, 1), (False, True, 0), (True, False, 0)],
)
async def test_startup_reconnects_only_when_set_up(
    settings, secrets, platform, qtbot, onboarded, remembered, tries
):
    settings.set("ui", "onboarded", onboarded)
    if remembered:
        settings.set("device", "last", {"serial": "CORE1", "address": "192.168.1.20"})
    link = Link("192.168.1.20")
    studio = real(settings, secrets, platform, link, Found())
    await StudioViewModel(studio).reconnect_last()
    assert len(link.tried) == tries
    await studio.stop()


async def test_a_broken_memory_is_ignored(settings, secrets, platform, qtbot):
    settings.set("ui", "onboarded", True)
    settings.set("device", "last", {"serial": "CORE1"})
    link = Link()
    studio = real(settings, secrets, platform, link, Found())
    await StudioViewModel(studio).reconnect_last()
    assert link.tried == []
    await studio.stop()


@pytest.mark.parametrize("demo", [False, True])
async def test_the_real_link_shows_its_risk_and_an_address_box(
    settings, secrets, platform, qtbot, demo
):
    studio = real(settings, secrets, platform, Link(), Found())
    studio.demo_device = demo
    messages = []
    qInstallMessageHandler(lambda mode, context, message: messages.append(message))
    try:
        engine, _vm = load_engine(studio)
        root = engine.rootObjects()[0]
        for name in ("adbNotice", "addressEntry"):
            assert root.findChild(QObject, name).property("visible") is not demo, name
        engine.deleteLater()
    finally:
        qInstallMessageHandler(None)
    assert [m for m in messages if ".qml" in m] == []
    await studio.stop()
