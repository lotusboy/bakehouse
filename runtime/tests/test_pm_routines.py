"""BK2 (built in BK25): the PM skill gives the PM a habit. A routine done by hand twice, or a step that slipped once,
becomes a script or hook that runs it and stops on failure, proposed to the owner with its cost and why it is safe;
the same for routing events (who is told, and when). It sits in section 4, "During a session", and the rule register
holds its sentence. Standard library only."""

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / "skills" / "pm" / "SKILL.md"
LEAD = "- **Turn a repeated routine into code that stops on failure.**"


def norm(s):
    return " ".join(s.split())


def section_4():
    text = SKILL.read_text(encoding="utf-8")
    return norm(text[text.index("## 4. During a session"):text.index("## 5. Closing a session")])


class PmRoutines(unittest.TestCase):
    def test_section_4_states_the_habit(self):
        s = section_4()
        self.assertEqual(s.count(LEAD), 1)
        habit = s[s.index(LEAD):].split(" - **")[0]
        for words in ("done by hand twice", "a step that slipped once", "is never left to memory",
                      "propose to the owner a script or hook that runs it and stops at the first failure",
                      "with its cost and why it is safe to run", "The same holds for routing events: who is told, "
                      "and when."):
            with self.subTest(words=words):
                self.assertIn(words, habit)

    def test_the_rule_register_holds_its_sentence(self):
        rules = json.loads((ROOT / "runtime" / "rules.json").read_text(encoding="utf-8"))["rules"]
        mine = [r for r in rules
                if r["file"] == "skills/pm/SKILL.md" and any(x.startswith(LEAD) for x in r["sentences"])]
        self.assertEqual(len(mine), 1)
        (sentence,) = mine[0]["sentences"]
        self.assertIn(norm(sentence), section_4())
        self.assertIn("stops at the first failure", sentence)


if __name__ == "__main__":
    unittest.main()
