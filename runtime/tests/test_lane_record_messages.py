"""Work order BK58, from the first project: four lane reviews whose dispatch prompts had no one-line full-path
`Record folder:` line were told at stop to write their record "at the repository root", and copied it into the main
checkout; one dispatch with `Record folder:` alone on its line and the path on the next was refused without saying
what form the line takes. Pinned here: the stop names the folder it means as a full path and says why it was not
decided at dispatch; the form refusal says the path goes on the label's line; and today's behaviour for a set-up
lane clone (its full path is allowed at dispatch, and the stop checks the record there). Uses test_gate_events'
scratch project and hook helpers; only the tests defined here run from this file.
"""

import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

import test_gate_events as ge

TOP = Path(__file__).resolve().parent.parent.parent
NOT_DECIDED = ("No record folder was decided at dispatch, because the dispatch prompt had no one-line full-path "
               "`Record folder:` line")
LANE_TREE = ("If you worked in another clone (a lane clone), do not copy your record here: the gate paths are checked "
             "in this checkout, not in yours. Leave it in your clone and say where in your final message")
LANE_RECORDS = "a run in another clone (a lane clone) names this records runs/ folder on that line too."


class Helpers:
    hook = ge.TestRefusalsWriteOneEvent.hook
    home = ge.TestRefusalsWriteOneEvent.home
    pre = ge.TestRefusalsWriteOneEvent.pre
    sent = ge.TestRefusalsWriteOneEvent.sent
    stop = ge.TestRefusalsWriteOneEvent.stop
    verdict = ge.TestRefusalsWriteOneEvent.verdict

    def undecided_stop(self, **extra):
        """A reviewer stop whose prompt has no `Record folder:` line: (verdict, block reason)."""
        p = self.hook(self.stop("reviewer", "Review W1.\nStop line: 90,000\n", "r", **extra))
        out = json.loads(p.stdout) if p.stdout.strip() else {}
        return self.verdict(p), out.get("reason", "")

    def assert_undecided_names(self, write, **extra):
        v, why = self.undecided_stop(**extra)
        self.assertEqual(v, "block", why)
        self.assertEqual([e["gate"] for e in self.refusals()], ["stop:run-record"])
        self.assertIn(write, why)
        self.assertIn(NOT_DECIDED, why)
        self.assertNotIn("at the repository root", why)
        self.assertIn("requires a run record", why)
        self.assertIn("with contract.md and findings.md", why)
        return why


class TreeMode(Helpers, ge.Scratch):
    def test_an_undecided_stop_names_the_reviews_folder_as_a_full_path(self):
        # the folder as the binding writes it (test_team_roles reads that), then the checkout as a full path
        why = self.assert_undecided_names(
            f"write runs/<YYYY-MM-DD>-<subject>-<protocol>/ in the checkout {self.work}/ ")
        self.assertIn(LANE_TREE, why)
        self.assertNotIn(LANE_RECORDS, why)

    def test_the_checkout_is_the_stop_root_in_home_form_from_a_subfolder(self):
        """BK58 fix round 1 (F2): with the checkout under HOME the message names it as ~/..., and a stop whose cwd is
        a subfolder still names the checkout's root, not the cwd."""
        h = self.home()
        for n in (".claude", "plugin"):
            shutil.copytree(h / n, self.root / n)
        self.home = lambda: self.root
        sub = self.work / "sub"
        sub.mkdir()
        rel = self.work.relative_to(self.root).as_posix()
        why = self.assert_undecided_names(
            f"write runs/<YYYY-MM-DD>-<subject>-<protocol>/ in the checkout ~/{rel}/ ", cwd=str(sub))
        self.assertNotIn(str(self.work), why)

    def test_a_prompt_with_the_line_but_no_dispatch_decision_is_not_told_the_line_is_missing(self):
        """BK58 fix round 2 (the owner's blind review, F1): the prompt names its folder in full, but the dispatch log
        holds no decision for it (from before the check, or no longer in the log's last lines). The stop still
        blocks, and its reason says the dispatch has no record of deciding the line, not that the line is missing."""
        rv = self.work / "runs" / "2026-12-19-T7-step1-review"
        p = self.hook(self.stop("reviewer", f"Review T7.\nRecord folder: {rv}/\nStop line: 90,000\n", "r"))
        out = json.loads(p.stdout) if p.stdout.strip() else {}
        why = out.get("reason", "")
        self.assertEqual(self.verdict(p), "block", p.stdout + p.stderr)
        self.assertEqual([e["gate"] for e in self.refusals()], ["stop:run-record"])
        self.assertNotIn("had no one-line full-path", why)
        self.assertNotIn("next time", why)
        self.assertIn("the dispatch has no record of deciding it", why)

    def test_a_record_folder_line_with_its_path_on_the_next_line_says_where_the_path_goes(self):
        rv = self.work / "runs" / "2026-12-19-T7-step1-review"
        p = self.hook(self.pre("role:reviewer", f"Review T7.\nRecord folder:\n{rv}/\nStop line: 90,000\n"))
        self.assertEqual(self.verdict(p), "deny", p.stdout + p.stderr)
        self.assertEqual([e["gate"] for e in self.refusals()], ["dispatch:record-folder"])
        self.assertIn("is not in the form the record check reads", p.stdout)
        self.assertIn("the full path goes on the same line as the label, `Record folder: ~/<path>/`", p.stdout)

    def test_a_set_up_lane_clones_full_path_is_allowed_and_its_record_is_checked_there(self):
        """Today's behaviour, pinned (architect look and repro, 2026-12-19): a lane clone with its binding and
        `bakehouse setup --pointer <main clone>` run; a role:reviewer line naming a folder in it is allowed, and
        the stop reads the record in the lane clone, never in the main checkout."""
        lane = self.root / "work-lane1"
        subprocess.run(["git", "clone", "-q", str(self.work), str(lane)], check=True, capture_output=True)
        (lane / ".team").mkdir()
        shutil.copy(self.work / ".team" / "binding.json", lane / ".team" / "binding.json")
        r = subprocess.run([sys.executable, str(TOP / "bin" / "bakehouse"), "setup", "--pointer", str(self.work)],
                           cwd=str(lane), capture_output=True, text=True, env=dict(self.env, HOME=str(self.home())))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        name = "2026-12-19-T7-step1-review"
        folder, main = lane / "runs" / name, self.work / "runs" / name
        p = self.hook(self.pre("role:reviewer", f"Review T7.\nRecord folder: {folder}/\nStop line: 90,000\n"))
        self.assertEqual(self.verdict(p), "allow", p.stdout + p.stderr)
        sent = json.loads(p.stdout)["hookSpecificOutput"]["updatedInput"]["prompt"]
        # a gate test present only in the lane clone, as on a lane's unmerged branch
        (lane / "tests").mkdir()
        (lane / "tests" / "test_only_in_lane.py").write_text("import unittest\n")

        def write(at):
            (at / "review").mkdir(parents=True)
            (at / "review" / "findings.md").write_text("F1\n")
            (at / "review" / "mutations.json").write_text(json.dumps(
                [{"id": "m1", "mutation": "x", "site": "a.py:1", "gate": "tests/test_only_in_lane.py",
                  "verdict": "killed"}]))
            (at / "contract.md").write_text("c\n")

        write(main)  # the main checkout's folder of the same name is not the one decided
        p = self.hook(self.stop("reviewer", sent, "r"))
        self.assertEqual(self.verdict(p), "block", p.stdout + p.stderr)
        self.assertIn(f"{folder}/", p.stdout)
        write(folder)
        p = self.hook(self.stop("reviewer", sent, "r2"))
        self.assertEqual(self.verdict(p), "none", p.stdout + p.stderr)


class RecordsMode(Helpers, ge.Scratch):
    def setUp(self):
        super().setUp()
        self.binding.pop("reviews")  # records mode: run folders are runs/ in the records worktree
        (self.work / ".team" / "binding.json").write_text(json.dumps(self.binding))

    def test_an_undecided_stop_names_the_records_runs_folder_as_a_full_path(self):
        why = self.assert_undecided_names(
            f"write {self.records / 'runs'}/<YYYY-MM-DD>-<subject>-<protocol>/ in the records worktree with ")
        self.assertIn("in the records worktree", why)
        self.assertIn(LANE_RECORDS, why)
        self.assertNotIn(LANE_TREE, why)


if __name__ == "__main__":
    unittest.main()
