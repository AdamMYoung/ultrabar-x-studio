"""The paired link against a fake Core; serials and tokens are made up."""

import asyncio
import json

import pytest

from conftest import MemorySecrets, MemorySettings
from contracts.transport import TransportContract
from ultrabarx_studio.domain.errors import PairingRequiredError, TransportError
from ultrabarx_studio.domain.models import (
    CoreCommand,
    CoreCommandKind,
    DeviceInfo,
    InputEvent,
    InputKind,
    ModuleKind,
)
from ultrabarx_studio.domain.ports import BarPairing
from ultrabarx_studio.infrastructure.transport import core_layout
from ultrabarx_studio.infrastructure.transport.core_link import parse_line
from ultrabarx_studio.infrastructure.transport.corebridge import CoreBridgeTransport
from ultrabarx_studio.infrastructure.transport.paired_cores import PairedCores

DEVICE = DeviceInfo("TESTCORE", "192.168.1.20")
DOT, KNOB, KNOB2 = "00000000000000D1", "00000000000000E2", "00000000000000F3"
TOKEN = "made-up-token"


class FakeCore:
    """Answers like a Core; also the ``open_link`` the transport is given."""

    def __init__(self):
        self.fingerprint = "aa"
        self.token = TOKEN
        self.sent = []
        self.pins = []
        self.online = {DOT: True, KNOB: True}
        self.found = [(DOT, 0x10000001), (KNOB, 0x10000002), (KNOB2, 0x10000002)]
        self.approval = [{"state": 0}, {"state": 1, "token": TOKEN}]
        self.pair_code = 200
        self.codes = {}
        self.silent = set()
        self.alive = True
        self.inbox: asyncio.Queue = asyncio.Queue()

    async def __call__(self, host, pin):
        if not self.alive:
            raise TransportError("unreachable")
        self.pins.append(pin)
        self.inbox = asyncio.Queue()
        return self

    def say(self, frame):
        self.inbox.put_nowait(frame)

    def ask(self, kind, payload=None, ident=None):
        """A request from the Core to the computer."""
        data = {"type": kind} if payload is None else {"type": kind, "payload": payload}
        self.say(
            {
                "id": ident or f"core-{self.inbox.qsize()}-{kind}-{payload}",
                "act": 1000000,
                "data": data,
            }
        )

    def drop(self):
        self.alive = False
        self.say(None)

    async def send(self, frame):
        if not self.alive:
            raise TransportError("lost")
        self.sent.append(frame)
        act, ident = frame["act"], frame["id"]
        if act in self.silent or act == 1000000:
            return
        if act == 101:
            for data in self.approval:
                self.say({"id": "unrelated", "act": 5})
                self.say({"id": ident, "code": self.pair_code, "data": data})
            return
        code = self.codes.get(act, 200)
        data = None
        if act == 100:
            code = 200 if frame["data"] == self.token else 401
        elif act == 30730:
            data = [{"serialNo": s, "online": o} for s, o in self.online.items()] + [{"x": 1}]
        self.say({"id": ident, "act": act, "code": code, "data": data})
        if act == 30100:
            for serial, product in self.found:
                self.say(
                    {
                        "id": "s",
                        "act": 30102,
                        "data": {
                            "serialNumber": serial,
                            "productId": product,
                            "interfaceType": "can",
                            "netId": 5,
                            "workMode": 1,
                        },
                    }
                )
            self.say({"id": "s", "act": 30102, "data": {"serialNumber": "bad"}})

    async def receive(self):
        frame = await self.inbox.get()
        if frame is None:
            raise TransportError("closed")
        return frame

    async def close(self):
        self.say(None)

    def answers(self):
        return [f["data"] for f in self.sent if f["act"] == 1000000]


@pytest.fixture
def core():
    return FakeCore()


def make(core, *, paired=True, **options):
    settings, secrets = MemorySettings(), MemorySecrets()
    cores = PairedCores(settings)
    if paired:
        secrets.set("corebridge", DEVICE.serial, TOKEN)
        cores.set_pin(DEVICE.serial, "aa")
        cores.set_modules(DEVICE.serial, [(DOT, ModuleKind.DOT_KEY), (KNOB, ModuleKind.KNOB_KEY)])
    options.setdefault("heartbeat", 0.01)
    options.setdefault("search", 0.03)
    transport = CoreBridgeTransport(core, secrets, cores, **options)
    transport.secrets, transport.cores = secrets, cores
    return transport


@pytest.fixture
async def transport(core):
    transport = make(core)
    yield transport
    await transport.disconnect()


def press(event):
    """The payload the Core sends back for a gesture Studio assigned."""
    return {
        "action": "ultrabarx",
        "params": {"id": f"{event.module_serial}/{event.control}/{event.kind.value}"},
    }


async def until(check):
    async with asyncio.timeout(1):
        while not check():  # noqa: ASYNC110
            await asyncio.sleep(0.005)


class TestContract(TransportContract):
    serial = DOT

    @pytest.fixture
    def device(self):
        return DEVICE

    @pytest.fixture(autouse=True)
    def keep(self, core):
        self.core = core

    async def trigger_input(self, transport, event):
        self.core.ask("PC_CONTROL", press(event))

    async def trigger_module_change(self, transport, serial):
        self.core.online[serial] = False


async def test_connecting_without_pairing_asks_for_it(core):
    transport = make(core, paired=False)
    assert isinstance(transport, BarPairing)
    with pytest.raises(PairingRequiredError):
        await transport.connect(DEVICE)
    assert core.sent == []


async def test_pairing_stores_the_token_and_certificate_and_then_connects(core, capsys):
    transport = make(core, paired=False)
    await transport.pair(DEVICE)
    assert transport.secrets.get("corebridge", DEVICE.serial) == TOKEN
    assert transport.cores.pin(DEVICE.serial) == "aa" and core.pins == [None]
    core.alive = True
    await transport.connect(DEVICE)
    assert core.pins[-1] == "aa"
    # Nothing has been set up yet, so what the Core mentions is listed without a kind.
    assert {m.kind for m in await transport.list_modules()} == {ModuleKind.UNKNOWN}
    await transport.disconnect()
    output = capsys.readouterr()
    assert TOKEN not in output.out + output.err


@pytest.mark.parametrize(
    ("approval", "code", "message"),
    [
        ([{"state": 0}], 200, "in time"),
        ([{"state": 1}], 200, "no token"),
        ([None], 403, "refused"),
    ],
)
async def test_pairing_failures(core, approval, code, message):
    core.approval, core.pair_code = approval, code
    transport = make(core, paired=False, approval=0.05)
    with pytest.raises(TransportError, match=message):
        await transport.pair(DEVICE)
    assert transport.secrets.data == {}


async def test_a_rejected_token_asks_to_pair_again(core):
    core.token = "changed"
    with pytest.raises(PairingRequiredError, match="again"):
        await make(core).connect(DEVICE)


@pytest.mark.parametrize("act", [100, 30730])
async def test_a_silent_core_is_an_error(core, act):
    core.silent.add(act)
    with pytest.raises(TransportError, match="did not answer"):
        await make(core, timeout=0.05).connect(DEVICE)


async def test_presses_are_reported_once_and_acknowledged(core, transport):
    await transport.connect(DEVICE)
    event = InputEvent(KNOB, "key1", InputKind.LONG_PRESS)
    core.ask("PC_CONTROL", {"action": "someoneElse"}, "a")
    core.ask("PC_CONTROL", press(event), "b")
    core.ask("PC_CONTROL", press(event), "b")
    core.ask("PC_CONTROL", press(InputEvent(DOT, "key3", InputKind.PRESS)), "c")
    stream = transport.input_events()
    assert await asyncio.wait_for(anext(stream), 1) == event
    assert (await asyncio.wait_for(anext(stream), 1)).control == "key3"
    await until(lambda: len(core.answers()) == 2)


async def test_volume_levels_become_turns_of_the_first_knob(core, transport):
    await transport.connect(DEVICE)
    core.ask("GET_VOLUME", ident="g")
    for n, level in enumerate((51, 52, 51, 51, 100, 100, 0, 0, 101)):
        core.ask("SET_VOLUME", level, f"s{n}")
    stream = transport.input_events()
    kinds = [(await asyncio.wait_for(anext(stream), 1)).kind.value for _ in range(7)]
    assert kinds == ["turn_cw", "turn_cw", "turn_ccw", "turn_cw", "turn_cw", "turn_ccw", "turn_ccw"]
    assert core.answers()[0] == {"type": "GET_VOLUME", "payload": 50}


async def test_turns_without_a_knob_are_ignored(core):
    transport = make(core)
    transport.cores.set_modules(DEVICE.serial, [(DOT, ModuleKind.DOT_KEY)])
    await transport.connect(DEVICE)
    core.ask("SET_VOLUME", 60)
    await until(lambda: core.answers())
    await transport.disconnect()
    assert [e async for e in transport.input_events()] == []


async def test_the_core_is_given_readings_of_this_computer(core):
    transport = make(core, reading={"CPU": 41.6}.get)
    await transport.connect(DEVICE)
    core.say({"id": "x", "act": 7})
    core.say({"id": 3, "act": 1000000, "data": {"type": "CPU"}})
    core.ask("MEMORY", ident="m")
    core.ask("MODULE_STATE", ident="n")
    core.ask("CPU", ident="c")
    await until(lambda: core.answers())
    assert core.answers() == [{"type": "CPU", "payload": 42}]
    await transport.disconnect()


async def test_a_dropped_link_ends_the_streams(core, transport):
    await transport.connect(DEVICE)
    core.drop()
    assert [e async for e in transport.input_events()] == []
    assert [m async for m in transport.module_changes()] == []
    with pytest.raises(TransportError):
        await transport.list_modules()


async def test_commands_are_refused(core, transport):
    await transport.connect(DEVICE)
    with pytest.raises(TransportError, match="cannot send"):
        await transport.send(CoreCommand(CoreCommandKind.WAKE_SCREEN))


async def test_setting_up_writes_every_gesture_and_remembers_the_modules(core):
    transport = make(core)
    modules = await transport.set_up(DEVICE)
    assert [(m.serial, m.kind) for m in modules] == [
        (DOT, ModuleKind.DOT_KEY),
        (KNOB, ModuleKind.KNOB_KEY),
        (KNOB2, ModuleKind.KNOB_KEY),
    ]
    written = {f["act"]: f["data"] for f in core.sent}
    assert [e["uid"] for e in written[30300]["canGateway"]["endpoints"]] == ["1", "2", "3"]
    layout = written[1108][0]
    dot, knob, _ = (m["config"] for m in layout["module"])
    assert [k["keyCode"] for k in dot] == [2, 3, 0]
    assert knob["clockwise"]["type"] == "PC_VOLUME"
    sent_back = dot[2]["doubleClick"]["actions"][0]["values"][0]["value"]["payload"]
    assert core_layout.event_from(sent_back) == InputEvent(DOT, "key3", InputKind.DOUBLE_PRESS)
    assert transport.cores.modules(DEVICE.serial) == [(m.serial, m.kind) for m in modules]
    assert 30101 in written


async def test_setting_up_changes_nothing_without_modules(core):
    core.found = [("0000000000000099", 0x10000009)]
    transport = make(core)
    with pytest.raises(TransportError, match="nothing was changed"):
        await transport.set_up(DEVICE)
    assert not {30300, 1108} & {f["act"] for f in core.sent}


async def test_a_refused_write_is_reported(core):
    core.codes[1108] = 500
    transport = make(core)
    with pytest.raises(TransportError, match="500"):
        await transport.set_up(DEVICE)


@pytest.mark.parametrize(
    "payload",
    [
        None,
        {},
        {"action": "ultrabarx"},
        {"action": "ultrabarx", "params": {"id": "a/b"}},
        {"action": "ultrabarx", "params": {"id": "/key1/press"}},
        {"action": "ultrabarx", "params": {"id": "m/knob/turn_cw"}},
        {"action": "ultrabarx", "params": {"id": "m/key9/press"}},
        {"action": "other", "params": {"id": "m/key1/press"}},
    ],
)
def test_other_payloads_are_not_gestures(payload):
    assert core_layout.event_from(payload) is None


def test_lines_are_parsed_and_envelopes_unwrapped():
    inner = {"id": "1", "act": 1000000, "data": {"type": "CPU"}}
    envelope = {"target": "t", "data": {"payload": json.dumps(inner), "response": True}}
    assert parse_line(json.dumps(envelope).encode()) == inner
    assert parse_line(b'{"act": 20}') == {"act": 20}
    for junk in (b"", b"nonsense", b"[1]", b'{"data": {"payload": "not json"}}', b"[" * 5000):
        assert parse_line(junk) is None


def test_stored_modules_are_read_strictly():
    settings = MemorySettings()
    settings.set("paired", "c", {"pin": 3, "modules": [["a", "dot_key"], ["b", "nope"], 4]})
    cores = PairedCores(settings)
    assert cores.pin("c") is None and cores.modules("c") == [("a", ModuleKind.DOT_KEY)]
    settings.set("paired", "c", "junk")
    assert cores.modules("c") == []
