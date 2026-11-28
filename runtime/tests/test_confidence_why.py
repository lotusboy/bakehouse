"""0.18.0: an ask says why its confidence is that number (--confidence-why) and whether the recommended option is
the proper fix (--proper-fix), required below the project's line ("whyBelow" in decision-config.json).
Standard library only: python3 -m unittest test_confidence_why"""
import json
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_gate_events import Scratch  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent.parent
WHY = ["--confidence-why", "measured on the suite; one flaky test keeps it lower"]
FIX = ["--proper-fix", "yes"]


class Base(Scratch):
    def setUp(self):
        super().setUp()
        self.env["DECISION_NOW"] = "2026-10-10T12:00:00+01:00"
        self.decisions = self.records / "decisions" / "ledger.jsonl"
        self.n = 0

    def config(self, **keys):
        (self.work / ".team" / "decision-config.json").write_text(json.dumps(keys))

    def run_(self, *args, env=None):
        return subprocess.run([str(self.rt / "decision.sh"), *args], cwd=self.work, capture_output=True, text=True,
                              env=dict(self.env, **(env or {})))

    def ask(self, conf, *extra, env=None):
        self.n += 1
        return self.run_("ask", "--category", "spend", "--question", f"Run it {self.n}?", "--option", "yes",
                         "--option", "no", "--recommendation", "yes", "--confidence", str(conf),
                         "--evidence-kind", "measured", "--evidence", "WIP.md", *extra,
                         env=dict({"DECISION_TS": "2026-10-10T10:00:00+01:00"}, **(env or {})))

    def recorded(self, p):
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        return self.rows()[-1]

    def refused(self, p, gate, *words):
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertEqual(self.refusals()[-1]["gate"], gate, p.stderr)
        for w in words:
            self.assertIn(w, p.stderr)

    def rows(self):
        return [json.loads(x) for x in self.decisions.read_text().splitlines()] if self.decisions.exists() else []

class Why(Base):
    # 1
    def test_below_the_line_both_are_required_and_both_are_recorded(self):
        self.config(whyBelow=0.8)
        self.refused(self.ask(0.7, *FIX), "decision:confidence-why", "--confidence-why", "0.8")
        self.refused(self.ask(0.7, *WHY), "decision:proper-fix", "--proper-fix", "0.8")
        self.assertEqual(self.rows(), [])
        row = self.recorded(self.ask(0.7, *WHY, *FIX))
        self.assertEqual(row["confidenceWhy"], WHY[1])
        self.assertEqual(row["properFix"], {"verdict": "yes"})
        row = self.recorded(self.ask(0.7, *WHY, "--proper-fix", "no: move the check into the loader"))
        self.assertEqual(row["properFix"], {"verdict": "no", "fix": "move the check into the loader"})

    def test_an_autonomous_decision_follows_the_same_rule(self):
        self.config(whyBelow=0.8)
        self.refused(self.ask(0.6, "--autonomous"), "decision:confidence-why", "--confidence-why")
        self.recorded(self.ask(0.6, "--autonomous", *WHY, *FIX))

    # 2
    def test_at_or_above_the_line_neither_is_needed_and_neither_is_written(self):
        self.config(whyBelow=0.8)
        for conf in (0.8, 0.95):
            row = self.recorded(self.ask(conf))
            self.assertNotIn("confidenceWhy", row)
            self.assertNotIn("properFix", row)
        self.assertEqual(self.recorded(self.ask(0.9, *WHY))["confidenceWhy"], WHY[1])

    # 3
    def test_a_proper_fix_of_another_form_is_refused(self):
        self.config(whyBelow=0.8)
        for bad in ("maybe", "no:", "no:   ", "no"):
            with self.subTest(bad=bad):
                self.refused(self.ask(0.9, "--proper-fix", bad), "decision:proper-fix", "yes", "no: <the proper fix>")
        self.assertEqual(self.rows(), [])

    # 4
    def test_why_below_zero_turns_the_requirement_off_and_a_bad_value_is_refused(self):
        self.config(whyBelow=0)
        self.recorded(self.ask(0.3))
        for bad in (1.5, -0.1, "0.8", True, None):
            with self.subTest(bad=bad):
                self.config(whyBelow=bad)
                self.refused(self.ask(0.9), "decision:why-below-config", '"whyBelow"', ".team/decision-config.json")

    # 5
    def test_a_backfilled_ask_is_not_refused(self):
        self.config(whyBelow=0.8)
        env = {"DECISION_BACKFILL": "1", "DECISION_TS": "2026-10-09T08:00:00+01:00"}
        self.recorded(self.run_("ask", "--category", "spend", "--question", "q", env=env))
        self.recorded(self.ask(0.5, env=env))

    # 6
    def test_review_and_decisions_md_show_the_fields_only_when_present(self):
        self.config(whyBelow=0.8)
        self.recorded(self.ask(0.9))
        out = self.run_("review", "--md").stdout
        md = (self.records / "DECISIONS.md").read_text()
        self.assertNotIn("Why that confidence", md)
        self.assertNotIn("proper fix", out.lower())
        self.recorded(self.ask(0.7, *WHY, "--proper-fix", "no: move the check into the loader"))
        out = self.run_("review", "--md").stdout
        self.assertIn(WHY[1], out)
        self.assertIn("no: move the check into the loader", out)
        self.assertIn("why conf", out)
        md = (self.records / "DECISIONS.md").read_text()
        self.assertIn(f"- **Why that confidence:** {WHY[1]}.", md)
        self.assertIn("- **Proper fix:** no: move the check into the loader.", md)
        self.recorded(self.ask(0.7, *WHY, *FIX))
        self.assertIn("- **Proper fix:** yes.", (self.records / "DECISIONS.md").read_text())

    def test_status_shows_the_fields_of_an_assumed_answer_only_when_present(self):
        self.config(whyBelow=0.8, unattended={"enabled": True})
        self.assertEqual(self.run_("unattended", "start", "--why", "owner said unattended").returncode, 0)
        plain = self.recorded(self.ask(0.9))["id"]
        why = self.recorded(self.ask(0.9, *WHY, *FIX))["id"]
        for did in (plain, why):
            p = self.run_("answer", did, "--assumed", "--est-tokens", "1000")
            self.assertEqual(p.returncode, 0, p.stderr)
        code = ("import json, sys; sys.path.insert(0, sys.argv[1]); import bakehouse_status as s;"
                " sys.exit(s.main(sys.argv[2:], None))")
        p = subprocess.run([sys.executable, "-c", code, str(self.rt), "--json", "--repo", str(self.work)],
                           capture_output=True, text=True, env=self.env)
        self.assertEqual(p.returncode, 0, p.stderr)
        got = {d["id"]: d for d in json.loads(p.stdout)["assumedToConfirm"]}
        self.assertNotIn("confidenceWhy", got[plain])
        self.assertNotIn("properFix", got[plain])
        self.assertEqual((got[why]["confidenceWhy"], got[why]["properFix"]), (WHY[1], {"verdict": "yes"}))
        p = subprocess.run([sys.executable, "-c", code, str(self.rt), "--repo", str(self.work)],
                           capture_output=True, text=True, env=self.env)
        self.assertIn(f"why {WHY[1]}; proper fix: yes", p.stdout)
        self.assertEqual(p.stdout.count("why "), 1)



class Fix1(Base):
    """Review fix round 1 (0.18.0)."""

    def test_f1_a_backfill_is_not_refused_by_the_form_or_the_config(self):
        env = {"DECISION_BACKFILL": "1", "DECISION_TS": "2026-10-09T08:00:00+01:00"}
        self.config(whyBelow=0.8)
        row = self.recorded(self.ask(0.5, "--proper-fix", "maybe", env=env))
        self.assertNotIn("properFix", row)
        self.config(whyBelow="x")
        self.recorded(self.ask(0.5, env=env))

    def test_f3_both_missing_are_named_in_one_refusal(self):
        self.config(whyBelow=0.8)
        self.refused(self.ask(0.7), "decision:confidence-why", "--confidence-why", "--proper-fix", "0.8")

    def test_f5_a_value_is_one_line_and_its_own_stop_is_kept(self):
        self.config(whyBelow=0.8)
        row = self.recorded(self.ask(0.7, "--confidence-why", "line one\n  line | two?",
                                     "--proper-fix", "no:  do it\nright!"))
        self.assertEqual(row["confidenceWhy"], "line one line | two?")
        self.assertEqual(row["properFix"], {"verdict": "no", "fix": "do it right!"})
        md = (self.records / "DECISIONS.md").read_text()
        self.assertIn("- **Why that confidence:** line one line | two?\n", md)
        self.assertIn("- **Proper fix:** no: do it right!\n", md)
        self.assertNotIn("?.", md)


class Fix1Text(unittest.TestCase):
    BLIND = "A blind ask (`ask-blind`) records both in the ledger and leaves both lines out of the question as sent."
    BARE = "`--proper-fix` takes a bare `yes`, or `no: <the proper fix>`"

    def test_f2_a_blind_ask_records_both_and_sends_neither(self):
        for f in ("skills/pm/SKILL.md", "skills/blind-readers/SKILL.md"):
            with self.subTest(file=f):
                self.assertIn(self.BLIND, " ".join((ROOT / f).read_text().split()))
        text = (ROOT / "skills" / "blind-readers" / "SKILL.md").read_text()
        step7 = text[text.index("Before sending each question:"):]
        step7 = step7[:step7.index("```", step7.index("```") + 3)]
        for words in ("--confidence-why", "--proper-fix"):
            self.assertIn(words, step7)

    def test_f4_the_skills_say_the_argument_is_bare(self):
        for f in ("skills/pm/SKILL.md", "skills/step-back/SKILL.md"):
            with self.subTest(file=f):
                self.assertIn(self.BARE, " ".join((ROOT / f).read_text().split()))

# 7
class Text(unittest.TestCase):
    def test_the_pm_skill_and_step_back_name_both_lines_and_both_arguments(self):
        for f in ("skills/pm/SKILL.md", "skills/step-back/SKILL.md"):
            text = (ROOT / f).read_text()
            for words in ("Why 0.N:", "Proper fix: yes / no, because", "--confidence-why", "--proper-fix"):
                with self.subTest(file=f, words=words):
                    self.assertIn(words, text)

    def test_the_docs_list_the_key_and_the_arguments(self):
        team = (ROOT / "docs" / "PROJECT-TEAM.md").read_text()
        self.assertIn('"whyBelow"', team)
        tools = (ROOT / "runtime" / "decision.sh").read_text()
        for words in ("--confidence-why", "--proper-fix"):
            self.assertIn(words, tools)


if __name__ == "__main__":
    unittest.main()
