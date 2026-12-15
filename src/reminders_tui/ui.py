import curses as c
import time
import unicodedata
from datetime import date
from uuid import uuid4

from .model import Snapshot, parse_due, sample, visible


def clip(value, width):
    out = ""
    for ch in value:
        if not ch.isprintable():
            ch = " "
        width -= 0 if unicodedata.combining(ch) else (2 if unicodedata.east_asian_width(ch) in "WF" else 1)
        if width < 0:
            return out[:-1] + "…" if out else ""
        out += ch
    return out


class App:
    def __init__(self, screen, backend, pool):
        self.demo = backend is None
        self.s, self.backend, self.pool = screen, backend, pool
        self.data: Snapshot = sample() if self.demo else dict(items=[], lists=[], defaultList=None)
        self.index, self.view, self.query = 0, "all", ""
        self.completed = False
        self.sidebar = False
        self.job = None
        self.status = "Demo · changes stay in memory" if self.demo else ""
        self.error = ""
        self.help = False
        self.colors = [0] * 8
        if c.has_colors():
            c.use_default_colors()
            for n, color in enumerate([6, 4, 2, 3, 1, 5, 7], 1):
                c.init_pair(n, color, -1)
                self.colors[n] = c.color_pair(n)
        self.s.keypad(True)
        self.s.timeout(150)
        c.curs_set(0)

    def rows(self):
        return visible(self.data, self.view, self.query, self.completed)

    def views(self):
        return {"all":"All reminders", "today":"Today", "scheduled":"Scheduled",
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
        if not self.demo and not self.job:
            self.backend.changed.clear()
            self.job = self.pool.submit(self.backend.read, completed=self.completed)

    def tick(self):
        if self.job and self.job.done():
            rows = self.rows()
            key = rows[self.index]["id"] if self.index < len(rows) else None
            try:
                self.data = self.job.result()
                if self.view not in self.views():
                    self.view = "all"
                self.index = next((i for i,r in enumerate(self.rows()) if r["id"] == key), self.index)
                self.status = "Synced " + time.strftime("%H:%M:%S")
                self.error = ""
            except Exception as exc:
                self.error = str(exc)
            self.job = None
        if self.backend and self.backend.poll():
            self.refresh()

    def save(self, action, row, **fields):
        self.error = ""
        if self.demo:
            if action == "delete":
                self.data["items"].remove(row)
            elif action == "add":
                self.data["items"].append(dict(id=str(uuid4()), done=False, **fields))
            else:
                row.update(fields)
            return
        self.line(self.h-2, 2, "Saving…", 3, c.A_BOLD)
        self.s.refresh()
        try:
            if row:
                fields.update(id=row["id"], list=row["list"])
            self.backend.save(action, **fields)
        except Exception as exc:
            self.error = "Check Reminders · " + str(exc)
            return
        self.refresh()

    def line(self, y, x, text, color=0, attr=0, width=None):
        size = min(self.w-x-1, width if width is not None else self.w)
        if size <= 0 or y < 0 or y >= self.h:
            return
        try:
            self.s.addstr(y, x, clip(text, size), self.colors[color] | attr)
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
        views, rows = self.views(), self.rows()
        self.index = max(0, min(self.index, len(rows)-1))
        lists_active = self.sidebar or not rows
        self.line(1,2,"●  REMINDERS",1,b)
        self.line(1,17,"◀ Lists" if lists_active else "Tasks ▶",4,b)
        self.line(1,w-20,date.today().strftime("%a  %d %b %Y"),0,dim)
        self.line(2,2,"─"*(w-4),2)
        x = 26 if w >= 80 and h >= 14 else 2
        if x > 2:
            keys = list(views)
            for i,key in enumerate(keys[:3]):
                self.line(4+i,2,(" ◉  "," ◷  ", " ◫  ")[i]+views[key].ljust(16),
                          (1,3,4)[i],(rev if lists_active else b | c.A_UNDERLINE) if key == self.view else b)
            self.line(8,3,"MY LISTS",0,dim)
            start = max(3, keys.index(self.view)-max(0,h-14))
            for i,key in enumerate(keys[start:][:max(0,h-13)]):
                self.line(9+i,2," ●  "+views[key].ljust(16),1+(start+i)%6,
                          (rev if lists_active else b | c.A_UNDERLINE) if key == self.view else 0,20)
            for y in range(3,h-3):
                self.line(y,23,"│",2,dim)
        heading = views[self.view] + ("  / "+self.query if self.query else "")
        self.line(3,x,heading,1,b,w-x-13)
        self.line(3,w-12,("%d / %d" % (self.index+1 if rows else 0,len(rows))),0,dim)
        capacity = h-9
        start = max(0,min(self.index-capacity//2,len(rows)-capacity))
        if not rows:
            self.line(6,x,"Loading…" if self.job else "No reminders here · a to add",3)
        today = str(date.today())
        for y,r in enumerate(rows[start:start+capacity],5):
            attr = rev if not lists_active and y-5+start == self.index else (dim if r["done"] else 0)
            due = r["due"]
            label = ("Today"+due[10:]) if due[:10] == today else due
            self.line(y,x," ✓ " if r["done"] else " ○ ",3 if r["done"] else 1,attr)
            self.line(y,x+3,r["title"].ljust(w-x-22),0,attr,w-x-22)
            self.line(y,w-19,label.rjust(17),5 if due and due[:10]<today else 4,attr)
        self.line(h-4,2,"─"*(w-4),2)
        if lists_active:
            self.line(h-3,2,"↑ ↓ lists   → tasks",4,b,w-24)
        elif rows:
            r = rows[self.index]
            self.line(h-3,2,views.get(r["list"],"")+"  ·  "+r["title"],6,b,w-24)
        self.line(h-3,w-21,"Including done" if self.completed else "Open only",3)
        self.line(h-2,2,self.error or ("Syncing…" if self.job else self.status),5 if self.error else 1)
        hints = "? help  a add  Space done  ← lists  q quit" if not lists_active else "? help  a add  ↑ ↓ move  → tasks  q quit"
        if not lists_active and w >= 74: hints += "  e edit  c done  / find"
        if w >= 85: hints += "  r refresh"
        self.line(h-1,2,hints,0,b)
        if self.help:
            self.s.erase()
            for i,t in enumerate(["REMINDERS   /   Keys","↑ ↓  j k      Move in focused pane",
                "← lists  → tasks    Tab cycles lists","Space         Complete or reopen",
                "a  e  d       Add, edit, delete","c             Show/hide completed",
                "/  Esc        Search, clear search","r  q          Refresh, quit",
                "Today includes overdue items.","Add in a smart view uses the default list.",
                "Any key returns"]):
                self.line(i+1,2,t,1 if i==0 else 0)

    def ask(self, label, value=""):
        pos = len(value)
        while True:
            self.draw()
            if self.h < 12 or self.w < 48: return None
            for y in range(self.h-3,self.h):
                self.s.move(y,0)
                self.s.clrtoeol()
            self.line(self.h-3,2,label,1,c.A_BOLD)
            left = value[:pos][::-1]
            prefix = clip(left,max(0,self.w-7))[::-1]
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
        if lid in ("all","today","scheduled"):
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
        while True:
            self.tick()
            self.draw()
            try:
                k = self.read_key()
            except c.error:
                continue
            if self.help:
                self.help = False
                continue
            if k == "q": return
            if self.w < 48 or self.h < 12: continue
            rows = self.rows()
            row = rows[self.index] if rows else None
            if self.navigate(k, len(rows)):
                continue
            elif k == "?": self.help = True
            elif k == "\x1b": self.query,self.index = "",0
            elif k == "/":
                query = self.ask("Find in this view",self.query)
                if query is not None:
                    self.query, self.index, self.sidebar = query, 0, False
            elif self.job: continue
            elif self.error and k == "r" and self.demo: self.error = ""
            elif k == "r": self.refresh()
            elif k == "c":
                self.completed = not self.completed
                self.refresh()
            elif k == "a": self.edit(None)
            elif row and not self.sidebar:
                if k == "e": self.edit(row)
                elif k == " ": self.save("edit",row,done=not row["done"])
                elif k == "d" and self.ask("Type yes to delete · "+row["title"])=="yes":
                    self.save("delete",row)
