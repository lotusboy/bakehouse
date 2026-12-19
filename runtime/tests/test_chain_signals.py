"""Tests for BK61: three chain signals on the fix-round ask (decision.sh ask --task <id> --fix-round N), each refusing
the ask until --stepped-back is given, as the step-back at round 3 does: fix-of-fix (a finding whose Origin is
`this, round K`), outside-ground (findings in 2 or more files outside the work order's ground: line) and pm-cause
(--pm-cause). Standard library only; every test writes to a scratch project.
python3 -m unittest runtime/tests/test_chain_signals.py"""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_outcome_prompt  # noqa: E402  (by module: a class imported by name would run its tests here too)

FIX_OF_FIX = "decision: fix-of-fix trigger: "
OUTSIDE = "decision: outside-ground trigger: "
PM_CAUSE = "decision: pm-cause trigger: "
STEP = "decision: step-back trigger: "
WHY = "opened the source rows first"
RUN = "2026-01-01-T7-step1-review"
REFUSED = ": give --stepped-back, the step-back you did first"


def finding(fid, site, origin, severity="P2"):
    return f"## {fid} ({severity}): a finding\nSite: {site}\nOrigin: {origin}\n\nWhat it is.\n\n"


class ChainSignals(test_outcome_prompt.Ask):
    def findings(self, *found, name="findings.md"):
        d = self.work / "runs" / RUN
        d.mkdir(parents=True, exist_ok=True)
        (d / name).write_text("# T7 review findings\n\n" + "".join(found))

    def ground(self, line='ground: "runtime/decision.py" "docs/"'):
        t = self.work / "docs" / "TRACKER.md"
        t.parent.mkdir(parents=True, exist_ok=True)
        t.write_text(f"## T7: a work order\n\nid: T7\nneed: a need\n{line}\n\n## T8: another\n\nid: T8\n"
                     'ground: "lib/"\n')

    def track(self, *paths):
        """The files a Site may name: only a file git tracks counts (a Site in prose names none)."""
        for rel in paths:
            (self.work / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.work / rel).write_text("x\n")
        self.git("add", "--", *paths)

    def spend(self, *rows):
        p = self.records / "spend" / "ledger.jsonl"
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("a") as f:
            for r in rows:
                f.write(json.dumps(r) + "\n")

    def refused(self, p):
        self.assertNotEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(self.refusals()[-1]["gate"], "decision:stepped-back")
        return p.stderr

    # ---------- fix-of-fix ----------

    def test_fix_of_fix_fires_refuses_and_passes_with_a_step_back(self):
        self.round_(1)
        self.findings(finding("F1", "runtime/decision.py:12", "this, round 1"), finding("F2", "docs/X.md:3", "this"))
        err = self.refused(self.round_(2, ok=False))
        self.assertIn(FIX_OF_FIX + f"fix round 2 of T7: findings in code an earlier fix round wrote (F1 in {RUN}/"
                      "findings.md, Site runtime/decision.py:12, written by fix round 1); step back across the whole"
                      " problem first (--stepped-back)\n", err)
        self.assertIn(f"decision: the fix-of-fix trigger fired on fix round 2 of T7 (F1 in {RUN}/findings.md, Site"
                      " runtime/decision.py:12, written by fix round 1)" + REFUSED, err)
        self.assertNotIn(STEP, err)
        self.round_(2, "--stepped-back", WHY)
        self.assertEqual(self.rows()[-1]["triggers"], ["upstream", "re-check", "fix-of-fix"])

    def test_the_owner_s_blind_review_file_is_read_and_marks_and_case_are_allowed(self):
        self.round_(1)
        self.findings("## F1 (P3): a finding\n- **Site:** runtime/decision.py:5\n- **Origin:** This, Round 1\n",
                      name="owner-blind-review.md")
        err = self.refused(self.round_(2, ok=False))
        self.assertIn(FIX_OF_FIX + f"fix round 2 of T7: findings in code an earlier fix round wrote (F1 in {RUN}/"
                      "owner-blind-review.md, Site runtime/decision.py:5, written by fix round 1)", err)

    def test_a_re_check_s_findings_file_is_read(self):
        self.round_(1)
        self.findings(finding("F1", "runtime/decision.py:12", "this"))
        self.findings(finding("G1", "runtime/decision.py:40", "this, round 1"), name="findings-fix1.md")
        err = self.refused(self.round_(2, ok=False))
        self.assertIn(f"(G1 in {RUN}/findings-fix1.md, Site runtime/decision.py:40, written by fix round 1)", err)

    def test_a_round_at_or_after_the_one_asked_fires_nothing(self):
        self.round_(1)
        self.findings(finding("F1", "runtime/decision.py:1", "this, round 2"),
                      finding("F2", "runtime/decision.py:2", "THIS, ROUND 3"))
        self.assertNotIn(FIX_OF_FIX, self.round_(2).stderr)

    def test_the_round_may_be_written_as_fix_round_or_without_the_comma(self):
        self.round_(1)
        self.round_(2)
        self.findings(finding("F1", "runtime/decision.py:1", "this, fix round 1"),
                      finding("F2", "runtime/decision.py:2", "this round 2"))
        err = self.refused(self.ask("--fix-round", "3", "--layer", "in", "--owners", "1", "--area", "reader",
                                    "--upstream", WHY, "--rechecked", WHY, ok=False))
        self.assertIn("F1 in", err)
        self.assertIn("written by fix round 1, F2 in", err)
        self.assertIn("written by fix round 2)", err)

    def test_findings_files_in_a_subfolder_of_the_run_folder_are_read(self):
        self.round_(1)
        d = self.work / "runs" / RUN / "review"
        d.mkdir(parents=True)
        (d / "findings.md").write_text(finding("F1", "runtime/decision.py:12", "this, round 1"))
        (d / "owner-blind-review.md").write_text("## F2 (LOW): x\nSite: runtime/decision.py:20\nOrigin: this, round 1\n")
        err = self.refused(self.round_(2, ok=False))
        self.assertIn(f"F1 in {RUN}/review/findings.md, Site runtime/decision.py:12, written by fix round 1", err)
        self.assertIn(f"F2 in {RUN}/review/owner-blind-review.md, Site runtime/decision.py:20, written by fix round 1",
                      err)

    def test_findings_this_work_order_did_not_cause_do_not_count_outside_the_ground(self):
        self.ground()
        self.track("lib/a.py", "lib/b.py")
        self.findings(finding("N1", "lib/a.py:3", "earlier (BASE has it)", severity="P3"),
                      finding("N2", "lib/b.py:9", "elsewhere", severity="P3"))
        self.assertNotIn(OUTSIDE, self.round_(1).stderr)

    def test_another_markdown_file_in_the_run_folder_is_not_read(self):
        self.round_(1)
        self.findings(finding("F1", "runtime/decision.py:1", "this, round 1"), name="notes.md")
        self.assertNotIn(FIX_OF_FIX, self.round_(2).stderr)

    def test_origins_that_name_no_round_fire_nothing(self):
        self.round_(1)
        self.findings(finding("F1", "runtime/decision.py:1", "this"),
                      finding("F2", "runtime/decision.py:2", "this, not checked against BASE"),
                      finding("F3", "runtime/decision.py:3", "earlier (the sentence is in BASE)"),
                      finding("F4", "runtime/decision.py:4", "elsewhere"),
                      finding("F5", "runtime/decision.py:5", "this, round 0"))
        p = self.round_(2)
        self.assertNotIn(FIX_OF_FIX, p.stderr)
        self.assertEqual(self.rows()[-1]["triggers"], ["upstream", "re-check"])

    def test_a_round_built_by_hand_fires_the_same_as_one_built_by_an_agent(self):
        self.findings(finding("F1", "runtime/decision.py:12", "this, round 1"))
        self.round_(1, "--stepped-back", WHY)
        by_hand = self.refused(self.round_(2, ok=False))
        self.spend({"event": "agent", "agent": "e1", "kind": "engineer", "task": "T7",
                    "ts": "2026-01-01T08:00:00+00:00", "tokens": 1},
                   {"event": "agent", "agent": "r1", "kind": "reviewer", "task": "T7",
                    "ts": "2026-01-01T09:00:00+00:00", "tokens": 1},
                   {"event": "agent", "agent": "e2", "kind": "engineer", "task": "T7",
                    "ts": "2026-01-01T10:00:00+00:00", "tokens": 1})
        by_agent = self.refused(self.round_(2, ok=False))
        self.assertIn(FIX_OF_FIX, by_hand)
        self.assertEqual(by_hand, by_agent)

    def test_with_the_step_back_round_one_refusal_names_both(self):
        self.round_(1)
        self.round_(2)
        self.findings(finding("F1", "runtime/decision.py:12", "this, round 2"))
        err = self.refused(self.ask("--fix-round", "3", "--layer", "in", "--owners", "1", "--area", "reader",
                                    "--upstream", WHY, "--rechecked", WHY, ok=False))  # round_(3) steps back
        self.assertIn("decision: T7 is at fix round 3 (rounds asked so far: [1, 2]); the fix-of-fix trigger fired on"
                      f" fix round 3 of T7 (F1 in {RUN}/findings.md, Site runtime/decision.py:12, written by fix"
                      " round 2)" + REFUSED, err)

    # ---------- outside-ground ----------

    def test_outside_ground_fires_refuses_and_passes_with_a_step_back(self):
        self.ground()
        self.track("runtime/agent-roles.py", "lib/b.py", "docs/X.md")
        self.findings(finding("F1", "runtime/agent-roles.py:877", "this"), finding("F2", "lib/b.py", "this"),
                      finding("F3", "docs/X.md:3", "this"))
        err = self.refused(self.round_(1, ok=False))
        self.assertIn(OUTSIDE + "fix round 1 of T7: findings sit in 2 files outside the work order's ground:"
                      " lib/b.py, runtime/agent-roles.py; step back across the whole problem first (--stepped-back)\n",
                      err)
        self.assertIn("decision: the outside-ground trigger fired on fix round 1 of T7 (2 files outside the work"
                      " order's ground: lib/b.py, runtime/agent-roles.py)" + REFUSED, err)
        self.round_(1, "--stepped-back", WHY)
        self.assertEqual(self.rows()[-1]["triggers"], ["upstream", "outside-ground"])

    def test_inside_the_ground_or_one_file_outside_fires_nothing(self):
        self.ground()
        self.track("runtime/decision.py", "docs/a/b.md", "lib/b.py")
        self.findings(finding("F1", "runtime/decision.py:3", "this"), finding("F2", "docs/a/b.md", "this"),
                      finding("F3", "lib/b.py:1", "this"), finding("F4", "`lib/b.py` line 9", "this"),
                      finding("F5", "none", "this"))
        p = self.round_(1)
        self.assertNotIn(OUTSIDE, p.stderr)
        self.assertEqual(self.rows()[-1]["triggers"], ["upstream"])

    def test_a_site_that_names_no_tracked_file_counts_for_nothing(self):
        self.ground()
        self.track("lib/b.py")
        self.findings(finding("F1", "the brief, its third line", "this"), finding("F2", "lib/b.py:4", "this"),
                      finding("F3", "lib/gone.py:2", "this"))
        p = self.round_(1)
        self.assertNotIn(OUTSIDE, p.stderr)
        self.track("lib/gone.py")
        self.assertIn(OUTSIDE + "fix round 2 of T7: findings sit in 2 files outside the work order's ground:"
                      " lib/b.py, lib/gone.py;", self.refused(self.round_(2, ok=False)))

    def test_the_blind_review_file_is_read_whatever_its_severity_word(self):
        self.round_(1)
        self.findings("## F1 (LOW): a finding\nSite: runtime/decision.py:5\nOrigin: this, round 1\n\n"
                      "## N1 (NOTE): a note\nSite: runtime/decision.py:9\nOrigin: this, round 1\n",
                      name="owner-blind-review.md")
        err = self.refused(self.round_(2, ok=False))
        self.assertIn(f"F1 in {RUN}/owner-blind-review.md, Site runtime/decision.py:5, written by fix round 1, N1 in"
                      f" {RUN}/owner-blind-review.md, Site runtime/decision.py:9, written by fix round 1)", err)

    def test_the_reviewer_s_file_is_read_as_written(self):
        self.round_(1)
        self.findings(finding("F1", "runtime/decision.py:5", "this, round 1", severity="LOW"))
        self.assertNotIn(FIX_OF_FIX, self.round_(2).stderr)

    def test_no_ground_line_fires_nothing(self):
        self.ground(line="branch: x")
        self.findings(finding("F1", "runtime/agent-roles.py:877", "this"), finding("F2", "lib/b.py", "this"))
        self.assertNotIn(OUTSIDE, self.round_(1).stderr)

    # ---------- pm-cause ----------

    def test_pm_cause_fires_refuses_passes_with_a_step_back_and_is_recorded(self):
        err = self.refused(self.round_(1, "--pm-cause", "d20260101-abcdef", ok=False))
        self.assertIn(PM_CAUSE + "fix round 1 of T7: the finding came in with a PM decision or workaround:"
                      " d20260101-abcdef; step back across the whole problem first (--stepped-back)\n", err)
        self.assertIn("decision: the pm-cause trigger fired on fix round 1 of T7 (the finding came in with a PM"
                      " decision or workaround: d20260101-abcdef)" + REFUSED, err)
        self.round_(1, "--pm-cause", "d20260101-abcdef", "--stepped-back", WHY)
        self.assertEqual(self.rows()[-1]["triggers"], ["upstream", "pm-cause"])
        self.assertEqual(self.rows()[-1]["pmCause"], "d20260101-abcdef")

    def test_pm_cause_is_null_when_not_given(self):
        self.round_(1)
        self.assertIn("pmCause", self.rows()[-1])
        self.assertIsNone(self.rows()[-1]["pmCause"])

    # ---------- no --fix-round ----------

    def test_an_ask_with_no_fix_round_fires_none_of_the_three(self):
        self.ground()
        self.findings(finding("F1", "runtime/agent-roles.py:877", "this, round 1"),
                      finding("F2", "lib/b.py", "this, round 1"))
        p = self.ask("--pm-cause", "d20260101-abcdef")
        for line in (FIX_OF_FIX, OUTSIDE, PM_CAUSE):
            self.assertNotIn(line, p.stderr)
        self.assertEqual(self.rows()[-1]["triggers"], [])
        self.assertEqual(self.rows()[-1]["pmCause"], "d20260101-abcdef")


if __name__ == "__main__":
    unittest.main()
