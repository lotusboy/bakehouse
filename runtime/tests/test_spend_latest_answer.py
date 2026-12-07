"""Work order BK16: spend.py's approval of a ceiling raise or an over-ceiling close reads a decision's latest
answer as predict-gate does (decision.latest_answer, the owner's rule d20261206-b1cfb4): real answers in stamp
order; a hand-set answer (backfilled, or with no ts that reads as a time) overridden only by a real answer written
after it in the same writer's ledger file; and a hand-set latest answer approves nothing. Rows as decision.sh writes
them, in a records-format-2 ledger read through decision.decisions(); standard library only.
python3 -m unittest runtime/tests/test_spend_latest_answer.py
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

RUNTIME = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RUNTIME))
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
        ask = {"kind": "ask", "id": DID, "ts": "2026-12-08T09:00:00+00:00", "category": "spend",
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
        why = problem([answer("2026-12-08T10:00:00+00:00", "raise", backfilled=True)])
        self.assertIn(HAND, why or "")
        self.assertIn(RAISE, why)

    def test_an_over_ceiling_close_whose_latest_answer_is_backfilled_is_refused(self):
        why = problem([answer("2026-12-08T10:00:00+00:00", "raise", backfilled=True)], what=CLOSE)
        self.assertIn(HAND, why or "")
        self.assertIn(CLOSE, why)

    def test_an_unreadable_latest_answer_is_refused(self):
        # a row written by hand, or by DECISION_TS before BK8's check
        self.assertIn(HAND, problem([answer("2026-12-08T25:00:00+00:00", "raise")]) or "")

    def test_two_real_answers_in_two_writers_files_are_ordered_by_stamp(self):
        # read order puts the 10:00 "raise" last; stamp order makes the 12:00 "hold" the latest
        why = problem([answer("2026-12-08T12:00:00+00:00", "hold")], [answer("2026-12-08T10:00:00+00:00", "raise")])
        self.assertIn("chose 'hold', not the approving option 'raise'", why or "")

    def test_a_backfilled_no_is_not_overridden_by_a_real_yes_in_another_writers_file(self):
        why = problem([answer("2026-12-08T10:00:00+00:00", "hold", backfilled=True)],
                      [answer("2026-12-08T12:00:00+00:00", "raise")])
        self.assertIn(HAND, why or "")

    def test_a_real_approving_answer_written_after_a_backfilled_one_in_the_same_writers_file_approves(self):
        self.assertIsNone(problem([answer("2026-12-08T10:00:00+00:00", "hold", backfilled=True),
                                   answer("2026-12-08T12:00:00+00:00", "raise")]))


if __name__ == "__main__":
    unittest.main()
