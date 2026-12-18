"""Tests for BK54: one round count for a work order (decision.rounds), read by the door's trouble rules and by
decision.sh ask's re-check and step-back triggers, and the step-back round as a setting (stepBackRound). Standard
library only; every test writes to a scratch folder. python3 -m unittest runtime/tests/test_round_count.py"""
import json
import os
import sys
import tempfile
import time
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_door  # noqa: E402  (by module: a class imported by name would run its tests here too)
import test_outcome_prompt  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import decision  # noqa: E402

RECHECK = "decision: re-check trigger: "
STEP = "decision: step-back trigger: "


def row(kind, task, ts, agent="a1", **more):
    return {"event": "agent", "agent": agent, "kind": kind, "task": task, "ts": ts, "tokens": 1, **more}


class Rounds(unittest.TestCase):
    """decision.rounds, each source alone, and rows that do not read."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def folder(self, *files, mtime=None):
        run = self.dir / "2026-12-17-T7-step1-review"
        for f in files:
            (run / f).parent.mkdir(parents=True, exist_ok=True)
            (run / f).write_text("x")
            if mtime is not None:
                os.utime(run / f, (mtime, mtime))
        return ("T7", date(2026, 12, 17), str(run), None, True)

    def test_asks_fix_round_counts_as_before(self):
        events = [{"kind": "ask", "task": "T7", "fixRound": 1}, {"kind": "ask", "task": "t7", "fixRound": 3},
                  {"kind": "ask", "task": "T8"}]
        self.assertEqual(decision.rounds([], events), {"t7": 3})

    def test_findings_fix_n_and_review_r_n_names(self):
        self.assertEqual(decision.rounds([self.folder("findings.md", "findings-fix2.md")], []), {"t7": 2})
        self.assertEqual(decision.rounds([self.folder("review/findings.md", "review-r3/findings.md")], []),
                         {"t7": 2}, "fix1: review-rN is round N-1, as findings-fixN.md names review N+1")
        self.assertEqual(decision.rounds([("T7", date(2026, 12, 17), "x", {("review-r1", "findings.md"): None}, False)],
                                         []), {}, "review-r1 is the first review: round 0")

    def test_names_read_from_git_or_a_receipt(self):
        run = ("T7", date(2026, 12, 17), "runs/x", {("review-r2", "findings.md"): None, ("", "findings.md"): "o"},
               False)
        self.assertEqual(decision.rounds([run], []), {"t7": 1})

    def test_engineer_runs_after_a_review(self):
        spent = [row("engineer", "T7", "2026-12-17T10:00:00+00:00", "e1"),
                 row("reviewer", "T7", "2026-12-17T11:00:00+00:00", "r1"),
                 row("engineer", "T7", "2026-12-17T12:00:00+00:00", "e3"),  # a new engineer: round 1
                 row("reviewer", "T7", "2026-12-17T13:00:00+00:00", "r2"),
                 row("engineer", "T7", "2026-12-17T14:00:00+00:00", "e2")]  # a new engineer: round 2
        self.assertEqual(decision.rounds([], [], spent), {"t7": 2})

    def test_a_correct_row_is_not_an_engineer_run(self):
        spent = [row("engineer", "T7", "2026-12-17T10:00:00+00:00", "e1"),
                 row("reviewer", "T7", "2026-12-17T11:00:00+00:00", "r1"),
                 row("engineer", "T7", "2026-12-17T12:00:00+00:00", "e1", corrects=True)]  # a figure fixed
        self.assertEqual(decision.rounds([], [], spent), {})

    def test_resumes_with_no_review_between_are_one_run(self):
        spent = [row("reviewer", "T7", "2026-12-17T11:00:00+00:00", "r1"),
                 row("engineer", "T7", "2026-12-17T11:10:00+00:00", "e1"),
                 row("engineer", "T7", "2026-12-17T11:40:00+00:00", "e1", corrects=True),  # same hour
                 row("engineer", "T7", "2026-12-17T16:00:00+00:00", "e1", corrects=True),  # later, no review between
                 row("engineer", "T7", "2026-12-17T16:05:00+00:00", "e9")]  # a second engineer, same round
        self.assertEqual(decision.rounds([], [], spent), {"t7": 1})

    def test_a_refactor_s_steps_are_no_rounds(self):  # fix2 H2: E,R,E,R,E,R,E over 4 steps counts 0
        runs = [("T7", date(2026, 12, 17), f"runs/2026-12-17-T7-step{n}-review", {}, False) for n in (1, 2, 3, 4)]
        multi = decision.multi_step(runs, {"reviewName": "{date}-{id}-step{n}-review"})
        self.assertEqual(multi, {"t7"})
        spent = [row("engineer", "T7", "2026-12-17T10:00:00+00:00", "e1")]
        for i in (1, 2, 3):
            spent += [row("reviewer", "T7", f"2026-12-17T1{2 * i - 1}:00:00+00:00", f"r{i}"),
                      row("engineer", "T7", f"2026-12-17T1{2 * i}:00:00+00:00", f"e{i + 1}")]
        self.assertEqual(decision.rounds(runs, [], spent, multi), {})
        self.assertEqual(decision.multi_step(runs[:1], {}), set(), "one step: a change job, counted as before")

    def test_one_step_with_a_fix_engineer_after_its_review_counts_1(self):  # fix2 H2
        runs = [("T7", date(2026, 12, 17), "runs/2026-12-17-T7-step1-review", {}, False)]
        spent = [row("engineer", "T7", "2026-12-17T10:00:00+00:00", "e1"),
                 row("reviewer", "T7", "2026-12-17T11:00:00+00:00", "r1"),
                 row("engineer", "T7", "2026-12-17T12:00:00+00:00", "e2")]
        self.assertEqual(decision.rounds(runs, [], spent, decision.multi_step(runs, {})), {"t7": 1})

    def test_no_review_no_round(self):
        spent = [row("engineer", "T7", "2026-12-17T10:00:00+00:00", "e1"),
                 row("engineer", "T7", "2026-12-17T12:00:00+00:00", "e2")]
        self.assertEqual(decision.rounds([], [], spent), {})

    def test_a_findings_file_on_disk_is_a_review_at_its_time(self):
        t = time.time() - 3600
        run = self.folder("findings.md", mtime=t)
        spent = [row("engineer", "T7", decision.datetime.datetime.fromtimestamp(t - 60).astimezone().isoformat(), "e1"),
                 row("engineer", "T7", decision.datetime.datetime.fromtimestamp(t + 60).astimezone().isoformat(), "e2")]
        self.assertEqual(decision.rounds([run], [], spent), {"t7": 1})

    def test_rows_that_do_not_read_count_nothing(self):
        events = [["not", "an", "object"], {"kind": "ask", "task": "T7", "fixRound": "2"},
                  {"kind": "ask", "task": "T7", "fixRound": True}, {"kind": "ask", "task": 7, "fixRound": 0}]
        spent = ["x", 5, None, row("reviewer", "T7", 20261217, "r1"), row("reviewer", "T7", "not a time", "r1"),
                 row("reviewer", ["T7"], "2026-12-17T11:00:00+00:00", "r1"),
                 row("engineer", "T7", "2026-12-17T12:00:00+00:00", "e1")]
        run = ("T7", date(2026, 12, 17), "runs/x", {("a",): None, (1, 2): None, "flat": None}, False)
        self.assertEqual(decision.rounds([run], events, spent), {})


class Triggers(test_outcome_prompt.Ask):
    """decision.sh ask reads the round count: with no --fix-round, re-check at round 2 and step-back at the
    step-back round fire (printed and recorded) and refuse nothing."""

    def spend(self, *rows):
        p = self.records / "spend" / "ledger.jsonl"
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("a") as f:
            for r in rows:
                f.write(json.dumps(r) + "\n")

    def review_folder(self, *names):
        for n in names:
            d = self.work / "runs" / "2026-01-01-T7-step1-review" / n
            d.mkdir(parents=True, exist_ok=True)
            (d / "findings.md").write_text("# Findings\n")

    def rounds_by_spend(self, n):
        rows = [row("engineer", "T7", "2026-01-01T08:00:00+00:00", "e0")]
        for i in range(n):
            rows += [row("reviewer", "T7", f"2026-01-01T{9 + 2 * i:02d}:00:00+00:00", f"r{i}"),
                     row("engineer", "T7", f"2026-01-01T{10 + 2 * i:02d}:00:00+00:00", f"e{i + 1}")]
        self.spend(*rows)

    def test_round_1_fires_nothing(self):
        self.rounds_by_spend(1)
        p = self.ask()
        self.assertNotIn(RECHECK, p.stderr)
        self.assertNotIn(STEP, p.stderr)
        self.assertEqual(self.rows()[-1]["triggers"], [])

    def test_round_2_by_engineer_runs_fires_re_check_and_refuses_nothing(self):
        self.rounds_by_spend(2)
        p = self.ask()
        self.assertIn(RECHECK + "fix round 2 of T7: a second round means the design may be wrong; re-check at the"
                      " source first (--rechecked) (no flag needed: this ask opens no round)\n", p.stderr)
        self.assertNotIn(STEP, p.stderr)
        self.assertEqual(self.rows()[-1]["triggers"], ["re-check"])
        self.assertIsNone(self.rows()[-1]["fixRound"])

    def test_round_3_by_review_folder_fires_step_back(self):
        self.review_folder("review", "review-r4")
        p = self.ask()
        self.assertIn(RECHECK + "fix round 3 of T7", p.stderr)
        self.assertIn(STEP + "T7 is at fix round 3 (rounds asked so far: none): step back across the whole problem"
                      " first (--stepped-back) (no flag needed: this ask opens no round)\n", p.stderr)
        self.assertEqual(self.rows()[-1]["triggers"], ["re-check", "step-back"])

    def test_round_2_by_findings_fix_name_fires_re_check(self):
        self.review_folder(".")
        (self.work / "runs" / "2026-01-01-T7-step1-review" / "findings-fix2.md").write_text("# Findings\n")
        self.assertIn(RECHECK + "fix round 2 of T7", self.ask().stderr)

    def test_a_refactor_s_steps_fire_nothing(self):  # fix2 H2: four step folders, engineers after reviews
        for n in (1, 2, 3, 4):
            (self.work / "runs" / f"2026-01-01-T7-step{n}-review").mkdir(parents=True, exist_ok=True)
        self.rounds_by_spend(3)
        p = self.ask()
        self.assertNotIn(RECHECK, p.stderr)
        self.assertEqual(self.rows()[-1]["triggers"], [])

    def test_another_work_order_s_rounds_do_not_count(self):
        self.rounds_by_spend(3)
        p = self.ask(task="T8")
        self.assertNotIn(RECHECK, p.stderr)

    def test_a_recheck_ask_opens_no_round_and_fires_neither(self):
        self.round_(1)
        self.round_(2)
        p = self.ask("--recheck")
        self.assertNotIn(RECHECK, p.stderr)
        self.assertNotIn(STEP, p.stderr)

    def test_asks_with_fix_round_fire_as_before(self):
        self.assertEqual(self.rows(), [])
        self.round_(1)
        two = self.round_(2)
        self.assertIn(RECHECK + "fix round 2 of T7", two.stderr)
        self.assertNotIn(STEP, two.stderr)
        three = self.round_(3)
        self.assertIn(STEP + "T7 is at fix round 3 (rounds asked so far: [1, 2])", three.stderr)
        self.assertEqual([r["triggers"] for r in self.rows()],
                         [["upstream"], ["upstream", "re-check"], ["upstream", "re-check", "step-back"]])
        # a question inside round 3 (no --fix-round) reads the ledger's count: both fire, and it is not refused
        p = self.ask()
        self.assertEqual(self.rows()[-1]["triggers"], ["re-check", "step-back"])
        self.assertIn(STEP + "T7 is at fix round 3", p.stderr)

    def test_a_round_from_another_source_raises_a_fix_round_ask(self):
        self.review_folder("review-r3")
        p = self.ask("--fix-round", "1", "--layer", "in", "--owners", "1", "--area", "reader",
                     "--upstream", "opened the source rows first", ok=False)
        self.assertIn(RECHECK + "fix round 2 of T7", p.stderr)
        self.assertIn("fix round 2 of T7: give --rechecked", p.stderr)
        self.assertEqual(self.refusals()[-1]["gate"], "decision:rechecked")

    def test_a_plain_ask_with_two_rounds_asked_does_not_fire_step_back(self):  # fix1 F9, mutant R4
        self.round_(1)
        self.round_(2)
        p = self.ask()
        self.assertEqual(self.rows()[-1]["triggers"], ["re-check"])
        self.assertNotIn(STEP, p.stderr)

    def test_the_step_back_refusal_reads_a_count_from_another_source(self):  # fix1 F9, mutant R6
        self.rounds_by_spend(3)
        why = "opened the source rows first"
        p = self.ask("--fix-round", "1", "--layer", "in", "--owners", "1", "--area", "reader", "--upstream", why,
                     "--rechecked", why, ok=False)
        self.assertIn(STEP + "T7 is at fix round 3", p.stderr)
        self.assertEqual(self.refusals()[-1]["gate"], "decision:stepped-back")

    # ---------- stepBackRound ----------

    def project_config(self, cfg):
        (self.work / ".team" / "decision-config.json").write_text(json.dumps(cfg))

    def test_step_back_round_default_is_3(self):
        cfg = json.loads((Path(decision.__file__).parent / "decision-config.json").read_text())
        self.assertEqual(cfg["stepBackRound"], 3)

    def test_a_project_sets_step_back_round_2(self):
        self.project_config({"stepBackRound": 2})
        self.rounds_by_spend(2)
        p = self.ask()
        self.assertIn(STEP + "T7 is at fix round 2", p.stderr)
        self.assertEqual(self.rows()[-1]["triggers"], ["re-check", "step-back"])

    def test_step_back_round_2_on_a_fix_round_ask_needs_stepped_back(self):
        self.project_config({"stepBackRound": 2})
        self.round_(1)
        why = "opened the source rows first"
        p = self.ask("--fix-round", "2", "--layer", "in", "--owners", "1", "--area", "reader", "--upstream", why,
                     "--rechecked", why, ok=False)
        self.assertIn(STEP + "T7 is at fix round 2", p.stderr)
        self.assertEqual(self.refusals()[-1]["gate"], "decision:stepped-back")
        self.round_(2, "--stepped-back", why)

    def test_a_step_back_round_that_does_not_read_is_named_and_3_is_used(self):
        self.rounds_by_spend(2)
        for bad in ("2", 0, True, None, 2.5):
            with self.subTest(bad=bad):
                self.project_config({"stepBackRound": bad})
                p = self.ask()
                self.assertIn(f'"stepBackRound" in {self.work / ".team" / "decision-config.json"} is {bad!r}, not a'
                              " whole number of 1 or more; the default 3 is used", p.stderr)
                self.assertNotIn(STEP, p.stderr)
                self.assertNotIn("Traceback", p.stderr)

    def test_a_spend_ledger_line_that_does_not_read_is_skipped(self):
        self.rounds_by_spend(2)
        with (self.records / "spend" / "ledger.jsonl").open("a") as f:
            f.write("not json\n[1, 2]\n" + json.dumps(row("engineer", 5, "x")) + "\n")
        p = self.ask()
        self.assertIn(RECHECK + "fix round 2 of T7", p.stderr)
        self.assertNotIn("Traceback", p.stderr)

    def test_a_decision_row_with_a_text_fix_round_is_not_a_round(self):
        self.round_(1)
        with self.decisions.open("a") as f:  # a copy of round 1's row, its fixRound a text
            f.write(json.dumps(dict(self.rows()[-1], id="dx", fixRound="5")) + "\n")
        p = self.round_(2)
        self.assertIn(RECHECK + "fix round 2 of T7", p.stderr)
        self.assertNotIn("Traceback", p.stderr)


class DoorRounds(test_door.Door):
    """The door's troubled count and look-fix-round read the same count."""

    def spend(self, task, n):
        p = self.records() / "spend" / "ledger.jsonl"
        p.parent.mkdir(parents=True, exist_ok=True)
        t = time.time() - 86400
        rows = [row("engineer", task, self.iso(t), "e0")]
        for i in range(n):
            rows += [row("reviewer", task, self.iso(t + 600 * (2 * i + 1)), f"r{i}"),
                     row("engineer", task, self.iso(t + 600 * (2 * i + 2)), f"e{i + 1}")]
        with p.open("a") as f:
            for r in rows:
                f.write(json.dumps(r) + "\n")

    @staticmethod
    def iso(t):
        return decision.datetime.datetime.fromtimestamp(t).astimezone().isoformat(timespec="seconds")

    def test_engineer_runs_after_reviews_make_a_work_order_troubled(self):
        self.commit("A1: x", "src/a.py")
        self.spend("A1", 1)
        self.assertEqual(self.route("src/a.py")[0], "fast", "round 1: not troubled")
        self.spend("A1", 2)
        out = self.door("src/a.py")
        self.assertEqual((out["route"], [r["rule"] for r in out["reasons"]]), ("look-around", ["look-fix-round"]))
        self.assertEqual(out["reasons"][0]["figure"], 2)

    def test_a_review_r_n_folder_counts(self):
        self.commit("A1: x", "src/a.py")
        run = self.repo / "notes" / "done" / f"{self.day(1)}-A1-review" / "review-r3"
        run.mkdir(parents=True)
        (run / "findings.md").write_text("# Findings\n")
        self.assertEqual(self.route("src/a.py"), ("look-around", ["look-fix-round"]))

    def test_spend_rows_outside_the_window_do_not_count(self):
        self.commit("A1: x", "src/a.py")
        p = self.records() / "spend" / "ledger.jsonl"
        p.parent.mkdir(parents=True, exist_ok=True)
        old = time.time() - 30 * 86400
        p.write_text("".join(json.dumps(r) + "\n" for r in (
            row("reviewer", "A1", self.iso(old), "r0"), row("engineer", "A1", self.iso(old + 60), "e1"),
            row("reviewer", "A1", self.iso(old + 120), "r1"), row("engineer", "A1", self.iso(old + 180), "e2"))))
        self.assertEqual(self.route("src/a.py")[0], "fast")


if __name__ == "__main__":
    unittest.main()
