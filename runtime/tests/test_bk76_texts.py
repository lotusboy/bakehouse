"""BK76 step 7: the four texts say how a role's model and effort are set, in the words the work order names.

Each says the formula's `pm` forms, the `effort` key's ladder, "the session that dispatches" where it means the base,
how to lower the whole team and how to pin one role, the view `bakehouse roles`, and Claude Code 2.1.292 as the least
version for a dispatch's effort. docs/TOOLS.md lists the command and the three new scripts as it lists the others.
The rule register's own test (test_rules_register.py) holds the new rule sentence of the PM skill.
"""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TEXTS = ("skills/pm/SKILL.md", "skills/dev-team/SKILL.md", "docs/PROJECT-TEAM.md", "docs/TOOLS.md")
RULE = "Never type a model or an effort on a dispatch to move the team: the hook overwrites both."


def flat(rel):
    return " ".join((ROOT / rel).read_text(encoding="utf-8").split())


class Texts(unittest.TestCase):
    def test_each_text_says_the_formula_the_base_the_view_and_the_least_version(self):
        for rel in TEXTS:
            for said in ("the session that dispatches", "`pm-N`", "`pm+N`", "low, medium, high, xhigh, max",
                         "`bakehouse roles", "2.1.292 or later"):
                with self.subTest(text=rel, said=said):
                    self.assertIn(said, flat(rel))

    def test_the_three_that_tell_a_pm_what_to_do_say_how_to_lower_the_team_and_how_to_pin_a_role(self):
        for rel in TEXTS[:3]:
            with self.subTest(text=rel):
                self.assertIn("To lower the whole team, lower the model or the effort of the session that dispatches",
                              flat(rel))
                self.assertIn("To pin one role, write a fixed name for it in the binding's `roles`", flat(rel))

    def test_the_pm_skill_and_the_docs_name_the_session_start_line_and_when_a_message_prints(self):
        self.assertIn("The session start prints one line that says what the team follows.", flat(TEXTS[0]))
        self.assertIn("A dispatch prints a message only when the session that dispatches is lowered (its model below "
                      "opus or its effort below high)", flat(TEXTS[0]))
        self.assertIn("At a session start, for the PM role, one line says what the team follows", flat(TEXTS[2]))
        self.assertIn("A dispatch prints a message only when the session that dispatches is lowered (its model below "
                      "opus or its effort below high), or when no source gave its model or its effort.",
                      flat(TEXTS[2]))

    def test_no_text_still_says_the_expert_role_is_pinned_or_names_the_measured_version_as_the_least(self):
        self.assertNotIn("pins it: the shipped `expert` role does", flat(TEXTS[1]))
        self.assertNotIn("2.1.330", flat(TEXTS[1]))

    def test_tools_lists_the_command_and_the_three_scripts(self):
        tools = (ROOT / "docs" / "TOOLS.md").read_text(encoding="utf-8")
        for row in ("| `bakehouse roles [--pm-model M] [--pm-effort E] [--json]` |", "| `role_levels.py` |",
                    "| `pm_base.py` |", "| `bakehouse_roles.py` |"):
            with self.subTest(row=row):
                self.assertIn("\n" + row, tools)

    def test_the_new_rule_sentence_is_in_the_pm_skill_and_in_the_register_with_a_test_that_loads(self):
        self.assertIn(RULE, flat(TEXTS[0]))
        rules = json.loads((ROOT / "runtime" / "rules.json").read_text(encoding="utf-8"))["rules"]
        entry = next(e for e in rules if RULE in e["sentences"])
        self.assertEqual((entry["id"], entry["file"], entry["enforcer"]), ("pm-41", TEXTS[0], "code"))
        module, cls, test = entry["proof"].split(".")
        self.assertTrue(callable(getattr(getattr(__import__(module), cls), test)))

    def test_preflight_says_in_its_own_text_and_in_the_docs_that_check_5_names_an_ignored_value(self):
        own = " ".join((ROOT / "runtime" / "team-preflight.py").read_text(encoding="utf-8").split())
        self.assertIn("5 every role the job dispatches resolves (a `model` or `effort` in a role table that is "
                      "neither a ladder word nor a `pm` form is named in a note, never a failure", own)
        self.assertIn("A `model` or an `effort` in a role table that is neither a ladder word nor a `pm` form is "
                      "named in a note, and is not a failure", flat(TEXTS[2]))


if __name__ == "__main__":
    unittest.main()
