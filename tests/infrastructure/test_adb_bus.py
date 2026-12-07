"""The listen-only transport against a fake ADB link; all serials are made up."""

import asyncio
import contextlib

import pytest

from contracts.transport import TransportContract
from ultrabarx_studio.domain.errors import TransportError
from ultrabarx_studio.domain.models import (
    CoreCommand,
    CoreCommandKind,
    DeviceInfo,
    InputEvent,
    InputKind,
    ModuleKind,
)
from ultrabarx_studio.infrastructure.transport.adb_bus import AdbBusTransport
from ultrabarx_studio.infrastructure.transport.canbus import crc8
from ultrabarx_studio.infrastructure.transport.module_memory import ModuleMemory

DEVICE = DeviceInfo("TESTCORE", "192.168.1.20")
DOT, KNOB = "00000000000000D1", "00000000000000E2"


def frames(address, data, *, command=0x22, device=1, reply=False):
    """candump lines for one message from the module at ``address``."""
    first = (0xF0 if reply else 0) | address >> 8
    head = bytes(
        [first, address & 0xFF, device << 4, command, 1, len(data), crc8(data) if data else 0]
    )
    chunks = [head + bytes([crc8(head)])] + [data[i : i + 8] for i in range(0, len(data), 8)]
    return [f"<0x{address | 0x400:03x}> [{len(c)}] {c.hex(' ')}" for c in chunks]


def joins(address, serial, product):
    return frames(address, bytes.fromhex(serial) + product.to_bytes(4, "big"), command=0x10)


def key(address, index, state, device=1):
    return frames(address, bytes([0, 0, 0, index, state]), device=device)


class Clock:
    now = 100.0

    def __call__(self):
        return self.now


class FakeLink:
    def __init__(self):
        self.lines: asyncio.Queue[str | None] = asyncio.Queue()
        self.ran: list[tuple[str, ...]] = []
        self.alive = True
        self.broken_stream = False
        self.listening = False
        self.drops = 0
        self.stale = False
        self.say(*joins(0x0D, DOT, 0x10000001), *joins(0x0E, KNOB, 0x10000002))

    def say(self, *lines):
        for line in lines:
            self.lines.put_nowait(line)

    async def connect(self):
        if not self.alive:
            raise TransportError("Could not reach the Core over ADB.")

    async def disconnect(self):
        self.drops += 1
        self.stale = False

    async def shell(self, *args):
        self.ran.append(args)
        await self.connect()
        if self.stale:
            raise TransportError("device offline")
        return ""

    @contextlib.asynccontextmanager
    async def stream(self, *args):
        self.ran.append(args)
        if self.broken_stream:
            raise TransportError("Could not run adb")
        self.listening = True

        async def read():
            while (line := await self.lines.get()) is not None:
                yield line

        try:
            yield read()
        finally:
            self.listening = False


def build(link, **kwargs):
    options = {"settle": 0.01, "tick": 0.01} | kwargs
    return AdbBusTransport(lambda _: link, **options)


class TestAdbBusContract(TransportContract):
    serial = DOT

    @pytest.fixture
    def link(self):
        self.link = FakeLink()
        self.clock = Clock()
        return self.link

    @pytest.fixture
    def transport(self, link):
        return build(link, clock=self.clock, quiet_after=1e9)

    @pytest.fixture
    def device(self):
        return DEVICE

    async def trigger_input(self, transport, event):
        self.link.say(*key(0x0D, 0, 1), *key(0x0D, 0, 0))

    async def trigger_module_change(self, transport, serial):
        self.clock.now += 60  # silence from the module


async def next_event(stream):
    return await asyncio.wait_for(anext(stream), 1)


async def test_each_part_of_each_module_maps_to_its_control():
    link = FakeLink()
    transport = build(link)
    await transport.connect(DEVICE)
    assert [(m.serial, m.kind) for m in await transport.list_modules()] == [
        (DOT, ModuleKind.DOT_KEY),
        (KNOB, ModuleKind.KNOB_KEY),
    ]
    events = transport.input_events()
    link.say(*key(0x0D, 2, 1), *key(0x0D, 2, 0))
    assert await next_event(events) == InputEvent(DOT, "key3", InputKind.PRESS)
    link.say(*frames(0x0E, bytes([0, 0, 0xFF, 0xF6, 0])))
    assert await next_event(events) == InputEvent(KNOB, "knob", InputKind.TURN_CCW)
    link.say(*key(0x0E, 0, 1, device=2), *key(0x0E, 0, 0, device=2))
    assert await next_event(events) == InputEvent(KNOB, "key1", InputKind.PRESS)
    # None of these mean anything: a reply, a module that never said who it is, a part or
    # key index the module does not have, noise.
    link.say(
        *frames(0x0D, bytes([0, 0, 0, 0, 1]), reply=True),
        *key(0x33, 0, 1),
        *key(0x0D, 0, 1, device=2),
        *key(0x0D, 7, 1),
        "can0 is not a frame",
        *frames(0x0E, bytes([0, 0, 0, 10, 0])),
    )
    assert await next_event(events) == InputEvent(KNOB, "knob", InputKind.TURN_CW)
    assert link.ran == [("true",), ("candump", "can0")]  # and nothing else was run on the Core
    await transport.disconnect()
    assert not link.listening


async def test_a_long_press_arrives_while_the_key_is_still_down():
    link = FakeLink()
    transport = build(link, tick=5)  # the deadline, not the tick, must wake it
    await transport.connect(DEVICE)
    events = transport.input_events()
    link.say(*key(0x0D, 0, 1))
    event = await asyncio.wait_for(anext(events), 1)
    assert event == InputEvent(DOT, "key1", InputKind.LONG_PRESS)
    await transport.disconnect()


async def test_a_double_press_when_one_is_wanted():
    link = FakeLink()
    transport = build(link, wants_double=lambda _: True)
    await transport.connect(DEVICE)
    events = transport.input_events()
    link.say(*key(0x0D, 0, 1), *key(0x0D, 0, 0), *key(0x0D, 0, 1), *key(0x0D, 0, 0))
    assert (await next_event(events)).kind is InputKind.DOUBLE_PRESS
    await transport.disconnect()


async def test_a_module_attached_later_is_announced():
    link = FakeLink()
    transport = build(link)
    await transport.connect(DEVICE)
    changes = transport.module_changes()
    link.say(*joins(0x0F, "00000000000000F3", 0x10000002))
    assert (await next_event(changes)).serial == "00000000000000F3"
    await transport.disconnect()


async def test_send_is_refused():
    transport = build(FakeLink())
    await transport.connect(DEVICE)
    with pytest.raises(TransportError, match="only listens"):
        await transport.send(CoreCommand(CoreCommandKind.WAKE_SCREEN))
    await transport.disconnect()


async def test_the_listener_ending_drops_the_link_and_modules_survive_a_reconnect():
    link = FakeLink()
    transport = build(link)
    await transport.connect(DEVICE)
    events = transport.input_events()
    link.say(None)
    with pytest.raises(StopAsyncIteration):
        await next_event(events)
    with pytest.raises(TransportError):
        await transport.list_modules()
    await transport.connect(DEVICE)  # nothing is announced again
    assert len(await transport.list_modules()) == 2
    await transport.connect(DeviceInfo("OTHER", "192.168.1.21"))
    assert await transport.list_modules() == []
    await transport.disconnect()
    assert not link.listening


async def test_a_silent_dead_link_is_noticed_by_asking():
    link = FakeLink()
    transport = build(link, quiet_after=0.05)
    await transport.connect(DEVICE)
    events = transport.input_events()
    await asyncio.sleep(0.15)
    assert ("true",) in link.ran and link.listening  # quiet but alive
    link.alive = False
    with pytest.raises(StopAsyncIteration):
        await next_event(events)
    await asyncio.sleep(0.05)
    assert not link.listening


async def test_failing_to_reach_or_listen_is_an_error():
    link = FakeLink()
    link.alive = False
    with pytest.raises(TransportError, match="ADB"):
        await build(link).connect(DEVICE)
    link.alive, link.broken_stream = True, True
    with pytest.raises(TransportError, match="module bus"):
        await build(link).connect(DEVICE)


async def test_modules_are_remembered_between_runs_and_listed_once_heard(settings):
    memory = ModuleMemory(settings)
    first = build(FakeLink(), recall=memory.recall, remember=memory.remember)
    await first.connect(DEVICE)
    await first.disconnect()
    # A new run: nothing is announced again, the Core only polls and modules reply.
    link = FakeLink()
    while not link.lines.empty():
        link.lines.get_nowait()
    second = build(link, recall=memory.recall, remember=memory.remember)
    await second.connect(DEVICE)
    assert await second.list_modules() == []  # remembered, but not heard from
    changes, events = second.module_changes(), second.input_events()
    link.say(*frames(0x0D, b"", command=0x0A, reply=True))
    module = await next_event(changes)
    assert (module.serial, module.kind, module.online) == (DOT, ModuleKind.DOT_KEY, True)
    link.say(*key(0x0D, 1, 1), *key(0x0D, 1, 0))
    assert await next_event(events) == InputEvent(DOT, "key2", InputKind.PRESS)
    assert [m.serial for m in await second.list_modules()] == [DOT]
    await second.disconnect()


@pytest.mark.parametrize(
    "stored",
    [
        "nonsense",
        {"x": [DOT, 1]},
        {"13": DOT},
        {"13": ["", 1]},
        {"13": [DOT, "1"]},
        {"99999": [DOT, 1]},
    ],
)
def test_damaged_memory_is_ignored(settings, stored):
    settings.set("modules", "CORE", stored)
    assert ModuleMemory(settings).recall("CORE") == {}


async def test_a_working_adb_connection_is_shared_and_a_dead_one_replaced():
    link = FakeLink()
    transport = build(link)
    await transport.connect(DEVICE)
    assert link.drops == 0  # something else may be using it
    await transport.disconnect()
    link.drops, link.stale = 0, True
    await transport.connect(DEVICE)
    assert link.drops == 1
    await transport.disconnect()
