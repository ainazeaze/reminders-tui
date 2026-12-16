"""Drawing helpers. All geometry is in terminal cells."""
import curses as c
import textwrap
import unicodedata
from datetime import datetime
from functools import lru_cache

from .model import ALERTS, REPEATS, VIEWS, daily_progress, filter_rows
from .dates import overdue, relative_date


def cells(ch):
    return 0 if unicodedata.combining(ch) else 2 if unicodedata.east_asian_width(ch) in "WF" else 1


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


@lru_cache(maxsize=128)
def palette_index(hex_color, colors):
    rgb = bytes.fromhex(hex_color)
    if colors >= 256:
        levels = (0, 95, 135, 175, 215, 255)
        indices = [min(range(6), key=lambda i: abs(levels[i]-v)) for v in rgb]
        return 16 + 36*indices[0] + 6*indices[1] + indices[2]
    palette = [(255 if i & 1 else 0, 255 if i & 2 else 0, 255 if i & 4 else 0)
               for i in range(8)]
    return min(range(1, 8), key=lambda i: sum((a-b)**2 for a,b in zip(rgb, palette[i])))


def list_ink(app, entry):
    code = entry.get("color")
    if not code or not c.has_colors():
        return 1
    index = palette_index(code, c.COLORS)
    if index not in app.inks:
        pair = len(app.colors)
        if pair >= min(256, c.COLOR_PAIRS):
            return 1
        c.init_pair(pair, index, -1)
        app.colors.append(c.color_pair(pair))
        app.inks[index] = pair
    return app.inks[index]


def frame(app, x, y, w, h, title, active=False, badge=""):
    color = 1 if active else 2
    app.line(y, x, "╭" + "─"*(w-2) + "╮", color)
    app.line(y+h-1, x, "╰" + "─"*(w-2) + "╯", color)
    for row in range(y+1, y+h-1):
        app.line(row, x, "│", color)
        app.line(row, x+w-1, "│", color)
    prefix = " ▸ " if active else " "
    app.line(y, x+2, prefix + title + " ", 1 if active else 0, c.A_BOLD, w-7-len(badge))
    if badge:
        app.line(y, x+w-len(badge)-4, " "+badge+" ", 1 if active else 0)


def offset(index, count, size):
    return max(0, min(index-size//2, count-size))


def sidebar(app, views, counts, inks, w, h, active):
    frame(app, 0, 2, w, h, "Lists", active)
    keys = list(views)
    start = offset(keys.index(app.view), len(keys), h-3)
    y = 3
    for i, key in enumerate(keys[start:start+h-3], start):
        if i == max(start, len(VIEWS)):
            app.line(y, 2, "MY LISTS", 0, c.A_DIM)
            y += 1
        selected = key == app.view
        attr = c.A_REVERSE if selected and active else c.A_BOLD if selected else 0
        app.line(y, 2, "●" if key not in VIEWS else "◆", inks[key])
        count = str(counts.get(key, 0))
        app.line(y, 4, views[key], 1 if selected else 0, attr, w-7-len(count))
        app.line(y, w-2-len(count), count, 1 if selected else 0, attr)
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


def details(app, row, views, inks, x, y, w, h, expanded):
    frame(app, x, y, w, h, "Details", expanded, "Esc close" if expanded else "i expand")
    if not row:
        app.line(y+1, x+2, "No selection", 0, c.A_DIM)
        return
    lid = row["list"]
    due = row["due"] or "No date"
    if row.get("priority", "none") != "none":
        due += "  ·  " + row["priority"].title() + " priority"
    if row.get("alert", "none") != "none":
        due += "  ·  Alert " + ALERTS.get(row["alert"], "Custom")
    if row.get("repeat", "none") != "none":
        due += "  ·  Repeat " + REPEATS.get(row["repeat"], "Custom")
    lines = []
    for text, color, attr in [(row["title"], 0, c.A_BOLD),
                              (views.get(lid, "")+"  ·  "+due, inks.get(lid, 1), 0),
                              (row.get("notes") or "No notes", 0, 0 if row.get("notes") else c.A_DIM)]:
        lines.extend((line, color, attr) for line in wrap(text, w-4))
    start = min(app.scroll, max(0, len(lines)-h+2)) if expanded else 0
    app.scroll = start
    for i, (text, color, attr) in enumerate(lines[start:start+h-2]):
        app.line(y+i+1, x+2, text, color, attr, w-4)


def tasks(app, rows, views, now, x, w, h, active):
    title = views[app.view] + ("  / "+app.query if app.query else "")
    badge = f"{app.index+1}/{len(rows)}" if rows else "0"
    frame(app, x, 2, w, h, title, active, badge)
    if not rows:
        message = "Loading…" if app.job else "No matches · Esc clears search" if app.query else "No reminders here"
        app.line(3, x+2, message, 0, c.A_DIM, w-4)
    start = offset(app.index, len(rows), h-2)
    for i, row in enumerate(rows[start:start+h-2]):
        attr = c.A_REVERSE if active and i+start == app.index else c.A_DIM if row["done"] else 0
        label = relative_date(row["due"], now, row["done"])
        late = not row["done"] and overdue(row["due"], now)
        if w < 56 and len(label) > 16:
            label = row["due"]
        size = w-8-len(label)
        app.line(3+i, x+2, "✓ " if row["done"] else "○ ", 3 if row["done"] else 1, attr)
        mark = {"high": "!!! ", "medium": "!! ", "low": "! "}.get(row.get("priority"), "")
        if mark:
            app.line(3+i, x+4, mark, 5 if len(mark) == 4 else 4, attr)
        app.line(3+i, x+4+len(mark), row["title"], 0, attr, size-len(mark))
        app.line(3+i, x+w-2-len(label), label, 5 if late else 4, attr)


def draw(app):
    now = datetime.now()
    rows, counts = filter_rows(app.data, app.view, app.query, app.completed, now)
    app.displayed = rows
    views = app.views()
    app.index = min(max(app.index, 0), max(0, len(rows)-1))
    row = rows[app.index] if rows else None
    lists = app.sidebar or not rows
    if lists:
        app.expanded = False
        app.scroll = 0
    w, h = app.w-1, app.h-4
    app.line(0, 1, "● REMINDERS", 1, c.A_BOLD)
    if w >= 64:
        app.line(0, 15, now.strftime("%a %d %b"), 0, c.A_DIM)
    done, total = daily_progress(app.data, now.date())
    filled = round(10*done/total) if total else 0
    progress = f"Today  {done}/{total}  " + "━"*filled + "─"*(10-filled)
    app.line(0, w-len(progress)-1, progress, 3 if done else 1, c.A_BOLD)
    inks = dict(zip(VIEWS, (1, 3, 4, 5, 6)))
    inks.update({entry["id"]: list_ink(app, entry) for entry in app.data["lists"]})
    if app.expanded:
        details(app, row, views, inks, 0, 2, w, h, True)
        hints = ["↑↓ scroll", "Esc close"]
    else:
        split = w >= 79 and h >= 10
        x = min(32, w//3) if split else 0
        if split or app.sidebar:
            sidebar(app, views, counts, inks, x-1 if split else w, h, lists)
        if split or not app.sidebar:
            info = min(9, h//3) if h >= 15 and not lists else 0
            tasks(app, rows, views, now, x, w-x, h-info, not lists)
            if info:
                details(app, row, views, inks, x, 2+h-info, w-x, info, False)
        if lists:
            hints = ["↑↓ lists", "→ tasks", "a add", "/ find", "Tab next"]
        else:
            hints = ["← lists", "Space reopen" if row and row["done"] else "Space done", "i details",
                     "a add", "e edit", "n notes", "p priority", "s postpone", "b alert", "t repeat", "d delete", "/ find"]
        if app.view not in ("completed", "overdue"):
            hints.append("c hide done" if app.completed else "c show done")
        hints.append("r refresh")
    status = app.error or ("Syncing…" if app.job else app.status)
    app.line(app.h-2, 1, status, 5 if app.error else 1, width=w-2 if app.error else w-17)
    mode = {"completed": "Completed", "overdue": "Overdue"}.get(
        app.view, "Including done" if app.completed else "Open only")
    if not app.error:
        app.line(app.h-2, w-1-len(mode), mode, 0, c.A_DIM)
    pos = 1
    for hint in hints:
        if pos+len(hint) <= w-16:
            app.line(app.h-1, pos, hint, 0, c.A_BOLD)
            pos += len(hint)+2
    app.line(app.h-1, w-15, "? help  q quit", 1, c.A_BOLD)
