import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import QDate, QDateTime, QLocale, QTime

from ultrabarx_studio.app import build_studio
from ultrabarx_studio.ui.bar import BarViewModel
from ultrabarx_studio.ui.clock import clock_text, ms_to_next_minute
from ultrabarx_studio.ui.settings_model import SettingsViewModel

MOMENT = QDateTime(QDate(2026, 12, 7), QTime(14, 5, 30, 500))
GB = QLocale(QLocale.Language.English, QLocale.Country.UnitedKingdom)
US = QLocale(QLocale.Language.English, QLocale.Country.UnitedStates)


@pytest.mark.parametrize(
    ("widget", "locale", "hours", "text"),
    [
        ("clock.time", GB, "auto", "14:05"),
        ("clock.time", US, "24", "14:05"),
        ("clock.time", GB, "12", "2:05 pm"),
        ("clock.time", GB, "nonsense", "14:05"),
        ("clock.datetime", GB, "24", "14:05\nMon 7 Dec"),
    ],
)
def test_clock_text(qtbot, widget, locale, hours, text):
    assert clock_text(widget, MOMENT, locale, hours).replace("PM", "pm") == text


def test_the_locale_decides_when_not_told(qtbot):
    assert "PM" in clock_text("clock.time", MOMENT, US).upper()


def test_next_minute():
    assert ms_to_next_minute(MOMENT) == 29_500


async def test_a_slot_clock_ticks_without_touching_the_inspector(
    qtbot, settings, secrets, platform
):
    studio = build_studio(settings=settings, secrets=secrets, platform=platform)
    now = [QDateTime(QDate(2026, 12, 7), QTime(14, 5, 59, 950))]
    bar = BarViewModel(studio, lambda: None, now=lambda: now[0])
    options = SettingsViewModel(studio, bar.refresh)
    options.setClockHours("24")
    bar.select("slot", "", 0)
    assert "clock.time" in bar.inspector["choices"]
    assert "Clock and date" in bar.inspector["choiceNames"]
    bar.setWidget("clock.time")
    assert bar.slots[0] == {"widget": "clock.time", "name": "Clock", "value": "14:05"}
    previews, forms = [], []
    bar.previewChanged.connect(lambda: previews.append(bar.slots[0]["value"]))
    bar.inspectorChanged.connect(lambda: forms.append(1))
    now[0] = QDateTime(QDate(2026, 12, 7), QTime(14, 6, 0, 0))
    qtbot.waitUntil(lambda: previews == ["14:06"], timeout=2000)
    assert forms == []
    options.setClockHours("12")
    assert options.clockHours == "12" and bar.slots[0]["value"].startswith("2:06")
    options.setClockHours("25")
    assert options.clockHours == "12"
    await studio.stop()
