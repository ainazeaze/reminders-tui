"""Drawing helpers. All geometry is in terminal cells."""

import curses as c
import textwrap
import unicodedata

from .dates import local_due, overdue, relative_date
from .model import ALERTS, REPEATS, VIEWS
from .theme import (
    ACCENT,
    BORDER,
    ERROR,
    PREVIEW_HEIGHT,
    SPLIT_HEIGHT,
    SPLIT_WIDTH,
    SUCCESS,
    WARNING,
)


def cells(ch):
    return 0 if unicodedata.combining(ch) else 2 if unicodedata.east_asian_width(ch) in "WF" else 1


def cell_width(text):
    return sum(map(cells, text))


def clip(value, width):
    out = []
    for ch in value:
        ch = ch if ch.isprintable() else " "
        width -= cells(ch)
        if width < 0:
            while out and width + cells(ch) < 1:
                width += cells(out.pop())
            return "".join(out) + "…"
        out.append(ch)
    return "".join(out)


def frame(app, x, y, w, h, title, active=False, badge=""):
    color = ACCENT if active else BORDER
    app.line(y, x, "╭" + "─" * (w - 2) + "╮", color)
    app.line(y + h - 1, x, "╰" + "─" * (w - 2) + "╯", color)
    for row in range(y + 1, y + h - 1):
        app.line(row, x, "│", color)
        app.line(row, x + w - 1, "│", color)
    prefix = " ▸ " if active else " "
    badge_width = cell_width(badge)
    app.line(y, x + 2, prefix + title + " ", ACCENT if active else 0, c.A_BOLD, w - 7 - badge_width)
    if badge:
        app.line(y, x + w - badge_width - 4, " " + badge + " ", ACCENT if active else 0)


def offset(index, count, size):
    return max(0, min(index - size // 2, count - size))


def sidebar(app, views, counts, inks, w, h, active):
    frame(app, 0, 2, w, h, "Lists", active)
    keys = list(views)
    start = offset(keys.index(app.view), len(keys), h - 3)
    y = 3
    for i, key in enumerate(keys[start : start + h - 3], start):
        if i == max(start, len(VIEWS)):
            app.line(y, 2, "MY LISTS", 0, c.A_DIM)
            y += 1
        selected = key == app.view
        attr = c.A_REVERSE if selected and active else c.A_BOLD if selected else 0
        app.line(y, 2, "●" if key not in VIEWS else "◆", inks[key])
        count = str(counts.get(key, 0))
        app.line(y, 4, views[key], ACCENT if selected else 0, attr, w - 7 - len(count))
        app.line(y, w - 2 - len(count), count, ACCENT if selected else 0, attr)
        y += 1


def wrap(text, width):
    for paragraph in text.splitlines() or [""]:
        for line in textwrap.wrap(paragraph, width) or [""]:
            # textwrap measures characters, but wide glyphs occupy two cells.
            start = used = 0
            for i, ch in enumerate(line):
                if used + cells(ch) > width:
                    yield line[start:i]
                    start, used = i, 0
                used += cells(ch)
            yield line[start:]


def detail_lines(row, views, inks, w):
    lid = row["list"]
    due = row["due"] or "No date"
    if row.get("timezone"):
        due += " " + row["timezone"]
    if row.get("priority", "none") != "none":
        due += "  ·  " + row["priority"].title() + " priority"
    if row.get("alert", "none") != "none":
        due += "  ·  Alert " + ALERTS.get(row["alert"], "Custom")
    if row.get("repeat", "none") != "none":
        due += "  ·  Repeat " + REPEATS.get(row["repeat"], "Custom")
    lines = []
    for text, color, attr in [
        (row["title"], 0, c.A_BOLD),
        (views.get(lid, "") + "  ·  " + due, inks.get(lid, ACCENT), 0),
        (row.get("notes") or "No notes", 0, 0 if row.get("notes") else c.A_DIM),
    ]:
        lines.extend((line, color, attr) for line in wrap(text, w - 4))
    return lines


def details(app, row, views, inks, x, y, w, h, expanded):
    frame(
        app,
        x,
        y,
        w,
        h,
        "Details",
        expanded,
        app.keys.hint("clear", "close") if expanded else app.keys.hint("details", "expand"),
    )
    lines = detail_lines(row, views, inks, w)
    start = app.scroll if expanded else 0
    for i, (text, color, attr) in enumerate(lines[start : start + h - 2]):
        app.line(y + i + 1, x + 2, text, color, attr, w - 4)


def tasks(app, rows, views, now, x, w, h, active):
    title = views[app.view] + ("  / " + app.query if app.query else "")
    badge = f"{app.index + 1}/{len(rows)}" if rows else "0"
    frame(app, x, 2, w, h, title, active, badge)
    if not rows:
        message = (
            "Loading…"
            if app.job
            else f"No matches · {app.keys.key_name('clear')} clears search"
            if app.query
            else "No reminders here"
        )
        app.line(3, x + 2, message, 0, c.A_DIM, w - 4)
    start = offset(app.index, len(rows), h - 2)
    for i, row in enumerate(rows[start : start + h - 2]):
        attr = c.A_REVERSE if active and i + start == app.index else c.A_DIM if row["done"] else 0
        due = local_due(row)
        label = relative_date(due, now, row["done"])
        late = not row["done"] and overdue(due, now)
        if w < 56 and len(label) > 16:
            label = due
        size = w - 8 - len(label)
        app.line(
            3 + i, x + 2, "✓ " if row["done"] else "○ ", SUCCESS if row["done"] else ACCENT, attr
        )
        mark = {"high": "!!! ", "medium": "!! ", "low": "! "}.get(row.get("priority"), "")
        if mark:
            app.line(3 + i, x + 4, mark, ERROR if len(mark) == 4 else WARNING, attr)
        app.line(3 + i, x + 4 + len(mark), row["title"], 0, attr, size - len(mark))
        app.line(3 + i, x + w - 2 - len(label), label, ERROR if late else WARNING, attr)


def draw(app):
    now = app.now
    rows, counts = app.displayed, app.counts
    views = app.views()
    row = rows[app.index] if rows else None
    lists = app.sidebar or not rows
    w, h = app.w - 1, app.h - 4
    app.line(0, 1, "● REMINDERS", ACCENT, c.A_BOLD)
    if w >= 64:
        app.line(0, 15, now.strftime("%a %d %b"), 0, c.A_DIM)
    done, total = app.progress
    filled = round(10 * done / total) if total else 0
    progress = f"Today  {done}/{total}  " + "━" * filled + "─" * (10 - filled)
    app.line(0, w - len(progress) - 1, progress, SUCCESS if done else ACCENT, c.A_BOLD)
    inks = app.view_colors
    if app.expanded:
        details(app, row, views, inks, 0, 2, w, h, True)
    else:
        split = app.w >= SPLIT_WIDTH and app.h >= SPLIT_HEIGHT
        x = min(32, w // 3) if split else 0
        if split or app.sidebar:
            sidebar(app, views, counts, inks, x - 1 if split else w, h, lists)
        if split or not app.sidebar:
            info = min(9, h // 3) if app.h >= PREVIEW_HEIGHT and not lists else 0
            tasks(app, rows, views, now, x, w - x, h - info, not lists)
            if info:
                details(app, row, views, inks, x, 2 + h - info, w - x, info, False)
    error = app.write_error or app.error
    hints = app.keys.footer(
        lists, app.expanded, row and row["done"], app.completed, app.view, error=bool(error)
    )
    status = error or ("Saving…" if app.saving else "Syncing…" if app.job else app.status)
    app.line(app.h - 2, 1, status, ERROR if error else ACCENT, width=w - 2 if error else w - 17)
    mode = {"completed": "Completed", "overdue": "Overdue"}.get(
        app.view, "Including done" if app.completed else "Open only"
    )
    if app.pending_key:
        app.line(app.h - 2, w - 15, app.pending_key + "…", ACCENT, c.A_BOLD)
    elif not error:
        app.line(app.h - 2, w - 1 - len(mode), mode, 0, c.A_DIM)
    fixed = app.keys.hint("help") + "  " + app.keys.hint("quit")
    fixed_pos = w - cell_width(fixed) - 1
    pos = 1
    for hint in hints:
        width = cell_width(hint)
        if pos + width < fixed_pos:
            app.line(app.h - 1, pos, hint, 0, c.A_BOLD)
            pos += width + 2
    app.line(app.h - 1, fixed_pos, fixed, ACCENT, c.A_BOLD)
