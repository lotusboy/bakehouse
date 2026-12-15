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

    def test_no_doc_gives_the_prediction_rule_with_no_mode_exception(self):  # BK39 review F6
        team = " ".join((ROOT / "docs/PROJECT-TEAM.md").read_text().split())
        self.assertNotIn("the prediction and its seal, and the close checks are never dropped. ", team)
        self.assertIn("approving option names the mode", team)
        change = (ROOT / "commands/change.md").read_text()
        gate = change[change.index("Gate (predicted moves): every gate in"):]
        gate = " ".join(gate[:gate.index("Before your first edit")].split())
        self.assertIn("predictions off", gate)


if __name__ == "__main__":
    unittest.main()
