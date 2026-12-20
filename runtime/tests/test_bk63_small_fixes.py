"""BK63: four small fixes. (66) record ops and bakehouse sync refuse an ops file whose committed last line, with no
final newline, has been extended in place. Standard library only.
python3 -m unittest runtime/tests/test_bk63_small_fixes.py
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import ops_ledger  # noqa: E402
import test_records_sync as trs  # noqa: E402 - a module, so its tests are not collected here again


class ExtendedLastLine(trs.Base):
    """66: a committed last line with no final newline, extended in place, is a changed line."""

    OPS = "ops/events/alpha.jsonl"

    def setUp(self):
        super().setUp()
        self.origin_setup()
        self.f = self.records / self.OPS
        self.f.parent.mkdir(parents=True, exist_ok=True)
        self.f.write_bytes(b'{"n": 1}')
        self.rgit("add", "--", self.OPS)
        self.rgit("commit", "-q", "-m", "ops", "--", self.OPS)

    def test_66_a_last_line_extended_in_place_is_changed_and_record_ops_refuses(self):
        self.f.write_bytes(b'{"n": 1}x')
        self.assertEqual(ops_ledger.record_ops_check(self.f)[1], "changed")
        p = self.bakehouse("record", "ops", "-m", "x", cwd=self.repo)
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn(ops_ledger.REFUSALS["changed"] + ", then run this again", p.stdout + p.stderr)
        p = self.bakehouse("sync", "--repo", self.repo)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("the file " + ops_ledger.REFUSALS["changed"], p.stdout.splitlines()[1])

    def test_66_a_newline_then_a_line_after_the_committed_bytes_is_not_changed(self):
        self.f.write_bytes(b'{"n": 1}\n{"n": 2}\n')
        self.assertEqual(ops_ledger.record_ops_check(self.f), (1, None, []))

    def test_66_the_committed_bytes_alone_are_not_changed(self):
        self.assertEqual(ops_ledger.record_ops_check(self.f), (0, None, []))


if __name__ == "__main__":
    unittest.main()
