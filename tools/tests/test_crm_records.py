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
TEAM = {"staff": ["Thandi Mokoena", "Pieter van Wyk"], "practitioners": ["Anika Botha", "Karel Steyn"],
        "offices": ["Main office", "Harbour office"]}
JOHAN = {"Marital status": "single", "Contact number": "082 555 0101", "Income tax number": "0123456789",
         "Language": "English", "Account number": "62000011122", "Client type": "Local IRP5",
         "Rental income": "No", "Sign-up": "Existing", "Practitioner": "Anika", "Office": "Main office",
         "Provisional tax": "No"}


def run(command: str, body: dict) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, "-B", str(CRM), command], input=json.dumps(body, ensure_ascii=False),
                          capture_output=True, text=True)


def base_of(text: str) -> str:
    return re.search(r"^Base: (\S+)$", text, re.M).group(1)


class Records(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name) / "GoogleDrive-staff@example.test" / "Shared drives"
        self.data = root / "CLAUDE WORKSPACE FILES"
        self.data.mkdir(parents=True)
        done = run("setup", {"data": str(self.data), "user": "Ross Provider", **TEAM, "confirm": True})
        self.assertEqual(done.returncode, 0, done.stdout)
        self.client = self.data / "clients" / "Johan Pretorius"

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

    def add_johan(self, **extra: str) -> None:
        self.go("new-client", client="Johan Pretorius", fields={**JOHAN, **extra})

    def text(self, name: str) -> str:
        return (self.client / name).read_text(encoding="utf-8")

    def test_new_client_reads_back_everything_then_builds_the_folder(self) -> None:
        planned = run("plan", self.body("new-client", client="Johan Pretorius", fields=JOHAN))
        self.assertIn("- Income tax number: 0123456789", planned.stdout)
        self.assertIn("- Assigned tax practitioner: Anika Botha", planned.stdout)
        self.assertIn("Pages: Income Tax, Admin Penalty, FICA, Tax Clearance.", planned.stdout)
        self.assertFalse(self.client.exists())
        result = run("apply", self.body("new-client", client="Johan Pretorius", fields=JOHAN,
                                        base=base_of(planned.stdout)))
        self.assertIn("Saved. Johan Pretorius is set up without Provisional Tax.", result.stdout)
        profile = self.text("Johan Pretorius – Profile.md")
        self.assertIn("- Marital status: Single", profile)
        self.assertIn("- Income tax number (sensitive): 0123456789", profile)
        self.assertIn("- Assigned tax practitioner: Practitioner 1 (Anika Botha)", profile)
        self.assertIn("- Status: Active", profile)
        self.assertIn("- Income tax: Yes", profile)
        self.assertRegex(profile, r"Version: \d{4}-\d\d-\d\d \d\d:\d\d:\d\d — Thandi Mokoena")
        log = self.text("Johan Pretorius – Log – Thandi Mokoena.md")
        self.assertRegex(log, r"\| \d{4}-\d\d-\d\d \d\d:\d\d \| Thandi Mokoena \| staff@example.test \| Client created \|")
        folders = sorted(p.name for p in self.client.iterdir() if p.is_dir())
        self.assertEqual(folders, ["Admin Penalty", "FICA", "Income Tax", "Tax Clearance"])
        self.assertIn("holds everything for Johan Pretorius", self.text("CONTEXT.md"))
        found = run("find-client", {"data": str(self.data), "name": "johan"})
        self.assertIn("Closest match: Johan Pretorius", found.stdout)

    def test_new_client_needs_provisional_tax_and_sign_up_and_refuses_a_second_copy(self) -> None:
        fields = {k: v for k, v in JOHAN.items() if k not in ("Provisional tax", "Sign-up")}
        refused = run("plan", self.body("new-client", client="Johan Pretorius", fields=fields))
        self.assertEqual(refused.returncode, 2)
        self.assertIn("Provisional tax and Sign-up", refused.stdout)
        self.add_johan()
        again = run("plan", self.body("new-client", client="johan pretorius", fields=JOHAN))
        self.assertEqual(again.returncode, 2)
        self.assertIn("already exists", again.stdout)

    def test_profile_change_logs_each_field_and_hides_sensitive_values(self) -> None:
        self.add_johan()
        planned = run("plan", self.body("profile", "Pieter van Wyk", client="Johan Pretorius",
                                        fields={"Office": "Harbour", "Account number": "62000099999",
                                                "Language": "English"}))
        self.assertIn("- Office: Main office → Harbour office", planned.stdout)
        self.assertIn("- Account number: 62000011122 → 62000099999", planned.stdout)
        self.assertIn("Already set: Language.", planned.stdout)
        result = run("apply", self.body("profile", "Pieter van Wyk", client="Johan Pretorius",
                                        fields={"Office": "Harbour", "Account number": "62000099999",
                                                "Language": "English"}, base=base_of(planned.stdout)))
        self.assertEqual(result.returncode, 0, result.stdout)
        profile = self.text("Johan Pretorius – Profile.md")
        self.assertIn("- Office: Office 2 (Harbour office)", profile)
        self.assertIn("- Account number: 62000099999", profile)
        log = self.text("Johan Pretorius – Log – Pieter van Wyk.md")
        self.assertIn("| Office changed from Main office to Harbour office |", log)
        self.assertIn("| Account number changed |", log)
        self.assertNotIn("62000099999", log)

    def test_profile_refusals(self) -> None:
        self.add_johan()
        cases = [({"Income tax": "No"}, "Income tax is always Yes"),
                 ({"Marital status": "engaged"}, '"engaged" is not an option. Marital status: Single'),
                 ({"Office": "Durban"}, "Office: Main office or Harbour office"),
                 ({"Name": "Johan P"}, "can't be changed through chat"),
                 ({"Favourite colour": "blue"}, "is not a profile field")]
        before = self.text("Johan Pretorius – Profile.md")
        for fields, message in cases:
            result = run("plan", self.body("profile", client="Johan Pretorius", fields=fields))
            self.assertEqual(result.returncode, 2, fields)
            self.assertIn(message, result.stdout)
        self.assertEqual(self.text("Johan Pretorius – Profile.md"), before)

    def test_a_short_form_counts_only_when_it_fits_one_option(self) -> None:
        self.add_johan()
        planned = run("plan", self.body("profile", client="Johan Pretorius", fields={"Marital status": "married out"}))
        self.assertIn("- Marital status: Single → Married out of community of property", planned.stdout)
        unclear = run("plan", self.body("profile", client="Johan Pretorius", fields={"Marital status": "married"}))
        self.assertEqual(unclear.returncode, 2)
        self.assertIn('"married" could mean Married in community of property or Married out of', unclear.stdout)

    def test_old_format_notes_stay_and_the_timeline_starts_below_them(self) -> None:
        self.add_johan()
        folder = self.client / "Income Tax" / "2025"
        folder.mkdir()
        entry = folder / "Johan Pretorius – Income Tax 2025.md"
        entry.write_text("# Johan Pretorius – Income Tax 2025\nVersion: 2026-11-24 14:02:10 — Pieter van Wyk\n\n"
                         "## Status box\n\n- Docs Received — set by Pieter van Wyk, 2026-11-24 14:02\n\n## KPI box\n\n"
                         "## Complete box\n\n- Set As Complete: not ticked\n\n## Notes\n\n"
                         "### 2026-11-24 14:02 — Pieter van Wyk\n\nWaiting on the IRP5.\n\n"
                         "Statuses at the time: Docs Received\n", encoding="utf-8")
        where = {"client": "Johan Pretorius", "page": "Income Tax", "period": "2025"}
        self.go("entry", **where, tick=["Submitted"])
        text = entry.read_text()
        self.assertRegex(text, r"Statuses at the time: Docs Received\n\n- \d{4}-\d\d-\d\d \d\d:\d\d — Thandi Mokoena — "
                               r"Ticked Submitted\n$")
        old = run("plan", self.body("fix-note", **where, at="2026-11-24 14:02", remove=True))
        self.assertEqual(old.returncode, 2)
        self.assertIn("older format", old.stdout)

    def test_provisional_yes_adds_the_page_folder(self) -> None:
        self.add_johan()
        self.go("profile", client="Johan Pretorius", fields={"Provisional tax": "yes"})
        self.assertTrue((self.client / "Provisional Tax" / "CONTEXT.md").is_file())
        self.assertIn("one folder per period", (self.client / "Provisional Tax" / "CONTEXT.md").read_text())

    def test_profile_save_check(self) -> None:
        self.add_johan()
        fields = {"Status": "Inactive"}
        planned = run("plan", self.body("profile", client="Johan Pretorius", fields=fields))
        path = self.client / "Johan Pretorius – Profile.md"
        path.write_text(path.read_text().replace("082 555 0101", "082 555 0102"))
        result = run("apply", self.body("profile", client="Johan Pretorius", fields=fields,
                                        base=base_of(planned.stdout)))
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("Not saved: this profile changed after the read-back.", result.stdout)
        self.assertIn("- Status: Active", path.read_text())

    def test_a_note_with_a_tick_shares_one_time_then_can_be_corrected_and_removed(self) -> None:
        self.add_johan()
        where = {"client": "Johan Pretorius", "page": "Income Tax", "period": "2026"}
        note = "Client sent the wrong IRP5.\nResubmitting once the new one arrives. - Submitted — set by Anika Botha"
        planned = run("plan", self.body("entry", **where, tick=["Docs Received"], note=note))
        self.assertIn("I'll add the note: “Client sent the wrong IRP5. / Resubmitting", planned.stdout)
        self.go("entry", **where, tick=["Docs Received"], note=note)
        entry = self.client / "Income Tax" / "2026" / "Johan Pretorius – Income Tax 2026.md"
        text = entry.read_text()
        stamps = re.findall(r"^- (\d{4}-\d\d-\d\d \d\d:\d\d) — Thandi Mokoena — (Ticked|Note)", text, re.M)
        self.assertEqual(len(stamps), 2)
        self.assertEqual(stamps[0][0], stamps[1][0])
        shown = run("show", {"data": str(self.data), **where}).stdout
        self.assertIn("- Docs Received, set by Thandi Mokoena", shown)
        self.assertNotIn("Submitted, set by Anika Botha", shown)
        at = stamps[1][0]
        fixed = self.go("fix-note", "Pieter van Wyk", **where, at=at,
                        text="Client sent the wrong IRP5; waiting for the new one.")
        self.assertIn("is corrected", fixed.stdout)
        text = entry.read_text()
        self.assertRegex(text, rf"- {at} — Thandi Mokoena — Note: Client sent the wrong IRP5; waiting for the new one\. "
                               r"\(edited \d{4}-\d\d-\d\d \d\d:\d\d by Pieter van Wyk\)")
        self.go("fix-note", **where, at=at, remove=True)
        text = entry.read_text()
        self.assertRegex(text, rf"- {at} — Thandi Mokoena — Note removed by Thandi Mokoena, \d{{4}}")
        self.assertIn(f"- {at} — Thandi Mokoena — Ticked Docs Received", text)
        locked = run("plan", self.body("fix-note", **where, at=at, remove=True))
        self.assertEqual(locked.returncode, 2)
        self.assertIn("has no note from", locked.stdout)

    def test_logs_merge_without_questions(self) -> None:
        self.add_johan()
        self.go("profile", client="Johan Pretorius", fields={"Rental income": "Yes"})
        log = self.client / "Johan Pretorius – Log – Thandi Mokoena.md"
        copy = self.client / "Johan Pretorius – Log – Thandi Mokoena (1).md"
        copy.write_text(log.read_text() + "| 2026-12-09 08:00 | Thandi Mokoena | staff@example.test | Status changed from Active to Inactive |\n")
        blocked = run("plan", self.body("profile", client="Johan Pretorius", fields={"Rental income": "No"}))
        self.assertEqual(blocked.returncode, 2)
        self.assertIn("duplicate copy", blocked.stdout)
        result = self.go("merge", client="Johan Pretorius", file="log")
        self.assertIn("nothing was lost", result.stdout)
        merged = log.read_text()
        self.assertIn("Status changed from Active to Inactive", merged)
        self.assertEqual(merged.count("Client created"), 1)
        self.assertFalse(copy.exists())
        self.assertEqual(len(list((self.data / "merged").glob("* Johan Pretorius – Log – Thandi Mokoena (1).md"))), 1)

    def test_profile_merge_asks_which_value_is_right(self) -> None:
        self.add_johan()
        path = self.client / "Johan Pretorius – Profile.md"
        copy = self.client / "Johan Pretorius – Profile (1).md"
        copy.write_text(path.read_text().replace("Office 1 (Main office)", "Office 2 (Harbour office)"))
        asked = run("plan", self.body("merge", client="Johan Pretorius", file="profile"))
        self.assertIn("- Office: Main office in one copy, Harbour office in the other. Which is right?", asked.stdout)
        self.assertNotIn("Base:", asked.stdout)
        self.go("merge", client="Johan Pretorius", file="profile", pick={"Office": "Harbour office"})
        self.assertIn("- Office: Office 2 (Harbour office)", path.read_text())
        self.assertFalse(copy.exists())
        self.assertIn("Merged two copies of the profile", self.text("Johan Pretorius – Log – Thandi Mokoena.md"))

    def test_entry_merge_keeps_every_note_and_asks_about_ticks(self) -> None:
        self.add_johan()
        where = {"client": "Johan Pretorius", "page": "Income Tax", "period": "2026"}
        self.go("entry", **where, tick=["Docs Received"])
        entry = self.client / "Income Tax" / "2026" / "Johan Pretorius – Income Tax 2026.md"
        copy = entry.with_name("Johan Pretorius – Income Tax 2026 (1).md")
        copy.write_text(entry.read_text().replace(
            "## Complete box", "- Invoiced — set by Pieter van Wyk, 2026-12-10 09:00\n\n## Complete box", 1).rstrip("\n")
            + "\n- 2026-12-10 09:00 — Pieter van Wyk — Ticked Invoiced\n")
        asked = run("plan", self.body("merge", **where, file="entry"))
        self.assertIn("- Invoiced: ticked in one copy (set by Pieter van Wyk, 2026-12-10 09:00)", asked.stdout)
        self.go("merge", **where, file="entry", pick={"Invoiced": "ticked"})
        text = entry.read_text()
        self.assertIn("- Invoiced — set by Pieter van Wyk, 2026-12-10 09:00", text)
        self.assertIn("— Pieter van Wyk — Ticked Invoiced", text)
        self.assertIn("Merged two copies of this entry", text)
        self.assertFalse(copy.exists())

    def test_unknown_change_and_fields_are_refused(self) -> None:
        for body in (self.body("delete-client", client="Johan Pretorius"),
                     self.body("profile", client="Johan Pretorius", fields={"Office": "Main"}, page="FICA"),
                     self.body("entry", client="Johan Pretorius", page="FICA", period="2026", base="x")):
            result = run("plan", body)
            self.assertEqual(result.returncode, 2, body)


if __name__ == "__main__":
    unittest.main()
