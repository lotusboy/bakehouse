"""BK79: the released view calls a line the work order's own only when a non-merge commit whose subject names the
work order added it; every other line is released. A commit that deletes or changes at least one released line of a
released file reads `released lines changed`; a commit that deletes only the work order's own lines, or none, reads
`added lines only`. Who added a line is git blame's answer for the file at the commit's parent; the deleted lines are
the old-side ranges of git diff -U0.
Standard library only; every test builds scratch repositories in a temporary folder.
"""

import os
import shutil
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_run_folders as rf  # noqa: E402

APP, CASE = "tests/test_app.py", "tests/data/case.txt"
OLD = "def test_v():\n    assert v == 1\n"
NEW = "def test_v():\n    assert v == 2\n"
MORE = OLD + "\n\ndef test_w():\n    assert w == 5\n"
CHANGED = "released lines changed, no forced-by line"
ADDED = "added lines only"
NO_ID = ", commit names no work order"


def w(n, base=MORE):
    return base.replace("w == 5", f"w == {n}")


class OwnLines(rf.Project):
    def setUp(self):
        super().setUp()
        self.commit("released tests", {APP: OLD, CASE: "one\ntwo\nthree\nfour\n", "tests/data/blob.bin": "a\0b\n",
                                       'tests/data/a"b.txt': "one\n"})
        self.lines = []  # the lines the view owes, oldest commit first

    def head(self):
        return self.git(self.repo, "rev-parse", "HEAD")[:8]

    def view(self):
        rc, out = self.gate("released", "W-1")
        self.assertEqual(rc, 0, out)
        return out.splitlines()

    def does(self, subject, files, what=None, path=APP, trailers=()):
        """One commit; with `what`, the view owes a line for the commit and the path."""
        self.commit(subject, files, *trailers)
        if what:
            self.lines.append(f"released file {path}: commit {self.head()}, {what}")

    def lane(self, name, subject, files):
        self.git(self.repo, "checkout", "-q", "-b", name)
        self.commit(subject, files)
        self.git(self.repo, "checkout", "-q", "main")

    def merge(self, subject, branch, files=None):
        self.git(self.repo, "merge", "-q", "--no-commit", "--no-ff", branch, check=False)
        self.write(self.repo, files or {})
        self.git(self.repo, "add", "-A")
        self.git(self.repo, "commit", "-q", "-m", subject)

    def test_a_line_the_work_order_added_and_changes_again_reads_added_lines_only(self):
        self.does("W-1: a new case", {APP: MORE}, ADDED)
        self.does("W-1: its value", {APP: w(6)}, ADDED)
        self.does("W-1: its value again, with a trailer", {APP: w(7)}, ADDED + ", forced by: expected (1)",
                  trailers=("Released-test-forced-by: expected (1)",))
        # a line added straight after a released line is no deleted line: only the work order's own line is blamed
        self.does("W-1: its value, and a new line under a released one",
                  {APP: w(8).replace("def test_v():\n", "def test_v():\n    # v is pinned\n")}, ADDED)
        self.assertEqual(self.view(), self.lines)

    def test_one_released_line_among_the_work_order_s_own_reads_released_lines_changed(self):
        self.does("W-1: a new case", {APP: MORE}, ADDED)
        self.does("W-1: its value, and the released value", {APP: w(6, NEW + MORE[len(OLD):])}, CHANGED)
        self.assertEqual(self.view(), self.lines)

    def test_a_released_line_the_work_order_replaced_is_its_own_afterwards(self):
        self.does("W-1: the test that pins v", {APP: NEW}, CHANGED)
        self.does("W-1: and pins it again", {APP: NEW.replace("v == 2", "v == 3")}, ADDED)
        self.assertEqual(self.view(), self.lines)

    def test_a_line_a_merge_brought_in_is_released(self):
        # the file before the work order's first commit does not hold the line: the yardstick is who added it
        self.does("W-1: the change", {"src/app.py": "v = 2\n"})
        self.lane("lane", "W-2: another job's case", {APP: MORE})
        self.merge("W-1: merge the lane", "lane")
        self.assertEqual(self.view(), [])
        self.does("W-1: the other job's value", {APP: w(6)}, CHANGED)
        self.assertEqual(self.view(), self.lines)

    def test_a_line_a_merge_commit_wrote_is_released_though_the_merge_names_the_work_order(self):
        self.does("W-1: the change", {"src/app.py": "v = 2\n"})
        self.lane("lane", "W-2: the lane", {"src/z.py": "z\n"})
        self.merge("W-1: merge the lane", "lane", {APP: MORE})
        self.lines.append(f"released file {APP}: commit {self.head()}, {CHANGED}, merge commit")
        self.does("W-1: the merge's value", {APP: w(6)}, CHANGED)
        self.assertEqual(self.view(), self.lines)

    def test_a_line_of_the_work_order_s_own_commit_on_a_merged_lane_is_its_own(self):
        self.does("W-1: the change", {"src/app.py": "v = 2\n"})
        self.lane("lane", "W-1: a new case, on a lane", {APP: MORE})
        self.lines.append(f"released file {APP}: commit {self.git(self.repo, 'rev-parse', 'lane')[:8]}, {ADDED}")
        self.merge("W-1: merge the lane", "lane")
        self.does("W-1: its value", {APP: w(6)}, ADDED)
        self.assertEqual(self.view(), self.lines)

    def test_a_file_renamed_inside_the_work_order_is_blamed_under_the_name_each_commit_gives(self):
        new = "tests/test_application.py"
        self.git(self.repo, "mv", APP, new)
        self.does("W-1: a better name", None, f"renamed to {new}, no forced-by line")
        self.does("W-1: a new case", {new: MORE}, ADDED, new)
        self.does("W-1: its value", {new: w(6)}, ADDED, new)
        self.does("W-1: the released value", {new: w(6, NEW + MORE[len(OLD):])}, CHANGED, new)
        self.assertEqual(self.view(), self.lines)

    def test_a_line_a_commit_with_no_tracker_id_added_is_released_and_a_line_it_changes_is_judged_alike(self):
        self.does("W-1: the change", {"src/app.py": "v = 2\n"})
        self.does("a new case, no id", {APP: MORE}, ADDED + NO_ID)
        self.does("W-1: its value", {APP: w(6)}, CHANGED)
        self.does("the value again, no id", {APP: w(7)}, ADDED + NO_ID)  # it deletes only W-1's own line
        self.does("W-1: and again", {APP: w(8)}, CHANGED)  # the line of the commit with no id
        self.assertEqual(self.view(), self.lines)

    def test_a_line_of_another_work_order_s_commit_whose_message_holds_the_id_is_released(self):
        self.commit("W-2: another job's case", {APP: MORE}, "It follows W-1.")
        self.does("W-1: the other job's value", {APP: w(6)}, CHANGED)
        self.assertEqual(self.view(), self.lines)

    def test_a_moved_released_line_reads_released_lines_changed_and_is_the_work_order_s_own_afterwards(self):
        self.does("W-1: one goes last", {CASE: "two\nthree\nfour\none\n"}, CHANGED, CASE)
        self.does("W-1: and changes", {CASE: "two\nthree\nfour\n1\n"}, ADDED, CASE)
        self.assertEqual(self.view(), self.lines)

    def test_the_released_copy_of_a_line_the_work_order_also_added_is_released(self):
        # by count the file holds `one` as often as before the work order: the yardstick is the line's place
        self.does("W-1: one more one", {CASE: "one\ntwo\nthree\nfour\none\n"}, ADDED, CASE)
        self.does("W-1: the first one goes", {CASE: "two\nthree\nfour\none\n"}, CHANGED, CASE)
        self.assertEqual(self.view(), self.lines)

    def test_a_released_line_removed_and_put_back_is_the_work_order_s_own_afterwards(self):
        self.does("W-1: two goes", {CASE: "one\nthree\nfour\n"}, CHANGED, CASE)
        self.does("W-1: two is back", {CASE: "one\ntwo\nthree\nfour\n"}, ADDED, CASE)
        self.does("W-1: two changes", {CASE: "one\n2\nthree\nfour\n"}, ADDED, CASE)
        self.assertEqual(self.view(), self.lines)

    def test_a_commit_that_puts_a_line_back_and_removes_another_released_line_reads_released_lines_changed(self):
        self.does("W-1: two goes", {CASE: "one\nthree\nfour\n"}, CHANGED, CASE)
        self.does("W-1: two is back, four goes", {CASE: "one\ntwo\nthree\n"}, CHANGED, CASE)
        self.assertEqual(self.view(), self.lines)

    def test_a_binary_file_reads_released_lines_changed(self):
        self.does("W-1: the blob", {"tests/data/blob.bin": "a\0c\n"}, CHANGED, "tests/data/blob.bin")
        self.does("W-1: the blob again", {"tests/data/blob.bin": "a\0d\n"}, CHANGED, "tests/data/blob.bin")
        self.assertEqual(self.view(), self.lines)

    def test_a_file_whose_name_git_quotes_reads_as_before(self):
        # the named limit: git cannot be asked about the quoted name, so the work order's own line reads released
        quoted = r'"tests/data/a\"b.txt"'
        self.does("W-1: a second line", {'tests/data/a"b.txt': "one\ntwo\n"}, ADDED, quoted)
        self.does("W-1: it changes", {'tests/data/a"b.txt': "one\n2\n"}, CHANGED, quoted)
        self.assertEqual(self.view(), self.lines)

    def test_the_repository_s_list_of_revisions_for_blame_to_pass_over_is_not_read(self):
        # with blame.ignoreRevsFile, git blame gives another work order's line to the commit before it
        self.does("W-1: a new case", {APP: MORE}, ADDED)
        self.commit("W-2: another job changes the case", {APP: w(6)})
        (self.t / "passed-over").write_text(self.git(self.repo, "rev-parse", "HEAD") + "\n")
        self.git(self.repo, "config", "blame.ignoreRevsFile", str(self.t / "passed-over"))
        self.does("W-1: the other job's value", {APP: w(7)}, CHANGED)
        self.assertEqual(self.view(), self.lines)

    def test_an_external_diff_program_in_git_s_configuration_is_not_run(self):
        self.git(self.repo, "config", "diff.external", "true")
        self.does("W-1: a new case", {APP: MORE}, ADDED)
        self.does("W-1: its value", {APP: w(6)}, ADDED)
        self.assertEqual(self.view(), self.lines)


    def test_fix_round_1_f1_a_released_file_that_is_not_utf_8_does_not_stop_the_view(self):
        path = "tests/data/latin1.txt"
        (self.repo / path).write_bytes(b"caf\xe9\none\n")  # Latin-1: the byte e9 is no UTF-8 text
        self.commit("one more released file")
        (self.repo / path).write_bytes(b"caf\xe8\none\nown\n")
        self.does("W-1: the accent, and a line of its own", None, CHANGED, path)
        (self.repo / path).write_bytes(b"caf\xe8\none\nOWN\n")
        self.does("W-1: its own line", None, ADDED, path)
        self.assertEqual(self.view(), self.lines)


    def test_fix_round_1_f2_a_revert_after_the_owner_s_refusal_is_not_the_work_order_s_own_commit(self):
        back = "reverted, the owner's refusal d20990101-aaaaaa"
        self.does("W-1: the test that pins v", {APP: NEW}, CHANGED)
        self.does("W-1: fix round 1: the released test is back", {APP: OLD}, f"{ADDED}, forced by: {back}",
                  trailers=(f"Released-test-forced-by: {back}",))
        self.does("W-1: fix round 1: the refused edit, made again", {APP: NEW}, CHANGED)  # the line put back
        self.assertEqual(self.view(), self.lines)


    def test_fix_round_2_n1_a_revert_without_the_exact_trailer_is_the_work_order_s_own_commit(self):
        """Pins a named limit (docs/PREDICT-GATE.md): a revert after the owner's refusal is known only by its
        trailer, worded as step 6.7 of the change command gives it. A later work order may change these readings
        on purpose."""
        refusal = "the owner's refusal d20990101-aaaaaa"
        cases = {"tests/test_b.py": None,  # B: no trailer (a bare git revert with the id typed in)
                 "tests/test_c.py": f"{refusal}, reverted",  # C: other text before the words
                 "tests/test_d.py": f"Reverted, {refusal}"}  # D: the words in another case
        self.commit("more released tests", dict.fromkeys(cases, OLD))
        for path, trailer in cases.items():
            self.does("W-1: the refused edit", {path: NEW}, CHANGED, path)
            self.does("W-1: fix round 1: the released test is back", {path: OLD},
                      ADDED + (f", forced by: {trailer}" if trailer else ""), path,
                      trailers=(f"Released-test-forced-by: {trailer}",) if trailer else ())
            self.does("W-1: fix round 1: the refused edit, made again", {path: NEW}, ADDED, path)
        self.assertEqual(self.view(), self.lines)

    def test_fix_round_1_f4_git_s_colour_setting_does_not_change_the_answer(self):
        self.git(self.repo, "config", "color.ui", "always")
        self.does("W-1: a new case", {APP: MORE}, ADDED)
        self.does("W-1: its value", {APP: w(6)}, ADDED)
        self.assertEqual(self.view(), self.lines)

    def test_fix_round_1_f4_two_hunks_are_not_joined_over_a_released_line_between_them(self):
        self.git(self.repo, "config", "diff.interHunkContext", "3")
        self.does("W-1: two lines of its own", {CASE: "ONE\none\nTWO\ntwo\nthree\nfour\n"}, ADDED, CASE)
        self.does("W-1: both change", {CASE: "ONE 1\none\nTWO 2\ntwo\nthree\nfour\n"}, ADDED, CASE)
        self.assertEqual(self.view(), self.lines)


    def test_fix_round_1_f3_git_s_diff_algorithm_setting_does_not_change_the_answer(self):
        # twins: under histogram the second commit's diff deletes lines 4 to 6, a released line among them; under
        # myers, and for blame, it deletes lines 3 and 7, the two the work order added
        path = "tests/data/twins.txt"
        self.commit("one more released file", {path: "c\nc\nc\na\na\nc\n"})
        self.does("W-1: two lines of its own", {path: "c\nc\na\nc\na\na\na\nc\n"}, ADDED, path)
        self.does("W-1: and they go", {path: "c\nc\nc\na\na\nc\n"}, ADDED, path)
        self.assertEqual(self.view(), self.lines)
        self.git(self.repo, "config", "diff.algorithm", "histogram")
        self.assertEqual(self.view(), self.lines)


    def test_fix_round_1_f10_one_hunk_of_an_own_line_and_the_released_line_under_it_reads_released(self):
        self.does("W-1: a line above three", {CASE: "one\ntwo\nown\nthree\nfour\n"}, ADDED, CASE)
        self.does("W-1: both change", {CASE: "one\ntwo\nOWN\nTHREE\nfour\n"}, CHANGED, CASE)
        self.assertEqual(self.view(), self.lines)


    def test_fix_round_1_f9_a_blame_that_fails_or_names_no_commit_reads_released(self):
        self.does("W-1: a new case", {APP: MORE}, ADDED)
        self.does("W-1: its value", {APP: w(6)}, CHANGED)  # its own line, read as released: blame gives no answer
        real = shutil.which("git", path=self.env["PATH"])
        for n, broken in enumerate((f'"{real}" "$@"; exit 1', "exit 0")):  # it fails after its answer; it is silent
            shim = self.t / f"shim{n}"
            shim.mkdir()
            (shim / "git").write_text(f'#!/bin/sh\nif [ "$3" = blame ]; then {broken}; fi\nexec "{real}" "$@"\n')
            (shim / "git").chmod(0o755)
            rc, out = self.gate("released", "W-1", env=dict(self.env, PATH=f"{shim}{os.pathsep}{self.env['PATH']}"))
            self.assertEqual((rc, out.splitlines()), (0, self.lines), broken)


if __name__ == "__main__":
    unittest.main()
