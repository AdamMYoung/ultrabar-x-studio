"""Shared fixtures: in-memory fakes for every port."""

from __future__ import annotations

import pytest

from ultrabarx_studio.application.event_bus import InProcessEventBus


class MemorySettings:
    def __init__(self) -> None:
        self.data: dict[tuple[str, str], object] = {}

    def get(self, namespace, key, default=None):
        return self.data.get((namespace, key), default)

    def set(self, namespace, key, value):
        self.data[(namespace, key)] = value


class MemorySecrets:
    def __init__(self) -> None:
        self.data: dict[tuple[str, str], str] = {}

    def get(self, namespace, key):
        return self.data.get((namespace, key))

    def set(self, namespace, key, value):
        self.data[(namespace, key)] = value

    def delete(self, namespace, key):
        self.data.pop((namespace, key), None)


def _extra(device, mic):
    return (*([device] if device else []), *(["mic"] if mic else []))


class FakePlatform:
    def __init__(self) -> None:
        self.calls: list[tuple] = []

    async def open_url(self, url):
        self.calls.append(("open_url", url))

    async def launch_program(self, command, args):
        self.calls.append(("launch", command, args))

    async def set_volume(self, percent, device="", *, mic=False):
        self.calls.append(("volume", percent, *_extra(device, mic)))

    async def toggle_mute(self, device="", *, mic=False):
        self.calls.append(("mute", *_extra(device, mic)))

    playing = None

    async def now_playing(self, player):
        return self.playing

    async def media_command(self, player, command):
        self.calls.append((player, command))

    async def media_change_volume(self, player, step):
        self.calls.append((player, "volume", step))

    async def audio_devices(self, *, mic=False):
        return [("mic1", "Desk mic")] if mic else [("hdmi", "Monitor speakers")]

    async def applications(self):
        return [("Editor", "editor --new"), ("Web", "web")]

    async def change_volume(self, step, device="", *, mic=False):
        self.calls.append(("step", step, *_extra(device, mic)))


@pytest.fixture
def bus() -> InProcessEventBus:
    return InProcessEventBus()


@pytest.fixture
def settings() -> MemorySettings:
    return MemorySettings()


@pytest.fixture
def secrets() -> MemorySecrets:
    return MemorySecrets()


@pytest.fixture
def platform() -> FakePlatform:
    return FakePlatform()
