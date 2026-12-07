"""Things a Core slot can show that are not metric readings."""

from __future__ import annotations

CLOCK_TIME = "clock.time"
CLOCK_DATE_TIME = "clock.datetime"
CLOCK_WIDGETS = (CLOCK_TIME, CLOCK_DATE_TIME)

HOUR_FORMATS = ("auto", "12", "24")
"""``auto`` follows the computer's locale."""
