#!/usr/bin/env python3
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent.parent
CRM = REPO / "crm" / "crm.py"
TEAM = {"staff": ["Thandi Mokoena", "Pieter van Wyk"], "practitioners": ["Anika Botha"],
        "offices": ["Main office", "Harbour office"]}
CLIENTS = {"Anna Botes": "Office 1 (Main office)", "Ben Cele": "Office 1 (Main office)",
           "Carla Dube": "Office 1 (Main office)", "Dawid Els": "Office 2 (Harbour office)"}


def run(command: str, body: dict) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, "-B", str(CRM), command], input=json.dumps(body, ensure_ascii=False),
                          capture_output=True, text=True)


def base_of(text: str) -> str:
    return re.search(r"^Base: (\S+)$", text, re.M).group(1)


def profile(name: str, office: str) -> str:
    return (f"# {name} – Profile\nVersion: 2026-12-01 09:00:00 — Thandi Mokoena\n\n## Classification\n\n"
            f"- Status: Active\n- Office: {office}\n\n## Tax categories\n\n- Income tax: Yes\n- Provisional tax: No\n")


class Bulk(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name) / "CLAUDE WORKSPACE FILES"
        self.data.mkdir()
        run("setup", {"data": str(self.data), "user": "Ross Provider", **TEAM, "confirm": True})
        for name, office in CLIENTS.items():
            folder = self.data / "clients" / name
            folder.mkdir()
            (folder / f"{name} – Profile.md").write_text(profile(name, office), encoding="utf-8")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def body(self, change: str, user: str = "Thandi Mokoena", **fields) -> dict:
        return {"data": str(self.data), "user": user, "change": change, **fields}

    def go(self, change: str, user: str = "Thandi Mokoena", **fields) -> subprocess.CompletedProcess[str]:
        planned = run("plan", self.body(change, user, **fields))
        self.assertEqual(planned.returncode, 0, planned.stdout)
        result = run("apply", self.body(change, user, base=base_of(planned.stdout), **fields))
        self.assertEqual(result.returncode, 0, result.stdout)
        return result

    def entry(self, name: str) -> Path:
        return self.data / "clients" / name / "Income Tax" / "2026" / f"{name} – Income Tax 2026.md"

    def tick_one(self, name: str, status: str, user: str = "Pieter van Wyk") -> None:
        self.go("entry", user, client=name, page="Income Tax", period="2026", tick=[status])

    def test_bulk_by_office_reads_back_then_ticks_and_records_the_batch(self) -> None:
        self.tick_one("Ben Cele", "Submitted")
        where = {"page": "Income Tax", "period": "2026", "tick": ["Submitted"], "where": {"Office": "main"}}
        planned = run("plan", self.body("bulk", **where))
        self.assertIn("Bulk change on Income Tax 2026, for clients with Office: Main office.", planned.stdout)
        self.assertIn("Entries to change: 2: Anna Botes, Carla Dube.", planned.stdout)
        self.assertIn("Already as asked, left alone: 1.", planned.stdout)
        self.assertFalse(self.entry("Anna Botes").exists())
        result = run("apply", self.body("bulk", base=base_of(planned.stdout), **where))
        self.assertRegex(result.stdout, r"Saved\. Batch \d{4}-\d\d-\d\d \d\d:\d\d:\d\d: tick Submitted on 2 entries")
        text = self.entry("Anna Botes").read_text()
        self.assertRegex(text, r"— Thandi Mokoena — Ticked Submitted \(bulk, Batch \d{4}-\d\d-\d\d \d\d:\d\d:\d\d\)")
        self.assertFalse(self.entry("Dawid Els").exists())
        records = list((self.data / "CRM batches" / "Thandi Mokoena").glob("Batch – *.md"))
        self.assertEqual(len(records), 1)
        record = records[0].read_text()
        self.assertIn("- Files: 2", record)
        self.assertIn("- Before: new", record)
        self.assertTrue((self.data / "CRM batches" / "CONTEXT.md").is_file())

    def test_undo_puts_back_untouched_entries_and_lists_the_rest(self) -> None:
        self.tick_one("Anna Botes", "Docs Received")
        self.go("bulk", page="Income Tax", period="2026", tick=["Submitted"], untick=["Docs Received"],
                clients=["Anna Botes", "Ben Cele", "Carla Dube"])
        self.tick_one("Carla Dube", "Invoiced")
        planned = run("plan", self.body("undo"))
        self.assertIn("I'll put 2 entries back as they were before it:", planned.stdout)
        self.assertIn("- 1: untick Submitted and tick Docs Received back", planned.stdout)
        self.assertIn("- 1: untick Submitted", planned.stdout)
        self.assertRegex(planned.stdout, r"- Carla Dube: Pieter van Wyk saved it at .+, after the batch")
        result = run("apply", self.body("undo", base=base_of(planned.stdout)))
        self.assertIn("is undone on 2 entries", result.stdout)
        anna = self.entry("Anna Botes").read_text()
        self.assertRegex(anna, r"- Docs Received — set by Pieter van Wyk, \d{4}")
        self.assertNotIn("- Submitted — set by", anna)
        self.assertIn("Ticked Submitted (bulk, Batch", anna)
        self.assertRegex(anna, r"— Thandi Mokoena — Undid Batch [\d: -]+: unticked Submitted, ticked Docs Received back")
        self.assertIn("- Submitted — set by Thandi Mokoena", self.entry("Carla Dube").read_text())
        again = run("plan", self.body("undo"))
        self.assertEqual(again.returncode, 2)
        self.assertIn("no bulk change left to undo", again.stdout)

    def test_an_undo_can_itself_be_undone(self) -> None:
        self.go("bulk", page="Income Tax", period="2026", tick=["Invoiced"], where={"Status": "Active"})
        first = run("plan", self.body("undo"))
        self.go("undo")
        records = sorted((self.data / "CRM batches" / "Thandi Mokoena").glob("Batch – *.md"))
        self.assertEqual(len(records), 2)
        undo_id = re.search(r"- Batch: (.+)", records[-1].read_text()).group(1)
        redo = self.go("undo", batch=undo_id)
        self.assertIn("is undone on 4 entries", redo.stdout)
        self.assertIn("- Invoiced — set by Thandi Mokoena", self.entry("Dawid Els").read_text())
        self.assertIn("I'll put 4 entries back", first.stdout)

    def test_bulk_save_check_and_selection_rules(self) -> None:
        where = {"page": "Income Tax", "period": "2026", "tick": ["Submitted"], "where": {"Office": "Harbour office"}}
        planned = run("plan", self.body("bulk", **where))
        self.tick_one("Dawid Els", "Invoiced")
        result = run("apply", self.body("bulk", base=base_of(planned.stdout), **where))
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("Not saved: this set of entries changed after the read-back.", result.stdout)
        self.assertFalse((self.data / "CRM batches").exists())
        for bad in ({"page": "Income Tax", "period": "2026", "tick": ["Submitted"]},
                    {"page": "Income Tax", "period": "2026", "tick": ["Submitted"], "where": {"Office": "Durban"}},
                    {"page": "Income Tax", "period": "2026", "tick": ["Waiting"], "where": {"Status": "Active"}},
                    {"page": "Income Tax", "period": "2026", "tick": ["Submitted"], "clients": ["Nobody Here"]}):
            refused = run("plan", self.body("bulk", **bad))
            self.assertEqual(refused.returncode, 2, bad)

    def test_bulk_filters_on_what_is_ticked_and_skips_copies(self) -> None:
        self.tick_one("Anna Botes", "Docs Received")
        self.tick_one("Ben Cele", "Docs Received")
        copy = self.entry("Ben Cele").with_name("Ben Cele – Income Tax 2026 (1).md")
        copy.write_text(self.entry("Ben Cele").read_text())
        planned = run("plan", self.body("bulk", page="Income Tax", period="2026", tick=["Prepped Full"],
                                        where={"Status": "Active"}, ticked=["Docs Received"]))
        self.assertIn("Entries to change: 1: Anna Botes.", planned.stdout)
        self.assertIn("Skipped: 1: Ben Cele (a duplicate copy to merge first).", planned.stdout)

    def test_a_damaged_batch_record_is_refused(self) -> None:
        self.go("bulk", page="Income Tax", period="2026", tick=["Invoiced"], clients=["Anna Botes"])
        self.tick_one("Ben Cele", "Invoiced")
        self.go("bulk", page="Income Tax", period="2026", tick=["Submitted"], clients=["Ben Cele"])
        record = sorted((self.data / "CRM batches" / "Thandi Mokoena").glob("Batch – *.md"))[-1]
        record.write_text(record.read_text().replace("- Invoiced — set by Pieter van Wyk", "- Audit — set by Pieter"))
        refused = run("plan", self.body("undo"))
        self.assertEqual(refused.returncode, 2)
        self.assertIn("is damaged", refused.stdout)


if __name__ == "__main__":
    unittest.main()
