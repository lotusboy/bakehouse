"""Work order BK22 (in BK23): a decision row whose ts is not a string (the integer 20261207, from a hand edit) is no
time to decision.py's readers: render and review do not raise on it, so later decision.sh writes keep working, and
decision.when() never reads it through str() as a date, so the door leaves such a row out. Standard library only."""
import json
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_gate_events import Scratch  # noqa: E402

RUNTIME = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RUNTIME))
import bakehouse_door  # noqa: E402
import decision  # noqa: E402
import locator  # noqa: E402

ASK = ["ask", "--category", "spend", "--question", "Run it?", "--option", "yes", "--option", "no",
       "--recommendation", "yes", "--confidence", "0.9", "--evidence-kind", "measured", "--evidence", "WIP.md"]


class IntTs(Scratch):
    def setUp(self):
        super().setUp()
        c = self.rt / "decision-config.json"
        c.write_text(json.dumps(dict(json.loads(c.read_text()), whyBelow=0)))
        self.decisions = self.records / "decisions" / "ledger.jsonl"
        src = self.work / "rates.csv"
        src.write_text("Band,Rate\n1 to 25,0.5\n")
        self.args = [*ASK, "--read", str(src), "--read-what", "rows 1-2"]

    def dec(self, *args):
        return subprocess.run([str(self.rt / "decision.sh"), *args], cwd=self.work, capture_output=True, text=True,
                              env=self.env)

    def with_an_integer_ts_answer(self):
        p = self.dec(*self.args)
        self.assertEqual(p.returncode, 0, p.stderr)
        with self.decisions.open("a") as f:
            f.write(json.dumps({"kind": "answer", "id": p.stdout.strip(), "ts": 20261207, "choice": "yes",
                                "agreed": True}) + "\n")

    def test_render_with_an_integer_ts_answer_row_exits_0(self):
        self.with_an_integer_ts_answer()
        p = self.dec("render")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("(no time):** yes.", (self.records / "DECISIONS.md").read_text())

    def test_a_write_after_an_integer_ts_row_still_works(self):
        self.with_an_integer_ts_answer()
        p = self.dec(*self.args)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual([json.loads(x)["kind"] for x in self.decisions.read_text().splitlines()],
                         ["ask", "answer", "ask"])

    def test_review_with_an_integer_ts_row_exits_0(self):
        self.with_an_integer_ts_answer()
        p = self.dec("review")
        self.assertEqual(p.returncode, 0, p.stderr)

    def test_when_of_an_integer_is_none(self):
        self.assertIsNone(decision.when(20261207))
        self.assertIsNotNone(decision.when("2026-12-07T00:00:00+00:00"))

    def test_a_door_count_leaves_an_integer_ts_row_out(self):
        """The door's look count (bakehouse_door.looks, an architect run in the spend ledger) reads each row's time
        through decision.when: a row whose ts is 20261207 is not a look on 7 Dec 2026."""
        spent = self.records / "spend" / "ledger.jsonl"
        spent.parent.mkdir(parents=True, exist_ok=True)
        row = {"event": "agent", "agent": "a1", "label": "look", "tokens": 1, "kind": "architect", "task": "T1"}
        spent.write_text(json.dumps(dict(row, ts=20261207)) + "\n")
        project = locator.find(self.work, self.env)
        self.assertEqual(bakehouse_door.looks(project, ["T1"], 0, None), {})
        spent.write_text(json.dumps(dict(row, ts="2026-12-07T00:00:00+00:00")) + "\n")
        self.assertEqual(list(bakehouse_door.looks(project, ["T1"], 0, None)), ["T1"])


if __name__ == "__main__":
    unittest.main()
