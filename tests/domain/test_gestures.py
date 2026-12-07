"""Raw reports to gestures, with times written out rather than waited for."""

import pytest

from ultrabarx_studio.domain.gestures import (
    DOUBLE_WITHIN,
    LONG_PRESS_AFTER,
    LOST_AFTER,
    GestureRecognizer,
    KeyState,
)
from ultrabarx_studio.domain.models import InputEvent, InputKind

DOWN, HELD, UP = KeyState.DOWN, KeyState.HELD, KeyState.UP
PRESS, LONG, DOUBLE = InputKind.PRESS, InputKind.LONG_PRESS, InputKind.DOUBLE_PRESS


def play(reports, *, double=False, until=10.0):
    """Feed ``(time, state)`` reports, polling at every deadline; ``(time, kind)`` results."""
    recognizer = GestureRecognizer(lambda _: double)
    out = []

    def advance(to):
        while (due := recognizer.next_deadline()) is not None and due <= to:
            out.extend((round(due, 3), e.kind) for e in recognizer.poll(due))

    for at, state in reports:
        advance(at)
        out.extend((at, e.kind) for e in recognizer.key("S", "key1", state, at))
    advance(until)
    assert recognizer.next_deadline() is None  # nothing left half done
    return out


@pytest.mark.parametrize(
    ("reports", "double", "expected"),
    [
        # A tap is reported at once when a double press means nothing...
        ([(0, DOWN), (0.1, UP)], False, [(0.1, PRESS)]),
        # ...and after the double-press window when it does.
        ([(0, DOWN), (0.1, UP)], True, [(0.4, PRESS)]),
        ([(0, DOWN), (0.1, UP), (0.2, DOWN), (0.3, UP)], True, [(0.3, DOUBLE)]),
        # Too slow to be a double: two presses.
        ([(0, DOWN), (0.1, UP), (1, DOWN), (1.1, UP)], True, [(0.4, PRESS), (1.4, PRESS)]),
        # Recorded shape of a long hold: held every 265 ms, one long press, nothing on release.
        (
            [(0, DOWN), (0.265, HELD), (0.53, HELD), (0.795, HELD), (1.06, HELD), (1.14, UP)],
            True,
            [(LONG_PRESS_AFTER, LONG)],
        ),
        # Pressed again but held: the first tap still counts.
        (
            [(0, DOWN), (0.1, UP), (0.2, DOWN), (0.465, HELD), (0.73, HELD), (0.9, UP)],
            True,
            [(0.8, PRESS), (0.8, LONG)],
        ),
        # The release is lost: forgotten without inventing a gesture.
        ([(0, DOWN)], False, [(LONG_PRESS_AFTER, LONG)]),
        # A lost release followed by a new press does not leave the key stuck.
        ([(0, DOWN), (0.2, DOWN), (0.3, UP)], False, [(0.3, PRESS)]),
        # The "down" is lost: the first "held" starts the press.
        ([(0, HELD), (0.1, UP)], False, [(0.1, PRESS)]),
        # A release for a key that was never down means nothing.
        ([(0, UP)], False, []),
    ],
)
def test_sequences(reports, double, expected):
    assert play(reports, double=double) == expected


def test_a_late_poll_still_sees_a_long_press_on_release():
    recognizer = GestureRecognizer()
    recognizer.key("S", "key1", DOWN, 0)
    recognizer.key("S", "key1", HELD, 0.5)
    assert [e.kind for e in recognizer.key("S", "key1", UP, 0.7)] == [LONG]


def test_a_second_press_whose_release_is_lost_still_reports_the_first():
    recognizer = GestureRecognizer(lambda _: True)
    recognizer.key("S", "key1", DOWN, 0)
    recognizer.key("S", "key1", UP, 0.1)
    recognizer.key("S", "key1", DOWN, 0.2)
    assert [e.kind for e in recognizer.poll(0.2 + LOST_AFTER)] == [PRESS]
    assert recognizer.next_deadline() is None


def test_keys_are_independent_and_only_asked_ones_wait():
    recognizer = GestureRecognizer(lambda e: e.control == "key2")
    recognizer.key("S", "key1", DOWN, 0)
    recognizer.key("S", "key2", DOWN, 0)
    assert recognizer.key("S", "key2", UP, 0.05) == []
    assert recognizer.key("S", "key1", UP, 0.1) == [InputEvent("S", "key1", PRESS)]
    assert recognizer.next_deadline() == pytest.approx(0.05 + DOUBLE_WITHIN)
    recognizer.reset()
    assert recognizer.next_deadline() is None and recognizer.poll(5) == []


def test_the_dial_gives_one_turn_per_report_in_its_direction():
    recognizer = GestureRecognizer()
    assert recognizer.turn("K", "knob", 40) == [InputEvent("K", "knob", InputKind.TURN_CW)]
    assert recognizer.turn("K", "knob", -10) == [InputEvent("K", "knob", InputKind.TURN_CCW)]
    assert recognizer.turn("K", "knob", 0) == []
