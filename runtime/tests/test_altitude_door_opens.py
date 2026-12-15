"""BK41: a work order opens at its first sealed event, or, when it has none (fast mode writes no seal), at its first
door event, so an architect run recorded for it in fast mode counts for the altitude trigger; with the door as its
opening, a run counts only after an earlier altitude ask on the task, so the route's own opening architect check does
not pass the first one (fast is no lighter than normal). With neither, it has no opening, as before. A door event cannot be back-dated by hand (ops-event.sh refuses OPS_TS on one).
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
        self.change("out", 1, "reader", options=("go on", "architect check first"), declare=True)  # the first ask
        self.architect("ar1", "T1")
        p = self.change("out", 1, "reader")
        self.assertEqual(self.lines(p), ["decision: altitude trigger: layer out"])
        self.assertEqual(self.rows()[-1]["triggers"], ["altitude"])

    def test_a_run_before_the_door_does_not_count(self):
        self.architect("ar2", "T2")
        self.door("T2", "2099-01-01T00:00:00+00:00")
        p = self.change("out", 1, "writer", task="T2", ok=False)
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)

    def test_in_fast_mode_the_opening_run_does_not_pass_the_first_ask(self):  # the owner's blind review, NOTE 1
        self.door("T7", "2000-01-01T00:00:00+00:00", route="look-around")
        self.architect("ar7", "T7")
        p = self.change("out", 1, "reader", task="T7", ok=False)
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)

    def test_with_a_seal_the_seal_opens_it_whatever_the_door(self):
        self.seal("T3", "2000-01-01T00:00:00+00:00")
        self.door("T3", "2099-01-01T00:00:00+00:00")
        self.architect("ar3", "T3")
        self.change("out", 1, "parser", task="T3")

    def test_a_look_arounds_opening_run_before_the_seal_does_not_count(self):  # review F1
        self.door("T5", "2000-01-01T00:00:00+00:00", route="look-around")
        self.architect("ar5", "T5")
        self.seal("T5", "2099-01-01T00:00:00+00:00")
        p = self.change("out", 1, "reader", task="T5", ok=False)
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)

    def test_ops_event_refuses_a_back_dated_door_event(self):  # review F2
        args = [str(self.rt / "ops-event.sh"), "door", "T6", "door", "-", "-", "-", "-", "-", "fast", "reasons"]
        p = self.run_(args, env={"OPS_TS": "2000-01-01T00:00:00+00:00"})
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn("a door event is stamped now", p.stderr)
        p = self.run_(args)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)

    def test_with_no_door_and_no_seal_no_run_counts_and_the_message_says_so(self):
        self.architect("ar4", "T4")
        p = self.change("out", 1, "parser", task="T4", ok=False)
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn("no door event and no sealed event", p.stderr.splitlines()[-1])


if __name__ == "__main__":
    unittest.main()
