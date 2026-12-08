"""The paired link to a Core over its own encrypted service: no ADB.

Pairing is approved once on the Core's screen and yields a token. Setting up a bar writes a
layout that assigns every gesture to Studio; after a restart the Core then reports presses as
requests to the computer. Knob turns only arrive as a volume level, without saying which knob.
"""

from __future__ import annotations

import asyncio
import contextlib
import uuid
from collections import deque
from collections.abc import AsyncIterator, Awaitable, Callable

import structlog

from ultrabarx_studio.domain.errors import PairingRequiredError, TransportError
from ultrabarx_studio.domain.models import (
    PRODUCT_IDS,
    CoreCommand,
    DeviceInfo,
    InputEvent,
    InputKind,
    Module,
    ModuleKind,
)
from ultrabarx_studio.domain.ports import SecretStore
from ultrabarx_studio.infrastructure.transport import core_layout
from ultrabarx_studio.infrastructure.transport.core_link import CoreLink
from ultrabarx_studio.infrastructure.transport.paired_cores import PairedCores

CLIENT = {"id": "ultrabarx-studio", "name": "UltraBar X Studio"}
NAMESPACE = "corebridge"
MAX_TOKEN = 4096

_SIGN_IN, _PAIR, _KEEP_ALIVE = 100, 101, 20
_WRITE_LAYOUTS, _WRITE_MODULES = 1108, 30300
_SEARCH, _STOP_SEARCH, _FOUND, _STATUS = 30100, 30101, 30102, 30730
_FROM_CORE = 1000000

_log = structlog.get_logger(__name__)

Open = Callable[[str, str | None], Awaitable[CoreLink]]


class _Session:
    """A signed-in connection: matches replies to requests and passes on everything else."""

    def __init__(
        self, link: CoreLink, handle: Callable[[dict[str, object]], Awaitable[None]], timeout: float
    ) -> None:
        self._link = link
        self._handle = handle
        self._timeout = timeout
        self._pending: dict[str, asyncio.Future[dict[str, object]]] = {}
        self.reader = asyncio.create_task(self._read())
        """Ends when the connection does."""

    async def _read(self) -> None:
        try:
            while True:
                frame = await self._link.receive()
                waiting = self._pending.pop(str(frame.get("id")), None)
                if waiting is not None and "code" in frame and not waiting.done():
                    waiting.set_result(frame)
                else:
                    await self._handle(frame)
        except TransportError as exc:
            for waiting in self._pending.values():
                if not waiting.done():
                    waiting.set_exception(TransportError(str(exc)))
            self._pending.clear()

    async def request(self, act: int, data: object) -> dict[str, object]:
        """Send and wait for the reply."""
        if self.reader.done():
            raise TransportError("The connection to the Core was lost.")
        ident = str(uuid.uuid4())
        reply: asyncio.Future[dict[str, object]] = asyncio.get_running_loop().create_future()
        self._pending[ident] = reply
        try:
            await self._link.send({"id": ident, "act": act, "data": data})
            return await asyncio.wait_for(reply, self._timeout)
        except TimeoutError as exc:
            raise TransportError("The Core did not answer.") from exc
        finally:
            self._pending.pop(ident, None)

    async def send(self, frame: dict[str, object]) -> None:
        """Send without waiting."""
        await self._link.send(frame)

    async def close(self) -> None:
        """Stop reading and hang up."""
        self.reader.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await self.reader
        await self._link.close()


class CoreBridgeTransport:
    """A ``DeviceTransport`` and ``BarPairing`` over the Core's encrypted service."""

    def __init__(
        self,
        open_link: Open,
        secrets: SecretStore,
        cores: PairedCores,
        *,
        reading: Callable[[str], float | None] = lambda _: None,
        heartbeat: float = 5.0,
        timeout: float = 10.0,
        approval: float = 60.0,
        search: float = 60.0,
    ) -> None:
        """``reading`` supplies ``CPU``, ``MEMORY`` and ``STORAGE`` percentages for the Core.

        Times are in seconds.
        """
        self._open = open_link
        self._secrets = secrets
        self._cores = cores
        self._reading = reading
        self._heartbeat = heartbeat
        self._timeout = timeout
        self._approval = approval
        self._search = search
        self._session: _Session | None = None
        self._core = ""
        self._online: dict[str, bool] = {}
        self._reported: dict[str, Module] = {}
        self._events: asyncio.Queue[InputEvent | None] = asyncio.Queue()
        self._changes: asyncio.Queue[Module | None] = asyncio.Queue()
        self._watching: asyncio.Task[None] | None = None
        self._level = 50
        self._seen: deque[str] = deque(maxlen=64)

    # --- DeviceTransport ---------------------------------------------------------------------
    async def connect(self, device: DeviceInfo) -> None:
        """Sign in with the stored token; raises ``PairingRequiredError`` without one."""
        await self.disconnect()
        self._events, self._changes = asyncio.Queue(), asyncio.Queue()
        self._core, self._level = device.serial, 50
        session = await self._sign_in(device, self._on_frame)
        try:
            self._online = await self._status(session)
        except TransportError:
            await session.close()
            raise
        self._session = session
        self._reported = {m.serial: m for m in self._modules()}
        self._watching = asyncio.create_task(self._watch(session))

    async def disconnect(self) -> None:
        """Hang up."""
        session, self._session = self._session, None
        watching, self._watching = self._watching, None
        if watching is not None:
            watching.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await watching
        self._events.put_nowait(None)
        self._changes.put_nowait(None)
        if session is not None:
            await session.close()

    async def list_modules(self) -> list[Module]:
        """The modules set up on this Core, plus any other the Core mentions."""
        self._require_connected()
        return self._modules()

    async def input_events(self) -> AsyncIterator[InputEvent]:
        """Gestures, until the link closes or drops."""
        queue = self._events
        while (event := await queue.get()) is not None:
            yield event
        queue.put_nowait(None)  # so a later reader ends too

    async def module_changes(self) -> AsyncIterator[Module]:
        """Modules going on or offline, until the link closes or drops."""
        queue = self._changes
        while (module := await queue.get()) is not None:
            yield module
        queue.put_nowait(None)

    async def send(self, command: CoreCommand) -> None:
        """Always refused: no command is known for this link."""
        self._require_connected()
        raise TransportError("Studio cannot send that command over this connection.")

    # --- BarPairing ------------------------------------------------------------------------
    async def pair(self, device: DeviceInfo) -> None:
        """Ask to be trusted and wait for approval on the Core's screen."""
        link = await self._open(device.address, None)
        try:
            ident = str(uuid.uuid4())
            await link.send({"id": ident, "act": _PAIR, "data": CLIENT})
            token = await asyncio.wait_for(self._approved(link, ident), self._approval)
        except TimeoutError as exc:
            raise TransportError("Nobody approved the request on the Core in time.") from exc
        finally:
            await link.close()
        self._secrets.set(NAMESPACE, device.serial, token)
        self._cores.set_pin(device.serial, link.fingerprint)

    async def set_up(self, device: DeviceInfo) -> list[Module]:
        """REPLACE the Core's module list and layouts so every gesture reaches Studio.

        The Core uses the new layout after it is restarted. Nothing is written if no KnobKey
        or DotKey is found.
        """
        found: dict[str, core_layout.FoundModule] = {}

        async def collect(frame: dict[str, object]) -> None:
            match frame:
                case {
                    "act": act,
                    "data": {
                        "serialNumber": str(serial),
                        "productId": int(product),
                        "interfaceType": "can",
                        "netId": int(net_id),
                        "workMode": int(mode),
                    },
                } if act == _FOUND and serial and "/" not in serial and len(serial) <= 64:
                    kind = PRODUCT_IDS.get(product, ModuleKind.UNKNOWN)
                    if core_layout.supported(kind):
                        found[serial] = core_layout.FoundModule(serial, kind, net_id, mode)

        session = await self._sign_in(device, collect)
        try:
            await self._accepted(session, _SEARCH, "can")
            try:
                left = self._search
                while left > 0:
                    await asyncio.sleep(min(self._heartbeat, left))
                    left -= self._heartbeat
                    await self._accepted(session, _KEEP_ALIVE, None)
            finally:
                with contextlib.suppress(TransportError):
                    await session.request(_STOP_SEARCH, None)
            modules = sorted(found.values(), key=lambda m: m.serial)
            if not modules:
                raise TransportError("No KnobKey or DotKey was found, so nothing was changed.")
            configuration, layouts = core_layout.build(modules)
            await self._accepted(session, _WRITE_MODULES, configuration)
            await self._accepted(session, _WRITE_LAYOUTS, layouts)
        finally:
            await session.close()
        self._cores.set_modules(device.serial, [(m.serial, m.kind) for m in modules])
        return [Module(m.serial, m.kind) for m in modules]

    # --- inside --------------------------------------------------------------------------
    async def _approved(self, link: CoreLink, ident: str) -> str:
        while True:
            frame = await link.receive()
            if frame.get("id") != ident:
                continue
            if frame.get("code") != 200:
                raise TransportError("The Core refused to pair.")
            match frame.get("data"):
                case {"token": str(token)} if 0 < len(token) <= MAX_TOKEN:
                    return token
                case {"state": 0}:
                    continue
                case _:
                    raise TransportError("The Core's approval held no token.")

    async def _sign_in(
        self, device: DeviceInfo, handle: Callable[[dict[str, object]], Awaitable[None]]
    ) -> _Session:
        token = self._secrets.get(NAMESPACE, device.serial)
        pin = self._cores.pin(device.serial)
        if not token or not pin:
            raise PairingRequiredError("This Core has not approved Studio yet.")
        session = _Session(await self._open(device.address, pin), handle, self._timeout)
        try:
            reply = await session.request(_SIGN_IN, token)
        except TransportError:
            await session.close()
            raise
        if reply.get("code") != 200:
            await session.close()
            raise PairingRequiredError("The Core no longer accepts Studio. Pair again.")
        return session

    async def _accepted(self, session: _Session, act: int, data: object) -> dict[str, object]:
        reply = await session.request(act, data)
        if reply.get("code") != 200:
            raise TransportError(f"The Core refused a request (code {reply.get('code')}).")
        return reply

    async def _status(self, session: _Session) -> dict[str, bool]:
        entries = (await self._accepted(session, _STATUS, [])).get("data")
        online = {}
        for entry in entries if isinstance(entries, list) else []:
            match entry:
                case {"serialNo": str(serial), "online": bool(state)} if serial:
                    online[serial] = state
        return online

    def _modules(self) -> list[Module]:
        known = dict(self._cores.modules(self._core))
        extra = {serial: ModuleKind.UNKNOWN for serial in self._online if serial not in known}
        return [
            Module(serial, kind, online=self._online.get(serial, False))
            for serial, kind in (known | extra).items()
        ]

    def _require_connected(self) -> None:
        if self._session is None:
            raise TransportError("Not connected")

    async def _watch(self, session: _Session) -> None:
        """Keep the link alive and notice modules coming and going; ends when it drops."""
        try:
            while not session.reader.done():
                await asyncio.wait({session.reader}, timeout=self._heartbeat)
                await self._accepted(session, _KEEP_ALIVE, None)
                self._online = await self._status(session)
                for module in self._modules():
                    if self._reported.get(module.serial) != module:
                        self._reported[module.serial] = module
                        self._changes.put_nowait(module)
        except TransportError as exc:
            _log.info("core_link_lost", reason=str(exc))
        if self._session is session:
            self._session = None
            self._events.put_nowait(None)
            self._changes.put_nowait(None)
            await session.close()

    async def _on_frame(self, frame: dict[str, object]) -> None:
        """Answer what the Core asks of the computer."""
        if frame.get("act") != _FROM_CORE or "code" in frame:
            return
        ident, data = frame.get("id"), frame.get("data")
        if not isinstance(ident, str) or not isinstance(data, dict) or ident in self._seen:
            return
        self._seen.append(ident)
        fields = {str(key): value for key, value in data.items()}
        kind, payload = fields.get("type"), fields.get("payload")
        answer: object = None
        if kind == "GET_VOLUME":
            answer = self._level
        elif kind == "SET_VOLUME" and type(payload) is int and 0 <= payload <= 100:
            self._turned(payload)
            answer = True
        elif kind == "PC_CONTROL":
            event = core_layout.event_from(payload)
            if event is not None:
                self._events.put_nowait(event)
                answer = True
        elif kind in ("CPU", "MEMORY", "STORAGE"):
            value = self._reading(str(kind))
            answer = None if value is None else round(value)
        if answer is None or self._session is None:
            return
        with contextlib.suppress(TransportError):
            await self._session.send(
                {
                    "id": ident,
                    "act": _FROM_CORE,
                    "code": 200,
                    "data": {"type": kind, "payload": answer},
                }
            )

    def _turned(self, level: int) -> None:
        """A new volume level means a dial step; at either end it repeats the same value."""
        before, self._level = self._level, level
        if level > before or level == before == 100:
            kind = InputKind.TURN_CW
        elif level < before or level == before == 0:
            kind = InputKind.TURN_CCW
        else:
            return
        # Which knob turned is not reported: it counts as the first KnobKey.
        knobs = [s for s, k in self._cores.modules(self._core) if k is ModuleKind.KNOB_KEY]
        if knobs:
            self._events.put_nowait(InputEvent(knobs[0], "knob", kind))
