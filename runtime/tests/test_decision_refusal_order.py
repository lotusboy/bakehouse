"""Work order BK8, the reader half (B1's review findings F10, F11, F13, F14): which answer of a decision is its latest,
in predict-gate's decision_refusal. The owner's rule (decision d20261206-b1cfb4): real answers keep their stamp
order, as before, and count when stamped before the commit; a backfilled answer counts whatever its stamp says, and
only a real answer written after it in the same writer's ledger file decides over it; otherwise it stays the latest
and refuses. An answer whose stamp does not read as a time is placed as a backfilled one is, and as the latest
refuses (F10). An answer's file is "_file", as decision.decisions gives it (none: the one file). Two answers in the
same second: the later ledger line decides (F13). An answer both assumed and backfilled is refused with the assumed
message (F14). Rows as decision.sh writes them; standard library only.
python3 -m unittest runtime/tests/test_decision_refusal_order.py
"""
import datetime
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

RUNTIME = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RUNTIME))  # decision_refusal imports decision.py lazily
_spec = importlib.util.spec_from_file_location("predict_gate", RUNTIME / "predict-gate.py")
predict_gate = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(predict_gate)

DID = "d20261208-bk8bk8"
ASKED = "2026-12-08T09:00:00+00:00"
AT = datetime.datetime.fromisoformat("2026-12-09T00:00:00+00:00")  # the commit


def answer(ts, choice, backfilled=False, **more):
    row = {"kind": "answer", "id": DID, "ts": ts, "choice": choice, "agreed": choice == "yes", "notes": None, **more}
    if backfilled:
        row["backfilled"] = True
    return row


def refusal(*answers, at=AT, before="the commit"):
    ask = {"kind": "ask", "id": DID, "ts": ASKED, "task": "T7", "options": ["yes", "no"], "recommendation": "yes",
           "approves": "yes", "blind": False, "autonomous": False}
    return predict_gate.decision_refusal({DID: {"ask": ask, "answers": list(answers), "outcomes": []}}, DID, "T7",
                                         at, before=before)


def through_decisions(alpha, beta, legacy=None):
    """F1 (BK8's review): judge through decision.decisions() over a records-format-2 ledger, the legacy ledger and
    two writers' files, so each answer's file is the reader's own, not built by hand. With legacy, the ask and those
    answers go in the legacy ledger file instead of alpha's (R4)."""
    import decision
    with tempfile.TemporaryDirectory() as d:
        files = [Path(d) / "ledger.jsonl", Path(d) / "alpha.jsonl", Path(d) / "beta.jsonl"]
        ask = {"kind": "ask", "id": DID, "ts": ASKED, "task": "T7", "options": ["yes", "no"],
               "recommendation": "yes", "approves": "yes", "blind": False, "autonomous": False}
        first = ([ask, *legacy], alpha, beta) if legacy is not None else ([], [ask, *alpha], beta)
        for f, rows in zip(files, first):
            f.write_text("".join(json.dumps(r) + "\n" for r in rows))

        class Project:
            decisions_ledger = files[0]

            def read_files(self, key):
                return files

        return predict_gate.decision_refusal(decision.decisions(Project())[0], DID, "T7", AT)


BACKFILLED = f"decision {DID}: its latest answer before the commit is backfilled"


class LedgerOrder(unittest.TestCase):
    def test_f10_a_backfilled_no_whose_stamp_does_not_read_as_a_time_refuses(self):
        # B1's driver case s1: a real yes, then DECISION_BACKFILL=1 DECISION_TS=2026-12-05T25:00:00+00:00 answer no
        why = refusal(answer("2026-12-08T10:00:00+00:00", "yes"),
                      answer("2026-12-05T25:00:00+00:00", "no", backfilled=True))
        self.assertIn(BACKFILLED, why or "")

    def test_f10_a_latest_answer_whose_stamp_does_not_read_as_a_time_refuses(self):
        # a row written by hand, or by DECISION_TS before BK8's check: its stamp cannot show it came before the commit
        why = refusal(answer("2026-12-08T10:00:00+00:00", "yes"), answer("2026-12-08T25:00:00+00:00", "no"))
        self.assertIn(f"decision {DID}: its latest answer before the commit has no ts that reads as a time", why or "")

    def test_f11_a_backfilled_no_stamped_after_the_commit_refuses(self):
        # B1's driver case s4: the hand-set stamp, a year late, does not drop the owner's "no"
        why = refusal(answer("2026-12-08T10:00:00+00:00", "yes"),
                      answer("2027-01-01T09:00:00+00:00", "no", backfilled=True))
        self.assertIn(BACKFILLED, why or "")

    def test_f11_a_backfilled_no_written_later_but_stamped_before_the_yes_refuses(self):
        # B1's driver case s5: written after the yes, so it is the latest, whatever its stamp says
        why = refusal(answer("2026-12-08T10:00:00+00:00", "yes"),
                      answer("2026-12-01T09:00:00+00:00", "no", backfilled=True))
        self.assertIn(BACKFILLED, why or "")

    def test_f11_a_real_answer_written_after_a_backfilled_one_still_decides(self):
        # the backfilled "no" carries a later hand-set stamp; the real "yes" written after it in the same file decides
        self.assertIsNone(refusal(answer("2026-12-08T11:00:00+00:00", "no", backfilled=True),
                                  answer("2026-12-08T10:00:00+00:00", "yes")))

    def test_f11_a_real_answer_after_the_commit_does_not_count(self):
        # real answers keep their stamp: a real "yes" stamped after the commit does not count, so the backfilled
        # "no" before it in the ledger is the latest
        why = refusal(answer("2026-12-08T10:00:00+00:00", "no", backfilled=True),
                      answer("2026-12-10T10:00:00+00:00", "yes"))
        self.assertIn(BACKFILLED, why or "")

    def test_f11_two_real_answers_in_two_writers_files_are_ordered_by_stamp(self):
        # real answers keep their stamp order across writers' files: the later real "no", read first, decides
        why = refusal(answer("2026-12-08T11:00:00+00:00", "no", _file=1),
                      answer("2026-12-08T10:00:00+00:00", "yes", _file=2))
        self.assertIn("chose 'no', not the approving option 'yes'", why or "")

    def test_f11_a_backfilled_no_is_not_overridden_by_a_later_real_yes_in_another_writers_file(self):
        # only a real answer later in the same writer's file decides over a backfilled one
        why = refusal(answer("2026-12-08T10:00:00+00:00", "no", backfilled=True, _file=1),
                      answer("2026-12-08T12:00:00+00:00", "yes", _file=2))
        self.assertIn(BACKFILLED, why or "")

    def test_f13_two_answers_in_the_same_second_the_later_ledger_line_decides(self):
        t = "2026-12-08T10:00:00+00:00"
        self.assertIn(BACKFILLED, refusal(answer(t, "yes"), answer(t, "no", backfilled=True)) or "")
        self.assertIsNone(refusal(answer(t, "no", backfilled=True), answer(t, "yes")))
        self.assertIn("chose 'no', not the approving option 'yes'", refusal(answer(t, "yes"), answer(t, "no")) or "")
        self.assertIsNone(refusal(answer(t, "no"), answer(t, "yes")))

    def test_f14_an_answer_both_assumed_and_backfilled_is_refused_with_the_assumed_message(self):
        why = refusal(answer("2026-12-08T10:00:00+00:00", "yes", backfilled=True, assumed=True, estTokens=0))
        self.assertEqual(why, f"decision {DID}: an assumed yes, not the owner's")


    def test_f1_through_decisions_a_later_real_yes_in_another_writers_file_does_not_override_a_backfilled_no(self):
        why = through_decisions([answer("2026-12-08T10:00:00+00:00", "no", backfilled=True)],
                                [answer("2026-12-08T12:00:00+00:00", "yes")])
        self.assertIn(BACKFILLED, why or "")

    def test_f1_through_decisions_a_later_real_yes_in_the_same_writers_file_overrides_a_backfilled_no(self):
        self.assertIsNone(through_decisions([answer("2026-12-08T10:00:00+00:00", "no", backfilled=True),
                                             answer("2026-12-08T12:00:00+00:00", "yes")], []))

    def test_f2_a_backfilled_latest_answer_names_a_new_decision_or_the_same_writer(self):
        why = refusal(answer("2026-12-08T10:00:00+00:00", "no", backfilled=True)) or ""
        self.assertIn("ask a new decision, or record the owner's answer again from the same writer", why)

    def test_r4_through_decisions_a_backfilled_no_in_the_legacy_file_is_not_overridden_by_a_real_yes_in_the_first_writers_file(self):
        # the legacy ledger file is a file of its own: a later real yes in the first writer's file does not decide
        why = through_decisions([answer("2026-12-08T12:00:00+00:00", "yes")], [],
                                legacy=[answer("2026-12-08T10:00:00+00:00", "no", backfilled=True)])
        self.assertIn(BACKFILLED, why or "")

    def test_r7_an_unreadable_latest_answer_names_a_new_decision_or_the_same_writer(self):
        why = refusal(answer("2026-12-08T25:00:00+00:00", "no")) or ""
        self.assertIn("has no ts that reads as a time", why)
        self.assertIn("ask a new decision, or record the owner's answer again from the same writer", why)

if __name__ == "__main__":
    unittest.main()
