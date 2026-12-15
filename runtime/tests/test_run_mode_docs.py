"""BK39 (9): the PM skill, change.md, PROJECT-TEAM.md and PREDICT-GATE.md say that a gate is lowered only through the
running mode, by the owner, recorded, and that no mode lowers the floor (run_mode.FLOOR, every item named).
Standard library only."""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "runtime"))
import run_mode  # noqa: E402

FILES = ("skills/pm/SKILL.md", "commands/change.md", "docs/PROJECT-TEAM.md", "docs/PREDICT-GATE.md")


class Docs(unittest.TestCase):
    def test_each_file_says_the_mode_rule_and_the_floor(self):
        for f in FILES:
            with self.subTest(file=f):
                text = " ".join((ROOT / f).read_text().split())
                self.assertIn("lowered only through", text)
                self.assertIn("bakehouse mode", text)
                self.assertIn("owner", text)
                self.assertIn("no mode lowers the floor", text.lower())
                self.assertIn(", ".join(run_mode.FLOOR), text)


if __name__ == "__main__":
    unittest.main()
