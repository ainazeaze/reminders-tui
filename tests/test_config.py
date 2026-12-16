import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from reminders_tui.config import Preferences, load, parse
from reminders_tui.ui import App

from .test_layout import Screen


class ConfigTests(unittest.TestCase):
    def test_default_path_and_missing_file(self):
        with (
            tempfile.TemporaryDirectory() as home,
            patch.object(Path, "home", return_value=Path(home)),
        ):
            path = Path(home) / ".config/reminders/config.toml"
            self.assertEqual(load(), Preferences())
            self.assertFalse(path.exists())
            with self.assertRaisesRegex(ValueError, "not found"):
                load(str(path))
            path.parent.mkdir(parents=True)
            path.write_text('start_view = "today"\nshow_completed = true\n')
            with patch("curses.has_colors", return_value=False), patch("curses.curs_set"):
                app = App(Screen(80, 24), None, None, load())
                app.draw()
            self.assertEqual(app.view, "today")
            self.assertTrue(any(row["done"] for row in app.displayed))
            path.write_text("bad = [")
            with self.assertRaisesRegex(ValueError, "config.toml"):
                load()

    def test_invalid_preferences(self):
        for data in ({"start_view": "unknown"}, {"show_completed": "false"}, {"typo": 0}):
            with self.subTest(data=data), self.assertRaises(ValueError):
                parse(data)
