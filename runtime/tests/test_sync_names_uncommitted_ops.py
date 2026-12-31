"""BK59: `bakehouse sync` names this writer's ops lines that no commit holds, after its result line (a failed one too),
with `bakehouse record ops` as the command that commits them; nothing new when there are none, or in records format 1.
python3 -m unittest runtime/tests/test_sync_names_uncommitted_ops.py
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_records_sync as trs  # noqa: E402 - a module, so its tests are not collected here again

LEVEL = "bakehouse sync: the records are level with origin/bakehouse-records\n"


class UncommittedOps(trs.Base):

    def add_lines(self, rel, n):
        f = self.records / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        with f.open("a") as h:
            h.write("".join('{"kind": "note", "n": %d}\n' % i for i in range(n)))

    def run_sync(self):
        return self.bakehouse("sync", "--repo", self.repo)

    def test_three_lines_in_no_commit_are_named_after_the_level_line(self):
        self.origin_setup()
        self.add_lines("ops/events/alpha.jsonl", 3)
        p = self.run_sync()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(p.stderr, "")
        lines = p.stdout.splitlines()
        self.assertEqual(lines[0] + "\n", LEVEL)
        self.assertEqual(len(lines), 2, p.stdout)
        self.assertIn("bakehouse sync: 3 of this writer's ops lines are in no commit", lines[1])
        self.assertIn("`bakehouse record ops", lines[1])

    def test_a_file_no_commit_holds_counts_all_its_lines(self):
        self.origin_setup()
        self.rgit("config", "bakehouse.writer", "gamma")
        self.add_lines("ops/events/gamma.jsonl", 4)
        p = self.run_sync()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("bakehouse sync: 4 of this writer's ops lines are in no commit", p.stdout)

    def test_none_in_no_commit_is_the_output_as_before(self):
        self.origin_setup()
        self.assertEqual(self.rgit("status", "--porcelain", "--", "ops"), "")
        p = self.run_sync()
        self.assertEqual((p.returncode, p.stdout, p.stderr), (0, LEVEL, ""))

    def test_a_failed_sync_still_names_them_and_exits_1(self):
        self.origin_setup()
        self.origin.rename(self.origin.with_name("away.git"))
        self.add_lines("ops/events/alpha.jsonl", 2)
        p = self.run_sync()
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertTrue(p.stderr.startswith("bakehouse sync: offline"), p.stderr)
        self.assertEqual(len(p.stdout.splitlines()), 1, p.stdout)
        self.assertIn("bakehouse sync: 2 of this writer's ops lines are in no commit", p.stdout)

    def commit_ops(self, rel):
        self.rgit("add", "--", rel)
        self.rgit("commit", "-q", "-m", "ops", "--", rel)

    def test_one_line_added_to_a_committed_file_is_named(self):
        self.origin_setup()
        self.add_lines("ops/events/alpha.jsonl", 2)
        self.commit_ops("ops/events/alpha.jsonl")
        self.add_lines("ops/events/alpha.jsonl", 1)
        p = self.run_sync()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("bakehouse sync: 1 of this writer's ops lines are in no commit", p.stdout)

    def test_a_nul_byte_in_a_committed_file_does_not_hide_the_count(self):
        self.origin_setup()
        f = self.records / "ops/events/alpha.jsonl"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(b'{"kind": "note", "n": "\x00"}\n')
        self.commit_ops("ops/events/alpha.jsonl")
        self.add_lines("ops/events/alpha.jsonl", 2)
        p = self.run_sync()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("bakehouse sync: 2 of this writer's ops lines are in no commit", p.stdout)

    def test_a_byte_that_is_not_utf8_does_not_hide_the_count(self):
        self.origin_setup()
        self.add_lines("ops/events/alpha.jsonl", 1)
        self.commit_ops("ops/events/alpha.jsonl")
        with (self.records / "ops/events/alpha.jsonl").open("ab") as h:
            h.write(b'{"kind": "note", "t": "\xff"}\n{"kind": "note"}\n')
        p = self.run_sync()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("bakehouse sync: 2 of this writer's ops lines are in no commit", p.stdout)

    def test_records_format_1_says_nothing_new(self):
        self.origin_setup(migrate=False)
        self.add_lines("ops/events.jsonl", 3)
        p = self.run_sync()
        self.assertEqual((p.returncode, p.stdout, p.stderr), (0, LEVEL + "bakehouse sync: 3 of this writer's ops lines "
                         "are in no commit, so no sync moves them: `bakehouse record ops -m \"<message>\"` commits "
                         "them\n", ""))


if __name__ == "__main__":
    unittest.main()
