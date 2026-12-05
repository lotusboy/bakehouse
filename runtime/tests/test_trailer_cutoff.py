"""Tests for work order B1: a Prediction-approved trailer whose decision was asked without --approves refuses when
the ask's own ts is on or after predict-gate.py's APPROVES_FROM; an ask before it keeps the agreed-true rule (owner
D1). An ask that is backfilled, or whose ts is missing or does not read as a time, counts as on or after it, and a
backfilled answer never approves, though the latest answer still decides (fix1, fix3). Standard library only;
test_predict_gate's scratch repo.
python3 -m unittest runtime/tests/test_trailer_cutoff.py
"""

import datetime
import importlib.util
import json
import sys
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))
import test_predict_gate as tpg  # noqa: E402 - a module, so its tests are not collected here again

_spec = importlib.util.spec_from_file_location("predict_gate", TESTS.parent / "predict-gate.py")
predict_gate = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(predict_gate)

CUTOFF = "2026-12-07T00:00:00+00:00"
AFTER = "2026-12-08T09:00:00+00:00"
ANSWERED = "2026-12-01T00:00:00+00:00"


class TrailerCutoff(tpg.RepoFixture):
    put, trio, commit, close = tpg.Close.put, tpg.Close.trio, tpg.Close.commit, tpg.Close.close
    change_prediction, again = tpg.CloseLedger.change_prediction, tpg.CloseLedger.again

    def setUp(self):
        """CloseLedger's set-up: an owned binding with tracker ids T<n>, and T7's run folder."""
        super().setUp()
        self.binding.write_text(json.dumps({
            "owned": True, "reviews": "runs/", "reviewName": "{date}-{id}-step{n}-review",
            "tracker": {"file": "docs/TRACKER.md", "id": "^T[0-9]+$"}}))
        self.folder = self.repo / "runs" / "2026-01-02-T7-step1-review"
        self.folder.mkdir(parents=True)

    def ask(self, did, ts, choice="yes", agreed=True, approves=None, answered=ANSWERED, ask_backfilled=False,
            answer_backfilled=False):
        """One ask for work order T7 stamped ts (no --approves unless given; no ts key when ts is None), then one
        answer stamped answered. The answer must come before the commit, made now, so it keeps a past stamp even
        when the ask's is later. ask_backfilled and answer_backfilled mark that row "backfilled": true, as
        DECISION_BACKFILL=1 does."""
        led = self.records / "decisions/ledger.jsonl"
        led.parent.mkdir(parents=True, exist_ok=True)
        ask = {"kind": "ask", "id": did, "ts": ts, "stream": "repo", "category": "process", "question": "q",
               "options": ["yes", "no"], "recommendation": "yes", "confidence": 0.9, "blind": False,
               "autonomous": False, "task": "T7"}
        if ts is None:
            del ask["ts"]
        if approves:
            ask["approves"] = approves
        if ask_backfilled:
            ask["backfilled"] = True
        answer = {"kind": "answer", "id": did, "ts": answered, "choice": choice, "agreed": agreed}
        if answer_backfilled:
            answer["backfilled"] = True
        with led.open("a") as f:
            f.write(json.dumps(ask) + "\n" + json.dumps(answer) + "\n")

    def approve(self, did):
        return self.change_prediction("prediction widened", f"Prediction-approved: {did}")

    def test_a_plain_ask_on_the_cutoff_refuses_the_trailer_and_names_approves(self):
        # the review's D1 case: an agreed "no" approved a changed prediction
        self.ask("d20261207-b1b1b1", CUTOFF, choice="no")
        p = self.approve("d20261207-b1b1b1")
        self.assertEqual(p.returncode, 1, p.stdout)
        self.assertIn(f"decision d20261207-b1b1b1 was asked without --approves on or after {CUTOFF}", p.stdout)
        self.assertIn("--task T7 --approves <option>", p.stdout)

    def test_a_plain_ask_after_the_cutoff_refuses_an_agreed_yes_too(self):
        self.ask("d20261208-b1b1b2", AFTER, choice="yes")
        p = self.approve("d20261208-b1b1b2")
        self.assertEqual(p.returncode, 1, p.stdout)
        self.assertIn("was asked without --approves on or after", p.stdout)

    def test_a_plain_ask_before_the_cutoff_with_an_agreed_answer_still_approves(self):
        self.ask("d20261206-b1b1b3", "2026-12-06T23:59:59+00:00", choice="no")
        p = self.approve("d20261206-b1b1b3")
        self.assertEqual(p.returncode, 0, p.stdout)
        self.assertIn("(d20261206-b1b1b3)", self.events()[-1]["note"])

    def test_a_plain_ask_in_another_zone_is_compared_as_an_instant(self):
        # 00:30 at +01:00 is 23:30 UTC the day before: before the cutoff, though its text sorts after it
        self.ask("d20261206-b1b1b4", "2026-12-07T00:30:00+01:00")
        p = self.approve("d20261206-b1b1b4")
        self.assertEqual(p.returncode, 0, p.stdout)

    def test_a_plain_ask_with_an_unreadable_ts_counts_as_on_or_after_the_cutoff(self):
        # fix1 (F2): a stamp that does not read as a time cannot show the ask came before the cutoff
        self.ask("d20261208-b1b1b5", "not a date")
        p = self.approve("d20261208-b1b1b5")
        self.assertEqual(p.returncode, 1, p.stdout)
        self.assertIn("was asked without --approves and its ask has no ts that reads as a time", p.stdout)
        self.assertIn("--task T7 --approves <option>", p.stdout)

    def test_a_plain_ask_with_no_ts_refuses(self):
        # F5: no stamp at all cannot show the ask came before the cutoff. Through close, decision.py's reader skips
        # an ask with no ts (0.18.20), so the trailer refuses before decision_refusal; the rule itself is judged on
        # the row directly, as a hand-edited ledger read by another reader would give it.
        self.ask("d20261208-b1b1c1", None)
        p = self.approve("d20261208-b1b1c1")
        self.assertEqual(p.returncode, 1, p.stdout)
        self.assertIn("decision d20261208-b1b1c1 is not in the decision ledger", p.stdout)
        ask = {"kind": "ask", "id": "d20261208-b1b1c1", "task": "T7"}
        answer = {"kind": "answer", "id": "d20261208-b1b1c1", "ts": ANSWERED, "choice": "yes", "agreed": True}
        at = datetime.datetime.fromisoformat("2026-12-02T00:00:00+00:00")
        why = predict_gate.decision_refusal(
            {"d20261208-b1b1c1": {"ask": ask, "answers": [answer], "outcomes": []}}, "d20261208-b1b1c1", "T7", at)
        self.assertIn("was asked without --approves and its ask has no ts that reads as a time", why or "")

    def test_a_backfilled_plain_ask_dated_before_the_cutoff_refuses(self):
        # F1: DECISION_BACKFILL=1 DECISION_TS=<before the cutoff> marks the row; a hand-set stamp proves nothing
        self.ask("d20261206-b1b1c2", "2026-12-06T23:59:59+00:00", ask_backfilled=True)
        p = self.approve("d20261206-b1b1c2")
        self.assertEqual(p.returncode, 1, p.stdout)
        self.assertIn("was asked without --approves and its ask is backfilled", p.stdout)
        self.assertIn("--task T7 --approves <option>", p.stdout)

    def test_a_plain_ask_whose_only_agreed_answer_is_backfilled_refuses(self):
        # a backfilled answer's stamp was set by hand, so it never approves (fix3: the message names it)
        self.ask("d20261206-b1b1c3", "2026-12-06T23:59:59+00:00", answer_backfilled=True)
        p = self.approve("d20261206-b1b1c3")
        self.assertEqual(p.returncode, 1, p.stdout)
        self.assertIn("decision d20261206-b1b1c3: its latest answer before the commit is backfilled", p.stdout)

    def test_an_ask_with_approves_whose_only_approving_answer_is_backfilled_refuses(self):
        self.ask("d20261208-b1b1c4", AFTER, choice="yes", approves="yes", answer_backfilled=True)
        p = self.approve("d20261208-b1b1c4")
        self.assertEqual(p.returncode, 1, p.stdout)
        self.assertIn("decision d20261208-b1b1c4: its latest answer before the commit is backfilled", p.stdout)

    def add_answer(self, did, ts, choice, agreed=True, backfilled=False):
        """One more answer to did, stamped ts; backfilled marks it as DECISION_BACKFILL=1 does."""
        row = {"kind": "answer", "id": did, "ts": ts, "choice": choice, "agreed": agreed}
        if backfilled:
            row["backfilled"] = True
        with (self.records / "decisions/ledger.jsonl").open("a") as f:
            f.write(json.dumps(row) + "\n")

    def test_a_later_backfilled_no_stops_an_earlier_yes(self):
        # fix3 (re-check F7): the owner's later "no", recorded with backfill, still decides; fix1 skipped it, so the
        # earlier "yes" approved
        self.ask("d20261208-b1b1d1", AFTER, choice="yes", approves="yes")
        self.add_answer("d20261208-b1b1d1", "2026-12-02T00:00:00+00:00", "no", agreed=False, backfilled=True)
        p = self.approve("d20261208-b1b1d1")
        self.assertEqual(p.returncode, 1, p.stdout)
        self.assertIn("decision d20261208-b1b1d1: its latest answer before the commit is backfilled", p.stdout)

    def test_a_backfilled_latest_answer_refuses_at_revise_and_at_the_seal_re_judge(self):
        # fix3 (re-check F8): revise and retire call decision_refusal with before="now", the seal re-judge with
        # before="the seal"; a backfilled answer never approves there either
        ask = {"kind": "ask", "id": "d20261208-b1b1d2", "ts": AFTER, "task": "T7", "approves": "yes"}
        answer = {"kind": "answer", "id": "d20261208-b1b1d2", "ts": ANSWERED, "choice": "yes", "agreed": True,
                  "backfilled": True}
        decided = {"d20261208-b1b1d2": {"ask": ask, "answers": [answer], "outcomes": []}}
        at = datetime.datetime.fromisoformat("2026-12-09T00:00:00+00:00")
        for before in ("now", "the seal"):
            why = predict_gate.decision_refusal(decided, "d20261208-b1b1d2", "T7", at, before=before)
            self.assertIn(f"its latest answer before {before} is backfilled", why or "", before)

    def test_an_earlier_backfilled_answer_does_not_stop_a_later_real_yes(self):
        # the latest answer decides: a real "yes" after a backfilled "no" approves
        self.ask("d20261208-b1b1d3", AFTER, choice="no", agreed=False, approves="yes", answer_backfilled=True)
        self.add_answer("d20261208-b1b1d3", "2026-12-02T00:00:00+00:00", "yes")
        p = self.approve("d20261208-b1b1d3")
        self.assertEqual(p.returncode, 0, p.stdout)

    def test_the_cutoff_reads_the_asks_ts_not_the_answers(self):
        # answered before the cutoff, asked after it: the ask's stamp decides. (An answer must come before the
        # commit, which is made now, so the answer's stamp is the earlier one here.)
        self.ask("d20261208-b1b1b6", AFTER, answered="2026-12-01T00:00:00+00:00")
        p = self.approve("d20261208-b1b1b6")
        self.assertEqual(p.returncode, 1, p.stdout)
        self.assertIn("was asked without --approves on or after", p.stdout)

    def test_an_ask_with_approves_after_the_cutoff_behaves_as_before(self):
        self.ask("d20261208-b1b1b7", AFTER, choice="yes", approves="yes")
        p = self.approve("d20261208-b1b1b7")
        self.assertEqual(p.returncode, 0, p.stdout)
        self.again()
        self.ask("d20261208-b1b1b8", AFTER, choice="no", approves="yes")
        p = self.approve("d20261208-b1b1b8")
        self.assertEqual(p.returncode, 1, p.stdout)
        self.assertIn("chose 'no', not the approving option 'yes'", p.stdout)


if __name__ == "__main__":
    unittest.main()
