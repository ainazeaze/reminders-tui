"""Small, deterministic English date grammar for quick add."""
import re
from datetime import date, datetime, timedelta

WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
DAY = (r"today|tomorrow|\d{4}-\d{2}-\d{2}|in \d+ (?:day|week)s?|"
       r"next (?:" + "|".join(WEEKDAYS) + ")")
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
        title = title[:match.start()].rstrip()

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
