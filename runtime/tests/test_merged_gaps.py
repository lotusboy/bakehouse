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


def body(ch=(), tail=""):
    """20 plain lines; the lines in ch changed; tail added."""
    return "".join(f"changed row {i} zz\n" if i in ch else f"a plain line number {i}\n" for i in range(20)) + tail


JOBA = body().replace("number 0\n", "number 0 JOB\n")


class MovedOutOfTheRoots(cf.Merge):
    """0.18.6 (architect, Option A): --merged asks whether git's own merge of the job's code changes (the base with
    each code root replaced by the head's) writes nothing anywhere at a first-parent commit of the default branch.
    A file the default branch moved out of the code roots is followed by git's merge, not by a path rule."""

    def moved_out(self, a):
        """main moves src/mod.py to vendor/mod.py and sets its first line to a."""
        self._commit(self.repo, "main moves mod out of src", {"vendor/mod.py": f"a = {a}\nb = 1\nc = 1\nd = 1\n"},
                     rm=["src/mod.py"])

    def carried(self, a=2):
        self.commit("Squashed job into the moved file", {"vendor/mod.py": f"a = {a}\nb = 1\nc = 1\nd = 1\n"})

    def test_1_before_the_merge_refuses_and_names_the_moved_path(self):
        self.commit("a module", BEFORE)
        self.sealed_job(JOB)
        for a in (3, 1):  # main changed the job's line too; then main left it as it was
            with self.subTest(main_line=a):
                if a == 1:
                    self.commit("main sets it back", {"vendor/mod.py": "a = 1\nb = 1\nc = 1\nd = 1\n"})
                else:
                    self.moved_out(a)
                rc, out = self.merged()
                self.assertEqual(rc, 1, out)
                self.assertIn("vendor/mod.py", out)
                self.assertIn("is not on the default branch", out)

    def test_2_a_squash_into_the_moved_file_passes(self):
        self.commit("a module", BEFORE)
        self.sealed_job(JOB)
        self.moved_out(3)
        self.carried()
        rc, out = self.merged()
        self.assertEqual(rc, 0, out)

    def test_3_a_later_change_to_the_moved_line_still_passes(self):
        self.commit("a module", BEFORE)
        self.sealed_job(JOB)
        self.moved_out(3)
        self.carried()
        self.carried(5)
        self.commit("later work outside the roots", {"notes.txt": "n\n"})
        rc, out = self.merged()
        self.assertEqual(rc, 0, out)

    def doc_case(self, doc_main):
        self.commit("a module", BEFORE)
        self.sealed_job(dict(JOB, **{"doc.txt": "job\n"}))
        if doc_main:
            self.commit("main's doc", {"doc.txt": doc_main})
        self.moved_out(3)
        self.carried()
        rc, out = self.merged()
        self.assertEqual(rc, 0, out)

    def test_4_a_squash_into_the_moved_file_that_left_a_doc_out_passes(self):
        self.doc_case(None)

    def test_5_the_same_with_the_doc_changed_on_both_sides_and_hand_resolved_passes(self):
        self.doc_case("main\n")

    def test_6_a_squash_that_kept_main_s_line_refuses(self):
        self.commit("a module", BEFORE)
        self.sealed_job(JOB)
        self.moved_out(3)
        self.commit("Squashed job, the conflict resolved as main had it")
        rc, out = self.merged()
        self.assertEqual(rc, 1, out)
        self.assertIn("vendor/mod.py", out)

    def test_7_two_similar_moved_files_refuse_before_and_pass_after_the_squash_git_makes(self):
        self.commit("two", {"src/a.py": body(), "src/b.py": body({18, 19})})
        self.sealed_job({"src/a.py": JOBA})
        y = body({18, 19}, "one more\n")
        self._commit(self.repo, "main moves both out", {"vendor/y.py": y, "vendor/x.py": body(set(range(10, 18)))},
                     rm=["src/a.py", "src/b.py"])
        rc, out = self.merged()
        self.assertEqual(rc, 1, out)
        self.commit("Squashed job where git puts it", {"vendor/y.py": y.replace("number 0\n", "number 0 JOB\n")})
        rc, out = self.merged()
        self.assertEqual(rc, 0, out)

    def test_14_a_binary_file_moved_out_and_changed_on_both_sides_refuses_before_the_merge(self):
        rows = "".join(f"row {i}\x00\n" for i in range(200))
        self.commit("a binary", {"src/blob.dat": rows})
        self.sealed_job({"src/blob.dat": rows.replace("row 7\x00", "row J\x00")})
        self._commit(self.repo, "main moves and changes it", {"vendor/blob.dat": rows.replace("row 7\x00", "row M\x00")},
                     rm=["src/blob.dat"])
        rc, out = self.merged()
        self.assertEqual(rc, 1, out)
        self.assertIn("blob.dat", out)


class MovedFolder(cf.Merge):
    C = body(set(range(1, 13)))

    def setup_moved_folder(self):
        self.commit("m", {"src/a.py": body(), "src/c.py": self.C})
        self.sealed_job({"src/a.py": JOBA, "src/new.py": "n = 1\n"})
        # git follows a folder's move only when the whole folder moved: main moves every file under src/
        files = self.git(self.repo, "ls-tree", "-r", "--name-only", "HEAD", "src").split()
        moved = {f.replace("src/", "vendor/", 1): (self.repo / f).read_text() for f in files}
        self._commit(self.repo, "main moves src out", moved, rm=files)

    def test_8d_a_folder_only_partly_moved_keeps_the_added_file_where_git_would_put_it(self):
        self.commit("m", {"src/a.py": body(), "src/c.py": self.C})
        self.sealed_job({"src/a.py": JOBA, "src/new.py": "n = 1\n"})
        self._commit(self.repo, "main moves two files out", {"vendor/a.py": body(), "vendor/c.py": self.C},
                     rm=["src/a.py", "src/c.py"])
        self.commit("Squashed job, new.py where git keeps it", {"vendor/a.py": JOBA, "src/new.py": "n = 1\n"})
        rc, out = self.merged()
        self.assertEqual(rc, 0, out)

    def test_8_a_file_the_job_added_in_a_moved_folder(self):
        self.setup_moved_folder()
        rc, out = self.merged()
        self.assertEqual(rc, 1, out)
        self.commit("Squashed job into the moved folder", {"vendor/a.py": JOBA, "vendor/new.py": "n = 1\n"})
        rc, out = self.merged()
        self.assertEqual(rc, 0, out)

    def test_8b_the_squash_kept_the_added_file_at_its_old_path_passes(self):
        self.setup_moved_folder()
        self.commit("Squashed job, new.py where the job had it", {"vendor/a.py": JOBA, "src/new.py": "n = 1\n"})
        rc, out = self.merged()
        self.assertEqual(rc, 0, out)

    def test_8c_the_squash_left_the_added_file_out_refuses(self):
        self.setup_moved_folder()
        self.commit("Squashed job without new.py", {"vendor/a.py": JOBA})
        rc, out = self.merged()
        self.assertEqual(rc, 1, out)
        self.assertIn("new.py", out)

    def test_11_the_user_s_merge_and_rename_config_does_not_change_the_answer(self):
        for k, v in (("merge.directoryRenames", "false"), ("merge.renames", "false"), ("diff.renameLimit", "1"),
                     ("merge.renameLimit", "1")):
            self.git(self.repo, "config", k, v)
        self.setup_moved_folder()
        rc, out = self.merged()
        self.assertEqual(rc, 1, out)
        self.commit("Squashed job into the moved folder", {"vendor/a.py": JOBA, "vendor/new.py": "n = 1\n"})
        rc, out = self.merged()
        self.assertEqual(rc, 0, out)


class MovedKnownLimitAndDeletes(cf.Merge):
    def test_9_known_limit_a_twin_refuses_after_an_honest_squash_and_the_override_clears_it(self):
        self.commit("m", {"src/a.py": body()})
        self.sealed_job({"src/a.py": JOBA, "doc.txt": "job\n"})
        self._commit(self.repo, "main moves it and adds a twin", {"vendor/a.py": body(), "vendor/twin.py": body()},
                     rm=["src/a.py"])
        rc, out = self.merged()
        self.assertEqual(rc, 1, out)
        self.commit("Squashed, the doc left out", {"vendor/a.py": JOBA})
        self.refused_then_overridden()

    def test_10_a_file_the_job_deleted_that_main_moved_out(self):
        self.commit("a file", {"src/gone.py": body(), "src/keep.py": "k = 1\n"})
        (self.repo / "src" / "gone.py").unlink()
        self.sealed_job({})  # the job's only change: it deletes src/gone.py
        self._commit(self.repo, "main moves it out", {"vendor/gone.py": body()}, rm=["src/gone.py"])
        rc, out = self.merged()
        self.assertEqual(rc, 1, out)
        self.assertIn("vendor/gone.py", out)
        self._commit(self.repo, "Squashed job: the moved file deleted", {}, rm=["vendor/gone.py"])
        rc, out = self.merged()
        self.assertEqual(rc, 0, out)

    def test_a_file_the_job_deleted_is_not_counted_when_a_squash_left_a_file_outside_the_roots_out(self):
        self.commit("a file", {"src/gone.py": "g = 1\n"})
        (self.repo / "src" / "gone.py").unlink()
        self.sealed_job({"doc.txt": "job\n"})
        self._commit(self.repo, "Squashed the code of job only", {}, rm=["src/gone.py"])
        rc, out = self.merged()
        self.assertEqual(rc, 0, out)

    def test_a_real_merge_after_the_move_passes(self):
        self.commit("a module", BEFORE)
        self.sealed_job(JOB)
        MovedOutOfTheRoots.moved_out(self, 3)
        self.git(self.repo, "merge", "-q", "--no-ff", "-m", "Merge job", "job", check=False)
        self.write(self.repo, {"vendor/mod.py": "a = 2\nb = 1\nc = 1\nd = 1\n"})
        self.git(self.repo, "add", "-A")
        self.git(self.repo, "commit", "-q", "--no-edit")
        rc, out = self.merged()
        self.assertEqual(rc, 0, out)


class NestedRoots(cf.Merge):
    binding = dict(rf.BINDING, signal={"codeRoots": ["src/", "src/lib/"]})

    def test_13_a_root_inside_another(self):
        self.commit("a lib file", {"src/lib/x.py": "x = 1\n"})
        self.sealed_job({"src/lib/x.py": "x = 2\n"})
        rc, out = self.merged()
        self.assertEqual(rc, 1, out)
        self.commit("Squashed job", {"src/lib/x.py": "x = 2\n"})
        rc, out = self.merged()
        self.assertEqual(rc, 0, out)


class RootAbsentAtTheBase(cf.Merge):
    binding = dict(rf.BINDING, signal={"codeRoots": ["src/", "lib/"]})

    def test_13b_a_root_the_job_created(self):
        self.sealed_job({"lib/new.py": "n = 1\n"})
        rc, out = self.merged()
        self.assertEqual(rc, 1, out)
        self.assertIn("lib/new.py", out)
        self.commit("Squashed job", {"lib/new.py": "n = 1\n"})
        rc, out = self.merged()
        self.assertEqual(rc, 0, out)



# ---------- 0.18.6 fix round 2 (review of Option A: F1, F2, F3, F4, F6) ----------

class RootSpelling(cf.Merge):
    """Review F1: the job-code commit is built from tree listings, so any spelling of a root works."""

    def squash_passes(self):
        self.commit("a", {"src/app.py": "v = 1\n", "setup.py": "s = 1\n"})
        self.sealed_job({"src/app.py": "v = 2\n"})
        rc, out = self.merged()
        self.assertEqual(rc, 1, out)
        self.squash()
        rc, out = self.merged()
        self.assertEqual(rc, 0, out)


class RootDotSlash(RootSpelling):
    binding = dict(rf.BINDING, signal={"codeRoots": ["./src/"]})

    def test_an_honest_squash_passes_and_before_it_refuses(self):
        self.squash_passes()


class RootWholeTree(RootSpelling):
    binding = dict(rf.BINDING, signal={"codeRoots": ["."]})

    def test_an_honest_squash_passes_and_before_it_refuses(self):
        self.squash_passes()


class RootWithAFile(RootSpelling):
    binding = dict(rf.BINDING, signal={"codeRoots": ["src/", "setup.py"]})

    def test_an_honest_squash_passes_and_before_it_refuses(self):
        self.squash_passes()


class SparseCheckout(cf.Merge):
    binding = dict(rf.BINDING, signal={"codeRoots": ["src/", "lib/"]})

    def test_a_root_outside_the_sparse_set_still_passes_after_an_honest_squash(self):
        self.commit("a", {"src/app.py": "v = 1\n", "lib/l.py": "l = 1\n"})
        self.sealed_job({"src/app.py": "v = 2\n"})
        self.squash()
        self.git(self.repo, "sparse-checkout", "set", "--cone", "src", ".team", "runs")
        rc, out = self.merged()
        self.assertEqual(rc, 0, out)


class SquashFarAfterTheBase(cf.Merge):
    def test_a_squash_after_more_than_300_unrelated_commits_then_a_same_line_change_passes(self):
        """Review F4: the first-parent commits touching the roots are tried first, as in 0.18.5."""
        self.sealed_job({"src/app.py": "v = 2\n"})
        base = self.git(self.repo, "rev-parse", "HEAD")
        tree = self.git(self.repo, "rev-parse", "HEAD^{tree}")
        tip = base
        for i in range(310):  # unrelated commits, made fast: same tree, own message
            tip = self.git(self.repo, "commit-tree", tree, "-p", tip, "-m", f"unrelated {i}")
        self.git(self.repo, "reset", "-q", "--hard", tip)
        self.squash()
        self.commit("the next job changes the same line", {"src/app.py": "v = 3\n"})
        rc, out = self.merged()
        self.assertEqual(rc, 0, out)


class MergeDriverNote(cf.Merge):
    def test_a_file_with_a_merge_driver_is_named_in_a_note(self):
        """Review F3: git's merge follows a repository merge driver, so --merged notes the files it merges."""
        self.commit("driver", {".gitattributes": "src/gen.py merge=keep\n", "src/gen.py": "g = 1\n"})
        self.git(self.repo, "config", "merge.keep.driver", "true")
        self.sealed_job({"src/gen.py": "g = 2\n", "src/app.py": "v = 2\n"})
        rc, out = self.merged()
        self.assertIn("use the merge driver keep (.gitattributes): src/gen.py", out)
        self.squash()
        rc, out = self.merged()
        self.assertEqual(rc, 0, out)
        self.assertIn("use the merge driver keep", out)


class MisspeltRoot(cf.Merge):
    binding = dict(rf.BINDING, signal={"codeRoots": ["src/", "SRCX/"]})

    def test_a_root_in_neither_tree_is_noted(self):
        """Review F6: a misspelt root checks nothing, so --merged says so."""
        self.sealed_job({"src/app.py": "v = 2\n"})
        self.squash()
        rc, out = self.merged()
        self.assertEqual(rc, 0, out)
        self.assertIn("the code root SRCX/ is in neither the merge base nor the code head", out)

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
