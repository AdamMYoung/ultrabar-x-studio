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


class FakePlatform:
    def __init__(self) -> None:
        self.calls: list[tuple] = []

    async def open_url(self, url):
        self.calls.append(("open_url", url))

    async def launch_program(self, command, args):
        self.calls.append(("launch", command, args))

    async def set_volume(self, percent):
        self.calls.append(("volume", percent))

    async def toggle_mute(self):
        self.calls.append(("mute",))

    async def applications(self):
        return [("Editor", "editor --new"), ("Web", "web")]

    async def change_volume(self, step):
        self.calls.append(("step", step))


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
