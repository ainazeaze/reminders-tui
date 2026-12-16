from datetime import datetime
from typing import Optional, TypedDict

from .dates import local_due, overdue


class ReminderList(TypedDict):
    id: str
    name: str
    color: str


class Metadata(TypedDict, total=False):
    priority: str
    notes: str
    alert: str
    repeat: str
    revision: str
    timezone: str


class Reminder(Metadata):
    id: str
    list: str
    title: str
    due: str
    done: bool


class Snapshot(TypedDict):
    items: list[Reminder]
    lists: list[ReminderList]
    defaultList: Optional[str]


PRIORITIES = {"none": 0, "low": 9, "medium": 5, "high": 1}


def priority_name(number):
    if not number:
        return "none"
    return "high" if number < 5 else "medium" if number == 5 else "low"


VIEWS = {
    "all": "All reminders",
    "today": "Today",
    "scheduled": "Scheduled",
    "overdue": "Overdue",
    "completed": "Completed",
}


def daily_progress(data, today):
    scheduled = [r for r in data["items"] if local_due(r)[:10] == str(today)]
    return sum(bool(r["done"]) for r in scheduled), len(scheduled)


def memberships(row, completed, now):
    if row["done"]:
        yield "completed"
        if not completed:
            return
    yield "all"
    yield row["list"]
    due = local_due(row)
    if due:
        yield "scheduled"
        if due[:10] <= str(now.date()):
            yield "today"
        if not row["done"] and overdue(due, now):
            yield "overdue"


def match_rank(title, query):
    """Rank contiguous matches first, then ordered letters with fewer gaps."""
    if not query:
        return (0, 0)
    title = title.casefold()
    start = title.find(query)
    if start >= 0:
        return (0, start)
    # For each prefix, remember its latest possible start. Updating in
    # reverse prevents a single letter from matching twice.
    if len(query) > len(title):
        return None
    starts = [-1] * len(query)
    best = None
    for pos, ch in enumerate(title):
        for i in range(len(query) - 1, -1, -1):
            if ch != query[i]:
                continue
            start = starts[i - 1] if i else pos
            if start < 0:
                continue
            starts[i] = start
            if i == len(query) - 1:
                gaps = pos - start + 1 - len(query)
                best = gaps if best is None else min(best, gaps)
    return (1, best) if best is not None else None


def filter_rows(data, view, query, completed, now):
    counts = {}
    rows = []
    ranks = {}
    query = query.strip().casefold()
    for row in data["items"]:
        rank = match_rank(row["title"], query)
        if rank is None:
            continue
        for key in memberships(row, completed, now):
            counts[key] = counts.get(key, 0) + 1
            if view == key:
                ranks[row["id"]] = rank
                rows.append(row)
    rows.sort(key=lambda r: (ranks[r["id"]], r["done"], local_due(r) or "z"))
    return rows, counts


def visible(data, view, query, completed):
    return filter_rows(data, view, query, completed, datetime.now())[0]


ALERTS = {
    "none": "Off",
    "at": "At due time",
    "15m": "15 min before",
    "1h": "1 hour before",
    "1d": "1 day before",
}
REPEATS = {"none": "Never", "daily": "Daily", "weekly": "Weekly", "monthly": "Monthly"}


def schedule_error(row, changes):
    due = changes.get("due", row.get("due", ""))
    alert = changes.get("alert", row.get("alert", "none"))
    repeat = changes.get("repeat", row.get("repeat", "none"))
    if "due" in changes and (alert == "custom" or repeat == "custom"):
        return "Edit dates for custom schedules in Apple Reminders"
    if alert != "none" and " " not in due and ("due" in changes or "alert" in changes):
        return "Set a due time or turn off the alert"
    if repeat != "none" and not due and ("due" in changes or "repeat" in changes):
        return "Set a date or turn off repeat"
    return ""
