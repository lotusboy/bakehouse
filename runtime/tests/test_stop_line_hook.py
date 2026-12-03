"""0.18.16, from the first project (STATUS reply to message 10, note c) and the second project (STATUS 9 note 1,
STATUS 10 note 1): an agent cannot see its own token use, so its brief's stop line did not hold (99,935 against
90,000; 220,190 against 200,000; 49,025 against 30,000). The agent's transcript records its usage after every
turn, and the last record's total equals the harness's figure. runtime/stop-line.py, a PreToolUse hook on every
tool, reads that total and the brief's `Stop line: <tokens>` line, and denies each tool call of an agent at or past
its stop line, telling it to put its findings in its final reply.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HOOK = ROOT / "runtime" / "stop-line.py"


def usage(inp, cc=0, cr=0, out=0):
    return {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": "x"}],
                                             "usage": {"input_tokens": inp, "cache_creation_input_tokens": cc,
                                                       "cache_read_input_tokens": cr, "output_tokens": out}}}


class StopLine(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.main = self.tmp / "sess.jsonl"
        self.main.write_text("")
        self.sub = self.tmp / "sess" / "subagents" / "agent-abc123.jsonl"
        self.sub.parent.mkdir(parents=True)

    def transcript(self, brief, *records):
        first = {"type": "user", "message": {"role": "user", "content": brief}}
        with open(self.sub, "w", encoding="utf-8") as f:
            for r in (first,) + records:
                f.write(json.dumps(r) + "\n")

    def run_hook(self, d=None, raw=None):
        if d is None and raw is None:
            d = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": "ls"},
                 "session_id": "sess", "transcript_path": str(self.main), "agent_id": "abc123",
                 "agent_type": "general-purpose", "cwd": str(self.tmp)}
        p = subprocess.run([sys.executable, str(HOOK)], input=raw if raw is not None else json.dumps(d),
                           capture_output=True, text=True, timeout=20)
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout.strip()

    def denied(self, out):
        self.assertTrue(out, "expected a deny, got no output")
        h = json.loads(out)["hookSpecificOutput"]
        self.assertEqual(h["hookEventName"], "PreToolUse")
        self.assertEqual(h["permissionDecision"], "deny")
        return h["permissionDecisionReason"]

    def test_past_the_stop_line_a_tool_call_is_denied_with_the_figures_and_what_to_do(self):
        self.transcript("Do the work.\nStop line: 90,000\n", usage(10, 1000, 50000, 200), usage(10, 2000, 88000, 500))
        reason = self.denied(self.run_hook())
        self.assertIn("90,510", reason)
        self.assertIn("90,000", reason)
        self.assertIn("final reply", reason)

    def test_under_the_stop_line_nothing_is_said(self):
        self.transcript("Stop line: 90000 tokens\n", usage(10, 1000, 50000, 200))
        self.assertEqual(self.run_hook(), "")

    def test_the_last_record_counts_not_the_largest_or_the_sum(self):
        self.transcript("Stop line: 60000\n", usage(0, 0, 59000, 0), usage(0, 0, 30000, 0), usage(0, 0, 30000, 0))
        self.assertEqual(self.run_hook(), "")

    def test_a_stop_line_in_k_is_read_as_thousands(self):
        self.transcript("Brief.\nStop line: 35k\n", usage(0, 0, 35000, 0))
        self.assertIn("35,000", self.denied(self.run_hook()))

    def test_a_brief_with_no_stop_line_is_never_stopped(self):
        self.transcript("Brief with a ceiling of 35k but no stop line.\n", usage(0, 0, 900000, 0))
        self.assertEqual(self.run_hook(), "")

    def test_the_main_session_is_never_stopped(self):
        self.transcript("Stop line: 10\n", usage(0, 0, 900000, 0))
        d = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {}, "session_id": "sess",
             "transcript_path": str(self.main), "cwd": str(self.tmp)}
        self.assertEqual(self.run_hook(d), "")

    def test_agent_transcript_path_is_used_when_the_input_gives_it(self):
        other = self.tmp / "elsewhere.jsonl"
        self.transcript("Stop line: 1000\n", usage(0, 0, 5000, 0))
        self.sub.rename(other)
        d = {"hook_event_name": "PreToolUse", "tool_name": "Read", "tool_input": {}, "session_id": "sess",
             "transcript_path": str(self.main), "agent_id": "abc123", "agent_transcript_path": str(other)}
        self.assertIn("5,000", self.denied(self.run_hook(d)))

    def test_a_brief_given_as_content_blocks_is_read(self):
        first = [{"type": "text", "text": "Brief.\nStop line: 2,000\n"}]
        self.transcript(first, usage(0, 0, 2000, 0))
        self.denied(self.run_hook())

    def test_it_fails_open_on_bad_input_or_a_missing_transcript(self):
        self.assertEqual(self.run_hook(raw="not json"), "")
        self.assertEqual(self.run_hook(), "")  # no transcript written
        self.sub.write_text("{broken\n")
        self.assertEqual(self.run_hook(), "")

    def test_hooks_json_runs_it_before_every_tool(self):
        h = json.loads((ROOT / "hooks" / "hooks.json").read_text())["hooks"]["PreToolUse"]
        found = [e for e in h for c in e["hooks"] if "runtime/stop-line.py" in c["command"]]
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0].get("matcher"), "*")


if __name__ == "__main__":
    unittest.main()
