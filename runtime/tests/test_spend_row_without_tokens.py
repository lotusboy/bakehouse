"""0.18.20, the backlog's Next up item 3 (0.14.1 review F6): an agent row with no `tokens` that a later row
supersedes (only a hand edit makes one) stopped `spend.sh status`, `report` and `headroom` with a KeyError. Such a
row now adds nothing to the agent's waves; the agent's latest row still gives its total.
Uses test_spend_and_save_report's fixture; only the tests defined here run from this file.
"""
import json
import unittest

import test_spend_and_save_report as sr


class RowWithoutTokens(sr.Spend):
    def hand_edit(self):
        """a1's first row loses its tokens, as a hand edit could leave it; its correction stays."""
        self.run_("wave", "open", "w1", "--ceiling", "100,000")
        self.rec("a1", 30000)
        self.rec("a1", 40000, "--correct")
        lines = self.spent.read_text().splitlines()
        rows = [json.loads(x) for x in lines]
        first = next(i for i, r in enumerate(rows) if r.get("event") == "agent" and r.get("agent") == "a1")
        del rows[first]["tokens"]
        lines[first] = json.dumps(rows[first])
        self.spent.write_text("\n".join(lines) + "\n")

    def test_status_report_and_headroom_read_past_it(self):
        self.hand_edit()
        (w,) = self.status()
        self.assertEqual(w["spent"], 40000)
        p = self.run_("report")
        self.assertIn("40,000", p.stdout)
        self.run_("headroom", "w1", "--est", "10000")


def load_tests(loader, tests, pattern):
    """Only this file's own tests: the fixture's module holds the other spend tests."""
    names = [n for n in RowWithoutTokens.__dict__ if n.startswith("test_")]
    return unittest.TestSuite(RowWithoutTokens(n) for n in sorted(names))


if __name__ == "__main__":
    unittest.main()
