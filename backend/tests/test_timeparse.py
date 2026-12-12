from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from app.assistant.timeparse import fallback_title, parse_when

TZ = ZoneInfo("Asia/Karachi")
# Saturday 12 Dec 2026, 14:00 local
NOW = datetime(2026, 12, 12, 14, 0, tzinfo=TZ)


def at(day: int, hour: int, minute: int = 0, month: int = 12, year: int = 2026) -> datetime:
    return datetime(year, month, day, hour, minute, tzinfo=TZ)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("tomorrow at 10 am work on research paper", at(13, 10)),
        ("kal 10 baje research paper karna hai", at(13, 10)),
        ("kal subah 9 baje gym", at(13, 9)),
        ("aaj sham 6 baje meeting hai", at(12, 18)),
        ("kal 5 baje call karni hai", at(13, 17)),  # 5 without am/pm = 5 PM
        ("raat 11 baje sona hai", at(12, 23)),
        ("parson 3 pm exam", at(14, 15)),
        ("day after tomorrow at 9:30 am", at(14, 9, 30)),
        ("remind me at 16:45", at(12, 16, 45)),
        ("remind me at 9 am", at(13, 9)),  # 9 AM today already passed -> tomorrow
        ("friday 11am submit assignment", at(18, 11)),
        ("monday ko university application", at(14, 9)),  # day only -> 9:00
        ("next saturday 10 am", at(19, 10)),
        ("saturday 10 am", at(19, 10)),  # today 10 AM passed -> next week
        ("saturday 8 pm", at(12, 20)),  # still later today
        ("on 15 dec at 2pm", at(15, 14)),
        ("jan 3 dentist", at(3, 9, month=1, year=2027)),
        ("2026-12-20 18:00 dinner", at(20, 18)),
        ("tomorrow morning", at(13, 9)),
        ("kal sham", at(13, 18)),
        ("tonight", at(12, 21)),
        ("at noon", at(13, 12)),
    ],
)
def test_parses_dates_and_times(text: str, expected: datetime) -> None:
    assert parse_when(text, NOW).at == expected


def test_relative_times() -> None:
    assert parse_when("remind me in 30 minutes", NOW).at == at(12, 14, 30)
    assert parse_when("2 ghante baad paani peena", NOW).at == at(12, 16)
    assert parse_when("10 min baad call", NOW).at == at(12, 14, 10)


def test_durations_are_not_times() -> None:
    assert parse_when("study for 2 hours", NOW).at is None


def test_no_time_found() -> None:
    result = parse_when("I need to finish my research paper", NOW)
    assert result.at is None
    assert not result.has_time


def test_day_without_time_is_flagged() -> None:
    result = parse_when("kal research paper", NOW)
    assert result.at == at(13, 9)
    assert result.has_date and not result.has_time


def test_fallback_title_strips_time_and_fillers() -> None:
    text = "Remind me to call Ali tomorrow at 5 pm"
    assert fallback_title(text, parse_when(text, NOW).spans) == "Call Ali"

    text = "kal 10 baje research paper karna hai yaad dilana"
    assert fallback_title(text, parse_when(text, NOW).spans) == "Research paper karna hai"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("kal subah saarhe saat baje gym", "2026-12-13 07:30"),
        ("kal saat baje", "2026-12-13 07:00"),
        ("sawa 5 baje", "2026-12-12 17:15"),
        ("paune 9 baje raat", "2026-12-12 20:45"),
        ("kal dhai baje", "2026-12-13 14:30"),
        ("das minute baad chai", "2026-12-12 16:50"),
        ("aadhe ghante baad call karna", "2026-12-12 17:10"),
        ("kal do baje meeting hai", "2026-12-13 14:00"),
    ],
)
def test_urdu_number_words_and_fractions(text: str, expected: str) -> None:
    from datetime import datetime
    from zoneinfo import ZoneInfo

    now = datetime(2026, 12, 12, 16, 40, tzinfo=ZoneInfo("Asia/Karachi"))
    assert parse_when(text, now).at.strftime("%Y-%m-%d %H:%M") == expected
