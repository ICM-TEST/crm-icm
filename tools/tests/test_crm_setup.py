#!/usr/bin/env python3
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent.parent
CRM = REPO / "crm" / "crm.py"
TEAM = {
    "staff": ["Thandi Mokoena", "Pieter van Wyk", "Lerato Dlamini"],
    "practitioners": ["Anika Botha"],
    "offices": ["Main office", "Harbour office"],
}


def run(command: str, body: dict) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, "-B", str(CRM), command], input=json.dumps(body, ensure_ascii=False),
                          capture_output=True, text=True)


class SetupTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name) / "CLAUDE WORKSPACE FILES"
        self.data.mkdir()
        self.body = {"data": str(self.data), "user": "Ross Provider", **TEAM}

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_without_confirm_it_shows_the_names_table_and_writes_nothing(self) -> None:
        result = run("setup", self.body)
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("| Staff 1 | Lerato Dlamini |", result.stdout)
        self.assertIn("| Staff 3 | Thandi Mokoena |", result.stdout)
        self.assertIn("| Staff 4 |  |", result.stdout)
        self.assertIn("| Practitioner 2 |  |", result.stdout)
        self.assertEqual(list(self.data.iterdir()), [])

    def test_confirmed_setup_builds_the_tree_and_the_names_file(self) -> None:
        (self.data / ".DS_Store").write_text("")
        result = run("setup", {**self.body, "confirm": True})
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("The CRM is set up", result.stdout)
        for folder in ("", "lists", "clients", "outputs", "outputs/reports"):
            self.assertTrue((self.data / folder / "CONTEXT.md").is_file(), folder)
        names = (self.data / "lists" / "names.md").read_text(encoding="utf-8")
        self.assertRegex(names, r"Version: \d{4}-\d\d-\d\d \d\d:\d\d:\d\d — Ross Provider")
        self.assertIn("| Office 2 | Harbour office |", names)
        found = run("find-client", {"data": str(self.data), "name": "anyone"})
        self.assertIn("No client matches", found.stdout)

    def test_setup_refuses_a_folder_that_is_not_empty(self) -> None:
        (self.data / "old notes.md").write_text("kept")
        result = run("setup", {**self.body, "confirm": True})
        self.assertEqual(result.returncode, 2)
        self.assertIn("isn't empty", result.stdout)
        self.assertEqual(sorted(p.name for p in self.data.iterdir()), ["old notes.md"])

    def test_setup_runs_once(self) -> None:
        run("setup", {**self.body, "confirm": True})
        again = run("setup", {**self.body, "confirm": True})
        self.assertEqual(again.returncode, 2)
        self.assertIn("isn't empty", again.stdout)

    def test_too_many_or_bad_names_are_refused(self) -> None:
        for change in ({"practitioners": ["A Botha", "B Steyn", "C Naidoo"]},
                       {"staff": []},
                       {"staff": ["Thandi Mokoena", "thandi mokoena"]},
                       {"offices": ["../outside"]}):
            result = run("setup", {**self.body, **change, "confirm": True})
            self.assertEqual(result.returncode, 2, change)
            self.assertEqual(list(self.data.iterdir()), [], change)

    def test_version_reports_a_development_copy(self) -> None:
        result = run("version", {})
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertRegex(result.stdout, r"^Version \d+\.\d+\.\d+, development copy")


if __name__ == "__main__":
    unittest.main()
