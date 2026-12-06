"""Connects the passive window to the application: events in, user intents out."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable

import structlog

from ultrabarx_studio.app import Studio
from ultrabarx_studio.domain.events import (
    DeviceConnected,
    DeviceDisconnected,
    MetricsSampled,
    ModulesChanged,
)
from ultrabarx_studio.domain.models import ActionRequest
from ultrabarx_studio.ui.main_window import MainWindow

_log = structlog.get_logger(__name__)


def parse_params(text: str) -> dict[str, str]:
    """Parse ``key=value key2="two words"`` style input; raises ``ValueError`` on bad tokens."""
    import shlex

    params: dict[str, str] = {}
    for token in shlex.split(text):
        key, separator, value = token.partition("=")
        if not separator or not key:
            raise ValueError(f"Expected key=value, got {token!r}")
        params[key] = value
    return params


class Presenter:
    """Owns all behaviour of the window so it can be tested without clicking widgets."""

    def __init__(self, studio: Studio, window: MainWindow) -> None:
        """Subscribe to the bus and wire the window's buttons."""
        self._studio = studio
        self._window = window
        bus = studio.bus
        bus.subscribe(DeviceConnected, self._on_connected)
        bus.subscribe(DeviceDisconnected, self._on_disconnected)
        bus.subscribe(ModulesChanged, lambda e: window.show_modules(e.modules))
        bus.subscribe(MetricsSampled, lambda e: window.show_metrics(e.samples))
        window.devices_page.connect_button.clicked.connect(lambda: self.schedule(self.connect()))
        window.devices_page.disconnect_button.clicked.connect(
            lambda: self.schedule(self.disconnect())
        )
        window.actions_page.run_button.clicked.connect(
            lambda: self.schedule(self.run_selected_action())
        )

    @staticmethod
    def schedule(coro: Awaitable[None]) -> asyncio.Future[None]:
        """Run ``coro`` on the event loop (qasync in the app, pytest's loop in tests)."""
        return asyncio.ensure_future(coro)

    def refresh_static(self) -> None:
        """Push data that changes only when plugins start: plugin list and action picker."""
        self._window.show_plugins(self._studio.plugins.statuses())
        self._window.show_actions([(a.id, a.title) for a in self._studio.action_registry.all()])

    async def connect(self) -> None:
        """Discover and connect to the first device found."""
        try:
            devices = await self._studio.devices.discover()
            if not devices:
                self._window.show_message("No devices found")
                return
            await self._studio.devices.connect(devices[0])
        except Exception as exc:
            _log.exception("connect_failed")
            self._window.show_message(f"Could not connect: {exc}")

    async def disconnect(self) -> None:
        """Disconnect from the current device."""
        try:
            await self._studio.devices.disconnect()
        except Exception as exc:
            _log.exception("disconnect_failed")
            self._window.show_message(f"Could not disconnect: {exc}")

    async def run_selected_action(self) -> None:
        """Run the action chosen on the Actions page with the typed parameters."""
        page = self._window.actions_page
        action_id = page.selected_action()
        if action_id is None:
            return
        try:
            params = parse_params(page.params.text())
            await self._studio.controls.run(ActionRequest(action_id, params))
        except Exception as exc:
            page.show_result(f"Failed: {exc}")
        else:
            page.show_result(f"Ran {action_id}")

    def _on_connected(self, event: DeviceConnected) -> None:
        self._window.show_connection(f"Connected to {event.device.name}", connected=True)

    def _on_disconnected(self, _: DeviceDisconnected) -> None:
        self._window.show_connection("Not connected", connected=False)
        self._window.show_modules(())
