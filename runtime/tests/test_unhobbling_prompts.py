"""BK28 (unhobbling round 2): the prompt texts the work order settles stay settled.
Standard library only: python3 -m unittest test_unhobbling_prompts"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent


def read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


def flat(rel):
    return " ".join(read(rel).split())


class NoShownBudget(unittest.TestCase):
    """(1) No brief template, skill or doc shows an agent a token or turn budget."""

    FILES = ("commands/change.md", "commands/refactor.md", "skills/pm/SKILL.md",
             "skills/dev-team/SKILL.md", "docs/PROJECT-TEAM.md", "agents/engineer.md")

    def test_no_template_carries_a_budget_field(self):
        for rel in self.FILES:
            text = read(rel)
            for shown in ("[PM: tokens]", "[PM: turns]", "Leave 15 turns", "token budget.", "turn budget."):
                self.assertNotIn(shown, text, f"{rel} still shows an agent a budget: {shown}")

    def test_the_pm_skill_no_longer_puts_the_cap_in_the_brief(self):
        self.assertNotIn("put that cap, not a larger number, in the brief", flat("skills/pm/SKILL.md"))
        self.assertIn("The brief shows the agent no turn or token budget", flat("skills/pm/SKILL.md"))


class TurnCaps(unittest.TestCase):
    """(2) Each capped agent type's maxTurns sits above its measured use (turns.json in BK28's record);
    effort stays high until its own measured item."""

    CAPS = {"architect": 120, "engineer": 300, "reviewer": 200, "design-author": 100, "design-reviewer": 80}

    def test_each_cap_and_effort(self):
        for name, cap in self.CAPS.items():
            front = read(f"agents/{name}.md").split("\n---\n", 1)[0]
            self.assertRegex(front, rf"(?m)^maxTurns: {cap}$", name)
            self.assertRegex(front, r"(?m)^effort: high$", name)


if __name__ == "__main__":
    unittest.main()
