import curses as c
import time
from datetime import datetime
from . import editors, layout
from .dates import parse_due, postponed
from .service import ReminderService
from .demo import DemoBackend

from .model import (ALERTS, PRIORITIES, REPEATS, VIEWS, Snapshot, filter_rows, daily_progress)


class App:
    def __init__(self, screen, backend, pool):
        if backend is None:
            backend = DemoBackend()
        self.service = ReminderService(backend)
        self.s, self.backend, self.pool = screen, backend, pool
        self.data: Snapshot = backend.read() if pool is None else Snapshot(items=[], lists=[], defaultList=None)
        self.index, self.view, self.query = 0, "all", ""
        self.completed = False
        self.sidebar = False
        self.job = None
        self.saving = False
        self.cache_key = None
        self.progress_key = None
        self.progress = (0, 0)
        self.counts = {}
        self.now = datetime.now()
        self.status = "Demo · changes stay in memory" if pool is None else ""
        self.error = ""
        self.help = False
        self.expanded = False
        self.scroll = 0
        self.displayed = []
        self.inks = {}
        self.colors = [0] * 8
        if c.has_colors():
            c.use_default_colors()
            for n, color in enumerate([6, 4, 2, 3, 1, 5, 7], 1):
                c.init_pair(n, color, -1)
                self.colors[n] = c.color_pair(n)
        self.s.keypad(True)
        self.s.timeout(150)
        c.curs_set(0)

    def prepare_view(self):
        self.now = datetime.now()
        key = (self.view, self.query, self.completed, self.now.replace(second=0, microsecond=0))
        if self.cache_key != key:
            self.displayed, self.counts = filter_rows(
                self.data, self.view, self.query, self.completed, self.now)
            self.cache_key = key
        if self.progress_key != self.now.date():
            self.progress = daily_progress(self.data, self.now.date())
            self.progress_key = self.now.date()
        self.index = min(max(self.index, 0), max(0, len(self.displayed)-1))
        if self.sidebar or not self.displayed:
            self.expanded = False
        if self.expanded:
            lines = layout.detail_lines(self.displayed[self.index], self.views(), {}, self.w-1)
            self.scroll = min(self.scroll, max(0, len(lines)-self.h+6))
        else:
            self.scroll = 0

    def views(self):
        return {**VIEWS,
                **{x["id"]:x["name"] for x in self.data["lists"]}}

    def read_key(self):
        key = self.s.get_wch()
        if key != "\x1b":
            return key
        # Some terminals send normal cursor sequences even in keypad mode.
        self.s.timeout(30)
        try:
            prefix = self.s.get_wch()
            if prefix in ("[", "O"):
                return {"A": c.KEY_UP, "B": c.KEY_DOWN, "C": c.KEY_RIGHT,
                        "D": c.KEY_LEFT, "Z": c.KEY_BTAB}.get(self.s.get_wch(), "")
            c.unget_wch(prefix)
        except c.error:
            pass
        finally:
            self.s.timeout(150)
        return key

    def navigate(self, key, count):
        if key == c.KEY_LEFT:
            self.sidebar = True
        elif key in (c.KEY_RIGHT, "\n", "\r", c.KEY_ENTER):
            self.sidebar = False
        elif key in ("\t", c.KEY_BTAB, "j", "k", c.KEY_UP, c.KEY_DOWN):
            step = 1 if key in ("\t", "j", c.KEY_DOWN) else -1
            if key in ("\t", c.KEY_BTAB) or self.sidebar or not count:
                self.sidebar = True
                keys = list(self.views())
                self.view = keys[(keys.index(self.view) + step) % len(keys)]
                self.index = 0
            else:
                self.index = max(0, min(self.index + step, count - 1))
        else:
            return False
        return True

    def refresh(self):
        if self.pool and not self.job:
            self.job = self.pool.submit(self.backend.read)

    def apply_snapshot(self, snapshot):
        key = self.displayed[self.index]["id"] if self.index < len(self.displayed) else None
        self.data = snapshot
        self.cache_key = self.progress_key = None
        if self.view not in self.views():
            self.view = "all"
        self.prepare_view()
        self.index = next((i for i, row in enumerate(self.displayed) if row["id"] == key), self.index)
        if self.pool:
            self.status = "Synced " + time.strftime("%H:%M:%S")
        self.error = ""

    def tick(self):
        if self.job and self.job.done():
            job, self.job = self.job, None
            self.saving = False
            try:
                snapshot = job.result()
            except (ValueError, RuntimeError, PermissionError) as exc:
                self.error = str(exc)
                return
            self.apply_snapshot(snapshot)
        if not self.job and self.backend.poll():
            self.refresh()

    def save(self, action, row, **fields):
        def write_and_read():
            self.service.save(action, row, **fields)
            return self.backend.read()

        if self.job:
            return
        if self.pool:
            self.error = ""
            self.saving = True
            self.job = self.pool.submit(write_and_read)
            return
        try:
            snapshot = write_and_read()
        except (ValueError, RuntimeError, PermissionError) as exc:
            self.error = str(exc)
            return
        self.apply_snapshot(snapshot)

    def line(self, y, x, text, color=0, attr=0, width=None):
        size = min(self.w-x-1, width if width is not None else self.w)
        if size <= 0 or y < 0 or y >= self.h:
            return
        try:
            self.s.addstr(y, x, layout.clip(text, size), self.colors[color] | attr)
        except c.error:
            pass

    def draw(self):
        self.s.erase()
        self.h, self.w = self.s.getmaxyx()
        h, w = self.h, self.w
        b, dim, rev = c.A_BOLD, c.A_DIM, c.A_REVERSE
        if w < 48 or h < 12:
            self.line(0,0,"Resize to 48 × 12 or larger · q quits",4)
            return
        self.prepare_view()
        layout.draw(self)
        if self.help:
            self.s.erase()
            shortcuts = [
                "REMINDERS   /   Keys",
                "↑↓ j/k move   ← lists   → tasks   Tab next",
                "a add   e edit   d delete   Space complete",
                "i details   ↑↓ scroll   Esc close",
                "p priority   n notes   s postpone",
                "b alert   t repeat   c show/hide completed",
                "/ search   Esc clear   r refresh   q quit",
                "Notes · Enter newline   Ctrl-G save",
                "Alerts need a time. Repeat needs a date.",
                "Any key returns",
            ]
            for i,t in enumerate(shortcuts):
                self.line(i+1,2,t,1 if i==0 else 0)

    def search(self):
        previous = self.query, self.index, self.sidebar
        self.sidebar = False
        self.index = 0
        result = self.ask("Find · type letters in order", self.query, preview=True)
        if result is None:
            self.query, self.index, self.sidebar = previous
        else:
            self.query = result.strip()

    def editor_ready(self):
        while True:
            self.h, self.w = self.s.getmaxyx()
            if self.h >= 12 and self.w >= 48:
                return True
            self.s.erase()
            self.line(0, 0, "Resize to 48 × 12 · Esc cancels", 4)
            try:
                if self.read_key() == "\x1b":
                    return False
            except c.error:
                continue

    def ask(self, label, value="", preview=False):
        pos = len(value)
        while True:
            if preview:
                self.query = value
            self.draw()
            if not self.editor_ready(): return None
            for y in range(self.h-3,self.h):
                self.s.move(y,0)
                self.s.clrtoeol()
            self.line(self.h-3,2,label,1,c.A_BOLD)
            left = value[:pos][::-1]
            prefix = layout.clip(left,max(0,self.w-7))[::-1]
            self.line(self.h-2,2,prefix)
            y,x = self.s.getyx()
            self.line(y,x,value[pos:pos+1] or " ",0,c.A_REVERSE)
            self.line(y,self.s.getyx()[1],value[pos+1:])
            self.line(self.h-1,2,"Enter accept   Esc cancel   Ctrl-U clear",0,c.A_DIM)
            try:
                k = self.read_key()
            except c.error:
                continue
            if k == "\x1b": return None
            if k in ("\n","\r",c.KEY_ENTER): return value
            if k in (c.KEY_BACKSPACE,"\x7f","\b") and pos:
                value = value[:pos-1]+value[pos:]
                pos -= 1
            elif k == c.KEY_DC: value = value[:pos]+value[pos+1:]
            elif k == c.KEY_LEFT: pos = max(0,pos-1)
            elif k == c.KEY_RIGHT: pos = min(len(value),pos+1)
            elif k in (c.KEY_HOME,"\x01"): pos = 0
            elif k in (c.KEY_END,"\x05"): pos = len(value)
            elif k == "\x15": value,pos = "",0
            elif isinstance(k,str) and k.isprintable():
                value = value[:pos]+k+value[pos:]
                pos += 1

    def edit(self, row):
        lid = row["list"] if row else self.view
        if lid in VIEWS:
            lid = self.data["defaultList"]
        if not lid:
            self.error = "Create a list in Reminders first"
            return
        old = row or {}
        title = self.ask("Title  ·  "+self.views()[lid],old.get("title",""))
        if not title or not title.strip(): return
        due = old.get("due","today" if self.view in ("today", "scheduled") else "")
        label = "Due · YYYY-MM-DD or today [HH:MM]"
        while True:
            due = self.ask(label,due)
            if due is None: return
            try:
                due = parse_due(due)
            except ValueError:
                label = "Invalid date · try tomorrow 09:00"
                continue
            break
        if row:
            changes = {k:v for k,v in dict(title=title,due=due).items() if v!=row[k]}
            if changes: self.save("edit", row, **changes)
        else:
            self.save("add",None,title=title,due=due,list=lid)

    def run(self):
        self.refresh()
        redraw = True
        minute = None
        while True:
            previous_job = self.job
            self.tick()
            # Recompute counts and deadlines on input, sync or minute rollover.
            current = time.time() // 60
            if redraw or previous_job is not self.job or current != minute:
                self.draw()
                minute = current
                redraw = False
            try:
                k = self.read_key()
            except c.error:
                continue
            redraw = True
            if self.help:
                self.help = False
                continue
            if k == "q":
                if self.saving:
                    self.status = "Finishing save…"
                    continue
                return
            if self.w < 48 or self.h < 12: continue
            if self.expanded:
                if k in ("j", c.KEY_DOWN): self.scroll += 1
                elif k in ("k", c.KEY_UP): self.scroll = max(0, self.scroll-1)
                elif k == "?": self.help = True
                elif k in ("i", "\x1b"): self.expanded = False
                continue
            rows = self.displayed
            row = rows[self.index] if rows else None
            if self.navigate(k, len(rows)):
                continue
            elif k == "?": self.help = True
            elif k == "\x1b": self.query,self.index = "",0
            elif k == "/":
                self.search()
            elif self.job: continue
            elif self.error and k == "r" and self.pool is None: self.error = ""
            elif k == "r": self.refresh()
            elif k == "c" and self.view not in ("completed", "overdue"):
                self.completed = not self.completed
            elif k == "a": self.edit(None)
            elif row and not self.sidebar:
                if k == "i": self.expanded = True
                elif k == "s":
                    options = {}
                    for days in (1, 7):
                        try:
                            options[days] = postponed(row["due"], days)
                        except ValueError:
                            continue
                    if not options:
                        self.error = "Date exceeds the supported range"
                        continue
                    days = editors.choose(self, "Postpone", {
                        k: ("One day" if k == 1 else "One week") + " · " + v
                        for k, v in options.items()
                    })
                    if days:
                        self.save("edit", row, due=options[days])
                elif k in ("b", "t", "p"):
                    field, choices = {
                        "b": ("alert", ALERTS),
                        "t": ("repeat", REPEATS),
                        "p": ("priority", {name: name.title() for name in PRIORITIES}),
                    }[k]
                    current = row.get(field, "none")
                    if current == "custom":
                        self.error = f"Edit custom {field} settings in Reminders"
                        continue
                    choice = editors.choose(self, field.title(), choices, current)
                    if choice and choice != current:
                        self.save("edit", row, **{field: choice})
                elif k == "n":
                    value = editors.notes(self, row.get("notes", ""))
                    if value is not None and value != row.get("notes", ""):
                        self.save("edit", row, notes=value)
                elif k == "e": self.edit(row)
                elif k == " ": self.save("edit",row,done=not row["done"])
                elif k == "d" and self.ask("Type yes to delete · "+row["title"])=="yes":
                    self.save("delete",row)
