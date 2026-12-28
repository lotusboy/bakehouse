"""Tests for BK84, boards on the beat: a board whose header says `shown: every <N> loops` is printed by the beat at
each loop that N divides. Here: the form and the one function that reads it (runtime/bakehouse_board.py), and the
frame's group of boards on the beat (runtime/bakehouse_frame.py). Standard library only; nothing outside a temporary
folder is read or written."""

import json
import subprocess
import sys
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))
sys.path.insert(0, str(TESTS.parent))
import bakehouse_board as bb  # noqa: E402
import bakehouse_frame as bf  # noqa: E402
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
