"""In-memory backend for the interactive demo and offline tests."""

from datetime import date, timedelta
from uuid import uuid4

from .model import Reminder, ReminderList, Snapshot
from .service import check_current


def sample() -> Snapshot:
    lists = [
        ReminderList(id=name, name=name, color=color)
        for name, color in (("Personal", "ff9500"), ("Studio", "af52de"), ("Groceries", "34c759"))
    ]
    items = []
    for i, (title, offset, clock, group) in enumerate(
        [
            ("Return library books", -1, "", 0),
            ("Review the new prints", 0, " 14:30", 1),
            ("Pick up coffee beans", 0, "", 2),
            ("Book train tickets", 1, "", 0),
            ("Send the final layouts", 4, " 11:00", 1),
            ("Fresh basil", None, "", 2),
            ("Water the plants", 0, "", 0),
        ]
    ):
        due = str(date.today() + timedelta(days=offset)) + clock if offset is not None else ""
        items.append(
            Reminder(id=str(i), list=lists[group]["id"], title=title, due=due, done=i == 6)
        )
    items[1]["priority"] = "high"
    items[0]["notes"] = "Bring the architecture books back to the central branch."
    items[1]["notes"] = "Check the paper stock and compare the two color proofs."
    return Snapshot(lists=lists, items=items, defaultList="Personal")


class DemoBackend:
    def __init__(self):
        self.data = sample()

    def catalog(self):
        return Snapshot(lists=self.data["lists"], items=[], defaultList=self.data["defaultList"])

    def read(self, completed=True, list_id=None):
        data = self.catalog()
        data["items"] = [
            r.copy()
            for r in self.data["items"]
            if (completed or not r["done"]) and (not list_id or list_id == r["list"])
        ]
        return data

    def get(self, identifier):
        return next((r.copy() for r in self.data["items"] if r["id"] == identifier), None)

    def save(self, action, expected, fields):
        if expected is None:
            row = Reminder(
                id=str(uuid4()),
                title=fields["title"],
                list=fields["list"],
                due=fields.get("due", ""),
                done=False,
            )
            self.data["items"].append(row)
            return row["id"]
        row = next((r for r in self.data["items"] if r["id"] == expected["id"]), None)
        check_current(expected, row)
        assert row is not None
        if action == "delete":
            self.data["items"].remove(row)
            return None
        row.update(fields)
        return row["id"]

    def poll(self):
        return False

    def close(self):
        pass
