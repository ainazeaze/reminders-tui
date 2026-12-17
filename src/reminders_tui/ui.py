import curses as c
import time
from datetime import datetime

from . import editors, layout, theme
from .config import Preferences
from .dates import parse_due, postponed
from .demo import DemoBackend
from .keys import SEQUENCE_SECONDS
from .model import ALERTS, PRIORITIES, REPEATS, VIEWS, Snapshot, daily_progress, filter_rows
from .service import ReminderService
from .theme import ACCENT, ESCAPE_MS, MIN_HEIGHT, MIN_WIDTH, POLL_MS, WARNING


class App:
    def __init__(self, screen, backend, pool, preferences=None):
        preferences = preferences or Preferences()
        self.keys = preferences.keys
        self.pending_key = ""
        self.pending_target = None
        self.pending_until = 0.0
        self.help_page = 0
        self.help_pages = 1
        if backend is None:
            backend = DemoBackend()
        self.service = ReminderService(backend)
        self.s, self.backend, self.pool = screen, backend, pool
        self.data: Snapshot = (
            backend.read() if pool is None else Snapshot(items=[], lists=[], defaultList=None)
        )
        self.index, self.view, self.query = 0, preferences.start_view, ""
        self.completed = preferences.show_completed
        self.sidebar = False
        self.job = None
        self.saving = False
        self.write_error = ""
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
        self.has_colors = c.has_colors()
        self.inks = {}
        self.colors, self.background = theme.initialize(screen, preferences.theme)
        theme.prepare_colors(self)
        self.s.keypad(True)
        self.s.timeout(POLL_MS)
        c.curs_set(0)

    def prepare_view(self):
        self.now = datetime.now()
        key = (self.view, self.query, self.completed, self.now.replace(second=0, microsecond=0))
        if self.cache_key != key:
            self.displayed, self.counts = filter_rows(
                self.data, self.view, self.query, self.completed, self.now
            )
            self.cache_key = key
        if self.progress_key != self.now.date():
            self.progress = daily_progress(self.data, self.now.date())
            self.progress_key = self.now.date()
        self.index = min(max(self.index, 0), max(0, len(self.displayed) - 1))
        if self.sidebar or not self.displayed:
            self.expanded = False
        if self.expanded and self.w >= MIN_WIDTH and self.h >= MIN_HEIGHT:
            lines = layout.detail_lines(self.displayed[self.index], self.views(), {}, self.w - 1)
            self.scroll = min(self.scroll, max(0, len(lines) - self.h + 6))
        else:
            self.scroll = 0

    def views(self):
        return {**VIEWS, **{x["id"]: x["name"] for x in self.data["lists"]}}

    def read_key(self):
        key = self.s.get_wch()
        if key != "\x1b":
            return key
        # Some terminals send normal cursor sequences even in keypad mode.
        self.s.timeout(ESCAPE_MS)
        try:
            prefix = self.s.get_wch()
            if prefix in ("[", "O"):
                return {
                    "A": c.KEY_UP,
                    "B": c.KEY_DOWN,
                    "C": c.KEY_RIGHT,
                    "D": c.KEY_LEFT,
                    "Z": c.KEY_BTAB,
                }.get(self.s.get_wch(), "")
            c.unget_wch(prefix)
        except c.error:
            pass
        finally:
            self.s.timeout(POLL_MS)
        return key

    def navigate(self, key, count):
        action = self.keys.action(key)
        if action == "lists":
            self.sidebar = True
        elif action == "tasks":
            self.sidebar = False
        elif action in ("first", "last"):
            if self.sidebar or not count:
                self.sidebar = True
                self.view = list(self.views())[0 if action == "first" else -1]
                self.index = 0
            else:
                self.index = 0 if action == "first" else count - 1
        elif action in ("next", "previous", "down", "up"):
            step = 1 if action in ("next", "down") else -1
            if action in ("next", "previous") or self.sidebar or not count:
                self.sidebar = True
                views = list(self.views())
                self.view = views[(views.index(self.view) + step) % len(views)]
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
        theme.prepare_colors(self)
        self.cache_key = self.progress_key = None
        if self.view not in self.views():
            self.view = "all"
        self.prepare_view()
        self.index = next(
            (i for i, row in enumerate(self.displayed) if row["id"] == key), self.index
        )
        if self.pool:
            self.status = "Synced " + time.strftime("%H:%M:%S")
        self.error = ""

    def tick(self):
        if self.job and self.job.done():
            job, self.job = self.job, None
            was_saving, self.saving = self.saving, False
            try:
                snapshot = job.result()
            except (ValueError, RuntimeError, PermissionError) as exc:
                self.error = str(exc)
                if was_saving:
                    self.write_error = self.error
                return
            self.apply_snapshot(snapshot)
        if not self.job and self.backend.poll():
            self.refresh()

    def save(self, action, row, **fields):
        def write_and_read():
            self.service.save(action, row, **fields)
            try:
                return self.backend.read()
            except (RuntimeError, PermissionError) as exc:
                raise RuntimeError(f"Saved, but refresh failed: {exc}") from exc

        if self.job:
            return
        self.write_error = ""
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
        size = min(self.w - x - 1, width if width is not None else self.w)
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
        if w < MIN_WIDTH or h < MIN_HEIGHT:
            self.line(
                0, 0, f"Resize to 48 × 12 or larger · {self.keys.key_name('quit')} quits", WARNING
            )
            return
        self.prepare_view()
        layout.draw(self)
        if self.help:
            self.s.erase()
            shortcuts = self.keys.help_lines(w - 5)
            capacity = h - 4
            self.help_pages = (len(shortcuts) + capacity - 1) // capacity
            self.help_page = min(self.help_page, self.help_pages - 1)
            start = self.help_page * capacity
            self.line(1, 2, "REMINDERS   /   Keys", ACCENT, c.A_BOLD)
            for i, t in enumerate(shortcuts[start : start + capacity]):
                self.line(i + 2, 2, t)
            footer = "Any key returns"
            if self.help_pages > 1:
                footer = f"{self.help_page + 1}/{self.help_pages}   {self.keys.hint('help', 'next page')}   Other keys return"
            self.line(h - 1, 2, footer, ACCENT)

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
            if self.h >= MIN_HEIGHT and self.w >= MIN_WIDTH:
                return True
            self.s.erase()
            self.line(0, 0, "Resize to 48 × 12 · Esc cancels", WARNING)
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
            if not self.editor_ready():
                return None
            for y in range(self.h - 3, self.h):
                self.s.move(y, 0)
                self.s.clrtoeol()
            self.line(self.h - 3, 2, label, ACCENT, c.A_BOLD)
            left = value[:pos][::-1]
            prefix = layout.clip(left, max(0, self.w - 7))[::-1]
            self.line(self.h - 2, 2, prefix)
            y, x = self.s.getyx()
            self.line(y, x, value[pos : pos + 1] or " ", 0, c.A_REVERSE)
            self.line(y, self.s.getyx()[1], value[pos + 1 :])
            self.line(self.h - 1, 2, "Enter accept   Esc cancel   Ctrl-U clear", 0, c.A_DIM)
            try:
                k = self.read_key()
            except c.error:
                continue
            if k == "\x1b":
                return None
            if k in ("\n", "\r", c.KEY_ENTER):
                return value
            if k in (c.KEY_BACKSPACE, "\x7f", "\b") and pos:
                value = value[: pos - 1] + value[pos:]
                pos -= 1
            elif k == c.KEY_DC:
                value = value[:pos] + value[pos + 1 :]
            elif k == c.KEY_LEFT:
                pos = max(0, pos - 1)
            elif k == c.KEY_RIGHT:
                pos = min(len(value), pos + 1)
            elif k in (c.KEY_HOME, "\x01"):
                pos = 0
            elif k in (c.KEY_END, "\x05"):
                pos = len(value)
            elif k == "\x15":
                value, pos = "", 0
            elif isinstance(k, str) and k.isprintable():
                value = value[:pos] + k + value[pos:]
                pos += 1

    def edit(self, row):
        lid = row["list"] if row else self.view
        if lid in VIEWS:
            lid = self.data["defaultList"]
        if not lid:
            self.error = "Create a list in Reminders first"
            return
        old = row or {}
        title = self.ask("Title  ·  " + self.views()[lid], old.get("title", ""))
        if not title or not title.strip():
            return
        due = old.get("due", "today" if self.view in ("today", "scheduled") else "")
        label = "Due · " + (old.get("timezone") or "YYYY-MM-DD or today [HH:MM]")
        while True:
            due = self.ask(label, due)
            if due is None:
                return
            try:
                due = parse_due(due)
            except ValueError:
                label = "Invalid date · try tomorrow 09:00"
                continue
            break
        if row:
            changes = {k: v for k, v in dict(title=title, due=due).items() if v != row[k]}
            if changes:
                self.save("edit", row, **changes)
        else:
            self.save("add", None, title=title, due=due, list=lid)

    def command_target(self):
        if self.help:
            return ("help",)
        if self.sidebar:
            return ("lists", self.view)
        row_id = self.displayed[self.index]["id"] if self.displayed else None
        return ("details" if self.expanded else "tasks", self.view, row_id)

    def command_key(self, key):
        """Resolve a prefix without blocking the main loop or swallowing a new command."""
        now = time.monotonic()
        prefix, self.pending_key = self.pending_key, ""
        if prefix and now < self.pending_until:
            if key == "\x1b":
                return None
            if isinstance(key, str) and prefix + key in self.keys.actions:
                # Consume both keys if sync changed the target. The second key
                # might also be a standalone command for the replacement row.
                if self.pending_target != self.command_target():
                    return None
                return prefix + key
        if key in self.keys.prefixes:
            self.pending_key = key
            self.pending_target = self.command_target()
            self.pending_until = now + SEQUENCE_SECONDS
            return None
        return key

    def run(self):
        self.refresh()
        redraw = True
        minute = None
        while True:
            if self.pending_key and time.monotonic() >= self.pending_until:
                self.pending_key = ""
                redraw = True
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
            k = self.command_key(k)
            if k is None:
                continue
            action = self.keys.action(k)
            if self.help:
                if action == "help" and self.help_pages > 1:
                    self.help_page = (self.help_page + 1) % self.help_pages
                else:
                    self.help = False
                    self.help_page = 0
                continue
            if action == "quit":
                if self.saving:
                    continue
                return
            if self.w < MIN_WIDTH or self.h < MIN_HEIGHT:
                continue
            if not self.expanded and self.navigate(k, len(self.displayed)):
                continue
            self.dispatch(action)

    def dispatch(self, action):
        if action == "help":
            self.help = True
        elif action == "refresh" and not self.job:
            self.write_error = self.error = ""
            self.refresh()
        elif self.expanded:
            if action == "down":
                self.scroll += 1
            elif action == "up":
                self.scroll = max(0, self.scroll - 1)
            elif action == "first":
                self.scroll = 0
            elif action == "last":
                self.scroll = len(
                    layout.detail_lines(self.displayed[self.index], self.views(), {}, self.w - 1)
                )
            elif action in ("details", "clear"):
                self.expanded = False
        elif action == "clear":
            self.query, self.index = "", 0
        elif action == "search":
            self.search()
        elif action == "completed" and self.view not in ("completed", "overdue"):
            self.completed = not self.completed
        elif self.job:
            return
        elif action == "add":
            self.edit(None)
        elif self.displayed and not self.sidebar:
            self.task_action(action, self.displayed[self.index])

    def task_action(self, action, row):
        if action == "details":
            self.expanded = True
        elif action == "postpone":
            options = {}
            for days in (1, 7):
                try:
                    options[days] = postponed(row["due"], days)
                except ValueError:
                    continue
            if not options:
                self.error = "Date exceeds the supported range"
                return
            days = editors.choose(
                self,
                "Postpone",
                {k: ("One day" if k == 1 else "One week") + " · " + v for k, v in options.items()},
            )
            if days:
                self.save("edit", row, due=options[days])
        elif action in ("alert", "repeat", "priority"):
            choices = {
                "alert": ALERTS,
                "repeat": REPEATS,
                "priority": {name: name.title() for name in PRIORITIES},
            }[action]
            current = row.get(action, "none")
            if current == "custom":
                self.error = f"Edit custom {action} settings in Reminders"
                return
            choice = editors.choose(self, action.title(), choices, current)
            if choice and choice != current:
                self.save("edit", row, **{action: choice})
        elif action == "notes":
            value = editors.notes(self, row.get("notes", ""))
            if value is not None and value != row.get("notes", ""):
                self.save("edit", row, notes=value)
        elif action == "edit":
            self.edit(row)
        elif action == "toggle":
            self.save("edit", row, done=not row["done"])
        elif action == "delete" and self.ask("Type yes to delete · " + row["title"]) == "yes":
            self.save("delete", row)
