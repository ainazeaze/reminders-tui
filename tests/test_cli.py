import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from reminders_tui.cli import resolve_list


def demo(*args):
    return subprocess.run([sys.executable, str(ROOT / "reminders"), "--demo", *args],
                          text=True, capture_output=True, cwd=ROOT.parent)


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
