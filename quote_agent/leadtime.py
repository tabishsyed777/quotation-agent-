"""Lead-time parsing.

Lead time is printed on the quote verbatim, but for the date feasibility check
we need to turn it into a number of calendar days. That conversion has to be
honest about what the text actually says:

- "3-5 days"        -> longest end (5)
- "2 weeks"         -> 14, "2-3 weeks" -> 21
- "1 month"         -> the longest month, 31 (never the shortest)
- "10 working days" -> calendar days via a working-day calendar
- ""                -> unknown, and unknown is never treated as zero

Anything we cannot read confidently is *unresolved*: the caller must flag it and
leave the date unconfirmed rather than promise it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta

RESOLVED, UNRESOLVED = "resolved", "unresolved"

WEEKDAY_NAMES = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
WEEKDAY_ABBR = {n[:3]: i for i, n in enumerate(WEEKDAY_NAMES)}
MONTH_NAMES = ["january", "february", "march", "april", "may", "june", "july",
               "august", "september", "october", "november", "december"]

# Indian business default. Overridden by config.calendar.working_weekdays.
DEFAULT_WORKING_WEEKDAYS = frozenset({0, 1, 2, 3, 4})   # Mon-Fri

NUM = r"(\d+(?:\.\d+)?)"
RANGE = rf"{NUM}(?:\s*(?:-|–|—|to)\s*{NUM})?"
UNIT = r"(working\s+days?|business\s+days?|working\s+weeks?|business\s+weeks?|days?|weeks?|wks?|wk|months?|mths?|mth|years?)"

LEAD_RE = re.compile(rf"^(?P<first>{RANGE})\s*(?P<unit>{UNIT})\s*$", re.IGNORECASE)
ANY_RE = re.compile(rf"{RANGE}\s*{UNIT}", re.IGNORECASE)

# what a "month" means when computing the longest end. Using 30 would quietly
# shorten a commitment; 31 never promises a date earlier than the truth.
DAYS_PER_MONTH = 31
DAYS_PER_YEAR = 366

# A working week has 5 working days but occupies 7 calendar days.
WORKING_DAYS_PER_WEEK = 5
CALENDAR_DAYS_PER_WEEK = 7

UNITS = {
    "day": ("day", 1),
    "week": ("week", 7),
    "wk": ("week", 7),
    "month": ("month", DAYS_PER_MONTH),
    "mth": ("month", DAYS_PER_MONTH),
    "year": ("year", DAYS_PER_YEAR),
}


@dataclass(frozen=True)
class LeadTime:
    raw: str
    days: int | None          # longest end, in calendar days; None when unresolved
    working_days: int | None  # longest end, in working days, when the text says so
    unit: str | None
    status: str
    note: str

    @property
    def resolved(self) -> bool:
        return self.status == RESOLVED

    def earliest_date(self, start: date, calendar: "WorkCalendar | None" = None) -> date | None:
        if not self.resolved:
            return None
        if self.working_days is not None:
            return (calendar or WorkCalendar()).add_working_days(start, self.working_days)
        return start + timedelta(days=self.days or 0)


def _normalise_unit(word: str) -> tuple[str, bool]:
    """Return (canonical unit, is_working)."""
    w = re.sub(r"\s+", " ", word.strip().lower())
    working = w.startswith(("working", "business"))
    w = re.sub(r"^(?:working|business)\s+", "", w)
    w = w.rstrip("s") if w.endswith("s") and w not in {"days", "weeks", "wks"} else w
    w = {"days": "day", "day": "day", "weeks": "week", "week": "week", "wks": "wk",
         "wk": "wk", "months": "month", "month": "month", "mths": "mth", "mth": "mth",
         "years": "year", "year": "year"}.get(w, w)
    return w, working


def _range(text: str) -> tuple[float, float] | None:
    m = re.fullmatch(RANGE, text.strip())
    if not m:
        return None
    first = float(m.group(1))
    second = float(m.group(2)) if m.group(2) else None
    if second is None:
        return first, first
    if second < first:  # "5-3 days" is nonsense; do not pick one
        return None
    return first, second


def parse_lead_time(text: str | None) -> LeadTime:
    raw = (text or "").strip()
    if not raw:
        return LeadTime(raw=raw, days=None, working_days=None, unit=None, status=UNRESOLVED,
                        note="no lead time given in the price sheet")

    body = raw.lower()
    # Strip common wrappers: "approx. 3-5 days", "about 2 weeks", "within 1 month",
    # "3 to 5 business days", "3-5 days (subject to stock)".
    body = re.sub(r"\((?:[^)]*)\)", " ", body)
    body = re.sub(r"\b(?:approx\.?|approximately|about|around|roughly|within|"
                  r"usually|normally|typically|estimated?|lead\s*time|delivery)\b", " ", body)
    body = re.sub(r"[.,;:]+", " ", body).strip()
    body = re.sub(r"\s+", " ", body)

    m = LEAD_RE.fullmatch(body)
    if not m:
        found = ANY_RE.search(body)
        if not found:
            return LeadTime(raw=raw, days=None, working_days=None, unit=None, status=UNRESOLVED,
                            note=f"could not read a duration from {raw!r}")
        m = found

    rng = _range(m.group("first"))
    if rng is None:
        return LeadTime(raw=raw, days=None, working_days=None, unit=None, status=UNRESOLVED,
                        note=f"inconsistent range in {raw!r}")

    unit_word, working = _normalise_unit(m.group("unit"))
    if unit_word not in UNITS:
        return LeadTime(raw=raw, days=None, working_days=None, unit=None, status=UNRESOLVED,
                        note=f"unknown unit in {raw!r}")
    canonical, per_unit = UNITS[unit_word]
    longest = rng[1]

    if working and canonical == "day":
        worst = int(round(longest))
        return LeadTime(raw=raw, days=None, working_days=worst, unit="working day",
                        status=RESOLVED, note=f"{worst} working days")

    if working and canonical == "week":
        worst = int(round(longest)) * WORKING_DAYS_PER_WEEK
        return LeadTime(raw=raw, days=None, working_days=worst, unit="working week",
                        status=RESOLVED, note=f"{int(longest)} working weeks = {worst} working days")

    worst_days = longest * per_unit
    if canonical in {"month", "year"}:
        note = (f"{longest:g} {canonical}(s), counted as {per_unit} calendar days "
                "(the longest possible, so no date is promised early)")
    else:
        note = f"{longest:g} {canonical}(s)"
    return LeadTime(raw=raw, days=int(round(worst_days)), working_days=None,
                    unit=canonical, status=RESOLVED, note=note)


def add_working_days(start: date, days: int, holidays: set[date] | None = None) -> date:
    """Add working days, skipping Saturdays and Sundays (and any holidays given)."""
    holidays = holidays or set()
    current = start
    remaining = days
    while remaining > 0:
        current += timedelta(days=1)
        if current.weekday() >= 5 or current in holidays:
            continue
        remaining -= 1
    return current


def worst_lead_time(texts) -> LeadTime:
    """The longest of several lead times.

    If any line's lead time cannot be read, the whole answer is unresolved: the
    order ships when the slowest line is ready, and we do not know when that is.
    """
    texts = list(texts)
    parsed = [parse_lead_time(t) for t in texts]
    if not parsed:
        return LeadTime(raw="", days=None, working_days=None, unit=None,
                        status=UNRESOLVED, note="no lead times to compare")
    unresolved = [p for p in parsed if not p.resolved]
    if unresolved:
        return LeadTime(raw="; ".join(p.raw for p in unresolved), days=None, working_days=None,
                        unit=None, status=UNRESOLVED,
                        note=f"unreadable lead time: {unresolved[0].note}")

    # Compare in calendar days so working-day and calendar-day lines are comparable.
    def comparable(p: LeadTime) -> int:
        if p.working_days is not None:
            # a working day occupies at least 1 calendar day and, across a
            # weekend, more; 7/5 is the long-run average
            return int(round(p.working_days * CALENDAR_DAYS_PER_WEEK / WORKING_DAYS_PER_WEEK))
        return p.days or 0

    worst = max(parsed, key=comparable)
    return worst


class CalendarError(ValueError):
    """A working calendar that cannot be read. Never silently dropped."""


def _weekday(name) -> int:
    key = str(name).strip().lower()
    if key.isdigit():
        n = int(key)
        if 0 <= n <= 6:
            return n
        raise CalendarError(f"weekday {name!r} is out of range (0=Monday .. 6=Sunday)")
    if key in WEEKDAY_ABBR:
        return WEEKDAY_ABBR[key]
    for i, full in enumerate(WEEKDAY_NAMES):
        if key.startswith(full[:3]):
            return i
    raise CalendarError(f"unrecognised weekday {name!r}; use Monday..Sunday or 0..6")


def parse_working_weekdays(value) -> frozenset[int]:
    """Read config.calendar.working_weekdays.

    Accepts ["Monday", ...], ["Mon", ...], [0, 1, 2], or ranges like ["Mon-Sat"].
    Refusing to guess is the point: an empty or unreadable list raises rather
    than quietly falling back to Mon-Fri, because a wrong calendar issues wrong
    delivery dates.
    """
    if value is None:
        return DEFAULT_WORKING_WEEKDAYS
    if isinstance(value, str):
        value = [value]
    days: set[int] = set()
    for item in value:
        text = str(item).strip()
        for sep in ("-", "–", " to "):
            if sep in text:
                a, _, b = text.partition(sep)
                start, end = _weekday(a), _weekday(b)
                if start <= end:
                    days.update(range(start, end + 1))
                else:  # wraps the weekend, e.g. "Sat-Mon"
                    days.update(range(start, 7))
                    days.update(range(0, end + 1))
                break
        else:
            days.add(_weekday(text))
    if not days:
        raise CalendarError("config.calendar.working_weekdays is empty")
    return frozenset(days)


def parse_holiday(value, default_years=(2026, 2027)) -> list[date]:
    """Read one holiday entry. Accepts a full date or a yearless day/month.

    Yearless entries ("26 January") are expanded to each year in default_years,
    because a holiday list is written once and used across years.
    """
    text = str(value).strip()
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%Y/%m/%d"):
        try:
            return [datetime.strptime(text, fmt).date()]
        except ValueError:
            pass
    m = re.fullmatch(r"(\d{1,2})[\s-]*([A-Za-z]+)", text)
    if m:
        day = int(m.group(1))
        name = m.group(2).lower()[:3]
        if name in WEEKDAY_ABBR and name not in {mo[:3] for mo in MONTH_NAMES}:
            raise CalendarError(f"holiday {value!r} names a weekday, not a date")
        for i, mo in enumerate(MONTH_NAMES, start=1):
            if mo[:3] == name:
                out = []
                for year in default_years:
                    try:
                        out.append(date(year, i, day))
                    except ValueError:
                        pass          # 29 Feb in a non-leap year
                if not out:
                    raise CalendarError(f"holiday {value!r} is not a real date")
                return out
    raise CalendarError(
        f"cannot read holiday {value!r}; use YYYY-MM-DD (2026-12-25), "
        "DD-MM-YYYY, or a day and month like '26 January'"
    )


def parse_holidays(value, default_years=(2026, 2027)) -> frozenset[date]:
    if value is None:
        return frozenset()
    if isinstance(value, str):
        value = [value]
    out: set[date] = set()
    for item in value:
        out.update(parse_holiday(item, default_years))
    return frozenset(out)


@dataclass(frozen=True)
class WorkCalendar:
    weekdays: frozenset[int] = DEFAULT_WORKING_WEEKDAYS
    holidays: frozenset[date] = frozenset()

    def is_working(self, day: date) -> bool:
        return day.weekday() in self.weekdays and day not in self.holidays

    def add_working_days(self, start: date, days: int) -> date:
        current = start
        remaining = days
        while remaining > 0:
            current += timedelta(days=1)
            if self.is_working(current):
                remaining -= 1
        return current


def calendar_from_config(cfg: dict, default_years=(2026, 2027)) -> WorkCalendar:
    """Build the working calendar from config.calendar (optional section)."""
    section = (cfg or {}).get("calendar") or {}
    return WorkCalendar(
        weekdays=parse_working_weekdays(section.get("working_weekdays")),
        holidays=parse_holidays(section.get("holidays"), default_years),
    )


def describe_calendar(cal: WorkCalendar, years=(2026, 2027)) -> list[str]:
    """Human-readable summary of the calendar in force, one line per fact."""
    off = [WEEKDAY_NAMES[i] for i in range(7) if i not in cal.weekdays]
    on = [WEEKDAY_NAMES[i].capitalize() for i in range(7) if i in cal.weekdays]
    lines = [
        f"Working days: {', '.join(on)} ({len(cal.weekdays)} of 7)",
        f"Weekly offs:  {', '.join(w.capitalize() for w in off) if off else 'none — every day is a working day'}",
    ]
    if not cal.holidays:
        lines.append("Holidays:     none configured")
    else:
        by_year: dict[int, list[date]] = {}
        for h in sorted(cal.holidays):
            by_year.setdefault(h.year, []).append(h)
        lines.append(f"Holidays:     {len(cal.holidays)} date(s)")
        for year in sorted(by_year):
            listed = ", ".join(f"{d.strftime('%d %b')} ({d.strftime('%A')})"
                               for d in by_year[year])
            lines.append(f"  {year}: {listed}")
    missing = [y for y in years if y not in {h.year for h in cal.holidays}]
    if missing:
        lines.append(
            f"Coverage gap: no holiday dates configured for "
            f"{', '.join(str(y) for y in missing)}. "
            "Any working-day lead time landing on a public holiday will be wrong."
        )
    return lines
