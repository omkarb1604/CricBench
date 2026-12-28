"""Check that a code-only checkout exposes the same workflows to each reader."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAMES = set("analyze players auction diagnose refresh cricmetric-refresh deep-dive "
            "visualize create-site hawkeye-data-seek tracking-fixtures".split())


class Skills(unittest.TestCase):
    def test_entry_points(self):
        for entry in ("AGENTS.md", "CLAUDE.md", "GEMINI.md"):
            text = (ROOT / entry).read_text()
            for target in ("instructions/core.md", "skills/README.md"):
                self.assertIn(f"({target})", text)
                self.assertTrue((ROOT / target).is_file())
        index = ROOT / "skills/README.md"
        routes = re.findall(r"\[([\w-]+)\]\(([^)]+)\)", index.read_text())
        self.assertEqual(len(routes), len(NAMES))
        self.assertEqual({name for name, _ in routes}, NAMES)
        for name, link in routes:
            path = (index.parent / link).resolve(strict=True)
            self.assertEqual(path, ROOT / ".agents/skills" / name / "SKILL.md")

    def test_native_routes(self):
        descriptions = set()
        for base in (".agents", ".claude"):
            skills = ROOT / base / "skills"
            self.assertEqual({p.parent.name for p in skills.glob("*/SKILL.md")}, NAMES)
        for name in NAMES:
            path = Path(".agents/skills") / name / "SKILL.md"
            source = (ROOT / path).read_text()
            claude = (ROOT / ".claude/skills" / name / "SKILL.md").read_text()
            self.assertIn(str(path.as_posix()), claude)
            head, body = source.split("\n---\n", 1)
            self.assertEqual(head, claude.split("\n---\n", 1)[0])
            self.assertTrue(head.startswith(f"---\nname: {name}\ndescription: "))
            descriptions.add(head.split("description: ")[1])
            self.assertTrue(body.strip())
            for file in re.findall(r"\b(?:docs|instructions)/[\w-]+\.md", body):
                self.assertTrue((ROOT / file).is_file(), file)
            for module in re.findall(r"python -B -m ([\w.]+\w)", body):
                p = ROOT.joinpath(*module.split("."))
                self.assertTrue((p / "__main__.py").is_file() or p.with_suffix(".py").is_file(), module)
            self.assertNotRegex(source+claude, r"/Users/|/home/|[A-Z]:\\|\.\./|\[TODO")
        self.assertEqual(len(descriptions),len(NAMES))
