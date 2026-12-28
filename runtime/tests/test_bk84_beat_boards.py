"""Tests for BK84, boards on the beat: a board whose header says `shown: every <N> loops` is printed by the beat at
each loop that N divides. Here: the form and the one function that reads it, the time limit and the session id of a
command's run, and the lines the beat prints (runtime/bakehouse_board.py); the frame's group of boards on the beat
(runtime/bakehouse_frame.py); the pure function that says which boards are due, and the hook run as a process against a
made-up project (runtime/prompt-beat.py). Standard library only; nothing outside a temporary folder is read or
written."""

import json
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
import bakehouse_frame as bf  # noqa: E402
import test_bk83_prompt_beat as pb  # noqa: E402
import test_board as tb  # noqa: E402
import test_plan as tp  # noqa: E402
import test_run_folders as rf  # noqa: E402
import test_usage as tu  # noqa: E402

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


class Usage(tb.Folder):
    """Expected (7): the usage command as a board's source."""

    def test_a_usage_board_run_with_a_session_id_gives_the_lines_bakehouse_usage_prints_for_it(self):
        home = Path(self.project.records) / "home"
        record = home / ".claude" / "projects" / "made-up" / "made-up-1.jsonl"
        record.parent.mkdir(parents=True)
        day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        record.write_text(tu.line("a", day=day) + "\n", encoding="utf-8")
        b = self.read(board(source="command", from_="usage", shown="every 10 loops"))
        with mock.patch.dict(os.environ, {"HOME": str(home), "CLAUDE_CODE_SESSION_ID": "the-shells-own"}):
            d = bb.data(b, self.project, NOW, session="made-up-1")
        printed = subprocess.run([sys.executable, str(rf.BAKEHOUSE), "usage"], capture_output=True, text=True, env={
            **os.environ, "HOME": str(home), "CLAUDE_CODE_SESSION_ID": "made-up-1"}).stdout
        self.assertEqual((d["problems"], d["note"], d["output"]), ([], None, printed.splitlines()))
        self.assertIn("the PM session: context now 111 (loaf-1)", printed)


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


# The hook with made-up commands, its 8 seconds made shorter and one board that raises: what the hook's file does when
# it runs, less its guard, so anything that main lets out is an exit that is not 0 here.
PATCHED = """import importlib.util, json, sys
spec = importlib.util.spec_from_file_location("prompt_beat", sys.argv[1])
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
import bakehouse_board as bb
given, data = json.loads(sys.argv[2]), bb.data
def raising(b, *a, **k):
    if b["name"] == given["raises"]:
        raise RuntimeError("made up")
    return data(b, *a, **k)
bb.COMMANDS.update(given["commands"])
bb.data, m.BOARD_SECONDS = raising, given["seconds"]
if given["broken"]:
    setattr(bb, given["broken"], lambda *a: 1 / 0)
m.main()
"""


def title(loop, name, n):
    return f"bakehouse: loop {loop}, the board {name} (every {n} loops); it goes into the reply as it is:\n"


def short(loop, name, n):
    return (f"bakehouse: loop {loop}, the board {name} (every {n} loops) is not printed here, for room: "
            f"`bakehouse board {name}` prints it\n")


def lines(*some):
    return "".join(f"{x}\n" for x in some)


class Hook(rf.Project):
    """The hook run as a process: expected (4), (5) and (6). Every run exits 0 (run_hook, patched)."""

    run_hook, prompt, log, rows, seed = (pb.Hook.run_hook, pb.Hook.prompt, pb.Hook.log, pb.Hook.rows, pb.Hook.seed)

    def setUp(self):
        super().setUp()
        self.machine, self.plan = self.t / "machine", self.records / "plan.md"
        self.plan.write_text(tp.GOOD, encoding="utf-8")
        (self.records / "boards").mkdir()

    def put(self, name, n=10, title="Queue", **over):
        (self.records / "boards" / f"{name}.md").write_text(
            board(board=name, shown=f"every {n} loops", **over).replace("# Queue", f"# {title}"), encoding="utf-8")

    def at(self, loop, **more):
        """What the prompt of this loop prints; its loop line holds the length of the print."""
        self.seed(loop - 1)
        out = self.prompt(**more)
        self.assertEqual((self.rows()[-1]["loop"], self.rows()[-1]["characters"]), (loop, len(out)))
        return out

    def patched(self, loop, commands=(), seconds=8, raises=None, broken=None):
        """As at(), through PATCHED. `commands`: a name and the Python it runs, or a whole argv. `raises`: the board
        whose data() raises; `broken`: the function of runtime/bakehouse_board.py that raises at each call."""
        given = {"seconds": seconds, "raises": raises, "broken": broken, "commands": {
            k: [sys.executable, "-c", v] if isinstance(v, str) else v for k, v in dict(commands).items()}}
        self.seed(loop - 1)
        p = subprocess.run([sys.executable, "-c", PATCHED, str(pb.HOOK), json.dumps(given)], capture_output=True,
                           input=json.dumps({"session_id": pb.SESSION}), text=True, encoding="utf-8", cwd=self.repo,
                           env={**self.env, "CLAUDE_PROJECT_DIR": str(self.repo)})
        self.assertEqual((p.returncode, p.stderr), (0, ""))
        self.assertEqual((self.rows()[-1]["loop"], self.rows()[-1]["characters"]), (loop, len(p.stdout)))
        return p.stdout

    PLAN_10 = pb.heading(10, 2, "fifth") + tp.SIZE_2 + "\n"

    def test_at_a_loop_its_n_divides_each_due_board_follows_the_plan_in_name_order(self):
        self.put("queue", 10)
        self.put("costs", 5, title="Costs", changed="yesterday")
        self.put("other", 3)
        self.assertEqual(self.at(10), self.PLAN_10 + title(10, "costs", 5) + lines(
            "Costs", *TABLE, "problem: `changed: yesterday` is not a date (YYYY-MM-DD)")
            + title(10, "queue", 10) + lines("Queue", *TABLE))
        self.assertEqual(self.rows()[-1]["boards"], ["costs", "queue"])

    def test_at_a_loop_where_no_board_is_due_the_print_and_the_loop_line_are_todays(self):
        self.put("queue", 10)
        self.assertEqual(self.at(9), pb.heading(9, 1, "loop") + tp.SIZE_1 + "\n")
        self.assertEqual(list(self.rows()[-1]), ["time", "loop", "size", "reason", "characters"])

    def test_a_paused_board_is_not_printed(self):
        self.put("queue", 10, state="paused", until="2999-01-01")
        self.assertEqual(self.at(10), self.PLAN_10)
        self.assertNotIn("boards", self.rows()[-1])

    def test_a_print_of_6000_characters_holds_the_board_whole_and_at_6001_the_board_is_its_short_line(self):
        self.put("queue", title="x")
        room = 6000 - len(self.at(10)) + 1  # the length of the title that fills the bound
        self.put("queue", title="x" * room)
        whole = self.at(10)
        self.assertEqual(whole, self.PLAN_10 + title(10, "queue", 10) + lines("x" * room, *TABLE))
        self.assertEqual(len(whole), 6000)
        self.put("queue", title="x" * (room + 1))
        self.assertEqual(self.at(10), self.PLAN_10 + short(10, "queue", 10))

    def test_a_board_prints_whole_when_the_room_also_holds_the_short_line_of_each_later_board(self):
        self.put("queue")
        self.put("costs", title="x")
        later, small = short(10, "queue", 10), title(10, "queue", 10) + lines("Queue", *TABLE)
        room = 6000 - len(self.at(10)) + len(small) - len(later) + 1
        self.put("costs", title="x" * room)
        whole = self.at(10)
        self.assertEqual((len(whole), whole[-len(later):]), (6000, later))
        self.put("costs", title="x" * (room + 1))
        self.assertEqual(self.at(10), self.PLAN_10 + short(10, "costs", 10) + small)

    def test_with_60_boards_due_the_plan_is_cut_to_3000_and_the_print_stays_within_6000(self):
        self.plan.write_text(tp.GOOD + "".join(f"- a shelf of loaves, row {i}\n" for i in range(400)), encoding="utf-8")
        names = [f"b{i:02}" for i in range(1, 61)]
        for name in names:
            self.put(name)
        out = self.at(20)
        plan, says, boards = out.partition(
            "(cut at 3,000 characters, at a line end: `bakehouse plan --size 3` prints every node)\n")
        self.assertTrue(2900 < len(plan + says) <= 3000, len(plan + says))
        shown = boards.count("\n")
        self.assertEqual(boards, "".join(short(20, name, 10) for name in names[:shown]))
        self.assertTrue(6000 - len(short(20, "b01", 10)) < len(out) <= 6000, len(out))
        self.assertEqual(self.rows()[-1]["boards"], names)

    def test_a_character_the_output_cannot_hold_is_replaced_in_a_boards_lines(self):
        self.put("queue")
        table = [x.replace("✅", "?").replace("⏳", "?") for x in TABLE]
        self.assertEqual(self.at(10, PYTHONIOENCODING="ascii"),
                         tp.plain(self.PLAN_10) + title(10, "queue", 10) + lines("Queue", *table))

    def test_a_board_that_raises_is_one_line_and_the_plan_and_the_other_boards_print(self):
        for name in ("areas", "costs", "queue"):
            self.put(name)
        self.assertEqual(self.patched(10, raises="costs"), self.PLAN_10 + title(10, "areas", 10) + lines(
            "Queue", *TABLE) + "bakehouse: loop 10, the board costs (every 10 loops) could not be read (RuntimeError)\n"
            + title(10, "queue", 10) + lines("Queue", *TABLE))

    def test_when_reading_the_boards_or_their_states_raises_the_print_and_the_loop_line_are_todays(self):
        self.put("queue")
        for name in ("boards", "beat_loops", "in_force"):
            with self.subTest(raises=name):
                self.assertEqual(self.patched(10, broken=name), self.PLAN_10)
                self.assertEqual(list(self.rows()[-1]), ["time", "loop", "size", "reason", "characters"])

    def test_with_no_plan_file_the_due_boards_print_and_the_loop_line_has_no_size_and_no_reason(self):
        self.plan.unlink()
        self.put("queue")
        self.assertEqual(self.at(10), title(10, "queue", 10) + lines("Queue", *TABLE))
        r = self.rows()[-1]
        self.assertEqual((r["size"], r["reason"], r["boards"]), (None, None, ["queue"]))

    def test_a_paused_board_and_no_plan_file_print_nothing_and_the_loop_counts(self):
        self.plan.unlink()
        self.put("queue", state="paused", until="2999-01-01")
        self.assertEqual(self.at(10), "")

    def test_with_no_plan_file_and_no_board_on_the_beat_nothing_is_printed_or_written(self):
        self.plan.unlink()
        (self.records / "boards" / "queue.md").write_text(GOOD, encoding="utf-8")
        self.assertEqual(self.prompt(), "")
        self.assertFalse(self.log().exists())

    def test_the_commands_share_the_seconds_and_with_none_left_a_command_is_not_started(self):
        for name in ("areas", "costs", "queue"):
            self.put(name, source="command", from_="slow")
        out = self.patched(10, {"slow": "import time; time.sleep(1.2); print('a row')"}, seconds=2)
        self.assertEqual(out, self.PLAN_10 + title(10, "areas", 10) + lines("Queue", "a row")
                         + title(10, "costs", 10) + lines("Queue", "note: `slow` could not be run, or what it printed "
                                                          "does not read (TimeoutExpired)")
                         + title(10, "queue", 10) + lines("Queue", "note: `slow` was not started: no time was left "
                                                          "for it"))

    def test_the_seconds_are_8(self):
        self.assertEqual(pb.beat.BOARD_SECONDS, 8)

    def test_a_command_that_cannot_be_run_or_ends_with_an_exit_that_is_not_0_is_one_line(self):
        self.put("areas", source="command", from_="absent")
        self.put("costs", source="command", from_="fails")
        out = self.patched(10, {"absent": [str(self.t / "no-such-command")],
                                "fails": "import sys; print('half'); sys.exit('BROKEN')"})
        self.assertEqual(out, self.PLAN_10 + title(10, "areas", 10) + lines(
            "Queue", "note: `absent` could not be run, or what it printed does not read (FileNotFoundError)")
            + title(10, "costs", 10) + lines("Queue", "note: `fails` ended with exit 1: BROKEN"))

    def test_a_command_gets_the_session_id_of_the_hooks_input(self):
        self.put("queue", source="command", from_="who")
        out = self.patched(10, {"who": "import os; print(os.environ['CLAUDE_CODE_SESSION_ID'])"})
        self.assertEqual(out, self.PLAN_10 + title(10, "queue", 10) + lines("Queue", pb.SESSION))


if __name__ == "__main__":
    unittest.main()
