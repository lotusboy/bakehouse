"""0.18.20, the backlog's Next up item 3, its second half (0.14.2 review): hand-made decision rows stopped
`decision.sh ask` with a KeyError after its own row was written. An ask row with no `ts` crashed the autonomy
stats (decision.py stats, the reversal window's sort); a row of another kind carrying a decision id was folded in
as an outcome. Now an ask with no ts is skipped with a note naming its file and line, and only answer and outcome
rows join a decision.
Uses test_decision_ledger's fixture; only the tests defined here run from this file.
"""
import json
import unittest

import test_decision_ledger as tdl


class HandMadeRows(tdl.Ledger):
    def again(self):
        return self.run_("ask", "--category", "spend", "--question", "Again?", "--option", "yes", "--option", "no",
                         "--recommendation", "yes", "--confidence", "0.9", "--evidence-kind", "measured",
                         "--evidence", "WIP.md", *self.grounded, ok=False)

    def test_an_ask_with_no_ts_is_skipped_with_a_note_and_ask_still_works(self):
        self.ask()
        rows = self.rows()
        del rows[0]["ts"]
        self.decisions.write_text("".join(json.dumps(r) + "\n" for r in rows))
        p = self.again()
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("line 1: an ask with no ts; skipped", p.stderr)

    def test_a_row_of_another_kind_with_a_decision_id_is_not_an_outcome(self):
        did = self.ask()
        with self.decisions.open("a") as f:
            f.write(json.dumps({"kind": "note", "id": did, "ts": "2026-10-10T11:00:00+01:00"}) + "\n")
        p = self.again()
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertNotIn("Traceback", p.stderr)


def load_tests(loader, tests, pattern):
    """Only this file's own tests: the fixture's module holds the other decision tests."""
    names = [n for n in HandMadeRows.__dict__ if n.startswith("test_")]
    return unittest.TestSuite(HandMadeRows(n) for n in sorted(names))


if __name__ == "__main__":
    unittest.main()
