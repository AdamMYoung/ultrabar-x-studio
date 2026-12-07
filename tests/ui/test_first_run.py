"""First-run setup: shown once, only the device is required, honest about the demo device."""

import asyncio

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import QMetaObject, QObject, qInstallMessageHandler
from PySide6.QtWidgets import QApplication

from ultrabarx_studio.app import build_studio
from ultrabarx_studio.domain.errors import PairingRequiredError
from ultrabarx_studio.domain.scenes import Scene
from ultrabarx_studio.infrastructure.transport.mock import MockTransport
from ultrabarx_studio.ui.qml_app import QML_DIR, load_engine
from ultrabarx_studio.ui.viewmodel import StudioViewModel


@pytest.fixture
async def studio(settings, secrets, platform):
    studio = build_studio(settings=settings, secrets=secrets, platform=platform)
    await studio.plugins.start(studio.plugin_classes)
    yield studio
    await studio.stop()


async def until(condition):
    for _ in range(200):
        QApplication.processEvents()  # Qt timers only fire when Qt gets a turn
        if condition():
            return
        await asyncio.sleep(0.01)
    raise AssertionError("condition never became true")


def press(root, name):
    button = root.findChild(QObject, name)
    assert button.property("enabled"), name
    QMetaObject.invokeMethod(button, "click")


async def test_setup_runs_once_and_lands_on_the_bar_with_a_hint(qtbot, studio, settings):
    engine, vm = load_engine(studio)
    try:
        vm.refresh_plugins()
        root = engine.rootObjects()[0]
        setup = root.findChild(QObject, "firstRun")
        assert setup is not None and not vm.onboarded and vm.demoDevice
        assert root.findChild(QObject, "shell").property("visible") is False
        await until(lambda: vm.foundDevices)
        assert root.findChild(QObject, "setupNext").property("enabled") is False
        await vm.connect_to(vm.foundDevices[0]["serial"])

        press(root, "setupNext")
        assert setup.property("step") == 1
        assert root.findChild(QObject, "setupNext").property("enabled") is False
        setup.setProperty("template", "monitoring")
        press(root, "setupNext")
        await until(lambda: studio.scenes.active_id == "monitoring")
        press(root, "setupBack")
        press(root, "setupNext")  # going forward again adds no second scene
        assert [s.id for s in studio.scenes.scenes] == ["monitoring"]
        press(root, "setupSkip")
        assert setup.property("step") == 3

        press(root, "setupNext")
        assert vm.onboarded and settings.get("ui", "onboarded") is True
        assert root.property("page") == 0 and root.property("barHint") is True
        assert root.findChild(QObject, "shell").property("visible") is True

        vm.restartOnboarding()
        assert root.findChild(QObject, "firstRunLoader").property("active") is True
    finally:
        engine.deleteLater()


async def test_search_and_connect_failures_are_explained(settings, secrets, platform):
    class Refusing(MockTransport):
        async def connect(self, device):
            raise PairingRequiredError("approve this computer on the Core")

    studio = build_studio(
        settings=settings,
        secrets=secrets,
        platform=platform,
        plugin_classes=[],
        transport=Refusing(),
    )
    vm = StudioViewModel(studio)
    try:
        await vm.connect_to("unknown")
        await vm.search_devices()
        assert vm.searched and vm.status == "" and not vm.connectFailed
        await vm.connect_to(vm.foundDevices[0]["serial"])
        assert vm.connectFailed and "approve this computer" in vm.status and not vm.connecting

        async def nothing(timeout=3.0):
            return []

        studio.devices.discover = nothing
        await vm.search_devices()
        assert vm.searched and vm.foundDevices == [] and vm.status == "No devices found"

        async def broken(timeout=3.0):
            raise OSError("network down")

        studio.devices.discover = broken
        vm.searchDevices()
        await until(lambda: vm.searched and vm.connectFailed)
        assert vm.status == "Could not search: network down"
    finally:
        await studio.stop()


async def test_every_page_loads_without_qml_warnings(qtbot, studio):
    messages = []
    previous = qInstallMessageHandler(lambda kind, context, text: messages.append(text))
    try:
        engine, vm = load_engine(studio)
        try:
            vm.refresh_plugins()
            root = engine.rootObjects()[0]
            app = QApplication.instance()
            for onboarded in (False, True):
                if onboarded:
                    vm.finishOnboarding()
                    await vm.connect_device()
                    studio.scenes.add(Scene("dev", "Developer"))
                    await vm.activate_scene("dev")
                    await studio.metrics.sample_once()
                for page in range(len(vm.pageKeys)):
                    root.setProperty("page", page)
                    app.processEvents()
                    await asyncio.sleep(0.02)
        finally:
            engine.deleteLater()
            app.processEvents()
    finally:
        qInstallMessageHandler(previous)
    assert messages == []


def test_first_run_search_waits_for_the_event_loop():
    """Opening setup before the loop runs must not start the search synchronously."""
    source = (QML_DIR / "FirstRun.qml").read_text(encoding="utf-8")
    assert "Component.onCompleted" not in source


def test_asking_without_an_event_loop_is_ignored(qapp, settings, secrets, platform):
    studio = build_studio(settings=settings, secrets=secrets, platform=platform, plugin_classes=[])
    vm = StudioViewModel(studio)
    vm.searchDevices()  # no loop running: nothing happens and nothing is raised
    assert not vm.searched and not vm.connecting
