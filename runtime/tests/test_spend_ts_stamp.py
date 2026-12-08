"""SPEND_TS at its source (BK23): spend.py's stamp() refuses a SPEND_TS that fails decision.py's one stamp check
(decision.stamp_ok) with one line and the gate spend:stamp-not-a-time, before any row is written, in every command
that writes a row through it; a full-form SPEND_TS writes a backfilled row as before. Standard library only."""
import ast
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_spend_and_save_report import Spend  # noqa: E402

RUNTIME = Path(__file__).resolve().parent.parent
NOTE = ["--note", "from the harness"]


class SpendTs(Spend):
    def rows(self):
        return self.spent.read_text().splitlines() if self.spent.exists() else []

    def assert_refused(self, p, ts, before):
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertEqual(p.stderr.strip(), f"spend: SPEND_TS {ts} does not read as a time: give it as "
                                           "2026-12-04T09:00:00+00:00")
        self.assertEqual(self.refusals()[-1]["gate"], "spend:stamp-not-a-time")
        self.assertEqual(self.rows(), before, "no row is written")

    def test_a_spend_ts_of_yesterday_is_refused_with_its_gate_id_and_writes_no_row(self):
        p = self.rec("e1", 1000, *NOTE, env={"SPEND_TS": "yesterday"}, ok=False)
        self.assert_refused(p, "yesterday", [])

    def test_a_spend_ts_with_no_zone_is_refused_and_writes_no_row(self):
        p = self.rec("e1", 1000, *NOTE, env={"SPEND_TS": "2026-12-04T09:00:00"}, ok=False)
        self.assert_refused(p, "2026-12-04T09:00:00", [])

    def test_a_full_form_spend_ts_writes_as_today(self):
        self.rec("e1", 1000, *NOTE, env={"SPEND_TS": "2026-12-04T09:00:00+00:00"})
        row = json.loads(self.rows()[-1])
        self.assertEqual((row["ts"], row["backfilled"]), ("2026-12-04T09:00:00+00:00", True))

    def test_a_wave_open_with_a_bad_spend_ts_is_refused_and_writes_no_row(self):
        p = self.run_("wave", "open", "w1", "--ceiling", "1000", env={"SPEND_TS": "yesterday"}, ok=False)
        self.assert_refused(p, "yesterday", [])

    def test_a_wave_raise_with_a_bad_spend_ts_is_refused_under_its_own_gate(self):
        # the owner's blind review F3: not under spend:wave-raise
        self.run_("wave", "open", "w1", "--ceiling", "1000")
        before = self.rows()
        p = self.run_("wave", "raise", "w1", "--ceiling", "2000", "--decision", "d20261204-aaaaa1",
                      env={"SPEND_TS": "yesterday"}, ok=False)
        self.assert_refused(p, "yesterday", before)

    def test_an_over_ceiling_close_with_a_bad_spend_ts_is_refused_under_its_own_gate(self):
        # the owner's blind review F3: not under spend:over-ceiling
        self.run_("wave", "open", "w1", "--ceiling", "1000")
        self.rec("e1", 2190)
        before = self.rows()
        p = self.run_("wave", "close", "w1", "--decision", "d20261204-aaaaa1", env={"SPEND_TS": "yesterday"}, ok=False)
        self.assert_refused(p, "yesterday", before)

    def test_decision_ts_decision_now_and_spend_ts_share_one_stamp_check(self):
        """Poka-yoke: each of the three reads its variable through decision.stamp_ok, and only stamp_ok uses the
        stamp form; a second copy of the rule fails here."""
        def calls(tree, fn):
            node = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == fn)
            return {ast.unparse(c.func) for c in ast.walk(node) if isinstance(c, ast.Call)}
        dec = ast.parse((RUNTIME / "decision.py").read_text())
        spend = ast.parse((RUNTIME / "spend.py").read_text())
        self.assertIn("stamp_ok", calls(dec, "stamp"))
        self.assertIn("stamp_ok", calls(dec, "now"))
        self.assertIn("decision.stamp_ok", calls(spend, "stamp"))
        users = sorted(n.name for t in (dec, spend) for n in ast.walk(t) if isinstance(n, ast.FunctionDef)
                       and any(isinstance(x, ast.Name) and x.id == "STAMP_FORM" for x in ast.walk(n)))
        self.assertEqual(users, ["stamp_ok"])
        self.assertNotIn("fromisoformat", " ".join(calls(spend, "stamp")))


def load_tests(loader, tests, pattern):
    """Only this file's own tests: the fixture's module holds the other spend tests."""
    return unittest.TestSuite(SpendTs(n) for n in sorted(SpendTs.__dict__) if n.startswith("test_"))


if __name__ == "__main__":
    unittest.main()
