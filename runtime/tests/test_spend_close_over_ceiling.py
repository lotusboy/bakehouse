"""0.18.40: a wave closed over its ceiling with no word on record (a first-project build closed at 219% with no raise).
Nothing in bakehouse refused spend over a ceiling: record printed STOP, close printed the percent. Now closing a
wave whose spend is over its ceiling needs --decision: an owner's answered decision accepting the overrun, checked
as a raise's is, and recorded on the wave-close event. Without it the close is refused (gate spend:over-ceiling).
A wave at or under its ceiling closes as before.
Uses test_spend_and_save_report's fixture; only the tests defined here run from this file.
"""

import json
import unittest

import test_spend_and_save_report as sr

OK_ID, ASSUMED_ID, AUTO_ID = "d20261204-ccccc1", "d20261204-ccccc2", "d20261204-ccccc3"


class CloseOverCeiling(sr.Spend):
    def setUp(self):
        super().setUp()
        led = self.records / "decisions" / "ledger.jsonl"
        led.parent.mkdir(parents=True, exist_ok=True)
        rows = []
        for did, answer, auto in ((OK_ID, {"choice": "accept", "agreed": True}, False),
                                  (ASSUMED_ID, {"choice": "accept", "agreed": True, "assumed": True}, False),
                                  (AUTO_ID, None, True)):
            rows.append({"kind": "ask", "id": did, "ts": "2026-12-04T10:00:00+00:00", "stream": "repo",
                         "category": "spend", "question": "accept the overrun?", "options": ["accept", "no"],
                         "recommendation": "accept", "confidence": 0.9, "blind": False, "autonomous": auto,
                         "approves": "accept"})
            if answer:
                rows.append({"kind": "answer", "id": did, "ts": "2026-12-04T10:05:00+00:00", **answer})
        led.write_text("".join(json.dumps(r) + "\n" for r in rows))
        self.run_("wave", "open", "w1", "--ceiling", "1000")

    def events(self):
        return [json.loads(x) for x in self.spent.read_text().splitlines() if x.strip()]

    def test_over_the_ceiling_a_close_with_no_decision_is_refused(self):
        self.rec("e1", 2190)
        p = self.run_("wave", "close", "w1", ok=False)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("spent 2,190 of its 1,000 ceiling (219%)", p.stderr)
        self.assertIn("--decision", p.stderr)
        self.assertNotIn("wave-close", [e.get("event") for e in self.events()])
        self.assertIn("spend:over-ceiling", self.ops.read_text())

    def test_an_owners_decision_closes_it_and_is_recorded(self):
        self.rec("e1", 2190)
        p = self.run_("wave", "close", "w1", "--decision", OK_ID)
        self.assertIn("decision d20261204-ccccc1", p.stdout)
        last = self.events()[-1]
        self.assertEqual((last["event"], last["wave"], last.get("decision")), ("wave-close", "w1", OK_ID))

    def test_an_assumed_or_autonomous_decision_does_not_close_it(self):
        self.rec("e1", 2190)
        for did in (ASSUMED_ID, AUTO_ID):
            with self.subTest(did=did):
                p = self.run_("wave", "close", "w1", "--decision", did, ok=False)
                self.assertNotEqual(p.returncode, 0)
        self.assertNotIn("wave-close", [e.get("event") for e in self.events()])

    def test_a_decision_used_by_a_raise_does_not_close_it_too(self):
        self.rec("e1", 900)
        self.run_("wave", "raise", "w1", "--ceiling", "1500", "--decision", OK_ID)
        self.rec("e1", 2190, "--correct")
        p = self.run_("wave", "close", "w1", "--decision", OK_ID, ok=False)
        self.assertIn("already approved", p.stderr)

    def test_at_or_under_the_ceiling_it_closes_as_before(self):
        self.rec("e1", 1000)
        p = self.run_("wave", "close", "w1")
        self.assertIn("spent 1,000 of 1,000 (100%)", p.stdout)


def load_tests(loader, tests, pattern):
    """Only this file's own tests: the fixture's module holds the other spend tests."""
    names = [n for n in CloseOverCeiling.__dict__ if n.startswith("test_")]
    return unittest.TestSuite(CloseOverCeiling(n) for n in sorted(names))


if __name__ == "__main__":
    unittest.main()
