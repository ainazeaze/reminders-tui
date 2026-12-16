import json
import subprocess
import sys
import unittest
from pathlib import Path

from reminders_tui.cli import resolve_list

ROOT = Path(__file__).resolve().parents[1]


def demo(*args):
    return subprocess.run(
        [sys.executable, str(ROOT / "reminders"), "--demo", *args],
        text=True,
        capture_output=True,
        cwd=ROOT.parent,
    )


class QueryTests(unittest.TestCase):
    def test_json_and_list_filter(self):
        result = demo("list", "--json", "-l", "studio")
        self.assertEqual(result.stderr, "")
        rows = json.loads(result.stdout)
        self.assertEqual([row["id"] for row in rows], ["1", "4"])
        self.assertEqual(rows[0]["list_name"], "Studio")
        self.assertEqual(len(json.loads(demo("list", "--all", "--json").stdout)), 7)

    def test_queries(self):
        self.assertIn("Return library books", demo("overdue").stdout)
        self.assertIn("Return library books", demo("today").stdout)
        self.assertIn("coffee beans", demo("search", "COFFEE").stdout)
        self.assertEqual(json.loads(demo("search", "zzz", "--json").stdout), [])

    def test_unknown_or_ambiguous_list(self):
        result = demo("list", "-l", "missing", "--json")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, "")
        data = {"lists": [{"id": "1", "name": "Home"}, {"id": "2", "name": "HOME"}]}
        with self.assertRaises(ValueError):
            resolve_list(data, "home")
        self.assertEqual(resolve_list(data, "2"), "2")


class WriteTests(unittest.TestCase):
    def test_explicit_and_inferred(self):
        from datetime import date

        from reminders_tui.dates import quick_add

        today = date(2028, 2, 28)
        for wording, expected in [
            ("tomorrow at 5pm", "2028-02-29 17:00"),
            ("today at 12 AM", "2028-02-28 00:00"),
            ("next Monday at noon", "2028-03-06 12:00"),
            ("in 2 weeks", "2028-03-13"),
            ("2030-01-01 09:30", "2030-01-01 09:30"),
        ]:
            self.assertEqual(quick_add("Buy milk " + wording, today=today), ("Buy milk", expected))
        self.assertEqual(quick_add("today"), ("today", ""))
        self.assertEqual(quick_add("Plan tomorrow", literal=True), ("Plan tomorrow", ""))
        self.assertEqual(
            quick_add("Plan tomorrow", "today", today=today), ("Plan tomorrow", "2028-02-28")
        )
        for bad in ["today at 13pm", "2025-02-29", "next weekish", ""]:
            with self.assertRaises(ValueError):
                quick_add("Buy milk", bad)

    def test_add_and_complete(self):
        result = demo("add", "Buy milk tomorrow at 5pm", "-l", "groceries", "--json")
        (row,) = json.loads(result.stdout)
        self.assertEqual(row["title"], "Buy milk")
        self.assertEqual(row["list_name"], "Groceries")
        self.assertTrue(row["due"].endswith(" 17:00"))
        self.assertTrue(json.loads(demo("done", "2", "--json").stdout)[0]["done"])
        self.assertEqual(demo("done", "bad").returncode, 1)


class BackendQueryTests(unittest.TestCase):
    def test_write_uses_saved_values_without_scanning_database(self):
        from contextlib import redirect_stdout
        from io import StringIO
        from unittest.mock import Mock

        from reminders_tui import cli
        from reminders_tui.service import ReminderService

        backend = Mock()
        backend.catalog.return_value = {"defaultList": "inbox", "lists": []}
        backend.save.return_value = "new-id"
        backend.get.return_value = {
            "id": "new-id",
            "list": "inbox",
            "title": "Normalized",
            "done": False,
            "due": "",
            "revision": "private",
        }
        stdout = StringIO()
        with redirect_stdout(stdout):
            cli.run(
                cli.parser().parse_args(["add", "Original", "--json"]), ReminderService(backend)
            )
        (row,) = json.loads(stdout.getvalue())
        self.assertEqual(row["title"], "Normalized")
        self.assertNotIn("revision", row)
        backend.read.assert_not_called()
