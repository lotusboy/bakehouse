"""Tests for BK86: `bakehouse team`, who cost what today, by role (runtime/bakehouse_team.py). Every session record,
meta file, ledger and machine folder here is made up, under a temporary home; no test reads `~/.claude`."""

import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))
sys.path.insert(0, str(TESTS.parent))
import bakehouse_board as bb  # noqa: E402
import bakehouse_team as bt  # noqa: E402
import bakehouse_usage as bu  # noqa: E402
from test_usage import line  # noqa: E402  (one line of a session record)

BAKEHOUSE = TESTS.parents[1] / "bin" / "bakehouse"
DAY = "2026-03-09"  # a Monday
NOW = datetime(2026, 3, 9, 12, 0, tzinfo=timezone.utc)
FABLE, OPUS, SONNET, HAIKU = "claude-fable-5-2", "claude-opus-5-6", "claude-sonnet-5-6", "claude-haiku-5-5"


class Home(unittest.TestCase):
    """A made-up home with one project folder of session records; the PM's session is s1."""

    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.home = Path(t.name)
        self.projects = self.home / ".claude" / "projects"
        self.mine = self.projects / "-Users-Bob-bakery"
        self.machine = self.home / "machine"
        env = {"HOME": str(self.home), "BAKEHOUSE_MACHINE_DIR": str(self.machine), "CLAUDE_CODE_SESSION_ID": "s1"}
        p = mock.patch.dict(os.environ, env)
        p.start()
        self.addCleanup(p.stop)

    def put(self, path, *lines, kind=None):
        """One session record; with `kind`, its meta file beside it."""
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(x + "\n" for x in lines), encoding="utf-8")
        if kind is not None:
            path.with_suffix(".meta.json").write_text(json.dumps({"agentType": kind}), encoding="utf-8")
        return path

    def pm(self, *lines):
        return self.put(self.mine / "s1.jsonl", *lines)

    def agent(self, id_, *lines, kind="bakehouse:engineer"):
        return self.put(self.mine / "s1" / "subagents" / f"agent-{id_}.jsonl", *lines, kind=kind)

    def other(self, *lines, name="s2"):
        return self.put(self.projects / "-Users-Bob-shop" / f"{name}.jsonl", *lines)

    def team(self, *args, now=NOW):
        """(exit code, stdout, stderr) of the command, run in the made-up home."""
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                rc = bt.main([*(() if args[:1] == ("reading",) else ("--repo", str(self.home), "--day", DAY)), *args],
                             now=now)
            except SystemExit as e:
                rc = e.code
        return rc, out.getvalue(), err.getvalue()

    def rows(self, *args, **kw):
        """The table's rows, by role: each one's cells after the role."""
        rc, out, _ = self.team("--table-only", *args, **kw)
        self.assertEqual(rc, 0)
        cells = [[c.strip() for c in x.strip("|").split("|")] for x in out.splitlines()[2:]]
        return {c[0]: c[1:] for c in cells}


class Table(Home):
    """Expected (1)."""

    def test_the_table_has_the_heading_the_pm_first_the_others_by_weight_and_a_last_row_of_all(self):
        self.pm(line("a", model=HAIKU))
        self.agent("1", line("b", (1000, 0, 0, 0), model=OPUS))
        self.agent("2", line("c", (3000, 0, 0, 0), model=OPUS), kind="bakehouse:reviewer")
        self.other(line("d", (2000, 0, 0, 0), model=OPUS))
        rc, out, err = self.team("--table-only")
        got = out.splitlines()
        self.assertEqual((rc, err), (0, ""))
        self.assertEqual(got[:2], [
            "| Role | Ran on today | Runs today | Used of your week, today | Tokens today | New (not re-read) | "
            "Share of today | Against told size |", "|---|---|---|---|---|---|---|---|"])
        self.assertEqual([x.split("|")[1].strip() for x in got[2:]],
                         ["PM", "Reviewer", "Other sessions here", "Engineer", "**All**"])

    def test_it_writes_nothing(self):
        self.pm(line("a"))
        before = sorted(self.home.rglob("*"))
        self.team()
        self.assertEqual(sorted(self.home.rglob("*")), before)

    def test_with_no_session_record_it_is_one_not_measured_line_and_exit_0(self):
        self.projects.mkdir(parents=True)
        absent = self.home / "absent.jsonl"
        for args, why in (((), "no file s1.jsonl in a folder of"),
                          (("--transcript", str(absent)), f"{absent} is not a regular file")):
            rc, out, err = self.team(*args)
            self.assertEqual((rc, err, len(out.splitlines())), (0, "", 1))
            self.assertIn(f"bakehouse team: not measured: {why}", out)

    def test_a_day_with_no_calls_is_one_not_measured_line(self):
        self.pm(line("a", day="2026-03-08"))
        self.assertEqual(self.team(), (0, f"bakehouse team: not measured: no calls on {DAY}\n", ""))

    def test_the_day_is_today_in_utc_by_default(self):
        self.pm(line("a"), line("b", day="2026-03-10"), line("c", day="2026-03-10"))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            bt.main(["--repo", str(self.home), "--table-only"], now=datetime(2026, 3, 10, tzinfo=timezone.utc))
        self.assertIn("| 2 steps |", out.getvalue())

    def test_bin_bakehouse_runs_it_and_lists_it_after_usage(self):
        self.pm(line("a"))
        p = subprocess.run([sys.executable, str(BAKEHOUSE), "team", "--repo", str(self.home), "--day", DAY],
                           capture_output=True, text=True)
        self.assertEqual((p.returncode, p.stderr), (0, ""))
        self.assertIn("| PM | loaf-1 | 1 step |", p.stdout)
        p = subprocess.run([sys.executable, str(BAKEHOUSE)], capture_output=True, text=True)
        self.assertIn("|roles|usage|team|", p.stderr)

    def test_run_directly_the_module_names_its_command(self):
        p = subprocess.run([sys.executable, bt.__file__], capture_output=True, text=True)
        self.assertEqual((p.returncode, p.stdout, len(p.stderr.splitlines())), (2, "", 1))
        self.assertIn("bakehouse_team.py is the `bakehouse team` command", p.stderr)


class Roles(Home):
    """Expected (2)."""

    def test_an_agents_role_is_its_agent_type_without_the_prefix_and_with_a_capital(self):
        self.pm(line("a"))
        self.agent("1", line("b"), kind="bakehouse:count-check")
        self.agent("2", line("c"), kind="statusLine")
        self.assertEqual(set(self.rows()), {"PM", "Count-check", "StatusLine", "**All**"})

    def test_an_agent_with_no_meta_file_or_one_that_gives_no_type_is_a_question_mark(self):
        self.pm(line("a"))
        self.agent("1", line("b"), kind=None)
        self.agent("2", line("c"), kind=7)
        self.agent("3", line("d")).with_suffix(".meta.json").write_text("[not json", encoding="utf-8")
        self.assertEqual(self.rows()["?"][1], "3")

    def test_every_other_session_record_with_its_agents_is_other_sessions_here(self):
        self.pm(line("a"))
        self.other(line("b"))
        self.put(self.projects / "-Users-Bob-shop" / "s2" / "subagents" / "agent-9.jsonl", line("c"), kind="x")
        got = self.rows()
        self.assertEqual(set(got), {"PM", "Other sessions here", "**All**"})
        self.assertEqual(got["Other sessions here"][3], "232")

    def test_a_named_transcript_is_the_pm_and_the_session_of_the_environment_is_another(self):
        self.pm(line("a"))
        mine = self.other(line("b"), line("c"))
        got = self.rows("--transcript", os.path.relpath(mine))
        self.assertEqual((got["PM"][1], got["Other sessions here"][3]), ("2 steps", "116"))

    def test_a_call_id_in_two_records_counts_once_and_as_the_pms(self):
        self.pm(line("a"))
        self.agent("1", line("a"), line("b"))
        self.other(line("a"), line("b"), line("c"))
        got = self.rows()
        self.assertEqual({k: v[3] for k, v in got.items()},
                         {"PM": "116", "Engineer": "116", "Other sessions here": "116", "**All**": "**348**"})


class Figures(Home):
    """Expected (3), (4) and (5)."""

    def test_the_tokens_the_new_ones_and_the_runs(self):
        self.pm(line("a", (1000, 29_000_000, 300_000, 100_000)), line("b", (0, 0, 0, 0)))
        self.agent("1", line("c", (2000, 0, 880_000, 0)))
        self.agent("2", line("d", (0, 0, 0, 400)))
        self.agent("3", line("e", day="2026-03-08"))
        self.other(line("f"))
        got = self.rows()
        self.assertEqual([got["PM"][i] for i in (1, 3, 4)], ["2 steps", "29.4M", "401k"])
        self.assertEqual([got["Engineer"][i] for i in (1, 3, 4)], ["2", "882k", "882k"])
        self.assertEqual(got["Other sessions here"][1], "—")
        self.assertEqual([got["**All**"][i] for i in (3, 4)], ["**30.3M**", "**1.3M**"])

    def test_the_pms_steps_and_tokens_are_those_of_bakehouse_usage(self):
        path = self.pm(line("a", (5, 70, 11, 3)), line("a", (5, 70, 11, 9)), line("b", (1, 2, 3, 4)))
        m = bu.fold(bu.calls(path)["calls"], DAY)["models"]["loaf-1"]
        got = self.rows()["PM"]
        self.assertEqual((got[1], got[3]), (f"{m['calls']} steps",
                                            str(m["input"] + m["read"] + m["write"] + m["output"])))

    def test_a_figure_just_under_a_million_is_not_1000k(self):
        self.assertEqual([bt.short(n) for n in (999, 999_499, 999_500)], ["999", "999k", "1.0M"])

    def test_a_calls_weight_by_model_family(self):
        c = {"input": 1, "read": 1000, "write": 30, "hour": 10, "output": 100}
        given = 1 + 1.25 * 20 + 2 * 10 + 5 * 100
        for model, want in ((FABLE, 8 * given + 200), (OPUS, 4 * given + 200), (SONNET, 2 * given + 100),
                            (HAIKU, 0.1 * given + 10), ("loaf-1", 4 * given + 200)):
            self.assertAlmostEqual(bt.weigh({**c, "model": model}), want, msg=model)

    def test_the_share_of_today_is_of_the_weight_as_a_whole_percent(self):
        self.pm(line("a", (100, 0, 0, 0), model=FABLE))
        self.agent("1", line("b", (100, 0, 0, 0), model=OPUS))
        got = self.rows()
        self.assertEqual([got[k][5] for k in ("PM", "Engineer", "**All**")], ["67%", "33%", "100%"])

    def test_a_models_name_comes_from_its_id(self):
        for model, want in ((FABLE, "Fable 5.2"), ("claude-opus-5", "Opus 5"), ("loaf-1", "loaf-1"),
                            ("claude-haiku-4-5-20251001", "Haiku 4.5"), ("claude-opus-4-20250514", "Opus 4")):
            self.assertEqual(bt.name(model), want)

    def test_a_role_that_ran_on_several_models_prints_each_with_its_share_of_the_weight(self):
        self.pm(line("a", (100, 0, 0, 0), model=OPUS), line("b", (150, 0, 0, 0), model=FABLE))
        self.assertEqual(self.rows()["PM"][0], "Fable 5.2 75%, Opus 5.6 25%")


def spent(agent, tokens, told, kind="engineer", ts=f"{DAY}T09:00:00+00:00"):
    return {"ts": ts, "event": "agent", "agent": agent, "kind": kind, "tokens": tokens, "predictedTokens": told}


class ToldSize(Home):
    """Expected (6)."""

    def sizes(self, *files):
        """The last cell of each role, with these spend ledger files (each a list of rows)."""
        self.pm(line("a"))
        self.agent("1", line("b"))
        self.agent("2", line("c"), kind="bakehouse:reviewer")
        paths = []
        for n, rows in enumerate(files):
            paths.append(self.home / f"{n}.jsonl")
            paths[-1].write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
        project = mock.Mock(read_files=lambda field: paths if field == "spend_ledger" else [])
        with mock.patch.object(bt.locator, "find", return_value=project):
            return {k: v[6] for k, v in self.rows().items()}

    def test_the_sum_of_the_last_tokens_over_the_sum_of_the_last_told_sizes(self):
        got = self.sizes([spent("1", 50, 100), spent("1", 180, 100), spent("3", 120, 200), {"event": "wave-open"}])
        self.assertEqual(got, {"PM": "—", "Engineer": "1.0×", "Reviewer": "—", "**All**": ""})

    def test_an_agent_whose_last_row_is_of_another_day_in_utc_does_not_count(self):
        got = self.sizes([spent("1", 300, 100), spent("3", 900, 100),
                          spent("3", 900, 100, ts="2026-03-10T09:00:00+00:00"),
                          spent("4", 900, 100, ts=f"{DAY}T00:30:00+01:00")])
        self.assertEqual(got["Engineer"], "3.0×")

    def test_a_correction_with_no_told_size_keeps_the_last_one_told(self):
        self.assertEqual(self.sizes([spent("1", 50, 100), spent("1", 250, None)])["Engineer"], "2.5×")

    def test_an_agent_told_no_size_does_not_count(self):
        self.assertEqual(self.sizes([spent("1", 50, None)])["Engineer"], "—")

    def test_a_told_size_that_is_no_whole_number_above_0_counts_as_one_that_names_none(self):
        for odd in ("100", [100], {"n": 100}, 100.0, True, 0, -100):
            with self.subTest(odd=odd):
                got = self.sizes([spent("1", 50, 100), spent("1", 250, odd), spent("3", 90, odd),
                                  spent("2", 90, odd, kind="reviewer")])
                self.assertEqual((got["Engineer"], got["Reviewer"]), ("2.5×", "—"))

    def test_a_row_whose_agent_id_is_no_text_is_left_out(self):
        for odd in (["1"], {"id": "1"}, 7, None):
            with self.subTest(odd=odd):
                self.assertEqual(self.sizes([spent("1", 100, 100), spent(odd, 900, 100)])["Engineer"], "1.0×")

    def test_an_odd_type_in_another_field_of_a_spend_row_does_not_end_the_print(self):
        odd = [[1], "a row", 7, None, {**spent("2", 900, 100), "event": ["agent"]}, spent("3", "900", 100),
               spent("4", [900], 100), spent("5", 900, 100, kind=["engineer"]), spent("6", 900, 100, ts=7),
               spent("7", 900, 100, ts=[DAY])]
        self.assertEqual(self.sizes([spent("1", 100, 100), *odd])["Engineer"], "1.0×")

    def test_one_file_per_writer_is_read_too(self):
        got = self.sizes([spent("1", 100, 100)], [spent("2", 150, 100, kind="reviewer")])
        self.assertEqual((got["Engineer"], got["Reviewer"]), ("1.0×", "1.5×"))

    def test_a_ledger_that_cannot_be_found_is_one_problem_line_and_the_table_still_prints(self):
        self.pm(line("a"))
        with mock.patch.object(bt.locator, "find", side_effect=bt.locator.SetupNeeded("run setup")):
            rc, out, err = self.team()
        self.assertEqual((rc, err), (0, ""))
        self.assertIn("| PM |", out)
        self.assertIn("\nproblem: the spend ledger was not read, so no told size is shown: run setup\n", out)


class NotCounted(Home):
    """Fix round 1, F8: what does not read is counted in one line, so that low totals are not silent."""

    def test_records_and_lines_that_do_not_read_are_counted_after_the_other_lines(self):
        cut = '{"usage": '
        self.pm(line("a"), cut)
        self.agent("1", line("b"), cut, cut)
        (self.projects / "-Users-Bob-shop").mkdir()
        os.symlink(self.home / "gone", self.projects / "-Users-Bob-shop" / "gone.jsonl")
        with mock.patch.object(bt.locator, "find", side_effect=bt.locator.SetupNeeded("run setup")):
            rc, out, err = self.team()
        self.assertEqual((rc, err), (0, ""))
        got = out.split("\n\n")[1].splitlines()
        self.assertEqual(got[-1], "not counted: 1 session record(s) and 3 line(s) that do not read, so the totals are "
                                  "low")
        self.assertTrue(got[-2].startswith("problem: the spend ledger was not read"), got)
        self.assertNotIn("not counted", self.team("--table-only")[1])

    def test_one_count_alone_is_enough_for_the_line_and_with_none_there_is_no_line(self):
        self.pm(line("a"))
        self.assertNotIn("not counted", self.team()[1])
        self.other('{"usage": ')
        self.assertIn("\nnot counted: 0 session record(s) and 1 line(s) that do not read", self.team()[1])


class Window(Home):
    """Expected (11)."""

    def test_a_record_last_changed_before_the_day_is_not_opened(self):
        self.pm(line("a"))
        old, new = self.other(line("b"), name="old"), self.other(line("c"), name="new")
        start = datetime(2026, 3, 9, tzinfo=timezone.utc).timestamp()
        os.utime(old, (start - 1, start - 1))
        os.utime(new, (start, start))
        with mock.patch.object(bu, "calls", side_effect=bu.calls) as calls:
            self.team()
        self.assertEqual(sorted(c.args[0].name for c in calls.call_args_list), ["new.jsonl", "s1.jsonl"])


def reading(at, all_, fable):
    return {"at": at, "all": all_, "fable": fable}


class Kept(Home):
    """A readings file. NOW is Monday 2026-03-09, 12:00 UTC; the week kept here resets on Thursday at 09:00."""

    KEPT = {"last_reset": "2026-03-05T09:00", "resets": "2026-03-12T09:00",
            "readings": [reading("2026-03-05T09:00", 0, 0), reading("2026-03-08T18:30", 20, 8)]}

    def setUp(self):
        super().setUp()
        self.file = self.machine / "team-readings.json"

    def keep(self, kept):
        self.machine.mkdir(exist_ok=True)
        self.file.write_text(kept if isinstance(kept, str) else json.dumps(kept), encoding="utf-8")

    def kept(self):
        return json.loads(self.file.read_text(encoding="utf-8"))


class Readings(Kept):
    """Expected (7)."""

    def refused(self, *args, says):
        """The command is one line on stderr and exit 1, and the file is as it was."""
        before = self.file.read_bytes() if self.file.exists() else None
        rc, out, err = self.team("reading", *args)
        self.assertEqual((rc, out, len(err.splitlines())), (1, "", 1), err)
        self.assertIn(says, err)
        self.assertEqual(self.file.read_bytes() if self.file.exists() else None, before)

    def test_the_first_reading_sets_the_week_and_keeps_the_reset_as_a_reading_of_0(self):
        rc, out, err = self.team("reading", "6", "9", "--resets", "2026-03-12T09:00")
        self.assertEqual((rc, out, err), (0, f"{self.file}: 2 readings\n", ""))
        self.assertEqual(self.kept(), {
            "last_reset": "2026-03-05T09:00", "resets": "2026-03-12T09:00",
            "readings": [reading("2026-03-05T09:00", 0, 0), reading("2026-03-09T12:00", 6, 9)]})

    def test_the_first_reading_without_the_reset_time_is_refused(self):
        self.refused("6", "9", says="--resets")

    def test_a_later_reading_is_added_at_the_clocks_time(self):
        for args in ((), ("--resets", "2026-03-12T09:00")):  # the reset time given again changes nothing
            self.keep(self.KEPT)
            self.assertEqual(self.team("reading", "31", "8", *args), (0, f"{self.file}: 3 readings\n", ""))
            self.assertEqual(self.kept(), {**self.KEPT, "readings": [*self.KEPT["readings"],
                                                                     reading("2026-03-09T12:00", 31, 8)]})

    def test_a_reset_that_has_passed_moves_both_times_on_by_whole_weeks_and_says_so(self):
        old = {"last_reset": "2026-02-19T09:00", "resets": "2026-02-26T09:00",
               "readings": [reading("2026-02-19T09:00", 0, 0), reading("2026-02-25T18:30", 70, 40)]}
        self.keep(old)
        rc, out, err = self.team("reading", "3", "1")
        self.assertEqual((rc, err), (0, ""))
        self.assertEqual(out.splitlines(), [
            "the week moved on: the last reset is now 2026-03-05 09:00 UTC, kept as a reading of 0% and 0%, and the "
            "next is 2026-03-12 09:00 UTC", f"{self.file}: 4 readings"])
        self.assertEqual(self.kept(), {
            "last_reset": "2026-03-05T09:00", "resets": "2026-03-12T09:00",
            "readings": [*old["readings"], reading("2026-03-05T09:00", 0, 0), reading("2026-03-09T12:00", 3, 1)]})

    def test_one_reading_in_the_file_is_1_reading(self):
        self.keep({**self.KEPT, "readings": []})
        self.assertEqual(self.team("reading", "3", "1"), (0, f"{self.file}: 1 reading\n", ""))

    def test_a_value_outside_0_to_100_is_refused(self):
        self.keep(self.KEPT)
        for args in (("101", "9"), ("30", "101"), ("-1", "9")):
            self.refused(*args, says="0 to 100")

    def test_a_value_below_this_weeks_last_reading_is_refused(self):
        self.keep(self.KEPT)
        for args in (("19", "8"), ("20", "7")):
            self.refused(*args, says="below this week's last reading (20% and 8%, at 2026-03-08 18:30 UTC)")

    def test_a_file_that_does_not_read_is_refused_and_left_as_it_was(self):
        self.keep("{")
        self.refused("30", "9", says=f"{self.file} ")


class NotWritten(Kept):
    """Fix round 1, F9: a readings file that cannot be written is one refusal line, and nothing is left behind."""

    def refused_with_nothing_left(self):
        before = self.file.read_bytes()
        rc, out, err = self.team("reading", "31", "8")
        self.assertEqual((rc, out, len(err.splitlines())), (1, "", 1), err)
        self.assertIn(f"bakehouse team reading: {self.file} cannot be written (", err)
        self.assertTrue(err.endswith("); nothing is written\n"), err)
        self.assertEqual(self.file.read_bytes(), before)
        self.assertEqual(os.listdir(self.machine), [self.file.name])

    @unittest.skipIf(os.geteuid() == 0, "root writes through a file's mode")
    def test_a_folder_or_a_file_that_cannot_be_written(self):
        for path, mode in ((self.machine, 0o500), (self.file, 0o400)):
            with self.subTest(path=path.name):
                self.keep(self.KEPT)
                was = path.stat().st_mode
                path.chmod(mode)
                try:
                    self.refused_with_nothing_left()
                finally:
                    path.chmod(was)

    def test_a_write_that_stops_half_way(self):
        self.keep(self.KEPT)

        def half(path, text, **kw):
            path.write_bytes(text[:20].encode())
            raise OSError(28, "No space left on device")

        with mock.patch.object(Path, "write_text", autospec=True, side_effect=half):
            self.refused_with_nothing_left()


class Percents(Kept):
    """Expected (8) and (9), one test for each row of the case table, and the readings' part of (11). Every rate here
    is 1,000 of weight a point, and today weighs 6,300: 4,000 the PM's, all Fable's, and 2,300 its engineer's."""

    LINE = ("Your weekly bar now, by this measure: all models about {}%, Fable about {}% (your last reading, "
            "2026-03-08 18:30 UTC: {}% and {}%; resets 2026-03-12 09:00 UTC).")
    LAST_WEEK = [reading("2026-02-26T09:00", 0, 0), reading("2026-03-04T09:00", 10, 4)]

    def setUp(self):
        super().setUp()
        self.pm(line("a", (500, 0, 0, 0), model=FABLE, at="10:00:00"),
                line("b", (625, 0, 0, 0), model=FABLE, day="2026-03-06"),  # this week, before its last reading
                line("c", (500, 0, 0, 0), model=FABLE, day="2026-03-01"))  # last week
        self.agent("1", line("d", (575, 0, 0, 0), model=OPUS, at="10:00:00"),
                   line("e", (3750, 0, 0, 0), model=OPUS, day="2026-03-07"),
                   line("f", (1500, 0, 0, 0), model=OPUS, day="2026-03-02"))

    def week(self, all_, fable, before=()):
        self.keep({**self.KEPT, "readings": [*before, reading("2026-03-05T09:00", 0, 0),
                                             reading("2026-03-08T18:30", all_, fable)]})

    def check(self, cells, *after):
        """The percent cells of the PM, its engineer and the whole, and the lines after the table."""
        got = self.rows()
        self.assertEqual([got[k][2] for k in ("PM", "Engineer", "**All**")], cells)
        rc, out, err = self.team()
        self.assertEqual((rc, err), (0, ""))
        self.assertEqual(out.split("\n\n")[1].splitlines(), list(after))

    NONE = ["not measured", "not measured", "**not measured**"]
    RATED = ["4.0%", "2.3%", "**6.3%**"]

    def test_no_such_file(self):
        self.check(self.NONE, "The percent of your week is not measured: two readings of the weekly bar are needed, "
                              "added with `bakehouse team reading <all> <fable>`.")

    def test_a_file_that_cannot_be_read_or_does_not_hold_the_form(self):
        self.keep("{")
        self.check(self.NONE, f"problem: {self.file} cannot be read (JSONDecodeError)")
        for bad in ([], {**self.KEPT, "resets": "Thursday"}, {**self.KEPT, "last_reset": "2026-3-5T09:00"},
                    {**self.KEPT, "readings": [{"at": "2026-03-05T09:00", "all": 0}]},
                    {**self.KEPT, "readings": [reading("2026-03-05T09:00", 0, 101)]}):
            self.keep(bad)
            self.check(self.NONE, f"problem: {self.file} does not hold last_reset, resets and readings, each reading "
                                  "with at, all and fable (times as YYYY-MM-DDTHH:MM, percents whole and 0 to 100)")

    def test_this_week_moved_5_points_or_more_on_both_bars(self):
        self.week(20, 5, before=[reading("2026-02-26T09:00", 0, 0), reading("2026-03-04T09:00", 90, 90)])
        self.check(self.RATED, self.LINE.format(26, 9, 20, 5))

    def test_this_week_moved_less_and_last_week_moved_on_both_bars(self):
        self.week(20, 4, before=self.LAST_WEEK)
        self.check(self.RATED, self.LINE.format(26, 8, 20, 4),
                   "The rate is last week's: this week's readings have not yet moved 5 points on both bars.")

    def test_this_weeks_rate_needs_5_points_on_the_all_models_bar_too(self):
        self.week(4, 5, before=self.LAST_WEEK)  # Fable moved 5, all models 4
        self.check(self.RATED, self.LINE.format(10, 9, 4, 5),
                   "The rate is last week's: this week's readings have not yet moved 5 points on both bars.")

    def test_last_weeks_rate_needs_a_move_of_1_point_or_more_on_both_bars(self):
        start = reading("2026-02-26T09:00", 0, 0)
        self.week(20, 4, before=[start, reading("2026-03-04T09:00", 1, 1)])  # 10,000 and 4,000 of weight a point
        self.check(["0.4%", "0.2%", "**0.6%**"], self.LINE.format(21, 5, 20, 4),
                   "The rate is last week's: this week's readings have not yet moved 5 points on both bars.")
        for all_, fable in ((10, 0), (0, 4)):  # one bar did not move
            self.week(20, 4, before=[start, reading("2026-03-04T09:00", all_, fable)])
            self.check(self.NONE, "The percent of your week is not measured: no two readings of this week lie 5 points "
                                  "apart on both bars (so far 20 and 4), and last week's give no rate; add a later one "
                                  "with `bakehouse team reading <all> <fable>`.")

    def test_neither_week_gives_a_rate(self):
        for before in ((), [reading("2026-02-26T09:00", 0, 4), reading("2026-03-04T09:00", 10, 4)],
                       [reading("2026-02-19T09:00", 0, 0), reading("2026-02-25T09:00", 90, 90)]):
            self.week(20, 4, before=before)
            self.check(self.NONE, "The percent of your week is not measured: no two readings of this week lie 5 points "
                                  "apart on both bars (so far 20 and 4), and last week's give no rate; add a later one "
                                  "with `bakehouse team reading <all> <fable>`.")

    def test_a_week_with_no_calls_here_between_its_readings_gives_no_rate(self):
        self.week(20, 5)
        self.pm(line("a", (500, 0, 0, 0), model=FABLE, at="10:00:00"))
        self.check(self.NONE, "The percent of your week is not measured: this computer has no calls, or none of Fable, "
                              "between the two readings the rate would rest on; add a later one with `bakehouse team "
                              "reading <all> <fable>`.")

    def test_after_a_reset_the_bar_starts_again_from_0_at_last_weeks_rate(self):
        self.keep({"last_reset": "2026-02-26T09:00", "resets": "2026-03-05T09:00", "readings": self.LAST_WEEK})
        self.assertEqual(self.rows()["PM"][2], "4.0%")
        self.assertIn("all models about 26%, Fable about 9% (the bar went back to 0 at the reset, 2026-03-05 09:00 "
                      "UTC, and there is no reading since; resets 2026-03-12 09:00 UTC).", self.team()[1])
        self.assertEqual(self.kept()["resets"], "2026-03-05T09:00")

    def test_a_reading_of_0_and_0_made_after_the_reset_is_named_as_the_owners(self):
        self.week(0, 0, before=self.LAST_WEEK)
        self.assertIn("(your last reading, 2026-03-08 18:30 UTC: 0% and 0%; resets", self.team()[1])

    def test_table_only_prints_the_table_alone(self):
        self.week(20, 5)
        self.assertEqual(self.team("--table-only")[1].splitlines(), self.team()[1].split("\n\n")[0].splitlines())

    def test_a_record_changed_since_the_fitting_weeks_first_reading_is_opened_and_one_before_it_is_not(self):
        self.week(20, 4, before=self.LAST_WEEK)
        old, new = self.other(line("g"), name="old"), self.other(line("h"), name="new")
        first = datetime(2026, 2, 26, 9, tzinfo=timezone.utc).timestamp()
        os.utime(old, (first - 1, first - 1))
        os.utime(new, (first, first))
        with mock.patch.object(bu, "calls", side_effect=bu.calls) as calls:
            self.team()
        self.assertEqual({c.args[0].name for c in calls.call_args_list}, {"s1.jsonl", "agent-1.jsonl", "new.jsonl"})


class Board(Home):
    """Expected (10)."""

    def test_the_template_reads_as_a_good_board_and_prints_the_commands_lines(self):
        self.pm(line("a", day=datetime.now(timezone.utc).strftime("%Y-%m-%d")))
        b = bb.read(TESTS.parents[1] / "templates" / "boards" / "team.md")
        self.assertEqual((b["problems"], b["source"], b["from"], b["shown"]), ([], "command", "team", "on demand"))
        project = SimpleNamespace(root=self.home, records=self.home / "records")
        want = subprocess.run([sys.executable, str(BAKEHOUSE), "team", "--repo", str(self.home)], capture_output=True,
                              text=True).stdout.splitlines()
        self.assertIn("| PM | loaf-1 | 1 step |", "".join(want))
        d = bb.data(b, project)
        self.assertEqual((d["output"], d["note"]), (want, None))
        self.assertEqual(bb.beat_lines(d), ["Team", *want])
        self.assertIn(f"    {want[0]}\n", bb.render(d))

    def test_the_board_runs_the_command_with_the_projects_folder_as_repo(self):
        b = bb.read(TESTS.parents[1] / "templates" / "boards" / "team.md")
        project = SimpleNamespace(root=self.home / "bakery", records=self.home / "records")
        done = subprocess.CompletedProcess([], 0, "a line\n", "")
        with mock.patch.object(bb.subprocess, "run", return_value=done) as run:
            bb.data(b, project)
        self.assertEqual(run.call_args.args[0][-3:], ["team", "--repo", str(project.root)])

    def test_the_problem_line_of_a_from_that_names_no_command_lists_the_six(self):
        text = (TESTS.parents[1] / "templates" / "boards" / "team.md").read_text(encoding="utf-8")
        path = self.home / "team.md"
        path.write_text(text.replace("from: team\n", "from: oven\n"), encoding="utf-8")
        self.assertEqual(bb.read(path)["problems"], [
            "`from: oven` is not a command a board may name (spend status, spend report, spend orders, status, usage, "
            "team, count <name>); nothing runs"])


class Words(unittest.TestCase):
    """Expected (12)."""

    def test_the_docs_name_the_command_the_reading_and_that_the_percent_is_a_fit(self):
        for doc in ("docs/PROJECT-TEAM.md", "skills/pm/SKILL.md"):
            got = " ".join((TESTS.parents[1] / doc).read_text(encoding="utf-8").split())
            for x in ("`bakehouse team", "`bakehouse team reading <all> <fable>", "is a fit for this computer"):
                self.assertIn(x, got, doc)


if __name__ == "__main__":
    unittest.main()
