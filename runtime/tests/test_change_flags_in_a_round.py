"""0.18.9, from the second project: inside a fix round, a question that proposes the architect check could not
carry --architect-option: the refusal said the altitude flags go "with --change (or --fix-round)", and --fix-round
is refused inside a round already opened. Inside a round --change carries them; the refusal now says so, and an ask
with --change inside a round takes --architect-option.
Uses test_answer_options' scratch project; only the tests defined here run from this file.
"""

import unittest

import test_answer_options as ao


class ChangeFlagsInARound(ao.AnswerOptions):
    def base(self, *extra):
        return self.run_("ask", "--category", "process", "--question", "Check the area with the architect first?",
                         "--option", "architect", "--option", "go on", "--recommendation", "architect",
                         "--confidence", "0.9", "--evidence-kind", "measured", "--evidence", "WIP.md",
                         *self.grounded, "--task", "W-1", *extra, ok=False)

    def test_the_refusal_says_change_carries_the_flags_inside_a_round(self):
        p = self.base("--architect-option", "architect")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("inside a round, give --change; --fix-round only opens a round", p.stderr)

    def test_change_inside_a_round_takes_the_architect_option(self):
        opened = self.base("--fix-round", "1", "--upstream", "the upstream writer drops the column order",
                           "--layer", "in", "--owners", "1", "--area", "reader")
        self.assertEqual(opened.returncode, 0, opened.stderr)
        p = self.base("--change", "--layer", "out", "--owners", "1", "--area", "isolation",
                      "--architect-option", "architect")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)


def load_tests(loader, tests, pattern):
    """Only this file's own tests."""
    names = [n for n in ChangeFlagsInARound.__dict__ if n.startswith("test_")]
    return unittest.TestSuite(ChangeFlagsInARound(n) for n in sorted(names))


if __name__ == "__main__":
    unittest.main()
