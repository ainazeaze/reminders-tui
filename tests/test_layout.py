import curses
import unittest
from unittest.mock import patch

from reminders_tui.layout import wrap
from reminders_tui.theme import palette_index
from reminders_tui.ui import App


class Screen:
    def __init__(self, width, height):
        self.size = height, width

    def getmaxyx(self):
        return self.size

    def erase(self):
        height, width = self.size
        self.grid = [[" "] * width for _ in range(height)]

    def addstr(self, y, x, text, attr):
        for i, ch in enumerate(text):
            self.grid[y][x + i] = ch

    def text(self):
        return "\n".join("".join(row) for row in self.grid)

    def keypad(self, enabled):
        pass

    def timeout(self, ms):
        pass


class LayoutTests(unittest.TestCase):
    def render(self, width, height, sidebar=False, expanded=False):
        screen = Screen(width, height)
        with patch("curses.has_colors", return_value=False), patch("curses.curs_set"):
            app = App(screen, None, None)
            app.sidebar = sidebar
            app.expanded = expanded
            app.draw()
        return screen.text()

    def test_details_and_counts(self):
        text = self.render(94, 25)
        for label in ("1/6", "Today  1/3", "Details", "architecture books", "i details"):
            self.assertIn(label, text)
        self.assertIn("↑↓ lists", self.render(80, 24, sidebar=True))

    def test_details_follow_task_focus(self):
        screen = Screen(94, 25)
        with patch("curses.has_colors", return_value=False), patch("curses.curs_set"):
            app = App(screen, None, None)
            with patch.object(app, "read_key", side_effect=["j", curses.KEY_LEFT, "i", "q"]):
                app.run()
            self.assertFalse(app.expanded)
            self.assertNotIn("details", screen.text().lower())
            self.assertIn("↑↓ lists", screen.text())
            with patch.object(app, "read_key", side_effect=[curses.KEY_RIGHT, "q"]):
                app.run()
            self.assertIn("Details", screen.text())
            self.assertEqual(app.index, 1)
            with patch.object(app, "read_key", side_effect=["i", "q"]):
                app.run()
            self.assertTrue(app.expanded)

    def test_minimum_size(self):
        self.assertIn("Return library books", self.render(48, 12))
        self.assertIn("Completed", self.render(48, 12, sidebar=True))
        self.assertIn("central branch", self.render(48, 12, expanded=True))
        self.assertIn("Resize", self.render(47, 11))

    def test_wide_notes(self):
        self.assertEqual(list(wrap("東京駅\nA", 4)), ["東京", "駅", "A"])

    def test_palette(self):
        self.assertEqual(palette_index("ff0000", 256), 196)
        self.assertEqual(palette_index("00ff00", 8), 2)


class EditorTests(unittest.TestCase):
    def setUp(self):
        with patch("curses.has_colors", return_value=False), patch("curses.curs_set"):
            self.app = App(Screen(80, 24), None, None)

    def play(self, *keys):
        with (
            patch("curses.has_colors", return_value=False),
            patch.object(self.app, "read_key", side_effect=[*keys, "q"]),
        ):
            self.app.run()

    def test_priority_and_clear(self):
        self.play("p", "k", "\n")
        self.assertEqual(self.app.displayed[0]["priority"], "high")
        self.play("p", "j", "\n")
        self.assertEqual(self.app.displayed[0]["priority"], "none")

    def test_notes(self):
        self.play("n", "\x15", "A", "\n", "B", "\x07")
        self.play("n", "X", "\x1b")
        self.assertEqual(self.app.displayed[0]["notes"], "A\nB")
        self.play("n", curses.KEY_HOME, "\x7f", "\x07")
        self.assertEqual(self.app.displayed[0]["notes"], "AB")

    def test_postpone_keeps_selection(self):
        from reminders_tui.dates import postponed

        self.play("j", "j")
        before = self.app.displayed[2].copy()
        self.play("s", "j", "\n")
        after = self.app.displayed[self.app.index]
        self.assertEqual(after["id"], before["id"])
        self.assertEqual(after["due"], postponed(before["due"], 7))
        self.assertEqual(postponed("2028-02-28 00:00", 1), "2028-02-29 00:00")
        self.assertEqual(postponed("2026-12-31", 1), "2027-01-01")

    def test_schedule(self):
        self.play("b", "j", "\n")
        self.assertIn("due time", self.app.error)
        self.play("j", "j", "b", "j", "j", "\n", "t", "j", "j", "\n")
        row = self.app.displayed[2]
        self.assertEqual((row["alert"], row["repeat"]), ("15m", "weekly"))
        self.app.save("edit", row, due="")
        self.assertTrue(row["due"])
        self.play("b", "k", "k", "\n", "t", "k", "k", "\n")
        row = self.app.displayed[2]
        self.assertEqual((row["alert"], row["repeat"]), ("none", "none"))

    def test_postpone_overflow(self):
        from reminders_tui.dates import postponed

        with self.assertRaises(ValueError):
            postponed("9999-12-29", 7)

    def test_resize_preserves_notes(self):
        from reminders_tui.editors import notes

        with (
            patch.object(
                self.app.s, "getmaxyx", side_effect=[(24, 80), (24, 80), (8, 40), (8, 40), (24, 80)]
            ),
            patch.object(self.app, "read_key", side_effect=["X", curses.KEY_RESIZE, "\x07"]),
        ):
            self.assertEqual(notes(self.app, "draft"), "draftX")


class SyncTests(unittest.TestCase):
    def setUp(self):
        from concurrent.futures import Future
        from unittest.mock import Mock

        from reminders_tui.demo import DemoBackend

        self.future = Future()
        self.pool = Mock()
        self.pool.submit.return_value = self.future
        with patch("curses.has_colors", return_value=False), patch("curses.curs_set"):
            self.app = App(Screen(80, 24), DemoBackend(), self.pool)
        self.app.apply_snapshot(self.app.backend.read())

    def test_write_runs_in_worker_and_blocks_duplicate(self):
        row = self.app.displayed[0]
        self.app.save("edit", row, done=True)
        self.app.save("edit", row, done=True)
        self.pool.submit.assert_called_once()
        self.assertTrue(self.app.saving)
        self.assertFalse(row["done"])
        self.future.set_result(self.pool.submit.call_args.args[0]())
        self.app.tick()
        self.assertFalse(self.app.saving)
        self.assertNotIn(row["id"], [r["id"] for r in self.app.displayed])

    def test_read_failure_retains_snapshot(self):
        previous = self.app.data
        self.app.refresh()
        self.future.set_exception(PermissionError("Denied"))
        self.app.tick()
        self.assertIs(previous, self.app.data)
        self.assertEqual(self.app.error, "Denied")

    def test_failed_sync_prioritizes_configured_refresh_even_in_compact_view(self):
        from reminders_tui.keys import KeyMap

        app = self.app
        app.keys = KeyMap.from_config({"refresh": "R", "toggle": "r"})
        app.s.size = (12, 48)
        app.refresh()
        self.future.set_exception(RuntimeError("Reminders timed out."))
        app.tick()
        for app.expanded in (False, True):
            app.draw()
            self.assertTrue(app.s.text().splitlines()[-1].strip().startswith("R refresh"))
        self.pool.reset_mock()
        app.dispatch(app.keys.action("R"))
        self.pool.submit.assert_called_once_with(app.backend.read)
        self.assertFalse(app.displayed[0]["done"])

    def test_programming_errors_are_not_hidden(self):
        self.app.refresh()
        self.future.set_exception(TypeError("Bug"))
        with self.assertRaises(TypeError):
            self.app.tick()

    def test_navigation_reuses_results(self):
        with patch("reminders_tui.ui.filter_rows") as filtering:
            self.app.navigate(curses.KEY_DOWN, len(self.app.displayed))
            self.app.prepare_view()
            filtering.assert_not_called()

    def test_render_does_not_change_focus_or_selection(self):
        from reminders_tui import layout

        self.app.draw()
        before = vars(self.app).copy()
        layout.draw(self.app)
        self.assertEqual(before, vars(self.app))

    def test_write_conflict_survives_automatic_refresh(self):
        from reminders_tui.service import ConflictError

        self.app.save("edit", self.app.displayed[0], done=True)
        self.future.set_exception(ConflictError("Changed elsewhere"))
        self.app.tick()
        self.app.apply_snapshot(self.app.backend.read())
        self.assertEqual(self.app.write_error, "Changed elsewhere")
