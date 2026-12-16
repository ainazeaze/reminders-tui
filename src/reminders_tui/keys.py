"""One definition for command dispatch, help and contextual hints."""

import curses as c
from dataclasses import dataclass, field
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
    "tasks": Binding(c.KEY_RIGHT, "tasks", ("\n",)),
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
NAMES["\n"] = "Enter"


def parse_key(value: str) -> Key:
    if isinstance(value, str):
        if value.lower() in SPECIAL:
            return SPECIAL[value.lower()]
        if len(value) == 1 and value.isprintable():
            return value
    raise ValueError(f"Invalid key {value!r}. Use a character or {', '.join(SPECIAL)}.")


def canonical(key: Key) -> Key:
    return "\n" if key in (c.KEY_ENTER, "\r") else key


@dataclass
class KeyMap:
    bindings: dict[str, Binding] = field(default_factory=lambda: BINDINGS.copy())
    actions: dict[Key, str] = field(init=False, default_factory=dict)

    def __post_init__(self):
        for action, binding in self.bindings.items():
            for key in (binding.key, *binding.aliases):
                if key in self.actions:
                    raise ValueError(
                        f"Key {NAMES.get(key, str(key))!r} used by {self.actions[key]} and {action}"
                    )
                self.actions[key] = action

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
            names = "/".join(NAMES.get(k, str(k)) for k in (binding.key, *binding.aliases))
            entry = f"{names} {binding.label}"
            if line and len(line) + len(entry) + 3 > width:
                lines.append(line)
                line = ""
            line = (line + "   " + entry).strip()
        return [*lines, line, "Notes · Enter newline   Ctrl-G save"]

    def footer(self, lists, expanded, done, completed, view):
        if expanded:
            return [self.movement("scroll"), self.hint("clear", "close")]
        if lists:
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
        if view not in ("completed", "overdue"):
            hints.append(self.hint("completed", "hide done" if completed else ""))
        return [*hints, self.hint("refresh")]
