"""Tests for BK90: the owner's rule and more than one measure in the plan, and a number that code counts at each print.
The binding's `counts` names the project's own programs (runtime/bakehouse_counts.py, the one reader and runner); a
board shows what one prints (runtime/bakehouse_board.py); a measure of the plan carries the number one gives
(runtime/bakehouse_plan.py, runtime/prompt-beat.py). Standard library only; every program a test runs is made up, and
nothing outside a temporary folder is read or written."""

import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))
sys.path.insert(0, str(TESTS.parent))
import bakehouse_board as bb  # noqa: E402
import bakehouse_counts as bc  # noqa: E402
import bakehouse_plan as bp  # noqa: E402
import test_bk83_prompt_beat as pb  # noqa: E402
import test_bk84_beat_boards as beats  # noqa: E402
import test_board as tb  # noqa: E402
import test_run_folders as rf  # noqa: E402


def py(code, *args):
    """A count's entry in the binding: a command that runs `code` as Python."""
    return {"command": [sys.executable, "-c", code, *args]}


def alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


# a count that starts a second program, which holds the count's output open, and outlives its limit
SECOND = """import subprocess, sys, time
p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'])
open('second.pid', 'w').write(str(p.pid))
time.sleep(30)
"""


class Folder(unittest.TestCase):
    """A scratch project: a root, its binding and a records folder; no git."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        t = Path(tmp.name).resolve()
        self.root, self.records = t / "repo", t / "records"
        (self.root / ".team").mkdir(parents=True)
        (self.records / "boards").mkdir(parents=True)
        self.project = SimpleNamespace(root=self.root, records=self.records, binding=self.root / ".team/binding.json")

    def bind(self, **counts):
        self.project.binding.write_text(json.dumps({"counts": counts}), encoding="utf-8")


class Run(Folder):
    """Expected (1) and (2)."""

    def count(self, code, *args, left=None):
        self.bind(ovens=py(code, *args))
        return bc.counter(self.project, left)("ovens")

    def test_it_gives_the_lines_the_named_command_prints(self):
        self.assertEqual(self.count("print(41); print('of 60')"), (["41", "of 60"], None))

    def test_no_shell_reads_the_command(self):
        self.assertEqual(self.count("import sys; print(sys.argv[1])", "$HOME; echo two"), (["$HOME; echo two"], None))

    def test_the_projects_root_is_its_folder(self):
        self.assertEqual(self.count("import os; print(os.getcwd())"), ([str(self.root)], None))

    def test_nothing_is_on_its_input(self):
        self.assertEqual(self.count("import sys; print(repr(sys.stdin.read()))"), (["''"], None))

    def test_at_the_time_it_is_given_it_ends_with_every_program_it_started(self):
        start = time.monotonic()
        got = self.count(SECOND, left=lambda: 1)
        self.assertLess(time.monotonic() - start, 10)
        self.assertEqual(got, (None, "it ran out of time"))
        pid = int((self.root / "second.pid").read_text())
        for _ in range(100):  # the system takes a moment to clear a program that was ended
            if not alive(pid):
                break
            time.sleep(0.05)
        self.assertFalse(alive(pid))

    def test_it_has_at_most_30_seconds_whatever_time_it_is_given(self):
        self.assertEqual(bc.TIMEOUT, 30)
        with mock.patch.object(bc, "TIMEOUT", 0.5):
            for left in (None, lambda: 100):
                self.assertEqual(self.count("import time; time.sleep(20)", left=left), (None, "it ran out of time"))

    def test_with_no_time_left_it_is_not_started(self):
        with mock.patch.object(bc.subprocess, "Popen", side_effect=AssertionError("ran a count")):
            self.assertEqual(self.count("pass", left=lambda: 0), (None, "no time was left for it"))

    def test_a_count_that_gives_no_number_is_one_line_that_says_why_and_never_raises(self):
        no = "the binding holds no count `ovens` that reads"
        for entry, why in ((py("import sys; print(7); sys.exit('the oven is cold\\nmore')"),
                            "it ended with exit 1: the oven is cold"),
                           (py("import sys; sys.exit(3)"), "it ended with exit 3"),
                           ({"command": ["/Users/Bob/no-such-program"]}, "it could not be started (FileNotFoundError)"),
                           ({"command": ["a\0b"]}, "it could not be started (ValueError)"),
                           (py("import sys; sys.stdout.buffer.write(bytes([255]))"),
                            "what it printed does not read (UnicodeDecodeError)"),
                           ({"command": "count.sh"}, no), ({"command": []}, no), ({"command": ["a", " "]}, no),
                           ([sys.executable], no), (None, no)):
            with self.subTest(entry=entry):
                self.bind(**({} if entry is None else {"ovens": entry}))
                self.assertEqual(bc.counter(self.project)("ovens"), (None, why))

    def test_a_binding_that_does_not_read_is_one_reason_in_words(self):
        for text, why in (("{", "JSONDecodeError"), ("[" * 100000, "RecursionError"), (None, "not a file")):
            with self.subTest(why=why):
                self.project.binding.unlink(missing_ok=True)
                if text:
                    self.project.binding.write_text(text, encoding="utf-8")
                self.assertEqual(bc.counter(self.project)("ovens"), (None, f"the binding cannot be read ({why})"))

    def test_a_name_that_is_not_in_a_boards_form_is_no_count(self):
        self.bind(Ovens=py("print(1)"))
        self.assertEqual(bc.counter(self.project)("Ovens"), (None, "the binding holds no count `Ovens` that reads"))

    def test_in_one_print_a_name_runs_once(self):
        self.bind(ovens=py("open('runs', 'a').write('x'); print(2)"))
        count = bc.counter(self.project)
        self.assertEqual([count("ovens"), count("ovens")], [(["2"], None)] * 2)
        self.assertEqual((self.root / "runs").read_text(), "x")


class Board(Folder):
    """Expected (3): a board with `from: count <name>`."""

    def put_board(self, **over):
        path = self.records / "boards" / "queue.md"
        path.write_text(tb.board(source="command", from_="count ovens", **over), encoding="utf-8")
        return bb.read(path)

    def test_it_shows_what_the_count_prints_as_the_other_command_boards_do(self):
        self.bind(ovens=py("print('two ovens'); print('  41 of 60')"))
        d = bb.data(self.put_board(), self.project)
        self.assertEqual((d["output"], d["note"], d["problems"]), (["two ovens", "  41 of 60"], None, []))
        self.assertEqual(bb.beat_lines(d), ["Queue", "two ovens", "  41 of 60"])
        self.assertIn("  rows (what `count ovens` prints):\n    two ovens\n      41 of 60", bb.render(d))

    def test_a_count_that_fails_is_one_line_in_place_of_its_rows(self):
        self.bind(ovens=py("import sys; print('half'); sys.exit('cold')"))
        self.assertEqual(bb.beat_lines(bb.data(self.put_board(), self.project)),
                         ["Queue", "note: `count ovens`: it ended with exit 1: cold"])

    def test_a_name_the_binding_does_not_hold_is_a_problem_line_and_nothing_runs(self):
        self.bind(loaves=py("print(1)"))
        b = self.put_board()
        with mock.patch.object(bc.subprocess, "Popen", side_effect=AssertionError("ran a count")):
            for fetch in (True, False):
                d = bb.data(b, self.project, fetch=fetch)
                self.assertEqual((d["output"], d["note"], d["problems"]),
                                 (None, None, ["`from: count ovens`: the binding holds no count `ovens` that reads; "
                                               "nothing runs"]))

    def test_with_no_command_run_it_is_named_and_not_run(self):
        self.bind(ovens=py("print(1)"))
        b = self.put_board()
        with mock.patch.object(bc.subprocess, "Popen", side_effect=AssertionError("ran a count")):
            d = bb.data(b, self.project, fetch=False)
        self.assertEqual((d["note"], d["problems"]),
                         ("`bakehouse board queue` prints its rows (what `count ovens` prints)", []))

def head(*lines):
    """A plan with these header lines and one node."""
    return "".join(f"{x}\n" for x in ("aim: bread by six", *lines, "## Tree", "- the ovens <- in hand"))


def numbers(**of):
    """A count's function for a view, made up: the names it holds print their lines, any other fails."""
    return lambda name: (of[name], None) if name in of else (None, f"no {name} here")


class Plan(Folder):
    """Expected (4) to (6): the rule and the measures of plan.md, and the case table."""

    def view(self, *lines, size=1, count=None):
        """The print's lines from the rule to the tree's first line, for a plan with these header lines."""
        (self.records / "plan.md").write_text(head(*lines), encoding="utf-8")
        got = bp.text(self.project, size, count=count).split("\n")
        self.assertTrue(got[0].startswith("aim: bread by six ("), got[0])
        return got[1:next(i for i, x in enumerate(got) if x.startswith("└─ "))]

    def test_the_rule_is_printed_as_written_after_the_aim_at_every_size_and_at_a_session_start(self):
        lines = ("measure: 41", "rule: say BOTH numbers, *each* time: 41 & 60")
        for size in bp.SIZES:
            self.assertEqual(self.view(*lines, size=size),
                             ["rule: say BOTH numbers, *each* time: 41 & 60", "measure: 41 (date not named)"])
        self.assertIn("\nrule: say BOTH numbers, *each* time: 41 & 60\n", bp.session_text(self.project))

    def test_up_to_5_measures_are_each_printed_in_file_order(self):
        self.assertEqual(self.view(*(f"measure: m{i}" for i in range(1, 6))),
                         [f"measure: m{i} (date not named)" for i in range(1, 6)])

    def test_each_line_of_a_measure_belongs_to_the_one_above_or_to_the_first(self):
        self.assertEqual(
            self.view("done: all 60", "measure: loaves", "measured: 2026-03-09", "measure: rolls", "count: rolls",
                      "done: all 90", count=numbers(rolls=["12"])),
            ["measure: loaves (2026-03-09); done when all 60", "measure: rolls: 12 (counted now); done when all 90"])

    def test_a_sixth_measure_is_a_problem_line_and_its_lines_are_not_read(self):
        got = self.view(*(f"measure: m{i}" for i in range(1, 7)), "measured: 2026-03-09", "done: never")
        self.assertEqual(got, [f"measure: m{i} (date not named)" for i in range(1, 6)])
        self.assertEqual(bp.tree(self.project)["problems"],
                         ["line 7: a plan takes up to 5 `measure:` lines, so this one and the `measured:`, `done:` and "
                          "`count:` lines under it are not read"])

    def test_a_count_or_done_of_a_measure_with_no_words_is_one_problem_line(self):
        said = ("measure {} has a `count:` or `done:` line and no words on a `measure:` line, so it reads as not named "
                "and neither line is used")
        for lines, at in ((("count: c",), 1), (("done: hot",), 1), (("measure:", "count: c", "done: hot"), 1),
                          (("measure: a", "measure:", "done: hot"), 2)):
            with self.subTest(lines=lines):
                self.assertIn("measure: not named", self.view(*lines))
                self.assertEqual(bp.tree(self.project)["problems"], [said.format(at)])
        self.view("measure:", "measured: 2026-03-09")
        self.assertEqual(bp.tree(self.project)["problems"], [])

    def test_an_empty_measure_line_is_one_of_the_measures(self):
        self.assertEqual(self.view("measure:", "measure: 41"), ["measure: not named", "measure: 41 (date not named)"])
        self.assertEqual(bp.tree(self.project)["problems"], [])

    def test_row_1_a_count_that_gives_a_number_prints_its_first_line_as_counted_now(self):
        count = numbers(loaves=["9" * 250, "more"], rolls=["  41 of 60 ", "more"])
        self.assertEqual(self.view("measure: loaves", "count: loaves", "measure: rolls", "count: rolls",
                                   "measured: 2026-03-09", "done: all 60", count=count),
                         [f"measure: loaves: {'9' * 200} (counted now)",
                          "measure: rolls: 41 of 60 (counted now); done when all 60"])

    def test_row_2_a_count_that_gives_no_number_says_why(self):
        self.bind(cold=py("import sys; sys.exit('the oven is cold')"), slow=py("import time; time.sleep(20)"),
                  quiet=py("pass"))
        lines = [x for name in ("cold", "slow", "gone", "quiet")
                 for x in (f"measure: {name}", f"count: {name}", "done: hot")]
        with mock.patch.object(bc, "TIMEOUT", 1):
            got = self.view(*lines, count=bc.counter(self.project))
        self.assertEqual(got, [f"measure: {name}: not counted ({why}); done when hot" for name, why in (
            ("cold", "it ended with exit 1: the oven is cold"), ("slow", "it ran out of time"),
            ("gone", "the binding holds no count `gone` that reads"), ("quiet", "it printed no number"))])

    def test_row_3_at_a_session_start_a_count_is_named_as_not_counted_and_nothing_runs(self):
        with mock.patch.object(bc.subprocess, "Popen", side_effect=AssertionError("ran a count")):
            got = self.view("measure: loaves", "count: loaves", "measured: 2026-03-09", "done: all 60")
            self.assertIn(f"\n{got[0]}\n", bp.session_text(self.project))
        self.assertEqual(got, ["measure: loaves: not counted at a session start (the next prompt counts it); done when "
                               "all 60"])

    def test_row_4_with_no_count_a_measured_date_is_printed_as_before(self):
        self.assertEqual(self.view("measure: 41", "measured: 2026-03-09", "done: 60", count=numbers()),
                         ["measure: 41 (2026-03-09); done when 60"])

    def test_row_5_with_no_count_and_no_date_the_date_is_not_named(self):
        self.assertEqual(self.view("measure: 41", "done: 60", count=numbers()),
                         ["measure: 41 (date not named); done when 60"])
# the runner alone, in a process of its own: what it is given is a command and a limit
RUNNER = """import json, sys
sys.path.insert(0, sys.argv[1])
import bakehouse_counts as bc
print(json.dumps(bc.run(json.loads(sys.argv[2]), '.', float(sys.argv[3]))))
"""
# a program in a session of its own, which holds the count's output open and ends by itself
APART = """import subprocess, sys, time
subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(8)'], start_new_session=True)
time.sleep(8)
"""


class Bounds(Folder):
    """Expected (2) and (5) of the item, the first review's F1, F3 and F5."""

    def runner(self, code, limit):
        return [sys.executable, "-c", RUNNER, str(rf.RUNTIME), json.dumps(py(code)["command"]), str(limit)]

    def test_past_1000000_bytes_on_either_output_a_count_is_ended_with_one_reason(self):
        for output in ("stdout", "stderr"):
            with self.subTest(output=output):
                self.bind(ovens=py(f"import sys, time; sys.{output}.write('x' * 20000000); sys.{output}.flush(); "
                                   "time.sleep(15)"))
                start = time.monotonic()
                got = bc.counter(self.project, lambda: 10)("ovens")
                self.assertEqual(got, (None, "it printed more than 1,000,000 bytes"))
                self.assertLess(time.monotonic() - start, 8)

    def test_much_on_one_output_and_under_the_limit_is_read_as_before(self):
        self.bind(ovens=py("import sys; sys.stderr.write('x' * 1000000); print(7)"))
        self.assertEqual(bc.counter(self.project)("ovens"), (["7"], None))

    def test_a_count_whose_caller_is_ended_ends_by_itself_after_its_limit(self):
        code = "import os, time; open('count.pid', 'w').write(str(os.getpid())); time.sleep(15)"
        for sig in (signal.SIGTERM, signal.SIGKILL):
            pid_file = self.root / "count.pid"
            pid_file.unlink(missing_ok=True)
            caller = subprocess.Popen(self.runner(code, 1), cwd=self.root, start_new_session=True)
            until = time.monotonic() + 10
            while not (pid_file.exists() and pid_file.read_text()):
                if time.monotonic() > until:
                    caller.kill()
                    caller.wait()
                    self.fail("the count did not start: no count.pid after 10 seconds")
                time.sleep(0.05)
            with self.subTest(sig=sig.name):
                os.killpg(caller.pid, sig)
                caller.wait()
                pid, until = int(pid_file.read_text()), time.monotonic() + 6
                while alive(pid) and time.monotonic() < until:
                    time.sleep(0.1)
                self.assertFalse(alive(pid))

    def test_a_count_that_closes_its_outputs_and_goes_on_has_its_limit_too(self):
        self.bind(ovens=py("import os, time; os.close(1); os.close(2); time.sleep(12)"))
        start = time.monotonic()
        self.assertEqual(bc.counter(self.project, lambda: 1)("ovens"), (None, "it ran out of time"))
        self.assertLess(time.monotonic() - start, 5)

    def test_the_callers_input_does_not_reach_a_count(self):
        p = subprocess.run(self.runner("import sys; print(repr(sys.stdin.read()))", 10), cwd=self.root,
                           input="words of the caller", capture_output=True, text=True)
        self.assertEqual(json.loads(p.stdout), [["''"], None])

    def test_after_the_limit_the_print_does_not_wait_for_a_program_in_a_session_of_its_own(self):
        self.bind(ovens=py(APART))
        start = time.monotonic()
        self.assertEqual(bc.counter(self.project, lambda: 1)("ovens"), (None, "it ran out of time"))
        self.assertLess(time.monotonic() - start, 5)


# a count that runs `bakehouse plan`, and so would run itself; it stops by itself after a few starts
AGAIN = """import subprocess, sys
open('starts', 'a').write('x')
if len(open('starts').read()) < 4:
    p = subprocess.run([sys.executable, sys.argv[1], 'plan', '--repo', '.'], capture_output=True, text=True, timeout=10)
    print(p.stdout.split('measure: again: ')[1].split(chr(10))[0])
"""


# a count that says it ran, in the root's file `runs`, then gives a number
ONCE = "open('runs', 'a').write('x'); print(41)"
SLOW = "import time; time.sleep(20)"


class Beat(rf.Project):
    """Expected (7): `bakehouse plan` and the beat count, and in the beat the counts share the commands' seconds."""

    run_hook, prompt, log, seen, seed = (pb.Hook.run_hook, pb.Hook.prompt, pb.Hook.log, pb.Hook.rows, pb.Hook.seed)
    patched, last, rows = beats.Hook.patched, beats.Hook.last, beats.Hook.rows

    def setUp(self):
        super().setUp()
        self.machine, self.plan = self.t / "machine", self.records / "plan.md"
        (self.records / "boards").mkdir()

    def counts(self, *measures, **counts):
        """A plan with a measure for each name in `measures`, and these counts in the binding (name=code)."""
        self.bind({**rf.BINDING, "counts": {name: py(code) for name, code in counts.items()}})
        self.plan.write_text(head(*(x for m in measures for x in (f"measure: {m}", f"count: {m}"))), encoding="utf-8")

    def put(self, name, from_):
        (self.records / "boards" / f"{name}.md").write_text(
            tb.board(board=name, source="command", from_=from_), encoding="utf-8")

    def test_bakehouse_plan_counts(self):
        self.counts("loaves", loaves="print(41)")
        p = subprocess.run([sys.executable, str(rf.RUNTIME.parent / "bin" / "bakehouse"), "plan", "--repo",
                            str(self.repo)], capture_output=True, text=True, env=self.env)
        self.assertEqual((p.returncode, p.stderr), (0, ""))
        self.assertIn("\nmeasure: loaves: 41 (counted now)\n", p.stdout)

    def test_a_count_that_runs_bakehouse_starts_no_count(self):
        self.bind({**rf.BINDING, "counts": {"again": py(AGAIN, str(rf.RUNTIME.parent / "bin" / "bakehouse"))}})
        self.plan.write_text(head("measure: again", "count: again"), encoding="utf-8")
        out = self.prompt()
        self.assertIn("\nmeasure: again: not counted (a count starts no count) (counted now)\n", out)
        self.assertEqual((self.repo / "starts").read_text(), "x")

    def test_inside_a_count_a_name_the_binding_does_not_hold_keeps_its_own_reason(self):
        self.counts("loaves", loaves=ONCE)
        self.put("gone", "count gone")
        self.env["BAKEHOUSE_COUNT"] = "1"
        self.rows("plan | owner | 1 loop |", "gone | agent | 1 loop |")
        out = self.prompt()
        self.assertIn("\nmeasure: loaves: not counted (a count starts no count)\n", out)
        self.assertIn("\nproblem: `from: count gone`: the binding holds no count `gone` that reads; nothing runs\n", out)
        self.assertFalse((self.repo / "runs").exists())

    def test_the_beat_with_no_schedule_counts(self):
        self.counts("loaves", loaves="print(41)")
        self.assertIn("\nmeasure: loaves: 41 (counted now)\n", self.prompt())

    def test_one_count_used_by_two_blocks_of_one_loop_runs_once(self):
        self.counts("loaves", loaves=ONCE)
        self.put("ovens", "count loaves")
        self.rows("plan | owner | 1 loop |", "ovens | agent | 1 loop |")
        out = self.prompt()
        self.assertIn("\nmeasure: loaves: 41 (counted now)\n", out)
        self.assertIn("\novens (every loop):\nQueue\n41\n", out)
        self.assertEqual((self.repo / "runs").read_text(), "x")

    def test_the_counts_of_the_plan_and_the_boards_share_the_seconds_of_the_commands(self):
        self.counts("slow", "quick", slow=SLOW, quick=ONCE, oven=ONCE)
        self.put("ovens", "count oven")
        self.put("costs", "spend status")
        self.rows("plan | owner | 1 loop |", "ovens | agent | 1 loop |", "costs | agent | 1 loop |")
        out = self.patched(1, {"spend status": "print(9)"}, seconds=1)
        for line in ("measure: slow: not counted (it ran out of time)",
                     "measure: quick: not counted (no time was left for it)",
                     "note: `count oven`: no time was left for it",
                     "note: `spend status` was not started: no time was left for it"):
            self.assertIn(f"\n{line}\n", out)
        self.assertFalse((self.repo / "runs").exists())

    def test_the_counts_of_the_plan_with_no_schedule_share_the_seconds_too(self):
        self.counts("slow", "quick", slow=SLOW, quick=ONCE)
        out = self.patched(1, seconds=1)
        self.assertIn("\nmeasure: slow: not counted (it ran out of time)\n"
                      "measure: quick: not counted (no time was left for it)\n", out)

class Preflight(rf.Project):
    """Expected (8): a `counts` entry that does not read is a note, and no failure."""

    def preflight(self, **more):
        self.bind({**rf.BINDING, **more})
        p = subprocess.run([sys.executable, str(rf.RUNTIME / "team-preflight.py"), "startup", "--repo",
                            str(self.repo)], capture_output=True, text=True, env=self.env)
        got = p.stdout.splitlines()[:-1]  # the last line is the summary
        return p.returncode, [x for x in got if x.startswith("FAIL")], [x for x in got if "'counts" in x]

    def test_an_entry_that_does_not_read_is_a_note_and_no_failure(self):
        code, fails, said = self.preflight()
        self.assertEqual(said, [])
        self.assertEqual(self.preflight(counts={"ovens": py("print(1)")}), (code, fails, []))
        self.assertEqual(self.preflight(counts={"ovens": {"command": "count.sh"}, "Rolls": py("print(1)")}), (
            code, fails,
            ["note check 2: 'counts.ovens.command' must be a list of text, the program first",
             "note check 2: 'counts.Rolls': the name is not 1 to 32 lower-case letters, digits or hyphens"]))
        self.assertEqual(self.preflight(counts=[]), (code, fails, [
            'note check 2: \'counts\' must be an object of <name> -> {"command": [argv...]}']))


if __name__ == "__main__":
    unittest.main()
