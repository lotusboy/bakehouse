"""BK98: a continued reviewer is judged by its own round. The stop check reads the round's start from the agent's
transcript (stop-line.py's round_start) and holds the reviewer to the files written since then; whether a record was
written at all is still judged from the agent's own start. And two openers of a fix round get a word. Standard library
only; every test builds scratch folders in a temporary folder."""

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

TESTS = Path(__file__).resolve().parent
RUNTIME = TESTS.parent
sys.path.insert(0, str(TESTS))
import test_bk68_ops_events as ops  # noqa: E402
from test_bk66_pins import ROW, ar  # noqa: E402

STEP = "records/2026-01-03-T7-step1-review"
CHANGED = "{} is an earlier round's file, and this run changed it: no round edits an earlier round's file; put it back"
NOW = time.time()
START = NOW - 9000  # the agent's own start; every time below is in seconds after it


def iso(at):
    return datetime.fromtimestamp(START + at, timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def parent(at, queued=False):
    o = {"timestamp": iso(at), "origin": {"kind": "coordinator"}}
    if queued:
        return {"type": "attachment", "timestamp": iso(at),
                "attachment": {"type": "queued_command", "prompt": "Go on.", "origin": o["origin"]}}
    return dict(o, type="user", isMeta=True, message={"role": "user", "content": "Go on."})


def back(at, ok=True):
    """A hand-back and its tool result: delivered, or blocked by the stop check."""
    use = {"type": "tool_use", "id": f"toolu_{at}", "name": "SubagentHandback", "input": {"message": "done"}}
    text = json.dumps({"success": ok, "message": "x"}, separators=(",", ":"))
    return [{"type": "assistant", "timestamp": iso(at), "message": {"content": [use]}},
            {"type": "user", "timestamp": iso(at + 1), "message": {"content": [
                {"type": "tool_result", "tool_use_id": use["id"], "content": [{"type": "text", "text": text}]}]}},
            {"type": "api-request-blob", "message": {"content": [use]}}]  # the harness's copy, with no timestamp


class RoundStart(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.repo = Path(t.name).resolve() / "proj"
        records = f"{self.repo}.bakehouse-records"
        for k, v in {"tests/test_a.py": "t", ".team/binding.json": {"owned": True, "reviews": "records/"}}.items():
            (self.repo / k).parent.mkdir(parents=True, exist_ok=True)
            (self.repo / k).write_text(v if isinstance(v, str) else json.dumps(v))
        for args in (("init", "-q"), ("commit", "-q", "--allow-empty", "-m", "first"),
                     ("worktree", "add", "-q", "--orphan", "-b", "bakehouse-records", records),
                     ("config", "bakehouse.records", records)):
            subprocess.run(["git", "-C", str(self.repo), *args], check=True, capture_output=True)
        self.write(10, "contract.md")

    def write(self, at, *names, folder=STEP):
        for n in names:
            f = self.repo / folder / n
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(json.dumps([ROW]) if n.endswith(".json") else "F1")
            os.utime(f, (START + at, START + at))

    def stop(self, *records, raw=None, active=False):
        """What the stop check says: the block's reason, the message to the user, or None."""
        t = self.repo / "agent.jsonl"
        first = {"type": "user", "timestamp": iso(0),
                 "message": {"content": f"Review.\nRecord folder: {self.repo}/{STEP}"}}
        t.write_text(raw if raw is not None else "".join(json.dumps(r) + "\n" for r in [first, *records]))
        d = {"hook_event_name": "SubagentStop", "agent_type": "reviewer", "cwd": str(self.repo),
             "agent_transcript_path": str(t), "stop_hook_active": active}
        with mock.patch.object(ar, "run_started", return_value=START), mock.patch.object(ar, "log"), \
                mock.patch.object(ar, "refusal_event"):
            out = ar.subagent_stop(d) or {}
        return out.get("reason") or out.get("systemMessage")

    def rounds(self, n):
        """Rounds 0 to n, each with its two files at 1000 * round + 100; the transcript up to the last hand-back."""
        out = []
        for k in range(n + 1):
            out += [parent(1000 * k)] * bool(k) + back(1000 * k + 200)
            x = f"-fix{k}" if k else ""
            self.write(1000 * k + 100, f"findings{x}.md", f"mutations{x}.json")
        return out

    def test_1_a_continued_reviewer_hands_back_at_the_first_try(self):
        for n in (1, 2, 3):
            with self.subTest(continued=n):
                self.assertIsNone(self.stop(*self.rounds(n)))

    def test_1_an_earlier_round_let_through_with_a_bad_record_is_not_named_again(self):
        t = self.rounds(1)
        (self.repo / STEP / "mutations.json").unlink()
        self.assertIsNone(self.stop(*t))

    def test_2_an_earlier_file_changed_in_this_round_is_sent_back(self):
        t = self.rounds(2)
        for n in ("findings.md", "mutations.json", "findings-fix1.md", "mutations-fix1.json"):
            with self.subTest(changed=n):
                self.rounds(2)
                self.write(2050, n)
                out = self.stop(*t)
                self.assertIn(CHANGED.format(n), out)
                self.assertEqual(out.count("earlier round's file, and"), 1)

    def test_2_it_is_sent_back_when_the_round_wrote_no_file_of_its_own(self):
        t = self.rounds(1) + [parent(2000)] + back(2200)
        self.write(2050, "mutations.json")
        self.assertIn(CHANGED.format("mutations.json"), self.stop(*t))

    def test_3_a_message_in_the_middle_of_a_round_starts_none(self):
        for queued in (False, True):
            with self.subTest(queued=queued):
                t = self.rounds(0) + [parent(1000), parent(1100, queued)] + back(1200)
                self.write(1050, "findings-fix1.md")
                self.write(1150, "mutations-fix1.json")
                self.assertIsNone(self.stop(*t))
                self.write(1050, "findings.md")  # changed before the message
                self.assertIn(CHANGED.format("findings.md"), self.stop(*t))

    def test_3_a_message_queued_during_the_hand_back_starts_the_round_at_the_hand_back(self):
        """Its record carries the time it was queued, here before the earlier round's files were written."""
        t = self.rounds(0) + [parent(50, queued=True)] + back(1200)
        self.write(1100, "findings-fix1.md", "mutations-fix1.json")
        self.assertIsNone(self.stop(*t))

    def test_3_a_record_finished_after_a_hand_back_is_whole(self):
        self.write(100, "mutations.json")
        self.write(1100, "findings.md")
        self.assertIsNone(self.stop(*back(200), parent(1000), *back(1200)))

    def test_4_the_second_hand_back_is_in_the_same_round(self):
        for between in ([], [parent(1250)]):  # a message after the send-back is in the middle of the round too
            with self.subTest(message=bool(between)):
                t = self.rounds(0) + [parent(1000)] + back(1200, ok=False) + between + back(1300)
                self.write(1100, "findings-fix1.md", "mutations-fix1.json", "findings.md")
                self.assertIn(CHANGED.format("findings.md"), self.stop(*t, active=True))

    def test_5_never_continued_or_unreadable_gives_todays_reading(self):
        """Pins what stays: every file since the agent's own start is this run's."""
        self.rounds(1)
        for name, kw in {"never continued": {}, "not json": {"raw": "{"}, "empty": {"raw": ""}}.items():
            with self.subTest(name):
                self.assertIn(CHANGED.format("findings.md"), self.stop(**kw))
        self.assertIsNone(ar.round_started({}))
        self.assertIsNone(ar.round_started({"agent_transcript_path": str(self.repo / "none.jsonl")}))

    def test_6_a_reviewer_continued_on_another_work_order_gets_no_stop(self):
        """Pins what stays: the first folder's record, from the agent's own start, is the record it owes."""
        t = self.rounds(0) + [parent(1000)] + back(1200)
        self.write(1100, "contract.md", "findings.md", "mutations.json", folder="records/2026-01-04-T8-step1-review")
        self.assertIsNone(self.stop(*t))


class TwoOpeners(ops.Project):
    def test_the_two_words_are_recorded_after_the_four(self):
        for n, word in enumerate(("suite-at-merge", "pm-before-review"), 1):
            p = self.ask("--task", f"T{n}", "--fix-round", "1", *ops.UPSTREAM, *ops.CHANGE, "--opener", word)
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertEqual([e for e in self.events() if e["kind"] == "fix-round"][-1]["opener"], word)
        words = "review | owner-blind-review | andon | recheck-of-round | suite-at-merge | pm-before-review"
        p = self.ask("--task", "T3", "--fix-round", "1", *ops.UPSTREAM, *ops.CHANGE, "--opener", "other")
        self.assertIn(f"--opener must be one of {words}", p.stderr)

    def test_each_list_of_the_openers_has_the_six(self):
        root = RUNTIME.parent
        for path, sep, tick in (("runtime/decision.sh", "|", ""), ("commands/change.md", "|", ""),
                                ("docs/PROJECT-TEAM.md", ", ", ""), ("docs/PROJECT-TEAM.md", ", ", "`")):
            words = ("review", "owner-blind-review", "andon", "recheck-of-round", "suite-at-merge", "pm-before-review")
            text = "".join((root / path).read_text(encoding="utf-8").replace("\n#       ", "").split("\n  "))
            self.assertIn(sep.join(tick + w + tick for w in words), text, path)


if __name__ == "__main__":
    unittest.main()
