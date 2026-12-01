"""0.18.7: `decision.sh answer` on an ask that names its approving option (--approves) refuses a choice that is not
one of the ask's logged options (compared as the ledger compares a choice with the recommendation: case and runs of
spaces ignored), and lists them. A free-text choice on such an ask could never approve the gate, and could never be
read as a no either. An ask with no approving option keeps a free choice.
Standard library only; every test builds a scratch project in a temporary folder.
"""

import json
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_gate_events import Scratch  # noqa: E402


class AnswerOptions(Scratch):
    def setUp(self):
        super().setUp()
        c = self.rt / "decision-config.json"
        c.write_text(json.dumps(dict(json.loads(c.read_text()), whyBelow=0)))
        self.env["DECISION_NOW"] = "2026-10-10T12:00:00+01:00"
        self.decisions = self.records / "decisions" / "ledger.jsonl"
        src = self.work / "rates.csv"
        src.write_text("Band,Rate\n1 to 25,0.5\n")
        self.grounded = ["--read", str(src), "--read-what", "rows 1-2"]

    def run_(self, *args, ok=True):
        p = subprocess.run([str(self.rt / "decision.sh"), *args], cwd=self.work, capture_output=True, text=True,
                           env=dict(self.env, DECISION_TS="2026-10-10T10:00:00+01:00"))
        if ok:
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        return p

    def ask(self, *extra):
        return self.run_("ask", "--category", "process", "--question", "Close W-1 with the override?",
                         "--option", "Approve the override", "--option", "no", "--recommendation",
                         "Approve the override", "--confidence", "0.9", "--evidence-kind", "measured",
                         "--evidence", "WIP.md", *self.grounded, *extra).stdout.strip()

    def answers(self):
        return [json.loads(l) for l in self.decisions.read_text().splitlines() if '"answer"' in l]

    def test_a_choice_outside_the_options_is_refused_and_lists_them(self):
        did = self.ask("--approves", "Approve the override", "--task", "W-1")
        before = self.decisions.read_text()
        p = self.run_("answer", did, "--choice", "yes, go ahead", "--agreed", "yes", ok=False)
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertEqual(self.refusals()[-1]["gate"], "decision:not-an-option", p.stderr)
        self.assertIn("Approve the override", p.stderr)
        self.assertIn("no", p.stderr)
        self.assertEqual(self.decisions.read_text(), before)

    def test_an_option_in_another_case_or_spacing_is_taken(self):
        did = self.ask("--approves", "Approve the override", "--task", "W-1")
        self.run_("answer", did, "--choice", "approve  the OVERRIDE")
        self.assertEqual(self.answers()[-1]["choice"], "approve  the OVERRIDE")
        self.run_("answer", did, "--choice", "No", "--agreed", "no")
        self.assertEqual(self.answers()[-1]["choice"], "No")

    def test_an_ask_with_no_approving_option_keeps_a_free_choice(self):
        did = self.ask()
        self.run_("answer", did, "--choice", "yes, but only for W-1", "--agreed", "yes")
        self.assertEqual(self.answers()[-1]["choice"], "yes, but only for W-1")


if __name__ == "__main__":
    unittest.main()
