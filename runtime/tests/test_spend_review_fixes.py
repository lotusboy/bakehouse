"""0.18.42 (review of v0.18.34, group 6):
D1: a decision asked with no --approves approved a raise (and, since 0.18.40, an over-ceiling close) on any agreed
answer, so agreeing to "keep" approved a raise. Now the ask must name the approving option (--approves); a plain
ask approves neither, whatever its answer.
D2: a lower --correct with no --wave moved the agent's whole spend into the open wave. Now a correction to a total
under the agent's recorded total, with no --wave, keeps the wave of the row it corrects (the same total still moves:
a wrong wave put right). A higher total (a
continued agent) still puts what it added in the open wave.
Uses test_spend_and_save_report's fixture; only the tests defined here run from this file.
"""

import json
import unittest

import test_spend_and_save_report as sr

APPROVES_ID, PLAIN_ID = "d20261204-ddddd1", "d20261204-ddddd2"


class ReviewFixes(sr.Spend):
    def setUp(self):
        super().setUp()
        led = self.records / "decisions" / "ledger.jsonl"
        led.parent.mkdir(parents=True, exist_ok=True)
        rows = []
        for did, approves in ((APPROVES_ID, "raise"), (PLAIN_ID, None)):
            rows.append({"kind": "ask", "id": did, "ts": "2026-12-04T10:00:00+00:00", "stream": "repo",
                         "category": "spend", "question": "raise the wave?", "options": ["raise", "keep"],
                         "recommendation": "raise", "confidence": 0.9, "blind": False, "autonomous": False,
                         **({"approves": approves} if approves else {})})
            rows.append({"kind": "answer", "id": did, "ts": "2026-12-04T10:05:00+00:00", "choice": "keep",
                         "agreed": True} if did == PLAIN_ID else
                        {"kind": "answer", "id": did, "ts": "2026-12-04T10:05:00+00:00", "choice": "raise",
                         "agreed": True})
        led.write_text("".join(json.dumps(r) + "\n" for r in rows))
        self.run_("wave", "open", "w1", "--ceiling", "1000")

    def events(self):
        return [json.loads(x) for x in self.spent.read_text().splitlines() if x.strip()]

    def test_d1_a_plain_ask_answered_keep_does_not_approve_a_raise(self):
        p = self.run_("wave", "raise", "w1", "--ceiling", "2000", "--decision", PLAIN_ID, ok=False)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("--approves", p.stderr)
        self.assertNotIn("wave-raise", [e.get("event") for e in self.events()])

    def test_d1_a_plain_ask_does_not_approve_an_over_ceiling_close(self):
        self.rec("e1", 1500)
        p = self.run_("wave", "close", "w1", "--decision", PLAIN_ID, ok=False)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("--approves", p.stderr)
        self.assertNotIn("wave-close", [e.get("event") for e in self.events()])

    def test_d1_an_ask_with_its_approving_option_chosen_still_approves(self):
        self.run_("wave", "raise", "w1", "--ceiling", "2000", "--decision", APPROVES_ID)
        self.assertEqual(self.events()[-1].get("decision"), APPROVES_ID)

    def test_d2_a_lower_correction_keeps_its_wave(self):
        self.rec("e1", 800)
        self.run_("wave", "close", "w1")
        self.run_("wave", "open", "w2", "--ceiling", "1000")
        self.rec("e1", 600, "--correct")
        self.assertEqual(self.events()[-1]["wave"], "w1")
        st = json.loads(self.run_("status", "--all", "--json").stdout)
        spent = {w["wave"]: w["spent"] for w in (st if isinstance(st, list) else st["waves"])}
        self.assertEqual((spent.get("w1"), spent.get("w2", 0)), (600, 0))

    def test_d2_a_higher_correction_puts_what_it_added_in_the_open_wave(self):
        self.rec("e1", 800)
        self.run_("wave", "close", "w1")
        self.run_("wave", "open", "w2", "--ceiling", "1000")
        self.rec("e1", 1100, "--correct")
        self.assertEqual(self.events()[-1]["wave"], "w2")
        st = json.loads(self.run_("status", "--all", "--json").stdout)
        spent = {w["wave"]: w["spent"] for w in (st if isinstance(st, list) else st["waves"])}
        self.assertEqual((spent.get("w1"), spent.get("w2")), (800, 300))


def load_tests(loader, tests, pattern):
    """Only this file's own tests: the fixture's module holds the other spend tests."""
    names = [n for n in ReviewFixes.__dict__ if n.startswith("test_")]
    return unittest.TestSuite(ReviewFixes(n) for n in sorted(names))


if __name__ == "__main__":
    unittest.main()
