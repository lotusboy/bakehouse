"""0.18.4: two faults of `predict-gate.py close`, in records mode.
1. Rule 9 (evidence of another work order) no longer refuses a no-move round whose measured file is its own
   baseline, byte for byte, when that equals the last measurement of the work order before it; nor its
   prediction, when an earlier no-move work order's prediction has the same bytes.
2. An overridden close hashes the files of each round it read, marked overridden, so `--merged` can confirm it.
Standard library only; every test builds scratch repositories in a temporary folder.
python3 -m unittest test_close_faults.py
"""

import json
import re
import sys
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))
import test_run_folders as rf  # noqa: E402

NO_MOVES = {"noMoves": True, "mustNotMove": ["out:v", "out:w"]}


class Faults(rf.Project):
    def folder(self, wo):
        return f"runs/2026-11-10-{wo}-step1-review"

    def wcommit(self, wo, msg, files):
        """A commit in the records worktree; files are paths in the work order's run folder."""
        self._commit(self.records, msg, {f"{self.folder(wo)}/{n}": d for n, d in files.items()})

    def unsealed(self, wo, pred, base, meas, code=None):
        self.wcommit(wo, f"{wo}: prediction", {"moves.prediction.json": pred, "moves.baseline.json": base})
        if code:
            self.commit(f"{wo}: the change", code)
        self.wcommit(wo, f"{wo}: measurement", {"moves.measured.json": meas})

    def override(self, out):
        ids = re.findall(r"^  - (R-[0-9a-f]{6}):", out, re.M)
        self.assertTrue(ids, out)
        return dict(self.env, PREDICT_GATE_CLOSE_OVERRIDE="the owner accepts it | covers: " + ",".join(ids))

    def merged(self):
        return self.gate("close", "W-1", "--merged")


class NoMoveRound(Faults):
    def test_a_no_move_round_measuring_the_previous_work_orders_bytes_closes(self):
        self.unsealed("W-8", rf.GOOD_P, rf.BASE_M, rf.PASS_M, {"src/app.py": "v = 2\n"})
        rc, out = self.gate("close", "W-8")
        self.assertEqual(rc, 0, out)
        self.unsealed("W-9", NO_MOVES, rf.PASS_M, rf.PASS_M)
        rc, out = self.gate("close", "W-9")
        self.assertEqual(rc, 0, out)
        self.assertNotIn("evidence of another work order", out)

    def test_a_second_no_move_work_order_with_the_same_prediction_bytes_closes(self):
        self.unsealed("W-8", rf.GOOD_P, rf.BASE_M, rf.PASS_M, {"src/app.py": "v = 2\n"})
        self.assertEqual(self.gate("close", "W-8")[0], 0)
        self.unsealed("W-9", NO_MOVES, rf.PASS_M, rf.PASS_M)
        self.assertEqual(self.gate("close", "W-9")[0], 0)
        self.unsealed("W-10", NO_MOVES, rf.PASS_M, rf.PASS_M)
        rc, out = self.gate("close", "W-10")
        self.assertEqual(rc, 0, out)
        self.assertNotIn("evidence of another work order", out)

    def test_a_no_move_round_whose_measurement_is_not_its_own_baseline_is_still_refused(self):
        self.unsealed("W-8", rf.GOOD_P, rf.BASE_M, rf.PASS_M, {"src/app.py": "v = 2\n"})
        self.assertEqual(self.gate("close", "W-8")[0], 0)
        # the same values as W-8's measurement, in other bytes: the check passes, rule 9 still applies
        self.unsealed("W-9", NO_MOVES, {"out:w": 5, "out:v": 2}, rf.PASS_M)
        rc, out = self.gate("close", "W-9")
        self.assertEqual(rc, 1, out)
        self.assertIn("evidence of another work order", out)
        self.assertIn("moves.measured.json (sha256 already recorded by the close of W-8)", out)

    def test_a_moving_round_with_another_work_orders_prediction_is_still_refused(self):
        self.unsealed("W-8", rf.GOOD_P, rf.BASE_M, rf.PASS_M, {"src/app.py": "v = 2\n"})
        self.assertEqual(self.gate("close", "W-8")[0], 0)
        self.unsealed("W-9", rf.GOOD_P, rf.BASE_M, {"out:w": 5, "out:v": 2}, {"src/app.py": "v = 3\n"})
        rc, out = self.gate("close", "W-9")
        self.assertEqual(rc, 1, out)
        self.assertIn("moves.prediction.json (sha256 already recorded by the close of W-8)", out)


class OverriddenClose(Faults):
    def test_an_overridden_close_is_confirmed_by_merged(self):
        self.unsealed_flow(rf.FAIL_M)
        rc, out = self.gate("close", "W-1")
        self.assertEqual(rc, 1, out)
        rc, out = self.gate("close", "W-1", env=self.override(out))
        self.assertEqual(rc, 0, out)
        self.assertIn("Pairs passed: 0", out)
        closed = [e for e in self.events() if e["kind"] == "work-order-closed"][-1]
        self.assertIn(f"overridden runs/{rf.REC}/moves.prediction.json sha256:", closed["note"])
        rc, out = self.merged()
        self.assertEqual(rc, 0, out)

    def test_merged_after_an_overridden_close_names_a_changed_file(self):
        self.unsealed_flow(rf.FAIL_M)
        rc, out = self.gate("close", "W-1")
        self.assertEqual(self.gate("close", "W-1", env=self.override(out))[0], 0)
        self.rcommit("W-1: edit", {"moves.baseline.json": {"out:v": 1, "out:w": 6}})
        rc, out = self.merged()
        self.assertEqual(rc, 1, out)
        self.assertIn(f"runs/{rf.REC}/moves.baseline.json: sha256", out)



# ---------- 0.18.5: in records mode, --merged checks the merge ----------
# The default branch's first-parent line once held every change the work order made: its code head is an ancestor,
# or at some first-parent commit since the fork that touches the code roots, merging the code head would change
# nothing under them (git merge-tree). A code head not in the repository: the seal's headTrees on the default branch.
# Every merge refusal is cleared by the owner's override; a record-hash refusal never.

import os  # noqa: E402
import shutil  # noqa: E402
import subprocess  # noqa: E402

LIB = "a = 1\nb = 1\nc = 1\nd = 1\ne = 1\nf = 1\n"
TWO = {"src/app.py": "v = 2\n", "src/more.py": "m = 1\n"}
CHANGE = dict(rf.BINDING, branches={"refactor": "refactor/{id}-step{n}-{name}", "change": "fix/{id}-{name}"})


def lib(**kw):
    return "".join(f"{k} = {kw.get(k, 1)}\n" for k in "abcdef")


class Merge(Faults):
    def sealed_job(self, code, branch="job", pre=None, stay=False):
        """W-1, sealed, with its code on branch; the close runs there, then the code checkout returns to main
        (unless stay). pre runs on the branch before the prediction. Returns the code head."""
        self.git(self.repo, "checkout", "-q", "-b", branch)
        if pre:
            pre()
        self.write(self.rec(), {"moves.prediction.json": rf.GOOD_P, "moves.baseline.json": rf.BASE_M})
        self.commit_named("W-1: prediction", ("moves.prediction.json", "moves.baseline.json"))
        for n in ("moves.prediction.json", "moves.baseline.json"):
            rc, out = self.seal("first", n)
            self.assertEqual(rc, 0, out)
        base = self.git(self.repo, "rev-parse", "HEAD")
        rc, out = self.seal_code("W-1: the change", code)
        self.assertEqual(rc, 0, out)
        head = self.git(self.repo, "rev-parse", "HEAD")
        self.write(self.rec(), {"moves.measured.json": rf.PASS_M,
                                "measure-report.json": {"base": {"sha": base}, "head": {"sha": head}}})
        rc, out = self.seal("first", "moves.measured.json")
        self.assertEqual(rc, 0, out)
        self.commit_named("W-1: measurement", ("moves.measured.json", "measure-report.json"))
        rc, out = self.gate("close", "W-1")
        self.assertEqual(rc, 0, out)
        if not stay:
            self.git(self.repo, "checkout", "-q", "main")
        return head

    def squash(self, branch="job", msg="Squashed job"):
        self.git(self.repo, "merge", "-q", "--squash", branch)
        self.commit(msg)

    def drop(self, branch, head):
        """The branch is deleted and its commits are gone from the repository (a host squash never fetched)."""
        self.git(self.repo, "branch", "-D", branch)
        self.git(self.repo, "reflog", "expire", "--expire=now", "--all")
        self.git(self.repo, "gc", "-q", "--prune=now")
        self.assertEqual(self.git(self.repo, "rev-parse", "-q", "--verify", f"{head}^{{commit}}", check=False), "")

    def origin(self, set_head=True, *push):
        bare = self.t / "origin.git"
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(bare)], check=True, env=self.env,
                       capture_output=True)
        self.git(self.repo, "remote", "add", "origin", str(bare))
        self.git(self.repo, "push", "-q", "origin", "main", *push)
        if set_head:
            self.git(self.repo, "remote", "set-head", "origin", "main")

    def refused_then_overridden(self, env=None):
        rc, out = self.gate("close", "W-1", "--merged", env=env)
        self.assertEqual(rc, 1, out)
        rc, out2 = self.gate("close", "W-1", "--merged", env=dict(self.override(out), PATH=(env or self.env)["PATH"]))
        self.assertEqual(rc, 0, out2)
        self.assertIn("OVERRIDDEN by the owner", out2)
        return out


class MergedRefusesUnmergedCode(Merge):
    def test_before_the_merge_merged_refuses_and_names_the_files(self):
        self.sealed_job(TWO)
        rc, out = self.merged()
        self.assertEqual(rc, 1, out)
        self.assertIn("is not on the default branch", out)
        self.assertIn("src/app.py", out)
        self.assertIn("src/more.py", out)

    def test_a_squash_that_left_a_file_out_refuses_and_names_it(self):
        self.sealed_job(TWO)
        self.git(self.repo, "checkout", "job", "--", "src/app.py")
        self.commit("Squashed part of job")
        rc, out = self.merged()
        self.assertEqual(rc, 1, out)
        self.assertIn("src/more.py", out)
        self.assertIn("is not on the default branch", out)

    def test_a_non_ascii_path_left_out_is_named_as_it_is(self):
        self.sealed_job({"src/app.py": "v = 2\n", "src/café.py": "c = 1\n"})
        self.git(self.repo, "checkout", "job", "--", "src/app.py")
        self.commit("Squashed part of job")
        rc, out = self.merged()
        self.assertEqual(rc, 1, out)
        self.assertIn("src/café.py", out)


class MergedPassesHonestMerges(Merge):
    def setUp(self):
        super().setUp()
        self.commit("lib", {"src/lib.py": LIB})

    def test_a_rebase_merge_after_main_moved_passes(self):
        self.sealed_job({"src/lib.py": lib(a=2)})
        self.commit("other", {"src/other.py": "o = 1\n"})
        self.git(self.repo, "checkout", "-q", "job")
        self.git(self.repo, "rebase", "-q", "main")
        self.git(self.repo, "checkout", "-q", "main")
        self.git(self.repo, "merge", "-q", "--ff-only", "job")
        rc, out = self.merged()
        self.assertEqual(rc, 0, out)

    def test_f1a_a_squash_after_main_changed_other_lines_of_the_file_passes(self):
        self.sealed_job({"src/lib.py": lib(a=2)})
        self.commit("other lines", {"src/lib.py": lib(f=2)})
        self.squash()
        rc, out = self.merged()
        self.assertEqual(rc, 0, out)

    def test_f1b_the_next_work_order_changed_the_same_lines_before_merged_passes(self):
        self.sealed_job({"src/lib.py": lib(a=2)})
        self.squash()
        self.commit("W-2: the next change", {"src/lib.py": lib(a=3)})
        rc, out = self.merged()
        self.assertEqual(rc, 0, out)

    def test_f1c_main_merged_into_the_job_then_main_changed_the_file_passes(self):
        def pre():
            self.git(self.repo, "checkout", "-q", "main")
            self.commit("main moves", {"src/lib.py": lib(f=2)})
            self.git(self.repo, "checkout", "-q", "job")
            self.git(self.repo, "merge", "-q", "--no-edit", "main")
        self.sealed_job({"src/lib.py": lib(a=2, f=2)}, pre=pre)
        self.commit("main moves again", {"src/lib.py": lib(f=3)})
        self.squash()
        rc, out = self.merged()
        self.assertEqual(rc, 0, out)

    def test_a_squash_later_reverted_passes(self):
        self.sealed_job({"src/lib.py": lib(a=2)})
        self.squash()
        self.git(self.repo, "revert", "--no-edit", "HEAD")
        rc, out = self.merged()
        self.assertEqual(rc, 0, out)


class MergedHeadGone(Merge):
    def test_a_head_not_in_the_repository_passes_when_main_holds_its_sealed_trees(self):
        head = self.sealed_job(TWO)
        self.squash()
        self.drop("job", head)
        rc, out = self.merged()
        self.assertEqual(rc, 0, out)
        self.assertIn("not in this repository", out)

    def test_a_head_not_in_the_repository_refuses_when_main_never_held_its_trees_and_the_override_clears_it(self):
        head = self.sealed_job(TWO)
        self.commit("other", {"src/other.py": "o = 1\n"})
        self.squash()
        self.drop("job", head)
        out = self.refused_then_overridden()
        self.assertIn("not in this repository", out)


class MergedFindsTheDefaultBranch(Merge):
    binding = CHANGE

    def test_no_remote_on_the_job_branch_refuses_and_names_it(self):
        self.sealed_job(TWO, branch="fix/W-1-thing", stay=True)
        out = self.refused_then_overridden()
        self.assertIn("fix/W-1-thing", out)

    def test_no_remote_on_main_after_the_merge_passes_and_names_the_branch(self):
        self.sealed_job(TWO, branch="fix/W-1-thing")
        self.git(self.repo, "merge", "-q", "--no-ff", "-m", "Merge the job", "fix/W-1-thing")
        rc, out = self.merged()
        self.assertEqual(rc, 0, out)
        self.assertIn("the checkout's branch main", out)

    def test_a_detached_head_with_no_remote_refuses(self):
        self.sealed_job(TWO)
        self.git(self.repo, "merge", "-q", "--no-ff", "-m", "Merge the job", "job")
        self.git(self.repo, "checkout", "-q", "--detach")
        out = self.refused_then_overridden()
        self.assertIn("detached", out)

    def test_origin_head_set_reads_origin_main_not_the_checkout(self):
        self.origin()
        self.sealed_job(TWO)
        self.git(self.repo, "merge", "-q", "--no-ff", "-m", "Merge the job", "job")
        rc, out = self.merged()
        self.assertEqual(rc, 1, out)
        self.assertIn("origin/main", out)
        self.git(self.repo, "push", "-q", "origin", "main")
        rc, out = self.merged()
        self.assertEqual(rc, 0, out)
        self.assertIn("origin/main", out)

    def test_origin_head_unset_refuses_with_set_head_and_the_override_clears_it(self):
        self.origin(False)
        self.sealed_job(TWO)
        self.git(self.repo, "merge", "-q", "--no-ff", "-m", "Merge the job", "job")
        self.git(self.repo, "push", "-q", "origin", "main")
        out = self.refused_then_overridden()
        self.assertIn("git remote set-head origin", out)


class MergedUnsealed(Merge):
    def test_a_records_branch_commit_naming_the_work_order_is_not_its_code(self):
        self.unsealed_flow()
        self.assertEqual(self.gate("close", "W-1")[0], 0)
        self._commit(self.records, "W-1: a stray file", {"src/stray.py": "s = 1\n"})
        self.origin(True, "bakehouse-records")
        rc, out = self.merged()
        self.assertEqual(rc, 0, out)

    def test_a_partial_squash_naming_the_work_order_refuses_and_names_the_file_left_out(self):
        self.rcommit("W-1: prediction", {"moves.prediction.json": rf.GOOD_P, "moves.baseline.json": rf.BASE_M})
        self.git(self.repo, "checkout", "-q", "-b", "job")
        self.commit("W-1: the change", {"src/app.py": "v = 2\n"})
        self.commit("W-1: more", {"src/more.py": "m = 1\n"})
        self.rcommit("W-1: measurement", {"moves.measured.json": rf.PASS_M})
        rc, out = self.gate("close", "W-1")
        self.assertEqual(rc, 0, out)
        self.git(self.repo, "checkout", "-q", "main")
        self.git(self.repo, "checkout", "job", "--", "src/app.py")
        self.commit("W-1: part of the job")
        rc, out = self.merged()
        self.assertEqual(rc, 1, out)
        self.assertIn("src/more.py", out)

    def test_an_abandoned_branch_naming_the_work_order_refuses_and_the_override_clears_it(self):
        self.git(self.repo, "checkout", "-q", "-b", "job")
        self.unsealed_flow()
        self.assertEqual(self.gate("close", "W-1")[0], 0)
        self.git(self.repo, "checkout", "-q", "main")
        self.git(self.repo, "merge", "-q", "--no-ff", "-m", "Merge the job", "job")
        self.assertEqual(self.merged()[0], 0)
        self.git(self.repo, "checkout", "-q", "-b", "spare")
        self.commit("W-1: an abandoned try", {"src/try.py": "t = 1\n"})
        self.git(self.repo, "checkout", "-q", "main")
        out = self.refused_then_overridden()
        self.assertIn("src/try.py", out)


class MergedOverrideLimits(Merge):
    def test_a_record_hash_refusal_is_never_overridden(self):
        self.unsealed_flow()
        self.assertEqual(self.gate("close", "W-1")[0], 0)
        self.rcommit("W-1: edit", {"moves.measured.json": {"out:v": 2, "out:w": 5, "out:x": 0}})
        rc, out = self.merged()
        self.assertEqual(rc, 1, out)
        rc, out = self.gate("close", "W-1", "--merged", env=self.override(out))
        self.assertEqual(rc, 1, out)
        self.assertNotIn("OVERRIDDEN by the owner", out)
        self.assertIn("--merged has no override", out)

    def test_an_old_git_refuses_naming_its_version_and_the_override_clears_it(self):
        self.sealed_job(TWO)
        self.squash()
        bin_ = self.t / "bin"
        bin_.mkdir()
        real = shutil.which("git", path=self.env["PATH"])
        (bin_ / "git").write_text(
            '#!/bin/sh\nfor a in "$@"; do if [ "$a" = merge-tree ]; then\n'
            '  echo "usage: git merge-tree <base-tree> <branch1> <branch2>" >&2; exit 129; fi; done\n'
            f'exec "{real}" "$@"\n')
        (bin_ / "git").chmod(0o755)
        env = dict(self.env, PATH=f"{bin_}{os.pathsep}{self.env['PATH']}")
        version = self.git(self.repo, "--version").split()[-1]
        out = self.refused_then_overridden(env)
        self.assertIn("2.38 or later", out)
        self.assertIn(version, out)

    def test_the_walk_stops_at_its_cap_and_the_override_clears_it(self):
        self.sealed_job(TWO)
        tip = self.git(self.repo, "rev-parse", "main")
        stream = []
        for i in range(301):
            msg, data = f"main {i}\n".encode(), f"n = {i}\n".encode()
            stream += [b"commit refs/heads/main", f"committer t <t@t> {1800000000 + i} +0000".encode(),
                       b"data %d" % len(msg), msg] + ([f"from {tip}".encode()] if i == 0 else []) + \
                      [b"M 100644 inline src/n.py", b"data %d" % len(data), data]
        subprocess.run(["git", "-C", str(self.repo), "fast-import", "--quiet"], input=b"\n".join(stream) + b"\n",
                       check=True, env=self.env, capture_output=True)
        self.git(self.repo, "reset", "-q", "--hard", "main")
        out = self.refused_then_overridden()
        self.assertIn("cap of 300", out)
        self.assertIn("walked 300", out)


class NoMoveOwnBaseline(Faults):
    def test_a_prediction_naming_its_own_measured_file_as_baseline_is_still_checked_by_rule_9(self):
        self.unsealed("W-8", rf.GOOD_P, rf.BASE_M, rf.PASS_M, {"src/app.py": "v = 2\n"})
        self.assertEqual(self.gate("close", "W-8")[0], 0)
        self.unsealed("W-9", dict(NO_MOVES, baseline="moves.measured.json"), rf.PASS_M, rf.PASS_M)
        rc, out = self.gate("close", "W-9")
        self.assertEqual(rc, 1, out)
        self.assertIn("evidence of another work order", out)



# ---------- 0.18.5 fix round 1 (review of 61d85a2: F1, F3, F4, F5, F6) ----------

class FixMergedHint(Merge):
    def test_the_way_out_of_a_merge_refusal_names_close_merged(self):
        self.sealed_job(TWO)
        rc, out = self.merged()
        self.assertEqual(rc, 1, out)
        self.assertIn("predict-gate.sh close W-1 --merged; it must name every refusal id above", out)

    def test_a_record_hash_refusal_beside_a_merge_refusal_is_not_overridden(self):
        self.git(self.repo, "checkout", "-q", "-b", "job")
        self.unsealed_flow()
        self.assertEqual(self.gate("close", "W-1")[0], 0)
        self.git(self.repo, "checkout", "-q", "main")
        self.rcommit("W-1: edit", {"moves.measured.json": {"out:v": 2, "out:w": 5, "out:x": 0}})
        rc, out = self.merged()
        self.assertEqual(rc, 1, out)
        self.assertIn("is not on the default branch", out)
        rc, out = self.gate("close", "W-1", "--merged", env=self.override(out))
        self.assertEqual(rc, 1, out)
        self.assertNotIn("OVERRIDDEN by the owner", out)


class FixMergedUnderTheRoots(Merge):
    def test_a_conflict_outside_the_code_roots_does_not_refuse(self):
        self.sealed_job({"src/app.py": "v = 2\n", "doc.txt": "job\n"})
        self.commit("main doc", {"doc.txt": "main\n"})
        self.git(self.repo, "merge", "-q", "--squash", "job", check=False)
        self.write(self.repo, {"doc.txt": "main\n"})
        self.git(self.repo, "add", "-A")
        self.commit("Squashed job, the doc kept as main has it")
        rc, out = self.merged()
        self.assertEqual(rc, 0, out)

    def test_a_file_outside_the_code_roots_left_out_of_a_squash_does_not_refuse(self):
        self.sealed_job({"src/app.py": "v = 2\n", "doc.txt": "job\n"})
        self.git(self.repo, "checkout", "job", "--", "src/app.py")
        self.commit("Squashed the code of job only")
        rc, out = self.merged()
        self.assertEqual(rc, 0, out)

    def test_a_change_held_only_on_a_side_branch_merged_with_ours_refuses(self):
        self.sealed_job(TWO)
        self.git(self.repo, "checkout", "-q", "-b", "side")
        self.squash()
        self.git(self.repo, "checkout", "-q", "main")
        self.git(self.repo, "merge", "-q", "-s", "ours", "--no-edit", "side")
        rc, out = self.merged()
        self.assertEqual(rc, 1, out)
        self.assertIn("is not on the default branch", out)

    def test_a_merge_that_kept_a_side_branchs_other_code_but_dropped_the_job_refuses(self):
        # main's merge of the side branch is not the same as either parent under the roots, so a walk that is not
        # first-parent would also visit the side branch's squash of the job, which main's own line never held
        self.sealed_job(TWO)
        self.git(self.repo, "checkout", "-q", "-b", "side")
        self.squash()
        self.commit("side work", {"src/side.py": "s = 1\n"})
        self.git(self.repo, "checkout", "-q", "main")
        self.git(self.repo, "merge", "-q", "--no-ff", "--no-commit", "side")
        self.git(self.repo, "checkout", "HEAD", "--", "src/app.py")
        self.git(self.repo, "rm", "-q", "-f", "src/more.py")
        self.commit("Merge side, without the job")
        rc, out = self.merged()
        self.assertEqual(rc, 1, out)
        self.assertIn("is not on the default branch", out)

    def test_unsealed_a_later_commit_naming_it_outside_the_code_roots_is_not_its_code(self):
        self.unsealed_flow()
        self.assertEqual(self.gate("close", "W-1")[0], 0)
        self.git(self.repo, "checkout", "-q", "-b", "notes")
        self.commit("W-1: notes", {"doc.txt": "n = 1\n"})
        self.git(self.repo, "checkout", "-q", "main")
        rc, out = self.merged()
        self.assertEqual(rc, 0, out)
        self.assertIn("none is left to merge", out)


class FixMergedJobBranch(Merge):
    binding = CHANGE

    def test_no_remote_on_the_job_branch_in_another_case_refuses(self):
        self.sealed_job(TWO, branch="Fix/W-1-Thing", stay=True)
        out = self.refused_then_overridden()
        self.assertIn("Fix/W-1-Thing", out)

    def test_no_remote_on_the_next_work_orders_job_branch_refuses(self):
        self.sealed_job(TWO, branch="fix/W-1-thing", stay=True)
        self.git(self.repo, "checkout", "-q", "-b", "fix/W-2-next")
        out = self.refused_then_overridden()
        self.assertIn("fix/W-2-next", out)


class FixMergedTwoRoots(Merge):
    binding = dict(rf.BINDING, signal={"codeRoots": ["src/", "lib/"]})

    def test_a_head_gone_with_a_root_absent_passes_on_its_sealed_trees(self):
        head = self.sealed_job(TWO)
        self.squash()
        self.drop("job", head)
        rc, out = self.merged()
        self.assertEqual(rc, 0, out)
        self.assertIn("not in this repository", out)


class FixMergedNoRoots(Merge):
    binding = dict(rf.BINDING, signal={})

    def test_no_code_roots_passes_with_a_note_before_reading_origin_head(self):
        self.unsealed_flow()
        self.assertEqual(self.gate("close", "W-1")[0], 0)
        self.origin(False)
        rc, out = self.merged()
        self.assertEqual(rc, 0, out)
        self.assertIn("the merge of the code was not checked", out)


class FixMergedTreeMode(Merge):
    binding = dict(rf.BINDING, reviews="axis/runs/")

    def test_tree_mode_with_a_remote_and_no_origin_head_is_the_hash_check_only(self):
        rec = f"axis/runs/{rf.REC}"
        self.commit("W-1: prediction", {f"{rec}/moves.prediction.json": json.dumps(rf.GOOD_P),
                                        f"{rec}/moves.baseline.json": json.dumps(rf.BASE_M)})
        self.commit("W-1: the change", {"src/app.py": "v = 2\n"})
        self.commit("W-1: measurement", {f"{rec}/moves.measured.json": json.dumps(rf.PASS_M)})
        self.assertEqual(self.gate("close", "W-1")[0], 0)
        self.origin(False)
        rc, out = self.merged()
        self.assertEqual(rc, 0, out)



# ---------- 0.18.5 fix round 2 (short review of a313cd2: F1, F2, F3) ----------

class Fix2ConflictsUnderTheRoots(Merge):
    def test_a_binary_file_both_sides_changed_refuses_before_the_merge(self):
        self.commit("a binary", {"src/blob.dat": "a\x00b\n"})
        self.sealed_job({"src/blob.dat": "a\x00J\n"})
        self.commit("main's own change", {"src/blob.dat": "a\x00M\n"})
        rc, out = self.merged()
        self.assertEqual(rc, 1, out)
        self.assertIn("src/blob.dat", out)

    def test_a_file_the_job_deleted_and_main_changed_refuses_before_the_merge(self):
        self.commit("a file", {"src/gone.py": "g = 1\n"})
        (self.repo / "src" / "gone.py").unlink()
        self.sealed_job({})  # the job's only change: it deletes src/gone.py
        self.assertNotIn("src/gone.py", self.git(self.repo, "ls-tree", "-r", "--name-only", "job"))
        self.commit("main changes it", {"src/gone.py": "g = 2\n"})
        rc, out = self.merged()
        self.assertEqual(rc, 1, out)
        self.assertIn("src/gone.py", out)


class Fix2Hint(Merge):
    def test_a_record_hash_refusal_points_to_the_full_close_not_to_merged(self):
        self.git(self.repo, "checkout", "-q", "-b", "job")
        self.unsealed_flow()
        self.assertEqual(self.gate("close", "W-1")[0], 0)
        self.git(self.repo, "checkout", "-q", "main")
        self.rcommit("W-1: edit", {"moves.measured.json": {"out:v": 2, "out:w": 5, "out:x": 0}})
        rc, out = self.merged()
        self.assertEqual(rc, 1, out)
        self.assertNotIn("close W-1 --merged;", out)
        self.assertIn("predict-gate.sh close W-1; it must name every refusal id above", out)


class Fix2PatternWithNoPrefix(Merge):
    binding = dict(rf.BINDING, branches={"change": "{id}-{name}"})

    def test_no_remote_and_a_job_pattern_with_no_literal_prefix_passes_on_main_with_a_note(self):
        self.sealed_job(TWO, branch="W-1-thing")
        self.git(self.repo, "checkout", "-q", "-b", "release-main")
        self.git(self.repo, "merge", "-q", "--no-ff", "-m", "Merge the job", "W-1-thing")
        rc, out = self.merged()
        self.assertEqual(rc, 0, out)
        self.assertIn("starts with a placeholder", out)


if __name__ == "__main__":
    unittest.main()
