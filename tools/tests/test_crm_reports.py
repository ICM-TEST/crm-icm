#!/usr/bin/env python3
import json
import re
import subprocess
import sys
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent.parent
CRM = REPO / "crm" / "crm.py"
TEAM = {"staff": ["Thandi Mokoena", "Pieter van Wyk"], "practitioners": ["Anika Botha", "Sipho Ndlovu"],
        "offices": ["Main office", "Harbour office"]}
CLIENTS = {
    "Anna Botes": {"Provisional tax": "Yes", "Office": "Main", "Practitioner": "Anika", "Client type": "Local IRP5"},
    "Ben Cele": {"Provisional tax": "No", "Office": "Harbour", "Practitioner": "Sipho", "Client type": "Crew Yachty"},
    "Carla Dube": {"Provisional tax": "Yes", "Office": "Main", "Practitioner": "Sipho", "Client type": "Local IRP5"},
    "Dawid Els": {"Provisional tax": "No", "Office": "Main", "Practitioner": "Anika", "Client type": "Non-Res"},
}


def run(command: str, body: dict) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, "-B", str(CRM), command], input=json.dumps(body, ensure_ascii=False),
                          capture_output=True, text=True)


class Text(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self.skip = False

    def handle_starttag(self, tag, attrs) -> None:
        self.skip = tag in ("style", "script")

    def handle_endtag(self, tag) -> None:
        self.skip = False

    def handle_data(self, data) -> None:
        if not self.skip and data.strip():
            self.parts.append(data.strip())


def words(html: str) -> str:
    parser = Text()
    parser.feed(html)
    return " | ".join(parser.parts)


class Reports(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name) / "CLAUDE WORKSPACE FILES"
        self.data.mkdir()
        run("setup", {"data": str(self.data), "user": "Ross Provider", **TEAM, "confirm": True})
        for name, fields in CLIENTS.items():
            self.go("new-client", client=name, fields={**fields, "Sign-up": "Existing"})
        self.go("entry", client="Anna Botes", page="Income Tax", period="2026", tick=["Docs Received", "Submitted"],
                note="Waiting on the medical certificate & <the IRP5>")
        self.go("entry", client="Anna Botes", page="Income Tax", period="2025", tick=["Invoiced"], complete=True)
        self.go("entry", client="Ben Cele", page="Income Tax", period="2026", tick=["Recon Sent"])
        self.go("entry", "Pieter van Wyk", client="Carla Dube", page="Income Tax", period="2026",
                tick=["Submitted", "Invoiced"], complete=True)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def go(self, change: str, user: str = "Thandi Mokoena", **fields) -> None:
        body = {"data": str(self.data), "user": user, "change": change, **fields}
        planned = run("plan", body)
        base = re.search(r"^Base: (\S+)$", planned.stdout, re.M).group(1)
        self.assertEqual(run("apply", {**body, "base": base}).returncode, 0)

    def report(self, **fields) -> str:
        result = run("report", {"data": str(self.data), "user": "Thandi Mokoena", **fields})
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertNotIn("{{", result.stdout)
        return result.stdout

    def test_status_report_counts_tiles_bars_and_rows(self) -> None:
        html = self.report(type="status", page="Income Tax", period="2026", status=["Submitted"])
        text = words(html)
        self.assertIn("Income Tax · 2026 · Submitted", text)
        self.assertIn("2 | of | 4 | clients in scope | 50%", text)
        self.assertIn("Set As Complete · 50%", text)
        self.assertIn("Not at Submitted · 50% of in scope", text)
        self.assertIn("Anika Botha | 1 / 2 · 50%", text)
        self.assertIn("Sipho Ndlovu | 1 / 2 · 50%", text)
        self.assertIn("Waiting on the medical certificate &amp; &lt;the IRP5&gt;", html)
        self.assertEqual(html.count('class="nm"'), 2)
        self.assertIn("<script>", html)

    def test_negative_status_and_office_filter_swap_the_office_bars(self) -> None:
        html = self.report(type="status", page="Income Tax", period="2026", status=["Submitted"], without=True,
                           where={"Office": "main"})
        text = words(html)
        self.assertIn("Income Tax · 2026 · Not at Submitted · Main office", text)
        self.assertIn("Office: Main office", text)
        self.assertIn("1 | of | 3 | clients in scope", text)
        self.assertIn("At Submitted", text)
        self.assertNotIn("By office", text)
        self.assertIn("By sign-up", text)
        self.assertIn("Dawid Els", text)

    def test_provisional_reports_only_count_provisional_clients(self) -> None:
        html = self.report(type="status", page="Provisional Tax", period="1st Provisional 2027", complete=False)
        self.assertIn("0 | of | 2 | clients in scope", words(html))
        self.assertIn("Provisional: Yes", html)

    def test_client_list_and_saving_a_copy(self) -> None:
        output = self.report(type="clients", where={"Practitioner": "anika"}, save=True)
        first, html = output.split("\n", 1)
        self.assertTrue(first.startswith("Saved as outputs/reports/"), first)
        self.assertIn("Anika Botha clients", words(html))
        self.assertNotIn("<script>", html)
        saved = (self.data / first.removeprefix("Saved as ")).read_text(encoding="utf-8")
        self.assertIn("| Anna Botes | Local IRP5 | Anika Botha | Main office | Yes | Existing |", saved)
        self.assertIn("| Dawid Els |", saved)
        self.assertTrue((self.data / "outputs" / "reports" / "CONTEXT.md").is_file())

    def test_history_lists_years_newest_first_with_what_is_left(self) -> None:
        text = words(self.report(type="history", client="Anna Botes"))
        self.assertLess(text.index("2026"), text.index("2025"))
        self.assertIn("Invoiced, Set As Complete", text)
        self.assertIn("Not ticked, though later steps are:", text)
        self.assertIn("Provisional Tax | nothing on file yet", text)
        self.assertIn("2 tax years · newest first", text)

    def test_page_years_places_each_client_at_its_furthest_step(self) -> None:
        html = self.report(type="page", page="Income Tax")
        text = words(html)
        self.assertIn("Income Tax · 2025, 2026", text)
        self.assertIn("3 of 4 clients started · 75%", text)
        self.assertIn("✓ Complete", text)
        self.assertIn('class="st side">Recon Sent', html)

    def test_card_shows_latest_year_and_not_provisional(self) -> None:
        result = run("card", {"data": str(self.data), "user": "Thandi Mokoena", "client": "Ben Cele"})
        text = words(result.stdout)
        self.assertIn("Ben Cele", text)
        self.assertIn("Recon Sent", text)
        self.assertIn("Not provisional", text)
        self.assertIn("Harbour office", text)

    def test_activity_joins_entries_and_profile_log_newest_first(self) -> None:
        self.go("profile", client="Anna Botes", fields={"Email": "anna@example.com"})
        result = run("activity", {"data": str(self.data), "client": "Anna Botes"})
        lines = result.stdout.splitlines()
        self.assertIn("newest first", lines[0])
        self.assertTrue(any("Income Tax 2025 — Set As Complete" in line for line in lines))
        self.assertTrue(any("Profile — Email set to anna@example.com" in line for line in lines))
        self.assertTrue(any("Note: Waiting on the medical certificate" in line for line in lines))
        stamps = [line[2:18] for line in lines[1:]]
        self.assertEqual(stamps, sorted(stamps, reverse=True))

    def test_refusals(self) -> None:
        base = {"data": str(self.data), "user": "Thandi Mokoena"}
        self.assertEqual(run("report", {**base, "type": "status", "page": "Income Tax"}).returncode, 2)
        self.assertEqual(run("report", {**base, "type": "status", "page": "Income Tax", "period": "2026",
                                        "status": ["Flying"]}).returncode, 2)
        self.assertEqual(run("report", {**base, "type": "clients", "page": "FICA"}).returncode, 2)
        self.assertEqual(run("report", {**base, "type": "weekly"}).returncode, 2)
        self.assertEqual(run("card", {**base, "client": "Nobody Here"}).returncode, 2)


if __name__ == "__main__":
    unittest.main()
