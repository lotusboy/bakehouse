"""Work order BK8, the writer half: a decision row whose stamp was set by hand is marked backfilled. DECISION_TS and
DECISION_NOW each set a row's stamp by hand, so an ask, an answer (an assumed one too) and an outcome written with
either carry "backfilled": true, as spend.py marks a row whose SPEND_TS is set. A DECISION_TS that does not read as
a time is refused before any row is written (gate decision:stamp-not-a-time). An answer to an ask whose stamp does
not read as a time (a row written before this check, or by hand) exits 0 after writing its row.
Uses test_decision_ledger's fixture; only the tests defined here run from this file.
"""
import json
import unittest

import test_decision_ledger as tdl

OLD = "2026-12-04T09:00:00+00:00"
BAD = "2026-12-08T25:00:00+00:00"


class StampMark(tdl.Ledger):
    def setUp(self):
        super().setUp()
        self.env.pop("DECISION_NOW", None)  # the fixture's clock is itself a hand-set stamp; each test sets its own

    def three_rows(self, env):
        """An ask, an answer and an outcome, each written with env; their rows."""
        args = ["ask", "--category", "spend", "--question", "Run it?", "--option", "yes", "--option", "no",
                "--recommendation", "yes", "--confidence", "0.9", "--evidence-kind", "measured", "--evidence",
                "WIP.md", *self.grounded]
        did = self.run_(*args, env=env).stdout.strip()
        self.run_("answer", did, "--choice", "yes", env=env)
        self.run_("outcome", did, "--verdict", "held", "--by", "the run", env=env)
        return self.rows()

    def test_an_ask_an_answer_and_an_outcome_written_with_decision_ts_are_marked_backfilled(self):
        rows = self.three_rows({"DECISION_TS": OLD})
        self.assertEqual([(r["kind"], r["ts"], r.get("backfilled")) for r in rows],
                         [("ask", OLD, True), ("answer", OLD, True), ("outcome", OLD, True)])

    def test_an_ask_an_answer_and_an_outcome_written_with_decision_now_are_marked_backfilled(self):
        rows = self.three_rows({"DECISION_NOW": OLD})
        self.assertEqual([(r["kind"], r["ts"], r.get("backfilled")) for r in rows],
                         [("ask", OLD, True), ("answer", OLD, True), ("outcome", OLD, True)])

    def test_rows_written_at_the_real_clock_are_not_marked(self):
        rows = self.three_rows({})
        self.assertEqual([r.get("backfilled") for r in rows], [None, None, None])

    def test_an_assumed_answer_written_with_a_hand_set_stamp_is_marked_backfilled(self):
        did = self.ask()
        self.settings(enabled=True)
        self.run_("unattended", "start", "--why", "owner said unattended")
        self.run_("answer", did, "--assumed", "--est-tokens", "0", env={"DECISION_NOW": OLD})
        last = self.rows()[-1]
        self.assertEqual((last["kind"], last.get("assumed"), last.get("backfilled")), ("answer", True, True))

    def test_a_decision_ts_that_does_not_read_as_a_time_is_refused_with_its_gate_id(self):
        self.env["DECISION_TS"] = BAD
        p = self.refused("decision:stamp-not-a-time", "ask", "--category", "spend", "--question", "Run it?",
                         "--option", "yes", "--option", "no", "--recommendation", "yes", "--confidence", "0.9",
                         "--evidence-kind", "measured", "--evidence", "WIP.md", *self.grounded)
        self.assertIn(f"DECISION_TS {BAD} does not read as a time", p.stderr)
        self.assertFalse(self.decisions.exists() and self.decisions.read_text().strip(), "no row is written")

    def test_an_answer_to_an_ask_with_an_unreadable_stamp_exits_0(self):
        self.decisions.parent.mkdir(parents=True, exist_ok=True)
        did = "d20261208-bbbbb5"
        with self.decisions.open("a") as f:  # the row decision.sh wrote for DECISION_TS=BAD before BK8
            f.write(json.dumps({"kind": "ask", "id": did, "ts": BAD, "category": "spend", "question": "Run it?",
                                "options": ["yes", "no"], "recommendation": "yes", "confidence": 0.9,
                                "blind": False, "autonomous": False}) + "\n")
        p = self.run_("answer", did, "--choice", "yes", ok=False)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(self.rows()[-1]["kind"], "answer")

    def test_f4_unattended_stop_is_taken_with_an_unreadable_decision_ts(self):
        p = self.run_("unattended", "stop", env={"DECISION_TS": "not-a-time"}, ok=False)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual((self.rows()[-1]["kind"], self.rows()[-1]["action"]), ("unattended", "stop"))

    def test_f5_a_compact_or_week_form_decision_ts_is_refused(self):
        for form in ("20261204T090000Z", "2026-W49-5T09:00"):
            self.env["DECISION_TS"] = form
            self.refused("decision:stamp-not-a-time", "ask", "--category", "spend", "--question", "Run it?",
                         "--option", "yes", "--option", "no", "--recommendation", "yes", "--confidence", "0.9",
                         "--evidence-kind", "measured", "--evidence", "WIP.md", *self.grounded)
        self.assertFalse(self.decisions.exists() and self.decisions.read_text().strip(), "no row is written")

    def refused_forms(self, *forms):
        for form in forms:
            self.env["DECISION_TS"] = form
            self.refused("decision:stamp-not-a-time", "ask", "--category", "spend", "--question", "Run it?",
                         "--option", "yes", "--option", "no", "--recommendation", "yes", "--confidence", "0.9",
                         "--evidence-kind", "measured", "--evidence", "WIP.md", *self.grounded)
        self.assertFalse(self.decisions.exists() and self.decisions.read_text().strip(), "no row is written")

    def test_r1_a_decision_ts_with_no_zone_is_refused(self):
        # the owner's decision d20261206-88d56a: the full form with a zone; with none, each reader's zone moves it
        self.refused_forms("2026-12-04T09:00:00")

    def test_r5_a_date_only_a_space_or_no_seconds_decision_ts_is_refused(self):
        self.refused_forms("2026-12-04", "2026-12-04 09:00:00+00:00", "2026-12-04T09:00+00:00")

    def test_blind_f1_decision_backfill_alone_marks_the_ask_the_answer_and_the_outcome(self):
        # the flag marks a row on its own: here no stamp is set by hand, so only DECISION_BACKFILL can mark it
        rows = self.three_rows({"DECISION_BACKFILL": "1"})
        self.assertEqual([(r["kind"], r.get("backfilled")) for r in rows],
                         [("ask", True), ("answer", True), ("outcome", True)])
        self.assertTrue(all(r["ts"] != OLD for r in rows), "the real clock, not a hand-set stamp")

    def test_blind_f3_a_decision_ts_with_a_z_zone_is_refused(self):
        # Python 3.10 cannot read Z and 3.11+ can: refused everywhere, so the answer does not depend on the machine
        self.refused_forms("2026-12-04T09:00:00Z")

    def test_r6_unattended_start_refuses_an_unreadable_decision_ts(self):
        # only stop is taken unchecked (F4); start's row gives unattended()'s "since", so it must read as a time
        self.settings(enabled=True)
        self.env["DECISION_TS"] = "not-a-time"
        self.refused("decision:stamp-not-a-time", "unattended", "start", "--why", "owner said unattended")
        self.assertFalse(self.decisions.exists() and self.decisions.read_text().strip(), "no row is written")


def load_tests(loader, tests, pattern):
    """Only this file's own tests: the fixture's module holds the other decision tests."""
    names = [n for n in StampMark.__dict__ if n.startswith("test_")]
    return unittest.TestSuite(StampMark(n) for n in sorted(names))


if __name__ == "__main__":
    unittest.main()
