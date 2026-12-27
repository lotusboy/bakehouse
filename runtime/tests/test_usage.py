"""Tests for BK81: what a PM session itself has used, beside its agents (runtime/bakehouse_usage.py). `calls()` is the
one reader of a session record's usage lines, `agents()` reads the records of a session's agents with it, and `fold()`
gives the figures of one day in UTC. `text()` is the print of `bakehouse usage`. Every record here is made up, in a
temporary folder; no test reads `~/.claude`."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))
sys.path.insert(0, str(TESTS.parent))
import bakehouse_usage as bu  # noqa: E402
import test_python_check as pc  # noqa: E402

BAKEHOUSE = TESTS.parents[1] / "bin" / "bakehouse"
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

    def test_the_first_and_the_last_call_are_by_time_not_by_place_in_the_record(self):
        f = bu.fold(bu.calls(self.put(line("a", (3, 0, 0, 5), at="10:00:00"), line("b", (1, 0, 0, 5), at="08:00:00"),
                                      line("c", (2, 0, 0, 5), at="09:00:00")))["calls"], DAY)
        self.assertEqual((f["now"], f["first"][11:19], f["last"][11:19]), (3, "08:00:00", "10:00:00"))

    def test_a_day_with_no_calls_gives_nothing_to_print_as_0(self):
        self.assertIsNone(bu.fold(bu.calls(self.put(line("a")))["calls"], "2026-03-10"))


class Print(Folder):
    """Expected (5) and (7)."""

    def text(self, day=DAY):
        return bu.text(day, self.record).split("\n")

    def test_the_calls_and_the_contexts_print_first_then_the_share_three_ways_each_labelled(self):
        self.put(line("a", (100, 1000, 200, 40), hour=100), line("b", (0, 1300, 0, 0), at="09:30:00"))
        self.put(line("c", (100, 5000, 100, 15)), agent="agent-1")
        self.put(line("d", (7, 0, 0, 1), model="loaf-2"), agent="agent-2")
        # at the ratios 100 + 230 + 125 + 200 + 200 = 855 against 100 + 500 + 125 + 75 = 800; no reads: 625 and 300
        self.assertEqual(self.text(), [
            f"bakehouse usage: {DAY}, one day in UTC, of {self.record}",
            "the PM session: context now 1,300 (loaf-1), highest context 1,300, "
            "first call 08:00:00, last call 09:30:00",
            "  loaf-1: calls 2, average context 1,300; tokens: input 100, cache read 2,300, "
            "cache write 200 (1-hour part 100), output 40",
            "its agents together:",
            "  loaf-1: calls 1, average context 5,200; tokens: input 100, cache read 5,000, "
            "cache write 100 (1-hour part 0), output 15",
            "  loaf-2: calls 1, average context 7; tokens: input 7, cache read 0, "
            "cache write 0 (1-hour part 0), output 1",
            "the PM session's share of a model that both used:",
            "  loaf-1: 52% at the API's price ratios, 68% at those ratios with cache reads counted as nothing, "
            "34% unweighted"])

    def test_the_model_of_the_last_call_is_named_beside_the_context_now(self):
        self.put(line("a", (0, 900, 0, 5)), line("b", (40, 0, 0, 5), at="09:00:00", model="loaf-2"))
        self.assertEqual(self.text()[1], "the PM session: context now 40 (loaf-2), highest context 900, "
                                         "first call 08:00:00, last call 09:00:00")

    def test_the_three_ways_weigh_the_kinds_as_named(self):
        pm = {"input": 0, "read": 1000, "write": 0, "hour": 0, "output": 0}
        for kind, ratio, no_reads in (("input", 9, 0), ("write", 7, 0), ("hour", 5, 0), ("output", 2, 0)):
            its = {**pm, "read": 0, kind: 1000, **({"write": 1000} if kind == "hour" else {})}
            self.assertEqual(bu.shares(pm, its), [f"{ratio}%", f"{no_reads}%", "50%"], kind)

    def test_the_ratios_are_the_five_numbers_of_the_work_order(self):
        self.assertEqual(bu.RATIOS, {"input": 1, "read": 0.1, "write": 1.25, "hour": 2, "output": 5})

    def test_a_model_that_one_side_alone_used_has_no_share(self):
        self.put(line("a"))
        self.put(line("b", model="loaf-2"), agent="agent-1")
        self.assertEqual(self.text()[-1], "the PM session's share: not measured: no model that both used")

    def test_a_share_with_no_tokens_to_weigh_is_not_measured(self):
        only_reads = {"input": 0, "read": 5, "write": 0, "hour": 0, "output": 0}
        self.assertEqual(bu.shares(only_reads, only_reads), ["50%", "not measured (no tokens)", "50%"])

    def test_a_day_with_no_calls_is_not_measured_with_the_reason(self):
        self.put(line("a"))
        self.put(line("b"), agent="agent-1")
        self.assertEqual(self.text("2026-03-10")[1:], [
            "the PM session: not measured: no calls on 2026-03-10",
            "its agents together: not measured: no calls on 2026-03-10",
            "the PM session's share: not measured: no model that both used"])

    def test_a_record_that_cannot_be_read_is_not_measured_with_the_reason(self):
        self.assertEqual(self.text()[1:3], [
            f"the PM session: not measured: {self.record} is not a regular file",
            f"its agents together: not measured: no record in {self.t / 's1' / 'subagents'}"])

    def test_an_agent_record_that_cannot_be_read_and_the_lines_skipped_are_said(self):
        self.put(line("a"), '{"usage"')
        self.put(line("b"), agent="agent-1")
        bad = self.t / "s1" / "subagents" / "agent-2.jsonl"
        bad.mkdir()
        self.assertEqual(self.text()[-2:], [
            f"not counted: {bad} is not a regular file",
            "not counted: 1 line(s) of these records, of any day, that are not JSON or whose usage does not read"])

    def test_the_lines_skipped_in_an_agent_record_are_counted_too(self):
        self.put(line("a"), '{"usage"')
        self.put(line("b"), '{"usage"', agent="agent-1")
        self.assertTrue(self.text()[-1].startswith("not counted: 2 line(s) "), self.text()[-1])

    def test_an_id_on_both_sides_counts_on_both_and_an_id_in_two_agents_records_counts_once(self):
        self.put(line("a"), line("both"))
        self.put(line("both"), line("two"), agent="agent-1")
        self.put(line("two"), line("c"), agent="agent-2")
        got = self.text()
        self.assertIn("  loaf-1: calls 2, ", got[2])  # a, both
        self.assertIn("  loaf-1: calls 3, ", got[4])  # both, two, c


class Find(Folder):
    """Expected (6): the record of this session."""

    def record_of(self, *folders, sid="s1"):
        for f in folders:
            (self.t / f).mkdir()
            (self.t / f / "s1.jsonl").write_text(line("a") + "\n", encoding="utf-8")
        return bu.find(self.t, sid)

    def test_it_is_the_one_file_of_the_id_directly_inside_a_folder(self):
        (self.t / "x" / "deeper").mkdir(parents=True)
        (self.t / "x" / "deeper" / "s1.jsonl").touch()
        self.assertEqual(self.record_of("-Users-Bob-bread"), (self.t / "-Users-Bob-bread" / "s1.jsonl", None))

    def test_no_id_no_file_and_more_than_one_each_say_which(self):
        self.assertEqual(self.record_of(sid=None), (None, "no CLAUDE_CODE_SESSION_ID in the environment"))
        self.assertEqual(self.record_of(), (None, f"no file s1.jsonl in a folder of {self.t}"))
        self.assertEqual(self.record_of("one", "two"), (None, f"2 files s1.jsonl in the folders of {self.t}"))

    def test_an_id_that_holds_a_pattern_or_a_path_separator_finds_no_file_and_never_raises(self):
        (self.t / "x" / "deeper").mkdir(parents=True)
        (self.t / "x" / "deeper" / "s1.jsonl").touch()
        (self.t / "x" / "s1.jsonl").touch()  # a record a pattern could match: `*` and `s?` must not take it
        for sid in ("**", "s**1", "deeper/s1", "*", "s?"):
            self.assertEqual(bu.find(self.t, sid), (None, f"no file {sid}.jsonl in a folder of {self.t}"))


class Command(Folder):
    """Expected (6) and (8), run as a command with a home folder of its own."""

    def usage(self, *args, sid="s1"):
        env = {k: v for k, v in os.environ.items() if k != "CLAUDE_CODE_SESSION_ID"}
        env.update(HOME=str(self.t), **({"CLAUDE_CODE_SESSION_ID": sid} if sid else {}))
        p = subprocess.run([sys.executable, str(BAKEHOUSE), "usage", *args], cwd=self.t, capture_output=True,
                           text=True, env=env)
        return p.returncode, p.stdout, p.stderr

    def test_it_prints_the_day_named_of_the_record_named_or_of_this_session(self):
        self.put(line("a"))
        whole = bu.text(DAY, self.record) + "\n"
        self.assertEqual(self.usage("--day", DAY, "--transcript", str(self.record), sid=None), (0, whole, ""))
        own = self.t / ".claude" / "projects" / "-Users-Bob-bread" / "s1.jsonl"
        own.parent.mkdir(parents=True)
        own.write_text(line("a") + "\n", encoding="utf-8")
        self.assertEqual(self.usage("--day", DAY), (0, bu.text(DAY, own) + "\n", ""))

    def test_the_day_is_today_in_utc_by_default(self):
        self.put(line("a"))
        with mock.patch.object(bu, "datetime") as dt, mock.patch("builtins.print") as shown:
            dt.now.return_value.strftime.return_value = DAY
            self.assertEqual(bu.main(["--transcript", str(self.record)]), 0)
        dt.now.assert_called_once_with(bu.timezone.utc)
        shown.assert_called_once_with(bu.text(DAY, self.record))

    def test_with_no_record_found_it_is_one_line_that_says_which_and_names_transcript_and_exit_0(self):
        rc, out, err = self.usage(sid=None)
        self.assertEqual((rc, err), (0, ""))
        self.assertEqual(out, "bakehouse usage: not measured: no CLAUDE_CODE_SESSION_ID in the environment; name the "
                              "session record with --transcript <path>\n")

    def test_a_day_that_is_not_a_date_and_a_word_it_does_not_take_are_exit_2(self):
        for args in (("--day", "yesterday"), ("--day", "2026-02-30"), ("--json",)):
            rc, out, err = self.usage(*args)
            self.assertEqual((rc, out), (2, ""), args)
            self.assertIn("usage: bakehouse usage", err)

    def test_bin_bakehouse_lists_usage_after_roles(self):
        p = subprocess.run([sys.executable, str(BAKEHOUSE)], capture_output=True, text=True)
        self.assertIn("|roles|usage|", p.stderr)
        self.assertIn("\n  bakehouse usage [--day YYYY-MM-DD] [--transcript <path>]   ",
                      BAKEHOUSE.read_text(encoding="utf-8"))

    def test_run_directly_the_module_names_its_command(self):
        p = subprocess.run([sys.executable, bu.__file__], capture_output=True, text=True)
        self.assertEqual((p.returncode, p.stdout, len(p.stderr.splitlines())), (2, "", 1))
        self.assertIn("bakehouse_usage.py is the `bakehouse usage` command", p.stderr)

    @unittest.skipUnless(pc.old_python(), "no python3 older than 3.10 on this machine")
    def test_the_module_loads_under_python_3_9_and_reads_a_record_there(self):
        self.put(line("a"))
        code = ("import sys; sys.path.insert(0, sys.argv[1]); import bakehouse_usage as bu; "
                "print(bu.text(sys.argv[2], sys.argv[3]))")
        p = subprocess.run([pc.old_python(), "-c", code, str(TESTS.parent), DAY, str(self.record)],
                           capture_output=True, text=True, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
        self.assertEqual((p.returncode, p.stdout, p.stderr), (0, bu.text(DAY, self.record) + "\n", ""))


if __name__ == "__main__":
    unittest.main()
