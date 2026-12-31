"""Tests for BK88: a day starts at the weekly reset's clock time (runtime/team_readings.py, read by `bakehouse team` and
`bakehouse usage`), and a brief gives the command that runs a lane's scripts. Every session record, meta file, ledger
and machine folder here is made up, under a temporary home; no test reads `~/.claude`."""

import contextlib
import io
import json
import os
import re
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))
sys.path.insert(0, str(TESTS.parent))
import bakehouse_team as bt  # noqa: E402
import bakehouse_usage as bu  # noqa: E402
import decision  # noqa: E402
import team_readings as tr  # noqa: E402
from test_bk86_team import DAY, NOW, Kept, reading, spent  # noqa: E402  (classes with no test of their own)
from test_usage import line  # noqa: E402

NEXT = "2026-03-10"
NIGHT = datetime(2026, 3, 10, 0, 45, tzinfo=timezone.utc)  # past midnight, before the reset's time (09:00)
SPAN = "2026-03-09 09:00 to 2026-03-10 09:00 UTC"
DAY_LINE = f"The day shown: {SPAN}; a day starts at the weekly reset's time."


class TheDay(unittest.TestCase):
    """Expected (1)."""

    def test_the_day_by_the_kept_reset_the_clock_and_the_day_asked(self):
        nine = "2026-02-05T09:00"  # its week has passed: the clock time alone counts
        for resets, now, day, want in (
                (None, NIGHT, None, (f"{NEXT}T00:00", "2026-03-11T00:00")),
                (None, NIGHT, DAY, (f"{DAY}T00:00", f"{NEXT}T00:00")),
                (nine, NIGHT, None, (f"{DAY}T09:00", f"{NEXT}T09:00")),
                (nine, datetime(2026, 3, 10, 9, 0, tzinfo=timezone.utc), None, (f"{NEXT}T09:00", "2026-03-11T09:00")),
                (nine, datetime(2026, 3, 10, 8, 59, 59, tzinfo=timezone.utc), None,
                 (f"{DAY}T09:00", f"{NEXT}T09:00")),
                (nine, NIGHT, "2026-03-01", ("2026-03-01T09:00", "2026-03-02T09:00")),
                (None, NIGHT, "9999-12-31", ("9999-12-31T00:00", "9999-12-31T23:59"))):  # --day takes it
            with self.subTest(resets=resets, now=now, day=day):
                self.assertEqual(tr.day_of(resets, now, day), want)


class Two(Kept):
    """Made-up calls on both sides of midnight and of the reset's time; `steps` says which of them a day holds."""

    CALLS = (("early", DAY, "08:59:59"), ("start", DAY, "09:00:00"), ("late", DAY, "23:00:00"),
             ("night", NEXT, "00:30:00"), ("last", NEXT, "08:59:59"), ("end", NEXT, "09:00:00"))

    def setUp(self):
        super().setUp()
        self.record = self.pm(*(line(i, day=d, at=at) for i, d, at in self.CALLS))

    def run_main(self, main, *args, error="", **kw):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = main(list(args), **kw)
        self.assertEqual((rc, err.getvalue()), (0, error))
        return out.getvalue()


class Team(Two):
    """Expected (2), (4) and (5), one test for each row of the case table."""

    def run_team(self, *args, now=NIGHT, error=""):
        return self.run_main(bt.main, "--repo", str(self.home), *args, now=now, error=error)

    def steps(self, out):
        return next(x for x in out.splitlines() if x.startswith("| PM |")).split("|")[3].strip()

    def test_no_such_file_and_no_day_is_the_utc_date_that_now_is_in(self):
        out = self.run_team()
        self.assertEqual(self.steps(out), "3 steps")  # night, last, end
        self.assertNotIn("day shown", out)

    def test_no_such_file_and_a_day_is_that_utc_date(self):
        out = self.run_team("--day", DAY)
        self.assertEqual(self.steps(out), "3 steps")  # early, start, late
        self.assertNotIn("day shown", out)

    def test_a_reset_and_no_day_is_the_24_hours_from_the_last_time_the_clock_showed_it(self):
        self.keep(self.KEPT)
        # start, late, night, last: the day holds midnight, counts its exact start and not its exact end
        self.assertEqual(self.steps(self.run_team(now=NOW.replace(day=10, hour=8))), "4 steps")

    def test_a_reset_and_a_day_is_the_24_hours_from_that_day_at_the_resets_time(self):
        self.keep(self.KEPT)
        self.assertEqual(self.steps(self.run_team("--day", "2026-03-08", now=NOW)), "1 step")  # early
        self.assertEqual(self.steps(self.run_team("--day", NEXT, now=NOW)), "1 step")  # end

    def test_a_file_that_does_not_read_is_the_utc_date_and_one_problem_line_that_names_it(self):
        self.keep("{")
        problem = f"problem: {self.file} cannot be read (JSONDecodeError)"
        out = self.run_team()
        self.assertEqual((self.steps(out), out.splitlines().count(problem)), ("3 steps", 1))
        self.assertNotIn("day shown", out)
        self.assertEqual(self.run_team("--day", "2026-03-01"),
                         f"bakehouse team: not measured: no calls on 2026-03-01\n{problem}\n")
        self.assertEqual(self.run_team("--day", "2026-03-01", "--table-only", error=f"{problem}\n"),
                         "bakehouse team: not measured: no calls on 2026-03-01\n")

    def test_the_day_is_the_last_line_after_a_blank_one_and_table_only_leaves_it_out(self):
        self.keep(self.KEPT)
        out = self.run_team()
        self.assertEqual(out.split("\n\n")[-1], DAY_LINE + "\n")
        self.assertEqual(len(out.split("\n\n")), 3)
        self.assertNotIn(DAY_LINE, self.run_team("--table-only"))

    def test_the_day_line_stands_when_a_reset_is_kept_and_no_rate_is_fitted(self):
        self.keep({**self.KEPT, "readings": []})
        out = self.run_team()
        self.assertIn("not measured", out)
        self.assertEqual(out.split("\n\n")[-1], DAY_LINE + "\n")

    def test_a_line_that_says_there_are_no_calls_names_the_two_ends(self):
        self.keep(self.KEPT)
        self.assertEqual(self.run_team("--day", "2026-03-01"),
                         "bakehouse team: not measured: no calls from 2026-03-01 09:00 to 2026-03-02 09:00 UTC\n")

    def test_the_spend_rows_of_against_told_size_are_of_the_same_day(self):
        self.keep(self.KEPT)
        self.agent("1", line("x", day=NEXT, at="00:10:00"))
        ledger = self.home / "spend.jsonl"
        rows = [spent("1", 150, 100, ts=f"{NEXT}T00:20:00+00:00"), spent("2", 900, 100, ts=f"{DAY}T08:59:00+00:00"),
                spent("3", 900, 100, ts=f"{NEXT}T09:00:00+00:00")]
        ledger.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
        project = mock.Mock(read_files=lambda field: [ledger] if field == "spend_ledger" else [])
        with mock.patch.object(bt.locator, "find", return_value=project):
            out = self.run_team()
        self.assertEqual(next(x for x in out.splitlines() if x.startswith("| Engineer |")).split("|")[8].strip(),
                         "1.5×")

    def test_a_record_is_opened_when_changed_since_the_days_start_or_the_first_reading_if_that_is_earlier(self):
        def opened(*args):
            with mock.patch.object(bu, "calls", side_effect=bu.calls) as calls:
                self.run_team(*args)
            return sorted(c.args[0].name for c in calls.call_args_list)

        def changed(name, *when):
            os.utime(self.other(line(name), name=name), (datetime(*when, tzinfo=timezone.utc).timestamp(),) * 2)

        self.keep({**self.KEPT, "readings": []})  # no rate: the day's start alone counts
        changed("before", 2026, 3, 9, 8, 59)
        changed("at", 2026, 3, 9, 9, 0)
        self.assertEqual(opened(), ["at.jsonl", "s1.jsonl"])
        self.keep(self.KEPT)  # the rate rests on 2026-03-05 09:00, earlier than the day's start
        self.assertEqual(opened(), ["at.jsonl", "before.jsonl", "s1.jsonl"])


class Usage(Two):
    """Expected (3) and (5), one test for each row of the case table."""

    def usage(self, *args, now=NIGHT):
        with mock.patch.object(bu, "datetime") as clock:
            clock.now.return_value = now
            return self.run_main(bu.main, "--transcript", str(self.record), *args).splitlines()

    def check(self, got, first, calls):
        self.assertEqual(got[0], f"bakehouse usage: {first}, of {self.record}")
        self.assertIn(f"  loaf-1: calls {calls},", got[2])

    def test_no_such_file_and_no_day_is_the_utc_date_that_now_is_in(self):
        self.check(self.usage(), f"{NEXT}, one day in UTC", 3)

    def test_no_such_file_and_a_day_is_that_utc_date(self):
        self.check(self.usage("--day", DAY), f"{DAY}, one day in UTC", 3)

    def test_a_reset_and_no_day_is_the_24_hours_from_the_last_time_the_clock_showed_it(self):
        self.keep(self.KEPT)
        got = self.usage()
        self.check(got, SPAN, 4)  # start, late, night, last
        self.assertIn("first call 2026-03-09 09:00:00, last call 2026-03-10 08:59:59", got[1])

    def test_a_reset_and_a_day_is_the_24_hours_from_that_day_at_the_resets_time(self):
        self.keep(self.KEPT)
        self.check(self.usage("--day", "2026-03-08"), "2026-03-08 09:00 to 2026-03-09 09:00 UTC", 1)

    def test_a_file_that_does_not_read_is_the_utc_date_and_one_problem_line_that_names_it(self):
        self.keep({**self.KEPT, "resets": "Thursday", "readings": [reading("2026-03-05T09:00", 0, 0)]})
        got = self.usage()
        self.check(got, f"{NEXT}, one day in UTC", 3)
        self.assertEqual([x for x in got if x.startswith("problem:")], [got[-1]])
        self.assertIn(f"problem: {self.file} does not hold ", got[-1])

    def test_a_line_that_says_there_are_no_calls_names_the_two_ends(self):
        self.keep(self.KEPT)
        span = "from 2026-03-01 09:00 to 2026-03-02 09:00 UTC"
        got = self.usage("--day", "2026-03-01")
        self.assertEqual(got[1:3], [f"the PM session: not measured: no calls {span}",
                                    f"its agents together: not measured: no record in {bu.folder(self.record)}"])
        self.put(self.mine / "s1" / "subagents" / "agent-1.jsonl", line("x"))
        self.assertEqual(self.usage("--day", "2026-03-01")[2],
                         f"its agents together: not measured: no calls {span}")


class CallTime(Two):
    """Fix round 1, F1: a call whose time is not YYYY-MM-DDTHH:MM... does not read."""

    def check(self, odd):
        other = json.loads(line("odd"))
        other["timestamp"] = odd
        self.put(self.record, line("a"), json.dumps(other))
        got = bu.calls(self.record)
        self.assertEqual((sorted(got["calls"]), got["skipped"]), (["a"], 1))

    def test_a_space_for_the_t_is_skipped_and_counted(self):
        self.check(f"{DAY} 08:00:00.000Z")

    def test_a_time_with_no_clock_part_is_skipped_and_counted(self):
        self.check(DAY)


class Help(unittest.TestCase):
    """Fix round 1, F4."""

    def test_both_commands_say_the_same_true_line_for_day(self):
        for main in (bt.main, bu.main):
            out = io.StringIO()
            with contextlib.redirect_stdout(out), self.assertRaises(SystemExit):
                main(["--help"])
            self.assertIn("--day YYYY-MM-DD the date the day starts on, at 00:00 UTC or a kept reset's time (default: "
                          "the day now is in)", " ".join(out.getvalue().split()))


class NotRead(Two):
    """Fix round 2: the two returns before the table say what was not read, as a full print does."""

    def team(self, *args, error=""):
        return self.run_main(bt.main, "--repo", str(self.home), *args, now=NIGHT, error=error)

    def test_a_day_with_no_calls_still_says_what_did_not_read(self):  # N1
        self.put(self.record, line("a"), '{"usage": ')
        none = "bakehouse team: not measured: no calls on 2026-03-01\n"
        self.assertEqual(self.team("--day", "2026-03-01"), none + "not counted: 0 session record(s) and 1 line(s) that "
                         "do not read, so the totals are low\n")
        self.assertEqual(self.team("--day", "2026-03-01", "--table-only"), none)

    def test_a_pm_record_and_a_readings_file_that_do_not_read_are_both_named(self):  # F5
        self.keep("{")
        absent = self.home / "absent.jsonl"
        none = f"bakehouse team: not measured: {absent} is not a regular file\n"
        self.assertEqual(self.team("--transcript", str(absent)),
                         f"{none}problem: {self.file} cannot be read (JSONDecodeError)\n")
        self.assertEqual(self.team("--transcript", str(absent), "--table-only",
                                   error=f"problem: {self.file} cannot be read (JSONDecodeError)\n"), none)


class ReadWhat(unittest.TestCase):
    """Expected (7)."""

    FIRST = "decision: --read-what is required: the rows, cells or lines you looked at in the --read file(s)"

    def refusal(self, *whats):
        a = SimpleNamespace(category="data", read=[__file__], read_what=list(whats))
        with self.assertRaises(SystemExit) as e:
            decision.check_grounding(a, {})
        return e.exception.code

    def test_the_refusal_quotes_the_text_it_turned_down_and_says_what_it_lacks(self):
        self.assertEqual(self.refusal(), self.FIRST)
        for whats in (("L5-9",), ("rows 1-2", "L5-9"), ("L5-9", "12-40")):
            self.assertEqual(self.refusal(*whats), f"{self.FIRST}. The text 'L5-9' holds no word of two letters or more")
        self.assertEqual(self.refusal(""), f"{self.FIRST}. The text '' holds no word of two letters or more")


class LaneCommands(unittest.TestCase):
    """Expected (6)."""

    HEAVY = "bakehouse run heavy-run.sh <resource> <command>"
    EVENT = "bakehouse run lane-event.sh <kind> [key=value ...]"
    # A script's name with no `bakehouse run` before it, where the text tells a reader to run it: with its words after
    # it, as a path under runtime/, or after "run" or "through".
    BARE = re.compile(r"(?<!bakehouse run )(?<![\w-])(?:heavy-run|lane-event)\.sh`? (?=[<\[])"
                      r"|runtime/(?:heavy-run|lane-event)\.sh|(?:run|through) `(?:heavy-run|lane-event)\.sh")

    def places(self):
        """(where, its text on one line, the commands it gives) for each place of expected (6)."""
        def part(path, start, end):
            text = (TESTS.parents[1] / path).read_text(encoding="utf-8")
            at = text.index(start)
            return " ".join(text[at:text.index(end, at + len(start))].split())

        both = (self.HEAVY, self.EVENT)
        team, lane = "docs/PROJECT-TEAM.md", "A lane's commands carry"
        for brief in ("commands/change.md", "commands/refactor.md"):
            yield brief, part(brief, lane, "Leave alone:" if "change" in brief else "Previous step's pre-mortem"), both
        yield "skills/pm/SKILL.md", part("skills/pm/SKILL.md", "**A lane's commands carry", "**Decisions are"), both
        yield "Lanes 3", part(team, "3. **A lock per lane.**", "4. **A lane ledger.**"), (self.HEAVY,)
        yield "Lanes 4", part(team, "4. **A lane ledger.**", "5. **Close across lanes.**"), (self.EVENT,)
        yield "start to end 3", part(team, "3. Run the job there", "4. Close it"), (self.HEAVY,)
        yield "docs/TOOLS.md", part("docs/TOOLS.md", "| `lane-event.sh`, `heavy-run.sh` |", "\n"), both
        for script, command in (("heavy-run.sh", self.HEAVY), ("lane-event.sh", self.EVENT)):
            yield script, part(f"runtime/{script}", "# Usage:", "set -"), (command,)

    def test_no_text_that_sends_a_reader_to_a_lane_script_names_it_without_bakehouse_run(self):
        for where, text, commands in self.places():
            with self.subTest(where=where):
                self.assertEqual(self.BARE.findall(text), [])
                for command in commands:
                    self.assertIn(command, text)


if __name__ == "__main__":
    unittest.main()
