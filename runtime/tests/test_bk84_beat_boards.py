"""Tests for BK84, boards on the beat: a board whose header says `shown: every <N> loops` is printed by the beat at
each loop that N divides. Here: the form and the one function that reads it, the time limit and the session id of a
command's run, and the lines the beat prints (runtime/bakehouse_board.py); the frame's group of boards on the beat
(runtime/bakehouse_frame.py); and the pure function that says which boards are due (runtime/prompt-beat.py). Standard
library only; nothing outside a temporary folder is read or written."""

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))
sys.path.insert(0, str(TESTS.parent))
import bakehouse_board as bb  # noqa: E402
import bakehouse_frame as bf  # noqa: E402
import test_bk83_prompt_beat as pb  # noqa: E402
import test_board as tb  # noqa: E402
import test_run_folders as rf  # noqa: E402

NOW, GOOD, board = tb.NOW, tb.GOOD, tb.board


class Form(tb.Folder):
    """Expected (1): the third form of `shown:`, and beat_loops, the one place it is read."""

    def test_every_n_loops_is_no_problem_and_gives_n(self):
        for n in (1, 10, 999):
            b = self.read(board(shown=f"every {n} loops"))
            self.assertEqual((b["problems"], bb.beat_loops(b)), ([], n))

    def test_any_other_value_is_the_problem_it_is_today_and_the_sentence_names_the_third_form(self):
        for value in ("every 0 loops", "every 1000 loops", "every 010 loops", "every ten loops", "every <N> loops",
                      "sometimes"):
            b = self.read(board(shown=value))
            self.assertEqual(b["problems"], [f"`shown: {value}` is not one of every reply, on demand, every <N> loops; "
                                             "the board reads as shown in every reply"])
            self.assertIsNone(bb.beat_loops(b))

    def test_the_two_other_values_and_no_value_give_no_n(self):
        for value in (*bb.SHOWN, None):
            self.assertIsNone(bb.beat_loops(self.read(board(shown=value))))

    def test_a_board_with_a_fault_in_another_header_line_is_still_on_the_beat(self):
        b = self.read(board(shown="every 10 loops", changed="yesterday"))
        self.assertEqual((b["faults"], bb.beat_loops(b)), (1, 10))


class Frame(tb.Folder):
    """Expected (2): the frame's group of boards on the beat."""

    def some(self):
        self.put("queue", GOOD)
        self.put("costs", board(board="costs", shown="every 10 loops").replace("EX-2", "EX-7"))
        self.put("areas", board(board="areas", shown="every 3 loops").replace("EX-2", "EX-8"))
        self.put("old", board(board="old", shown="every 5 loops", state="paused", until="2999-01-01"))

    def test_the_text_names_each_with_its_n_in_one_line_before_any_boards_rows_and_prints_none_of_its_rows(self):
        self.some()
        line = ("\nBoards on the beat (the beat prints each at the loops its number divides): areas every 3 loops, "
                "costs every 10 loops\n")
        for t in (bf.text(self.project, NOW), bf.session_text(self.project, None, NOW)):
            self.assertIn(line, t)
            self.assertLess(t.index(line), t.index("\nBoards in every reply (1)"))
            self.assertEqual([x for x in t.splitlines() if x.startswith("board ")], ["board queue: Queue"])
            self.assertNotIn("EX-7", t)
            self.assertNotIn("EX-8", t)

    def test_the_data_holds_name_and_n_and_a_paused_one_is_among_the_paused(self):
        self.some()
        f = bf.frame(self.project, NOW)
        self.assertEqual(f["onBeat"], [{"name": "areas", "loops": 3}, {"name": "costs", "loops": 10}])
        self.assertEqual(([b["name"] for b in f["boards"]], f["onDemand"], f["paused"]),
                         (["queue"], [], [{"name": "old", "until": "2999-01-01"}]))

    def test_with_no_board_on_the_beat_the_text_is_todays(self):
        self.put("queue", GOOD)
        self.put("stats", board(board="stats", shown="on demand"))
        self.put("old", board(board="old", state="paused", until="2999-01-01"))
        today = """
Boards on demand (`bakehouse board <name>` prints one): stats

Boards paused (each comes back by itself at its time): old until 2999-01-01

Boards in every reply (1), in this order:
""" + bb.text(self.read(), self.project, NOW)
        for t in (bf.text(self.project, NOW), bf.session_text(self.project, None, NOW)):
            self.assertEqual(t.split("\n", 7)[7], today)


TABLE = ["| | # | Item | Waits for |", "|---|---|---|---|", "| ✅ | 1 | EX-1 the first page | - |",
         "| ⏳ | 2 | EX-2 the second page | the review |"]


class Lines(tb.Folder):
    """beat_lines: a board as the beat prints it, from what data() returns (expected (4)); the time limit and the
    session id of rows() and data() (expected (6) and (7)), with a made-up command in the place of `status`."""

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


class BoardsDue(unittest.TestCase):
    """boards_due(loop, boards): expected (3)."""

    def test_a_board_is_due_at_each_loop_its_n_divides(self):
        boards = [("each", 1, "on"), ("tenth", 10, "on"), ("twentieth", 20, "until")]
        self.assertEqual({n: pb.beat.boards_due(n, boards) for n in (1, 10, 19, 20, 40)},
                         {1: ["each"], 10: ["each", "tenth"], 19: ["each"], 20: ["each", "tenth", "twentieth"],
                          40: ["each", "tenth", "twentieth"]})

    def test_a_paused_board_is_not_due(self):
        self.assertEqual(pb.beat.boards_due(10, [("costs", 10, "paused"), ("queue", 10, "on")]), ["queue"])

    def test_with_no_board_none_is_due(self):
        self.assertEqual(pb.beat.boards_due(10, []), [])

    def test_the_names_are_in_name_order(self):
        self.assertEqual(pb.beat.boards_due(2, [("queue", 1, "on"), ("areas", 2, "on"), ("costs", 1, "on")]),
                         ["areas", "costs", "queue"])


class Command(rf.Project):
    """Expected (1) and (2) through the two commands, in a scratch project with a records worktree."""

    def run_it(self, *args):
        (self.records / "boards").mkdir()
        (self.records / "boards" / "queue.md").write_text(board(shown="every 10 loops"), encoding="utf-8")
        p = subprocess.run([sys.executable, str(rf.BAKEHOUSE), *args], cwd=self.repo, capture_output=True, text=True,
                           env=self.env)
        self.assertEqual((p.returncode, p.stderr), (0, ""))
        return p.stdout

    def test_bakehouse_board_prints_the_shown_line_as_written(self):
        self.assertEqual(self.run_it("board"), "queue: on; shown every 10 loops; source records; Queue\n")

    def test_bakehouse_frame_json_has_the_boards_on_the_beat(self):
        d = json.loads(self.run_it("frame", "--json"))
        self.assertEqual((d["onBeat"], d["boards"]), ([{"name": "queue", "loops": 10}], []))


if __name__ == "__main__":
    unittest.main()
