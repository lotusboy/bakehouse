"""BK32: the agent-roles hook's brief check. At a dispatch from a repo with a binding whose prompt is a brief (a
`Work order <id>:` line, a record folder line, or a `Brief: <path>` line) that is bakehouse's own (a role: dispatch,
or an agent a role table lists), one warning line names each unfilled
`{...}`, `[PM: ...]` or `[work order: ...]`, each home path or user name (a line locator.scrub would rewrite), each
versioned plugin path, and a missing must-not line, in the prompt or the brief file it names. It never refuses and
never changes the dispatch; a refused dispatch is refused as before, with no such line. Standard library only;
every test builds a scratch project (test_team_roles' Fixture).
python3 -m unittest runtime/tests/test_brief_check.py
"""

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_team_roles as ttr  # noqa: E402

PLUGIN = "/plugins/cache/mk/bakehouse/0.18.51/bin/bakehouse"
BRIEF_BYTES = 1_000_000  # agent-roles.py BRIEF_BYTES
CLEAN = "Work order W-1: the need.\nWhat must not change: the outputs.\n"


class BriefCheck(ttr.Fixture):
    # a named brief sits in the test's HOME and is named in ~/ form, as real briefs are: on CI the temp folder is
    # under the runner's home folder, and a full path there is a home path the check rightly reports
    def raw(self, prompt, st="role:change:engineer", cwd=None):
        d = {"hook_event_name": "PreToolUse", "tool_name": "Agent", "cwd": str(cwd or self.repo),
             "tool_input": {"subagent_type": st, "description": "x", "prompt": prompt + "\nStop line: 90,000\n"}}
        p = subprocess.run(["python3", str(self.hook)], input=json.dumps(d), capture_output=True, text=True,
                           env=self.env(), timeout=30)
        self.assertEqual(p.stderr, "")
        return json.loads(p.stdout) if p.stdout.strip() else None

    def note(self, prompt, **kw):
        out = self.raw(prompt, **kw)
        hook = out["hookSpecificOutput"]
        self.assertEqual(hook["permissionDecision"], "allow")
        self.assertTrue(hook["updatedInput"]["prompt"].startswith(prompt))  # the hook's own rewrite, as before
        lines = [x for x in out["systemMessage"].splitlines() if "the brief holds" in x]
        self.assertEqual(len(lines), 1, out)
        return lines[0]

    def quiet(self, prompt, **kw):
        self.assertNotIn("the brief holds", json.dumps(self.raw(prompt, **kw)))

    def test_each_kind_is_named_in_one_line_and_the_dispatch_goes_ahead_unchanged(self):
        prompt = ("Work order W-1: fix {id} for [PM: the scratch dir].\nUse [work order: expected].\n"
                  f"Run {self.home}/x and /Users/Bob/y.\nRun {PLUGIN} record.\n")
        msg = self.note(prompt)
        for part in ("unfilled {id} (line 1), [PM: the scratch dir] (line 1), [work order: expected] (line 2)",
                     "a home path or user name on line 3", "a versioned plugin path on line 4",
                     "bakehouse run <script>", "no must-not line", "The dispatch goes ahead unchanged."):
            self.assertIn(part, msg)
        self.assertIn("WARN bakehouse agent-roles: the brief holds", self.log())

    def test_the_brief_file_the_prompt_names_is_read(self):
        (self.home / "brief.md").write_text("Goal: {records}\nTools: " + PLUGIN + "\n")
        msg = self.note("Your brief is the file below.\nBrief: ~/brief.md\n")
        self.assertIn("~/brief.md: unfilled {records} (line 1); a versioned plugin path on line 2", msg)
        self.assertIn("no must-not line", msg)
        self.assertNotIn("the prompt:", msg)

    def test_a_must_not_line_in_the_named_brief_counts(self):
        (self.home / "brief.md").write_text("Must not move: every key.\n")
        self.quiet("Brief: `~/brief.md`\nWork order W-1: x.\n")

    def test_a_clean_brief_adds_nothing(self):
        self.quiet(CLEAN + "Shell ${CLAUDE_PLUGIN_ROOT}, JSON {\"noMoves\": true}, ~/x, mustNotMove.\n")

    def test_an_unreadable_named_brief_is_read_as_empty(self):
        msg = self.note("Brief: ~/no-such-brief.md\n")
        self.assertIn("no must-not line", msg)

    def test_a_named_brief_that_is_not_a_regular_file_is_read_as_empty_without_waiting(self):  # fix round 1, F8
        os.mkfifo(self.home / "brief.fifo")
        msg = self.note("Brief: ~/brief.fifo\n")  # a read of the pipe would wait past raw()'s timeout
        self.assertIn("no must-not line", msg)
        self.assertIn("not a regular file", self.log())

    def test_only_the_first_brief_bytes_of_a_named_brief_are_read(self):
        (self.home / "brief.md").write_text("x" * BRIEF_BYTES + "\nMust not move: every key.\n")
        self.assertIn("no must-not line", self.note("Brief: ~/brief.md\n"))

    def test_quoted_code_and_names_outside_the_templates_are_not_holes(self):  # fix round 2, the blind review's F1
        self.quiet(CLEAN + 'Quoted: `raise SystemExit(f"{path} is not a folder")` and `say(f"committed {n} files")`.\n'
                   "Also {goal} and {\"id\": 1}.\n")
        self.assertIn("unfilled {id} (line 3)", self.note(CLEAN + 'Quoted: `say(f"{n}")`, then fix {id}.\n'))

    def test_a_mustnotmove_line_counts_as_a_must_not_line(self):  # fix round 1, mutant M12
        self.quiet("Work order W-1: the need.\nmustNotMove: every key.\n")

    def test_a_must_not_line_worded_as_a_list_of_what_the_agent_must_not_do_counts(self):  # BK36
        for line in ("No push, merge, agents or AI calls.", "- **No push**, no merge.", "Do not commit.",
                     "Don't amend main.", "Never push.", "Must not: push", "> no agents, no network",
                     # fix round 1, F1: numbered rules, underscore emphasis, emphasis closed before the action, a
                     # curly apostrophe, plural actions, and a verb before agents
                     "1. Do not commit.", "2) Never push to main.", "> - _No merge_", "**Do not** commit.",
                     "No commits.", "No edits to code.", "Don\u2019t amend main.", "Do not start agents."):
            with self.subTest(line=line):
                self.quiet(f"Work order W-1: the need.\n{line}\n")

    def test_each_action_counts_after_no_and_after_do_not(self):  # BK36 fix round 1, F2
        for act in ("push", "merge", "commit", "amend", "install", "network", "edit", "agents", "subagents",
                    "sub-agents", "AI"):
            for line in (f"No {act}.", f"Do not {act}."):
                with self.subTest(line=line):
                    self.quiet(f"Work order W-1: the need.\n{line}\n")

    def test_a_rule_verb_counts_after_do_not_and_never_only(self):  # BK36 fix round 2, the owner's blind review
        for line in ("Do not change the tests.", "Do not modify runtime/locator.py.", "Never delete a ledger line.",
                     "Do not write outside the record folder.", "Don't touch the binding.",
                     "Do not remove the old file."):
            with self.subTest(line=line):
                self.quiet(f"Work order W-1: the need.\n{line}\n")
        for line in ("No change.", "No changes needed.", "No write access is needed.", "Never changed since 0.18.",
                     "Do not touch-type."):
            with self.subTest(line=line):
                self.assertIn("no must-not line", self.note(f"Work order W-1: the need.\n{line}\n"))

    def test_a_line_that_opens_with_no_but_names_no_action_is_not_a_must_not_line(self):  # BK36
        for line in ("No changes needed.", "No prediction in fast mode.", "Do not worry about the docs.",
                     "There is no push step here.",
                     # fix round 1, F2: an action word must end where the word ends
                     "No pushover.", "No editorial changes.", "Never committed.", "No push_count.",
                     # fix round 1, F4: after No, an action must read as a rule, not as the subject of a sentence
                     "No merge conflicts expected.", "No agent reviewed it.", "No push happened yesterday."):
            with self.subTest(line=line):
                self.assertIn("no must-not line", self.note(f"Work order W-1: the need.\n{line}\n"))

    def test_a_record_folder_line_alone_marks_a_brief(self):  # fix round 1, mutant M17
        self.assertIn("unfilled {id}", self.note("Record folder: ~/records/runs/x\nFix {id}.\n", st="role:blast-radius"))

    def test_a_named_brief_that_is_not_utf_8_is_still_read(self):  # fix round 1, mutant M15
        (self.home / "brief.md").write_bytes(b"\xff\xfe Goal: {records}\n")
        self.assertIn("unfilled {records} (line 1)", self.note("Brief: ~/brief.md\n"))

    def test_no_binding_or_no_brief_adds_nothing(self):
        self.quiet("Work order W-1: {id}.\n", cwd=self.other)
        self.quiet("Find {id} in /Users/Bob/x.\n")

    def test_the_users_own_agent_of_a_bakehouse_name_gets_no_line(self):
        (self.home / ".claude" / "agents" / "engineer.md").write_text("---\nname: engineer\n---\n")
        self.quiet("Work order W-1: {id}.\n", st="engineer")

    def test_a_refused_dispatch_is_refused_as_before_with_no_warning(self):
        out = self.raw("Work order W-1: {id}.\nRecord folder: relative/path\n")
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertNotIn("systemMessage", out)
        self.assertNotIn("the brief holds", json.dumps(out))

    def test_a_rewritten_dispatch_keeps_its_rewrite_and_gains_the_line(self):
        out = self.raw("Work order W-1: {id}.\nRecord folder: " + f"{self.records}/runs/2026-01-03-W-1-x/\n", st="role:review:reviewer")
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "allow")
        self.assertIn("unfilled {id} (line 1)", out["systemMessage"])


if __name__ == "__main__":
    unittest.main()
