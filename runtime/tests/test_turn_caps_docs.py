"""0.18.41: docs/PROJECT-TEAM.md "Turn caps" names every agent type with no maxTurns, and only those, so the
turn-cap note's "of cap <M>" is never asked of an agent type that has no cap.
Standard library only: python3 -m unittest test_turn_caps_docs"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent


def frontmatter(path):
    text = path.read_text()
    m = re.match(r"---\n(.*?)\n---\n", text, re.S)
    return m.group(1) if m else ""


def uncapped_agents():
    return sorted(p.stem for p in (ROOT / "agents").glob("*.md")
                  if not re.search(r"^maxTurns:\s*\d+\s*$", frontmatter(p), re.M))


def turn_caps_section():
    text = (ROOT / "docs" / "PROJECT-TEAM.md").read_text()
    m = re.search(r"^### Turn caps\n(.*?)(?=^### )", text, re.S | re.M)
    return m.group(1) if m else ""


class TurnCapsDocs(unittest.TestCase):
    def test_there_are_uncapped_agent_types(self):
        self.assertTrue(uncapped_agents(), "no agent type without maxTurns: drop the uncapped line and this test")

    def test_the_section_names_exactly_the_uncapped_agent_types(self):
        m = re.search(r"Agent types with no `maxTurns`: ([^.]*)\.", turn_caps_section().replace("\n", " "))
        self.assertIsNotNone(m, 'the Turn caps section has no line "Agent types with no `maxTurns`: ..."')
        named = sorted(re.findall(r"`([a-z-]+)`", m.group(1)))
        self.assertEqual(named, uncapped_agents())

    def test_an_uncapped_stop_is_recorded_as_stopped_not_turn_cap(self):
        section = turn_caps_section().replace("\n", " ")
        self.assertIn("outcome `stopped`", section)


if __name__ == "__main__":
    unittest.main()
