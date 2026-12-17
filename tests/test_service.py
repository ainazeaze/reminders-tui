import unittest
from concurrent.futures import TimeoutError
from unittest.mock import Mock, patch

from reminders_tui.demo import DemoBackend
from reminders_tui.service import ConflictError, ReminderService

try:
    from reminders_tui import macos
except ModuleNotFoundError:
    macos = None


class ServiceTests(unittest.TestCase):
    def setUp(self):
        self.backend = DemoBackend()
        self.service = ReminderService(self.backend)

    def test_external_change_blocks_edit_and_delete(self):
        row = self.backend.read()["items"][0]
        self.service.save("edit", row, notes="Edited on phone")
        for action in ("edit", "delete"):
            with self.assertRaises(ConflictError):
                self.service.save(action, row, notes="Local edit")
        self.assertEqual(self.backend.read()["items"][0]["notes"], "Edited on phone")

    def test_missing_after_commit(self):
        with patch.object(self.backend, "get", return_value=None):
            with self.assertRaisesRegex(RuntimeError, "could not be verified"):
                self.service.save("add", None, title="Example", list="Personal")

    def test_custom_alert_explanation(self):
        row = self.backend.read()["items"][0]
        row["alert"] = "custom"
        with self.assertRaisesRegex(ValueError, "Apple Reminders"):
            self.service.save("edit", row, due="2030-04-04")


@unittest.skipIf(macos is None, "macOS only")
class NativeTests(unittest.TestCase):
    def setUp(self):
        assert macos is not None
        self.backend = macos.Reminders()
        self.addCleanup(self.backend.close)
        self.backend.store = Mock()

    def test_denied(self):
        assert macos is not None
        with patch.object(macos.EK, "EKEventStore") as store:
            store.authorizationStatusForEntityType_.return_value = 2
            with self.assertRaises(PermissionError) as error:
                self.backend.authorize()
            self.assertNotIn("press", str(error.exception).lower())

    def test_timeout_cancels_fetch(self):
        with (
            patch.object(self.backend, "catalog", return_value={}),
            patch.object(macos, "Future") as future,
        ):
            future.return_value.result.side_effect = TimeoutError()
            with self.assertRaisesRegex(RuntimeError, "timed out") as error:
                self.backend.read()
            self.assertNotIn("press", str(error.exception).lower())
            self.backend.store.cancelFetchRequest_.assert_called_once()

    def test_preserve_timezone(self):
        assert macos is not None
        import Foundation as ns

        original = macos.components("2030-01-01 09:00")
        original.setTimeZone_(ns.NSTimeZone.timeZoneWithName_("America/New_York"))
        new = macos.components("2030-07-01 09:00", original)
        self.assertEqual(new.timeZone().name(), "America/New_York")
        self.assertEqual(new.hour(), 9)

    def test_separate_start_protects_relative_alert_on_postpone(self):
        assert macos is not None
        item = Mock()
        item.startDateComponents.return_value = macos.components("2030-01-01 09:00")
        item.dueDateComponents.return_value = macos.components("2030-01-01 10:00")
        item.alarms.return_value = [macos.EK.EKAlarm.alarmWithRelativeOffset_(0)]
        item.recurrenceRules.return_value = []
        self.assertEqual(macos.alert_name(item), "custom")
        with self.assertRaisesRegex(ValueError, "custom schedules"):
            macos.update_schedule(item, {"due": "2030-01-02 10:00"})
        item.setStartDateComponents_.assert_not_called()
        item.setDueDateComponents_.assert_not_called()
        item.setAlarms_.assert_not_called()

    def test_linked_start_moves_with_due_and_keeps_relative_alert(self):
        assert macos is not None
        item = Mock()
        item.startDateComponents.return_value = macos.components("2030-01-01 10:00")
        item.dueDateComponents.return_value = macos.components("2030-01-01 10:00")
        item.alarms.return_value = [macos.EK.EKAlarm.alarmWithRelativeOffset_(-900)]
        item.recurrenceRules.return_value = []
        self.assertEqual(macos.alert_name(item), "15m")
        macos.update_schedule(item, {"due": "2030-01-02 10:00"})
        new_due = item.setDueDateComponents_.call_args.args[0]
        self.assertEqual(macos.format_due(new_due), "2030-01-02 10:00")
        item.setStartDateComponents_.assert_called_once_with(new_due)
        item.setAlarms_.assert_not_called()

    def test_calendar_day_and_timezone(self):
        from datetime import datetime, timezone

        from reminders_tui.dates import local_due

        row = {"due": "2030-07-01 09:00", "timezone": "America/New_York"}
        expected = datetime(2030, 7, 1, 13, tzinfo=timezone.utc).astimezone()
        self.assertEqual(local_due(row), expected.strftime("%Y-%m-%d %H:%M"))
        row["due"] = "2030-07-01"
        self.assertEqual(local_due(row), row["due"])
