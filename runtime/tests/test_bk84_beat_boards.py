"""Tests for BK84: the beat reads one schedule, which blocks go to which reader, every how many loops. Here: what a
board gives the beat, the time limit and the session id of a command's run and the lines to print
(runtime/bakehouse_board.py); the schedule's reader and the pure function that says what is due
(runtime/bakehouse_schedule.py). Standard library only; nothing outside a temporary folder is read or written."""

import os
import subprocess
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))
sys.path.insert(0, str(TESTS.parent))
import bakehouse_board as bb  # noqa: E402
import bakehouse_schedule as bs  # noqa: E402
import test_board as tb  # noqa: E402
import test_run_folders as rf  # noqa: E402
import test_usage as tu  # noqa: E402

NOW, board = tb.NOW, tb.board


class Form(tb.Folder):
    """Expected (1): a board does not hold how often it is shown."""

    def test_every_n_loops_is_one_problem_with_the_sentence_of_0_18_79(self):
        b = self.read(board(shown="every 10 loops"))
        self.assertEqual(b["problems"], ["`shown: every 10 loops` is not one of every reply, on demand; the board "
                                         "reads as shown in every reply"])


TABLE = ["| | # | Item | Waits for |", "|---|---|---|---|", "| ✅ | 1 | EX-1 the first page | - |",
         "| ⏳ | 2 | EX-2 the second page | the review |"]


class Lines(tb.Folder):
    """beat_lines: a board as the beat prints it, from what data() returns; the time limit and the session id of
    rows() and data(), with a made-up command in the place of `status` (kept by expected (1))."""

    def data(self, code=None, limit=None, session=None, **over):
        """data() of a board with these header lines; with `code`, of a command board that runs it as Python."""
        if code is None:
            return bb.data(self.read(board(**over)), self.project, NOW, limit=limit, session=session)
        b = self.read(board(source="command", from_="status", **over))
        with mock.patch.dict(bb.COMMANDS, {"status": [sys.executable, "-c", code]}):
            return bb.data(b, self.project, NOW, limit=limit, session=session)

    def test_a_written_board_is_its_title_and_its_table(self):
        self.assertEqual(bb.beat_lines(self.data()), ["Queue", *TABLE])

    def test_a_command_board_is_its_title_and_the_commands_lines(self):
        self.assertEqual(bb.beat_lines(self.data("print('by day'); print(); print('  1,000')")),
                         ["Queue", "by day", "", "  1,000"])

    def test_a_boards_note_is_one_line_after_its_rows(self):
        self.assertEqual(bb.beat_lines(self.data(source="tracker", from_="the tracker")),
                         ["Queue", *TABLE, "note: the PM writes these rows: bakehouse does not fetch a tracker yet"])

    def test_each_problem_is_one_line_at_the_end(self):
        self.assertEqual(bb.beat_lines(self.data(changed="yesterday", words="")),
                         ["Queue", *TABLE, "problem: `words:` is empty",
                          "problem: `changed: yesterday` is not a date (YYYY-MM-DD)"])

    def test_a_command_cut_off_at_the_given_limit_is_one_line_in_place_of_its_rows(self):
        d = self.data("import time; print('a row', flush=True); time.sleep(20)", limit=0.5)
        self.assertEqual(bb.beat_lines(d), ["Queue", "note: `status` could not be run, or what it printed does not "
                                            "read (TimeoutExpired)"])

    def test_a_command_with_no_time_left_is_not_started_and_is_one_line_in_place_of_its_rows(self):
        for limit in (0, -0.1):
            with mock.patch.object(bb.subprocess, "run", side_effect=AssertionError("ran a command")):
                self.assertEqual(bb.beat_lines(self.data("", limit=limit)),
                                 ["Queue", "note: `status` was not started: no time was left for it"])

    def test_a_command_that_ends_with_an_exit_that_is_not_0_is_one_line_in_place_of_its_rows(self):
        d = self.data("import sys; print('half a row'); sys.exit('the ledger is BROKEN')")
        self.assertEqual(bb.beat_lines(d), ["Queue", "note: `status` ended with exit 1: the ledger is BROKEN"])

    def test_the_session_id_is_in_the_commands_environment(self):
        code = "import os; print(os.environ.get('CLAUDE_CODE_SESSION_ID'))"
        with mock.patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ID": "the-shells-own"}):
            self.assertEqual(self.data(code, session="made-up-1")["output"], ["made-up-1"])
            self.assertEqual(self.data(code)["output"], ["the-shells-own"])


class Usage(tb.Folder):
    """The usage command as a board's source (kept by expected (1))."""

    def test_a_usage_board_run_with_a_session_id_gives_the_lines_bakehouse_usage_prints_for_it(self):
        home = Path(self.project.records) / "home"
        record = home / ".claude" / "projects" / "made-up" / "made-up-1.jsonl"
        record.parent.mkdir(parents=True)
        day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        record.write_text(tu.line("a", day=day) + "\n", encoding="utf-8")
        b = self.read(board(source="command", from_="usage", shown="on demand"))
        with mock.patch.dict(os.environ, {"HOME": str(home), "CLAUDE_CODE_SESSION_ID": "the-shells-own"}):
            d = bb.data(b, self.project, NOW, session="made-up-1")
        printed = subprocess.run([sys.executable, str(rf.BAKEHOUSE), "usage"], capture_output=True, text=True, env={
            **os.environ, "HOME": str(home), "CLAUDE_CODE_SESSION_ID": "made-up-1"}).stdout
        self.assertEqual((d["problems"], d["note"], d["output"]), ([], None, printed.splitlines()))
        self.assertIn("the PM session: context now 111 (loaf-1)", printed)


TEMPLATE = """# The schedule

| block | reader | every | state | why |
|---|---|---|---|---|
| step | owner | 1 loop | | where the work is |
| road | agent | 5 loops | | the way ahead |
| plan | owner | 10 loops | | the whole plan |
| plan | agent | 20 loops | | the aim |
| usage | owner | 10 loops | | the cost |
"""


def r(block, reader="owner", every=1, until=None):
    return {"block": block, "reader": reader, "every": every, "until": until}


FIVE = [r("step"), r("road", "agent", 5), r("plan", every=10), r("plan", "agent", 20), r("usage", every=10)]


class Read(tb.Folder):
    """read(project): expected (3)."""

    def get(self, text):
        path = Path(self.project.records) / "schedule.md"
        path.write_bytes(text if isinstance(text, bytes) else text.encode("utf-8"))
        return bs.read(self.project)

    def rows(self, text):
        """The rows of a schedule that reads with no problem."""
        s = self.get(text)
        self.assertEqual((s["present"], s["problems"]), (True, []))
        return s["rows"]

    def test_with_no_file_it_is_not_there_and_there_is_no_row_and_no_problem(self):
        self.assertEqual(bs.read(self.project), {"present": False, "rows": [], "problems": []})

    def test_the_default_schedules_five_rows(self):
        self.assertEqual(self.rows(TEMPLATE), FIVE)

    def test_the_columns_are_in_any_order_and_another_column_and_the_text_around_the_table_are_not_read(self):
        self.assertEqual(self.rows("Words.\n\n| a | block |\n|---|---|\n| 1 | step |\n\n| every | cost | reader | "
                                   "block |\n|---|---|---|---|\n| 3 loops | 9 | agent | areas |\nWords.\n\n"
                                   "| block | reader | every |\n|---|---|---|\n| late | owner | 1 loop |\n"),
                         [r("areas", "agent", 3)])

    def test_the_forms_of_every_and_of_state(self):
        for every, n in (("1 loop", 1), ("1 loops", 1), ("999 loops", 999)):
            self.assertEqual(self.rows(TEMPLATE.replace("1 loop ", every + " "))[0], r("step", every=n))
        day = datetime(2026, 12, 31, tzinfo=timezone.utc)
        for state, until in (("on", None), ("paused until 2026-12-31", day),
                             ("paused until 2026-12-31T14:30Z", day.replace(hour=14, minute=30))):
            self.assertEqual(self.rows(TEMPLATE.replace("1 loop | |", f"1 loop | {state} |"))[0], r("step", until=until))

    def test_a_row_with_a_fault_is_left_out_and_is_one_problem_that_names_the_row_and_the_fault(self):
        name = "its block `{}` is not a name (1 to 32 lower-case letters, digits or hyphens)"
        reader = "its reader `{}` is not one of owner, agent"
        every = "its every `{}` is not `<N> loops`, with N from 1 to 999"
        state = ("its state `{}` is not `on` or `paused until <time>`, the time as YYYY-MM-DD or YYYY-MM-DDTHH:MMZ")
        good = "| road | agent | 5 loops | | the way ahead |"
        for row, says, value in (
                ("| The Road | agent | 5 loops | |", name, "The Road"), ("| | agent | 5 loops | |", name, ""),
                ("| road | everyone | 5 loops | |", reader, "everyone"), ("| road |", reader, ""),
                *((f"| road | agent | {x} | |", every, x) for x in (
                    "0 loops", "1000 loops", "010 loops", "5", "ten loops", "2 loop", "")),
                ("| road | agent | 5 loops | off |", state, "off"),
                ("| road | agent | 5 loops | paused |", state, "paused"),
                ("| road | agent | 5 loops | paused until 2026-13-01 |", state, "paused until 2026-13-01")):
            with self.subTest(row=row):
                s = self.get(TEMPLATE.replace(good, row))
                self.assertEqual(s["rows"], FIVE[:1] + FIVE[2:])
                self.assertEqual(s["problems"], ["row 2 of schedule.md is left out: " + says.format(value)])

    def test_a_file_that_cannot_be_read_gives_no_rows_and_one_problem(self):
        path = Path(self.project.records) / "schedule.md"
        for text, why in ((b"\xff\xfe" + TEMPLATE.encode(), "UnicodeDecodeError"),
                          (TEMPLATE + "x" * 65536, "it is larger than 65,536 bytes")):
            self.assertEqual(self.get(text), {"present": True, "rows": [], "problems": [
                f"schedule.md cannot be read ({why})"]})
        path.unlink()
        path.mkdir()
        self.assertEqual(bs.read(self.project)["problems"], ["schedule.md cannot be read (it is not a regular file)"])

    def test_a_file_with_no_such_table_gives_no_rows_and_one_problem(self):
        for text in ("", TEMPLATE.replace("| every |", "| how often |")):
            self.assertEqual(self.get(text), {"present": True, "rows": [], "problems": [
                "schedule.md holds no table whose heading names block, reader, every"]})


class Due(unittest.TestCase):
    """due(loop, gap, rows, now, away): expected (4)."""

    def due(self, loop, rows, gap=None):
        return [(x["block"], x["reader"]) for x in bs.due(loop, gap, rows, NOW, 3600)]

    def test_a_row_is_due_at_each_loop_its_n_divides_and_the_result_is_in_row_order(self):
        rows = [r("queue", every=10), r("areas"), r("costs", "agent", 5)]
        self.assertEqual({n: self.due(n, rows) for n in (1, 5, 10)}, {
            1: [("areas", "owner")], 5: [("areas", "owner"), ("costs", "agent")],
            10: [("queue", "owner"), ("areas", "owner"), ("costs", "agent")]})

    def test_a_pause_in_force_holds_a_row_and_a_pause_whose_time_has_passed_does_not(self):
        rows = [r("queue", until=NOW + timedelta(seconds=1)), r("areas", until=NOW)]
        for gap in (None, 3600):
            self.assertEqual(self.due(1, rows, gap), [("areas", "owner")])

    def test_a_gap_of_3600_seconds_makes_every_row_due_and_3599_does_not(self):
        rows = [r("queue", every=10), r("areas", "agent", 999)]
        self.assertEqual(self.due(3, rows, 3599), [])
        self.assertEqual(self.due(3, rows, 3600), [("queue", "owner"), ("areas", "agent")])

    def test_the_default_schedule(self):
        step, road, plan, usage = ("step", "owner"), ("road", "agent"), ("plan", "owner"), ("usage", "owner")
        self.assertEqual([self.due(n, FIVE) for n in (1, 5, 10, 20)],
                         [[step], [step, road], [plan, usage], [plan, usage]])
        self.assertEqual(self.due(3, FIVE, 3600), [plan, usage])

    def test_a_block_due_for_both_readers_is_the_owners(self):
        self.assertEqual(self.due(1, [r("queue", "agent"), r("queue"), r("step", "agent"), r("step")]),
                         [("queue", "owner"), ("step", "owner")])

    def test_two_rows_of_one_block_and_reader_give_it_once(self):
        rows = [r("queue", every=2), r("areas"), r("queue", every=3)]
        self.assertEqual(self.due(6, rows), [("queue", "owner"), ("areas", "owner")])
        self.assertEqual(bs.due(3, None, rows, NOW, 3600), rows[1:])

    def test_of_the_plans_blocks_due_for_one_reader_the_largest_size_stays(self):
        for who in bs.READERS:
            rows = [r("road", who), r("plan", who), r("step", who), r("queue", who)]
            self.assertEqual(self.due(1, rows), [("plan", who), ("queue", who)])

    def test_the_agents_plan_block_stays_when_it_is_larger_than_the_owners(self):
        for block, stays in (("step", False), ("road", False), ("plan", True)):
            self.assertEqual(self.due(1, [r(block, "agent"), r("road")]),
                             [(block, "agent")] * stays + [("road", "owner")])


if __name__ == "__main__":
    unittest.main()
