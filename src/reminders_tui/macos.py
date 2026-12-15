"""Access Apple Reminders through the public EventKit API."""
from concurrent.futures import Future, TimeoutError
from datetime import datetime
from threading import Event

from AppKit import NSColorSpace
import EventKit as EK
import Foundation as NS
import objc

from .model import PRIORITIES, priority_name

REMINDER = EK.EKEntityTypeReminder


def components(value):
    if not value:
        return None
    date = datetime.fromisoformat(value)
    parts = NS.NSDateComponents.alloc().init()
    parts.setCalendar_(NS.NSCalendar.calendarWithIdentifier_(NS.NSCalendarIdentifierGregorian))
    parts.setYear_(date.year)
    parts.setMonth_(date.month)
    parts.setDay_(date.day)
    if " " in value:
        parts.setHour_(date.hour)
        parts.setMinute_(date.minute)
        parts.setSecond_(0)
    return parts


def format_due(parts):
    if parts is None:
        return ""
    day = f"{parts.year():04}-{parts.month():02}-{parts.day():02}"
    if parts.hour() == NS.NSDateComponentUndefined:
        return day
    minute = parts.minute()
    if minute == NS.NSDateComponentUndefined:
        minute = 0
    return f"{day} {parts.hour():02}:{minute:02}"


def list_color(calendar):
    color = calendar.color()
    rgb = color.colorUsingColorSpace_(NSColorSpace.sRGBColorSpace()) if color else None
    if not rgb:
        return ""
    channels = rgb.redComponent(), rgb.greenComponent(), rgb.blueComponent()
    return "".join(f"{round(channel * 255):02x}" for channel in channels)


def as_row(item):
    return dict(id=str(item.calendarItemIdentifier()),
                list=str(item.calendar().calendarIdentifier()),
                priority=priority_name(item.priority()),
                notes=str(item.notes() or ""),
                title=str(item.title() or ""), done=bool(item.isCompleted()),
                due=format_due(item.dueDateComponents()))


class Reminders:
    def __init__(self):
        self.store = EK.EKEventStore.alloc().init()
        self.changed = Event()
        self.center = NS.NSNotificationCenter.defaultCenter()
        self.observer = self.center.addObserverForName_object_queue_usingBlock_(
            EK.EKEventStoreChangedNotification, self.store, None,
            lambda notification: self.changed.set())

    def close(self):
        self.center.removeObserver_(self.observer)

    def poll(self):
        # EventKit posts on the main run loop, which curses doesn't drive.
        with objc.autorelease_pool():
            NS.NSRunLoop.currentRunLoop().runUntilDate_(NS.NSDate.dateWithTimeIntervalSinceNow_(0.001))
        return self.changed.is_set()

    def authorize(self):
        status = EK.EKEventStore.authorizationStatusForEntityType_(REMINDER)
        if status == EK.EKAuthorizationStatusAuthorized:
            return
        if status == EK.EKAuthorizationStatusNotDetermined:
            access = Future()

            def callback(granted, error):
                access.set_result(granted)

            if hasattr(self.store, "requestFullAccessToRemindersWithCompletion_"):
                self.store.requestFullAccessToRemindersWithCompletion_(callback)
            else:
                self.store.requestAccessToEntityType_completion_(REMINDER, callback)
            try:
                if access.result(timeout=60):
                    return
            except TimeoutError:
                raise RuntimeError("Access request timed out. Press r to retry.") from None
        raise PermissionError("Allow access in Privacy & Security → Reminders, then press r")

    def read(self):
        with objc.autorelease_pool():
            self.authorize()
            calendars = self.store.calendarsForEntityType_(REMINDER)
            lists = [dict(id=str(cal.calendarIdentifier()), name=str(cal.title()),
                          color=list_color(cal))
                     for cal in calendars]
            default = self.store.defaultCalendarForNewReminders()
            # One snapshot keeps progress and the Completed view in sync.
            predicate = self.store.predicateForRemindersInCalendars_(None)
            result = Future()
            token = self.store.fetchRemindersMatchingPredicate_completion_(predicate, result.set_result)
            try:
                items = result.result(timeout=30)
            except TimeoutError:
                self.store.cancelFetchRequest_(token)
                raise RuntimeError("Reminders timed out. Press r to retry.") from None
            if items is None:
                raise RuntimeError("Could not load reminders. Press r to retry.")
            return dict(lists=lists, items=[as_row(item) for item in items],
                        defaultList=str(default.calendarIdentifier()) if default else None)

    def save(self, action, list, id=None, **fields):
        with objc.autorelease_pool():
            calendar = self.store.calendarWithIdentifier_(list)
            if not calendar or not calendar.allowsContentModifications():
                raise RuntimeError("List unavailable or read-only")
            if action == "add":
                item = EK.EKReminder.reminderWithEventStore_(self.store)
                item.setCalendar_(calendar)
            else:
                item = self.store.calendarItemWithIdentifier_(id)
                if not isinstance(item, EK.EKReminder) or item.calendar().calendarIdentifier() != list:
                    raise RuntimeError("Reminder moved or deleted. Press r to refresh.")
            if action == "delete":
                ok, error = self.store.removeReminder_commit_error_(item, True, None)
            elif action in ("add", "edit"):
                if "title" in fields:
                    item.setTitle_(fields["title"])
                if "due" in fields:
                    due = components(fields["due"])
                    start = format_due(item.startDateComponents())
                    # Relative alarms use the start, which doesn't follow edits to due.
                    if not start or start == format_due(item.dueDateComponents()):
                        item.setStartDateComponents_(due)
                    item.setDueDateComponents_(due)
                if "notes" in fields:
                    item.setNotes_(fields["notes"] or None)
                if "priority" in fields:
                    item.setPriority_(PRIORITIES[fields["priority"]])
                if "done" in fields:
                    item.setCompleted_(fields["done"])
                ok, error = self.store.saveReminder_commit_error_(item, True, None)
            else:
                raise ValueError(action)
            if not ok:
                self.store.reset()
                raise RuntimeError(str(error.localizedDescription()) if error else "Write failed")
            return str(item.calendarItemIdentifier()) if action != "delete" else None
