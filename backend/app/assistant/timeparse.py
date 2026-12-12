"""Deterministic date/time parsing for English and Roman Urdu.

The LLM never computes dates: small models get them wrong. This module turns phrases
like "kal 10 baje", "tomorrow at 5pm", "sham 6 baje", "in 30 minutes", "friday 9:30",
"15 dec" into an exact datetime in the user's timezone.
"""

import re
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta

WEEKDAYS = {
    "monday": 0, "peer": 0, "pir": 0, "somwar": 0,
    "tuesday": 1, "mangal": 1,
    "wednesday": 2, "budh": 2,
    "thursday": 3, "jumerat": 3, "jumeraat": 3,
    "friday": 4, "juma": 4, "jumma": 4,
    "saturday": 5, "sanichar": 5,
    "sunday": 6, "itwar": 6, "itwaar": 6, "etwar": 6,
}
MONTHS = {
    name: index
    for index, names in enumerate(
        [("jan", "january"), ("feb", "february"), ("mar", "march"), ("apr", "april"),
         ("may",), ("jun", "june"), ("jul", "july"), ("aug", "august"),
         ("sep", "sept", "september"), ("oct", "october"), ("nov", "november"),
         ("dec", "december")],
        start=1,
    )
    for name in names
}

_UNIT = r"(min|mins|minute|minutes|mint|mints|hour|hours|hr|hrs|ghanta|ghante|ghanton)"
RELATIVE = [
    re.compile(rf"\b(?:in|after)\s+(\d{{1,3}})\s*{_UNIT}\b"),
    re.compile(rf"\b(\d{{1,3}})\s*{_UNIT}\s+(?:baad|bad|later|mein|me)\b"),
]
DAY_WORDS = [
    (re.compile(r"\bday after tomorrow\b|\bparso+n?\b|\bparsoon\b"), 2),
    (re.compile(r"\btomorrow\b|\btmrw\b|\bkal\b"), 1),
    (re.compile(r"\btoday\b|\btonight\b|\baaj\b|\baj\b"), 0),
]
WEEKDAY_RE = re.compile(r"\b(?:(next|agle|agla|aglay)\s+)?(" + "|".join(WEEKDAYS) + r")\b")
ISO_DATE_RE = re.compile(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b")
_MONTH = "(" + "|".join(sorted(MONTHS, key=len, reverse=True)) + r")"
DAY_MONTH_RE = re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+{_MONTH}\b")
MONTH_DAY_RE = re.compile(rf"\b{_MONTH}\s+(\d{{1,2}})(?:st|nd|rd|th)?\b")

_PART = r"(subah|subha|dopahar|dopehar|sham|shaam|raat|rat)"
AMPM_RE = re.compile(r"\b(\d{1,2})(?::([0-5]\d))?\s*(a\.?m\.?|p\.?m\.?)(?![a-z])")
BAJE_RE = re.compile(rf"\b(?:{_PART}\s+)?(\d{{1,2}})(?::([0-5]\d))?\s*baje\b(?:\s+{_PART})?")
CLOCK_RE = re.compile(r"\b([01]?\d|2[0-3]):([0-5]\d)\b")
AT_HOUR_RE = re.compile(r"\bat\s+(\d{1,2})\b(?!\s*(?:min|hour|hr|%|:))")
NOON_RE = re.compile(r"\bnoon\b|\bmidday\b")
MIDNIGHT_RE = re.compile(r"\bmidnight\b")
PART_OF_DAY = [
    (re.compile(r"\btonight\b|\bnight\b|\braat\b"), time(21, 0)),
    (re.compile(r"\bevening\b|\bsham\b|\bshaam\b"), time(18, 0)),
    (re.compile(r"\bafternoon\b|\bdopahar\b|\bdopehar\b"), time(14, 0)),
    (re.compile(r"\bmorning\b|\bsubah\b|\bsubha\b"), time(9, 0)),
]
DEFAULT_TIME = time(9, 0)


@dataclass(frozen=True)
class WhenResult:
    at: datetime | None
    has_date: bool = False
    has_time: bool = False
    spans: list[tuple[int, int]] = field(default_factory=list)
    # The normalized text the spans point into (number words → digits).
    text: str = ""


# ---------- Urdu number words and fractions → digits ----------

URDU_NUMBERS = {
    "ek": 1, "aik": 1, "do": 2, "teen": 3, "tin": 3, "char": 4, "chaar": 4, "panch": 5, "paanch": 5,
    "chhe": 6, "chay": 6, "che": 6, "chhay": 6, "chhey": 6, "saat": 7, "sat": 7, "aath": 8, "aat": 8,
    "nau": 9, "das": 10, "dus": 10, "gyarah": 11, "giyarah": 11, "gyara": 11, "barah": 12, "baara": 12,
    "baarah": 12, "bara": 12,
    "pandrah": 15, "pandra": 15, "bees": 20, "pachees": 25, "tees": 30, "pachas": 50, "pachaas": 50,
}
_NUMWORD = "(" + "|".join(sorted(URDU_NUMBERS, key=len, reverse=True)) + ")"
_NUM = rf"(\d{{1,2}}|{_NUMWORD})"
_FRACTIONS = [
    (re.compile(rf"\b(?:saarhe|sarhe|saare|saade|sade|saadhe|sadhe)\s+{_NUM}\b"), 0, 30),
    (re.compile(rf"\b(?:sawa|sava|swa)\s+{_NUM}\b"), 0, 15),
    (re.compile(rf"\b(?:paune|pone|paunay|pauney)\s+{_NUM}\b"), -1, 45),
]


def _num(value: str) -> int:
    return int(value) if value.isdigit() else URDU_NUMBERS[value.lower()]


def normalize_time_words(text: str) -> str:
    """'saarhe saat baje' → '7:30 baje', 'dhai baje' → '2:30 baje', 'das minute baad' → '10 minute baad'.
    Everything else (including capital letters) is kept as it was."""
    i = re.IGNORECASE
    out = re.sub(r"\b(?:aadha|aadhe|adha|adhe|aadhay)\s+(?:ghanta|ghante|ghantay|hour)\b", "30 minute", text, flags=i)
    out = re.sub(r"\b(?:dedh|derh|dairh)\b(?=\s+(?:baje|ghant))", "1:30", out, flags=i)
    out = re.sub(r"\b(?:dhai|dhaai|arhai|adhai|dhayi)\b(?=\s+(?:baje|ghant))", "2:30", out, flags=i)
    for pattern, hour_shift, minutes in _FRACTIONS:
        def repl(m: re.Match[str], shift: int = hour_shift, mins: int = minutes) -> str:
            hour = _num(m.group(1)) + shift
            return f"{hour if hour > 0 else 12}:{mins:02d}"
        out = re.compile(pattern.pattern, i).sub(repl, out)
    # A number word right before "baje" / a time unit is a number ("do baje", "das minute").
    out = re.sub(
        rf"\b{_NUMWORD}\b(?=\s+(?:baje|bjay|bje|min|minute|mint|ghant|hour))",
        lambda m: str(URDU_NUMBERS[m.group(1).lower()]),
        out,
        flags=i,
    )
    # "1:30 ghante baad" → minutes
    return re.sub(
        r"\b(\d{1,2}):(\d{2})\s+(?:ghanta|ghante|ghantay|hours?)\b",
        lambda m: f"{int(m.group(1)) * 60 + int(m.group(2))} minute",
        out,
        flags=i,
    )


def _hour_from_part(hour: int, part: str | None) -> int:
    """Resolve a 12-hour clock value with an optional Urdu part of day."""
    if part in ("subah", "subha"):
        return 0 if hour == 12 else hour
    if part in ("dopahar", "dopehar"):
        return hour if hour == 12 else hour + 12 if hour <= 5 else hour
    if part in ("sham", "shaam"):
        return hour + 12 if hour < 12 else hour
    if part in ("raat", "rat"):
        if hour == 12:
            return 0
        return hour if hour <= 4 else hour + 12 if hour < 12 else hour
    # No hint: 1-6 is usually afternoon/evening, 7-11 morning.
    if 1 <= hour <= 6:
        return hour + 12
    return hour


def _parse_time(text: str) -> tuple[time | None, tuple[int, int] | None]:
    if m := AMPM_RE.search(text):
        hour, minute = int(m.group(1)), int(m.group(2) or 0)
        if 1 <= hour <= 12:
            is_pm = m.group(3).startswith("p")
            hour = (hour % 12) + (12 if is_pm else 0)
            return time(hour, minute), m.span()
    if m := BAJE_RE.search(text):
        hour, minute = int(m.group(2)), int(m.group(3) or 0)
        if 0 <= hour <= 23:
            part = m.group(1) or m.group(4)
            hour = hour if hour > 12 else _hour_from_part(hour, part)
            return time(hour % 24, minute), m.span()
    if m := CLOCK_RE.search(text):
        return time(int(m.group(1)), int(m.group(2))), m.span()
    if m := AT_HOUR_RE.search(text):
        hour = int(m.group(1))
        if 0 <= hour <= 23:
            hour = hour if hour > 12 else _hour_from_part(hour, None)
            return time(hour % 24, 0), m.span()
    if m := NOON_RE.search(text):
        return time(12, 0), m.span()
    if m := MIDNIGHT_RE.search(text):
        return time(0, 0), m.span()
    return None, None


def _parse_date(text: str, today: date) -> tuple[date | None, tuple[int, int] | None, bool]:
    """Returns (date, span, is_bare_weekday)."""
    for pattern, offset in DAY_WORDS:
        if m := pattern.search(text):
            return today + timedelta(days=offset), m.span(), False
    if m := WEEKDAY_RE.search(text):
        target = WEEKDAYS[m.group(2)]
        ahead = (target - today.weekday()) % 7
        if ahead == 0 and m.group(1):
            ahead = 7
        return today + timedelta(days=ahead), m.span(), m.group(1) is None
    if m := ISO_DATE_RE.search(text):
        try:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3))), m.span(), False
        except ValueError:
            pass
    for pattern, day_group, month_group in ((DAY_MONTH_RE, 1, 2), (MONTH_DAY_RE, 2, 1)):
        if m := pattern.search(text):
            try:
                value = date(today.year, MONTHS[m.group(month_group)], int(m.group(day_group)))
            except ValueError:
                continue
            if value < today:
                value = value.replace(year=today.year + 1)
            return value, m.span(), False
    return None, None, False


def parse_when(text: str, now: datetime) -> WhenResult:
    """Find a date/time in `text`. `now` must be timezone-aware (user's timezone).
    Spans refer to `result.text` (the normalized text)."""
    normalized = normalize_time_words(text)
    lowered = normalized.lower()

    for pattern in RELATIVE:
        if m := pattern.search(lowered):
            amount, unit = int(m.group(1)), m.group(2)
            minutes = amount if unit.startswith("m") else amount * 60
            return WhenResult(now + timedelta(minutes=minutes), True, True, [m.span()], normalized)

    spans: list[tuple[int, int]] = []
    day, date_span, bare_weekday = _parse_date(lowered, now.date())
    if date_span:
        spans.append(date_span)
    clock, time_span = _parse_time(lowered)
    if time_span:
        spans.append(time_span)

    part_time = None
    if clock is None:
        for pattern, default in PART_OF_DAY:
            if m := pattern.search(lowered):
                part_time = default
                spans.append(m.span())
                break

    if day is None and clock is None and part_time is None:
        return WhenResult(None, text=normalized)

    has_time = clock is not None or part_time is not None
    chosen_time = clock or part_time or DEFAULT_TIME

    if day is None:
        day = now.date()
        if datetime.combine(day, chosen_time, tzinfo=now.tzinfo) <= now:
            day += timedelta(days=1)

    result = datetime.combine(day, chosen_time, tzinfo=now.tzinfo)
    if bare_weekday and result <= now:
        result += timedelta(days=7)

    return WhenResult(result, has_date=date_span is not None, has_time=has_time, spans=spans, text=normalized)


_FILLERS = re.compile(
    r"\b(?:please|plz|pls|remind me to|remind me|set a reminder(?: to| for)?|reminder|"
    r"mujhe|mujhay|muje|mjhe|yaad\s+(?:dila|krwa|karwa)\w*|yaad|"
    r"(?:laga|set\s+kar)\s+do|bata\s+dena|add\s+kar\s+do)\b",
    re.IGNORECASE,
)


def fallback_title(text: str, spans: list[tuple[int, int]]) -> str:
    """Best-effort task title without the LLM: drop time phrases and filler words."""
    chars = list(text)
    for start, end in spans:
        for index in range(start, min(end, len(chars))):
            chars[index] = " "
    cleaned = _FILLERS.sub(" ", "".join(chars))
    cleaned = re.sub(r"\b(?:at|on|by|ko|pe|par)\s*$", "", cleaned.strip(), flags=re.IGNORECASE)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" ,.!?-:")
    cleaned = re.sub(r"^(?:to|ko)\s+", "", cleaned, flags=re.IGNORECASE)
    if not cleaned:
        return "Task"
    return (cleaned[0].upper() + cleaned[1:])[:200]
