from datetime import date, datetime, timedelta
from typing import Optional, TypedDict, Union


class Snapshot(TypedDict):
    items: list[dict[str, Union[str, bool]]]
    lists: list[dict[str, str]]
    defaultList: Optional[str]


def sample() -> Snapshot:
    lists = [dict(id=name, name=name) for name in ("Personal", "Studio", "Groceries")]
    items = []
    for i, (title, offset, clock, group) in enumerate([
        ("Return library books", -1, "", 0), ("Review the new prints", 0, " 14:30", 1),
        ("Pick up coffee beans", 0, "", 2), ("Book train tickets", 1, "", 0),
        ("Send the final layouts", 4, " 11:00", 1), ("Fresh basil", None, "", 2),
        ("Water the plants", 0, "", 0)]):
        due = str(date.today() + timedelta(days=offset)) + clock if offset is not None else ""
        items.append(dict(id=str(i), list=lists[group]["id"], title=title,
                          due=due, done=i == 6))
    return dict(lists=lists, items=items, defaultList="Personal")


def parse_due(value):
    value = value.strip().lower()
    if not value:
        return ""
    for offset, word in enumerate(("today", "tomorrow")):
        if value.split()[0] == word:
            value = str(date.today() + timedelta(days=offset)) + value[len(word):]
    fmt = "%Y-%m-%d" + (" %H:%M" if " " in value else "")
    return datetime.strptime(value, fmt).strftime(fmt)


def visible(data, view, query, completed):
    today = str(date.today())
    def match(row):
        if row["done"] and not completed:
            return False
        if query.casefold() not in row["title"].casefold():
            return False
        if view == "today":
            return row["due"] and row["due"][:10] <= today
        if view == "scheduled":
            return bool(row["due"])
        return view == "all" or row["list"] == view
    return sorted(filter(match, data["items"]),
                  key=lambda r: (r["done"], r["due"] or "z"))
