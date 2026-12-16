"""BK39 (7): records-check does not flag a record closed under predictions off: the close's own record of the skip
(run_mode.SKIP in its work-order-closed event) clears the change job's prediction, baseline and measured artefacts in
the folders that hold no prediction, and its close counts as closed when the files it hashed match. A record not
closed that way is flagged as in 0.18.54.
Standard library only; every test builds scratch repositories in a temporary folder.
"""

import json
import re
import sys
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))
import test_run_folders as rf  # noqa: E402
from test_run_mode import ModeProject  # noqa: E402

ARTEFACTS = {"change.prediction", "change.baseline", "change.measured"}


class RecordsCheckUnderMode(ModeProject):
    def fast_record(self):
        self.commit("W-1: the change", {"src/app.py": "v = 2\n"})
        self.rcommit("W-1: record", {"result.md": "built\n"})

    def register(self):
        out = self.t / "records.json"
        rc, text = self.run_tool(["python3", str(rf.RUNTIME / "records-check.py"), "--repo", str(self.repo),
                                  "--register", str(out), "--as-of", "2026-11-10", "--since", "2026-11-01"])
        self.assertEqual(rc, 0, text)
        return json.loads(out.read_text())

    def flags(self, reg):
        return {f["rule"]: f for f in reg["flags"] if f["workOrder"] == "W-1"}

    def test_a_record_closed_under_predictions_off_is_not_flagged(self):
        self.set_mode("fast")
        self.fast_record()
        rc, out = self.gate("close", "W-1")
        self.assertEqual(rc, 0, out)
        reg = self.register()
        self.assertEqual(reg["workOrders"]["W-1"]["close"], "closed")
        self.assertEqual(self.flags(reg), {})

    def close_before_receipts(self):
        """W-1 closed under fast as before close receipts: close's own event with its receipt taken off."""
        self.set_mode("fast")
        self.fast_record()
        self.assertEqual(self.gate("close", "W-1")[0], 0)
        evs = self.events()
        evs[max(n for n, e in enumerate(evs) if e["kind"] == "work-order-closed")].pop("receipt")
        self.ledger.write_text("".join(json.dumps(e) + "\n" for e in evs))

    def test_a_receipt_backfilled_for_that_close_is_not_flagged(self):  # merge of 0.18.57 with close receipts
        self.close_before_receipts()
        rc, out = self.run_tool(["python3", str(rf.RUNTIME / "records-check.py"), "--repo", str(self.repo),
                                 "--as-of", "2026-11-10", "--since", "2026-11-01", "--backfill-receipts", "--write"])
        self.assertEqual(rc, 0, out)
        self.assertIn("W-1\twrite", out)
        self.assertEqual(self.flags(self.register()), {})

    def test_a_file_changed_after_that_close_is_a_hash_mismatch(self):
        self.set_mode("fast")
        self.fast_record()
        self.assertEqual(self.gate("close", "W-1")[0], 0)
        self.rcommit("W-1: edited", {"result.md": "built, then edited\n"})
        reg = self.register()
        self.assertEqual(reg["workOrders"]["W-1"]["close"], "hash-mismatch")
        self.assertIn("close", self.flags(reg))
        self.assertFalse(ARTEFACTS & set(self.flags(reg)))

    def test_a_receipt_close_whose_hashed_file_changed_is_a_hash_mismatch(self):  # BK47 ruling B (d20261216-4cb6ff)
        self.set_mode("fast")
        self.fast_record()
        self.assertEqual(self.gate("close", "W-1")[0], 0)
        self.assertIn("receipt", [e for e in self.events() if e["kind"] == "work-order-closed"][-1])
        self.rcommit("W-1: edited", {"result.md": "built, then edited\n"})
        reg = self.register()
        self.assertEqual(reg["workOrders"]["W-1"]["close"], "hash-mismatch")
        self.assertIn("close", self.flags(reg))

    def test_a_later_close_not_under_the_mode_is_flagged(self):  # BK39 review F5 (M8): the latest close decides
        self.set_mode("fast")
        self.fast_record()
        self.assertEqual(self.gate("close", "W-1")[0], 0)
        self.set_mode("normal", did="d20261210-bbbbbb")
        rc, out = self.gate("close", "W-1")
        self.assertEqual(rc, 1, out)
        ids = re.findall(r"^  - (R-[0-9a-f]{6}):", out, re.M)
        env = dict(self.env, PREDICT_GATE_CLOSE_OVERRIDE="owner: x | covers: " + ",".join(ids))
        rc, out = self.gate("close", "W-1", env=env)
        self.assertEqual(rc, 0, out)
        self.assertLessEqual(ARTEFACTS, set(self.flags(self.register())))

    def test_a_record_not_closed_under_the_mode_is_flagged_as_before(self):
        self.fast_record()
        reg = self.register()
        self.assertEqual(reg["workOrders"]["W-1"]["close"], "not-closed")
        self.assertLessEqual(ARTEFACTS | {"close"}, set(self.flags(reg)))
        self.set_mode("fast")  # the mode now, with no close under it, clears nothing
        self.assertLessEqual(ARTEFACTS | {"close"}, set(self.flags(self.register())))


if __name__ == "__main__":
    unittest.main()
