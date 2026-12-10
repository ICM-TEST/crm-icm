#!/usr/bin/env python3
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent.parent
GIT_USER = ["-c", "user.name=Test", "-c", "user.email=test@example.test"]


def git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *GIT_USER, *args], cwd=repo, check=True, capture_output=True)


class Deploy(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.repo = base / "repo"
        ignore = shutil.ignore_patterns("__pycache__", ".DS_Store")
        for part in ("workspace", "crm"):
            shutil.copytree(REPO / part, self.repo / part, ignore=ignore)
        (self.repo / "tools").mkdir()
        shutil.copy(REPO / "tools" / "deploy.py", self.repo / "tools" / "deploy.py")
        git(self.repo, "init", "-q")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "release")
        git(self.repo, "tag", "v9.9.9")
        self.target = base / "Shared drives" / "CRM System"
        self.target.mkdir(parents=True)
        self.data = base / "Shared drives" / "CLAUDE WORKSPACE FILES"
        (self.data / "lists").mkdir(parents=True)
        (self.data / "lists" / "names.md").write_text("| Staff 1 | Thandi Mokoena |\n", encoding="utf-8")
        (self.data / "clients" / "Johan Pretorius").mkdir(parents=True)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def deploy(self, *extra: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run([sys.executable, "-B", str(self.repo / "tools" / "deploy.py"), *extra],
                              capture_output=True, text=True)

    def run_deployed(self) -> subprocess.CompletedProcess[str]:
        return subprocess.run([sys.executable, "-B", str(self.target / "crm" / "crm.py"), "find-client"],
                              input=json.dumps({"data": str(self.data), "name": "Johan Pretorius"}),
                              capture_output=True, text=True)

    def test_deploy_copies_the_release_exactly_and_the_tool_runs(self) -> None:
        result = self.deploy("--to", str(self.target))
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("Deployed v9.9.9", result.stdout)
        manifest = (self.target / "deployed.md").read_text(encoding="utf-8")
        rows = dict(re.findall(r"\| `([^`]+)` \| ([0-9a-f]{64}) \|", manifest))
        released = subprocess.run(["git", "ls-files"], cwd=self.repo, capture_output=True, text=True).stdout.split()
        self.assertEqual(sorted(rows), sorted(f for f in released if f.startswith(("workspace/", "crm/"))))
        for name, digest in rows.items():
            self.assertEqual(hashlib.sha256((self.target / name).read_bytes()).hexdigest(), digest, name)
        self.assertFalse((self.target / "tools").exists())
        ran = self.run_deployed()
        self.assertEqual(ran.returncode, 0, ran.stdout)
        self.assertIn("Found: Johan Pretorius", ran.stdout)
        self.assertFalse(any(self.target.rglob("__pycache__")))
        version = subprocess.run([sys.executable, "-B", str(self.target / "crm" / "crm.py"), "version"],
                                 input="{}", capture_output=True, text=True)
        self.assertEqual(version.returncode, 0, version.stdout)
        self.assertRegex(version.stdout, rf"deployed .+\. All {len(rows)} system files match their fingerprints\.")

    def test_a_changed_or_half_synced_file_stops_the_tool(self) -> None:
        self.deploy("--to", str(self.target))
        rule = self.target / "workspace" / "CLAUDE.md"
        rule.write_text(rule.read_text(encoding="utf-8") + "\nedited\n", encoding="utf-8")
        ran = self.run_deployed()
        self.assertEqual(ran.returncode, 3)
        self.assertIn("The system is updating", ran.stdout)
        (self.target / "deployed.md").unlink()
        self.assertEqual(self.run_deployed().returncode, 3)

    def test_deploying_again_repairs_and_removes_stale_files(self) -> None:
        self.deploy("--to", str(self.target))
        stale = self.target / "workspace" / "skills" / "old-skill.md"
        stale.write_text("old\n", encoding="utf-8")
        (self.target / "crm" / "rules.py").write_text("broken\n", encoding="utf-8")
        result = self.deploy("--to", str(self.target))
        self.assertIn("1 written", result.stdout)
        self.assertIn("1 removed", result.stdout)
        self.assertFalse(stale.exists())
        self.assertEqual(self.run_deployed().returncode, 0)
        again = self.deploy("--to", str(self.target))
        self.assertIn(" 0 written", again.stdout)
        self.assertIn("0 removed", again.stdout)

    def test_a_new_release_replaces_the_old_one(self) -> None:
        self.deploy("--to", str(self.target))
        version = self.repo / "workspace" / "version.md"
        version.write_text(re.sub(r"(?m)^version: .*$", "version: 9.9.10", version.read_text(encoding="utf-8")),
                           encoding="utf-8")
        git(self.repo, "commit", "-q", "-am", "next")
        git(self.repo, "tag", "v9.9.10")
        result = self.deploy("--to", str(self.target))
        self.assertIn("Deployed v9.9.10 (version 9.9.10)", result.stdout)
        self.assertIn("- Version: 9.9.10", (self.target / "deployed.md").read_text(encoding="utf-8"))
        self.assertEqual(self.run_deployed().returncode, 0)

    def test_refuses_the_wrong_folder(self) -> None:
        other = Path(self.tmp.name) / "Other"
        other.mkdir()
        for target in (str(other), "CRM System", str(self.data)):
            result = self.deploy("--to", target)
            self.assertEqual(result.returncode, 1, target)
            self.assertTrue(result.stdout.startswith("Refused: "))
        self.assertEqual(list(other.iterdir()), [])
        self.assertFalse((self.data / "crm").exists())
        self.assertEqual(self.deploy("--to", str(self.target), "--ref", "v0.0.1").returncode, 1)


if __name__ == "__main__":
    unittest.main()
