import curses
import unittest
from datetime import date, timedelta

from reminders_tui.dates import parse_due, relative_date
from reminders_tui.demo import DemoBackend, sample
from reminders_tui.model import visible
from reminders_tui.ui import App


class ReminderTests(unittest.TestCase):
    def test_dates(self):
        parse = parse_due
        self.assertEqual(parse(""), "")
        self.assertEqual(parse("today"), str(date.today()))
        self.assertEqual(parse("Tomorrow 8:30"), f"{date.today() + timedelta(days=1)} 08:30")
        self.assertEqual(parse("2030-01-03"), "2030-01-03")
        for value in ("2026-02-29", "today 25:00", "yesterday"):
            with self.assertRaises(ValueError):
                parse(value)

    def test_views(self):
        data = sample()

        def ids(view, query="", completed=False):
            return [r["id"] for r in visible(data, view, query, completed)]

        self.assertEqual(ids("today"), ["0", "2", "1"])
        self.assertEqual(ids("scheduled"), ["0", "2", "1", "3", "4"])
        self.assertEqual(ids("Studio", "PRINTS"), ["1"])
        self.assertEqual(ids("all")[-1], "5")
        self.assertEqual(ids("all", completed=True)[-1], "6")

    def test_demo_writes(self):
        from reminders_tui.service import ReminderService

        service = ReminderService(DemoBackend())
        row = service.save("add", None, title="Café", list="Personal", due="")
        assert row is not None
        saved = service.complete(row["id"])
        self.assertTrue(saved["done"])
        service.save("delete", saved)
        self.assertIsNone(service.backend.get(saved["id"]))


class NavigationTests(unittest.TestCase):
    def setUp(self):
        from unittest.mock import patch

        from .test_layout import Screen

        with patch("curses.has_colors", return_value=False), patch("curses.curs_set"):
            self.ui = App(Screen(80, 24), None, None)
        self.ui.data = sample()
        self.ui.sidebar = False
        self.ui.view = "all"
        self.ui.index = 0

    def test_vertical_task_selection(self):
        ui = self.ui
        ui.navigate(curses.KEY_DOWN, 2)
        ui.navigate(curses.KEY_DOWN, 2)
        self.assertEqual((ui.view, ui.index), ("all", 1))
        ui.navigate(curses.KEY_UP, 2)
        self.assertEqual(ui.index, 0)

    def test_pane_focus(self):
        ui = self.ui
        ui.navigate(curses.KEY_LEFT, 2)
        self.assertEqual(ui.view, "all")
        ui.navigate(curses.KEY_DOWN, 2)
        self.assertEqual(ui.view, "today")
        ui.navigate(curses.KEY_UP, 2)
        ui.navigate(curses.KEY_RIGHT, 2)
        ui.navigate(curses.KEY_DOWN, 2)
        self.assertEqual((ui.view, ui.index), ("all", 1))

    def test_empty_view(self):
        ui = self.ui
        ui.navigate(curses.KEY_DOWN, 0)
        self.assertTrue(ui.sidebar)
        self.assertEqual(ui.view, "today")


class EventKitTests(unittest.TestCase):
    def test_components(self):
        try:
            from reminders_tui.macos import components, format_due
        except ModuleNotFoundError as exc:
            if exc.name != "EventKit":
                raise
            self.skipTest("PyObjC EventKit bindings unavailable")
        for value in ("", "2032-02-29", "2032-02-29 00:00", "2032-02-29 18:25"):
            with self.subTest(value=value):
                self.assertEqual(format_due(components(value)), value)


class SmartViewTests(unittest.TestCase):
    def test_deadlines_and_progress(self):
        from datetime import datetime

        from reminders_tui.model import daily_progress, filter_rows

        now = datetime(2026, 12, 15, 13, 30)
        data = sample()
        for row, due in zip(
            data["items"],
            [
                "2026-12-13",
                "2026-12-15 13:29",
                "2026-12-15",
                "2026-12-16",
                "2026-12-15 13:31",
                "",
                "2026-12-15",
            ],
        ):
            row["due"] = due
        rows, counts = filter_rows(data, "overdue", "", True, now)
        self.assertEqual([r["id"] for r in rows], ["0", "1"])
        self.assertEqual(counts["completed"], 1)
        self.assertEqual(daily_progress(data, now.date()), (1, 4))
        self.assertEqual(relative_date("2026-12-13", now), "2 days overdue")
        self.assertEqual(relative_date("2026-12-16 00:00", now), "Tomorrow 00:00")
        self.assertEqual(visible(data, "completed", "", False)[0]["id"], "6")


class ScheduleTests(unittest.TestCase):
    def test_native_custom_settings_are_preserved(self):
        from unittest.mock import Mock

        try:
            from reminders_tui.macos import update_schedule
        except ModuleNotFoundError:
            self.skipTest("PyObjC unavailable")
        item = Mock()
        item.dueDateComponents.return_value = None
        item.startDateComponents.return_value = None
        item.alarms.return_value = [Mock(), Mock()]
        item.recurrenceRules.return_value = [Mock(), Mock()]
        for field in ("alert", "repeat"):
            with self.assertRaisesRegex(ValueError, "custom"):
                update_schedule(item, {field: "none"})
        item.setAlarms_.assert_not_called()
        item.setRecurrenceRules_.assert_not_called()

    def test_repeat_requires_date(self):
        from reminders_tui.model import schedule_error

        self.assertTrue(schedule_error({}, {"repeat": "weekly"}))
        self.assertFalse(schedule_error({"due": "2030-03-01"}, {"repeat": "daily"}))
        self.assertTrue(schedule_error({"repeat": "monthly"}, {"due": ""}))


class FuzzySearchTests(unittest.TestCase):
    def test_subsequence_and_order(self):
        self.assertEqual([r["id"] for r in visible(sample(), "all", "CFFBN", False)], ["2"])
        self.assertEqual(visible(sample(), "all", "bbzz", False), [])
        data = sample()
        data["items"][3]["title"] = "Prt"
        rows = visible(data, "all", "prt", False)
        self.assertEqual(rows[0]["id"], "3")
        self.assertIn("1", [r["id"] for r in rows])

    def test_best_subsequence(self):
        from reminders_tui.model import match_rank

        self.assertLess(match_rank("a-----a-b", "ab"), match_rank("a--b", "ab"))
        self.assertIsNone(match_rank("a", "aa"))
