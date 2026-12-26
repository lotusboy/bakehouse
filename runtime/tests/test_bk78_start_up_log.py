"""BK78 (a): the role hook's log holds an `ERROR start-up` line only for a real failure. At a SubagentStop whose
transcript file is not on disk the hook keeps nothing and writes no error line; when the stop's agent type is one a
role table names, it writes one plain line, `start-up: no transcript for <agent type> at <path>`, and for any other
agent type it writes nothing. Any other failure still writes `ERROR start-up:`, with the agent type and the transcript
path. A stop whose transcript is on disk keeps the file it kept before, and what the hook returns does not move.
Standard library only; every test builds a scratch project (test_team_roles.Fixture)."""

import json
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_start_up as tsu  # noqa: E402
import test_team_roles as ttr  # noqa: E402

ENGINEER = "bakehouse:engineer"  # the shipped table's provider of the role `engineer`, which owes no run record
REVIEWER = "bakehouse:reviewer"  # the shipped table's provider of the role `reviewer`, which owes one


class StartUpLog(ttr.Fixture):
    def stop_of(self, agent, kind, path="", **extra):
        """The hook's stdout at the stop of `agent` (its agent type `kind`); path: its agent_transcript_path, or none
        in the input when it is None."""
        d = {"hook_event_name": "SubagentStop", "agent_id": agent, "agent_type": kind,
             "transcript_path": str(self.repo.parent / "s.jsonl"), "session_id": "s1", "cwd": str(self.repo),
             "stop_hook_active": False}
        if path is not None:
            d["agent_transcript_path"] = str(path)
        d.update(extra)
        p = subprocess.run(["python3", str(self.hook)], input=json.dumps(d), capture_output=True, text=True,
                           env=self.env())
        self.assertEqual((p.returncode, p.stderr), (0, ""))
        return p.stdout

    def gone(self, agent):
        return self.repo.parent / "gone" / f"agent-{agent}.jsonl"

    def lines(self):
        """The log's lines that name the start-up, each without its time stamp."""
        f = self.machine / "logs" / "agent-roles.log"
        return [x[20:] for x in f.read_text().splitlines() if "start-up" in x] if f.is_file() else []

    def kept(self, agent):
        return self.machine / "start-up" / f"{agent}.json"

    def test_a_team_agents_stop_with_no_transcript_on_disk_writes_one_plain_line_and_no_error(self):
        self.assertEqual(self.stop_of("a1", ENGINEER, self.gone("a1")), "")
        self.assertEqual(self.lines(), [f"start-up: no transcript for {ENGINEER} at {self.gone('a1')}"])
        self.assertFalse(self.kept("a1").exists())

    def test_a_bare_plugin_agent_name_is_a_team_agents_too(self):
        # the hook's own reading of a role's agent (team_roles.role_of): `engineer` is the plugin's agent here
        self.stop_of("a1", "engineer", self.gone("a1"))
        self.assertEqual(self.lines(), [f"start-up: no transcript for engineer at {self.gone('a1')}"])

    def test_any_other_agents_stop_with_no_transcript_on_disk_writes_nothing(self):
        for agent, kind in (("b1", "general-purpose"), ("b2", "compact"), ("b3", ""), ("b4", None)):
            with self.subTest(kind=kind):
                self.assertEqual(self.stop_of(agent, kind, self.gone(agent)), "")
                self.assertEqual(self.lines(), [])
                self.assertFalse(self.kept(agent).exists())

    def test_the_path_is_the_one_the_stop_line_hook_names_when_the_input_has_no_agent_path(self):
        self.stop_of("c1", ENGINEER, None)
        self.stop_of("c2", "general-purpose", None)
        path = self.repo.parent / "s" / "subagents" / "agent-c1.jsonl"
        self.assertEqual(self.lines(), [f"start-up: no transcript for {ENGINEER} at {path}"])

    def test_a_folder_with_no_team_gets_no_line(self):
        self.assertEqual(self.stop_of("d1", ENGINEER, self.gone("d1"), cwd=str(self.other)), "")
        self.assertEqual(self.lines(), [])

    def test_a_reviewer_with_no_transcript_on_disk_is_still_sent_back_and_seen_in_the_log(self):
        out = json.loads(self.stop_of("e1", REVIEWER, self.gone("e1")))
        self.assertEqual(out["decision"], "block")
        self.assertIn("role 'reviewer' requires a run record", out["reason"])
        self.assertEqual(self.lines(), [f"start-up: no transcript for {REVIEWER} at {self.gone('e1')}"])

    def test_any_other_failure_still_writes_the_error_line_with_the_agent_type_and_the_path(self):
        folder = self.repo.parent / "a-folder"
        folder.mkdir()
        for agent, kind in (("f1", ENGINEER), ("f2", "general-purpose")):
            with self.subTest(kind=kind):
                self.assertEqual(self.stop_of(agent, kind, folder), "")
                self.assertEqual(self.lines()[-1], "ERROR start-up: IsADirectoryError(21, 'Is a directory') for "
                                                   f"{kind} at {folder}")
        self.assertEqual(len(self.lines()), 2)

    def test_a_start_up_that_cannot_be_kept_is_an_error_line_not_a_plain_one(self):
        # the transcript is on disk; the machine folder's start-up is a file, so the keep itself fails
        self.machine.mkdir(exist_ok=True)
        (self.machine / "start-up").write_text("")
        t = self.repo.parent / "agent-g1.jsonl"
        t.write_text(json.dumps(tsu.usage(37_512)) + "\n")
        self.assertEqual(self.stop_of("g1", "general-purpose", t), "")
        (line,) = self.lines()
        self.assertTrue(line.startswith("ERROR start-up: "), line)
        self.assertTrue(line.endswith(f" for general-purpose at {t}"), line)

    def test_an_input_that_names_no_transcript_is_an_error_line_that_says_no_path(self):
        d = {"hook_event_name": "SubagentStop", "agent_id": "h1", "agent_type": ENGINEER, "cwd": str(self.repo)}
        p = subprocess.run(["python3", str(self.hook)], input=json.dumps(d), capture_output=True, text=True,
                           env=self.env())
        self.assertEqual((p.returncode, p.stdout, p.stderr), (0, "", ""))
        self.assertEqual(self.lines(), [f"ERROR start-up: KeyError('transcript_path') for {ENGINEER} at None"])

    def test_a_stop_whose_transcript_is_on_disk_keeps_the_same_file_and_writes_no_line(self):
        for agent, kind in (("i1", "general-purpose"), ("i2", ENGINEER)):
            with self.subTest(kind=kind):
                t = self.repo.parent / f"agent-{agent}.jsonl"
                first = {"type": "user", "message": {"role": "user", "content": "Do the work.\n"}}
                t.write_text("".join(json.dumps(r) + "\n" for r in (
                    first, tsu.usage(3, cc=36_000, cr=1_000, out=509), tsu.usage(90_000))))
                self.assertEqual(self.stop_of(agent, kind, t), "")
                self.assertEqual(self.kept(agent).read_text(),
                                 json.dumps({"agent": agent, "agentType": kind, "startUp": 37_512}) + "\n")
        self.assertEqual(self.lines(), [])

    def test_a_transcript_on_disk_with_no_usage_record_keeps_nothing_and_writes_no_line(self):
        t = self.repo.parent / "agent-j1.jsonl"
        t.write_text(json.dumps({"type": "user", "message": {"role": "user", "content": "no usage"}}) + "\n")
        self.assertEqual(self.stop_of("j1", ENGINEER, t), "")
        self.assertFalse(self.kept("j1").exists())
        self.assertEqual(self.lines(), [])

    def test_an_agent_that_only_the_personal_table_names_writes_the_plain_line(self):
        # the first review's F4 (A6): the role tables are the personal one and the shipped one
        self.personal({"engineer": {"providers": ["my-builder"]}})
        self.assertEqual(self.stop_of("k1", "my-builder", self.gone("k1")), "")
        self.assertEqual(self.lines(), [f"start-up: no transcript for my-builder at {self.gone('k1')}"])

    def test_a_bare_name_that_is_also_the_users_own_agent_writes_no_line(self):
        # F4 (A7): `architect` is the user's own agent here as well as the plugin's, so the bare name is the user's
        self.assertEqual(self.stop_of("l1", "architect", self.gone("l1")), "")
        self.assertEqual(self.lines(), [])
        self.stop_of("l2", "bakehouse:architect", self.gone("l2"))
        self.assertEqual(self.lines(), [f"start-up: no transcript for bakehouse:architect at {self.gone('l2')}"])

    def test_the_error_line_names_the_path_the_stop_line_hook_names_when_the_input_has_no_agent_path(self):
        # F4 (A13): no agent path in the input; the session's subagents folder holds a folder where the file would be
        path = self.repo.parent / "s" / "subagents" / "agent-m1.jsonl"
        path.mkdir(parents=True)
        self.assertEqual(self.stop_of("m1", ENGINEER, None), "")
        self.assertEqual(self.lines(), ["ERROR start-up: IsADirectoryError(21, 'Is a directory') for "
                                        f"{ENGINEER} at {path}"])


if __name__ == "__main__":
    unittest.main()
