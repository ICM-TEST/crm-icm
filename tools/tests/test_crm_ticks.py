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
ENTRY_2026 = """# Johan Pretorius – Income Tax 2026
Version: 2026-12-08 16:40:12 — Thandi Mokoena

- Client: Johan Pretorius
- Page: Income Tax
- Year or period: 2026

## Status box

- Docs Received — set by Pieter van Wyk, 2026-11-18 09:12
- Prepped Full — set by Thandi Mokoena, 2026-12-08 16:40

## KPI box

## Complete box

- Set As Complete: not ticked

## Notes

- 2026-12-08 16:40 — Thandi Mokoena — Ticked Prepped Full
"""
NAMES = """# names
Version: 2026-12-01 09:00:00 — Thandi Mokoena

| Slot | Name |
|---|---|
| Staff 1 | Thandi Mokoena |
| Staff 2 | Pieter van Wyk |
| Staff 3 | Lerato Dlamini |
| Staff 4 | Sam Naidoo |
| Practitioner 1 | Anika Botha |
| Practitioner 2 | Karel Steyn |
| Office 1 | Main office |
| Office 2 | Harbour office |
"""


def profile(name: str, provisional: str) -> str:
    return (f"# {name} – Profile\nVersion: 2026-12-01 09:00:00 — Thandi Mokoena\n\n## Classification\n\n"
            f"- Status: Active\n- Assigned tax practitioner: Practitioner 1 (Anika Botha)\n"
            f"- Office: Office 2 (Harbour office)\n\n## Tax categories\n\n- Income tax: Yes\n"
            f"- Provisional tax: {provisional}\n")


def run(command: str, body: dict) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, "-B", str(CRM), command], input=json.dumps(body, ensure_ascii=False),
                          capture_output=True, text=True)


def base_of(output: str) -> str:
    match = re.search(r"^Base: (\S+)$", output, re.M)
    assert match, output
    return match.group(1)


class Crm(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name) / "CLAUDE WORKSPACE FILES"
        (self.data / "lists").mkdir(parents=True)
        (self.data / "lists" / "names.md").write_text(NAMES, encoding="utf-8")
        for name, provisional in (("Johan Pretorius", "No"), ("Johan Smit", "No"), ("Nomvula Khumalo", "Yes")):
            folder = self.data / "clients" / name
            folder.mkdir(parents=True)
            (folder / f"{name} – Profile.md").write_text(profile(name, provisional), encoding="utf-8")
            for page in ("Income Tax", "Admin Penalty", "FICA", "Tax Clearance"):
                (folder / page).mkdir()
                (folder / page / "CONTEXT.md").write_text(f"# CONTEXT: {page}\n", encoding="utf-8")
        year = self.data / "clients" / "Johan Pretorius" / "Income Tax" / "2026"
        year.mkdir()
        self.entry = year / "Johan Pretorius – Income Tax 2026.md"
        self.entry.write_text(ENTRY_2026, encoding="utf-8")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def body(self, **fields) -> dict:
        base = {"data": str(self.data), "user": "Thandi Mokoena", "change": "entry", "client": "Johan Pretorius",
                "page": "Income Tax", "period": "2026"}
        base.update(fields)
        return base

    def plan_and_apply(self, **fields) -> subprocess.CompletedProcess[str]:
        planned = run("plan", self.body(**fields))
        self.assertEqual(planned.returncode, 0, planned.stdout)
        return run("apply", self.body(base=base_of(planned.stdout), **fields))

    def test_find_client(self) -> None:
        self.assertEqual(run("find-client", {"data": str(self.data), "name": "johan  pretorius"}).stdout.strip(),
                         "Found: Johan Pretorius")
        several = run("find-client", {"data": str(self.data), "name": "Johan"}).stdout
        self.assertIn("- Johan Pretorius", several)
        self.assertIn("- Johan Smit", several)
        self.assertIn("Closest match: Nomvula Khumalo", run("find-client", {"data": str(self.data), "name": "nomv"}).stdout)
        self.assertIn("No client matches", run("find-client", {"data": str(self.data), "name": "Zed"}).stdout)

    def test_plan_reads_back_and_saves_nothing(self) -> None:
        result = run("plan", self.body(tick=["submitted"]))
        self.assertEqual(result.returncode, 0)
        self.assertIn("Ticked now: Docs Received, Prepped Full.", result.stdout)
        self.assertIn("I'll tick: Submitted.", result.stdout)
        self.assertEqual(self.entry.read_text(encoding="utf-8"), ENTRY_2026)

    def test_apply_ticks_stamps_and_leaves_other_lines_alone(self) -> None:
        result = self.plan_and_apply(tick=["Submitted"])
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("now has Docs Received, Prepped Full and Submitted", result.stdout)
        text = self.entry.read_text(encoding="utf-8")
        lines = text.splitlines()
        self.assertRegex(lines[1], r"^Version: \d{4}-\d\d-\d\d \d\d:\d\d:\d\d — Thandi Mokoena$")
        self.assertNotEqual(lines[1], ENTRY_2026.splitlines()[1])
        status = lines[lines.index("## Status box") + 1:lines.index("## KPI box")]
        self.assertEqual(status[1:3], ["- Docs Received — set by Pieter van Wyk, 2026-11-18 09:12",
                                       "- Prepped Full — set by Thandi Mokoena, 2026-12-08 16:40"])
        self.assertRegex(status[3], r"^- Submitted — set by Thandi Mokoena, \d{4}-\d\d-\d\d \d\d:\d\d$")
        self.assertRegex(lines[-1], r"^- \d{4}-\d\d-\d\d \d\d:\d\d — Thandi Mokoena — Ticked Submitted$")
        self.assertEqual(lines[-2], "- 2026-12-08 16:40 — Thandi Mokoena — Ticked Prepped Full")

    def test_untick_keeps_who_set_it_in_the_timeline(self) -> None:
        result = self.plan_and_apply(untick=["Docs Received"])
        self.assertEqual(result.returncode, 0, result.stdout)
        text = self.entry.read_text(encoding="utf-8")
        self.assertNotIn("- Docs Received — set by", text)
        self.assertRegex(text, r"— Thandi Mokoena — Unticked Docs Received \(set by Pieter van Wyk, 2026-11-18 09:12\)\n$")

    def test_slot_statuses_take_names_first_names_and_me(self) -> None:
        self.plan_and_apply(tick=["Prep In Progress Pieter"])
        self.assertIn("- Prep In Progress – Staff 2 (Pieter van Wyk) — set by", self.entry.read_text(encoding="utf-8"))
        result = run("plan", self.body(tick=["prep in progress for me"]))
        self.assertIn("I'll tick: Prep In Progress – Thandi Mokoena.", result.stdout)
        kpi = self.plan_and_apply(tick=["Prep Success – Lerato Dlamini"])
        self.assertEqual(kpi.returncode, 0, kpi.stdout)
        text = self.entry.read_text(encoding="utf-8")
        kpi_box = text.split("## KPI box")[1].split("## Complete box")[0]
        self.assertIn("- Prep Success – Staff 3 (Lerato Dlamini) — set by Thandi Mokoena", kpi_box)
        self.assertIn("Ticked KPI Prep Success – Staff 3 (Lerato Dlamini)", text)

    def test_not_an_option_is_refused_with_the_options(self) -> None:
        result = run("plan", self.body(tick=["Waiting on SARS"]))
        self.assertEqual(result.returncode, 2)
        self.assertIn('"Waiting on SARS" is not an option.', result.stdout)
        self.assertIn("Prep In Progress – Thandi Mokoena", result.stdout)
        self.assertNotIn("Staff 1", result.stdout)
        fica = run("plan", self.body(page="FICA", tick=["Prep Success – Pieter van Wyk"]))
        self.assertEqual(fica.returncode, 2)

    def test_complete_and_uncomplete(self) -> None:
        self.plan_and_apply(complete=True)
        self.assertRegex(self.entry.read_text(encoding="utf-8"),
                         r"- Set As Complete: ticked — set by Thandi Mokoena, \d{4}-\d\d-\d\d \d\d:\d\d\n")
        self.plan_and_apply(complete=False)
        text = self.entry.read_text(encoding="utf-8")
        self.assertIn("- Set As Complete: not ticked\n", text)
        self.assertRegex(text, r"Unticked Set As Complete \(set by Thandi Mokoena, ")

    def test_first_tick_creates_folder_context_and_entry(self) -> None:
        result = self.plan_and_apply(period="2027", tick=["Docs Received"])
        self.assertEqual(result.returncode, 0, result.stdout)
        year = self.data / "clients" / "Johan Pretorius" / "Income Tax" / "2027"
        self.assertIn("Johan Pretorius's Income Tax entry for tax year 2027",
                      (year / "CONTEXT.md").read_text(encoding="utf-8"))
        text = (year / "Johan Pretorius – Income Tax 2027.md").read_text(encoding="utf-8")
        self.assertTrue(text.startswith("# Johan Pretorius – Income Tax 2027\nVersion: "))
        self.assertIn("## KPI box", text)
        self.assertRegex(text, r"## Status box\n\n- Docs Received — set by Thandi Mokoena, [^\n]+\n\n## KPI box")

    def test_provisional_needs_provisional_yes(self) -> None:
        refused = run("plan", self.body(page="Provisional Tax", period="1st Provisional 2027", tick=["Prepped"]))
        self.assertEqual(refused.returncode, 2)
        self.assertIn("provisional tax is No", refused.stdout)
        result = self.plan_and_apply(client="Nomvula Khumalo", page="Provisional Tax", period="1st provisional 2027",
                                     tick=["Prepped"])
        self.assertEqual(result.returncode, 0, result.stdout)
        folder = self.data / "clients" / "Nomvula Khumalo" / "Provisional Tax"
        self.assertTrue((folder / "CONTEXT.md").is_file())
        self.assertTrue((folder / "1st Provisional 2027" / "Nomvula Khumalo – 1st Provisional 2027.md").is_file())

    def test_save_check_refuses_when_the_file_changed_after_the_read_back(self) -> None:
        planned = run("plan", self.body(complete=True))
        changed = ENTRY_2026.replace("Version: 2026-12-08 16:40:12 — Thandi Mokoena",
                                     "Version: 2026-12-09 11:21:05 — Lerato Dlamini").replace(
            "- Prepped Full — set by Thandi Mokoena, 2026-12-08 16:40\n", "")
        self.entry.write_text(changed, encoding="utf-8")
        result = run("apply", self.body(base=base_of(planned.stdout), complete=True))
        self.assertEqual(result.returncode, 1)
        self.assertIn("It was last saved 2026-12-09 11:21:05 by Lerato Dlamini", result.stdout)
        self.assertIn("Ticked now: Docs Received.", result.stdout)
        self.assertEqual(self.entry.read_text(encoding="utf-8"), changed)
        again = run("apply", self.body(base=base_of(result.stdout), complete=True))
        self.assertEqual(again.returncode, 0, again.stdout)

    def test_one_character_hand_edit_counts_as_changed(self) -> None:
        planned = run("plan", self.body(tick=["Invoiced"]))
        self.entry.write_text(ENTRY_2026.replace("Docs Received", "Docs  Received"), encoding="utf-8")
        result = run("apply", self.body(base=base_of(planned.stdout), tick=["Invoiced"]))
        self.assertEqual(result.returncode, 1)
        self.assertNotIn("Invoiced — set by", self.entry.read_text(encoding="utf-8"))

    def test_entry_created_by_someone_else_after_the_read_back(self) -> None:
        planned = run("plan", self.body(period="2025", tick=["Submitted"]))
        self.assertIn("Base: new", planned.stdout)
        other = self.data / "clients" / "Johan Pretorius" / "Income Tax" / "2025"
        other.mkdir()
        (other / "Johan Pretorius – Income Tax 2025.md").write_text(ENTRY_2026.replace("2026", "2025"),
                                                                    encoding="utf-8")
        result = run("apply", self.body(period="2025", base="new", tick=["Submitted"]))
        self.assertEqual(result.returncode, 1)
        self.assertNotIn("- Submitted —", (other / "Johan Pretorius – Income Tax 2025.md").read_text(encoding="utf-8"))

    def test_duplicate_copy_blocks_changes(self) -> None:
        (self.entry.parent / "Johan Pretorius – Income Tax 2026 (1).md").write_text(ENTRY_2026, encoding="utf-8")
        result = run("plan", self.body(tick=["Invoiced"]))
        self.assertEqual(result.returncode, 2)
        self.assertIn("duplicate copy", result.stdout)

    def test_already_ticked_is_nothing_to_change(self) -> None:
        result = run("plan", self.body(tick=["Docs Received"], untick=["Invoiced"]))
        self.assertIn("Already ticked: Docs Received.", result.stdout)
        self.assertIn("Not ticked, so nothing to untick: Invoiced.", result.stdout)
        self.assertIn("Nothing to change.", result.stdout)
        self.assertNotIn("Base:", result.stdout)

    def test_show(self) -> None:
        card = run("show", {"data": str(self.data), "client": "Johan Pretorius"}).stdout
        self.assertIn("Practitioner: Anika Botha", card)
        self.assertIn("Office: Harbour office", card)
        self.assertIn("Income Tax: 2026. Latest, 2026: Docs Received, Prepped Full.", card)
        self.assertIn("FICA: nothing yet", card)
        entry = run("show", {"data": str(self.data), "client": "Johan Pretorius", "page": "income tax",
                             "period": "2026"}).stdout
        self.assertIn("- Docs Received, set by Pieter van Wyk, 2026-11-18 09:12", entry)
        self.assertIn("Last saved 2026-12-08 16:40:12 by Thandi Mokoena.", entry)

    def test_bad_input_is_refused_and_writes_nothing(self) -> None:
        cases = [
            self.body(client="../Johan Pretorius", tick=["Invoiced"]),
            self.body(client="johan pretorius", tick=["Invoiced"]),
            self.body(client="Johan $(rm -rf ~)", tick=["Invoiced"]),
            self.body(period="26", tick=["Invoiced"]),
            self.body(page="VAT", tick=["Invoiced"]),
            self.body(tick="Invoiced"),
            self.body(tick=["Invoiced"], colour="red"),
            self.body(user="Thandi/Mokoena", tick=["Invoiced"]),
            self.body(),
        ]
        for body in cases:
            result = run("plan", body)
            self.assertEqual(result.returncode, 2, (body, result.stdout))
            self.assertTrue(result.stdout.startswith("Refused: "), result.stdout)
        self.assertEqual(self.entry.read_text(encoding="utf-8"), ENTRY_2026)
        self.assertEqual(run("apply", self.body(base="0" * 64, tick=["Invoiced"])).returncode, 1)
        self.assertEqual(self.entry.read_text(encoding="utf-8"), ENTRY_2026)


if __name__ == "__main__":
    unittest.main()
