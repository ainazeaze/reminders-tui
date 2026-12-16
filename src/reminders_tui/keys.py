"""One definition for command dispatch, help and contextual hints."""

import curses as c
from dataclasses import dataclass
from typing import Union

Key = Union[str, int]


@dataclass(frozen=True)
class Binding:
    key: Key
    label: str
    aliases: tuple[Key, ...] = ()


BINDINGS = {
    "up": Binding(c.KEY_UP, "up", ("k",)),
    "down": Binding(c.KEY_DOWN, "down", ("j",)),
    "lists": Binding(c.KEY_LEFT, "lists"),
    "tasks": Binding(c.KEY_RIGHT, "tasks", ("\n", "\r", c.KEY_ENTER)),
    "next": Binding("\t", "next"),
    "previous": Binding(c.KEY_BTAB, "previous"),
    "toggle": Binding(" ", "done"),
    "details": Binding("i", "details"),
    "add": Binding("a", "add"),
    "edit": Binding("e", "edit"),
    "notes": Binding("n", "notes"),
    "priority": Binding("p", "priority"),
    "postpone": Binding("s", "postpone"),
    "alert": Binding("b", "alert"),
    "repeat": Binding("t", "repeat"),
    "delete": Binding("d", "delete"),
    "search": Binding("/", "find"),
    "completed": Binding("c", "show done"),
    "clear": Binding("\x1b", "clear"),
    "refresh": Binding("r", "refresh"),
    "help": Binding("?", "help"),
    "quit": Binding("q", "quit"),
}
NAMES = {
    c.KEY_UP: "↑",
    c.KEY_DOWN: "↓",
    c.KEY_LEFT: "←",
    c.KEY_RIGHT: "→",
    c.KEY_BTAB: "Shift-Tab",
    "\t": "Tab",
    " ": "Space",
    "\x1b": "Esc",
}
ACTIONS = {
    key: action for action, binding in BINDINGS.items() for key in (binding.key, *binding.aliases)
}


def key_name(action: str) -> str:
    key = BINDINGS[action].key
    return NAMES.get(key, str(key))


def hint(action: str, label: str = "") -> str:
    return f"{key_name(action)} {label or BINDINGS[action].label}"


def movement(label: str) -> str:
    return f"{key_name('up')}{key_name('down')} {label}"


def help_lines():
    aliases = "/".join(str(BINDINGS[k].aliases[0]) for k in ("down", "up"))
    return [
        "REMINDERS   /   Keys",
        f"{movement(aliases)} move   {hint('lists')}   {hint('tasks')}",
        "   ".join(map(hint, ("next", "previous", "completed"))),
        "   ".join(map(hint, ("add", "edit", "delete", "toggle"))),
        "   ".join(map(hint, ("details", "search", "clear"))),
        "   ".join(map(hint, ("priority", "notes", "postpone"))),
        "   ".join(map(hint, ("alert", "repeat", "refresh", "quit"))),
        "Notes · Enter newline   Ctrl-G save",
        "Alerts need a time. Repeat needs a date.",
        "Any key returns",
    ]


def footer(lists, expanded, done, completed, view):
    if expanded:
        return [movement("scroll"), hint("clear", "close")]
    if lists:
        hints = [movement("lists"), *map(hint, ("tasks", "add", "search", "next"))]
    else:
        hints = [hint("lists"), hint("toggle", "reopen" if done else "")]
        hints.extend(
            map(
                hint,
                (
                    "details",
                    "add",
                    "edit",
                    "notes",
                    "priority",
                    "postpone",
                    "alert",
                    "repeat",
                    "delete",
                    "search",
                ),
            )
        )
    if view not in ("completed", "overdue"):
        hints.append(hint("completed", "hide done" if completed else ""))
    return [*hints, hint("refresh")]
