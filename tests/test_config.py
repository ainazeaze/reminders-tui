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


class PaletteTests(unittest.TestCase):
    def test_theme_validation(self):
        self.assertEqual(parse({"theme": "gruvbox"}).theme, "gruvbox")
        with self.assertRaisesRegex(ValueError, "theme"):
            parse({"theme": "typo"})

    def test_palettes(self):
        from unittest.mock import Mock

        from reminders_tui import theme

        for size in (8, 256):
            palettes = set()
            for name in theme.THEMES:
                with (
                    patch("curses.has_colors", return_value=True),
                    patch("curses.COLORS", size, create=True),
                    patch("curses.use_default_colors"),
                    patch("curses.init_pair") as init,
                    patch("curses.color_pair", side_effect=lambda n: n),
                ):
                    screen = Mock()
                    _, background = theme.initialize(screen, name)
                    colors = tuple(call.args[1] for call in init.call_args_list)
                    self.assertTrue(
                        all(0 <= color < size and color != background for color in colors)
                    )
                    self.assertEqual(screen.bkgd.called, size == 256)
                    palettes.add(colors)
            self.assertEqual(len(palettes), 4)
