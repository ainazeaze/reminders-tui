"""One definition for command dispatch, help and contextual hints."""

import curses as c
from dataclasses import dataclass, field
from typing import Union

from .layout import cell_width

Key = Union[str, int]


@dataclass(frozen=True)
class Binding:
    key: Key
    label: str
    aliases: tuple[Key, ...] = ()

    def help_entries(self, width):
        """Repeat the action label when its aliases need more than one line."""
        limit = width - cell_width(self.label) - 1
        names = NAMES.get(self.key, str(self.key))
        for key in self.aliases:
            name = NAMES.get(key, str(key))
            candidate = f"{names}, {name}"
            if cell_width(candidate) > limit:
                yield f"{names} {self.label}"
                names = name
            else:
                names = candidate
        yield f"{names} {self.label}"


BINDINGS = {
    "up": Binding(c.KEY_UP, "up", ("k",)),
    "down": Binding(c.KEY_DOWN, "down", ("j",)),
    "lists": Binding(c.KEY_LEFT, "lists", ("h",)),
    "tasks": Binding(c.KEY_RIGHT, "tasks", ("l", "\n")),
    "first": Binding("gg", "first"),
    "last": Binding("G", "last"),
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
    "delete": Binding("dd", "delete"),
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
    "\n": "Enter",
}
SPECIAL = {
    "up": c.KEY_UP,
    "down": c.KEY_DOWN,
    "left": c.KEY_LEFT,
    "right": c.KEY_RIGHT,
    "space": " ",
    "tab": "\t",
    "shift-tab": c.KEY_BTAB,
    "esc": "\x1b",
    "enter": "\n",
}
SEQUENCE_SECONDS = 1.0


def parse_key(value: str) -> Key:
    if isinstance(value, str):
        if value.lower() in SPECIAL:
            return SPECIAL[value.lower()]
        if 1 <= len(value) <= 2 and value.isprintable() and not any(ch.isspace() for ch in value):
            return value
    raise ValueError(f"Invalid key {value!r}. Use one or two characters, or {', '.join(SPECIAL)}.")


def canonical(key: Key) -> Key:
    return "\n" if key in (c.KEY_ENTER, "\r") else key


@dataclass
class KeyMap:
    bindings: dict[str, Binding] = field(default_factory=lambda: BINDINGS.copy())
    actions: dict[Key, str] = field(init=False, default_factory=dict)
    prefixes: set[str] = field(init=False, default_factory=set)

    def __post_init__(self):
        for action, binding in self.bindings.items():
            for key in (binding.key, *binding.aliases):
                if key in self.actions:
                    raise ValueError(
                        f"Key {NAMES.get(key, str(key))!r} used by {self.actions[key]} and {action}"
                    )
                self.actions[key] = action
                if isinstance(key, str) and len(key) == 2:
                    self.prefixes.add(key[0])
        for prefix in self.prefixes:
            if prefix in self.actions:
                raise ValueError(f"{prefix!r} is both a shortcut and the start of a sequence")

    @classmethod
    def from_config(cls, overrides):
        if not isinstance(overrides, dict):
            raise ValueError("keys must be a TOML table")
        bindings = BINDINGS.copy()
        for name, value in overrides.items():
            if name not in bindings:
                raise ValueError(f"Unknown action: {name}")
            values = value if isinstance(value, list) else [value]
            if not values:
                raise ValueError(f"Missing binding for {name}")
            primary, *aliases = map(parse_key, values)
            bindings[name] = Binding(primary, bindings[name].label, tuple(aliases))
        return cls(bindings)

    def action(self, key: Key):
        return self.actions.get(canonical(key))

    def key_name(self, action: str) -> str:
        key = self.bindings[action].key
        return NAMES.get(key, str(key))

    def hint(self, action: str, label: str = "") -> str:
        return f"{self.key_name(action)} {label or self.bindings[action].label}"

    def movement(self, label: str) -> str:
        return f"{self.key_name('up')}{self.key_name('down')} {label}"

    def help_lines(self, width):
        lines = []
        line = ""
        for binding in self.bindings.values():
            for entry in binding.help_entries(width):
                candidate = f"{line}   {entry}" if line else entry
                if line and cell_width(candidate) > width:
                    lines.append(line)
                    line = entry
                else:
                    line = candidate
        return [*lines, line, "Notes · Enter newline   Ctrl-G save"]

    def footer(self, lists, expanded, done, completed, view, error=False):
        if expanded:
            hints = [self.movement("scroll"), self.hint("clear", "close")]
        elif lists:
            hints = [self.movement("lists"), *map(self.hint, ("tasks", "add", "search", "next"))]
        else:
            hints = [self.hint("lists"), self.hint("toggle", "reopen" if done else "")]
            hints.extend(
                map(
                    self.hint,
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
        if not expanded and view not in ("completed", "overdue"):
            hints.append(self.hint("completed", "hide done" if completed else ""))
        if error:
            return [self.hint("refresh"), *hints]
        return hints if expanded else [*hints, self.hint("refresh")]
