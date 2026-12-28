"""Tests for BK84: the beat reads one schedule, which blocks go to which reader, every how many loops. Here: what a
board gives the beat, the time limit and the session id of a command's run and the lines to print
(runtime/bakehouse_board.py). Standard library only; nothing outside a temporary folder is read or written."""

import os
import subprocess
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))
sys.path.insert(0, str(TESTS.parent))
import bakehouse_board as bb  # noqa: E402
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


if __name__ == "__main__":
    unittest.main()
