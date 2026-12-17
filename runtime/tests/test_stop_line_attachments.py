"""BK42: a dispatch's transcript can open with records of type "attachment" (the harness's queued_command lines,
the coordinator's queued messages) before the dispatch prompt, which then sits on a later line. stop-line.py read
the prompt from line 1 only, so a KeyError failed open and the stop line was never enforced (2 of 5 dispatches on
15-16 Dec). The prompt is the first record of type "user" whose message has content; records of any other type
before it are skipped. agent-roles.py first_prompt reads it through the same reader. A transcript with no such
record, or one that cannot be read, still lets every call through. The transcripts here are built by hand from the
shape of the failing one; no real transcript is read. Standard library only."""

import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

RUNTIME = Path(__file__).resolve().parents[1]
HOOK = RUNTIME / "stop-line.py"
PROMPT = "Do the work.\nStop line: 60,000\n"


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, RUNTIME / file)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def attachment(n, text="Also check the README."):
    """A queued_command attachment record, the shape that opened the failing transcripts (no "message" key)."""
    return {"type": "attachment", "attachment": {"type": "queued_command", "prompt": text, "commandMode": "prompt"},
            "uuid": f"a{n}", "timestamp": "2026-12-15T10:00:0{n}Z", "isSidechain": True}


def prompt(text=PROMPT):
    return {"type": "user", "message": {"role": "user", "content": text}, "uuid": "p1", "isSidechain": True}


def usage(n):
    return {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": "x"}],
                                             "usage": {"input_tokens": n, "cache_creation_input_tokens": 0,
                                                       "cache_read_input_tokens": 0, "output_tokens": 0}}}


def parent(text):
    return {"type": "user", "message": {"role": "user", "content": text}, "origin": {"kind": "coordinator"}}


def queued(text, kind="coordinator"):
    """A queued_command attachment with an origin (review F3): the shape a parent's later message can come in."""
    a = {"type": "queued_command", "prompt": text, "commandMode": "prompt"}
    if kind is not None:
        a["origin"] = {"kind": kind}
    return {"type": "attachment", "attachment": a, "isSidechain": True}


ATTACHED = [attachment(n) for n in range(5)]


class Attachments(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.sl = load("stop_line_bk42", "stop-line.py")

    def write(self, records, name="agent.jsonl"):
        t = self.tmp / name
        t.write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")
        return t

    def lines(self, records):
        return self.write(records).read_bytes().splitlines()

    def hook(self, transcript, agent, tool="Bash"):
        d = {"hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": {"command": "ls"},
             "session_id": "sess", "transcript_path": str(self.tmp / "sess.jsonl"), "agent_id": agent,
             "agent_transcript_path": str(transcript), "cwd": str(self.tmp)}
        env = dict(os.environ, BAKEHOUSE_MACHINE_DIR=str(self.tmp / "machine"))
        p = subprocess.run([sys.executable, str(HOOK)], input=json.dumps(d), capture_output=True, text=True,
                           timeout=20, env=env)
        self.assertEqual((p.returncode, p.stderr), (0, ""))
        return p.stdout.strip()

    # expected (1)
    def test_the_prompt_is_the_first_user_record_after_the_attachments(self):
        self.assertEqual(self.sl.brief(self.lines(ATTACHED + [prompt(), usage(10)])), PROMPT)

    def test_records_of_any_other_type_before_the_prompt_are_skipped(self):
        other = [{"type": "system", "content": "x"}, {"type": "assistant", "message": {"role": "assistant"}},
                 {"type": "attachment", "attachment": {"type": "queued_command", "prompt": "Stop line: 5,000"}}]
        lines = self.lines(other + [prompt()])
        self.assertEqual(self.sl.brief(lines), PROMPT)
        self.assertEqual(self.sl.line(lines), 60_000)

    def test_records_of_another_type_with_message_content_before_the_prompt_are_skipped(self):
        # review F1: the type rule, not a missing "message" key, skips them (mutant M1 drops the type test)
        other = [{"type": "assistant", "message": {"role": "assistant", "content": "Stop line: 5,000"}},
                 {"type": "system", "message": {"role": "system", "content": "Stop line: 7,000"}}]
        lines = self.lines(other + [prompt(), usage(10)])
        self.assertEqual((self.sl.brief(lines), self.sl.line(lines)), (PROMPT, 60_000))
        roles = load("agent_roles_bk42", "agent-roles.py")
        self.assertEqual(roles.first_prompt(str(self.write(other + [prompt()], "other.jsonl"))), PROMPT)

    def test_a_user_record_without_content_is_not_the_prompt(self):
        empty = {"type": "user", "message": {"role": "user", "content": ""}}
        self.assertEqual(self.sl.brief(self.lines([empty] + ATTACHED + [prompt()])), PROMPT)

    # BK52: a meta record or a tool result before the prompt is never read as the prompt
    META = {"type": "user", "isMeta": True, "message": {"role": "user", "content": "Stop line: 5,000"}}
    RESULT = {"type": "user", "toolUseResult": {"stdout": "x"},
              "message": {"role": "user", "content": "Stop line: 7,000"}}

    def test_a_user_record_with_is_meta_true_is_not_the_prompt(self):
        self.assertIsNone(self.sl.prompt_at(self.lines([self.META])))

    def test_a_user_record_with_a_tool_use_result_is_not_the_prompt(self):
        self.assertIsNone(self.sl.prompt_at(self.lines([dict(self.RESULT, isMeta=False)])))

    def test_the_prompt_after_meta_and_tool_result_records_is_read(self):
        lines = self.lines([self.META, self.RESULT] + ATTACHED + [prompt(), usage(10)])
        self.assertEqual((self.sl.prompt_at(lines), self.sl.brief(lines), self.sl.line(lines)), (7, PROMPT, 60_000))

    def test_a_prompt_on_line_1_reads_as_today(self):
        lines = self.lines([prompt(), usage(10)] + ATTACHED)
        self.assertEqual((self.sl.brief(lines), self.sl.line(lines)), (PROMPT, 60_000))

    def test_list_content_reads_as_today(self):
        blocks = prompt([{"type": "text", "text": "Do it."}, {"type": "text", "text": "Stop line: 2,000"}])
        lines = self.lines(ATTACHED + [blocks])
        self.assertEqual((self.sl.brief(lines), self.sl.line(lines)), ("Do it.\nStop line: 2,000", 2_000))

    # expected (2)
    def test_at_and_past_the_line_the_call_is_denied_as_with_the_prompt_on_line_1(self):
        for used in (60_000, 75_000):
            with self.subTest(used=used):
                late = self.hook(self.write(ATTACHED + [prompt(), usage(used)], "late.jsonl"), f"late{used}")
                first = self.hook(self.write([prompt(), usage(used)], "first.jsonl"), f"first{used}")
                self.assertEqual(json.loads(late)["hookSpecificOutput"]["permissionDecision"], "deny")
                self.assertEqual(late, first)

    def test_at_80_percent_the_notice_comes_as_with_the_prompt_on_line_1(self):
        late = self.hook(self.write(ATTACHED + [prompt(), usage(48_000)], "late.jsonl"), "late")
        first = self.hook(self.write([prompt(), usage(48_000)], "first.jsonl"), "first")
        self.assertIn("additionalContext", json.loads(late)["hookSpecificOutput"])
        self.assertEqual(late, first)

    def test_below_the_line_and_the_report_tools_pass(self):
        t = self.write(ATTACHED + [prompt(), usage(10_000)])
        self.assertEqual(self.hook(t, "below"), "")
        t = self.write(ATTACHED + [prompt(), usage(70_000)])
        self.assertEqual(self.hook(t, "report", tool="SubagentHandback"), "")
        self.assertEqual(self.hook(t, "send", tool="SendMessage"), "")

    def test_a_parent_message_still_overrides_the_dispatch_line(self):
        t = self.write(ATTACHED + [prompt(), parent("Stop line: 100,000"), usage(70_000)])
        self.assertEqual(self.sl.line(t.read_bytes().splitlines()), 100_000)
        self.assertEqual(self.hook(t, "raised"), "")

    # review F3: a parent's later message can come as a queued_command attachment with origin kind coordinator
    def test_a_later_coordinator_attachment_with_a_stop_line_is_applied(self):
        t = self.write(ATTACHED + [prompt(), queued("Stop line: 100,000"), usage(70_000)])
        lines = t.read_bytes().splitlines()
        self.assertEqual((self.sl.line(lines), list(self.sl.parent_texts(lines))), (100_000, ["Stop line: 100,000"]))
        self.assertEqual(self.hook(t, "queued"), "")

    def test_a_later_attachment_of_another_origin_kind_is_not_applied(self):
        for kind in ("task-notification", "unclassified", None):
            with self.subTest(kind=kind):
                t = self.write(ATTACHED + [prompt(), queued("Stop line: 100,000", kind), usage(70_000)], "o.jsonl")
                lines = t.read_bytes().splitlines()
                self.assertEqual((self.sl.line(lines), list(self.sl.parent_texts(lines))), (60_000, []))
                self.assertEqual(json.loads(self.hook(t, f"other{kind}"))["hookSpecificOutput"]["permissionDecision"],
                                 "deny")

    def test_both_shapes_are_read_in_transcript_order(self):
        for first, then, want in ((parent("Stop line: 100,000"), queued("Stop line: 80,000"), 80_000),
                                  (queued("Stop line: 100,000"), parent("Stop line: 80,000"), 80_000),
                                  (queued("Stop line: 80,000"), parent("Stop line: 100,000"), 100_000)):
            with self.subTest(want=want, first=first["type"]):
                self.assertEqual(self.sl.line(self.lines([prompt(), first, usage(10), then])), want)

    def test_a_coordinator_attachment_before_the_prompt_is_still_skipped(self):
        lines = self.lines([queued("Stop line: 5,000")] + ATTACHED + [prompt(), usage(10)])
        self.assertEqual((self.sl.line(lines), list(self.sl.parent_texts(lines))), (60_000, []))

    def test_a_later_attachment_naming_a_stop_line_under_an_unknown_kind_is_named(self):
        t = self.write([prompt(), queued("Stop line: 100,000", "renamed"), usage(70_000)])
        self.assertEqual(self.sl.unknown_origin(t.read_bytes().splitlines()), "renamed")
        reason = json.loads(self.hook(t, "renamed"))["hookSpecificOutput"]["permissionDecisionReason"]
        self.assertIn("origin kind 'renamed'", reason)
        known = self.write([prompt(), queued("Stop line: 100,000", "task-notification"), usage(70_000)], "k.jsonl")
        self.assertIsNone(self.sl.unknown_origin(known.read_bytes().splitlines()))

    # expected (3)
    def test_agent_roles_first_prompt_reads_the_same_prompt(self):
        roles = load("agent_roles_bk42", "agent-roles.py")
        self.assertEqual(roles.first_prompt(str(self.write(ATTACHED + [prompt(), usage(10)]))), PROMPT)
        self.assertEqual(roles.first_prompt(str(self.write([prompt(), usage(10)], "first.jsonl"))), PROMPT)
        blocks = prompt([{"type": "text", "text": "Do it."}, {"type": "text", "text": "Now."}])
        self.assertEqual(roles.first_prompt(str(self.write(ATTACHED + [blocks], "list.jsonl"))), "Do it. Now.")

    # expected (4)
    def test_no_prompt_record_or_an_unreadable_transcript_lets_the_call_through(self):
        t = self.write(ATTACHED + [usage(70_000)])  # no record of type "user": no prompt, no stop line
        self.assertEqual(self.hook(t, "none"), "")
        self.assertEqual(self.hook(self.tmp / "missing.jsonl", "missing"), "")
        bad = self.tmp / "bad.jsonl"
        bad.write_bytes(b"\xff\xfe not json\n" + json.dumps(usage(70_000)).encode() + b"\n")
        self.assertEqual(self.hook(bad, "bad"), "")
        roles = load("agent_roles_bk42", "agent-roles.py")
        self.assertEqual(roles.first_prompt(str(self.write(ATTACHED, "only.jsonl"))), "")
        self.assertEqual(roles.first_prompt(str(self.tmp / "missing.jsonl")), "")
        self.assertEqual(roles.first_prompt(None), "")


if __name__ == "__main__":
    unittest.main()
