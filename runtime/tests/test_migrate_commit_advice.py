"""BK35: when `bakehouse setup migrate` refuses because the records worktree holds uncommitted files, its advice
never has the owner commit the ops ledger with a plain git commit. The ops ledger is named with `bakehouse record
ops`, which refuses a sealed, revised or retired line no commit holds (ops_ledger.loose_sealed): such a line goes in
only through a seal's anchor, with its Sealed-line trailer. The other legacy ledgers are named with `bakehouse record
ledgers`; any other file keeps the git line, which never lists the ops ledger. Each test runs the printed commands as
written, so following the advice is what is tested. Standard library only; the scratch project is test_writer_files'
(format 1 until it migrates), and a failed anchor is made as test_loose_seal_trailers makes one.
python3 -m unittest runtime/tests/test_migrate_commit_advice.py
"""

import re
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import bakehouse_setup  # noqa: E402
import ops_ledger  # noqa: E402
import test_loose_seal_trailers as tlst  # noqa: E402 - modules, so their tests are not collected here again
import test_sealed_close as tsc  # noqa: E402
import test_writer_files as twf  # noqa: E402

OPS = "ops/events.jsonl"
COMMAND = re.compile(r"`((?:bakehouse record|git -C) [^`]*)`")


class MigrateCommitAdvice(twf.Base):
    failing_signer = tlst.LooseSealTrailers.failing_signer
    failed_seal = tlst.LooseSealTrailers.failed_seal
    refusals = tlst.LooseSealTrailers.refusals

    def follow(self, out):
        """Run each command the refusal prints, as written, from the project folder (`bakehouse` is this checkout's);
        their exit codes, in order."""
        cmds = COMMAND.findall(out)
        self.assertTrue(cmds, out)
        codes = []
        for c in cmds:
            if c.startswith("bakehouse "):
                c = f"{sys.executable} {twf.BAKEHOUSE} {c[len('bakehouse '):]}"
            codes.append(subprocess.run(c, shell=True, cwd=self.repo, capture_output=True, text=True, env=self.env,
                                        check=False).returncode)
        return cmds, codes

    def loose_sealed_line_never_reaches_head(self, tracked):
        self.commit("W-1: prediction", {self.r("moves.prediction.json"): tsc.GOOD_P,
                                        self.r("moves.baseline.json"): tsc.BASE_M})
        if tracked:
            self.assertEqual(self.seal("first", "moves.prediction.json"), 0)  # anchored: the ops ledger is tracked
        self.failed_seal(name="moves.baseline.json")  # format 1: the ops ledger holds a sealed line HEAD's lacks
        loose = ops_ledger.loose_sealed(self.records / OPS)
        self.assertEqual(len(loose), 1)
        head = self.rgit("rev-parse", "HEAD")
        p = self.migrate(ok=False)
        self.assertEqual(p.returncode, 1, p.stdout)
        self.assertIn("uncommitted changes to tracked files (ops/events.jsonl)" if tracked else
                      "the legacy ledger(s) ops/events.jsonl in", p.stdout)
        self.assertIn("Refused, nothing changed", p.stdout)
        self.assertIn(f"{OPS} with `bakehouse record ops -m records`", p.stdout)
        self.assertIn("goes in only through a seal's anchor", p.stdout)
        self.assertNotIn("git -C", p.stdout)  # no other file: no git line
        cmds, codes = self.follow(p.stdout)
        self.assertEqual((cmds, codes), (["bakehouse record ops -m records"], [1]))  # refused: the line is loose
        self.assertEqual(self.rgit("rev-parse", "HEAD"), head)
        self.assertEqual(ops_ledger.loose_sealed(self.records / OPS), loose)
        self.assertFalse((self.records / "FORMAT").exists())
        # the way the advice names: seal again, and the anchor commits the line with its Sealed-line trailer
        self.assertEqual(self.seal("first", "moves.baseline.json"), 0)
        self.assertEqual(ops_ledger.loose_sealed(self.records / OPS), [])
        self.assertIn(ops_ledger.line_sha(loose[0]), [s for _, s, _ in ops_ledger.sealed_trailers(self.records / OPS)])
        self.migrate("--writer", "alpha")

    def test_a_loose_sealed_line_in_the_tracked_ops_ledger_never_reaches_head_by_the_advice(self):
        self.loose_sealed_line_never_reaches_head(tracked=True)

    def test_a_loose_sealed_line_in_an_untracked_ops_ledger_never_reaches_head_by_the_advice(self):
        self.loose_sealed_line_never_reaches_head(tracked=False)

    def test_each_kind_of_file_is_named_with_its_own_command_and_the_advice_works(self):
        self.flow()
        self.decide("d20261101-aaaaa1")
        (self.records / "notes.txt").write_text("a\n")
        self.commit_records()  # every file tracked
        self.assertEqual(self.note().returncode, 0)  # a door-kind row in the ops ledger: no sealed line
        self.decide("d20261101-aaaaa2")
        (self.records / "notes.txt").write_text("a\nb\n")
        p = self.migrate(ok=False)
        self.assertEqual(p.returncode, 1, p.stdout)
        self.assertIn(f"{OPS} with `bakehouse record ops -m records`", p.stdout)
        self.assertIn("decisions/ledger.jsonl with `bakehouse record ledgers -m records`", p.stdout)
        git_lines = [c for c in COMMAND.findall(p.stdout) if c.startswith("git -C")]
        self.assertEqual(len(git_lines), 1, p.stdout)
        self.assertIn("notes.txt", git_lines[0])
        self.assertNotIn(OPS, git_lines[0])
        self.assertNotIn("decisions/", git_lines[0])
        cmds, codes = self.follow(p.stdout)
        self.assertEqual(codes, [0, 0, 0], (cmds, p.stdout))
        self.assertEqual(self.rgit("status", "--porcelain", "--untracked-files=no"), "")
        self.migrate("--writer", "alpha")

    def test_an_untracked_ops_ledger_is_named_with_record_ops(self):
        self.decide("d20261101-aaaaa1")
        self.assertEqual(self.note().returncode, 0)
        self.assertIn("?? ops/", self.rgit("status", "--porcelain", "--untracked-files=all"))
        p = self.migrate("--writer", "alpha", ok=False)
        self.assertEqual(p.returncode, 1, p.stdout)
        self.assertIn("not committed", p.stdout)
        self.assertIn(f"{OPS} with `bakehouse record ops -m records`", p.stdout)
        self.assertIn("decisions/ledger.jsonl with `bakehouse record ledgers -m records`", p.stdout)
        self.assertIn("goes in only through a seal's anchor", p.stdout)
        self.assertNotIn("git -C", p.stdout)
        cmds, codes = self.follow(p.stdout)
        self.assertEqual(codes, [0, 0], (cmds, p.stdout))
        self.migrate("--writer", "alpha")

    def test_a_tracked_file_whose_name_holds_a_space_is_quoted_once_and_the_git_line_commits_it(self):
        """F4: git status --porcelain prints such a name inside double quotes; the advice reads names unquoted
        (-z) and quotes each once, so the git line, run as printed, commits the file."""
        self.decide("d20261101-aaaaa1")
        (self.records / "my notes.txt").write_text("a\n")
        self.commit_records()  # every file tracked
        (self.records / "my notes.txt").write_text("a\nb\n")
        p = self.migrate(ok=False)
        self.assertEqual(p.returncode, 1, p.stdout)
        self.assertIn("uncommitted changes to tracked files (my notes.txt)", p.stdout)
        git_lines = [c for c in COMMAND.findall(p.stdout) if c.startswith("git -C")]
        self.assertEqual(len(git_lines), 1, p.stdout)
        self.assertIn("add -- 'my notes.txt' && ", git_lines[0])
        self.assertNotIn('"', git_lines[0])
        cmds, codes = self.follow(p.stdout)
        self.assertEqual(codes, [0], (cmds, p.stdout))
        self.assertEqual(self.rgit("status", "--porcelain", "--untracked-files=no"), "")
        self.assertEqual(self.rgit("show", "HEAD:my notes.txt"), "a\nb")
        self.migrate("--writer", "alpha")

    def test_porcelain_names_are_read_unquoted_and_a_renames_old_name_is_skipped(self):
        """The -z reading both migrate refusals use: each entry's name as git holds it; a rename's or copy's second
        field (its old name) is not an entry."""
        out = " M my notes.txt\0R  new name\0old name\0?? ops/events.jsonl\0C  b\0a\0"
        self.assertEqual(bakehouse_setup.porcelain(out), [(" M", "my notes.txt"), ("R ", "new name"),
                                                          ("??", "ops/events.jsonl"), ("C ", "b")])
        self.assertEqual(bakehouse_setup.porcelain(""), [])


def load_tests(loader, tests, pattern):
    """Only this file's own tests: the fixture's modules hold other tests."""
    names = [n for n in MigrateCommitAdvice.__dict__ if n.startswith("test_")]
    return unittest.TestSuite(MigrateCommitAdvice(n) for n in sorted(names))


if __name__ == "__main__":
    unittest.main()
