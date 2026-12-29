"""Tests for BK73: a board file and `bakehouse board` (runtime/bakehouse_board.py). A board is one file,
`<records>/boards/<name>.md`: a fixed header, `## Rules`, then `## Rows` as a table. The reader returns its fields, its
problems as sentences and the state in force at a given time, and a fault never hides a board: it reads as on, with
one line saying why. Standard library only; nothing outside a temporary folder is read or written."""

import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import unittest
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))
sys.path.insert(0, str(TESTS.parent))
import bakehouse_board as bb  # noqa: E402
import test_run_folders as rf  # noqa: E402

NOW = datetime(2026, 12, 24, 14, 0, tzinfo=timezone.utc)
GOOD = """# Queue
board: queue
source: records
from: this file
shown: every reply
state: on
until: -
changed: 2026-12-24
words: show me the queue in every reply
decision: -
columns: | | # | Item | Waits for |

## Rules
- The first cell is ✅ done, ⏳ running or ⬜ queued.
- Waits for names a thing.

## Rows
| | # | Item | Waits for |
|---|---|---|---|
| ✅ | 1 | EX-1 the first page | - |
| ⏳ | 2 | EX-2 the second page | the review |
"""

GONE = "the file cannot be read (UnicodeDecodeError): boards/bad.md; it reads as on, with nothing to show"
NO_RULES = GOOD[:GOOD.index("## Rules")] + GOOD[GOOD.index("## Rows"):]  # the heading and its lines


def board(text=GOOD, **over):
    """GOOD with header lines replaced (key=value) or dropped (key=None); from_ is the `from:` line."""
    over = {k.rstrip("_"): v for k, v in over.items()}
    out = []
    for line in text.split("\n"):
        key = line.split(":", 1)[0]
        if key in over and line.startswith(key + ":"):
            if over[key] is not None:
                out.append(f"{key}: {over[key]}")
        else:
            out.append(line)
    return "\n".join(out)


def bad_from(put, records):
    """GOOD beside two boards whose `from:` cannot be resolved: a NUL byte, and a symlink loop inside the records."""
    put("queue", GOOD)
    put("nul", board(board="nul", from_="views/a\x00b.md"))
    put("loop", board(board="loop", from_="loop.md"))
    (records / "loop.md").symlink_to(records / "loop.md")


class Folder(unittest.TestCase):
    """A scratch records folder with boards/ in it; no git: the reader needs a project's `records` and `root` only."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        t = Path(self.tmp.name).resolve()
        self.records, self.root = t / "records", t / "repo"
        (self.records / "boards").mkdir(parents=True)
        self.root.mkdir()
        self.project = SimpleNamespace(records=self.records, root=self.root)

    def put(self, name, text):
        f = self.records / "boards" / f"{name}.md"
        f.write_text(text, encoding="utf-8")
        return f

    def read(self, text=GOOD, name="queue"):
        return bb.read(self.put(name, text))


def within(test, call, pipes, seconds=5):
    """What call() returns. A call still running after the seconds is a failure, not a hang of the run: a read of a
    FIFO waits for a writer, so each pipe is opened for writing to end it."""
    got = []
    t = threading.Thread(target=lambda: got.append(call()), daemon=True)
    t.start()
    t.join(seconds)
    if t.is_alive():
        for p in pipes:
            try:
                os.close(os.open(p, os.O_WRONLY | os.O_NONBLOCK))
            except OSError:  # no reader waits on this one
                pass
        t.join(seconds)
        test.fail(f"still running after {seconds} s: a path that is not a regular file was opened")
    return got[0]


@unittest.skipUnless(hasattr(os, "mkfifo"), "no os.mkfifo on this machine")
class NotAFile(Folder):
    """A path that is not a regular file (here a FIFO, whose read waits for a writer) is never opened."""

    def pipe(self, name):
        os.mkfifo(self.records / name)
        return self.records / name

    def test_a_from_that_names_a_fifo_is_not_read_and_is_one_line(self):
        b, p = self.read(board(from_="pipe")), self.pipe("pipe")
        for fetch in (True, False):
            self.assertEqual(within(self, lambda: bb.rows(b, self.project, fetch), [p]),
                             ([], None, "`from:` pipe is not a file: it is not read"))

    def test_a_board_file_that_is_a_fifo_is_a_board_that_cannot_be_read_beside_the_good_one(self):
        self.put("queue", GOOD)
        p = self.pipe("boards/pipe.md")
        got = within(self, lambda: bb.boards(self.project), [p])
        self.assertEqual([(b["name"], b["problems"]) for b in got],
                         [("pipe", ["the file cannot be read (not a file)"]), ("queue", [])])
        self.assertEqual(bb.text(got[0], self.project, NOW), "board pipe: the file cannot be read (not a file): "
                         "boards/pipe.md; it reads as on, with nothing to show")

    def test_a_lanes_file_that_is_a_fifo_gives_no_extra_columns(self):
        p = self.pipe("boards/lanes.md")
        self.assertEqual(within(self, lambda: bb.lanes_columns(self.project), [p]), [])

    def test_a_folder_named_by_from_is_not_a_file_either(self):
        (self.records / "views").mkdir()
        self.assertEqual(bb.rows(self.read(board(from_="views")), self.project)[2],
                         "`from:` views is not a file: it is not read")


class Read(Folder):
    def test_a_board_file_reads_into_its_fields(self):
        b = self.read()
        self.assertEqual(b["problems"], [])
        self.assertEqual((b["name"], b["title"], b["file"]), ("queue", "Queue", "queue.md"))
        self.assertEqual({k: b[k] for k in ("board", "source", "from", "shown", "state", "until", "changed", "words",
                                            "decision")},
                         {"board": "queue", "source": "records", "from": "this file", "shown": "every reply",
                          "state": "on", "until": "", "changed": "2026-12-24",
                          "words": "show me the queue in every reply", "decision": ""})
        self.assertEqual(b["columns"], ["", "#", "Item", "Waits for"])
        self.assertEqual(b["rules"], ["- The first cell is ✅ done, ⏳ running or ⬜ queued.",
                                      "- Waits for names a thing."])
        self.assertEqual(b["rows"], [["✅", "1", "EX-1 the first page", "-"],
                                     ["⏳", "2", "EX-2 the second page", "the review"]])

    def test_the_header_names_are_the_ten_of_the_format(self):
        self.assertEqual(bb.HEADER, ("board", "source", "from", "shown", "state", "until", "changed", "words",
                                     "decision", "columns"))
        self.assertEqual((bb.SOURCES, bb.SHOWN, bb.STATES),
                         (("records", "command", "tracker"), ("every reply", "on demand"), ("on", "paused", "until")))

    def test_each_header_fault_is_one_sentence_naming_it(self):
        cases = [(board(board="other"), "`board: other` is not the file's name (queue)"),
                 (board(source="memory"), "`source: memory` is not one of records, command, tracker"),
                 (board(source=None), "no `source:` line"),
                 (board(from_=None), "no `from:` line"),
                 (board(from_=""), "`from:` is empty"),
                 (board(shown="sometimes"), "`shown: sometimes` is not one of every reply, on demand"),
                 (board(state="off"), "`state: off` is not one of on, paused, until"),
                 (board(state=None), "no `state:` line"),
                 (board(state="paused"), "`state: paused` has no `until:`"),
                 (board(state="until", until=None), "`state: until` has no `until:`"),
                 (board(state="until", until="2026-13-45"), "`until: 2026-13-45` looks like a time but does not read"),
                 (board(state="paused", until="2026-13-45"), "`state: paused` with `until: 2026-13-45`: a pause needs"),
                 (board(state="paused", until="tomorrow"), "`state: paused` with `until: tomorrow`: a pause needs"),
                 (board(changed="yesterday"), "`changed: yesterday` is not a date (YYYY-MM-DD)"),
                 (board(words=""), "`words:` is empty"),
                 (board(decision=None), "no `decision:` line"),
                 (board(columns="none"), "`columns:` names no column"),
                 (board(source="command", from_="rm -rf x"), "`from: rm -rf x` is not a command a board may name"),
                 (GOOD.replace("# Queue\n", ""), "no `# <title>` line"),
                 (GOOD.replace("state: on\n", "state: on\nstate: paused\n"), "a second `state:` line"),
                 (GOOD.replace("state: on\n", "state: on\ncolour: red\n"), "`colour:` is not a header line"),
                 (GOOD.replace("state: on\n", "state: on\nsome words\n"), "line 7 of the header does not read")]
        for text, want in cases:
            with self.subTest(want=want):
                b = self.read(text)
                self.assertEqual(len(b["problems"]), 1, b["problems"])
                self.assertIn(want, b["problems"][0])
                self.assertEqual(b["faults"], 1)

    def test_the_header_lines_read_in_any_order(self):
        at = GOOD.index("\n\n## Rules")
        head = GOOD[:at].split("\n")
        b = self.read("\n".join([head[0]] + head[:0:-1]) + GOOD[at:])
        self.assertEqual((b["problems"], b["faults"], b["board"], b["state"], b["columns"]),
                         ([], 0, "queue", "on", ["", "#", "Item", "Waits for"]))

    def test_until_may_be_left_out_only_while_the_state_is_on(self):
        self.assertEqual(self.read(board(until=None))["problems"], [])

    def test_a_fault_under_the_header_is_a_problem_but_not_a_header_fault(self):
        cases = [(GOOD.replace("| ✅ | 1 | EX-1 the first page | - |", "| ✅ | 1 | EX-1 the first page |"),
                  "row 1 has 3 cells; the columns are 4"),
                 (GOOD.replace("| | # | Item | Waits for |\n|---", "| | # | Thing | Waits for |\n|---"),
                  "the table's heading under `## Rows` is not the `columns:` line"),
                 (NO_RULES, "no `## Rules` heading"),
                 (GOOD[:GOOD.index("## Rows")], "no `## Rows` heading"),
                 (GOOD.replace("## Rows", "## Notes"), "`## Notes` is not a part of a board")]
        for text, want in cases:
            with self.subTest(want=want):
                b = self.read(text)
                self.assertTrue(any(want in p for p in b["problems"]), b["problems"])
                self.assertEqual(b["faults"], 0)

    def test_a_file_that_does_not_read_is_a_problem_and_never_raises(self):
        f = self.records / "boards" / "queue.md"
        f.write_bytes(b"\xff\xfe# Queue\n")
        b = bb.read(f)
        self.assertEqual((b["name"], b["faults"]), ("queue", 1))
        self.assertIn("cannot be read", b["problems"][0])
        b = bb.read(self.records / "boards" / "gone.md")
        self.assertIn("cannot be read", b["problems"][0])

    def test_a_file_name_outside_the_name_form_is_a_fault_and_the_board_is_still_listed(self):
        self.put("My_Board", board(board="My_Board"))
        got = bb.boards(self.project)
        self.assertEqual([b["name"] for b in got], ["My_Board"])
        self.assertIn("1 to 32 lower-case letters, digits or hyphens", got[0]["problems"][0])

    def test_boards_are_listed_in_name_order_without_the_readme_and_the_lanes_file(self):
        for n in ("stats", "queue"):
            self.put(n, board(board=n))
        self.put("README", "# The reply frame\n")
        self.put("lanes", "columns: | Touches live? |\n")
        (self.records / "boards" / "notes.txt").write_text("x")
        self.assertEqual([b["name"] for b in bb.boards(self.project)], ["queue", "stats"])
        self.assertEqual(bb.lanes_columns(self.project), ["Touches live?"])

    def test_no_boards_folder_lists_none(self):
        (self.records / "boards").rmdir()
        self.assertEqual((bb.boards(self.project), bb.lanes_columns(self.project)), ([], []))


class InForce(Folder):
    def at(self, text, now=NOW):
        return bb.in_force(self.read(text), now)

    def test_on_is_on(self):
        self.assertEqual(self.at(GOOD), ("on", None))

    def test_a_pause_holds_until_its_time_then_the_board_is_on_again_by_itself(self):
        text = board(state="paused", until="2026-12-24T14:30Z")
        self.assertEqual(self.at(text), ("paused", None))
        self.assertEqual(self.at(text, datetime(2026, 12, 24, 14, 29, 59, tzinfo=timezone.utc)), ("paused", None))
        state, why = self.at(text, datetime(2026, 12, 24, 14, 30, tzinfo=timezone.utc))
        self.assertEqual(state, "on")
        self.assertIn("its pause ended at 2026-12-24T14:30Z", why)

    def test_a_date_alone_ends_the_pause_at_the_start_of_that_day_utc(self):
        text = board(state="paused", until="2026-12-25")
        self.assertEqual(self.at(text, datetime(2026, 12, 24, 23, 59, 59, tzinfo=timezone.utc)), ("paused", None))
        self.assertEqual(self.at(text, datetime(2026, 12, 25, 0, 0, tzinfo=timezone.utc))[0], "on")

    def test_a_pause_whose_until_is_not_a_date_or_a_time_that_reads_is_on_with_one_line_naming_it(self):
        for until in ("the release is out", "tomorrow", "never", "next week", "Dec 31", "31-12-2026", "2026/12/31",
                      "20261231", "2027", "12-31", "2026-13-45", "2026-12-31T14:30", "2026-12-31 14:30Z"):
            with self.subTest(until=until):
                b = self.read(board(state="paused", until=until))
                for now in (NOW, datetime(2099, 1, 1, tzinfo=timezone.utc)):
                    state, why = bb.in_force(b, now)
                    self.assertEqual(state, "on")
                    for want in (f"`until: {until}`", "YYYY-MM-DD", "YYYY-MM-DDTHH:MMZ", "reads as on"):
                        self.assertIn(want, why)
                    self.assertNotIn("\n", why)
                self.assertEqual((b["problems"], b["faults"]), ([why], 1))

    def test_a_pause_until_a_far_date_holds_there_is_no_furthest_date(self):
        text = board(state="paused", until="9999-12-31")
        self.assertEqual(self.read(text)["problems"], [])
        self.assertEqual(self.at(text, datetime(2099, 1, 1, tzinfo=timezone.utc)), ("paused", None))

    def test_a_pause_with_no_until_reads_as_on_with_one_line_saying_why(self):
        for text in (board(state="paused"), board(state="paused", until=None), board(state="paused", until="")):
            state, why = self.at(text)
            self.assertEqual(state, "on")
            self.assertIn("has no `until:`", why)
            self.assertIn("reads as on", why)
            self.assertNotIn("\n", why)

    def test_a_state_that_does_not_read_is_on_with_one_line_saying_why(self):
        for text in (board(state="off"), board(state=None), "not a board at all\n"):
            state, why = self.at(text)
            self.assertEqual(state, "on")
            self.assertIn("reads as on", why)

    def test_a_pause_under_a_header_that_does_not_read_does_not_count(self):
        state, why = self.at(board(state="paused", until="2027-01-01", source="memory"))
        self.assertEqual(state, "on")
        self.assertIn("its header does not read", why)
        self.assertIn("reads as on", why)

    def test_a_pause_under_a_file_name_that_is_a_fault_does_not_count(self):
        """Two faults of the name: outside the name form, and not the `board:` line's name."""
        for name, text in (("My_Board", board(board="My_Board", state="paused", until="2999-01-01")),
                           ("queue", board(board="other", state="paused", until="2999-01-01"))):
            with self.subTest(file=name):
                b = self.read(text, name)
                self.assertEqual((b["faults"], len(b["problems"])), (1, 1))
                state, why = bb.in_force(b, NOW)
                self.assertEqual(state, "on")
                self.assertIn("its header does not read, so its pause does not count", why)

    def test_a_fault_under_the_header_does_not_end_a_pause(self):
        text = board(NO_RULES, state="paused", until="2027-01-01")
        self.assertEqual(self.at(text), ("paused", None))

    def test_a_temporary_board_is_shown_and_stays_shown_after_its_time_with_a_line(self):
        self.assertEqual(self.at(board(state="until", until="the clean-up ends")), ("until", None))
        self.assertEqual(self.at(board(state="until", until="2027-01-01")), ("until", None))
        state, why = self.at(board(state="until", until="2026-12-01"))
        self.assertEqual(state, "until")
        self.assertIn("has passed", why)

    def test_a_time_with_no_zone_is_read_as_utc_and_now_defaults_to_the_clock(self):
        b = self.read(board(state="paused", until="2000-01-01"))
        self.assertEqual(bb.in_force(b)[0], "on")
        self.assertEqual(bb.in_force(self.read(board(state="paused", until="2999-01-01")))[0], "paused")
        self.assertEqual(bb.in_force(b, datetime(1999, 12, 31, 23, 0))[0], "paused")


class Rows(Folder):
    def test_a_records_board_gives_this_files_rows(self):
        d = bb.data(self.read(), self.project, NOW)
        self.assertEqual(d["rows"], [["✅", "1", "EX-1 the first page", "-"],
                                     ["⏳", "2", "EX-2 the second page", "the review"]])
        self.assertEqual((d["output"], d["note"]), (None, None))

    def test_a_records_board_may_name_a_file_inside_the_records(self):
        (self.records / "views").mkdir()
        (self.records / "views" / "queue.md").write_text("words\n\n| | # | Item | Waits for |\n|---|---|---|---|\n"
                                                         "| ⬜ | 7 | EX-7 | your yes |\n\n| other | table |\n")
        d = bb.data(self.read(board(from_="views/queue.md")), self.project, NOW)
        self.assertEqual((d["rows"], d["note"]), ([["⬜", "7", "EX-7", "your yes"]], None))

    def test_a_named_file_outside_the_records_is_never_read(self):
        outside = self.records.parent / "outside.md"
        outside.write_text("| | # | Item | Waits for |\n|---|---|---|---|\n| ⬜ | 7 | SECRET | - |\n")
        (self.records / "link.md").symlink_to(outside)
        for name in ("../outside.md", str(outside), "link.md", "boards/../../outside.md"):
            with self.subTest(name=name):
                b = self.read(board(from_=name))
                d = bb.data(b, self.project, NOW)
                self.assertEqual(d["rows"], [])
                self.assertIn("outside the records", d["note"])
                self.assertNotIn("SECRET", bb.text(b, self.project, NOW))

    def test_a_named_file_over_the_bound_is_not_read_and_the_board_says_so_in_one_line(self):
        self.assertEqual(bb.FROM_MAX, 1024 * 1024)
        table = "| | # | Item | Waits for |\n|---|---|---|---|\n| x | 7 | EX-7 | your yes |\n"
        f, b = self.records / "big.md", self.read(board(from_="big.md"))
        f.write_text(table + "x" * (bb.FROM_MAX - len(table)), encoding="utf-8")
        self.assertEqual(f.stat().st_size, bb.FROM_MAX)
        self.assertEqual(bb.rows(b, self.project), ([["x", "7", "EX-7", "your yes"]], None, None))
        f.write_text(table + "x" * (bb.FROM_MAX - len(table) + 1), encoding="utf-8")
        for fetch in (True, False):
            self.assertEqual(bb.rows(b, self.project, fetch),
                             ([], None, "`from:` big.md is larger than 1 MB: it is not read"))
        self.assertEqual(bb.text(b, self.project, NOW).splitlines()[-1],
                         "  rows: `from:` big.md is larger than 1 MB: it is not read")

    def test_the_read_itself_is_bounded_when_the_size_reported_is_small_and_the_content_large(self):
        table = "| | # | Item | Waits for |\n|---|---|---|---|\n| x | 7 | EX-7 | your yes |\n"
        f, b = self.records / "grew.md", self.read(board(from_="grew.md"))
        f.write_text(table + "x" * bb.FROM_MAX, encoding="utf-8")
        real, sizes = os.stat, []

        def small(path, *args, **kw):  # the file as it was before it grew
            got = real(path, *args, **kw)
            sizes.append(got.st_size)
            return SimpleNamespace(st_size=10, st_mode=got.st_mode)
        with mock.patch.object(os, "stat", small), mock.patch.object(bb, "table", wraps=bb.table) as parsed:
            got = bb.rows(b, self.project)
        self.assertEqual(got, ([], None, "`from:` grew.md is larger than 1 MB: it is not read"))
        self.assertEqual((parsed.call_count, max(sizes) > bb.FROM_MAX), (0, True))

    def test_the_read_of_a_from_file_asks_for_no_more_than_the_bound_and_one_byte(self):
        """The second fix round's check, S1: a read with no limit prints the same line, so the size asked for is
        what this pins."""
        f, b = self.records / "huge.md", self.read(board(from_="huge.md"))
        f.write_bytes(b"x" * (bb.FROM_MAX * 3))
        asked, got = [], []

        class Watched:
            def __init__(self, fh):
                self.fh = fh

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                self.fh.close()

            def read(self, n=-1):
                asked.append(n)
                data = self.fh.read(n)
                got.append(len(data))
                return data

        def watched(path, *args, **kw):
            return Watched(open(path, *args, **kw))
        with mock.patch.object(bb, "open", watched, create=True):
            out = bb.rows(b, self.project)
        self.assertEqual(out, ([], None, "`from:` huge.md is larger than 1 MB: it is not read"))
        self.assertEqual((asked, got), ([bb.FROM_MAX + 1], [bb.FROM_MAX + 1]))

    def test_a_named_file_that_is_absent_gives_no_rows_and_a_line(self):
        d = bb.data(self.read(board(from_="views/none.md")), self.project, NOW)
        self.assertEqual(d["rows"], [])
        self.assertIn("views/none.md cannot be read", d["note"])

    def test_a_from_that_cannot_be_resolved_gives_no_rows_and_a_line_and_never_raises(self):
        bad_from(self.put, self.records)
        for b in bb.boards(self.project)[:2]:
            for fetch in (True, False):
                with self.subTest(board=b["name"], fetch=fetch):
                    got = bb.rows(b, self.project, fetch)
                    self.assertEqual(got[:2], ([], None))
                    self.assertIn("cannot be read", got[2])
                    self.assertIn("rows: `from:`", bb.text(b, self.project, NOW, fetch).splitlines()[-1])

    def test_a_tracker_board_gives_the_rows_the_file_holds_and_says_whose_they_are(self):
        b = self.read(board(source="tracker", from_="the binding's tracker"))
        d = bb.data(b, self.project, NOW)
        self.assertEqual(b["problems"], [])
        self.assertEqual(len(d["rows"]), 2)
        self.assertIn("the PM writes these rows", d["note"])
        self.assertIn("EX-2 the second page", bb.text(b, self.project, NOW))

    def test_the_commands_a_board_may_name_are_a_closed_list(self):
        self.assertEqual(sorted(bb.COMMANDS), ["spend orders", "spend report", "spend status", "status", "team", "usage"])

    def test_a_command_outside_the_list_runs_nothing(self):
        b = self.read(board(source="command", from_="status; touch x"))
        with mock.patch.object(bb.subprocess, "run", side_effect=AssertionError("ran a command")):
            d = bb.data(b, self.project, NOW)
            bb.text(b, self.project, NOW)
        self.assertEqual((d["rows"], d["output"]), ([], None))
        self.assertIn("is not a command a board may name", d["problems"][0])

    def test_a_command_board_runs_its_command_on_the_project_and_gives_its_lines(self):
        b = self.read(board(source="command", from_="spend report"))
        done = SimpleNamespace(returncode=0, stdout="by day\n2026-12-24 1,000\n", stderr="")
        with mock.patch.object(bb.subprocess, "run", return_value=done) as run:
            d = bb.data(b, self.project, NOW)
        argv = run.call_args[0][0]
        self.assertEqual(argv[-4:], [str(bb.HERE / "spend.sh"), "report", "--repo", str(self.root)])
        self.assertEqual((d["output"], d["note"], d["rows"]), (["by day", "2026-12-24 1,000"], None, []))

    def test_a_command_runs_with_the_30_second_limit(self):
        b = self.read(board(source="command", from_="status"))
        done = SimpleNamespace(returncode=0, stdout="", stderr="")
        with mock.patch.object(bb.subprocess, "run", return_value=done) as run:
            bb.rows(b, self.project)
        self.assertEqual((bb.TIMEOUT, run.call_args[1]["timeout"]), (30, 30))

    def test_a_command_over_its_limit_is_stopped_and_is_one_line(self):
        b = self.read(board(source="command", from_="status"))
        sleeps = [sys.executable, "-c", "import time; time.sleep(20)"]
        with mock.patch.dict(bb.COMMANDS, {"status": sleeps}), mock.patch.object(bb, "TIMEOUT", 0.2):
            got = bb.rows(b, self.project)
        self.assertEqual(got[:2], ([], []))
        self.assertIn("`status` could not be run", got[2])
        self.assertIn("(TimeoutExpired)", got[2])

    def test_a_commands_environment_drops_claude_project_dir_and_keeps_the_rest(self):
        b = self.read(board(source="command", from_="status"))
        done = SimpleNamespace(returncode=0, stdout="", stderr="")
        with mock.patch.dict(os.environ, {"CLAUDE_PROJECT_DIR": "/Users/Bob/other", "BK73_KEPT": "1"}), \
                mock.patch.object(bb.subprocess, "run", return_value=done) as run:
            bb.rows(b, self.project)
        env = run.call_args[1]["env"]
        self.assertNotIn("CLAUDE_PROJECT_DIR", env)
        self.assertEqual((env["BK73_KEPT"], env["PATH"]), ("1", os.environ["PATH"]))

    def test_a_command_that_fails_or_hangs_is_one_line_and_never_raises(self):
        b = self.read(board(source="command", from_="status"))
        failed = SimpleNamespace(returncode=1, stdout="", stderr="bakehouse status: the ledger is BROKEN\nmore\n")
        with mock.patch.object(bb.subprocess, "run", return_value=failed):
            d = bb.data(b, self.project, NOW)
        self.assertEqual(d["note"], "`status` ended with exit 1: bakehouse status: the ledger is BROKEN")
        for e in (subprocess.TimeoutExpired("x", 1), OSError("no bash"),
                  UnicodeDecodeError("utf-8", b"\xff", 0, 1, "its output is not UTF-8")):
            with mock.patch.object(bb.subprocess, "run", side_effect=e):
                d = bb.data(b, self.project, NOW)
            self.assertEqual(d["output"], [])
            self.assertIn("`status` could not be run", d["note"])

    def test_without_fetch_a_command_board_runs_nothing_and_names_the_command_that_prints_its_rows(self):
        b = self.read(board(source="command", from_="status"))
        with mock.patch.object(bb.subprocess, "run", side_effect=AssertionError("ran a command")):
            d = bb.data(b, self.project, NOW, fetch=False)
        self.assertEqual(d["output"], None)
        self.assertIn("`bakehouse board queue` prints its rows", d["note"])


class Text(Folder):
    def test_a_board_prints_its_title_state_columns_rules_and_rows(self):
        t = bb.text(self.read(), self.project, NOW)
        self.assertEqual(t.splitlines()[0], "board queue: Queue")
        for want in ("state: on; shown: every reply; source: records (this file)",
                     "columns: | | # | Item | Waits for |", "- Waits for names a thing.",
                     "| ⏳ | 2 | EX-2 the second page | the review |"):
            self.assertIn(want, t)
        self.assertNotIn("problem:", t)

    def test_a_board_with_a_fault_prints_on_with_the_line_saying_why_and_each_problem(self):
        t = bb.text(self.read(board(state="paused")), self.project, NOW)
        self.assertIn("state: on (written: paused)", t)
        self.assertEqual(len([x for x in t.splitlines() if "has no `until:`" in x]), 1, t)
        self.assertIn("| ⏳ | 2 | EX-2 the second page | the review |", t)

    def test_a_board_whose_file_cannot_be_read_prints_one_plain_line_that_says_so(self):
        (self.records / "boards" / "bad.md").write_bytes(b"\xff\xfe# Queue\n")
        self.assertEqual(bb.text(bb.boards(self.project)[0], self.project, NOW), f"board bad: {GONE}")

    def test_a_paused_and_a_temporary_board_print_their_until(self):
        self.assertIn("state: paused until 2027-01-01;",
                      bb.text(self.read(board(state="paused", until="2027-01-01")), self.project, NOW))
        self.assertIn("state: until the clean-up ends (temporary);",
                      bb.text(self.read(board(state="until", until="the clean-up ends")), self.project, NOW))


class Command(rf.Project):
    """`bakehouse board` in a scratch project with a records worktree."""

    def put(self, name, text):
        (self.records / "boards").mkdir(exist_ok=True)
        (self.records / "boards" / f"{name}.md").write_text(text, encoding="utf-8")

    def board(self, *args, cwd=None):
        p = subprocess.run([sys.executable, str(rf.BAKEHOUSE), "board", *args], cwd=cwd or self.repo,
                           capture_output=True, text=True, env=self.env)
        return p.returncode, p.stdout, p.stderr

    def test_with_no_boards_folder_it_says_so_and_exits_0(self):
        rc, out, err = self.board()
        self.assertEqual((rc, err), (0, ""))
        self.assertIn("no boards here", out)
        self.assertIn("boards/ is absent", out)
        rc, out, err = self.board("--json")
        self.assertEqual((rc, json.loads(out)["boards"], json.loads(out)["present"]), (0, [], False))

    def test_the_list_names_every_board_with_its_state_in_force(self):
        self.put("queue", GOOD)
        self.put("stats", board(board="stats", source="command", from_="spend report", shown="on demand"))
        self.put("smells", board(board="smells", state="until", until="the smells work ends"))
        self.put("old", board(board="old", state="paused", until="2999-01-01"))
        self.put("back", board(board="back", state="paused", until="2000-01-01"))
        self.put("faulty", board(board="faulty", state="paused"))
        self.put("lanes", "columns: | Touches live? |\n")
        self.put("README", "# The reply frame\n")
        rc, out, err = self.board()
        self.assertEqual((rc, err), (0, ""))
        lines = out.splitlines()
        self.assertEqual([x.split(":")[0] for x in lines if not x.startswith(" ")],
                         ["back", "faulty", "old", "queue", "smells", "stats", "lanes"])
        for want in ("queue: on; shown every reply; source records; Queue",
                     "stats: on; shown on demand; source command; Queue",
                     "smells: until the smells work ends (temporary); shown every reply; source records; Queue",
                     "old: paused until 2999-01-01; shown every reply; source records; Queue",
                     "back: on (written: paused); shown every reply; source records; Queue",
                     "faulty: on (written: paused); shown every reply; source records; Queue",
                     "lanes: the lanes table's extra columns: | Touches live? |"):
            self.assertIn(want, lines)
        self.assertEqual(len([x for x in lines if "its pause ended at 2000-01-01" in x]), 1, out)
        self.assertEqual(len([x for x in lines if "has no `until:`" in x]), 1, out)

    def test_one_board_prints_with_its_rows_and_json_gives_the_same_as_data(self):
        self.put("queue", GOOD)
        rc, out, err = self.board("queue")
        self.assertEqual((rc, err), (0, ""))
        self.assertEqual(out.splitlines()[0], "board queue: Queue")
        self.assertIn("| ⏳ | 2 | EX-2 the second page | the review |", out)
        rc, out, err = self.board("queue", "--json")
        d = json.loads(out)
        self.assertEqual((rc, err, d["format"], d["team"]), (0, "", 1, True))
        b = d["board"]
        self.assertEqual((b["name"], b["file"], b["title"], b["source"], b["from"], b["shown"], b["state"],
                          b["inForce"], b["why"], b["problems"]),
                         ("queue", "boards/queue.md", "Queue", "records", "this file", "every reply", "on", "on",
                          None, []))
        self.assertEqual(b["columns"], ["", "#", "Item", "Waits for"])
        self.assertEqual(b["rows"][1], ["⏳", "2", "EX-2 the second page", "the review"])
        self.assertEqual(len(b["rules"]), 2)
        rc, out, err = self.board("--json")
        self.assertEqual([x["name"] for x in json.loads(out)["boards"]], ["queue"])

    def test_a_command_board_prints_what_its_command_prints(self):
        self.put("state", board(board="state", source="command", from_="status"))
        rc, status = self.bakehouse("status")
        self.assertEqual(rc, 0, status)
        rc, out, err = self.board("state")
        self.assertEqual((rc, err), (0, ""))
        self.assertIn("rows (what `status` prints):", out)
        for line in status.splitlines():
            self.assertIn("    " + line, out.splitlines())

    def test_a_from_that_cannot_be_resolved_stops_neither_the_list_nor_one_board(self):
        bad_from(self.put, self.records)
        rc, out, err = self.board()
        self.assertEqual((rc, err), (0, ""))
        self.assertEqual([x.split(":")[0] for x in out.splitlines() if not x.startswith(" ")], ["loop", "nul", "queue"])
        for name in ("loop", "nul"):
            rc, out, err = self.board(name)
            self.assertEqual((rc, err), (0, ""))
            self.assertIn("cannot be read", out.splitlines()[-1])
        rc, out, err = self.board("--json")
        self.assertEqual((rc, err, [x["rows"] for x in json.loads(out)["boards"][:2]]), (0, "", [[], []]))

    def test_a_pause_on_a_condition_in_words_is_listed_as_on_with_its_one_line(self):
        self.put("queue", board(state="paused", until="the release is out"))
        rc, out, err = self.board()
        self.assertEqual((rc, err), (0, ""))
        self.assertEqual(out.splitlines()[0], "queue: on (written: paused); shown every reply; source records; Queue")
        self.assertEqual(len([x for x in out.splitlines() if "`until: the release is out`" in x and "YYYY-MM-DD" in x]),
                         1, out)
        self.assertEqual(len(out.splitlines()), 2, out)
        b = json.loads(self.board("queue", "--json")[1])["board"]
        self.assertEqual((b["inForce"], b["problems"]), ("on", [b["why"]]))

    def test_a_board_that_is_not_there_is_exit_1_and_names_the_boards(self):
        self.put("queue", GOOD)
        for name in ("stats", "../queue"):
            rc, out, err = self.board(name)
            self.assertEqual((rc, out), (1, ""))
            self.assertIn(f"bakehouse board: no board {name}", err)
            self.assertIn("the boards here: queue", err)

    def test_lanes_and_readme_are_reserved_names_not_boards_and_are_not_called_missing(self):
        self.put("queue", GOOD)
        for there in (False, True):
            for name in ("lanes", "README"):
                with self.subTest(name=name, there=there):
                    rc, out, err = self.board(name)
                    self.assertEqual((rc, out, len(err.splitlines())), (1, "", 1))
                    self.assertIn(f"bakehouse board: {name} is a reserved name and is not a board", err)
                    self.assertNotIn("no board", err)
                    self.assertIn("the boards here: queue", err)
            self.put("lanes", "columns: | Touches live? |\n")
            self.put("README", "# The reply frame\n")

    def test_a_board_whose_file_cannot_be_read_is_listed_and_printed_as_one_plain_line(self):
        self.put("queue", GOOD)
        (self.records / "boards" / "bad.md").write_bytes(b"\xff\xfe# Queue\n")
        rc, out, err = self.board()
        self.assertEqual((rc, err), (0, ""))
        self.assertEqual(out.splitlines(), [f"bad: {GONE}", "queue: on; shown every reply; source records; Queue"])
        self.assertEqual(self.board("bad"), (0, f"board bad: {GONE}\n", ""))

    def test_it_writes_nothing(self):
        self.put("queue", GOOD)
        self.put("state", board(board="state", source="command", from_="spend status"))
        self.git(self.records, "add", "-A")
        self.git(self.records, "commit", "-q", "-m", "boards")
        before = self.git(self.records, "status", "--porcelain")
        for args in ((), ("queue",), ("state",), ("--json",)):
            self.assertEqual(self.board(*args)[0], 0)
        self.assertEqual(self.git(self.records, "status", "--porcelain"), before)
        self.assertEqual(self.git(self.repo, "status", "--porcelain"), "")

    def test_when_setup_is_needed_it_is_exit_4_and_names_the_fix(self):
        self.put("queue", GOOD)
        self.git(self.repo, "config", "--unset", "bakehouse.records")
        for args in ((), ("queue",), ("--json",)):
            rc, out, err = self.board(*args)
            self.assertEqual((rc, out), (4, ""))
            self.assertTrue(err.startswith("bakehouse: "), err)

    def test_outside_a_team_it_is_the_no_team_exit(self):
        d = self.t / "plain"
        subprocess.run(["git", "init", "-q", str(d)], check=True, env=self.env)
        rc, out, err = self.board(cwd=d)
        self.assertEqual((rc, out), (3, ""))
        self.assertIn("no team here", err)

    def test_run_directly_the_module_names_its_command(self):
        p = subprocess.run([sys.executable, str(rf.RUNTIME / "bakehouse_board.py")], capture_output=True, text=True)
        self.assertEqual((p.returncode, p.stdout), (2, ""))
        self.assertIn("bakehouse_board.py is the `bakehouse board` command", p.stderr)
        self.assertIn("bin/bakehouse board", p.stderr)


class Templates(unittest.TestCase):
    """templates/boards/: the README and the two example boards a project is given (expected (7))."""
    FOLDER = rf.RUNTIME.parent / "templates" / "boards"

    def test_each_example_board_reads_with_no_problem_and_no_fault(self):
        for name in ("queue", "temporary"):
            with self.subTest(board=name):
                b = bb.read(self.FOLDER / f"{name}.md")
                self.assertEqual((b["board"], b["problems"], b["faults"]), (name, [], 0))
                self.assertTrue(b["rows"])
                self.assertEqual(bb.in_force(b, NOW)[1], None)

    def test_the_readme_and_the_examples_say_the_frame_is_built_in_and_hold_no_ticket_id_of_the_a_form(self):
        for name in ("README.md", "queue.md", "temporary.md"):
            with self.subTest(file=name):
                text = (self.FOLDER / name).read_text(encoding="utf-8")
                self.assertEqual(re.findall(r"\bA\d+\b", text), [])
                self.assertIn("built into bakehouse", text)


if __name__ == "__main__":
    unittest.main()
