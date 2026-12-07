"""Turns a module's raw key and dial reports into gestures.

A Core reports a key going down, "still held" about every 265 ms, and coming up. Times are
passed in (monotonic seconds), so nothing here waits or reads a clock: call :meth:`poll` at
:meth:`next_deadline` to receive the gestures that are due because time passed.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from enum import IntEnum

from ultrabarx_studio.domain.models import InputEvent, InputKind

LONG_PRESS_AFTER = 0.6
"""Seconds a key must stay down to count as a long press."""
DOUBLE_WITHIN = 0.3
"""Seconds after a release in which a second press makes a double press."""
LOST_AFTER = 1.0
"""Seconds without a report before a held key is taken to have lost its release."""


class KeyState(IntEnum):
    """What a raw key report says."""

    UP = 0
    DOWN = 1
    HELD = 2


@dataclass(slots=True)
class _Press:
    started: float
    heard: float
    second: bool = False
    long_sent: bool = False


_Key = tuple[str, str]
"""``(module serial, control)``."""


class GestureRecognizer:
    """Tracks every key that is down or waiting to see whether it is pressed again."""

    def __init__(self, wants_double: Callable[[InputEvent], bool] = lambda _: False) -> None:
        """``wants_double`` says whether a double press means anything for a key.

        When it does not, a press is reported at once instead of after ``DOUBLE_WITHIN``.
        """
        self._wants_double = wants_double
        self._down: dict[_Key, _Press] = {}
        self._waiting: dict[_Key, float] = {}
        """Released once; report a single press at this time unless pressed again."""

    def key(self, serial: str, control: str, state: KeyState, now: float) -> list[InputEvent]:
        """Take one raw report; returns whatever gestures are complete."""
        events = self.poll(now)
        where = (serial, control)
        press = self._down.get(where)
        if state is KeyState.UP:
            if press is not None:
                del self._down[where]
                events += self._released(where, press, now)
            return events
        if press is None or state is KeyState.DOWN:
            # A new press; also covers a "held" whose "down" was lost.
            second = self._waiting.pop(where, None) is not None
            self._down[where] = _Press(now, now, second)
        else:
            press.heard = now
        return events + self.poll(now)

    def turn(self, serial: str, control: str, amount: int) -> list[InputEvent]:
        """One gesture per dial report: positive is clockwise, whatever its size."""
        if amount == 0:
            return []
        kind = InputKind.TURN_CW if amount > 0 else InputKind.TURN_CCW
        return [InputEvent(serial, control, kind)]

    def poll(self, now: float) -> list[InputEvent]:
        """Gestures that became due by ``now``."""
        events = []
        for where, due in list(self._waiting.items()):
            if now >= due:
                del self._waiting[where]
                events.append(_event(where, InputKind.PRESS))
        for where, press in list(self._down.items()):
            if now - press.heard >= LOST_AFTER:
                # We cannot know how long it was held, so report nothing more for it.
                del self._down[where]
                events += self._earlier_press(where, press)
            elif not press.long_sent and now - press.started >= LONG_PRESS_AFTER:
                press.long_sent = True
                events += self._earlier_press(where, press)
                events.append(_event(where, InputKind.LONG_PRESS))
        return events

    def next_deadline(self) -> float | None:
        """When :meth:`poll` next has something to do, if no report arrives first."""
        due = list(self._waiting.values())
        for press in self._down.values():
            due.append(press.heard + LOST_AFTER)
            if not press.long_sent:
                due.append(press.started + LONG_PRESS_AFTER)
        return min(due, default=None)

    def reset(self) -> None:
        """Forget everything in progress (the link dropped)."""
        self._down.clear()
        self._waiting.clear()

    def _released(self, where: _Key, press: _Press, now: float) -> list[InputEvent]:
        if press.long_sent:
            return []
        if press.second:
            return [_event(where, InputKind.DOUBLE_PRESS)]
        if self._wants_double(_event(where, InputKind.DOUBLE_PRESS)):
            self._waiting[where] = now + DOUBLE_WITHIN
            return []
        return [_event(where, InputKind.PRESS)]

    def _earlier_press(self, where: _Key, press: _Press) -> list[InputEvent]:
        """A press that was waiting to become a double press, but will not."""
        if not press.second:
            return []
        press.second = False
        return [_event(where, InputKind.PRESS)]


def _event(where: _Key, kind: InputKind) -> InputEvent:
    serial, control = where
    return InputEvent(serial, control, kind)
