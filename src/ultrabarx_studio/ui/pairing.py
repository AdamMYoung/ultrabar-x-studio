"""View-model for pairing with a Core and preparing its bar for Studio."""

from __future__ import annotations

import asyncio
from collections.abc import Coroutine
from typing import Any

import structlog
from PySide6.QtCore import Property, QObject, Signal, Slot

from ultrabarx_studio.app import Studio
from ultrabarx_studio.domain.models import ModuleKind
from ultrabarx_studio.ui.viewmodel import StudioViewModel

_log = structlog.get_logger(__name__)


class PairingViewModel(QObject):
    """What ``PairingCard.qml`` binds to."""

    changed = Signal()

    def __init__(self, studio: Studio, main: StudioViewModel) -> None:
        """Follow ``main`` for which Core is concerned."""
        super().__init__()
        self._studio = studio
        self._main = main
        self._busy = ""
        self._message = ""
        self._failed = False
        self._tasks: set[asyncio.Task[None]] = set()
        main.changed.connect(self.changed)

    @Property(str, constant=True)  # type: ignore[arg-type]
    def link(self) -> str:
        """``demo``, ``paired`` or ``adb``: the connection in use since Studio started."""
        if self._studio.demo_device:
            return "demo"
        return "paired" if self._studio.pairing is not None else "adb"

    @Property(bool, notify=changed)  # type: ignore[arg-type]
    def useAdb(self) -> bool:
        """The chosen connection for the next start."""
        return self._studio.settings.get("device", "link", "paired") == "adb"

    @Slot(bool)
    def setUseAdb(self, use: bool) -> None:
        """Choose the connection; takes effect the next time Studio starts."""
        self._studio.settings.set("device", "link", "adb" if use else "paired")
        self.changed.emit()

    @Property(bool, notify=changed)  # type: ignore[arg-type]
    def needed(self) -> bool:
        """True when the last Core tried has not approved Studio."""
        return self._studio.pairing is not None and self._main.unpaired is not None

    @Property(str, notify=changed)  # type: ignore[arg-type]
    def busy(self) -> str:
        """``pairing``, ``setup`` or empty."""
        return self._busy

    @Property(bool, notify=changed)  # type: ignore[arg-type]
    def waitingForApproval(self) -> bool:
        """True while the user has to approve on the Core."""
        return self._busy == "pairing"

    @Property(bool, notify=changed)  # type: ignore[arg-type]
    def settingUp(self) -> bool:
        """True while the bar is being set up."""
        return self._busy == "setup"

    @Property(bool, notify=changed)  # type: ignore[arg-type]
    def switchPending(self) -> bool:
        """True when the chosen connection differs from the one in use."""
        return self.useAdb != (self.link == "adb")

    @Property(str, notify=changed)  # type: ignore[arg-type]
    def message(self) -> str:
        """How the last pairing or setup ended."""
        return self._message

    @Property(bool, notify=changed)  # type: ignore[arg-type]
    def failed(self) -> bool:
        """True when :attr:`message` is an error."""
        return self._failed

    @Slot()
    def pair(self) -> None:
        """Ask the Core to trust Studio."""
        self._spawn(self.pair_bar())

    async def pair_bar(self) -> None:
        """Awaitable form of :meth:`pair`."""
        pairing, device = self._studio.pairing, self._main.unpaired
        if pairing is None or device is None or self._busy:
            return
        self._start("pairing")
        try:
            await pairing.pair(device)
        except Exception as exc:
            _log.warning("pairing_failed", error=str(exc))
            self._finish(self.tr("Could not pair: {}").format(exc), failed=True)
            return
        self._finish(self.tr("Paired."))
        await self._main.connect_known(device)

    @Slot()
    def setUp(self) -> None:
        """Replace the Core's layout; QML asks the user to confirm first."""
        self._spawn(self.set_up_bar())

    async def set_up_bar(self) -> None:
        """Awaitable form of :meth:`setUp`."""
        pairing, device = self._studio.pairing, self._studio.devices.device
        if pairing is None or device is None or self._busy:
            return
        self._start("setup")
        try:
            modules = await pairing.set_up(device)
        except Exception as exc:
            _log.warning("setup_failed", error=str(exc))
            self._finish(self.tr("Could not set up the bar: {}").format(exc), failed=True)
            return
        knobs = sum(m.kind is ModuleKind.KNOB_KEY for m in modules)
        keys = sum(m.kind is ModuleKind.DOT_KEY for m in modules)
        found = self.tr("Set up {} KnobKey(s) and {} DotKey(s).").format(knobs, keys)
        restart = self.tr("Now power the Core off and on to start using them.")
        self._finish(f"{found} {restart}")
        try:
            await self._studio.devices.refresh_modules()
        except Exception:
            _log.info("refresh_after_setup_failed", exc_info=True)

    def _start(self, busy: str) -> None:
        self._busy, self._message, self._failed = busy, "", False
        self.changed.emit()

    def _finish(self, message: str, *, failed: bool = False) -> None:
        self._busy, self._message, self._failed = "", message, failed
        self.changed.emit()

    def _spawn(self, coro: Coroutine[Any, Any, None]) -> None:
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:  # asked before the app's loop started, or after it ended
            coro.close()
            _log.warning("no_event_loop", task=coro.__qualname__)
            return
        task = loop.create_task(coro)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
