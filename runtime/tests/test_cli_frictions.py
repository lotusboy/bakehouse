"""0.18.14, from the second project's STATUS 10 note 2: three command-line frictions, each cost one retry.
1. decision.sh ask --fix-round takes fix<N>, the round's file suffix, as N; the ledger keeps the whole number.
2. bakehouse door given a work-order id as a path, with no such path, says to give it as --task.
3. bakehouse sync run from the records worktree says to run it from the project's repo root (or --repo).
Standard library only; scratch projects in a temporary folder.
python3 -m unittest test_cli_frictions.py
"""

import json
import unittest

import test_answer_options as ao
import test_run_folders as rf


class FixRoundSuffix(ao.AnswerOptions):
    def opened(self, value):
        return self.run_("ask", "--category", "process", "--question", "Fix the reader's column order?",
                         "--option", "fix", "--option", "leave", "--recommendation", "fix", "--confidence", "0.9",
                         "--evidence-kind", "measured", "--evidence", "WIP.md", *self.grounded, "--task", "W-1",
                         "--fix-round", value, "--upstream", "the upstream writer drops the column order",
                         "--layer", "in", "--owners", "1", "--area", "reader", ok=False)

    def asks(self):
        return [json.loads(x) for x in self.decisions.read_text().splitlines() if '"ask"' in x]

    def test_fix1_is_taken_as_1_and_stored_as_a_whole_number(self):
        p = self.opened("fix1")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(self.asks()[-1]["fixRound"], 1)

    def test_a_plain_number_still_works(self):
        p = self.opened("1")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(self.asks()[-1]["fixRound"], 1)

    def test_another_word_is_refused_and_names_both_forms(self):
        p = self.opened("first")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("--fix-round", p.stderr)
        self.assertIn("1 or fix1", p.stderr)


class DoorAndSync(rf.Project):
    def test_door_given_a_work_order_id_as_a_path_names_task(self):
        rc, out = self.bakehouse("door", "W-16")
        self.assertEqual(rc, 2, out)
        self.assertIn("W-16 is a work-order id, not a path here: give it as --task W-16", out)

    def test_door_given_a_real_path_still_reads_it(self):
        rc, out = self.bakehouse("door", "src/app.py")
        self.assertNotIn("is a work-order id", out)
        self.assertEqual(rc, 0, out)

    def test_sync_from_the_records_worktree_names_the_repo_root(self):
        rc, out = self.bakehouse("sync", cwd=self.records)
        self.assertNotEqual(rc, 0, out)
        self.assertIn("is the records worktree: run bakehouse sync from the project's repo root", out)
        self.assertIn(f"--repo {self.repo}", out)


def load_tests(loader, tests, pattern):
    """Only this file's own tests: the harness classes' tests run from their own files."""
    suite = unittest.TestSuite()
    for cls in (FixRoundSuffix, DoorAndSync):
        for name in sorted(n for n in vars(cls) if n.startswith("test_")):
            suite.addTest(cls(name))
    return suite


if __name__ == "__main__":
    unittest.main()
