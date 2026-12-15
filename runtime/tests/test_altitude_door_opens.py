"""BK41: a work order opens at its first door event, or its first sealed event when that is earlier, so an architect
run recorded for it in fast mode (no seal) counts for the altitude trigger. With neither, it has no opening, as before.
Standard library only; every test builds scratch repositories in a temporary folder.
"""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_altitude_triggers import Ask  # noqa: E402


class DoorOpens(Ask):
    def door(self, task, ts, route="fast"):
        """A door event for task in the ops ledger, as `bakehouse door --task` writes one."""
        self.ledger.parent.mkdir(parents=True, exist_ok=True)
        with self.ledger.open("a") as f:
            f.write(json.dumps({"ts": ts, "kind": "door", "task": task, "purpose": "door", "outcome": route}) + "\n")

    def test_an_architect_run_after_the_door_counts_with_no_seal(self):
        self.door("T1", "2000-01-01T00:00:00+00:00")
        p = self.change("out", 1, "reader", ok=False)
        self.assertEqual(p.returncode, 1, "no architect run yet")
        self.architect("ar1", "T1")
        p = self.change("out", 1, "reader")
        self.assertEqual(self.lines(p), ["decision: altitude trigger: layer out"])
        self.assertEqual(self.rows()[-1]["triggers"], ["altitude"])

    def test_a_run_before_the_door_does_not_count(self):
        self.architect("ar2", "T2")
        self.door("T2", "2099-01-01T00:00:00+00:00")
        p = self.change("out", 1, "writer", task="T2", ok=False)
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)

    def test_the_earlier_of_door_and_seal_opens_it(self):
        self.seal("T3", "2000-01-01T00:00:00+00:00")
        self.door("T3", "2099-01-01T00:00:00+00:00")
        self.architect("ar3", "T3")
        self.change("out", 1, "parser", task="T3")

    def test_with_no_door_and_no_seal_no_run_counts_and_the_message_says_so(self):
        self.architect("ar4", "T4")
        p = self.change("out", 1, "parser", task="T4", ok=False)
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn("no door event and no sealed event", p.stderr.splitlines()[-1])


if __name__ == "__main__":
    unittest.main()
