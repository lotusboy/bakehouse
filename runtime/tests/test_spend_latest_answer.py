"""Work order BK16: spend.py's approval of a ceiling raise or an over-ceiling close reads a decision's latest
answer as predict-gate does (decision.latest_answer, the owner's rule d20261206-b1cfb4): real answers in stamp
order; a hand-set answer (backfilled, or with no ts that reads as a time) overridden only by a real answer written
after it in the same writer's ledger file; and a hand-set latest answer approves nothing. Rows as decision.sh writes
them, in a records-format-2 ledger read through decision.decisions(); standard library only.
python3 -m unittest runtime/tests/test_spend_latest_answer.py
"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

RUNTIME = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RUNTIME))
import decision  # noqa: E402
import spend  # noqa: E402

DID = "d20261208-bk16bk"
RAISE = "raising wave w1 to 300,000"
CLOSE = "closing a wave over its ceiling"


def answer(ts, choice, backfilled=False):
    row = {"kind": "answer", "id": DID, "ts": ts, "choice": choice, "agreed": choice == "raise", "notes": None}
    if backfilled:
        row["backfilled"] = True
    return row


def problem(alpha, beta=(), what=RAISE):
    """owner_decision_problem over a records-format-2 ledger: the legacy file empty, the ask and alpha's answers in
    the first writer's file, beta's in the second."""
    with tempfile.TemporaryDirectory() as d:
        files = [Path(d) / "ledger.jsonl", Path(d) / "alpha.jsonl", Path(d) / "beta.jsonl"]
        ask = {"kind": "ask", "id": DID, "ts": "2026-12-01T09:00:00+00:00", "category": "spend",
               "options": ["raise", "hold"], "recommendation": "raise", "approves": "raise", "blind": False,
               "autonomous": False}
        for f, rows in zip(files, ([], [ask, *alpha], list(beta))):
            f.write_text("".join(json.dumps(r) + "\n" for r in rows))

        class Project:
            decisions_ledger = files[0]

            def read_files(self, key):
                return files

        return spend.owner_decision_problem(Project(), DID, [], what)


HAND = f"decision {DID}: its latest answer was set by hand"


class LatestAnswer(unittest.TestCase):
    def test_a_raise_whose_latest_answer_is_backfilled_is_refused(self):
        why = problem([answer("2026-12-01T10:00:00+00:00", "raise", backfilled=True)])
        self.assertIn(HAND, why or "")
        self.assertIn(RAISE, why)

    def test_an_over_ceiling_close_whose_latest_answer_is_backfilled_is_refused(self):
        why = problem([answer("2026-12-01T10:00:00+00:00", "raise", backfilled=True)], what=CLOSE)
        self.assertIn(HAND, why or "")
        self.assertIn(CLOSE, why)

    def test_an_unreadable_latest_answer_is_refused(self):
        # a row written by hand, or by DECISION_TS before BK8's check
        self.assertIn(HAND, problem([answer("2026-12-01T25:00:00+00:00", "raise")]) or "")

    def test_two_real_answers_in_two_writers_files_are_ordered_by_stamp(self):
        # read order puts the 10:00 "raise" last; stamp order makes the 12:00 "hold" the latest
        why = problem([answer("2026-12-01T12:00:00+00:00", "hold")], [answer("2026-12-01T10:00:00+00:00", "raise")])
        self.assertIn("chose 'hold', not the approving option 'raise'", why or "")

    def test_a_backfilled_no_is_not_overridden_by_a_real_yes_in_another_writers_file(self):
        why = problem([answer("2026-12-01T10:00:00+00:00", "hold", backfilled=True)],
                      [answer("2026-12-01T12:00:00+00:00", "raise")])
        self.assertIn(HAND, why or "")

    def test_a_real_approving_answer_written_after_a_backfilled_one_in_the_same_writers_file_approves(self):
        self.assertIsNone(problem([answer("2026-12-01T10:00:00+00:00", "hold", backfilled=True),
                                   answer("2026-12-01T12:00:00+00:00", "raise")]))


class ReviewFixes(unittest.TestCase):
    def test_f1_an_integer_ts_hold_is_not_overridden_by_a_real_raise_in_another_writers_file(self):
        # a ts written as the integer 20261201 is not a time: the "hold" is hand-set, as the gate read it before BK16
        why = problem([dict(answer("2026-12-01T10:00:00+00:00", "hold"), ts=20261201)],
                      [answer("2026-12-01T12:00:00+00:00", "raise")])
        self.assertIn(HAND, why or "")

    def test_f2_an_integer_ts_approving_answer_is_refused(self):
        self.assertIn(HAND, problem([dict(answer("2026-12-01T10:00:00+00:00", "raise"), ts=20261201)]) or "")

    def test_f3_a_real_answer_stamped_in_the_future_does_not_approve(self):
        why = problem([answer("2999-01-01T09:00:00+00:00", "raise")])
        self.assertIn(f"decision {DID} has no answer stamped now or before", why or "")

    def test_f5_an_answer_stamped_in_the_same_second_as_at_counts(self):
        t = "2026-12-01T10:00:00+00:00"
        self.assertEqual(decision.latest_answer([answer(t, "raise")], decision.when(t))["choice"], "raise")


class BlindReviewFixes(unittest.TestCase):
    def test_b1_an_unreadable_spend_ts_is_refused_and_does_not_lift_the_cut_off(self):
        # the owner's blind review F1: SPEND_TS "yesterday" read as no time, so a real "raise" stamped 2099 approved
        with mock.patch.dict(os.environ, {"SPEND_TS": "yesterday"}):
            why = problem([answer("2099-01-01T09:00:00+00:00", "raise")])
        self.assertIn("spend's clock (SPEND_TS 'yesterday') does not read as a time", why or "")
        self.assertIn(RAISE, why)


if __name__ == "__main__":
    unittest.main()
