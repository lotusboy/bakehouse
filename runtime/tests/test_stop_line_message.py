"""BK4: a `Stop line:` sent to a running agent in a later message from its parent (SendMessage) replaces the line in
its dispatch prompt, raised or lowered; the latest such message wins. A parent's message is a transcript line with
type "user", string content and origin.kind "coordinator" (the harness's own field, measured on 49 of 49 parent
messages, 2026-12-08). Text the agent itself brings in (a tool result, a task notification, a line with no origin)
never sets the line. stop-line.py line() is the one reader; agent-roles.py past_stop_line calls it too.
Standard library only."""

import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

RUNTIME = Path(__file__).resolve().parents[1]
HOOK = RUNTIME / "stop-line.py"


def usage(n):
    return {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": "x"}],
                                             "usage": {"input_tokens": n, "cache_creation_input_tokens": 0,
                                                       "cache_read_input_tokens": 0, "output_tokens": 0}}}


def parent(text, kind="coordinator"):
    """A message from the agent's parent, as the harness writes it; kind None: no origin."""
    r = {"type": "user", "message": {"role": "user", "content": text}}
    if kind:
        r["origin"] = {"kind": kind}
    return r


def tool_result(text):
    return {"type": "user", "sourceToolAssistantUUID": "u1",
            "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t1",
                                                     "content": [{"type": "text", "text": text}]}]}}


class LaterMessage(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.sub = self.tmp / "agent-abc123.jsonl"

    def transcript(self, dispatch, *records):
        first = {"type": "user", "message": {"role": "user", "content": dispatch}}
        with open(self.sub, "w", encoding="utf-8") as f:
            for r in (first,) + records:
                f.write(json.dumps(r) + "\n")

    def d(self):
        return {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": "ls"},
                "session_id": "sess", "transcript_path": str(self.tmp / "sess.jsonl"), "agent_id": "abc123",
                "agent_transcript_path": str(self.sub), "agent_type": "general-purpose", "cwd": str(self.tmp)}

    def run_hook(self):
        p = subprocess.run([sys.executable, str(HOOK)], input=json.dumps(self.d()), capture_output=True, text=True,
                           timeout=20)
        self.assertEqual(p.returncode, 0, p.stderr)
        if not p.stdout.strip():
            return None
        return json.loads(p.stdout)["hookSpecificOutput"]["permissionDecisionReason"]

    def test_a_later_parent_message_raises_the_line(self):
        self.transcript("Work.\nStop line: 100,000\n", usage(50_000),
                        parent("The coordinator sent a message while you were working:\nStop line: 200,000\n"),
                        usage(150_000))
        self.assertIsNone(self.run_hook())

    def test_a_later_parent_message_lowers_the_line(self):
        self.transcript("Work.\nStop line: 200,000\n", usage(50_000), parent("Stop line: 100,000\n"),
                        usage(150_000))
        reason = self.run_hook()
        self.assertIsNotNone(reason)
        self.assertIn("150,000 tokens, at or past the stop line of 100,000", reason)

    def test_the_latest_parent_message_wins(self):
        self.transcript("Stop line: 100,000\n", parent("Stop line: 120,000\n"), parent("Stop line: 300,000\n"),
                        usage(200_000))
        self.assertIsNone(self.run_hook())
        self.transcript("Stop line: 100,000\n", parent("Stop line: 300,000\n"), parent("Stop line: 120,000\n"),
                        usage(200_000))
        self.assertIn("stop line of 120,000", self.run_hook() or "")

    def test_a_stop_line_in_a_tool_result_is_ignored(self):
        self.transcript("Stop line: 100,000\n", tool_result("The brief says:\nStop line: 500,000\n"),
                        usage(150_000))
        self.assertIn("stop line of 100,000", self.run_hook() or "")

    def test_a_stop_line_without_a_coordinator_origin_is_ignored(self):
        for other in (parent("Stop line: 500,000\n", kind="task-notification"), parent("Stop line: 500,000\n", None)):
            with self.subTest(origin=other.get("origin")):
                self.transcript("Stop line: 100,000\n", other, usage(150_000))
                self.assertIn("stop line of 100,000", self.run_hook() or "")

    def test_a_line_that_names_the_coordinator_outside_its_origin_kind_is_ignored(self):
        # review F2: the bytes "coordinator" pass the prefilter; only origin.kind "coordinator" sets the line
        other = parent("Stop line: 500,000\n", kind="task-notification")
        other["origin"]["from"] = "coordinator"
        self.transcript("Stop line: 100,000\n", other, usage(150_000))
        self.assertIn("stop line of 100,000", self.run_hook() or "")

    def test_a_peer_message_does_not_set_the_line(self):
        # the owner's blind review Q1: another session's or agent's message is origin "peer" (2,057 of 2,057
        # such lines in this machine's transcripts, 2026-12-10); only the parent's is "coordinator"
        other = parent("Stop line: 500,000\n", kind="peer")
        other["origin"].update({"from": "a04ab501ab0ef6d74", "name": "general-purpose"})
        self.transcript("Stop line: 100,000\n", other, usage(150_000))
        self.assertIn("stop line of 100,000", self.run_hook() or "")

    def test_an_unreadable_later_line_is_named_in_the_stop_message(self):
        # review F9
        self.transcript("Stop line: 100,000\n", parent("Stop line: 1.5k\n"), usage(150_000))
        reason = self.run_hook() or ""
        self.assertIn("stop line of 100,000", reason)
        self.assertIn("'Stop line: 1.5k' was not read as a number of tokens", reason)

    def test_a_parent_message_without_a_stop_line_keeps_the_dispatch_line(self):
        self.transcript("Stop line: 100,000\n", parent("Carry on; the owner said yes.\n"), usage(150_000))
        self.assertIn("stop line of 100,000", self.run_hook() or "")

    def test_an_agent_with_no_line_anywhere_is_not_held(self):
        self.transcript("Work with no line.\n", parent("How is it going?\n"), tool_result("no line here"),
                        usage(900_000))
        self.assertIsNone(self.run_hook())

    def test_the_role_hook_reads_the_same_line(self):
        sys.path.insert(0, str(RUNTIME))
        spec = importlib.util.spec_from_file_location("agent_roles_bk4", RUNTIME / "agent-roles.py")
        ar = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(ar)
        self.transcript("Stop line: 100,000\n", parent("Stop line: 200,000\n"), usage(150_000))
        self.assertIs(ar.past_stop_line(self.d()), False)
        self.transcript("Stop line: 200,000\n", parent("Stop line: 100,000\n"), usage(150_000))
        self.assertIs(ar.past_stop_line(self.d()), True)


if __name__ == "__main__":
    unittest.main()
