"""A listen-only link to a real Core: its module bus, watched over Wi-Fi ADB.

Nothing is sent on the bus and nothing is changed on the Core. The only things run there are
``candump`` and, when the bus has been quiet, ``true`` to check the link is still alive.
"""

from __future__ import annotations

import asyncio
import contextlib
import time
from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager
from typing import Protocol

import structlog

from ultrabarx_studio.domain.errors import TransportError
from ultrabarx_studio.domain.gestures import GestureRecognizer
from ultrabarx_studio.domain.models import (
    CoreCommand,
    DeviceInfo,
    InputEvent,
    Module,
    ModuleKind,
)
from ultrabarx_studio.infrastructure.transport.canbus import (
    Message,
    MessageAssembler,
    ModuleTracker,
    key_report,
    parse_candump,
    turn_delta,
)

QUIET_AFTER = 12.0
"""Seconds without a frame before checking the link; the Core polls modules about every 5."""
_log = structlog.get_logger(__name__)


class AdbLink(Protocol):
    """The part of ``AdbClient`` this transport uses."""

    async def connect(self) -> None:
        """Reach the device."""
        ...

    async def disconnect(self) -> None:
        """Let go of the device."""
        ...

    async def shell(self, *args: str) -> str:
        """Run a command and return its output."""
        ...

    def stream(self, *args: str) -> AbstractAsyncContextManager[AsyncIterator[str]]:
        """Lines of a long-running command."""
        ...


class AdbBusTransport:
    """A ``DeviceTransport`` that turns bus traffic into modules and gestures.

    A module says who it is only when it is attached or powers up. What has been learnt is
    remembered per Core, and such a module is listed as soon as it is heard again.
    """

    def __init__(
        self,
        link_to: Callable[[str], AdbLink],
        *,
        wants_double: Callable[[InputEvent], bool] = lambda _: False,
        recall: Callable[[str], dict[int, tuple[str, int]]] = lambda _: {},
        remember: Callable[[str, dict[int, tuple[str, int]]], None] = lambda _core, _known: None,
        clock: Callable[[], float] = time.monotonic,
        settle: float = 0.5,
        quiet_after: float = QUIET_AFTER,
        tick: float = 1.0,
    ) -> None:
        """``link_to`` makes an ADB link for an address; times are in seconds.

        ``recall`` and ``remember`` keep module identities per Core between runs.
        """
        self._link_to = link_to
        self._recall = recall
        self._remember = remember
        self._clock = clock
        self._settle = settle
        self._quiet_after = quiet_after
        self._tick = tick
        self._gestures = GestureRecognizer(wants_double)
        self._tracker = ModuleTracker()
        self._serial = ""
        self._link: AdbLink | None = None
        self._tasks: list[asyncio.Task[None]] = []
        self._events: asyncio.Queue[InputEvent | None] = asyncio.Queue()
        self._changes: asyncio.Queue[Module | None] = asyncio.Queue()
        self._reported: dict[str, Module] = {}
        self._heard = 0.0
        self._wake = asyncio.Event()

    async def connect(self, device: DeviceInfo) -> None:
        """Connect and start listening."""
        await self.disconnect()
        link = self._link_to(device.address)
        await self._reach(link)
        if device.serial != self._serial:
            self._tracker = ModuleTracker(self._recall(device.serial))
            self._serial = device.serial
        self._link = link
        self._events, self._changes = asyncio.Queue(), asyncio.Queue()
        self._gestures.reset()
        self._heard = self._clock()
        self._tasks = [asyncio.create_task(self._listen(link)), asyncio.create_task(self._watch())]
        await asyncio.sleep(self._settle)
        if self._link is not link:
            raise TransportError("Connected, but could not listen to the Core's module bus.")
        # What is known now is the inventory; only later differences are changes.
        self._reported = {m.serial: m for m in self._tracker.modules(self._clock())}
        while not self._changes.empty():
            self._changes.get_nowait()

    async def _reach(self, link: AdbLink) -> None:
        """Connect, replacing the connection only if the one ``adb`` already has is dead.

        ``adb`` shares one connection between everything on this computer, so dropping it
        would cut off another Studio, or the user's own ``adb`` session.
        """
        await link.connect()
        try:
            await link.shell("true")
        except TransportError:
            await link.disconnect()
            await link.connect()

    async def disconnect(self) -> None:
        """Stop listening, which also stops ``candump`` on the Core."""
        link, self._link = self._link, None
        self._end_streams()
        tasks, self._tasks = self._tasks, []
        for task in tasks:
            task.cancel()
        for task in tasks:
            with contextlib.suppress(asyncio.CancelledError):
                await task
        self._gestures.reset()
        if link is not None:
            await link.disconnect()

    async def list_modules(self) -> list[Module]:
        """Modules identified so far."""
        self._require_connected()
        return self._tracker.modules(self._clock())

    async def input_events(self) -> AsyncIterator[InputEvent]:
        """Gestures, until the link closes or drops."""
        queue = self._events
        while (event := await queue.get()) is not None:
            yield event
        queue.put_nowait(None)  # so a later reader ends too

    async def module_changes(self) -> AsyncIterator[Module]:
        """Modules appearing or going on or offline, until the link closes or drops."""
        queue = self._changes
        while (module := await queue.get()) is not None:
            yield module
        queue.put_nowait(None)

    async def send(self, command: CoreCommand) -> None:
        """Always refused: this link only listens."""
        self._require_connected()
        raise TransportError("This connection only listens; it cannot send commands to the Core.")

    def _require_connected(self) -> None:
        if self._link is None:
            raise TransportError("Not connected")

    def _end_streams(self) -> None:
        self._events.put_nowait(None)
        self._changes.put_nowait(None)

    def _lost(self, link: AdbLink, reason: str) -> None:
        """The link dropped by itself: end the streams so the caller reconnects."""
        if self._link is not link:
            return
        _log.info("core_link_lost", reason=reason)
        self._link = None
        self._gestures.reset()
        self._end_streams()
        for task in self._tasks:
            if task is not asyncio.current_task():
                task.cancel()

    async def _listen(self, link: AdbLink) -> None:
        assembler = MessageAssembler()
        try:
            async with link.stream("candump", "can0") as lines:
                async for line in lines:
                    frame = parse_candump(line)
                    if frame is None:
                        continue
                    self._heard = self._clock()
                    message = assembler.feed(*frame)
                    if message is not None:
                        self._take(message)
        except TransportError as exc:
            self._lost(link, str(exc))
        else:
            self._lost(link, "the listener ended")

    async def _watch(self) -> None:
        """Do what is due because time passed: long presses, offline modules, a dead link."""
        while (link := self._link) is not None:
            now = self._clock()
            deadline = self._gestures.next_deadline()
            wait = self._tick if deadline is None else min(self._tick, max(0.0, deadline - now))
            self._wake.clear()
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self._wake.wait(), wait)
            now = self._clock()
            self._publish(self._gestures.poll(now))
            self._notice_changes(now)
            if now - self._heard >= self._quiet_after:
                try:
                    await link.shell("true")
                except TransportError as exc:
                    self._lost(link, str(exc))
                    return
                self._heard = self._clock()

    def _take(self, message: Message) -> None:
        now = self._clock()
        before = self._tracker.known
        self._tracker.observe(message, now)
        if self._tracker.known != before:
            self._remember(self._serial, self._tracker.known)
        self._notice_changes(now)
        if message.from_module and not message.is_reply:
            self._publish(self._gestures_from(message, now))
        self._wake.set()

    def _gestures_from(self, message: Message, now: float) -> list[InputEvent]:
        module = self._tracker.module_at(message.address, now)
        if module is None:
            return []  # without its kind, a key press and a dial turn cannot be told apart
        if module.kind is ModuleKind.KNOB_KEY and message.source_device == 1:
            amount = turn_delta(message)
            return [] if amount is None else self._gestures.turn(module.serial, "knob", amount)
        key_part = {ModuleKind.DOT_KEY: 1, ModuleKind.KNOB_KEY: 2}.get(module.kind)
        report = key_report(message)
        if message.source_device != key_part or report is None:
            return []
        index, state = report
        if index >= module.capabilities.buttons:
            return []
        return self._gestures.key(module.serial, f"key{index + 1}", state, now)

    def _publish(self, events: list[InputEvent]) -> None:
        for event in events:
            self._events.put_nowait(event)

    def _notice_changes(self, now: float) -> None:
        for module in self._tracker.modules(now):
            if self._reported.get(module.serial) != module:
                self._reported[module.serial] = module
                self._changes.put_nowait(module)
