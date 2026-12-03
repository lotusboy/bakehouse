"""0.18.19, the backlog's Next up item 2 (0.12.1 review, and its F2): a failed commit left a staged change behind.
1. reserve.drop's take-back under a later commit stages a checkout or rm, then commits it. When the commit failed,
   the change stayed staged, and the refusal's advice (`git revert --no-edit <sha>`) then failed on it. Now the path
   is put back as HEAD holds it before the refusal, so the advice works.
2. ops_ledger.anchor puts a refused line's index entry back; when that unstage also failed (git's index lock held
   past the retries), it said nothing. Now its answer says the file may still be staged, and how to unstage it.
Uses test_reservations' machines; only the tests defined here run from this file.
"""
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_records_sync as trs  # noqa: E402
import test_reservations as tr  # noqa: E402


class TakeBack(tr.Base):
    def test_a_failed_take_back_commit_leaves_the_path_as_head_holds_it_and_the_advice_works(self):
        sys.path.insert(0, str(trs.RUNTIME))
        import reserve
        self.origin_setup()
        self.local_commit(self.records, "reservations/W-9", "{}\n")
        sha = self.rgit("rev-parse", "HEAD")
        self.local_commit(self.records, "notes/after.txt", "a seal's commit, after it\n")
        hooks = self.repo.parent / "failing-hooks"
        hooks.mkdir()
        (hooks / "pre-commit").write_text("#!/bin/sh\necho refused by a hook >&2\nexit 1\n")
        (hooks / "pre-commit").chmod(0o755)
        self.g(self.records, "config", "core.hooksPath", str(hooks))
        with self.assertRaises(reserve.Refused) as e:
            reserve.drop(self.records, "reservations/W-9", sha)
        self.assertIn(f"revert --no-edit {sha}", str(e.exception))
        self.assertEqual(self.g(self.records, "status", "--porcelain", "--", "reservations/W-9"), "")
        self.assertTrue((self.records / "reservations" / "W-9").exists())
        self.g(self.records, "config", "--unset", "core.hooksPath")
        self.g(self.records, "revert", "--no-edit", sha)
        self.assertFalse((self.records / "reservations" / "W-9").exists())


class AnchorUnstage(unittest.TestCase):
    def test_a_failed_unstage_says_the_file_may_still_be_staged_and_how_to_unstage_it(self):
        import tempfile
        sys.path.insert(0, str(trs.RUNTIME))
        import ops_ledger
        with tempfile.TemporaryDirectory() as d:
            top = Path(d) / "repo"
            subprocess.run(["git", "init", "-q", str(top)], check=True)
            ledger = top / "ops" / "events.jsonl"
            ledger.parent.mkdir()
            ledger.write_text('{"a": 1}\n')
            real = subprocess.run

            def run(args, *a, **kw):
                if "commit" in args:
                    return subprocess.CompletedProcess(args, 128, "", "fatal: Unable to create '.git/index.lock'")
                if "rm" in args or "update-index" in args:
                    return subprocess.CompletedProcess(args, 128, b"", b"fatal: index.lock exists")
                return real(args, *a, **kw)

            with mock.patch.object(ops_ledger.subprocess, "run", side_effect=run), \
                    mock.patch.object(ops_ledger.time, "sleep"):
                why = ops_ledger.anchor(ledger, b'{"a": 1}', "ops: a line")
            self.assertIn("index.lock", why)
            self.assertIn("ops/events.jsonl may still be staged", why)
            self.assertIn("reset -q -- ops/events.jsonl", why)

    def test_a_successful_unstage_adds_nothing(self):
        import tempfile
        sys.path.insert(0, str(trs.RUNTIME))
        import ops_ledger
        with tempfile.TemporaryDirectory() as d:
            top = Path(d) / "repo"
            subprocess.run(["git", "init", "-q", str(top)], check=True)
            ledger = top / "ops" / "events.jsonl"
            ledger.parent.mkdir()
            ledger.write_text('{"a": 1}\n')
            real = subprocess.run

            def run(args, *a, **kw):
                if "commit" in args:
                    return subprocess.CompletedProcess(args, 128, "", "fatal: Unable to create '.git/index.lock'")
                return real(args, *a, **kw)

            with mock.patch.object(ops_ledger.subprocess, "run", side_effect=run), \
                    mock.patch.object(ops_ledger.time, "sleep"):
                why = ops_ledger.anchor(ledger, b'{"a": 1}', "ops: a line")
            self.assertNotIn("may still be staged", why)
            st = real(["git", "-C", str(top), "status", "--porcelain"], capture_output=True, text=True).stdout
            self.assertIn("?? ops/", st)


def load_tests(loader, tests, pattern):
    """Only this file's own tests: the fixtures' modules hold the other records and reservation tests."""
    suite = unittest.TestSuite()
    for cls in (TakeBack, AnchorUnstage):
        suite.addTests(cls(n) for n in sorted(cls.__dict__) if n.startswith("test_"))
    return suite


if __name__ == "__main__":
    unittest.main()
