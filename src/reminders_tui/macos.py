"""Access Apple Reminders through the public EventKit API."""

from concurrent.futures import Future, TimeoutError
from datetime import datetime
from threading import Event

import EventKit as EK
import Foundation as NS
import objc
from AppKit import NSColorSpace

from .model import PRIORITIES, Reminder, ReminderList, Snapshot, priority_name, schedule_error
from .service import check_current

REMINDER = EK.EKEntityTypeReminder


def components(value, original=None):
    if not value:
        return None
    date = datetime.fromisoformat(value)
    parts = NS.NSDateComponents.alloc().init()
    parts.setCalendar_(NS.NSCalendar.calendarWithIdentifier_(NS.NSCalendarIdentifierGregorian))
    parts.setYear_(date.year)
    parts.setMonth_(date.month)
    parts.setDay_(date.day)
    if original is not None and original.timeZone() is not None:
        parts.setTimeZone_(original.timeZone())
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


OFFSETS = {"at": 0, "15m": -900, "1h": -3600, "1d": -86400}
FREQUENCIES = {
    "daily": EK.EKRecurrenceFrequencyDaily,
    "weekly": EK.EKRecurrenceFrequencyWeekly,
    "monthly": EK.EKRecurrenceFrequencyMonthly,
}


def start_follows_due(item):
    start = item.startDateComponents()
    if start is None:
        return True
    due = item.dueDateComponents()
    return (
        due is not None
        and format_due(start) == format_due(due)
        and start.timeZone() == due.timeZone()
    )


def alert_name(item):
    alarms = item.alarms() or []
    if not alarms:
        return "none"
    alarm = alarms[0]
    if len(alarms) > 1 or alarm.absoluteDate() or alarm.proximity() or alarm.structuredLocation():
        return "custom"
    # Relative alarms use the start, which may be independent of the due date.
    if not start_follows_due(item):
        return "custom"
    return next((k for k, v in OFFSETS.items() if v == alarm.relativeOffset()), "custom")


def repeat_name(item):
    rules = item.recurrenceRules() or []
    if not rules:
        return "none"
    rule = rules[0]
    if (
        len(rules) > 1
        or rule.interval() != 1
        or rule.recurrenceEnd()
        or rule.daysOfTheWeek()
        or rule.daysOfTheMonth()
        or rule.monthsOfTheYear()
        or rule.daysOfTheYear()
        or rule.weeksOfTheYear()
        or rule.setPositions()
    ):
        return "custom"
    return next((k for k, v in FREQUENCIES.items() if v == rule.frequency()), "custom")


def update_schedule(item, fields):
    if not {"due", "alert", "repeat"}.intersection(fields):
        return
    original = item.dueDateComponents()
    old_due = format_due(original)
    linked = start_follows_due(item)
    current = dict(due=old_due, alert=alert_name(item), repeat=repeat_name(item))
    for field in ("alert", "repeat"):
        if field in fields and current[field] == "custom":
            raise ValueError(f"Edit custom {field} settings in Reminders")
    error = schedule_error(current, fields)
    if error:
        raise ValueError(error)
    if fields.get("alert", "none") != "none" and not linked:
        raise ValueError("This reminder has a separate start date. Edit alerts in Reminders.")
    if "due" in fields:
        due = components(fields["due"], original)
        if linked:
            item.setStartDateComponents_(due)
        item.setDueDateComponents_(due)
    if "alert" in fields:
        key = fields["alert"]
        if key != "none" and not item.startDateComponents():
            item.setStartDateComponents_(item.dueDateComponents())
        item.setAlarms_(
            [] if key == "none" else [EK.EKAlarm.alarmWithRelativeOffset_(OFFSETS[key])]
        )
    if "repeat" in fields:
        key = fields["repeat"]
        rules = []
        if key != "none":
            rules.append(
                EK.EKRecurrenceRule.alloc().initRecurrenceWithFrequency_interval_end_(
                    FREQUENCIES[key], 1, None
                )
            )
        item.setRecurrenceRules_(rules)


def as_row(item):
    due = item.dueDateComponents()
    zone = due.timeZone() if due else None
    modified = item.lastModifiedDate()
    return Reminder(
        id=str(item.calendarItemIdentifier()),
        timezone=str(zone.name()) if zone else "",
        revision=str(modified.timeIntervalSince1970()) if modified else "",
        list=str(item.calendar().calendarIdentifier()),
        alert=alert_name(item),
        repeat=repeat_name(item),
        priority=priority_name(item.priority()),
        notes=str(item.notes() or ""),
        title=str(item.title() or ""),
        done=bool(item.isCompleted()),
        due=format_due(due),
    )


class Reminders:
    def __init__(self):
        self.store = EK.EKEventStore.alloc().init()
        self.changed = Event()
        self.center = NS.NSNotificationCenter.defaultCenter()
        self.observer = self.center.addObserverForName_object_queue_usingBlock_(
            EK.EKEventStoreChangedNotification,
            self.store,
            None,
            lambda notification: self.changed.set(),
        )

    def close(self):
        self.center.removeObserver_(self.observer)

    def poll(self):
        # EventKit posts on the main run loop, which curses doesn't drive.
        with objc.autorelease_pool():
            NS.NSRunLoop.currentRunLoop().runUntilDate_(
                NS.NSDate.dateWithTimeIntervalSinceNow_(0.001)
            )
        if self.changed.is_set():
            self.changed.clear()
            return True
        return False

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
                raise RuntimeError("Access request timed out.") from None
        raise PermissionError("Allow access in Privacy & Security → Reminders")

    def catalog(self) -> Snapshot:
        with objc.autorelease_pool():
            self.authorize()
            calendars = self.store.calendarsForEntityType_(REMINDER)
            lists = [
                ReminderList(
                    id=str(cal.calendarIdentifier()), name=str(cal.title()), color=list_color(cal)
                )
                for cal in calendars
            ]
            default = self.store.defaultCalendarForNewReminders()
            return Snapshot(
                lists=lists,
                items=[],
                defaultList=str(default.calendarIdentifier()) if default else None,
            )

    def get(self, identifier):
        with objc.autorelease_pool():
            self.authorize()
            self.store.reset()
            item = self.store.calendarItemWithIdentifier_(identifier)
            return as_row(item) if isinstance(item, EK.EKReminder) else None

    def read(self, completed=True, list_id=None) -> Snapshot:
        with objc.autorelease_pool():
            data = self.catalog()
            calendars = None
            if list_id is not None:
                calendar = self.store.calendarWithIdentifier_(list_id)
                if calendar is None:
                    raise ValueError("List no longer available")
                calendars = [calendar]
            if completed:
                predicate = self.store.predicateForRemindersInCalendars_(calendars)
            else:
                predicate = (
                    self.store.predicateForIncompleteRemindersWithDueDateStarting_ending_calendars_(
                        None, None, calendars
                    )
                )
            result = Future()
            token = self.store.fetchRemindersMatchingPredicate_completion_(
                predicate, result.set_result
            )
            try:
                items = result.result(timeout=30)
            except TimeoutError:
                self.store.cancelFetchRequest_(token)
                raise RuntimeError("Reminders timed out.") from None
            if items is None:
                raise RuntimeError("Could not load reminders.")
            data["items"] = [as_row(item) for item in items]
            return data

    def save(self, action, expected, fields):
        with objc.autorelease_pool():
            self.authorize()
            # Discard cached objects before comparing the editor's snapshot.
            self.store.reset()
            list_id = expected["list"] if expected else fields["list"]
            calendar = self.store.calendarWithIdentifier_(list_id)
            if not calendar or not calendar.allowsContentModifications():
                raise RuntimeError("List unavailable or read-only")
            if expected is None:
                item = EK.EKReminder.reminderWithEventStore_(self.store)
                item.setCalendar_(calendar)
            else:
                item = self.store.calendarItemWithIdentifier_(expected["id"])
                check_current(expected, as_row(item) if isinstance(item, EK.EKReminder) else None)
            if action == "delete":
                ok, error = self.store.removeReminder_commit_error_(item, True, None)
            elif action in ("add", "edit"):
                update_schedule(item, fields)
                if "title" in fields:
                    item.setTitle_(fields["title"])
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
