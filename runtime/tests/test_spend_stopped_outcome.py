"""0.18.29: spend.sh record takes --outcome stopped, for an agent stopped at its stop line with part of its work
done. A first project recorded two such agents as "worse", which reads as a bad result when the work was right but
unfinished. A stopped run gets a lesson stub in TOOLS.md, as worse does: the brief did not fit its line.
Uses test_spend_and_save_report's fixture; only the tests defined here run from this file.
"""

import json
import unittest

import test_spend_and_save_report as sr


class StoppedOutcome(sr.Spend):
    def test_stopped_is_recorded_and_gets_a_lesson_stub(self):
        tools = self.records / "TOOLS.md"
        tools.write_text("# TOOLS\n")
        p = self.rec("s1", 10000, "--why", "w", "--predicted", "all 6 steps", "--predicted-tokens", "10000",
                     "--result", "4 of 6 steps, stopped at its line", "--outcome", "stopped")
        self.assertIn("lesson stub added for s1 (stopped)", p.stdout)
        row = [json.loads(x) for x in self.spent.read_text().splitlines() if x.strip()][-1]
        self.assertEqual((row["agent"], row["outcome"]), ("s1", "stopped"))
        text = tools.read_text()
        self.assertIn("4 of 6 steps, stopped at its line", text)
        self.assertIn("outcome stopped", text)

    def test_an_unknown_outcome_is_still_refused_and_the_four_stay(self):
        self.assertNotEqual(self.rec("s2", 100, "--outcome", "halted", ok=False).returncode, 0)
        for o in ("as-predicted", "better", "worse", "failed"):
            with self.subTest(outcome=o):
                self.rec(f"k-{o}", 100, "--why", "w", "--predicted", "p", "--predicted-tokens", "100",
                         "--result", "r", "--outcome", o)


def load_tests(loader, tests, pattern):
    """Only this file's own tests: the fixture's module holds the other spend tests."""
    names = [n for n in StoppedOutcome.__dict__ if n.startswith("test_")]
    return unittest.TestSuite(StoppedOutcome(n) for n in sorted(names))


if __name__ == "__main__":
    unittest.main()
