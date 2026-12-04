"""0.18.42 (review of v0.18.34, group 6, D3): the door counted a token correction of an old architect run
(`spend.sh record --correct`, a new row with corrects true) as a look made at the correction's time, so trouble
after the real look stopped counting. Now a correction row is not a look: the look's time is its run's own row."""
import json
import time
import unittest

import test_door_reset
from test_door_reset import iso


class LookCorrection(test_door_reset.DoorReset):
    def correct_last_look(self):
        ledger = self.records() / "spend" / "ledger.jsonl"
        rows = ledger.read_text().splitlines()
        fixed = dict(json.loads(rows[-1]), tokens=20000, corrects=True, ts=iso(int(time.time())))
        ledger.write_text("\n".join(rows + [json.dumps(fixed)]) + "\n")

    def test_a_token_correction_of_an_old_look_is_not_a_new_look(self):
        self.busy_before()
        for wo in ("A4", "A5"):
            self.commit(f"{wo}: x", "src/a.py")
            self.trouble(wo, days_ago=1)
        self.look()
        self.correct_last_look()
        out = self.door("src/a.py")
        self.assertEqual((out["route"], [r["rule"] for r in out["reasons"]]), ("normal", ["fast-visits", "reset"]))
        self.assertEqual(out["countedFrom"], iso(self.t))


def load_tests(loader, tests, pattern):
    """Only this file's own tests, not the ones inherited."""
    return unittest.TestSuite(LookCorrection(n) for n in sorted(n for n in LookCorrection.__dict__
                                                                if n.startswith("test_")))


if __name__ == "__main__":
    unittest.main()
