"""Tests for BK90: the owner's rule and more than one measure in the plan, and a number that code counts at each print.
The binding's `counts` names the project's own programs (runtime/bakehouse_counts.py, the one reader and runner); a
board shows what one prints (runtime/bakehouse_board.py); a measure of the plan carries the number one gives
(runtime/bakehouse_plan.py, runtime/prompt-beat.py). Standard library only; every program a test runs is made up, and
nothing outside a temporary folder is read or written."""

import json
import os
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
import test_board as tb  # noqa: E402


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


if __name__ == "__main__":
    unittest.main()
