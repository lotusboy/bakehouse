"""Tests for BK73: the reply frame and `bakehouse frame` (runtime/bakehouse_frame.py). The frame's one definition is
runtime/reply-frame.json; `bakehouse frame` prints its six parts, then each board that is on and shown in every reply;
session_text is that text for a session start, cut at a fixed length. Standard library only; nothing outside a
temporary folder is read or written."""

import ast
import collections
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
import test_board as tb  # noqa: E402
import test_python_check as pc  # noqa: E402
import test_run_folders as rf  # noqa: E402

NOW, GOOD, board = tb.NOW, tb.GOOD, tb.board
IDS = ["headline", "body", "boards", "from-you", "lanes", "question"]


def some_boards(put):
    """Six boards: two on in every reply (one a pause that has ended), one with a fault, one temporary, one on demand,
    one paused."""
    put("queue", GOOD)
    put("back", board(board="back", state="paused", until="2000-01-01"))
    put("faulty", board(board="faulty", state="paused"))
    put("smells", board(board="smells", state="until", until="the smells work ends"))
    put("stats", board(board="stats", source="command", from_="spend report", shown="on demand"))
    put("old", board(board="old", state="paused", until="2999-01-01"))


class Text(tb.Folder):
    def test_the_frame_prints_its_six_parts_in_order_then_the_boards_on_in_every_reply(self):
        some_boards(self.put)
        t = bf.text(self.project, NOW)
        at = [t.index(f"{n}. {i}") for n, i in enumerate(["headline", "body", "boards", "from you", "lanes",
                                                         "question"], 1)]
        self.assertEqual(at, sorted(at))
        self.assertIn("built into bakehouse", t.splitlines()[0])
        shown = [x.split(":")[0] for x in t.splitlines() if x.startswith("board ")]
        self.assertEqual(shown, ["board back", "board faulty", "board queue", "board smells"])
        self.assertGreater(t.index("board back"), at[-1])
        self.assertIn("| ⏳ | 2 | EX-2 the second page | the review |", t)
        self.assertIn("Boards on demand (`bakehouse board <name>` prints one): stats", t)
        self.assertIn("old until 2999-01-01", [x for x in t.splitlines() if x.startswith("Boards paused")][0])
        self.assertNotIn("stats until", t)

    def test_a_board_with_a_fault_is_in_the_frame_with_its_line(self):
        self.put("faulty", board(board="faulty", state="paused", shown="sometimes"))
        t = bf.text(self.project, NOW)
        self.assertIn("board faulty: Queue", t)
        self.assertIn("reads as on", t)
        self.assertNotIn("Boards paused", t)

    def test_a_pause_on_a_condition_in_words_does_not_pause_so_the_board_is_in_the_frame(self):
        self.put("queue", board(state="paused", until="the release is out"))
        self.put("temp", board(board="temp", state="until", until="the release is out"))
        f = bf.frame(self.project, NOW)
        self.assertEqual(([b["name"] for b in f["boards"]], f["paused"]), (["queue", "temp"], []))
        self.assertEqual([b["problems"] == [] for b in f["boards"]], [False, True])
        self.assertNotIn("Boards paused", bf.text(self.project, NOW))

    def test_a_board_whose_file_cannot_be_read_is_in_the_frame_as_one_plain_line(self):
        self.put("queue", GOOD)
        (self.records / "boards" / "bad.md").write_bytes(b"\xff\xfe# Queue\n")
        t = bf.text(self.project, NOW)
        self.assertIn(f"board bad: {tb.GONE}", t.splitlines())
        self.assertIn("board queue: Queue", t.splitlines())
        self.assertNotIn("None", t)

    def test_each_part_prints_its_marker_and_when_it_is_shown(self):
        t = bf.text(self.project, NOW)
        for p in bf.parts():
            line = [x for x in t.splitlines() if x.split(". ", 1)[-1].startswith(p["id"].replace("-", " "))][0]
            self.assertIn(p["shown"], line)
            if p["marker"]:
                self.assertIn(f"`{p['marker']}`", line)

    def test_the_lanes_part_carries_the_projects_extra_columns(self):
        self.assertIn("`| Lane | Item | State | ETA |`", bf.text(self.project, NOW))
        self.put("lanes", "columns: | Touches live? | Needs a hold? |\n")
        t = bf.text(self.project, NOW)
        self.assertIn("`| Lane | Item | State | ETA | Touches live? | Needs a hold? |`", t)
        lanes = [p for p in bf.frame(self.project, NOW)["parts"] if p["id"] == "lanes"][0]
        self.assertEqual(lanes["marker"], "| Lane | Item | State | ETA | Touches live? | Needs a hold? |")

    def test_a_command_board_in_the_frame_runs_nothing_and_names_the_command_that_prints_its_rows(self):
        self.put("spend", board(board="spend", source="command", from_="spend status"))
        with mock.patch.object(bb.subprocess, "run", side_effect=AssertionError("ran a command")):
            t = bf.text(self.project, NOW)
            f = bf.frame(self.project, NOW)
        self.assertIn("board spend: Queue", t)
        self.assertIn("`bakehouse board spend` prints its rows", t)
        self.assertEqual(f["boards"][0]["output"], None)

    def test_the_frame_reads_each_board_file_and_each_from_file_once(self):
        some_boards(self.put)
        (self.records / "views").mkdir()
        (self.records / "views" / "rows.md").write_text("| | # | Item | Waits for |\n|---|---|---|---|\n"
                                                        "| ⬜ | 7 | EX-7 | your yes |\n", encoding="utf-8")
        self.put("queue", board(from_="views/rows.md"))
        self.put("lanes", "columns: | Touches live? |\n")
        want = {f"{n}.md": 1 for n in ("back", "faulty", "lanes", "old", "queue", "rows", "smells", "stats")}
        real, real_file = Path.read_text, bb.file_text  # the definition is read by the first, the boards by the second
        for name, call in (("text", bf.text), ("session_text", lambda p, now: bf.session_text(p, None, now))):
            seen = collections.Counter()

            def counted(path, *args, seen=seen, **kw):
                seen[path.name] += 1
                return real(path, *args, **kw)

            def counted_file(path, *args, seen=seen, **kw):
                seen[Path(path).name] += 1
                return real_file(path, *args, **kw)
            with self.subTest(call=name), mock.patch.object(Path, "read_text", counted), \
                    mock.patch.object(bb, "file_text", counted_file):
                self.assertIn("| ⬜ | 7 | EX-7 | your yes |", call(self.project, NOW))
                self.assertEqual(dict(seen), {**want, bf.DEFINITION.name: 1})

    def test_frame_is_the_one_reader_of_what_a_reply_holds_now(self):
        some_boards(self.put)
        f = bf.frame(self.project, NOW)
        self.assertEqual([p["id"] for p in f["parts"]], IDS)
        self.assertEqual([b["name"] for b in f["boards"]], ["back", "faulty", "queue", "smells"])
        self.assertEqual([b["marker"] for b in f["boards"]], ["**Queue**"] * 4)
        self.assertEqual((f["onDemand"], f["paused"], f["present"]),
                         (["stats"], [{"name": "old", "until": "2999-01-01"}], True))

    def test_with_no_boards_folder_the_frame_prints_its_parts_and_says_so(self):
        (self.records / "boards").rmdir()
        t = bf.text(self.project, NOW)
        self.assertIn("6. question", t)
        self.assertIn("No boards here", t)
        self.assertEqual((bf.frame(self.project, NOW)["boards"], bf.frame(self.project, NOW)["present"]), ([], False))


class SessionText(tb.Folder):
    def test_it_is_the_frames_text(self):
        some_boards(self.put)
        self.assertEqual(bf.session_text(self.project, None, NOW), bf.text(self.project, NOW))
        self.assertEqual(bf.session_text(self.project, "a-session-id", NOW), bf.text(self.project, NOW))
        self.assertIn("1. headline", bf.session_text(self.project))

    def test_it_is_none_when_the_boards_folder_is_absent(self):
        (self.records / "boards").rmdir()
        self.assertIsNone(bf.session_text(self.project, None, NOW))

    def test_an_empty_boards_folder_still_gives_the_frame(self):
        self.assertIn("1. headline", bf.session_text(self.project, None, NOW))

    def test_it_is_cut_at_a_fixed_length_and_then_says_so_naming_the_command(self):
        for n in range(40):
            self.put(f"b{n:02d}", board(board=f"b{n:02d}"))
        full = bf.text(self.project, NOW)
        self.assertGreater(len(full), bf.LIMIT)
        t = bf.session_text(self.project, None, NOW)
        head, last = t.rsplit("\n", 1)
        self.assertEqual(last, f"(cut at {bf.LIMIT:,} characters of {len(full):,}: `bakehouse frame` prints the rest)")
        self.assertLessEqual(len(head), bf.LIMIT)
        self.assertTrue(full.startswith(head + "\n"))
        self.assertGreater(len(head), bf.LIMIT - 200)

    def test_a_cut_text_still_names_the_boards_paused_and_on_demand(self):
        for n in range(6):
            self.put(f"big{n}", board(GOOD + "| ⬜ | 3 | EX-3 a row | - |\n" * 30, board=f"big{n}"))
        self.put("old", board(board="old", state="paused", until="2999-01-01"))
        self.put("stats", board(board="stats", shown="on demand"))
        full, t = bf.text(self.project, NOW), bf.session_text(self.project, None, NOW)
        self.assertIn("(cut at ", t)
        self.assertIn("\nBoards paused (each comes back by itself at its time): old until 2999-01-01\n", t)
        self.assertIn("\nBoards on demand (`bakehouse board <name>` prints one): stats\n", t)
        self.assertLess(full.index("\nBoards paused"), full.index("\nBoards in every reply"))
        self.assertLess(full.index("\nBoards on demand"), full.index("\nBoards in every reply"))

    @unittest.skipUnless(hasattr(os, "mkfifo"), "no os.mkfifo on this machine")
    def test_a_fifo_in_the_records_does_not_hang_it_and_the_good_board_is_shown(self):
        self.put("queue", GOOD)
        self.put("named", board(board="named", from_="pipe"))
        pipes = [self.records / n for n in ("pipe", "boards/own.md", "boards/lanes.md")]
        for p in pipes:
            os.mkfifo(p)
        t = tb.within(self, lambda: bf.session_text(self.project, None, NOW), pipes)
        for want in ("board queue: Queue", "board named: Queue", "  rows: `from:` pipe is not a file: it is not read",
                     "board own: the file cannot be read (not a file): boards/own.md; it reads as on, with nothing "
                     "to show"):
            self.assertIn(want, t.splitlines())

    def test_the_fixed_length_is_one_number(self):
        self.assertEqual(bf.LIMIT, 6000)

    def test_a_text_of_exactly_the_length_is_not_cut(self):
        self.put("queue", GOOD)
        full = bf.text(self.project, NOW)
        with mock.patch.object(bf, "LIMIT", len(full)):
            self.assertEqual(bf.session_text(self.project, None, NOW), full)
        with mock.patch.object(bf, "LIMIT", len(full) - 1):
            self.assertIn("(cut at ", bf.session_text(self.project, None, NOW))

    def test_what_it_returns_is_never_longer_than_the_fixed_length(self):
        self.put("queue", GOOD)
        full = bf.text(self.project, NOW)
        for limit in range(len(full) - 1, len(full) - 200, -1):  # from one under the whole text, down
            with mock.patch.object(bf, "LIMIT", limit):
                t = bf.session_text(self.project, None, NOW)
            self.assertLessEqual(len(t), limit)
            self.assertTrue(t.endswith(f"(cut at {limit:,} characters of {len(full):,}: `bakehouse frame` prints "
                                       "the rest)"), t[-90:])
        with mock.patch.object(bf, "text", return_value="x" * 9000):  # no line end before the limit
            t = bf.session_text(self.project, None, NOW)
        self.assertEqual(t, "(cut at 6,000 characters of 9,000: `bakehouse frame` prints the rest)")
        with mock.patch.object(bf, "text", side_effect=ValueError("y" * 9000)):  # the error line
            t = bf.session_text(self.project, None, NOW)
        self.assertEqual((len(t), len(t.splitlines())), (bf.LIMIT, 1))
        self.assertTrue(t.startswith("bakehouse frame: the reply frame could not be read (ValueError('yyy"))
        self.assertTrue(t.endswith("y): run `bakehouse frame`"))

    def test_it_never_raises_into_a_hook(self):
        self.put("queue", GOOD)
        (self.records / "words.json").write_text("not JSON: a ValueError, not an OSError")
        for name in ("none.json", "words.json"):
            with self.subTest(definition=name), mock.patch.object(bf, "DEFINITION", self.records / name):
                t = bf.session_text(self.project, None, NOW)
                self.assertEqual(len(t.splitlines()), 1)
                self.assertIn("the reply frame could not be read", t)
                self.assertIn("`bakehouse frame`", t)

    def test_a_board_whose_from_cannot_be_resolved_is_shown_with_a_line_beside_the_good_board(self):
        tb.bad_from(self.put, self.records)
        t = bf.session_text(self.project, None, NOW)
        self.assertEqual([x.split(":")[0] for x in t.splitlines() if x.startswith("board ")],
                         ["board loop", "board nul", "board queue"])
        self.assertEqual(len([x for x in t.splitlines() if x.startswith("  rows: `from:`") and "cannot be read" in x]),
                         2, t)
        self.assertIn("| ⏳ | 2 | EX-2 the second page | the review |", t)


class Command(rf.Project):
    """`bakehouse frame` in a scratch project with a records worktree."""

    def put(self, name, text):
        (self.records / "boards").mkdir(exist_ok=True)
        (self.records / "boards" / f"{name}.md").write_text(text, encoding="utf-8")

    def frame(self, *args, cwd=None):
        p = subprocess.run([sys.executable, str(rf.BAKEHOUSE), "frame", *args], cwd=cwd or self.repo,
                           capture_output=True, text=True, env=self.env)
        return p.returncode, p.stdout, p.stderr

    def test_it_prints_the_frame_then_each_board_on_in_every_reply(self):
        some_boards(self.put)
        rc, out, err = self.frame()
        self.assertEqual((rc, err), (0, ""))
        self.assertTrue(out.startswith("The reply frame"), out)
        self.assertEqual([x.split(":")[0] for x in out.splitlines() if x.startswith("board ")],
                         ["board back", "board faulty", "board queue", "board smells"])

    def test_json_gives_the_parts_and_the_boards(self):
        some_boards(self.put)
        rc, out, err = self.frame("--json")
        d = json.loads(out)
        self.assertEqual((rc, err, d["format"], d["team"], d["present"]), (0, "", 1, True, True))
        self.assertEqual([p["id"] for p in d["parts"]], IDS)
        for p in d["parts"]:
            self.assertEqual({"id", "marker", "shown"} - set(p), set())
        self.assertEqual([b["name"] for b in d["boards"]], ["back", "faulty", "queue", "smells"])
        self.assertEqual(d["boards"][2]["rows"][0], ["✅", "1", "EX-1 the first page", "-"])
        self.assertEqual((d["onDemand"], d["paused"]), (["stats"], [{"name": "old", "until": "2999-01-01"}]))

    def test_a_board_whose_from_cannot_be_resolved_does_not_stop_the_frame(self):
        tb.bad_from(self.put, self.records)
        rc, out, err = self.frame()
        self.assertEqual((rc, err), (0, ""))
        self.assertEqual([x.split(":")[0] for x in out.splitlines() if x.startswith("board ")],
                         ["board loop", "board nul", "board queue"])
        self.assertEqual(len([x for x in out.splitlines() if "cannot be read" in x]), 2, out)
        rc, out, err = self.frame("--json")
        self.assertEqual((rc, err, [b["name"] for b in json.loads(out)["boards"]]), (0, "", ["loop", "nul", "queue"]))

    def test_with_no_boards_folder_it_prints_the_parts_and_exits_0(self):
        rc, out, err = self.frame()
        self.assertEqual((rc, err), (0, ""))
        self.assertIn("6. question", out)
        self.assertIn("No boards here", out)

    def test_it_writes_nothing(self):
        some_boards(self.put)
        self.git(self.records, "add", "-A")
        self.git(self.records, "commit", "-q", "-m", "boards")
        for args in ((), ("--json",)):
            self.assertEqual(self.frame(*args)[0], 0)
        self.assertEqual(self.git(self.records, "status", "--porcelain"), "")
        self.assertEqual(self.git(self.repo, "status", "--porcelain"), "")

    def test_when_setup_is_needed_it_is_exit_4_and_names_the_fix(self):
        some_boards(self.put)
        self.git(self.repo, "config", "--unset", "bakehouse.records")
        for args in ((), ("--json",)):
            rc, out, err = self.frame(*args)
            self.assertEqual((rc, out), (4, ""))
            self.assertTrue(err.startswith("bakehouse: "), err)

    def test_outside_a_team_it_is_the_no_team_exit(self):
        d = self.t / "plain"
        subprocess.run(["git", "init", "-q", str(d)], check=True, env=self.env)
        rc, out, err = self.frame(cwd=d)
        self.assertEqual((rc, out), (3, ""))
        self.assertIn("no team here", err)

    def test_run_directly_the_module_names_its_command(self):
        p = subprocess.run([sys.executable, str(rf.RUNTIME / "bakehouse_frame.py")], capture_output=True, text=True)
        self.assertEqual((p.returncode, p.stdout), (2, ""))
        self.assertIn("bakehouse_frame.py is the `bakehouse frame` command", p.stderr)
        self.assertIn("bin/bakehouse frame", p.stderr)


def imported(path):
    """The first name of every module a file imports, at any depth: a lazy import inside a function too."""
    nodes = list(ast.walk(ast.parse(path.read_text(encoding="utf-8"))))
    return ({a.name.split(".")[0] for n in nodes if isinstance(n, ast.Import) for a in n.names}
            | {("." * n.level + (n.module or "")).split(".")[0] for n in nodes if isinstance(n, ast.ImportFrom)})


class Built(unittest.TestCase):
    """The files as they are built: the definition read directly, the two modules under Python 3.9, and what they
    import (the work order's layer line: locator only, and the frame reads the board)."""
    MODULES = {"bakehouse_board": "board", "bakehouse_frame": "frame"}

    def test_the_definition_file_holds_the_six_parts_in_order_each_with_its_five_fields(self):
        d = json.loads((rf.RUNTIME / "reply-frame.json").read_text(encoding="utf-8"))
        self.assertEqual([p.get("id") for p in d["parts"]], IDS)
        for p in d["parts"]:
            with self.subTest(part=p["id"]):
                self.assertLessEqual({"id", "marker", "place", "shown", "holds"}, set(p))
                self.assertTrue(all(isinstance(p[k], str) for k in ("marker", "place", "shown", "holds")))
                self.assertTrue(p["place"] and p["shown"] and p["holds"])

    @unittest.skipUnless(pc.old_python(), "no python3 older than 3.10 on this machine")
    def test_both_modules_load_under_python_3_9_and_name_their_command_when_run_directly(self):
        env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
        code = f"import sys; sys.path.insert(0, sys.argv[1]); import {', '.join(self.MODULES)}"
        p = subprocess.run([pc.old_python(), "-c", code, str(rf.RUNTIME)], capture_output=True, text=True, env=env)
        self.assertEqual((p.returncode, p.stdout, p.stderr), (0, "", ""))
        for mod, cmd in self.MODULES.items():
            with self.subTest(module=mod):
                p = subprocess.run([pc.old_python(), str(rf.RUNTIME / f"{mod}.py")], capture_output=True, text=True,
                                   env=env)
                self.assertEqual((p.returncode, p.stdout), (2, ""))
                self.assertIn(f"{mod}.py is the `bakehouse {cmd}` command", p.stderr)

    @unittest.skipUnless(hasattr(sys, "stdlib_module_names"), "sys.stdlib_module_names is Python 3.10 or later")
    def test_the_two_modules_import_only_the_standard_library_locator_and_the_board(self):
        own = {m: imported(rf.RUNTIME / f"{m}.py") - set(sys.stdlib_module_names) for m in self.MODULES}
        self.assertEqual(own, {"bakehouse_board": {"bakehouse_counts", "locator"}, "bakehouse_frame": {"bakehouse_board", "locator"}})


if __name__ == "__main__":
    unittest.main()
