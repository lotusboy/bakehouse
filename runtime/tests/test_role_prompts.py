"""Role and agent prompts that must agree with the rules beside them. Standard library only.

Review B3: the PM's reply shape asked every update for a decision id and a spend line, against the
one-line run-start notice, the short session-start hand-back, and §8 ("none is required"). Since R6 the
shape is a three-point core; the exceptions and the ledger-only decision id still hold. Review B4:
the refactor reviewer was told both "at least 5" mutations and "`[]` when you performed none"."""

import os
import re
import shlex
import subprocess
import tempfile
import unittest
from pathlib import Path

RUNTIME = Path(__file__).resolve().parent.parent


def records_block(text):
    """The PM skill's records-commit block, the fenced sh block in the records bullet, without its indent."""
    m = re.search(r"\n  ```sh\n(  R=<records>;.*?)\n  ```\n", text, re.DOTALL)
    return "\n".join(line[2:] for line in m.group(1).split("\n")) if m else ""


def bullet(text, head):
    """The list item that starts with **head**, up to the next top-level item or heading."""
    m = re.search(
        r"^- \*\*" + re.escape(head) + r"\*\*.*?(?=^- \*\*|^#)",
        text,
        re.MULTILINE | re.DOTALL,
    )
    return " ".join(m.group(0).split()) if m else ""


class TestPmReplyShape(unittest.TestCase):
    def setUp(self):
        self.pm = (RUNTIME.parent / "skills" / "pm" / "SKILL.md").read_text()
        self.shape = bullet(self.pm, "A short core in every update.")
        self.assertTrue(self.shape)

    def test_b3_the_shape_covers_results_and_questions_and_names_its_two_exceptions(
        self,
    ):
        self.assertIn(
            "Every update that reports a result, and every question to the owner, carries three things",
            self.shape,
        )
        self.assertIn(
            'the one-line notice when a run starts (§4, "Say when a run starts")',
            self.shape,
        )
        self.assertIn(
            "the session-start hand-back (§3, step 2)", self.shape
        )
        self.assertIn("**Say when a run starts.**", self.pm)
        self.assertNotIn("Every update and every question", self.pm)

    def test_b3_the_decision_id_and_spend_lines_apply_only_where_their_tool_is_used(
        self,
    ):
        self.assertIn(
            "Where the owner keeps a decision ledger (§8), log the question before sending it",
            self.shape,
        )
        self.assertNotIn("**Spend:**", self.pm)
        self.assertIn("none is required", self.pm)


class TestRecordsAndLanes(unittest.TestCase):
    """S16 M6, M7: the PM commits the records worktree; a lane's commands name the variables the tools read."""

    def setUp(self):
        self.pm = (RUNTIME.parent / "skills" / "pm" / "SKILL.md").read_text()
        self.change = (RUNTIME.parent / "commands" / "change.md").read_text()
        self.refactor = (RUNTIME.parent / "commands" / "refactor.md").read_text()

    def test_m6_the_pm_commits_the_records_after_each_close_and_before_the_session_ends(self):
        # BK28 (d20261212-289d91, d20261212-f9a4e6): the PM commits by path, as every other file says; fix round 1
        # (d20261212-b03ab8): the paths come from --porcelain -z and go to git through --pathspec-from-file
        b = bullet(self.pm, "The records folder is always committed: after each close, and before the session ends.")
        self.assertIn("`bakehouse record commit <the run folder> -m \"<work order>: records\"` in records mode", b)
        block = records_block(self.pm)
        self.assertIn("status --porcelain -z --no-renames --untracked-files=all -- . ':!ops/events.jsonl' "
                      "':!ops/events'", block)
        self.assertIn("--literal-pathspecs add --pathspec-from-file=\"$add\" --pathspec-file-nul", block)
        self.assertIn("--literal-pathspecs commit -m \"<work order or 'records'>: records\" "
                      "--pathspec-from-file=\"$all\" --pathspec-file-nul", block)
        # fix round 2 (d20261213-9d6666): the block keeps git's exit status past its clean-up
        self.assertTrue(block.endswith('rc=$?; rm -f "$add" "$all"; [ $rc -eq 0 ]'), block)
        self.assertIn("Never `git add -A`: other sessions may have writes in flight.", b)
        self.assertEqual(self.pm.count("add -A"), 1)

    def test_p2_2_the_records_commit_stages_everything_but_the_ops_ledger(self):
        # S16 fix2 P2-2: the seal anchors commit the ops ledger themselves, by path; the PM's commit leaves it alone.
        # BK28 fix round 1 (d20261212-b03ab8): the PM's block, run as written, commits every other change by its own
        # path: the lane ledger, a rename, a deletion, a name with a space and one with an accent
        block = records_block(self.pm)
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
            for f in ("ops/events.jsonl", "ops/lanes.jsonl", "runs/r1/old.md", "gone.md"):
                (rec / f).parent.mkdir(parents=True, exist_ok=True)
                (rec / f).write_text("{}\n")
            git("add", "-A")
            git("commit", "-q", "-m", "start")
            git("mv", "runs/r1/old.md", "runs/r1/new.md")
            (rec / "gone.md").unlink()
            for f in ("ops/events.jsonl", "ops/lanes.jsonl"):
                (rec / f).write_text("{}\n{}\n")
            for f in ("ops/events/alpha.jsonl", "ops/lanes/alpha.jsonl", "decisions/ledger.jsonl",
                      "spend/ledger/alpha.jsonl", "runs/r1/a b.md", "runs/r1/caf\u00e9.md"):
                (rec / f).parent.mkdir(parents=True, exist_ok=True)
                (rec / f).write_text("{}\n")
            run = block.replace("<records>", shlex.quote(str(rec))).replace("<work order or 'records'>", "W")
            p = subprocess.run(["bash", "-c", run], env=env, capture_output=True, text=True)
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            committed = git("-c", "core.quotepath=false", "show", "--format=", "--name-only", "--no-renames",
                            "HEAD").split("\n")
            left = git("-c", "core.quotepath=false", "status", "--porcelain", "--untracked-files=all").splitlines()
        self.assertEqual(sorted(x for x in committed if x),
                         ["decisions/ledger.jsonl", "gone.md", "ops/lanes.jsonl", "ops/lanes/alpha.jsonl",
                          "runs/r1/a b.md", "runs/r1/caf\u00e9.md", "runs/r1/new.md", "runs/r1/old.md",
                          "spend/ledger/alpha.jsonl"])
        self.assertEqual(sorted(left), [" M ops/events.jsonl", "?? ops/events/alpha.jsonl"])

    def test_m7_the_lane_variables_are_named_where_lanes_are_set(self):
        for text in (self.pm, self.change, self.refactor):
            self.assertIn("BAKEHOUSE_LANE=", text)
            self.assertIn("BAKEHOUSE_WO=", text)
            self.assertIn("The older lane variable names are not read", " ".join(text.split()))


class TestSkillReferences(unittest.TestCase):
    """S16 M11: a skill names the PM role by its skill name, which resolves from any project; docs/TOOLS.md lists
    the pm skill and session-start.py."""

    def test_the_method_skills_name_the_pm_skill_by_name(self):
        for name in ("dev-team", "step-back", "live-prism"):
            with self.subTest(skill=name):
                text = (RUNTIME.parent / "skills" / name / "SKILL.md").read_text()
                self.assertNotIn("skills/pm/SKILL.md", text)
        self.assertIn("`bakehouse:pm`", (RUNTIME.parent / "skills" / "dev-team" / "SKILL.md").read_text())

    def test_tools_lists_the_pm_skill_and_session_start(self):
        tools = (RUNTIME.parent / "docs" / "TOOLS.md").read_text()
        self.assertIn("\n| `pm` |", tools)
        self.assertIn("\n| `session-start.py` |", tools)


class TestReviewerPrompt(unittest.TestCase):
    # shortcut: the name keeps the released key, which BK27's amendment 1 (d20261212-5c2ca2) lets this body change
    # but not move; it now asserts coverage criteria, not 5 rows. Rename it when a work order may move the key.
    def test_b4_the_reviewer_owes_at_least_5_rows(self):
        text = " ".join(
            (RUNTIME.parent / "agents" / "reviewer.md").read_text().split()
        )
        # BK27 F8: coverage criteria replace the fixed quotas of 10 moved units and 5 mutations
        self.assertIn(
            "Perform mutations yourself: the engineer's, and your own, until each check the change adds or "
            "claims, and each changed condition, comparison or constant an output depends on, has been attacked "
            "at least once.", text
        )
        self.assertIn(
            "Confirm moved units are verbatim: compare them mechanically where the diff allows it, and read by "
            "hand the units whose surroundings changed.", text
        )
        self.assertIn("One row per mutation performed (section 3).", text)
        for quota in ("at least 10", "at least 5"):
            self.assertNotIn(quota, text)
        self.assertNotIn("when you performed none", text)


class TestEngineerSeals(unittest.TestCase):
    """0.17.5: an engineer committed its prediction and baseline and handed back without sealing either; the
    seal rule was only in change.md step 6.1, which the PM reads. The engineer's own brief and prompt say it."""

    def test_the_engineer_brief_template_names_the_seal_commands(self):
        change = (RUNTIME.parent / "commands" / "change.md").read_text()
        brief = " ".join(change[change.index("### Engineer brief"):change.index("### Reviewer brief")].split())
        self.assertIn("predict-gate.sh seal {id} <round> <file>", brief)
        self.assertIn("predict-gate.sh seal-code {id} <round> -- <git commit args>", brief)
        self.assertIn("predict-gate.sh seal {id} <round> <measured file> --report <measure report>", brief)
        # fix1 F1: step 6.1 orders no prediction seal against a baseline seal; each is sealed at its own commit
        self.assertNotIn("baseline, then the prediction", brief)
        self.assertIn("Seal the prediction at the commit that adds it, and the baseline at the commit that adds it",
                      brief)
        # fix1 F5, F2, F3
        self.assertIn("after its baseline is sealed", brief)
        self.assertIn("With the binding's `mainFollows` set, the first round's baseline seals only when the main "
                      "clone's `<branch>` is merged into this branch; if the seal refuses for that reason, stop and "
                      "report it to the PM.", brief)
        self.assertIn("In a clone, run `bakehouse setup --pointer` first, as this brief's clone line says; without "
                      "it, give each seal `--repo <the main clone>`.", brief)
        # 0.17.5 fix2 (review F7): the brief's clone line tells the engineer to run setup, so nothing may forbid it
        self.assertNotIn("never run `bakehouse setup`", " ".join(brief.split()))
        self.assertIn("If it still refuses with `--repo`, stop and report it to the PM.", brief)
        self.assertIn("Never set `OPS_TS` or `OPS_COMMIT` for a seal.", brief)

    def test_the_engineer_prompt_states_the_seal_rule(self):
        # BK28 (d20261212-f9a4e6): the mechanics are written once, in the engineer brief template; the engineer's
        # prompt keeps the rule sentence and points to the brief
        text = " ".join((RUNTIME.parent / "agents" / "engineer.md").read_text().split())
        self.assertIn("In a change job you must seal what you commit, as your brief says: its Gate line writes out "
                      "each seal.", text)
        for word in ("predict-gate.sh seal", "--report", "seal-code", "mainFollows"):
            self.assertNotIn(word, text)


class TestFixRoundChain(unittest.TestCase):
    """0.17.6: a fix round whose prediction names no `"baseline"` takes the measure report's `base` as its code
    base, so close read the earlier rounds' code as its own. Step 8 and the engineer brief template name the chain
    (docs/PREDICT-GATE.md, "A chained round")."""

    CHAIN = ("a fix round's prediction names the round before's measured file as its `\"baseline\"` "
             "(`\"baseline\": \"moves.measured.json\"` in fix1, `\"baseline\": \"moves.measured.fix1.json\"` in "
             "fix2), and that measured file is sealed before this round's prediction is sealed")

    def test_step_8_and_the_engineer_brief_name_the_chain(self):
        change = (RUNTIME.parent / "commands" / "change.md").read_text()
        step8 = " ".join(change[change.index("### 8. Fix round"):change.index("### 9.")].split())
        brief = " ".join(change[change.index("### Engineer brief"):change.index("### Reviewer brief")].split())
        for name, text in (("step 8", step8), ("engineer brief", brief)):
            with self.subTest(name):
                self.assertIn(self.CHAIN, text.replace("A fix round's", "a fix round's"))
                # a fix round with its own baseline file keeps that option (PREDICT-GATE.md, "Rounds")
                self.assertIn("its own `moves.baseline<R>.json`", text)


if __name__ == "__main__":
    unittest.main()
