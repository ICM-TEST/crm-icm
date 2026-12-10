#!/usr/bin/env python3
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent.parent
CRM = REPO / "crm" / "crm.py"
TEAM = {"staff": ["Thandi Mokoena"], "practitioners": ["Anika Botha"], "offices": ["Main office", "Harbour office"]}
MAPPING = {"Client": "Name", "Tax no": "Income tax number", "Prov": "Provisional tax", "Signup": "Sign-up",
           "Branch": "Office", "Kind": "Client type"}
OLD_ENTRY = """# Anna Botes – Income Tax 2025
Version: 2025-06-02 10:00:00 — Thandi Mokoena

## Status box

- Docs Received — set by Thandi Mokoena, 2025-06-02 10:00
- Docs recieved maybe — set by Thandi Mokoena, 2025-06-03 10:00

## KPI box

## Complete box

- Set As Complete: not ticked

## Notes

### 2025-06-03 08:00 — Thandi Mokoena
Statuses at the time: Docs Received
Second call.

### 2025-06-01 09:00 — Thandi Mokoena
Statuses at the time: none
Client phoned, sending docs Friday.
Will chase if not.

- 2025-06-02 10:00 — Thandi Mokoena — Ticked Docs Received
"""


def run(command: str, body: dict) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, "-B", str(CRM), command], input=json.dumps(body, ensure_ascii=False),
                          capture_output=True, text=True)


class Maintenance(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.data = self.root / "CLAUDE WORKSPACE FILES"
        self.data.mkdir()
        run("setup", {"data": str(self.data), "user": "Ross Provider", **TEAM, "confirm": True})

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def csv(self, *rows: str) -> str:
        path = self.root / "export.csv"
        path.write_text("Client,Tax no,Prov,Signup,Branch,Kind\n" + "\n".join(rows) + "\n", encoding="utf-8")
        return str(path)

    def load(self, csv: str, confirm: bool) -> subprocess.CompletedProcess[str]:
        return run("import", {"data": str(self.data), "csv": csv, "mapping": MAPPING, "confirm": confirm})

    def test_import_dry_run_lists_every_problem_and_writes_nothing(self) -> None:
        csv = self.csv("Anna Botes,0123,Yes,Existing,Main office,Local IRP5", "Ben Cele,0223,No,New,Harbour,Crew Yachty",
                       "Carla Dube,,Maybe,Existing,Main office,Martian", "Anna Botes,0523,No,New,Main office,Non-Res")
        result = self.load(csv, False)
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("CSV rows: 4. Ready to load: 1.", result.stdout)
        self.assertIn('Row 3 (Ben Cele): Branch: "Harbour" is close to Harbour office, but not exact', result.stdout)
        self.assertIn("no Income tax number", result.stdout)
        self.assertIn('"Martian" is not an option', result.stdout)
        self.assertIn("same name as row 2", result.stdout)
        self.assertEqual(list((self.data / "clients").iterdir()), [p for p in (self.data / "clients").iterdir()
                                                                   if p.name == "CONTEXT.md"])
        refused = self.load(csv, True)
        self.assertEqual(refused.returncode, 2)
        self.assertFalse((self.data / "clients" / "Anna Botes").exists())

    def test_import_loads_clean_rows_and_never_overwrites(self) -> None:
        csv = self.csv("Anna Botes,0123,Yes,Existing,Main office,Local IRP5", "Ben Cele,0223,No,New,Office 2,Crew Yachty")
        self.assertEqual(self.load(csv, True).stdout.strip(), "Loaded 2 clients.")
        anna = self.data / "clients" / "Anna Botes"
        profile = (anna / "Anna Botes – Profile.md").read_text(encoding="utf-8")
        self.assertIn("- Office: Office 1 (Main office)", profile)
        self.assertIn("- Status: Active", profile)
        self.assertIn("Imported from the old CRM", (anna / "Anna Botes – Log – Import.md").read_text(encoding="utf-8"))
        self.assertTrue((anna / "Provisional Tax").is_dir())
        self.assertFalse((self.data / "clients" / "Ben Cele" / "Provisional Tax").exists())
        again = self.load(csv, True)
        self.assertIn("Loaded 0 clients. Skipped 2 already on the Drive.", again.stdout)
        self.assertEqual((anna / "Anna Botes – Profile.md").read_text(encoding="utf-8"), profile)

    def test_check_finds_copies_strays_bad_values_bad_ticks_old_notes_and_old_batches(self) -> None:
        self.load(self.csv("Anna Botes,0123,No,Existing,Main office,Local IRP5"), True)
        anna = self.data / "clients" / "Anna Botes"
        (anna / "Income Tax" / "2025").mkdir()
        (anna / "Income Tax" / "2025" / "Anna Botes – Income Tax 2025.md").write_text(OLD_ENTRY, encoding="utf-8")
        (anna / "Income Tax" / "old stuff").mkdir()
        (anna / "scan.pdf").write_text("x", encoding="utf-8")
        profile = anna / "Anna Botes – Profile.md"
        (anna / "Anna Botes – Profile (1).md").write_text(profile.read_text(encoding="utf-8"), encoding="utf-8")
        profile.write_text(profile.read_text(encoding="utf-8").replace("Sign-up: Existing", "Sign-up: Brand new"),
                           encoding="utf-8")
        batches = self.data / "CRM batches" / "Thandi Mokoena"
        batches.mkdir(parents=True)
        (batches / "Batch – 2020-01-01 10-00-00 – Thandi Mokoena.md").write_text("# old\n", encoding="utf-8")
        out = run("check", {"data": str(self.data)}).stdout
        self.assertIn("clients/Anna Botes/Anna Botes – Profile (1).md", out)
        self.assertIn("clients/Anna Botes/scan.pdf", out)
        self.assertIn("Income Tax/old stuff: not a year or period", out)
        self.assertIn('Sign-up is "Brand new", not one of the options', out)
        self.assertIn('"- Docs recieved maybe', out)
        self.assertIn("Anna Botes · Income Tax 2025", out.split("old format")[1])
        self.assertIn("Batch – 2020-01-01 10-00-00", out)

    def test_import_translates_old_values_through_the_mapping(self) -> None:
        csv = self.csv("Anna Botes,0123,Y,Existing,Main office,Yachtie")
        result = run("import", {"data": str(self.data), "csv": csv, "mapping": MAPPING, "confirm": True,
                                "values": {"Provisional tax": {"Y": "Yes"}, "Client type": {"Yachtie": "Crew Yachty"}}})
        self.assertEqual(result.stdout.strip(), "Loaded 1 clients.", result.stdout)
        profile = (self.data / "clients" / "Anna Botes" / "Anna Botes – Profile.md").read_text(encoding="utf-8")
        self.assertIn("- Client type: Crew Yachty", profile)
        self.assertIn("- Provisional tax: Yes", profile)

    def test_check_on_clean_data(self) -> None:
        self.load(self.csv("Anna Botes,0123,No,Existing,Main office,Local IRP5"), True)
        self.assertIn("Everything matches the format.", run("check", {"data": str(self.data)}).stdout)

    def test_migrate_turns_old_notes_into_timeline_lines_in_time_order(self) -> None:
        self.load(self.csv("Anna Botes,0123,No,Existing,Main office,Local IRP5"), True)
        entry = self.data / "clients" / "Anna Botes" / "Income Tax" / "2025" / "Anna Botes – Income Tax 2025.md"
        entry.parent.mkdir()
        entry.write_text(OLD_ENTRY, encoding="utf-8")
        body = {"data": str(self.data), "user": "Ross Provider"}
        self.assertIn("Old-format notes found in 1 entries", run("migrate", body).stdout)
        self.assertEqual(entry.read_text(encoding="utf-8"), OLD_ENTRY)
        self.assertIn("Migrated 1 entries.", run("migrate", {**body, "confirm": True}).stdout)
        notes = entry.read_text(encoding="utf-8").split("## Notes")[1].strip().splitlines()
        self.assertEqual(notes, [
            "- 2025-06-01 09:00 — Thandi Mokoena — Note: Client phoned, sending docs Friday. / Will chase if not. "
            "(statuses then: none)",
            "- 2025-06-02 10:00 — Thandi Mokoena — Ticked Docs Received",
            "- 2025-06-03 08:00 — Thandi Mokoena — Note: Second call. (statuses then: Docs Received)",
        ])
        self.assertIn("— Ross Provider", entry.read_text(encoding="utf-8").splitlines()[1])
        self.assertIn("Nothing to migrate", run("migrate", body).stdout)
        result = run("show", {"data": str(self.data), "client": "Anna Botes", "page": "Income Tax", "period": "2025"})
        self.assertIn("Note: Second call.", result.stdout)


if __name__ == "__main__":
    unittest.main()
