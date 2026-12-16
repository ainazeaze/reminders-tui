"""Non-interactive commands. Keep stdout usable in pipelines."""

import argparse
import json

from .dates import quick_add
from .model import visible
from .service import ReminderService


def parser():
    root = argparse.ArgumentParser(
        description="Manage Apple Reminders. With no command, open the TUI."
    )
    root.add_argument("--demo", action="store_true", help="use temporary sample data")
    root.add_argument("--config", metavar="PATH", help="use a different TUI configuration file")
    root.add_argument("--theme", metavar="NAME", help="override the TUI palette for one run")
    commands = root.add_subparsers(dest="command")
    shared = argparse.ArgumentParser(add_help=False)
    shared.add_argument(
        "--demo", action="store_true", default=argparse.SUPPRESS, help="use temporary sample data"
    )
    shared.add_argument("--json", action="store_true", help="print machine-readable JSON")
    for name, description in (
        ("list", "list open reminders"),
        ("today", "show today's reminders including overdue items"),
        ("overdue", "show unfinished reminders past their deadline"),
        ("search", "find reminders by title"),
    ):
        sub = commands.add_parser(name, parents=[shared], help=description)
        sub.add_argument("-l", "--list", dest="target", help="list name or ID")
        if name != "overdue":
            sub.add_argument("--all", action="store_true", help="include completed reminders")
        if name == "search":
            sub.add_argument("query", help="case-insensitive substring")
    add = commands.add_parser("add", parents=[shared], help="create a reminder")
    add.add_argument("title", help='title with optional date, e.g. "Buy milk tomorrow at 5pm"')
    add.add_argument("-l", "--list", dest="target", help="destination list name or ID")
    dates = add.add_mutually_exclusive_group()
    dates.add_argument("--due", help='explicit date, e.g. "next Friday at noon"')
    dates.add_argument("--literal", action="store_true", help="keep date words in the title")
    done = commands.add_parser("done", parents=[shared], help="complete a reminder by ID")
    done.add_argument("id", help="full ID printed by list")
    return root


def resolve_list(data, target):
    if target is None:
        return data["defaultList"]
    for entry in data["lists"]:
        if entry["id"] == target:
            return target
    ids = [entry["id"] for entry in data["lists"] if entry["name"].casefold() == target.casefold()]
    if not ids:
        raise ValueError(f"No list named {target!r}")
    if len(ids) != 1:
        raise ValueError(f"Multiple lists named {target!r}. Use a list ID.")
    return ids[0]


def printable(value):
    return "".join(ch if ch.isprintable() else " " for ch in value)


def output(rows, data, as_json):
    names = {entry["id"]: entry["name"] for entry in data["lists"]}
    records = [
        {
            "priority": "none",
            "notes": "",
            "repeat": "none",
            "alert": "none",
            **row,
            "list_name": names.get(row["list"], ""),
        }
        for row in rows
    ]
    if as_json:
        for record in records:
            record.pop("revision", None)
        print(json.dumps(records, ensure_ascii=False))
        return
    for row in records:
        status = "✓" if row["done"] else "○"
        print(
            f"{row['id']}  {status}  {row['due'] or '—':16}  "
            f"{printable(row['title'])}  [{printable(row['list_name'])}]"
        )
    if not records:
        print("No matching reminders.")


def run(args, service: ReminderService):
    backend = service.backend
    if args.command == "add":
        title, due = quick_add(args.title, args.due, args.literal)
        data = backend.catalog()
        lid = resolve_list(data, args.target)
        row = service.save("add", None, title=title, due=due, list=lid)
        output([row], data, args.json)
        return
    if args.command == "done":
        data = backend.catalog()
        output([service.complete(args.id)], data, args.json)
        return
    view = args.command if args.command in ("today", "overdue") else "all"
    lid = resolve_list(backend.catalog(), args.target) if args.target is not None else None
    completed = getattr(args, "all", False)
    data = backend.read(completed, lid)
    rows = visible(data, view, "", completed)
    if args.command == "search":
        query = args.query.casefold()
        rows = [r for r in rows if query in r["title"].casefold()]
    output(rows, data, args.json)
