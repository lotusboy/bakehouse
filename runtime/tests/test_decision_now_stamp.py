"""Work order BK17 (in BK23): decision.py's now() holds DECISION_NOW, the test clock, to the stamp form
(decision.stamp_ok): one that does not read as a time, has no zone, or ends in Z is refused with one line and the
gate decision:stamp-not-a-time, never a traceback, and no row is written; a full-form one works as before.
Standard library only."""
import json
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_gate_events import Scratch  # noqa: E402

ASK = ["ask", "--category", "spend", "--question", "Run it?", "--option", "yes", "--option", "no",
       "--recommendation", "yes", "--confidence", "0.9", "--evidence-kind", "measured", "--evidence", "WIP.md"]


class DecisionNow(Scratch):
    def setUp(self):
        super().setUp()
        c = self.rt / "decision-config.json"
        c.write_text(json.dumps(dict(json.loads(c.read_text()), whyBelow=0)))
        self.decisions = self.records / "decisions" / "ledger.jsonl"
        src = self.work / "rates.csv"
        src.write_text("Band,Rate\n1 to 25,0.5\n")
        self.args = [*ASK, "--read", str(src), "--read-what", "rows 1-2"]

    def ask(self, clock):
        return subprocess.run([str(self.rt / "decision.sh"), *self.args], cwd=self.work, capture_output=True,
                              text=True, env=dict(self.env, DECISION_NOW=clock))

    def assert_refused(self, clock):
        p = self.ask(clock)
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertNotIn("Traceback", p.stderr)
        self.assertEqual(p.stderr.strip(), f"decision: DECISION_NOW {clock} does not read as a time: give it as "
                                            "2026-12-04T09:00:00+00:00")
        self.assertEqual(self.refusals()[-1]["gate"], "decision:stamp-not-a-time")
        self.assertFalse(self.decisions.exists() and self.decisions.read_text().strip(), "no row is written")

    def test_an_unreadable_decision_now_is_refused_with_its_gate_id_and_no_traceback(self):
        self.assert_refused("not-a-time")

    def test_a_decision_now_with_no_zone_is_refused_the_same_way(self):
        self.assert_refused("2026-12-04T09:00:00")

    def test_a_decision_now_ending_in_z_is_refused_the_same_way(self):
        self.assert_refused("2026-12-04T09:00:00Z")

    def test_a_full_form_decision_now_works_as_today(self):
        p = self.ask("2026-12-04T09:00:00+00:00")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        row = json.loads(self.decisions.read_text().splitlines()[-1])
        self.assertEqual((row["kind"], row["ts"], row.get("backfilled")), ("ask", "2026-12-04T09:00:00+00:00", True))

    def run_with_ts(self, *args):
        return subprocess.run([str(self.rt / "decision.sh"), *args], cwd=self.work, capture_output=True, text=True,
                              env=dict(self.env, DECISION_NOW="not-a-time", DECISION_TS="2026-12-04T09:00:00+00:00"))

    def test_a_bad_decision_now_with_decision_ts_set_writes_no_row(self):
        p = self.run_with_ts(*self.args)
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertNotIn("Traceback", p.stderr)
        self.assertFalse(self.decisions.exists() and self.decisions.read_text().strip(), "no row is written")

    def test_unattended_stop_with_a_bad_decision_now_writes_no_row(self):
        p = self.run_with_ts("unattended", "stop")
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertNotIn("Traceback", p.stderr)
        self.assertFalse(self.decisions.exists() and self.decisions.read_text().strip(), "no row is written")


if __name__ == "__main__":
    unittest.main()
