"""Tests for BK84: the beat reads one schedule, which blocks go to which reader, every how many loops. Here: what a
board gives the beat, the time limit and the session id of a command's run and the lines to print
(runtime/bakehouse_board.py); the schedule's reader and the pure function that says what is due
(runtime/bakehouse_schedule.py); the hook run as a process against a made-up project (runtime/prompt-beat.py).
Standard library only; nothing outside a temporary folder is read or written."""

import json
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
import test_bk83_prompt_beat as pb  # noqa: E402
import test_board as tb  # noqa: E402
import test_plan as tp  # noqa: E402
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

    def test_a_board_whose_file_cannot_be_read_is_the_one_plain_line_of_render_and_no_table(self):
        path = self.records / "boards" / "bad.md"
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(b"\xff\xfe")
        d = bb.data(bb.read(path), self.project, NOW)
        self.assertEqual(bb.beat_lines(d), [tb.GONE])
        self.assertEqual(bb.render(d), f"board bad: {tb.GONE}")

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
    """The usage command as a board's source (kept by expected (1)), and the usage board of expected (9)."""

    def test_the_template_usage_board_reads_with_no_problem_and_no_fault(self):
        b = bb.read(TEMPLATES / "boards" / "usage.md")
        self.assertEqual((b["problems"], b["faults"], b["source"], b["from"], b["shown"]),
                         ([], 0, "command", "usage", "on demand"))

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


TEMPLATES = TESTS.parent.parent / "templates"
TEMPLATE = (TEMPLATES / "schedule.md").read_text(encoding="utf-8")  # the default schedule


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

    def test_the_default_schedules_five_rows_read_with_no_problem_and_each_has_a_why(self):
        self.assertEqual(self.rows(TEMPLATE), FIVE)
        self.assertTrue(all(bb.cells(x)[4] for x in TEMPLATE.splitlines() if x.startswith("| ")))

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
            self.assertEqual(self.rows(TEMPLATE.replace("1 loop | |", f"1 loop | {state} |"))[0],
                             r("step", until=until))

    def test_a_row_with_a_fault_is_left_out_and_is_one_problem_that_names_the_row_and_the_fault(self):
        name = "its block `{}` is not a name (1 to 32 lower-case letters, digits or hyphens)"
        reader = "its reader `{}` is not one of owner, agent"
        every = "its every `{}` is not `<N> loops`, with N from 1 to 999"
        state = "its state `{}` is not `on` or `paused until <time>`, the time as YYYY-MM-DD or YYYY-MM-DDTHH:MMZ"
        good = next(x for x in TEMPLATE.splitlines() if x.startswith("| road |"))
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


# The hook with made-up commands, its 8 seconds made shorter, one board that raises and one function that raises: what
# the hook's file does when it runs, less its guard, so anything that main lets out is an exit that is not 0 here.
PATCHED = """import importlib, importlib.util, json, sys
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
    module, name = given["broken"].split(".")
    setattr(importlib.import_module(module), name, lambda *a, **k: 1 / 0)
m.main()
"""
KEYS = ["time", "loop", "size", "reason", "characters"]


def lines(*some):
    return "".join(f"{x}\n" for x in some)


def owner(loop, *blocks):
    return f"bakehouse: loop {loop}, for the reply, as it is (the owner's blocks):\n" + "".join(blocks)


def agent(loop, *blocks):
    return f"bakehouse: loop {loop}, for the agent, not for the reply:\n" + "".join(blocks)


def every(n):
    return "every loop" if n == 1 else f"every {n} loops"


def block(name, n, *some):
    return lines(f"{name} ({every(n)}):", *some)


def short(name, n, command=None):
    return (f"{name} ({every(n)}) is not printed here, for room: `bakehouse {command or f'board {name}'}` prints "
            "it\n")


def schedule(*rows):
    return lines("| block | reader | every | state |", "|---|---|---|---|", *(f"| {x} |" for x in rows))


LANES = "problem: schedule.md names lanes, a reserved name: it is not a board that can be scheduled"


class Hook(rf.Project):
    """The hook run as a process: expected (5) to (8). Every run exits 0 (run_hook, patched)."""

    run_hook, prompt, log, seen, seed = (pb.Hook.run_hook, pb.Hook.prompt, pb.Hook.log, pb.Hook.rows, pb.Hook.seed)
    COST = {"spend status": "print('by day'); print('  1,000')"}  # a made-up command in the place of a real one
    USAGE = block("usage", 10, "Usage", "by day", "  1,000")

    def setUp(self):
        super().setUp()
        self.machine, self.plan = self.t / "machine", self.records / "plan.md"
        self.plan.write_text(tp.GOOD, encoding="utf-8")
        (self.records / "boards").mkdir()

    def put(self, name, title="Queue", **over):
        (self.records / "boards" / f"{name}.md").write_text(
            board(board=name, **over).replace("# Queue", f"# {title}"), encoding="utf-8")

    def rows(self, *rows):
        """The schedule file, with these rows."""
        (self.records / "schedule.md").write_text(schedule(*rows), encoding="utf-8")

    def default(self):
        """The default schedule, and a board `usage` that runs the made-up command."""
        (self.records / "schedule.md").write_text(TEMPLATE, encoding="utf-8")
        self.put("usage", title="Usage", source="command", from_="spend status")

    def last(self, loop, out):
        """The loop line, less its time; it holds the loop and the length of the print."""
        line = self.seen()[-1]
        self.assertEqual((line["loop"], line["characters"]), (loop, len(out)))
        self.assertTrue(line.pop("time"))
        return line

    def at(self, loop, ago=60, **more):
        """What the prompt of this loop prints, `ago` seconds after the last one."""
        self.seed(loop - 1, ago)
        out = self.prompt(**more)
        self.last(loop, out)
        return out

    def patched(self, loop, commands=(), seconds=8, raises=None, broken=None, ago=60):
        """As at(), through PATCHED. `commands`: a name and the Python it runs, or a whole argv. `raises`: the board
        whose data() raises; `broken`: <module>.<function>, a function that raises at each call."""
        given = {"seconds": seconds, "raises": raises, "broken": broken, "commands": {
            k: [sys.executable, "-c", v] if isinstance(v, str) else v for k, v in dict(commands).items()}}
        self.seed(loop - 1, ago)
        p = subprocess.run([sys.executable, "-c", PATCHED, str(pb.HOOK), json.dumps(given)], capture_output=True,
                           input=json.dumps({"session_id": pb.SESSION}), text=True, encoding="utf-8", cwd=self.repo,
                           env={**self.env, "CLAUDE_PROJECT_DIR": str(self.repo)})
        self.assertEqual((p.returncode, p.stderr), (0, ""))
        self.last(loop, p.stdout)
        return p.stdout

    def line(self, loop, out, size, reason, own, agents):
        self.assertEqual(self.last(loop, out), {"loop": loop, "size": size, "reason": reason, "characters": len(out),
                                                "owner": own, "agent": agents})

    PLAIN_5 = pb.heading(5, 2, "fifth") + tp.SIZE_2 + "\n"  # what 0.18.79 prints at loop 5

    def test_with_no_schedule_file_a_board_changes_neither_the_print_nor_the_loop_lines_keys(self):
        for boards in (False, True):
            if boards:
                self.put("queue")
                self.put("costs", shown="every 5 loops")
            self.assertEqual(self.at(5), self.PLAIN_5)
            self.assertEqual(list(self.seen()[-1]), KEYS)

    def test_the_default_schedule_at_loops_1_5_10_and_20(self):
        self.default()
        step, road, plan = (block("step", 1, tp.SIZE_1), block("road", 5, tp.SIZE_2), block("plan", 10, tp.SIZE_3))
        for loop, print_, size, own, agents in (
                (1, owner(1, step), 1, ["step"], []),
                (5, owner(5, step) + agent(5, road), 2, ["step"], ["road"]),
                (10, owner(10, plan, self.USAGE), 3, ["plan", "usage"], []),
                (20, owner(20, plan, self.USAGE), 3, ["plan", "usage"], [])):
            with self.subTest(loop=loop):
                out = self.patched(loop, self.COST)
                self.assertEqual(out, print_)
                self.line(loop, out, size, "schedule", own, agents)
                self.assertEqual(list(self.seen()[-1]), [*KEYS, "owner", "agent"])

    def test_after_a_walk_away_every_row_is_due_and_the_reason_is_gap(self):
        self.default()
        out = self.patched(3, self.COST, ago=3600)
        self.assertEqual(out, owner(3, block("plan", 10, tp.SIZE_3), self.USAGE))
        self.line(3, out, 3, "gap", ["plan", "usage"], [])

    def test_a_loop_with_nothing_due_prints_nothing_and_is_counted(self):
        self.rows("plan | owner | 10 loops |")
        out = self.at(9)
        self.assertEqual(out, "")
        self.line(9, out, None, "schedule", [], [])

    def test_a_board_is_printed_as_beat_lines_gives_it_and_each_group_is_in_row_order(self):
        for name in ("queue", "areas", "costs"):
            self.put(name, changed="yesterday" if name == "areas" else "2026-12-24")
        self.rows("queue | agent | 1 loop |", "costs | owner | 2 loops |", "areas | agent | 1 loop |")
        self.assertEqual(self.at(2), owner(2, block("costs", 2, "Queue", *TABLE)) + agent(
            2, block("queue", 1, "Queue", *TABLE), block("areas", 1, "Queue", *TABLE,
                                                         "problem: `changed: yesterday` is not a date (YYYY-MM-DD)")))

    def test_a_paused_row_and_a_board_paused_in_its_own_header_are_not_printed(self):
        self.put("queue")
        self.put("costs", state="paused", until="2999-01-01")
        self.rows("queue | owner | 1 loop | paused until 2999-01-01", "costs | owner | 1 loop |")
        self.assertEqual(self.at(1), "")

    def test_a_row_whose_board_has_no_file_and_each_schedule_problem_are_lines_at_the_end_of_the_agents_group(self):
        self.rows("absent | owner | 1 loop |", "lanes | agent | 1 loop |", *["queue | nobody | 1 loop |"] * 6,
                  "step | owner | 1 loop |", "road | agent | 1 loop |")
        (self.records / "boards" / "lanes.md").write_text("columns: | cost |\n", encoding="utf-8")
        none = ("problem: schedule.md names the board {0}, and there is no board of that name (boards/{0}.md in the "
                "records)")
        self.assertEqual(self.at(1), owner(1, block("step", 1, tp.SIZE_1)) + agent(
            1, block("road", 1, tp.SIZE_2), lines(none.format("absent"), LANES, *(
                f"problem: row {n} of schedule.md is left out: its reader `nobody` is not one of owner, agent"
                for n in range(3, 6)), "3 more problems are not printed: a print shows the first 5")))

    def test_all_problem_lines_of_a_print_are_at_most_5_and_then_one_line_counts_the_rest(self):
        def says(n):
            return f"problem: row {n} of schedule.md is left out: its reader `nobody` is not one of owner, agent"
        more, bad = "{} more problems are not printed: a print shows the first 5", "queue | nobody | 1 loop |"
        for n, end in ((5, []), (6, [more.format(1)])):
            told = lines(*map(says, range(1, 6)), *end)
            self.rows(*[bad] * n, "step | owner | 2 loops |")
            self.assertEqual(self.at(1), agent(1, told))
            self.rows(*[bad] * n)
            self.assertEqual(self.at(5), self.PLAIN_5 + told)
        self.rows(*(f"b{i} | owner | 1 loop |" for i in range(1, 8)))
        self.assertEqual(self.at(1), agent(1, lines(*(
            f"problem: schedule.md names the board b{i}, and there is no board of that name (boards/b{i}.md in the "
            "records)" for i in range(1, 6)), more.format(2))))

    def test_a_row_of_1_loop_is_headed_every_loop_and_a_row_of_2_every_2_loops(self):
        self.rows("step | owner | 1 loop |", "plan | agent | 2 loops |")
        heads = [x for x in self.at(2).splitlines() if x.endswith("):") and x[:4] in ("step", "plan")]
        self.assertEqual(heads, ["step (every loop):", "plan (every 2 loops):"])

    def test_a_row_that_names_lanes_is_told_the_name_cannot_be_scheduled(self):
        self.rows("lanes | owner | 1 loop |")
        self.assertEqual(self.at(1), agent(1, lines(LANES)))

    def test_a_problem_with_nothing_due_is_printed_under_the_agents_heading(self):
        self.rows("queue | nobody | 1 loop |", "step | owner | 2 loops |")
        self.assertEqual(self.at(1), agent(1, "problem: row 1 of schedule.md is left out: its reader `nobody` is not "
                                              "one of owner, agent\n"))

    NO_TABLE = "problem: schedule.md holds no table whose heading names block, reader, every\n"

    def test_a_schedule_that_gives_no_row_prints_the_plan_as_with_no_file_and_then_its_problems(self):
        fault = "problem: row {} of schedule.md is left out: its reader `nobody` is not one of owner, agent\n"
        for text, says in (
                (TEMPLATE.replace("| block | reader | every |", "| Block | Reader | Every |"), self.NO_TABLE),
                (b"\xff\xfe", "problem: schedule.md cannot be read (UnicodeDecodeError)\n"),
                (schedule("step | nobody | 1 loop |", "plan | nobody | 2 loops |"), fault.format(1) + fault.format(2))):
            with self.subTest(says=says):
                (self.records / "schedule.md").write_bytes(text if isinstance(text, bytes) else text.encode("utf-8"))
                self.assertEqual(self.at(5), self.PLAIN_5 + says)
                line = self.seen()[-1]
                self.assertEqual((list(line), line["size"], line["reason"]), (KEYS, 2, "fifth"))

    def test_one_good_row_beside_faulty_rows_is_a_schedule(self):
        self.rows("step | nobody | 1 loop |", "road | owner | 1 loop |")
        out = self.at(5)
        self.assertEqual(out, owner(5, block("road", 1, tp.SIZE_2)) + agent(
            5, "problem: row 1 of schedule.md is left out: its reader `nobody` is not one of owner, agent\n"))
        self.line(5, out, 2, "schedule", ["road"], [])

    def test_a_schedule_that_gives_no_row_keeps_to_6000_and_its_problem_prints_with_a_long_plan_and_with_none(self):
        (self.records / "schedule.md").write_text("", encoding="utf-8")
        self.plan.write_text(tp.GOOD + "".join(f"- a shelf of loaves, row {i}\n" for i in range(400)), encoding="utf-8")
        out = self.at(20)
        self.assertTrue(5900 < len(out) <= 6000, len(out))
        self.assertTrue(out.endswith(f" prints every node)\n{self.NO_TABLE}"), out[-300:])
        self.plan.unlink()
        self.assertEqual(self.at(1), self.NO_TABLE)
        self.assertIsNone(self.seen()[-1]["size"])

    def test_with_no_plan_file_the_plans_blocks_are_left_out_and_the_boards_print(self):
        self.plan.unlink()
        self.put("queue")
        self.rows("step | owner | 1 loop |", "queue | owner | 1 loop |", "plan | agent | 1 loop |")
        out = self.at(1)
        self.assertEqual(out, owner(1, block("queue", 1, "Queue", *TABLE)))
        self.line(1, out, None, "schedule", ["queue"], [])

    def test_a_print_of_6000_characters_holds_the_block_whole_and_at_6001_the_block_is_its_short_line(self):
        self.rows("step | owner | 1 loop |", "queue | owner | 1 loop |")
        step = block("step", 1, tp.SIZE_1)
        self.put("queue", title="x")
        room = 6000 - len(self.at(1)) + 1  # the length of the title that fills the bound
        self.put("queue", title="x" * room)
        whole = self.at(1)
        self.assertEqual((len(whole), whole), (6000, owner(1, step, block("queue", 1, "x" * room, *TABLE))))
        self.put("queue", title="x" * (room + 1))
        out = self.at(1)
        self.assertEqual(out, owner(1, step, short("queue", 1)))
        self.line(1, out, 1, "schedule", ["step"], [])

    def test_a_plan_block_that_does_not_fit_is_a_short_line_that_names_its_size(self):
        self.plan.write_text(tp.GOOD + "".join(f"- a shelf of loaves, row {i}\n" for i in range(400)), encoding="utf-8")
        self.put("queue")
        self.rows("plan | owner | 1 loop |", "queue | owner | 1 loop |")
        out = self.at(1)
        self.assertEqual(out, owner(1, short("plan", 1, "plan --size 3"), block("queue", 1, "Queue", *TABLE)))
        self.line(1, out, None, "schedule", ["queue"], [])

    def test_with_many_blocks_due_the_print_ends_in_print_order_within_6000(self):
        names = [f"b{i:02}" for i in range(1, 81)]
        for name in names:
            self.put(name)
        self.rows(*(f"{name} | owner | 1 loop |" for name in names), "step | agent | 1 loop |")
        out = self.at(1)
        shown = out.count("\n") - 1
        self.assertEqual(out, owner(1, *(short(name, 1) for name in names[:shown])))
        self.assertTrue(6000 - len(short("b01", 1)) < len(out) <= 6000, len(out))

    def test_a_character_the_output_cannot_hold_is_replaced(self):
        self.put("queue")
        self.rows("step | owner | 1 loop |", "queue | owner | 1 loop |")
        table = [x.replace("✅", "?").replace("⏳", "?") for x in TABLE]
        self.assertEqual(self.at(1, PYTHONIOENCODING="ascii"), owner(
            1, block("step", 1, tp.plain(tp.SIZE_1)), block("queue", 1, "Queue", *table)))

    def test_a_block_that_raises_is_one_line_and_hides_no_other_block(self):
        self.put("areas")
        self.put("queue")
        self.rows("step | owner | 1 loop |", "areas | owner | 1 loop |", "queue | owner | 1 loop |")
        step, areas, queue = (block("step", 1, tp.SIZE_1), *(block(x, 1, "Queue", *TABLE) for x in ("areas", "queue")))
        out = self.patched(1, raises="areas")
        self.assertEqual(out, owner(1, step, "areas could not be read (RuntimeError)\n", queue))
        self.line(1, out, 1, "schedule", ["step", "queue"], [])
        self.assertEqual(self.patched(1, broken="bakehouse_plan.lines"),
                         owner(1, "step could not be read (ZeroDivisionError)\n", areas, queue))

    def test_a_raise_while_the_schedule_or_the_boards_are_read_gives_the_print_of_no_schedule(self):
        self.put("queue")
        self.rows("queue | owner | 1 loop |")
        for name in ("bakehouse_schedule.read", "bakehouse_schedule.due", "bakehouse_board.boards",
                     "bakehouse_board.in_force"):
            with self.subTest(raises=name):
                self.assertEqual(self.patched(5, broken=name), self.PLAIN_5)
                self.assertEqual(list(self.seen()[-1]), KEYS)

    def test_the_commands_share_the_seconds_and_with_none_left_a_command_is_not_started(self):
        for name in ("areas", "costs", "queue"):
            self.put(name, source="command", from_="slow")
        self.rows("areas | owner | 1 loop |", "costs | owner | 1 loop |", "queue | agent | 1 loop |")
        out = self.patched(1, {"slow": "import time; time.sleep(1.2); print('a row')"}, seconds=2)
        self.assertEqual(out, owner(1, block("areas", 1, "Queue", "a row"), block(
            "costs", 1, "Queue", "note: `slow` could not be run, or what it printed does not read (TimeoutExpired)"))
            + agent(1, block("queue", 1, "Queue", "note: `slow` was not started: no time was left for it")))

    def test_the_seconds_are_8(self):
        self.assertEqual(pb.beat.BOARD_SECONDS, 8)

    def test_a_command_gets_the_session_id_of_the_hooks_input(self):
        self.put("queue", source="command", from_="who")
        self.rows("queue | owner | 1 loop |")
        out = self.patched(1, {"who": "import os; print(os.environ['CLAUDE_CODE_SESSION_ID'])"})
        self.assertEqual(out, owner(1, block("queue", 1, "Queue", pb.SESSION)))


if __name__ == "__main__":
    unittest.main()
