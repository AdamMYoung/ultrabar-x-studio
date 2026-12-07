"""What the clock widget shows."""

from __future__ import annotations

from PySide6.QtCore import QDateTime, QLocale

from ultrabarx_studio.domain.widgets import CLOCK_DATE_TIME

_FORMATS = {"12": "h:mm AP", "24": "HH:mm"}


def clock_text(widget: str, moment: QDateTime, locale: QLocale, hours: str = "auto") -> str:
    """The time, with the date on a second line for the date-and-time widget."""
    chosen = _FORMATS.get(hours)
    if chosen is None:
        time = locale.toString(moment.time(), QLocale.FormatType.ShortFormat)
    else:
        time = locale.toString(moment.time(), chosen)
    if widget != CLOCK_DATE_TIME:
        return time
    return f"{time}\n{locale.toString(moment.date(), 'ddd d MMM')}"


def ms_to_next_minute(moment: QDateTime) -> int:
    """How long until the minute shown by ``moment`` is out of date."""
    time = moment.time()
    return 60_000 - time.second() * 1000 - time.msec()
