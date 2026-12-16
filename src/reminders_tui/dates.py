"""Small, deterministic English date grammar for quick add."""

import re
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
DAY = (
    r"today|tomorrow|\d{4}-\d{2}-\d{2}|in \d+ (?:day|week)s?|"
    r"next (?:" + "|".join(WEEKDAYS) + ")"
)
CLOCK = r"noon|midnight|\d{1,2}(?::\d{2})?\s*(?:am|pm)|\d{1,2}:\d{2}"
SUFFIX = re.compile(rf"(?:^|\s)(?P<day>{DAY})(?:\s+(?:at\s+)?(?P<clock>{CLOCK}))?$", re.I)


def quick_add(text, due=None, literal=False, today=None):
    """Extract a trailing date only when there is a separate reminder title."""
    title = text.strip()
    if not title:
        raise ValueError("A reminder needs a title")
    if literal:
        return title, ""
    match = SUFFIX.search(title if due is None else due.strip())
    if due is not None:
        if not match or match.start() != 0:
            raise ValueError("Use a date like tomorrow, next Friday or 2030-01-31 17:00")
    elif not match or not match.start():
        return title, ""
    else:
        title = title[: match.start()].rstrip()

    today = today or date.today()
    day = match["day"].lower()
    try:
        if day in ("today", "tomorrow"):
            target = today + timedelta(days=int(day == "tomorrow"))
        elif day.startswith("next "):
            days = (WEEKDAYS.index(day[5:]) - today.weekday()) % 7
            target = today + timedelta(days=days or 7)
        elif day.startswith("in "):
            _, number, unit = day.split()
            target = today + timedelta(days=int(number) * (7 if unit.startswith("week") else 1))
        else:
            target = date.fromisoformat(day)
        clock = match["clock"]
        if not clock:
            return title, str(target)
        clock = "".join(clock.lower().split())
        clock = {"noon": "12:00", "midnight": "00:00"}.get(clock, clock)
        fmt = "%H:%M"
        if clock.endswith(("am", "pm")):
            fmt = "%I:%M%p" if ":" in clock else "%I%p"
        parsed = datetime.strptime(clock.upper(), fmt)
        return title, f"{target} {parsed:%H:%M}"
    except (ValueError, OverflowError) as exc:
        raise ValueError(f"Invalid date or time: {match[0].strip()}") from exc


def overdue(due, now):
    if not due:
        return False
    cutoff = now.isoformat(sep=" ", timespec="minutes")
    return due < cutoff[: len(due)]


def relative_date(due, now, done=False):
    if not due:
        return ""
    delta = (date.fromisoformat(due[:10]) - now.date()).days
    if delta < 0 and not done:
        label = f"{-delta} day{'s' if delta != -1 else ''} overdue"
    elif delta in (-1, 0, 1):
        label = {-1: "Yesterday", 0: "Today", 1: "Tomorrow"}[delta]
    elif 1 < delta <= 7:
        label = f"In {delta} days"
    else:
        label = due[:10]
    return label + due[10:]


def postponed(due, days):
    """Shift by calendar days and keep the original local wall time."""
    start = date.fromisoformat(due[:10]) if due else date.today()
    try:
        return str(start + timedelta(days=days)) + due[10:]
    except OverflowError as exc:
        raise ValueError("Date exceeds the supported range") from exc


def parse_due(value: str) -> str:
    return quick_add("Reminder", due=value)[1] if value.strip() else ""


def local_due(row) -> str:
    """Compare and sort zoned reminders in local time, but edit in the original zone."""
    value = row["due"]
    zone = row.get("timezone")
    if not zone or " " not in value:
        return value
    try:
        zoned = datetime.fromisoformat(value).replace(tzinfo=ZoneInfo(zone))
        return zoned.astimezone().replace(tzinfo=None).isoformat(sep=" ", timespec="minutes")
    except (ZoneInfoNotFoundError, ValueError, OverflowError):
        # EventKit can supply a fixed offset or private zone name.
        return value
