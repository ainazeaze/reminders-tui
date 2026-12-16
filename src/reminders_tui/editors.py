"""Keyboard editors that return a value or None on cancellation."""

import curses as c

from . import layout
from .theme import ACCENT, MIN_WIDTH


def choose(app, title, choices, current=None):
    keys = list(choices)
    index = keys.index(current) if current in keys else 0
    while True:
        app.draw()
        if not app.editor_ready():
            return None
        width = min(app.w - 3, MIN_WIDTH)
        height = len(keys) + 3
        x, y = (app.w - width) // 2, (app.h - height) // 2
        for line in range(y, y + height):
            app.line(line, x, " " * width)
        layout.frame(app, x, y, width, height, title, True)
        for i, key in enumerate(keys):
            label = ("✓ " if key == current else "  ") + choices[key]
            app.line(
                y + i + 1,
                x + 2,
                label.ljust(width - 4),
                0,
                c.A_REVERSE if i == index else 0,
                width - 4,
            )
        app.line(y + height - 2, x + 2, "↑↓ select   Enter apply   Esc cancel", ACCENT)
        try:
            k = app.read_key()
        except c.error:
            continue
        if k == "\x1b":
            return None
        if k in ("\n", "\r", c.KEY_ENTER):
            return keys[index]
        if k in (c.KEY_DOWN, "j"):
            index = (index + 1) % len(keys)
        if k in (c.KEY_UP, "k"):
            index = (index - 1) % len(keys)


def notes(app, value):
    lines = value.split("\n")
    y = len(lines) - 1
    x = len(lines[y])
    while True:
        app.s.erase()
        app.h, app.w = app.s.getmaxyx()
        if not app.editor_ready():
            return None
        layout.frame(app, 0, 0, app.w - 1, app.h - 1, "Notes", True, f"Line {y + 1}/{len(lines)}")
        top = layout.offset(y, len(lines), app.h - 3)
        for i, text in enumerate(lines[top : top + app.h - 3], top):
            screen_y = i - top + 1
            if i != y:
                app.line(screen_y, 2, text, width=app.w - 5)
                continue
            before = layout.clip(text[:x][::-1], app.w - 8)[::-1]
            col = 2 + sum(map(layout.cells, before))
            ch = text[x : x + 1] or " "
            app.line(screen_y, 2, before)
            app.line(screen_y, col, ch, ACCENT, c.A_REVERSE)
            col += layout.cells(ch)
            app.line(screen_y, col, text[x + 1 :], width=app.w - 3 - col)
        app.line(app.h - 1, 1, "Enter newline   Ctrl-G save   Esc cancel", ACCENT)
        try:
            k = app.read_key()
        except c.error:
            continue
        text = lines[y]
        if k == "\x1b":
            return None
        if k == "\x07":
            return "\n".join(lines)
        if k in ("\n", "\r", c.KEY_ENTER):
            lines[y : y + 1] = [text[:x], text[x:]]
            y, x = y + 1, 0
        elif k in (c.KEY_BACKSPACE, "\x7f", "\b"):
            if x:
                lines[y] = text[: x - 1] + text[x:]
                x -= 1
            elif y:
                x = len(lines[y - 1])
                lines[y - 1] += lines.pop(y)
                y -= 1
        elif k == c.KEY_DC:
            if x < len(text):
                lines[y] = text[:x] + text[x + 1 :]
            elif y + 1 < len(lines):
                lines[y] += lines.pop(y + 1)
        elif k in (c.KEY_UP, c.KEY_DOWN):
            y = max(0, min(len(lines) - 1, y + (1 if k == c.KEY_DOWN else -1)))
            x = min(x, len(lines[y]))
        elif k == c.KEY_LEFT:
            x = max(0, x - 1)
        elif k == c.KEY_RIGHT:
            x = min(len(text), x + 1)
        elif k in (c.KEY_HOME, "\x01"):
            x = 0
        elif k in (c.KEY_END, "\x05"):
            x = len(text)
        elif k == "\x15":
            lines[y], x = "", 0
        elif isinstance(k, str) and k.isprintable():
            lines[y] = text[:x] + k + text[x:]
            x += 1
