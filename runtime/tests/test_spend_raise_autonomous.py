"""0.18.31: a wave raise named an autonomous decision and was refused with "has no answer yet", which can never
change: an autonomous decision is the PM's own and takes no answer (a first-project report: the wave closed at 104%
with no raise on record). The raise still needs the owner's answered decision; the refusal now says the decision
was autonomous and names the route: ask the owner, record the answer, raise with that decision.
Uses test_spend_and_save_report's fixture; only the tests defined here run from this file.
"""

import json
import unittest

import test_spend_and_save_report as sr

AUTO_ID, OPEN_ID = "d20261204-bbbbb1", "d20261204-bbbbb2"


class RaiseAutonomous(sr.Spend):
    def setUp(self):
        super().setUp()
        led = self.records / "decisions" / "ledger.jsonl"
        led.parent.mkdir(parents=True, exist_ok=True)
        rows = [{"kind": "ask", "id": did, "ts": "2026-12-04T10:00:00+00:00", "stream": "repo", "category": "spend",
                 "question": "raise the wave?", "options": ["raise", "keep"], "recommendation": "raise",
                 "confidence": 0.9, "blind": False, "autonomous": auto, "approves": "raise"}
                for did, auto in ((AUTO_ID, True), (OPEN_ID, False))]
        led.write_text("".join(json.dumps(r) + "\n" for r in rows))
        self.run_("wave", "open", "w1", "--ceiling", "1000")

    def test_an_autonomous_decision_is_refused_naming_the_route(self):
        p = self.run_("wave", "raise", "w1", "--ceiling", "2000", "--decision", AUTO_ID, ok=False)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn(f"decision {AUTO_ID} was decided autonomously", p.stderr)
        self.assertIn("a raise needs the owner's answer", p.stderr)
        self.assertIn("decision.sh ask", p.stderr)
        self.assertIn("without --autonomous", p.stderr)
        self.assertNotIn("has no answer yet", p.stderr)
        self.assertNotIn("wave-raise", self.spent.read_text())

    def test_an_asked_decision_with_no_answer_yet_keeps_its_line(self):
        p = self.run_("wave", "raise", "w1", "--ceiling", "2000", "--decision", OPEN_ID, ok=False)
        self.assertIn(f"decision {OPEN_ID} has no answer yet", p.stderr)


def load_tests(loader, tests, pattern):
    """Only this file's own tests: the fixture's module holds the other spend tests."""
    names = [n for n in RaiseAutonomous.__dict__ if n.startswith("test_")]
    return unittest.TestSuite(RaiseAutonomous(n) for n in sorted(names))


if __name__ == "__main__":
    unittest.main()
