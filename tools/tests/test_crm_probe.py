#!/usr/bin/env python3
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent.parent
CRM = REPO / "crm" / "crm.py"
sys.path.insert(0, str(CRM.parent))

from files import DATA_FOLDER_NAME  # noqa: E402
from probe import PROBE_FOLDER_NAME, PROBE_TEXT  # noqa: E402


def run(request: str, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, "-B", str(CRM), *args], input=request, capture_output=True, text=True)


class Probe(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name) / DATA_FOLDER_NAME
        self.data.mkdir()
        (self.data / "clients" / "Sample Client").mkdir(parents=True)
        (self.data / "clients" / "Sample Client" / "Sample Client – Profile.md").write_text("# Sample\n", encoding="utf-8")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def request(self, text: str = PROBE_TEXT, data: str | None = None) -> str:
        return json.dumps({"data": data if data is not None else str(self.data), "text": text}, ensure_ascii=False)

    def test_passes_and_leaves_the_folder_as_it_was(self) -> None:
        before = sorted(p.relative_to(self.data) for p in self.data.rglob("*"))
        result = run(self.request(), "probe")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("# Probe result: PASS", result.stdout)
        self.assertIn("| Read every .md file | Pass | 1 files", result.stdout)
        self.assertIn("```html\n<div", result.stdout)
        self.assertFalse((self.data / PROBE_FOLDER_NAME).exists())
        self.assertEqual(sorted(p.relative_to(self.data) for p in self.data.rglob("*")), before)

    def test_text_sent_through_a_quoted_heredoc_arrives_unchanged(self) -> None:
        script = f"{sys.executable} '{CRM}' probe <<'END'\n{self.request()}\nEND\n"
        result = subprocess.run(["bash", "-c", script], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("| Typed text arrives unchanged | Pass |", result.stdout)

    def test_changed_text_fails(self) -> None:
        result = run(self.request(text="Smit / Jones hi"), "probe")
        self.assertEqual(result.returncode, 1)
        self.assertIn("# Probe result: FAIL", result.stdout)
        self.assertIn("| Typed text arrives unchanged | Fail |", result.stdout)

    def test_refuses_a_folder_with_another_name(self) -> None:
        other = Path(self.tmp.name) / "Other"
        other.mkdir()
        result = run(self.request(data=str(other)), "probe")
        self.assertEqual(result.returncode, 2)
        self.assertIn("must end in the folder", result.stdout)
        self.assertEqual(list(other.iterdir()), [])

    def test_refuses_a_relative_path(self) -> None:
        result = run(self.request(data=DATA_FOLDER_NAME), "probe")
        self.assertEqual(result.returncode, 2)
        self.assertIn("full path", result.stdout)

    def test_refuses_bad_json_and_unknown_commands(self) -> None:
        self.assertIn("not valid JSON", run("{data:", "probe").stdout)
        self.assertEqual(run(self.request(), "tick").returncode, 2)
        self.assertEqual(run(self.request(), "plan").returncode, 2)
        self.assertEqual(run(self.request()).returncode, 2)


if __name__ == "__main__":
    unittest.main()
