"""BK28 (unhobbling round 2): the prompt texts the work order settles stay settled.
Standard library only: python3 -m unittest test_unhobbling_prompts"""
import os
import re
import shlex
import subprocess
import tempfile
import unittest
from pathlib import Path

from test_role_prompts import records_block

ROOT = Path(__file__).resolve().parent.parent.parent


def read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


def flat(rel):
    return " ".join(read(rel).split())


class NoShownBudget(unittest.TestCase):
    """(1) No brief template, skill or doc shows an agent a token or turn budget."""

    FILES = ("commands/change.md", "commands/refactor.md", "skills/pm/SKILL.md",
             "skills/dev-team/SKILL.md", "docs/PROJECT-TEAM.md", "agents/engineer.md")

    def test_no_template_carries_a_budget_field(self):
        for rel in self.FILES:
            text = read(rel)
            for shown in ("[PM: tokens]", "[PM: turns]", "Leave 15 turns", "token budget.", "turn budget."):
                self.assertNotIn(shown, text, f"{rel} still shows an agent a budget: {shown}")

    FIGURE = re.compile(r"(?i)\b\d[\d,.]*\s*k?\s+(?:tokens|turns)\b|\b(?:tokens|turns)\s*:\s*\d|\bbudget\b")

    def test_no_brief_template_and_no_agent_shows_a_figure_or_a_budget(self):
        # fix round 1 F10 (d20261212-b03ab8): any figure of tokens or turns, and the word budget, not only the old fields
        for rel in ("commands/change.md", "commands/refactor.md"):
            text = read(rel)
            templates = text[text.index("## Brief templates"):]
            self.assertIsNone(self.FIGURE.search(templates), rel)
        for agent in sorted((ROOT / "agents").glob("*.md")):
            self.assertIsNone(self.FIGURE.search(agent.read_text(encoding="utf-8")), agent.name)

    def test_the_pm_skill_puts_no_prediction_in_a_prompt(self):
        # fix round 1 F3 (d20261212-b03ab8): the PM states its prediction to the owner; the hook code is unchanged
        pm = flat("skills/pm/SKILL.md")
        self.assertNotIn("Predicted tokens", pm)
        self.assertIn("State the dispatch's predicted size to the owner, in the one-line cost statement, and not in "
                      "the prompt or the brief: the agent would read it as a budget.", pm)
        self.assertNotRegex(pm, r"(?i)\b(?:cap|budget|limit)\b[^.]{0,40}\bin the brief\b")

    def test_the_pm_skill_no_longer_puts_the_cap_in_the_brief(self):
        self.assertNotIn("put that cap, not a larger number, in the brief", flat("skills/pm/SKILL.md"))
        self.assertIn("The brief shows the agent no turn or token budget other than the stop line, which is a backstop",
                      flat("skills/pm/SKILL.md"))


class TurnCaps(unittest.TestCase):
    """(2) Each capped agent type's maxTurns sits above its measured use (turns.json in BK28's record);
    effort stays high until its own measured item."""

    CAPS = {"architect": 120, "engineer": 300, "reviewer": 200, "design-author": 100, "design-reviewer": 80}

    def test_each_cap_and_effort(self):
        for name, cap in self.CAPS.items():
            front = read(f"agents/{name}.md").split("\n---\n", 1)[0]
            self.assertRegex(front, rf"(?m)^maxTurns: {cap}$", name)
            self.assertRegex(front, r"(?m)^effort: high$", name)


class SealsWrittenOnce(unittest.TestCase):
    """(3) The seal mechanics are written once, in the engineer brief template; step 6.1 points to it and to
    docs/PREDICT-GATE.md "Sealing"; agents/engineer.md keeps its rule sentence."""

    def test_each_seal_command_is_written_once_in_change_md_inside_the_brief(self):
        change = read("commands/change.md")
        brief = change[change.index("### Engineer brief"):change.index("### Reviewer brief")]
        for cmd in ("predict-gate.sh seal {id} <round> <file>", "predict-gate.sh seal-code {id} <round> --",
                    "predict-gate.sh seal {id} <round> <measured file> --report", "for a seal"):
            self.assertEqual(change.count(cmd), 1, cmd)
            self.assertIn(cmd, brief)

    def test_step_6_1_points_to_the_brief_and_the_sealing_section(self):
        change = read("commands/change.md")
        step = " ".join(change[change.index("### 6. Engineer"):change.index("2. **The prediction check")].split())
        self.assertIn("The seal mechanics are written once, in the [engineer brief](#engineer-brief)'s Gate line", step)
        self.assertIn('`docs/PREDICT-GATE.md`, "Sealing"', step)
        self.assertIn("**Sealing: the evidence close will judge.**", read("docs/PREDICT-GATE.md"))


class NoHistoryNotes(unittest.TestCase):
    """(4) History notes in the PM skill's rule sentences are shortened to their reason."""

    def test_the_pm_skill_keeps_the_reasons_not_the_history(self):
        pm = flat("skills/pm/SKILL.md")
        for note in ("written in after", "written into the tool after", "(BK2:", "planted faults"):
            self.assertNotIn(note, pm)
        for reason in ("so a rushed heuristic does not reach the owner as fact",
                       "(Seesaw: a symptom patched downstream comes back)",
                       "so a change does not find its edge cases one review round at a time"):
            self.assertIn(reason, pm)


class NoCapitalBoosters(unittest.TestCase):
    """(5) agents/human-expert.md's capital NEVER is lowercase; no prompt shouts a rule word."""

    def test_no_capital_rule_word_in_the_prompts(self):
        files = sorted((ROOT / "agents").glob("*.md")) + sorted((ROOT / "skills").glob("*/SKILL.md")) \
            + sorted((ROOT / "commands").glob("*.md"))
        for f in files:
            self.assertIsNone(re.search(r"\b(NEVER|ALWAYS|MUST)\b", f.read_text(encoding="utf-8")), f.name)
        self.assertIn("Never hand it your own recommendation: it reads blind.", flat("agents/human-expert.md"))


class RecordsCommitByPath(unittest.TestCase):
    """(6) d20261212-289d91: the PM commits the records by path, and every file keeps "never git add -A"."""

    def test_every_file_says_never_add_all_and_none_uses_it(self):
        for rel in ("skills/pm/SKILL.md", "commands/change.md", "commands/refactor.md", "commands/health.md"):
            text = flat(rel)
            self.assertIn("Never `git add -A`", text, rel)
            self.assertEqual(text.count("add -A"), text.count("Never `git add -A`"), rel)


class PmBuilt(unittest.TestCase):
    """(7) d20261212-10c0f7: on a fast, small change with no new mechanism the PM may build it itself; the reviewer
    is always kept; the result line says who built it. commands/refactor.md is unchanged."""

    LINE = ("Agents do the reviewing. An engineer agent builds, except on a work order the door routes fast with a "
            "small change and no new mechanism, where the PM may build it itself (step 6); the result line says who "
            "built it.")

    def test_change_md_states_it_in_the_header_step_6_and_step_8(self):
        change = read("commands/change.md")
        self.assertIn(self.LINE, flat("commands/change.md"))
        self.assertNotIn("Agents do the building", flat("commands/change.md"))
        step6 = " ".join(change[change.index("### 6. Engineer"):change.index("1. **Dispatch.**")].split())
        self.assertIn("or the PM itself on a fast, small change", step6)
        self.assertIn("The reviewer (step 7) is always dispatched.", step6)
        self.assertIn("The work order's result line says who built it", step6)
        step8 = " ".join(change[change.index("### 8. Fix round"):change.index("Send the findings")].split())
        self.assertIn("or by the PM itself while the work order is routed fast", step8)
        self.assertIn("Agents do the building and the reviewing.", flat("commands/refactor.md"))


class PmRechecks(unittest.TestCase):
    """(8) d20261212-3b4d97: the PM skill and the dev-team skill say the same about checking agents' claims;
    decision.sh's --read rule is unchanged."""

    LINE = ("A subagent's report is input to the PM. The PM checks at its source each claim the owner will act on (a "
            "finding behind a decision, a number in a reply, a pass or fail behind a merge or release) and passes the "
            "rest on as the agent's words, labelled so.")

    def test_both_skills_state_it_and_the_read_rule_stays(self):
        for rel in ("skills/pm/SKILL.md", "skills/dev-team/SKILL.md"):
            self.assertIn(self.LINE, flat(rel), rel)
        self.assertNotIn("Check it before it is reported or committed", flat("skills/dev-team/SKILL.md"))
        self.assertNotIn("the PM checks it before it reaches the owner", flat("skills/pm/SKILL.md"))
        self.assertIn("never an agent's report", flat("skills/pm/SKILL.md"))


class DispatchRule(unittest.TestCase):
    """(9) d20261212-46ac8c: every file states the dispatch rule the same way; look-around's separate wait folds into
    the go on the work order."""

    S1 = ("Inside an approved work order and within its wave's ceiling, the PM dispatches the agents the route calls "
          "for, stating each cost in one line.")
    S2 = ("The owner's go is needed for more than one agent at once, for a dispatch that could pass the ceiling, and "
          "for agents outside an approved work order beyond one bounded task.")

    def test_every_file_states_it_the_same_way(self):
        for rel in ("commands/change.md", "commands/refactor.md", "skills/pm/SKILL.md", "skills/dev-team/SKILL.md"):
            text = flat(rel)
            self.assertIn(self.S1, text, rel)
            self.assertIn(self.S2, text, rel)
            for old in ("No dispatch without the owner's go", "wait for the owner's go", "State spend in tokens before "
                        "each dispatch", "say what it will cost and get a yes"):
                self.assertNotIn(old, text, rel)

    def test_look_around_waits_for_no_second_go(self):
        change = flat("commands/change.md")
        self.assertNotIn("on look-around the spend waits", change)
        self.assertNotIn("On look-around, wait for the owner's go", change)
        self.assertEqual(change.count("The owner's go at step 4.3 covers it on every route"), 2)

    def test_the_getting_started_guide_states_the_same_rule(self):
        # fix round 1 F4 (d20261212-b03ab8)
        guide = flat("docs/GETTING-STARTED.md")
        self.assertIn(self.S1, guide)
        self.assertIn(self.S2.replace("The owner's go", "Your go"), guide)
        self.assertNotIn("states a token estimate and waits for your go", guide)


class FixRound1Pointers(unittest.TestCase):
    """Fix round 1 (d20261212-b03ab8): F5, the engineer brief's Tracker line asks who built it; F6, step 6.1 points to
    the mainFollows merge order."""

    def test_the_engineer_brief_asks_for_built_by(self):
        change = read("commands/change.md")
        brief = " ".join(change[change.index("### Engineer brief"):change.index("### Reviewer brief")].split())
        self.assertIn("who built it (`built by: the PM` or `built by: an engineer agent`)", brief)

    def test_step_6_1_points_to_the_merge_order(self):
        change = read("commands/change.md")
        step = " ".join(change[change.index("**Seals.**"):change.index("2. **The prediction check")].split())
        self.assertIn('`docs/PROJECT-TEAM.md`, "Two product branches that follow one branch"', step)
        self.assertIn("### Two product branches that follow one branch (`mainFollows`)", read("docs/PROJECT-TEAM.md"))


class RecordsBlockRuns(unittest.TestCase):
    """Fix round 2 (d20261213-9d6666), from the blind review: the PM skill's records block, run as written, reports a
    refused commit (F2), reads each path as a name (F3) and makes no commit when it lists nothing (F4)."""

    def run_block(self, setup):
        with tempfile.TemporaryDirectory() as t:
            rec = Path(t) / "records"
            env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": t, "GIT_CONFIG_NOSYSTEM": "1",
                   "GIT_CONFIG_GLOBAL": str(Path(t) / ".gitconfig"), "TMPDIR": t}

            def git(*a):
                return subprocess.run(["git", "-C", str(rec), *a], check=True, env=env, capture_output=True,
                                      text=True).stdout

            subprocess.run(["git", "init", "-q", str(rec)], check=True, env=env)
            git("config", "user.email", "bob@example.com")
            git("config", "user.name", "Bob")
            for f in ("ops/events.jsonl", "runs/r1/x.md"):
                (rec / f).parent.mkdir(parents=True, exist_ok=True)
                (rec / f).write_text("{}\n")
            git("add", "-A")
            git("commit", "-q", "-m", "start")
            setup(rec, git)
            run = records_block(read("skills/pm/SKILL.md")).replace("<records>", shlex.quote(str(rec))).replace(
                "<work order or 'records'>", "W")
            p = subprocess.run(["bash", "-c", run], env=env, capture_output=True, text=True)
            return (p.returncode, git("log", "--format=%s"), git("show", "--format=", "--name-only", "HEAD"),
                    git("status", "--porcelain", "--untracked-files=all"))

    def test_a_refused_commit_makes_the_block_fail(self):
        def setup(rec, git):
            hook = rec / ".git" / "hooks" / "pre-commit"
            hook.write_text("#!/bin/sh\nexit 1\n")
            hook.chmod(0o755)
            (rec / "runs/r1/x.md").write_text("changed\n")
        code, log, _, _ = self.run_block(setup)
        self.assertNotEqual(code, 0)
        self.assertEqual(log.split(), ["start"])

    def test_a_name_like_a_pattern_never_takes_the_ops_ledger(self):
        def setup(rec, git):
            (rec / "ops/events.jsonl").write_text("{}\n{}\n")
            (rec / "o*").write_text("{}\n")
        code, _, committed, left = self.run_block(setup)
        self.assertEqual(code, 0)
        self.assertEqual(committed.split(), ["o*"])
        self.assertEqual(left.splitlines(), [" M ops/events.jsonl"])

    def test_nothing_listed_makes_no_commit_even_with_the_ops_ledger_staged(self):
        def setup(rec, git):
            (rec / "ops/events.jsonl").write_text("{}\n{}\n")
            git("add", "--", "ops/events.jsonl")
        code, log, _, left = self.run_block(setup)
        self.assertEqual(code, 0)
        self.assertEqual(log.split(), ["start"])
        self.assertEqual(left.splitlines(), ["M  ops/events.jsonl"])


if __name__ == "__main__":
    unittest.main()
