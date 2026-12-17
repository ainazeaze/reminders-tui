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

    def test_example_config_and_paged_help(self):
        prefs = load(str(Path(__file__).resolve().parents[1] / "config.example.toml"))
        self.assertEqual(prefs.keys.action("v"), "details")
        self.assertEqual(prefs.theme, "catppuccin")
        screen = Screen(48, 12)
        with patch("curses.has_colors", return_value=False), patch("curses.curs_set"):
            app = App(screen, None, None, prefs)
            app.dispatch("help")
            app.draw()
            self.assertGreater(app.help_pages, 1)
            pages = []
            for page in range(app.help_pages):
                app.help_page = page
                app.draw()
                pages.append(screen.text())
            self.assertIn("/, f find", "".join(pages))
            self.assertIn("dd delete", "".join(pages))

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


class BindingTests(unittest.TestCase):
    def test_conflicts_and_invalid_keys(self):
        for invalid in [
            {"add": "q"},
            {"quit": "k"},
            {"edit": "Enter"},
            {"invalid": "x"},
            {"quit": []},
            {"quit": 42},
            {"edit": "Ctrl-Unknown"},
            "bad",
        ]:
            with self.subTest(keys=invalid), self.assertRaises(ValueError):
                parse({"keys": invalid})

    def test_overrides_are_local(self):
        prefs = parse({"keys": {"add": "e", "edit": "a", "down": ["Down", "J"]}})
        self.assertEqual(prefs.keys.action("a"), "edit")
        self.assertEqual(prefs.keys.action("J"), "down")
        self.assertIsNone(prefs.keys.action("j"))
        self.assertEqual(Preferences().keys.action("a"), "add")

    def test_long_alias_lists_keep_labels_and_shortcuts_across_help_pages(self):
        from reminders_tui.layout import cell_width

        aliases = ["東" + ch for ch in "abcdefghijklmnop"]
        keys = parse({"keys": {"details": aliases}}).keys
        lines = keys.help_lines(43)
        self.assertTrue(all(cell_width(line) <= 43 for line in lines))
        groups = [line for line in lines if "東" in line]
        self.assertGreater(len(groups), 1)
        for line in groups:
            self.assertIn("details", line)
        for key in aliases:
            self.assertEqual("".join(groups).count(key), 1)

    def test_compact_footer_fits_wide_shortcuts(self):
        prefs = parse({"keys": {"help": "帮助", "quit": "退出", "lists": "列表"}})
        screen = Screen(48, 12)
        with patch("curses.has_colors", return_value=False), patch("curses.curs_set"):
            app = App(screen, None, None, prefs)
            app.draw()
        footer = screen.text().splitlines()[-1]
        self.assertIn("列表 lists", footer)
        self.assertIn("帮助 help  退出 quit", footer)

    def test_custom_keys_and_hints(self):
        prefs = parse({"keys": {"details": "v", "quit": "Q", "help": "H"}})
        screen = Screen(100, 24)
        with patch("curses.has_colors", return_value=False), patch("curses.curs_set"):
            app = App(screen, None, None, prefs)
            app.draw()
            self.assertIn("v details", screen.text())
            self.assertIn("H help  Q quit", screen.text())
            self.assertIn("v expand", screen.text())
            with patch.object(app, "read_key", side_effect=["i", "v", "Q"]):
                app.run()
            self.assertTrue(app.expanded)
            app.help = True
            app.draw()
            self.assertIn("v details", screen.text())
            self.assertNotIn("i details", screen.text())


class VimTests(unittest.TestCase):
    def setUp(self):
        with patch("curses.has_colors", return_value=False), patch("curses.curs_set"):
            self.app = App(Screen(88, 24), None, None)

    def play(self, *keys):
        with patch.object(self.app, "read_key", side_effect=[*keys, "q"]):
            self.app.run()

    def test_panes_and_jumps(self):
        self.play("G")
        self.assertEqual(self.app.index, len(self.app.displayed) - 1)
        self.play("g", "g")
        self.assertEqual(self.app.index, 0)
        self.play("h", "G")
        self.assertTrue(self.app.sidebar)
        self.assertEqual(self.app.view, "Groceries")
        self.play("g", "g", "l", "j")
        self.assertFalse(self.app.sidebar)
        self.assertEqual((self.app.view, self.app.index), ("all", 1))

    def test_delete_is_confirmed_and_only_in_tasks(self):
        with patch.object(self.app, "ask", side_effect=[None, "yes"]) as ask:
            self.play("h", "d", "d", "l", "d", "\x1b")
            ask.assert_not_called()
            self.play("d", "d")
            self.assertEqual(len(self.app.displayed), 6)
            self.play("d", "d")
            self.assertEqual(len(self.app.displayed), 5)
            self.assertEqual(ask.call_count, 2)

    def test_sequence_timeout_and_mismatch(self):
        with patch("reminders_tui.ui.time.monotonic", side_effect=[0, 2, 2.1, 3, 3.1]):
            self.assertIsNone(self.app.command_key("d"))
            self.assertIsNone(self.app.command_key("d"))
            self.assertEqual(self.app.command_key("j"), "j")
            self.assertIsNone(self.app.command_key("g"))
            self.assertEqual(self.app.command_key("g"), "gg")

    def test_sync_replacing_selection_cancels_both_keys(self):
        app = self.app
        app.keys = parse({"keys": {"toggle": ["xx", "xy"], "delete": "y"}}).keys
        app.draw()
        for suffix in ("x", "y"):
            self.assertIsNone(app.command_key("x"))
            app.service.save("delete", app.displayed[0])
            app.apply_snapshot(app.backend.read())
            self.assertIsNone(app.command_key(suffix))
            self.assertEqual(app.pending_key, "")

    def test_sync_reordering_same_selection_keeps_sequence(self):
        app = self.app
        app.draw()
        selected = app.displayed[0]
        self.assertIsNone(app.command_key("d"))
        app.service.save("edit", selected, due="")
        app.apply_snapshot(app.backend.read())
        self.assertGreater(app.index, 0)
        self.assertEqual(app.displayed[app.index]["id"], selected["id"])
        self.assertEqual(app.command_key("d"), "dd")

    def test_rebinding_sequences(self):
        for key in ("g", "dd", "qa"):
            with self.assertRaises(ValueError):
                parse({"keys": {"add": key}})
        self.app.keys = parse({"keys": {"first": "zz", "delete": "x"}}).keys
        self.play("G", "z", "z")
        self.assertEqual(self.app.index, 0)
        with patch.object(self.app, "ask", return_value=None) as ask:
            self.play("d", "d", "x")
            ask.assert_called_once()
