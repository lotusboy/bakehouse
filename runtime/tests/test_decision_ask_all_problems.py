"""0.18.32: decision.sh ask names every flag problem in one error. Before, each refused alone, so a first ask with
several gaps took a retry per gap (a second project's STATUS 11 note 4). The first refusal keeps its own line and
gate, and adds "; also: <the other flags>". With one problem the line is exactly as before. The --recommendation and
--approves lines name the options given, since a recommendation must match one of them exactly.
Uses test_decision_ledger's fixture; only the tests defined here run from this file.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_decision_ledger import Ledger  # noqa: E402

BASE = ["ask", "--category", "spend", "--question", "Run it?"]


class AllProblems(Ledger):
    def refused(self, *args):
        p = self.run_(*BASE, *args, *self.grounded, ok=False)
        self.assertNotEqual(p.returncode, 0)
        self.assertNotIn("Traceback", p.stderr)
        self.assertFalse(self.decisions.exists() and self.decisions.read_text().strip())
        return p.stderr

    def test_several_gaps_are_named_in_one_error(self):
        err = self.refused("--option", "yes")
        self.assertTrue(err.startswith("decision: give at least two --option values (yes/no counts as two); also: "),
                        err)
        for flag in ("--recommendation", "--confidence (0-1)", "--evidence-kind (", "--evidence"):
            self.assertIn(flag, err)
        self.assertEqual(err.count("decision:"), 1)

    def test_one_gap_gives_the_line_as_before(self):
        err = self.refused("--option", "yes", "--option", "no", "--recommendation", "yes", "--confidence", "0.9",
                           "--evidence-kind", "measured")
        self.assertEqual(err, "decision: --evidence (a one-line pointer) is required\n")

    def test_a_recommendation_outside_the_options_names_them(self):
        err = self.refused("--option", "keep the long option text", "--option", "no", "--recommendation", "keep",
                           "--confidence", "0.9", "--evidence-kind", "measured", "--evidence", "WIP.md")
        self.assertIn("--recommendation must be one of the --option values: 'keep the long option text' | 'no'", err)


def load_tests(loader, tests, pattern):
    """Only this file's own tests: the fixture's module holds the other decision tests."""
    names = [n for n in AllProblems.__dict__ if n.startswith("test_")]
    return unittest.TestSuite(AllProblems(n) for n in sorted(names))


if __name__ == "__main__":
    unittest.main()
