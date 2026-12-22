import json
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
check = runpy.run_path(str(ROOT / "setup/check.py"))["check"]


class Foundation(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=ROOT, prefix=".audit-")
        self.addCleanup(temp.cleanup)
        self.copy = Path(temp.name) / "Moved CricBench"
        for name in ("README.md", "AGENTS.md", "CLAUDE.md", "GEMINI.md",
                     "VERSION", "requirements.txt", "config/project.json",
                     "setup/check.py", "instructions/core.md", "docs/baseline.md",
                     "docs/roadmap.md"):
            target = self.copy / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / name, target)
        for name in ("skills", "semantic_layer", "engine", "pipelines", "examples",
                     "data", "references", "outputs", "tests"):
            (self.copy / name).mkdir()
        self.config = self.copy / "config/project.json"

    def test_relocated_checkout(self):
        subprocess.run([sys.executable, "-B", str(self.copy / "setup/check.py")],
                       cwd=self.copy.parent, check=True, capture_output=True)
        for path in check(self.copy)[1]:
            self.assertIn(self.copy.resolve(), path.parents)

    def test_invalid_paths(self):
        cfg = json.loads(self.config.read_text())
        for value in ("../other", "/tmp/data", "C:/data", "data/releases", "data"):
            with self.subTest(value=value):
                cfg["paths"]["sources"] = value
                self.config.write_text(json.dumps(cfg))
                with self.assertRaises(ValueError):
                    check(self.copy)

    def test_global_missing_metadata_is_nonblocking(self):
        policy = json.loads(self.config.read_text())["coverage"]
        self.assertTrue(policy["report_all_competitions"])
        self.assertFalse(policy["missing_metadata_blocks_release"])

    def test_universal_enrichment(self):
        policy = json.loads(self.config.read_text())["coverage"]["player_enrichment"]
        self.assertEqual(policy["scope"], "all_players")
        self.assertEqual(policy["priority_applies_to"], "follow_up_only")
        self.assertTrue(policy["report_all_missing_fields"])
        self.assertTrue({"batting_hand", "bowling_arm", "bowling_style",
                         "country", "birth_date", "playing_role"}.issubset(policy["fields"]))

        self.assertNotIn("auction_role", policy["fields"])

    def test_shared_instructions(self):
        for name in ("AGENTS.md", "CLAUDE.md", "GEMINI.md"):
            self.assertIn("instructions/core.md", (self.copy / name).read_text())

    def test_refresh_policy(self):
        policy = json.loads(self.config.read_text())["refresh_policy"]
        self.assertEqual(set(policy["regular"]), {"cricsheet", "espn"})
        self.assertEqual(policy["manual_recovery_only"], ["cricmetric"])
        self.assertEqual(policy["annual_on_request"], ["ipl_auction"])
        self.assertEqual(policy["targeted_on_request"], ["tracking"])
