"""0.18.6: two gaps of `predict-gate.py close --merged` (records mode) found by 0.18.5's last review.
F1. The default branch moves a file out of the code roots and changes the line the job changed: the conflict lands
    outside the roots, the merged tree holds no file under them, and --merged passed before the merge. A file the
    job changed under the roots that the commit no longer holds now counts as a change when the merge conflicts
    outside the roots.
F2. No remote, and a job pattern that starts with a placeholder: --merged passed on the work order's own job
    branch. The pattern's {id} is now filled with the work order, so its own job branch refuses.
F3. The placeholder sentence is its own note; the default branch's name in other lines stays short.
Standard library only; every test builds scratch repositories in a temporary folder.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_close_faults as cf  # noqa: E402
import test_run_folders as rf  # noqa: E402

BEFORE = {"src/mod.py": "a = 1\nb = 1\nc = 1\nd = 1\n"}
JOB = {"src/mod.py": "a = 2\nb = 1\nc = 1\nd = 1\n"}


class F1RenamedOutOfTheRoots(cf.Merge):
    def moved_out(self, a):
        """main moves src/mod.py to vendor/mod.py and sets its first line to a."""
        self._commit(self.repo, "main moves mod out of src", {"vendor/mod.py": f"a = {a}\nb = 1\nc = 1\nd = 1\n"},
                     rm=["src/mod.py"])

    def test_main_moving_the_file_out_and_changing_its_line_refuses_before_the_merge(self):
        self.commit("a module", BEFORE)
        self.sealed_job(JOB)
        self.moved_out(3)
        rc, out = self.merged()
        self.assertEqual(rc, 1, out)
        self.assertIn("src/mod.py", out)
        self.assertIn("is not on the default branch", out)

    def test_main_moving_the_file_out_with_no_conflict_refuses_before_the_merge(self):
        self.commit("a module", BEFORE)
        self.sealed_job(JOB)
        self.moved_out(1)
        rc, out = self.merged()
        self.assertEqual(rc, 1, out)
        self.assertIn("src/mod.py", out)

    def test_a_squash_after_the_move_that_carried_the_job_s_line_then_more_work_passes(self):
        self.commit("a module", BEFORE)
        self.sealed_job(JOB)
        self.moved_out(1)
        self.commit("Squashed job into the moved file", {"vendor/mod.py": "a = 2\nb = 1\nc = 1\nd = 1\n"})
        self.commit("later work in the roots", {"src/other.py": "o = 1\n"})
        self.commit("later work outside them", {"notes.txt": "n\n"})
        rc, out = self.merged()
        self.assertEqual(rc, 0, out)

    def test_a_squash_that_kept_main_s_line_and_dropped_the_job_s_refuses(self):
        self.commit("a module", BEFORE)
        self.sealed_job(JOB)
        self.moved_out(3)
        self.commit("Squashed job, the conflict resolved as main had it")
        rc, out = self.merged()
        self.assertEqual(rc, 1, out)
        self.assertIn("src/mod.py", out)

    def test_a_squash_that_carried_the_job_s_line_to_the_moved_file_passes(self):
        self.commit("a module", BEFORE)
        self.sealed_job(JOB)
        self.moved_out(3)
        self.commit("Squashed job into the moved file", {"vendor/mod.py": "a = 2\nb = 1\nc = 1\nd = 1\n"})
        rc, out = self.merged()
        self.assertEqual(rc, 0, out)

    def test_a_real_merge_passes(self):
        self.commit("a module", BEFORE)
        self.sealed_job(JOB)
        self.moved_out(3)
        self.git(self.repo, "merge", "-q", "--no-ff", "-m", "Merge job", "job", check=False)
        self.write(self.repo, {"vendor/mod.py": "a = 2\nb = 1\nc = 1\nd = 1\n"})
        self.git(self.repo, "add", "-A")
        self.git(self.repo, "commit", "-q", "--no-edit")
        rc, out = self.merged()
        self.assertEqual(rc, 0, out)

    def test_a_conflict_outside_the_roots_with_every_job_file_present_still_passes(self):
        self.sealed_job({"src/app.py": "v = 2\n", "doc.txt": "job\n"})
        self.commit("main doc", {"doc.txt": "main\n"})
        self.commit("Squashed the code of job, the doc as main has it", {"src/app.py": "v = 2\n"})
        rc, out = self.merged()
        self.assertEqual(rc, 0, out)


    def test_a_file_the_job_deleted_is_not_counted_when_a_squash_left_a_file_outside_the_roots_out(self):
        self.commit("a file", {"src/gone.py": "g = 1\n"})
        (self.repo / "src" / "gone.py").unlink()
        self.sealed_job({"doc.txt": "job\n"})  # deletes src/gone.py, changes doc.txt
        self._commit(self.repo, "Squashed the code of job only", {}, rm=["src/gone.py"])
        rc, out = self.merged()
        self.assertEqual(rc, 0, out)


class Fix1MovedPath(cf.Merge):
    """0.18.6 review F1: a file the job changed that the commit moved out of the roots counts only when the merge
    changes or conflicts the path it moved to (or no move is found)."""

    moved_out = F1RenamedOutOfTheRoots.moved_out

    def squash_carried(self, doc_main=None):
        self.commit("a module", BEFORE)
        self.sealed_job(dict(JOB, **{"doc.txt": "job\n"}))
        if doc_main:
            self.commit("main's doc", {"doc.txt": doc_main})
        self.moved_out(3)
        self.commit("Squashed job: its line carried into the moved file, its doc left out",
                    {"vendor/mod.py": "a = 2\nb = 1\nc = 1\nd = 1\n"})

    def test_a_squash_carried_into_the_moved_file_that_left_a_doc_out_passes(self):
        self.squash_carried()
        rc, out = self.merged()
        self.assertEqual(rc, 0, out)

    def test_the_same_with_the_doc_changed_on_both_sides_passes(self):
        self.squash_carried(doc_main="main\n")
        rc, out = self.merged()
        self.assertEqual(rc, 0, out)

    def test_before_the_squash_with_a_doc_conflict_still_refuses_naming_the_moved_file(self):
        self.commit("a module", BEFORE)
        self.sealed_job(dict(JOB, **{"doc.txt": "job\n"}))
        self.commit("main's doc", {"doc.txt": "main\n"})
        self.moved_out(1)
        rc, out = self.merged()
        self.assertEqual(rc, 1, out)
        self.assertIn("src/mod.py", out)

    def test_a_binary_file_moved_out_and_changed_on_both_sides_refuses_before_the_merge(self):
        body = "".join(f"row {i}\x00\n" for i in range(200))
        self.commit("a binary", {"src/blob.dat": body})
        self.sealed_job({"src/blob.dat": body.replace("row 7\x00", "row J\x00")})
        self._commit(self.repo, "main moves and changes it", {"vendor/blob.dat": body.replace("row 7\x00", "row M\x00")},
                     rm=["src/blob.dat"])
        rc, out = self.merged()
        self.assertEqual(rc, 1, out)
        self.assertIn("src/blob.dat", out)

    def test_a_file_moved_and_rewritten_past_recognition_counts(self):
        self.commit("a module", BEFORE)
        self.sealed_job(JOB)
        self._commit(self.repo, "main replaces mod", {"vendor/other.py": "z = 9\n"}, rm=["src/mod.py"])
        rc, out = self.merged()
        self.assertEqual(rc, 1, out)
        self.assertIn("src/mod.py", out)

    def test_known_limit_main_changing_the_moved_line_again_after_the_squash_refuses_and_the_override_clears_it(self):
        self.commit("a module", BEFORE)
        self.sealed_job(JOB)
        self.moved_out(3)
        self.commit("Squashed job into the moved file", {"vendor/mod.py": "a = 2\nb = 1\nc = 1\nd = 1\n"})
        self.commit("main changes the line again", {"vendor/mod.py": "a = 5\nb = 1\nc = 1\nd = 1\n"})
        out = self.refused_then_overridden()
        self.assertIn("src/mod.py", out)

class F2PlaceholderPatternOwnBranch(cf.Merge):
    binding = dict(rf.BINDING, branches={"change": "{id}-{name}"})

    def test_no_remote_on_the_work_order_s_own_job_branch_refuses_and_the_override_clears_it(self):
        self.sealed_job(cf.TWO, branch="W-1-thing", stay=True)
        out = self.refused_then_overridden()
        self.assertIn("W-1-thing", out)
        self.assertIn("this work order's job branch", out)

    def test_the_case_of_the_branch_does_not_matter(self):
        self.sealed_job(cf.TWO, branch="w-1-Thing", stay=True)
        self.refused_then_overridden()

    def test_another_branch_passes_with_the_note_as_its_own_line(self):
        self.sealed_job(cf.TWO, branch="W-1-thing")
        self.git(self.repo, "checkout", "-q", "-b", "release-main")
        self.git(self.repo, "merge", "-q", "--no-ff", "-m", "Merge the job", "W-1-thing")
        rc, out = self.merged()
        self.assertEqual(rc, 0, out)
        notes = [x for x in out.splitlines() if "starts with a placeholder" in x]
        self.assertEqual(len(notes), 1, out)
        self.assertNotIn("is on the default branch", notes[0])
        self.assertIn("is on the default branch (the checkout's branch release-main)", out)



class F2PatternWithNoIdPlaceholder(cf.Merge):
    binding = dict(rf.BINDING, branches={"change": "{name}-fix"})

    def test_a_pattern_with_no_id_placeholder_passes_on_a_job_branch_with_the_note(self):
        self.sealed_job(cf.TWO, branch="thing-fix", stay=True)
        rc, out = self.merged()
        self.assertEqual(rc, 0, out)
        self.assertIn("starts with a placeholder, so another work order's job branch cannot be told", out)


if __name__ == "__main__":
    unittest.main()
