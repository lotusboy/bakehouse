"""Tests for BK81: what a PM session itself has used, beside its agents (runtime/bakehouse_usage.py). `calls()` is the
one reader of a session record's usage lines, `agents()` reads the records of a session's agents with it, and `fold()`
gives the figures of one day in UTC. Every record here is made up, in a temporary folder; no test reads `~/.claude`."""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))
sys.path.insert(0, str(TESTS.parent))
import bakehouse_usage as bu  # noqa: E402

DAY = "2026-03-09"


def line(id_, tokens=(1, 10, 100, 5), hour=None, model="loaf-1", at="08:00:00", day=DAY, **more):
    """One line of a session record: a model call with (input, cache read, cache write, output) tokens. `hour` is the
    1-hour part of the cache write; with None the line has no `cache_creation`."""
    usage = dict(zip(("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens", "output_tokens"),
                     tokens))
    if hour is not None:
        usage["cache_creation"] = {"ephemeral_1h_input_tokens": hour, "ephemeral_5m_input_tokens": tokens[2] - hour}
    return json.dumps({"type": "assistant", "timestamp": f"{day}T{at}.000Z",
                       "message": {"id": id_, "model": model, "usage": usage}, **more})


class Folder(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.t = Path(t.name)
        self.record = self.t / "s1.jsonl"

    def put(self, *lines, agent=None):
        """Write the session record, or with `agent` that agent's record."""
        path = self.t / "s1" / "subagents" / f"{agent}.jsonl" if agent else self.record
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(x + "\n" for x in lines), encoding="utf-8")
        return path


class Reader(Folder):
    """Expected (1) and (2)."""

    def test_one_message_id_is_one_call_and_its_last_usage_counts(self):
        got = bu.calls(self.put(line("a", (1, 10, 100, 1)), line("b"), line("a", (1, 10, 100, 7), at="08:00:02")))
        self.assertEqual((sorted(got["calls"]), got["skipped"], got["problem"]), (["a", "b"], 0, None))
        self.assertEqual(got["calls"]["a"], {"model": "loaf-1", "at": f"{DAY}T08:00:02.000Z", "input": 1, "read": 10,
                                             "write": 100, "hour": 0, "output": 7})

    def test_another_type_no_usage_and_the_synthetic_model_are_no_call(self):
        got = bu.calls(self.put(line("a", type="user"), line("b", model="<synthetic>"),
                                json.dumps({"type": "assistant", "message": {"id": "c", "model": "loaf-1"}}),
                                json.dumps({"type": "assistant", "message": {"id": "d", "usage": None}})))
        self.assertEqual(got, {"calls": {}, "skipped": 0, "problem": None})

    def test_a_line_that_is_not_json_is_skipped_and_counted(self):
        got = bu.calls(self.put('{"usage" cut', line("a"), "[" * 100000 + '"usage"'))
        self.assertEqual((sorted(got["calls"]), got["skipped"]), (["a"], 2))

    def test_a_usage_that_does_not_read_is_skipped_and_counted_never_a_0(self):
        r = json.loads(line("b"))
        del r["message"]["usage"]["cache_read_input_tokens"]
        got = bu.calls(self.put(line("a"), json.dumps(r), line(None), line("c", ("1", 1, 1, 1))))
        self.assertEqual((sorted(got["calls"]), got["skipped"]), (["a"], 3))

    def test_a_path_that_is_not_a_regular_file_gives_no_calls_and_one_problem_sentence(self):
        os.mkfifo(self.t / "fifo")
        for path in (self.t, self.t / "absent.jsonl", self.t / "fifo"):
            self.assertEqual(bu.calls(path), {"calls": {}, "skipped": 0, "problem": f"{path} is not a regular file"})

    def test_a_record_that_cannot_be_read_gives_no_calls_and_one_problem_sentence(self):
        with mock.patch("builtins.open", side_effect=PermissionError):
            got = bu.calls(self.put(line("a")))
        self.assertEqual(got["calls"], {})
        self.assertEqual(got["problem"], f"{self.record} cannot be read (PermissionError)")

    def test_it_parses_only_a_line_that_holds_the_characters_usage(self):
        path = self.put('{"type": "user"}', "not json", line("a"))
        with mock.patch.object(bu.json, "loads", side_effect=json.loads) as loads:
            self.assertEqual(bu.calls(path)["skipped"], 0)
        self.assertEqual(loads.call_count, 1)

    def test_the_agents_are_the_records_in_the_subagents_folder_each_read_by_the_same_function(self):
        self.put(line("a"))
        one, two = self.put(line("b"), agent="agent-1"), self.put("{\"usage\"", line("c"), agent="agent-2")
        (self.t / "s1" / "subagents" / "agent-1.meta.json").write_text(line("d"), encoding="utf-8")
        self.assertEqual(bu.agents(self.record), [bu.calls(one), bu.calls(two)])


class Fold(Folder):
    """Expected (3) and (4)."""

    def test_a_call_belongs_to_the_day_its_timestamp_starts_with(self):
        got = bu.calls(self.put(line("a", day="2026-03-08", at="23:59:59"), line("b", at="00:00:00"),
                                line("c", day="2026-03-10", at="00:00:00")))
        self.assertEqual(bu.fold(got["calls"], DAY)["first"], f"{DAY}T00:00:00.000Z")
        self.assertEqual(bu.fold(got["calls"], DAY)["models"]["loaf-1"]["calls"], 1)

    def test_each_model_has_its_calls_its_average_context_and_its_tokens_by_kind(self):
        got = bu.calls(self.put(line("a", (1, 10, 100, 5), hour=60), line("b", (3, 30, 300, 7)),
                                line("c", (2, 0, 0, 1), model="loaf-2")))
        self.assertEqual(bu.fold(got["calls"], DAY)["models"], {
            "loaf-1": {"calls": 2, "average": 222, "input": 4, "read": 40, "write": 400, "hour": 60, "output": 12},
            "loaf-2": {"calls": 1, "average": 2, "input": 2, "read": 0, "write": 0, "hour": 0, "output": 1}})

    def test_the_context_now_the_highest_and_the_times_of_the_first_and_last_call(self):
        got = bu.calls(self.put(line("a", (1, 0, 0, 5), at="08:00:00"), line("b", (9, 90, 900, 5), at="09:00:00"),
                                line("c", (2, 20, 200, 5), at="10:00:00", model="loaf-2"),
                                line("d", (5000, 0, 0, 5), day="2026-03-10")))
        f = bu.fold(got["calls"], DAY)
        self.assertEqual((f["now"], f["highest"], f["first"], f["last"]),
                         (222, 999, f"{DAY}T08:00:00.000Z", f"{DAY}T10:00:00.000Z"))

    def test_a_day_with_no_calls_gives_nothing_to_print_as_0(self):
        self.assertIsNone(bu.fold(bu.calls(self.put(line("a")))["calls"], "2026-03-10"))


if __name__ == "__main__":
    unittest.main()
