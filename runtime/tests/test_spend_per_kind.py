"""BK27 (the audit's F12 and F13, amendment 1): a stop line is sized as a backstop above the role's highest measured
spend, so `spend.sh report` gives, per kind, the count of agents and the median and highest of each agent's latest
spend (a correction replaces the row it corrects), beside the start-up medians. Standard library only; builds a
scratch project (test_team_roles.Fixture) and reads the report as test_start_up does."""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_start_up as tsu  # noqa: E402
import test_team_roles as ttr  # noqa: E402


class PerKind(ttr.Fixture):
    report = tsu.StartUp.report

    def test_spend_report_gives_each_kinds_count_median_and_highest_of_each_agents_latest_spend(self):
        # each kind's highest agent comes first, so the last value is not the highest (blind review F3); the
        # estimate is left out of the figures (F2)
        rows = [("architect", "a3", 124_399), ("architect", "a1", 68_342), ("architect", "a2", 85_363),
                ("reviewer", "r2", 180_000), ("reviewer", "r1", 100_000), ("reviewer", "r1", 120_000),
                ("reviewer", "r9", 400_000, "estimate")]
        f = self.records / "spend" / "ledger.jsonl"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("".join(json.dumps({"ts": "2026-12-08T10:00:00+00:00", "event": "agent", "agent": agent,
                                         "label": "x", "tokens": n, "wave": None, "kind": kind,
                                         "source": src[0] if src else "harness"}) + "\n"
                                 for kind, agent, n, *src in rows))
        text = self.report()
        part = text[text.index("spend per agent by kind"):].splitlines()
        self.assertEqual(part[1:3], ["  architect: 3 agents, median 85,363, highest 124,399",
                                     "  reviewer: 2 agents, median 150,000, highest 180,000"])  # r1's 100,000 replaced


def load_tests(loader, tests, pattern):
    """Only this file's own tests: the fixture's module holds other tests."""
    names = [n for n in PerKind.__dict__ if n.startswith("test_")]
    return unittest.TestSuite(PerKind(n) for n in sorted(names))


if __name__ == "__main__":
    unittest.main()
