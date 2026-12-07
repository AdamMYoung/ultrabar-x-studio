"""Module bus decoding, with frames recorded from a Core unless noted."""

import random

import pytest

from ultrabarx_studio.domain.gestures import KeyState
from ultrabarx_studio.domain.models import ModuleKind
from ultrabarx_studio.infrastructure.transport.canbus import (
    Message,
    MessageAssembler,
    ModuleTracker,
    announcement,
    crc8,
    key_report,
    parse_candump,
    turn_delta,
)


def feed(*lines, assembler=None):
    assembler = assembler or MessageAssembler()
    return [m for line in lines if (m := assembler.feed(*parse_candump(line)))]


def test_a_poll_and_its_reply():
    poll, reply = feed(
        "<0x072> [8] 0f ff 00 0a 4c 00 00 b6 ", "<0x472> [8] f0 72 00 0a 01 00 00 cb "
    )
    assert (poll.address, poll.from_module, poll.is_reply, poll.command) == (0x72, False, False, 10)
    assert (reply.address, reply.from_module, reply.is_reply, reply.sequence) == (
        0x72,
        True,
        True,
        1,
    )


@pytest.mark.parametrize(
    ("frames", "device", "key", "turn"),
    [
        (("<0x40d> [8] 00 0d 20 22 01 05 07 7b", "<0x40d> [5] 00 00 00 00 01"), 2, (0, 1), None),
        (("<0x40d> [8] 00 0d 10 22 01 05 82 bf", "<0x40d> [5] 00 00 00 0a 00"), 1, (10, 0), 10),
        (("<0x472> [8] 00 72 10 22 01 05 2d b8", "<0x472> [5] 00 00 00 02 01"), 1, (2, 1), None),
    ],
)
def test_recorded_input_messages(frames, device, key, turn):
    (message,) = feed(*frames)
    assert message.source_device == device
    assert key_report(message) == (key[0], KeyState(key[1]))
    assert turn_delta(message) == turn


def message(data, command=0x22, from_module=True):
    return Message(1, from_module, False, 1, command, 0, bytes(data))


def test_turn_direction_and_things_that_are_not_input():
    assert turn_delta(message([0, 0, 0xFF, 0xF6, 0])) == -10
    assert turn_delta(message([0, 0, 0, 0, 0])) is None
    assert key_report(message([0, 0, 0, 1, 9])) is None
    for other in (
        message([0, 0, 0, 1, 1], command=9),
        message([0, 0, 0, 1, 1], from_module=False),
        message([1]),
    ):
        assert key_report(other) is None and turn_delta(other) is None


def header(data, command=0x22):
    head = bytes([0, 0x72, 0x10, command, 1, len(data), crc8(data)])
    return head + bytes([crc8(head)])


def test_long_data_is_reassembled_while_another_module_talks():
    data = bytes(range(16))
    assembler = MessageAssembler()
    assert assembler.feed(0x47C, header(data, 9)) is None
    assert assembler.feed(0x47C, data[:8]) is None
    assert assembler.feed(0x472, bytes.fromhex("f072000a010000cb")) is not None
    assert assembler.feed(0x47C, data[8:]).data == data
    assert assembler.rejected == 0


def test_damage_is_rejected_and_the_next_message_still_arrives():
    assembler = MessageAssembler()
    good = header(b"\x01\x02")
    assert assembler.feed(1, good[:7] + bytes([good[7] ^ 1])) is None  # header checksum
    assert assembler.feed(1, b"\x01\x02") is None  # data with no header
    assert assembler.feed(1, good) is None
    assert assembler.feed(1, b"\x01\x03") is None  # data checksum
    assert assembler.rejected == 3
    # A lost data frame: the next header arrives while one is still waiting.
    assert assembler.feed(1, header(bytes(4))) is None
    assert assembler.feed(1, good) is None
    assert assembler.feed(1, b"\x01\x02").data == b"\x01\x02"


def test_random_frames_never_raise():
    source = random.Random(1)  # noqa: S311 - repeatable test input, not security
    assembler = MessageAssembler()
    for _ in range(5000):
        assembler.feed(source.randrange(4), source.randbytes(source.randint(0, 8)))


@pytest.mark.parametrize(
    "line",
    [
        "interface = can0, family = 29, type = 3, proto = 1",
        "<0x072> [8] 0f ff",
        "<0x072> [9] 00 00 00 00 00 00 00 00 00",
        "",
    ],
)
def test_other_output_lines_are_ignored(line):
    assert parse_candump(line) is None


def join(address, serial, product, command=0x09):
    """A made-up announcement in the recorded layout."""
    data = bytes.fromhex(serial) + product.to_bytes(4, "big") + bytes([0, 0, 0, address])
    return Message(address, True, False, 0, command, 0, data)


def test_announcements_name_the_module_and_its_kind():
    tracker = ModuleTracker()
    tracker.observe(join(0x72, "00000000000000A1", 0x10000001, command=0x10), now=0)
    tracker.observe(join(0x0D, "00000000000000B2", 0x10000002), now=1)
    tracker.observe(join(0x30, "00000000000000C3", 0xDEAD), now=1)
    assert [(m.serial[-2:], m.kind, m.online) for m in tracker.modules(now=2)] == [
        ("B2", ModuleKind.KNOB_KEY, True),
        ("C3", ModuleKind.UNKNOWN, True),
        ("A1", ModuleKind.DOT_KEY, True),
    ]


def test_modules_go_offline_when_silent_and_come_back_when_they_reply():
    tracker = ModuleTracker()
    tracker.observe(join(0x72, "00000000000000A1", 0x10000001), now=0)
    assert not tracker.modules(now=20)[0].online
    tracker.observe(Message(0x72, True, True, 0, 0x0A, 1), now=21)
    assert tracker.modules(now=22)[0].online
    tracker.observe(Message(0x72, False, False, 0, 0x0A, 2), now=60)  # the Core asking
    assert not tracker.modules(now=60)[0].online


def test_unidentified_and_moved_modules():
    tracker = ModuleTracker()
    tracker.observe(Message(0x05, True, True, 0, 0x0A, 1), now=0)  # replies only
    assert tracker.modules(now=0) == []
    tracker.observe(join(0x72, "00000000000000A1", 0x10000001), now=0)
    tracker.observe(join(0x11, "00000000000000A1", 0x10000001), now=1)
    assert len(tracker.modules(now=1)) == 1
    assert announcement(Message(1, True, False, 0, 0x09, 0, b"short")) is None
