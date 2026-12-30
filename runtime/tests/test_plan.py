"""Tests for BK80: a project's plan, one tree file `<records>/plan.md` with the owner's aim as its root
(runtime/bakehouse_plan.py). `tree()` is the one reader: the header's five keyed lines, the nodes in file order and the
problems as sentences. `text()` is the one view, at three sizes: every node; levels 1 and 2; each node in hand with its
ancestors. `bakehouse plan` prints it, and `session_text()` is that text for a session start, cut to a fixed length.
A fault never hides the tree. Standard library only; nothing outside a
temporary folder is read or written."""

import os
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
import bakehouse_plan as bp  # noqa: E402
import test_board as tb  # noqa: E402
import test_frame as tf  # noqa: E402
import test_python_check as pc  # noqa: E402
import test_run_folders as rf  # noqa: E402

HEAD = """# The plan
aim: every loaf out of the oven by six
said: 2026-03-01
decision: d20260301-aaaaaa
measure: 41 of 60 loaves by six; the second oven moved it
measured: 2026-03-09
"""
GOOD = HEAD + """
## Tree
- the morning bake
  serves: bread on the shelf at opening
  - the dough
    - mix the night before <- in hand
      serves: a shorter morning
    - prove in the cold room
  - the ovens
    - a second oven
- the counter
  - a queue board
"""
NODES = [(1, "the morning bake", "bread on the shelf at opening", False), (2, "the dough", None, False),
         (3, "mix the night before", "a shorter morning", True), (3, "prove in the cold room", None, False),
         (2, "the ovens", None, False), (3, "a second oven", None, False), (1, "the counter", None, False),
         (2, "a queue board", None, False)]
NO_LEVEL = ("line {n}: its level does not read ({why}), so it is shown at level {level}: one level under the nearest "
            "line above it whose level read, or level 1 when there is none")
NOT_SPACES = "its indent holds a tab or another character that is not a space"
NEITHER = ("line {n}: neither a node (`- <words>`) nor a `serves:` line, so it is kept as a node with its words as "
           "written")
MORE = "the file is larger than 65,536 bytes: the first 65,536 are read, to the last line end, and the rest is not read"


def nodes(t):
    return [(n["level"], n["words"], n["serves"], n["inHand"]) for n in t["nodes"]]


def under(*lines):
    """A plan whose tree part is these lines."""
    return HEAD + "\n## Tree\n" + "".join(x + "\n" for x in lines)


class Folder(unittest.TestCase):
    """A scratch records folder; no git: the reader needs a project's `records` only."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        t = Path(self.tmp.name).resolve()
        self.records, self.root = t / "records", t / "repo"
        self.records.mkdir()
        self.root.mkdir()
        self.file = self.records / "plan.md"
        self.project = SimpleNamespace(records=self.records, root=self.root)

    def put(self, text=GOOD):
        self.file.write_bytes(text if isinstance(text, bytes) else text.encode("utf-8"))
        return self.file

    def tree(self, text=GOOD):
        self.put(text)
        return bp.tree(self.project)


class Reader(Folder):
    def test_it_returns_the_header_then_the_nodes_in_file_order_with_no_problem(self):
        self.assertEqual(self.tree(), {
            "file": str(self.file), "present": True, "title": "The plan", "aim": "every loaf out of the oven by six",
            "said": "2026-03-01", "decision": "d20260301-aaaaaa", "rule": None,
            "measure": "41 of 60 loaves by six; the second oven moved it", "measured": "2026-03-09", "done": None,
            "count": None, "more": [],
            "nodes": [{"level": lv, "words": w, "serves": s, "inHand": h} for lv, w, s, h in NODES], "problems": []})

    def test_with_no_plan_file_it_is_not_present_and_holds_nothing(self):
        t = bp.tree(self.project)
        self.assertEqual((t["present"], t["file"], t["aim"], t["nodes"], t["problems"]),
                         (False, str(self.file), None, [], []))
        self.assertEqual(bp.tree(SimpleNamespace(records=self.records / "gone"))["present"], False)
        (self.records / "a-file").write_text("x")  # a records path that is a file: no plan file either
        self.assertEqual(bp.tree(SimpleNamespace(records=self.records / "a-file"))["present"], False)

    def test_a_byte_order_mark_before_the_first_line_is_not_part_of_that_line(self):
        for first, title in (("", None), ("# The plan\n", "The plan")):
            with self.subTest(first=first):
                t = self.tree(b"\xef\xbb\xbf" + (first + "aim: by six\n## Tree\n- a\n").encode("utf-8"))
                self.assertEqual((t["title"], t["aim"], nodes(t), t["problems"]),
                                 (title, "by six", [(1, "a", None, False)], []))

    def test_a_long_unknown_heading_is_cut_in_its_problem_line_and_hides_no_node_at_a_session_start(self):
        t = self.tree("aim: a\n## Tree\n- one <- in hand\n- two\n  - three\n## " + "x" * 7000 + "\n")
        said = f"line 6: `## {'x' * 80}...` is not a part of a plan (## Tree), so its lines are not read"
        self.assertEqual((nodes(t), t["problems"]),
                         ([(1, "one", None, True), (1, "two", None, False), (2, "three", None, False)], [said]))
        at_start = bp.session_text(self.project).splitlines()
        self.assertEqual((len(at_start), at_start[-1]), (7, "problem: " + said))
        self.assertEqual(self.tree("## Tree\n- a\n## " + "x" * 80 + "\n")["problems"][-1],
                         f"line 3: `## {'x' * 80}` is not a part of a plan (## Tree), so its lines are not read")

    def test_the_header_lines_may_be_in_any_order_and_the_title_is_optional(self):
        t = self.tree("measured: 2026-03-09\nmeasure: 41\ndecision: d1\nsaid: 2026-03-01\naim: by six\n## Tree\n- a\n")
        self.assertEqual((t["title"], t["aim"], t["said"], t["decision"], t["measure"], t["measured"], t["problems"]),
                         (None, "by six", "2026-03-01", "d1", "41", "2026-03-09", []))

    def test_with_no_aim_line_or_no_measure_line_the_nodes_are_still_read(self):
        t = self.tree("said: 2026-03-01\n" + GOOD[GOOD.index("## Tree"):])
        self.assertEqual((t["aim"], t["measure"], t["said"], nodes(t), t["problems"]),
                         (None, None, "2026-03-01", NODES, []))

    def test_an_aim_line_with_no_words_is_no_aim(self):
        t = self.tree(GOOD.replace("aim: every loaf out of the oven by six", "aim:"))
        self.assertEqual((t["aim"], nodes(t), t["problems"]), (None, NODES, []))

    def test_a_header_line_that_does_not_read_is_one_problem_and_the_rest_is_read(self):
        t = self.tree(GOOD.replace("said: 2026-03-01", "Said on 1 March\nbaker: Bob"))
        self.assertEqual(t["problems"], [
            f"line {n} of the header does not read: a header line is one of aim:, said:, decision:, rule:, measure:, "
            "measured:, done:, count:" for n in (3, 4)])
        self.assertEqual((t["aim"], t["said"], t["decision"], nodes(t)),
                         ("every loaf out of the oven by six", None, "d20260301-aaaaaa", NODES))

    def test_a_second_line_of_one_name_is_a_problem_and_the_first_counts(self):
        t = self.tree(GOOD.replace("said:", "aim: another aim\nsaid:").replace("## Tree", "# A second title\n## Tree"))
        self.assertEqual(t["problems"], [
            "line 3: a second `aim:` line; the first one counts",
            "line 9 of the header does not read: a header line is one of aim:, said:, decision:, rule:, measure:, "
            "measured:, done:, count:"])
        self.assertEqual((t["aim"], t["title"]), ("every loaf out of the oven by six", "The plan"))

    def test_with_no_tree_heading_it_is_one_problem(self):
        self.assertEqual(self.tree(HEAD)["problems"], ["no `## Tree` heading, so the plan has no node"])
        self.assertEqual(self.tree("")["problems"], ["no `## Tree` heading, so the plan has no node"])
        self.assertEqual(self.tree(HEAD + "## Tree\n")["problems"], [])

    def test_an_unknown_part_is_one_problem_its_lines_are_not_nodes_and_the_tree_is_read(self):
        t = self.tree(GOOD.replace("## Tree", "## Rows\n- a row\n  serves: nothing\n\n## Tree") + "## Later\n- more\n")
        self.assertEqual(t["problems"], [
            "line 8: `## Rows` is not a part of a plan (## Tree), so its lines are not read",
            "line 23: `## Later` is not a part of a plan (## Tree), so its lines are not read"])
        self.assertEqual(nodes(t), NODES)

    def test_line_ends_of_another_machine_and_blank_lines_change_nothing(self):
        t = self.tree(GOOD.replace("\n", "\r\n").replace("- the ovens", "\r\n  \r\n  - the ovens"))
        self.assertEqual((t["aim"], nodes(t), t["problems"]), ("every loaf out of the oven by six", NODES, []))


class Levels(Folder):
    """A line whose level does not read is kept, one level under the nearest line above it whose level read, with one
    problem line."""

    def test_an_odd_indent_a_tab_and_a_jump_of_two_levels_are_each_kept_one_level_under_the_line_above(self):
        for line, why in (("   - odd", "an indent of 3 spaces is not two spaces per level"), ("\t- tab", NOT_SPACES),
                          ("  \t- tab", NOT_SPACES), ("\u00a0\u00a0- other", NOT_SPACES),
                          ("      - far", "level 4 straight under level 2, a jump of 2 levels"),
                          ("          - farther", "level 6 straight under level 2, a jump of 4 levels")):
            with self.subTest(line=line):
                t = self.tree(under("- a", "  - b", line, "  - c"))
                self.assertEqual(nodes(t), [(1, "a", None, False), (2, "b", None, False),
                                            (3, line.split("- ")[1], None, False), (2, "c", None, False)])
                self.assertEqual(t["problems"], [NO_LEVEL.format(n=11, why=why, level=3)])

    def test_a_level_one_deeper_or_any_level_back_reads(self):
        t = self.tree(under("- a", "  - b", "    - c", "      - d", "  - e", "- f"))
        self.assertEqual(([n["level"] for n in t["nodes"]], t["problems"]), ([1, 2, 3, 4, 2, 1], []))

    def test_a_first_node_that_is_indented_is_kept_at_level_1(self):
        t = self.tree(under("    - a", "- b"))
        self.assertEqual(nodes(t), [(1, "a", None, False), (1, "b", None, False)])
        self.assertEqual(t["problems"], [NO_LEVEL.format(n=9, why="level 3 straight under level 0, a jump of 3 levels",
                                                         level=1)])

    def test_lines_that_do_not_read_one_after_the_other_never_step_down(self):
        t = self.tree(under("- a", "  - b", "\t- c", "\t- d", "   - e", "    - f", "- g"))
        self.assertEqual([n["level"] for n in t["nodes"]], [1, 2, 3, 3, 3, 3, 1])
        self.assertEqual(t["problems"], [NO_LEVEL.format(n=11, why=NOT_SPACES, level=3),
                                         NO_LEVEL.format(n=12, why=NOT_SPACES, level=3),
                                         NO_LEVEL.format(n=13, why="an indent of 3 spaces is not two spaces per level",
                                                         level=3)])
        t = self.tree(under("\t- a", "\t- b"))
        self.assertEqual([n["level"] for n in t["nodes"]], [1, 1])

    def test_a_line_that_is_neither_a_node_nor_serves_is_kept_as_a_node_with_its_words_as_written(self):
        t = self.tree(under("- a", "  - b", "    carried over <- in hand", "* c", "-", "   | odd |", "- d"))
        self.assertEqual(nodes(t), [(1, "a", None, False), (2, "b", None, False),
                                    (3, "carried over <- in hand", None, False), (1, "* c", None, False),
                                    (1, "-", None, False), (2, "| odd |", None, False), (1, "d", None, False)])
        self.assertEqual(t["problems"], [NEITHER.format(n=n) for n in (11, 12, 13, 14)])

    def test_a_header_line_under_the_tree_is_kept_as_a_node(self):
        t = self.tree(under("- a", "aim: a later aim"))
        self.assertEqual((t["aim"], nodes(t)[1], t["problems"]),
                         ("every loaf out of the oven by six", (1, "aim: a later aim", None, False),
                          [NEITHER.format(n=10)]))


class Serves(Folder):
    """A `serves:` line belongs to the node line above it."""
    INDENT = ("line {n}: this `serves:` line is not indented one level deeper than the node above it; it is read as "
              "that node's")

    def test_a_serves_line_at_another_indent_still_belongs_to_the_node_above_it_with_one_problem(self):
        for line in ("serves: x", "  serves: x", "      serves: x", "\tserves: x", "     serves: x"):
            with self.subTest(line=line):
                t = self.tree(under("- a", "  - b", line, "  - c"))
                self.assertEqual(nodes(t), [(1, "a", None, False), (2, "b", "x", False), (2, "c", None, False)])
                self.assertEqual(t["problems"], [self.INDENT.format(n=11)])

    def test_under_a_node_whose_level_did_not_read_the_indent_of_serves_is_not_judged(self):
        for line in ("\tserves: x", "serves: x", "      serves: x"):
            with self.subTest(line=line):
                t = self.tree(under("- a", "\t- b", line))
                self.assertEqual(nodes(t), [(1, "a", None, False), (2, "b", "x", False)])
                self.assertEqual(t["problems"], [NO_LEVEL.format(n=10, why=NOT_SPACES, level=2)])

    def test_a_second_serves_line_for_one_node_is_a_problem_and_the_first_counts(self):
        t = self.tree(under("- a", "  serves: x", "  serves: y"))
        self.assertEqual((nodes(t), t["problems"]), (
            [(1, "a", "x", False)], ["line 11: a second `serves:` line for one node; the first one counts"]))

    def test_a_serves_line_with_no_words_names_nothing(self):
        t = self.tree(under("- a", "  serves:", "  serves: y"))
        self.assertEqual((nodes(t), t["problems"]), ([(1, "a", "y", False)], []))

    def test_a_serves_line_with_no_node_above_it_is_kept_as_a_node(self):
        t = self.tree(under("serves: x", "- a"))
        self.assertEqual((nodes(t), t["problems"]),
                         ([(1, "serves: x", None, False), (1, "a", None, False)], [NEITHER.format(n=9)]))

    def test_a_node_whose_words_hold_serves_is_a_node(self):
        t = self.tree(under("- serves: the till", "  - it serves: two", "    serves: three"))
        self.assertEqual((nodes(t), t["problems"]),
                         ([(1, "serves: the till", None, False), (2, "it serves: two", "three", False)], []))


class Marks(Folder):
    def test_two_nodes_in_hand_are_both_read_and_are_no_problem(self):
        t = self.tree(under("- a <- in hand", "  - b", "- c   <- in hand  "))
        self.assertEqual((nodes(t), t["problems"]),
                         ([(1, "a", None, True), (2, "b", None, False), (1, "c", None, True)], []))

    def test_only_the_mark_at_the_end_of_the_line_is_the_mark(self):
        t = self.tree(under("- a <- in hand <- in hand", "- b <- in hand, later", "- c <-in hand", "- <- in hand"))
        self.assertEqual((nodes(t), t["problems"]),
                         ([(1, "a <- in hand", None, True), (1, "b <- in hand, later", None, False),
                           (1, "c <-in hand", None, False), (1, "<- in hand", None, False)], []))


class Bound(Folder):
    """The read is bounded: at most 65,536 bytes, to the last line end."""

    def big(self, size):
        """A plan of exactly `size` bytes: GOOD, then nodes of 16 bytes each and a last one of 16 to 31."""
        raw = GOOD.encode()
        raw += b"".join(b"- node %08d\n" % i for i in range((size - len(raw)) // 16 - 1))
        return raw + b"- " + b"x" * (size - len(raw) - 3) + b"\n"

    def test_a_file_over_the_bound_is_read_to_the_last_line_end_within_it_with_one_problem(self):
        raw = self.big(bp.MOST + 4000)
        self.assertEqual((bp.MOST, len(raw)), (65536, 69536))
        whole = raw[:bp.MOST].decode().split("\n")[:-1]  # the last piece is a line the bound cuts in two
        self.assertNotEqual(raw[bp.MOST - 1:bp.MOST], b"\n")
        t = self.tree(raw)
        self.assertEqual(t["problems"], [MORE])
        self.assertEqual((t["aim"], nodes(t)[:8]), ("every loaf out of the oven by six", NODES))
        self.assertEqual([n["words"] for n in t["nodes"][8:]], [x[2:] for x in whole[len(GOOD.split("\n")) - 1:]])
        self.assertEqual(len(t["nodes"]), 8 + (bp.MOST - len(GOOD.encode())) // 16)

    def test_a_file_of_exactly_the_bound_is_read_whole_with_no_problem(self):
        raw = self.big(bp.MOST)
        self.assertEqual(len(raw), bp.MOST)
        t = self.tree(raw)
        self.assertEqual((t["problems"], t["nodes"][-1]["words"]), ([], raw.split(b"\n")[-2][2:].decode()))
        self.assertEqual(self.tree(raw + b"\n")["problems"], [MORE])

    def test_a_file_over_the_bound_with_no_line_end_gives_nothing_but_the_problem(self):
        t = self.tree(b"x" * (bp.MOST + 1))
        self.assertEqual((t["present"], t["nodes"], t["problems"]),
                         (True, [], [MORE, "no `## Tree` heading, so the plan has no node"]))

    def test_it_never_reads_more_than_the_bound(self):
        got, read = [], os.read

        def spy(fd, n):
            raw = read(fd, n)
            got.append((n, len(raw)))
            return raw

        for raw in (b"- a\n", self.big(bp.MOST), self.big(bp.MOST + 1), self.big(4 * bp.MOST)):
            self.put(raw)
            with mock.patch.object(bp.os, "read", spy), mock.patch("builtins.open") as other:
                bp.tree(self.project)
            self.assertEqual(other.call_count, 0)  # the one read is the only way in
        self.assertEqual(got, [(bp.MOST, 4), (bp.MOST, bp.MOST), (bp.MOST, bp.MOST), (bp.MOST, bp.MOST)])


class NeverRaises(Folder):
    """tree() never raises, and never opens a path that is not a regular file."""

    def unread(self, why, path=None):
        return [f"{path or self.file} cannot be read ({why})"]

    def not_opened(self, pipes=()):
        """The tree of a path that must not be opened: the open is counted, and a FIFO's read cannot hang the run."""
        with mock.patch.object(bp.os, "open", wraps=os.open) as opened:
            t = tb.within(self, lambda: bp.tree(self.project), pipes)
        self.assertEqual(opened.call_count, 0)
        self.assertEqual((t["present"], t["aim"], t["nodes"]), (True, None, []))
        self.assertEqual(t["problems"], [f"{self.file} is not a regular file, so it is not opened"])

    def test_a_nul_byte_in_the_path_is_one_problem(self):  # a ValueError, not an OSError
        p = SimpleNamespace(records=str(self.records) + "/a\x00b")
        t = bp.tree(p)
        self.assertEqual((t["present"], t["nodes"]), (True, []))
        self.assertEqual(t["problems"], self.unread("ValueError", Path(p.records) / "plan.md"))

    def test_bytes_that_are_not_utf_8_are_replaced_and_the_tree_is_read(self):
        t = self.tree(GOOD.encode().replace(b"the dough", b"the d\xff\xfegh").replace(b"every loaf", b"\xc3 loaf"))
        self.assertEqual(t["aim"], "\ufffd loaf out of the oven by six")
        self.assertEqual(nodes(t), [NODES[0], (2, "the d\ufffd\ufffdgh", None, False)] + NODES[2:])
        self.assertEqual(t["problems"], [])

    def test_a_file_of_bytes_that_are_no_text_at_all_is_read_without_an_error(self):
        t = self.tree(bytes(range(256)) * 16)
        self.assertEqual((t["present"], t["problems"][-1]), (True, "no `## Tree` heading, so the plan has no node"))

    @unittest.skipUnless(hasattr(os, "mkfifo"), "no os.mkfifo on this machine")
    def test_a_fifo_is_never_opened_and_is_one_problem(self):
        os.mkfifo(self.file)
        self.not_opened([self.file])

    def test_a_folder_is_never_opened_and_is_one_problem(self):
        self.file.mkdir()
        self.not_opened()

    def test_a_link_is_never_followed_not_even_to_a_regular_file(self):
        (self.records / "real.md").write_text(GOOD, encoding="utf-8")
        self.file.symlink_to(self.records / "real.md")
        self.not_opened()
        self.file.unlink()
        self.file.symlink_to(self.records / "gone.md")  # a link to nothing is still a path, and not a regular file
        self.not_opened()

    @unittest.skipUnless(hasattr(os, "mkfifo"), "no os.mkfifo on this machine")
    def test_a_path_that_becomes_a_fifo_after_the_first_look_is_not_read_and_does_not_wait(self):
        self.put()
        regular = os.lstat(self.file)
        self.file.unlink()
        os.mkfifo(self.file)
        with mock.patch.object(bp.os, "lstat", return_value=regular), \
                mock.patch.object(bp.os, "read", wraps=os.read) as read:
            t = tb.within(self, lambda: bp.tree(self.project), [self.file])
        self.assertEqual(read.call_count, 0)
        self.assertEqual((t["present"], t["nodes"], t["problems"]), (True, [], self.unread("OSError")))

    def test_a_path_that_becomes_a_link_after_the_first_look_is_not_followed(self):
        self.put()
        regular = os.lstat(self.file)
        (self.records / "real.md").write_text(GOOD, encoding="utf-8")
        self.file.unlink()
        self.file.symlink_to(self.records / "real.md")
        with mock.patch.object(bp.os, "lstat", return_value=regular):
            t = bp.tree(self.project)
        self.assertEqual((t["nodes"], t["problems"]), ([], self.unread("OSError")))

    def test_a_file_that_may_not_be_read_is_one_problem(self):
        self.put()
        for error in (PermissionError(13, "no"), OSError(5, "no"), ValueError("no")):
            with self.subTest(error=error), mock.patch.object(bp.os, "open", side_effect=error):
                t = bp.tree(self.project)
                self.assertEqual((t["present"], t["nodes"], t["problems"]),
                                 (True, [], self.unread(error.__class__.__name__)))

    def test_a_file_removed_after_the_first_look_is_no_plan_file(self):
        self.put()
        with mock.patch.object(bp.os, "open", side_effect=FileNotFoundError(2, "gone")):
            self.assertEqual(bp.tree(self.project)["present"], False)

    def test_the_handle_is_closed_when_the_read_fails(self):
        self.put()
        with mock.patch.object(bp.os, "read", side_effect=OSError(5, "no")), \
                mock.patch.object(bp.os, "close", wraps=os.close) as close:
            t = bp.tree(self.project)
        self.assertEqual((close.call_count, t["problems"]), (1, self.unread("OSError")))


AIM = "aim: every loaf out of the oven by six (the owner's words, 2026-03-01, d20260301-aaaaaa)"
MEASURE = "measure: 41 of 60 loaves by six; the second oven moved it (2026-03-09)"
SIZE_3 = f"""{AIM}
{MEASURE}
├─ the morning bake (serves: bread on the shelf at opening)
│  ├─ the dough (serves: not named)
│  │  ├─ mix the night before (serves: a shorter morning) <- the step in hand
│  │  └─ prove in the cold room (serves: not named)
│  └─ the ovens (serves: not named)
│     └─ a second oven (serves: not named)
└─ the counter (serves: not named)
   └─ a queue board (serves: not named)"""
SIZE_2 = f"""{AIM}
{MEASURE}
├─ the morning bake (serves: bread on the shelf at opening)
│  ├─ the dough (serves: not named)
│  └─ the ovens (serves: not named)
└─ the counter (serves: not named)
   └─ a queue board (serves: not named)"""
SIZE_1 = f"""{AIM}
{MEASURE}
└─ the morning bake (serves: bread on the shelf at opening)
   └─ the dough (serves: not named)
      └─ mix the night before (serves: a shorter morning) <- the step in hand"""
NOT_NAMED = " (serves: not named)"


def plain(text):
    """A plan's text as the view draws it for an output that cannot hold the box characters."""
    return text.replace("├─", "|-").replace("└─", "`-").replace("│", "|")


class View(Folder):
    """text(project, size): the aim, the measure, the nodes the size shows with their branch characters, then the
    problems."""

    def text(self, text=GOOD, size=3):
        self.put(text)
        return bp.text(self.project, size)

    def drawn(self, text, size=3):
        """The node lines of a plan's text, each without its `(serves: not named)`."""
        got = self.text(text, size).split("\n")[2:]
        return [x.replace(NOT_NAMED, "") for x in got if not x.startswith(("problem: ", "step in hand", "2 steps"))]

    def test_size_3_is_every_node_size_2_is_levels_1_and_2_and_size_1_is_the_path_to_the_step_in_hand(self):
        self.put()
        self.assertEqual([bp.text(self.project, n) for n in (3, 2, 1)], [SIZE_3, SIZE_2, SIZE_1])

    def test_the_file_holds_no_branch_character_and_the_view_draws_them(self):
        self.assertEqual([c for c in "├└│─" if c in GOOD], [])
        self.assertEqual(self.drawn(under("- a", "  - b", "    - c", "- d", "  - e", "  - f", "    - g", "  - h")),
                         ["├─ a", "│  └─ b", "│     └─ c", "└─ d", "   ├─ e", "   ├─ f", "   │  └─ g", "   └─ h"])
        self.assertEqual(self.drawn(under("- a", "  - b", "    - c", "      - d", "    - e", "  - f", "- g")),
                         ["├─ a", "│  ├─ b", "│  │  ├─ c", "│  │  │  └─ d", "│  │  └─ e", "│  └─ f", "└─ g"])
        self.assertEqual(self.drawn(under("- a")), ["└─ a"])
        self.assertEqual(self.drawn(under()), [])

    def test_with_no_node_in_hand_size_1_prints_what_size_2_prints_and_one_line_saying_so(self):
        plain = GOOD.replace(" <- in hand", "")
        size_2 = self.text(plain, 2)
        self.assertEqual(size_2, SIZE_2)
        self.assertEqual(self.text(plain, 1), size_2 + "\nstep in hand: not marked")
        self.assertNotIn("step in hand", self.text(plain, 3))
        self.assertNotIn("the step in hand", self.text(plain, 3))

    def test_with_two_nodes_in_hand_size_1_prints_every_path_with_shared_ancestors_and_their_count(self):
        two = GOOD.replace("- a second oven", "- a second oven <- in hand")
        self.assertEqual(self.text(two, 1), f"""{AIM}
{MEASURE}
└─ the morning bake (serves: bread on the shelf at opening)
   ├─ the dough (serves: not named)
   │  └─ mix the night before (serves: a shorter morning) <- the step in hand
   └─ the ovens (serves: not named)
      └─ a second oven (serves: not named) <- the step in hand
2 steps in hand""")
        self.assertNotIn("steps in hand", self.text(two, 2) + self.text(two, 3))
        three = two.replace("- the counter", "- the counter <- in hand")
        got = self.text(three, 1).split("\n")
        self.assertEqual(got[2:4] + got[-2:], [
            "├─ the morning bake (serves: bread on the shelf at opening)", "│  ├─ the dough (serves: not named)",
            "└─ the counter (serves: not named) <- the step in hand", "3 steps in hand"])

    def test_a_node_in_hand_above_another_node_in_hand_is_one_path(self):
        self.assertEqual(self.drawn(under("- a", "  - b <- in hand", "    - c", "      - d <- in hand", "  - e"), 1),
                         ["└─ a", "   └─ b <- the step in hand", "      └─ c", "         └─ d <- the step in hand"])

    def test_size_2_does_not_show_a_step_in_hand_below_level_2(self):
        self.assertNotIn("the step in hand", self.text(GOOD, 2))
        self.assertEqual(self.drawn(under("- a", "  - b <- in hand", "    - c"), 2),
                         ["└─ a", "   └─ b <- the step in hand"])

    def test_with_no_aim_line_or_no_measure_line_it_says_not_named_and_the_tree_prints(self):
        tree = GOOD[GOOD.index("## Tree"):]
        for size, whole in ((3, SIZE_3), (2, SIZE_2), (1, SIZE_1)):
            with self.subTest(size=size):
                rest = whole.split("\n")[2:]
                self.assertEqual(self.text(tree, size).split("\n"), ["aim: not named", "measure: not named"] + rest)
                self.assertEqual(self.text(GOOD.replace("aim: every", "goal: every"), size).split("\n")[:2],
                                 ["aim: not named", MEASURE])
                got = self.text(GOOD.replace("measure: 41", "measure:\nwas: 41"), size)
                self.assertEqual(got.split("\n")[:2], [AIM, "measure: not named"])

    def test_an_aim_or_a_measure_with_no_date_or_no_decision_says_which_is_not_named(self):
        for drop, aim, measure in (
                ("said", AIM.replace("2026-03-01", "date not named"), MEASURE),
                ("decision", AIM.replace("d20260301-aaaaaa", "decision not named"), MEASURE),
                ("measured", AIM, MEASURE.replace("2026-03-09", "date not named"))):
            with self.subTest(drop=drop):
                text = "\n".join(x for x in GOOD.split("\n") if not x.startswith(drop + ":"))
                self.assertEqual(self.text(text).split("\n")[:2], [aim, measure])
                self.assertEqual(self.text(text).split("\n")[2:], SIZE_3.split("\n")[2:])

    def test_a_line_whose_level_does_not_read_prints_one_level_under_the_line_above_with_its_problem_line(self):
        problem = "problem: " + NO_LEVEL.format(n=11, why=NOT_SPACES, level=3)
        for size, want in ((3, ["└─ a", "   ├─ b", "   │  └─ tab", "   └─ c <- the step in hand", problem]),
                           (2, ["└─ a", "   ├─ b", "   └─ c <- the step in hand", problem]),
                           (1, ["└─ a", "   └─ c <- the step in hand", problem])):
            with self.subTest(size=size):
                got = self.text(under("- a", "  - b", "\t- tab", "  - c <- in hand"), size).split("\n")[2:]
                self.assertEqual([x.replace(NOT_NAMED, "") for x in got], want)

    def test_a_line_that_is_neither_a_node_nor_serves_prints_as_a_node_with_its_problem_line(self):
        got = self.text(under("- a", "  carried over", "- b")).split("\n")[2:]
        self.assertEqual(got, ["├─ a (serves: not named)", "│  └─ carried over (serves: not named)",
                               "└─ b (serves: not named)", "problem: " + NEITHER.format(n=10)])

    def test_an_unknown_part_prints_one_problem_line_and_the_tree_prints(self):
        for size, whole in ((3, SIZE_3), (2, SIZE_2), (1, SIZE_1)):
            with self.subTest(size=size):
                self.assertEqual(self.text(GOOD + "## Rows\n- a row\n", size), whole + (
                    "\nproblem: line 19: `## Rows` is not a part of a plan (## Tree), so its lines are not read"))

    def test_the_problems_print_after_the_tree_in_file_order_at_every_size(self):
        text = GOOD.replace("said:", "aim: again\nsaid:") + "- the yard\n      - far\n  serves: x\n## Rows\n"
        want = ["problem: line 3: a second `aim:` line; the first one counts",
                "problem: " + NO_LEVEL.format(n=21, why="level 4 straight under level 1, a jump of 3 levels",
                                              level=2),
                "problem: line 23: `## Rows` is not a part of a plan (## Tree), so its lines are not read"]
        for size in (3, 2, 1):
            with self.subTest(size=size):
                got = self.text(text, size).split("\n")
                self.assertEqual(got[-3:], want)
                self.assertEqual(got[0], AIM)
        self.assertEqual(self.text(text, 3).split("\n")[-5:-3], ["└─ the yard (serves: not named)",
                                                                  "   └─ far (serves: x)"])

    def test_at_most_5_problem_lines_print_at_any_size_then_one_line_with_the_count_of_the_rest(self):
        for size in (3, 2, 1):
            with self.subTest(size=size):
                got = self.text(under("- a", *["\t- b"] * 5), size).split("\n")
                self.assertEqual([x for x in got if "problem" in x],
                                 ["problem: " + NO_LEVEL.format(n=n, why=NOT_SPACES, level=2) for n in range(10, 15)])
                got = self.text(under("- a", *["\t- b"] * 12), size).split("\n")
                self.assertEqual([x for x in got if "problem" in x], [
                    "problem: " + NO_LEVEL.format(n=n, why=NOT_SPACES, level=2) for n in range(10, 15)] + [
                    "7 more problems are not printed: a print shows the first 5"])
                self.assertEqual(got[-1], "7 more problems are not printed: a print shows the first 5")

    def test_no_size_prints_more_than_262_144_characters_and_a_longer_print_is_cut_at_a_line_end(self):
        says = "(cut at 262,144 characters, at a line end: the rest of the plan is not printed)"
        self.put((HEAD + "## Tree\n").encode() + b"- a\n" * 16000)
        whole = "\n".join(bp.lines(bp.tree(self.project), 3))
        self.assertGreater(len(whole), 262144)
        for size in (3, 2, 1):
            with self.subTest(size=size):
                got = bp.text(self.project, size)
                self.assertLessEqual(len(got), 262144)
                self.assertGreater(len(got), 262144 - 30 - len(says))
                self.assertEqual(got.split("\n")[-2:], ["├─ a (serves: not named)", says])
                self.assertTrue(whole.startswith(got[:-len(says)]))
        self.put((HEAD + "## Tree\n").encode() + b"- a\n" * 9000)  # under the limit: not cut
        self.assertEqual(bp.text(self.project, 3).split("\n")[-1], "└─ a (serves: not named)")

    def test_a_file_over_the_bound_prints_what_was_read_and_one_problem_line(self):
        raw = Bound.big(self, bp.MOST + 4000)
        for size, whole in ((2, SIZE_2), (1, SIZE_1)):
            with self.subTest(size=size):
                got = self.text(raw, size).split("\n")
                self.assertEqual(got[:2] + got[-1:], [AIM, MEASURE, "problem: " + MORE])
                self.assertEqual(got[2:5], whole.split("\n")[2:5])
        got = self.text(raw, 3).split("\n")
        self.assertEqual(len(got), 2 + 8 + (bp.MOST - len(GOOD.encode())) // 16 + 1)
        self.assertEqual(got[-2:], [f"└─ node {(bp.MOST - len(GOOD.encode())) // 16 - 1:08d} (serves: not named)",
                                    "problem: " + MORE])

    def test_a_path_that_is_not_a_regular_file_prints_one_line_saying_so_and_the_two_first_lines(self):
        self.file.mkdir()
        for size in (3, 2):
            self.assertEqual(bp.text(self.project, size).split("\n"), [
                "aim: not named", "measure: not named",
                f"problem: {self.file} is not a regular file, so it is not opened"])
        self.assertEqual(bp.text(self.project, 1).split("\n")[2:], [
            "step in hand: not marked", f"problem: {self.file} is not a regular file, so it is not opened"])

    def test_a_file_that_cannot_be_read_prints_one_line_saying_so(self):
        self.put()
        with mock.patch.object(bp.os, "open", side_effect=PermissionError(13, "no")):
            self.assertEqual(bp.text(self.project, 3).split("\n")[2:],
                             [f"problem: {self.file} cannot be read (PermissionError)"])
        nul = SimpleNamespace(records=str(self.records) + "/a\x00b")
        self.assertEqual(bp.text(nul, 3).split("\n")[2:],
                         [f"problem: {nul.records}/plan.md cannot be read (ValueError)"])

    def test_bytes_that_are_not_utf_8_are_replaced_and_the_tree_prints(self):
        got = self.text(GOOD.encode().replace(b"the dough", b"the d\xff\xfegh").replace(b"every loaf", b"\xc3 loaf"))
        self.assertEqual(got,
                         SIZE_3.replace("the dough", "the d\ufffd\ufffdgh").replace("every loaf", "\ufffd loaf"))

    def test_a_mark_written_twice_and_words_that_hold_serves_print_as_words(self):
        got = self.text(under("- a <- in hand <- in hand", "  - serves: the till", "    serves: two"))
        self.assertEqual(got.split("\n")[2:], ["└─ a <- in hand (serves: not named) <- the step in hand",
                                               "   └─ serves: the till (serves: two)"])

    def test_with_no_plan_file_it_is_one_line_naming_the_path_and_the_example(self):
        for size in (1, 2, 3):
            got = bp.text(self.project, size)
            self.assertEqual(len(got.split("\n")), 1)
            self.assertTrue(got.startswith(f"bakehouse plan: no plan here: {self.file} is absent."), got)
            self.assertTrue(got.endswith(str(TESTS.parent.parent / "templates" / "plan.md")), got)

    def test_a_size_that_is_not_1_2_or_3_is_refused(self):
        self.put()
        for size in (0, 4, "2", None, 2.5, True):
            with self.subTest(size=size), self.assertRaises(ValueError) as e:
                bp.text(self.project, size)
            self.assertEqual(str(e.exception), f"a plan's size is 1, 2 or 3, not {size!r}")


class Controller(unittest.TestCase):
    """kept(): the one place a size is decided."""

    def nodes(self, *levels, hand=()):
        return [{"level": lv, "words": str(i), "serves": None, "inHand": i in hand} for i, lv in enumerate(levels)]

    def test_each_size_gives_the_indexes_it_shows_in_file_order(self):
        ns = self.nodes(1, 2, 3, 3, 2, 3, 4, 1, 2, hand=(6,))
        self.assertEqual([bp.kept(ns, size) for size in (3, 2, 1)],
                         [[0, 1, 2, 3, 4, 5, 6, 7, 8], [0, 1, 4, 7, 8], [0, 4, 5, 6]])

    def test_size_1_keeps_every_node_in_hand_and_no_node_twice(self):
        ns = self.nodes(1, 2, 3, 3, 2, 3, 4, 1, 2, hand=(1, 2, 3, 6, 8))
        self.assertEqual(bp.kept(ns, 1), [0, 1, 2, 3, 4, 5, 6, 7, 8])
        self.assertEqual(bp.kept(self.nodes(1, 1, 2, 1, hand=(1,)), 1), [1])

    def test_with_no_node_in_hand_size_1_is_size_2_and_with_no_node_every_size_is_empty(self):
        ns = self.nodes(1, 2, 3, 1)
        self.assertEqual((bp.kept(ns, 1), bp.kept(ns, 2)), ([0, 1, 3], [0, 1, 3]))
        self.assertEqual([bp.kept([], size) for size in (1, 2, 3)], [[], [], []])

    def test_size_2_with_the_paths_is_levels_1_and_2_and_each_node_in_hand_with_its_ancestors(self):
        ns = self.nodes(1, 2, 3, 3, 2, 3, 4, 1, 2, hand=(6,))
        self.assertEqual((bp.kept(ns, 2, True), bp.kept(ns, 2, False)), ([0, 1, 4, 5, 6, 7, 8], [0, 1, 4, 7, 8]))


class Largest(Folder):
    """The largest file the reader takes is drawn in a time that grows with its lines, not with their square."""

    def test_a_root_with_thousands_of_nodes_in_hand_under_it_is_drawn_at_every_size_in_seconds(self):
        raw = (HEAD + "## Tree\n- a\n").encode()
        raw += b"  - b <- in hand\n" * ((bp.MOST - len(raw)) // 17)
        self.put(raw)
        start = time.monotonic()
        got = [bp.text(self.project, size).split("\n") for size in (1, 2, 3)]
        self.assertLess(time.monotonic() - start, 5)
        n = (bp.MOST - len((HEAD + "## Tree\n- a\n").encode())) // 17
        self.assertGreater(n, 3800)
        self.assertEqual([len(x) for x in got], [2 + 1 + n + 1, 2 + 1 + n, 2 + 1 + n])
        self.assertEqual((got[0][3], got[0][-2], got[0][-1]), (
            "   ├─ b (serves: not named) <- the step in hand", "   └─ b (serves: not named) <- the step in hand",
            f"{n} steps in hand"))


class Session(Folder):
    """session_text(): one heading line, then the largest cut of the plan that fits the limit."""
    WIDE = GOOD + "".join(f"    - tray {i}\n" for i in range(12))  # 20 nodes; 12 of them of level 3 at the end
    MORE = "`bakehouse plan --size 3` prints every node)"

    def setUp(self):
        super().setUp()
        self.head = f"The plan ({self.file}; `bakehouse plan` prints it):"

    def test_with_no_path_it_is_none(self):
        self.assertIsNone(bp.session_text(self.project))

    def test_it_is_one_heading_line_then_the_whole_tree_when_that_fits_6000_characters(self):
        self.put()
        self.assertEqual(bp.session_text(self.project), self.head + "\n" + SIZE_3)
        self.put(HEAD + "## Tree\n" + "- a\n" * 400)
        self.assertLessEqual(len(bp.session_text(self.project)), 6000)
        self.assertEqual(bp.session_text(self.project, 12000), self.head + "\n" + bp.text(self.project, 3))

    def test_the_largest_cut_that_fits_is_printed_and_each_cut_adds_one_line_naming_size_3(self):
        self.put(self.WIDE)
        whole = self.head + "\n" + bp.text(self.project, 3)
        mid = "\n".join([self.head, AIM, MEASURE, "├─ the morning bake (serves: bread on the shelf at opening)",
                         "│  ├─ the dough (serves: not named)",
                         "│  │  └─ mix the night before (serves: a shorter morning) <- the step in hand",
                         "│  └─ the ovens (serves: not named)", "└─ the counter (serves: not named)",
                         "   └─ a queue board (serves: not named)",
                         "(cut to levels 1 and 2 and each path to a step in hand, 6 of 20 nodes: " + self.MORE])
        paths = "\n".join([self.head, SIZE_1, "(cut to size 1, 3 of 20 nodes: " + self.MORE])
        self.assertEqual(sorted(map(len, (whole, mid, paths))), [len(paths), len(mid), len(whole)])
        for limit, want in ((len(whole), whole), (len(whole) - 1, mid), (len(mid), mid), (len(mid) - 1, paths),
                            (len(paths), paths)):
            self.assertEqual(bp.session_text(self.project, limit), want, limit)
        limit = len(paths) - 1
        got = bp.session_text(self.project, limit).split("\n")
        self.assertEqual(got[-1], f"(cut at {limit:,} characters, at a line end: " + self.MORE)
        self.assertEqual(got[:-1], paths.split("\n")[:len(got) - 1])
        self.assertEqual(len(got), 6)  # the heading, the aim, the measure, two of the path's three nodes, the line

    def test_it_is_never_longer_than_the_limit_its_says_so_line_included(self):
        self.put(self.WIDE)
        whole = len(self.head) + 1 + len(bp.text(self.project, 3))
        self.assertEqual([n for n in range(whole + 2) if len(bp.session_text(self.project, n)) > n], [])

    def test_it_never_raises(self):
        self.put()
        with mock.patch.object(bp, "tree", side_effect=ValueError("y" * 9000)):  # not an OSError
            t = bp.session_text(self.project)
        self.assertEqual((len(t), len(t.splitlines())), (6000, 1))
        self.assertTrue(t.startswith("bakehouse plan: the plan could not be read (ValueError('yyy"), t[:80])
        self.assertTrue(t.endswith("y): run `bakehouse plan`"))
        self.assertIn("AttributeError", bp.session_text(None))
        self.file.unlink()
        self.file.mkdir()  # a path that is not a regular file: the heading, then the line saying so
        self.assertEqual(bp.session_text(self.project).split("\n")[::3],
                         [self.head, f"problem: {self.file} is not a regular file, so it is not opened"])

    def test_the_largest_file_is_cut_in_seconds_without_its_whole_text_being_built(self):
        raw = (HEAD + "## Tree\n").encode()
        self.put(raw + b"- a <- in hand\n" * ((bp.MOST - len(raw)) // 15))
        real, read = bp.lines, []

        def counted(*args, **more):
            for x in real(*args, **more):
                read.append(x)
                yield x

        with mock.patch.object(bp, "lines", counted):
            start = time.monotonic()
            got = bp.session_text(self.project)
            self.assertLess(time.monotonic() - start, 5)
        self.assertLessEqual(len(got), 6000)
        self.assertEqual(got.split("\n")[-1], "(cut at 6,000 characters, at a line end: " + self.MORE)
        self.assertGreater(len(bp.tree(self.project)["nodes"]), 4000)
        self.assertLess(len(read), 1000)  # four cuts are tried, and each stops reading at the limit


class Command(rf.Project):
    """`bakehouse plan` in a scratch project with a records worktree."""

    def plan(self, *args, cwd=None, **more):
        p = subprocess.run([sys.executable, str(rf.BAKEHOUSE), "plan", *args], cwd=cwd or self.repo,
                           capture_output=True, text=True, encoding="utf-8", env=dict(self.env, **more))
        return p.returncode, p.stdout, p.stderr

    def test_an_output_that_cannot_hold_the_box_characters_gets_the_tree_in_plain_characters_and_exit_0(self):
        self.put(GOOD.replace("the dough", "the p\u00e2te"))
        for size, whole in ((1, SIZE_1), (3, SIZE_3)):
            rc, out, err = self.plan("--size", str(size), PYTHONIOENCODING="ascii")
            self.assertEqual((rc, err), (0, ""))
            self.assertEqual(out, plain(whole).replace("the dough", "the p?te") + "\n")
        self.assertEqual(plain(SIZE_3).split("\n")[2:6], [
            "|- the morning bake (serves: bread on the shelf at opening)", "|  |- the dough (serves: not named)",
            "|  |  |- mix the night before (serves: a shorter morning) <- the step in hand",
            "|  |  `- prove in the cold room (serves: not named)"])

    def put(self, text=GOOD):
        (self.records / "plan.md").write_text(text, encoding="utf-8")

    def test_it_prints_the_text_at_size_3_by_default_and_at_the_size_named(self):
        self.put()
        self.assertEqual(self.plan(), (0, SIZE_3 + "\n", ""))
        for size, whole in ((1, SIZE_1), (2, SIZE_2), (3, SIZE_3)):
            self.assertEqual(self.plan("--size", str(size)), (0, whole + "\n", ""))
        self.assertEqual(self.plan("--size", "1", "--repo", str(self.repo), cwd=self.t), (0, SIZE_1 + "\n", ""))

    def test_a_size_that_is_not_1_2_or_3_and_a_word_it_does_not_take_are_exit_2(self):
        self.put()
        for args in (("--size", "4"), ("--size", "two"), ("--size",), ("tree",), ("--json",)):
            rc, out, err = self.plan(*args)
            self.assertEqual((rc, out), (2, ""), args)
            self.assertIn("usage: bakehouse plan", err)

    def test_outside_a_team_it_is_exit_3_and_when_setup_is_needed_exit_4(self):
        self.put()
        d = self.t / "plain"
        subprocess.run(["git", "init", "-q", str(d)], check=True, env=self.env)
        rc, out, err = self.plan(cwd=d)
        self.assertEqual((rc, out), (3, ""))
        self.assertIn("bakehouse plan: ", err)
        self.assertIn("no team here", err)
        self.git(self.repo, "config", "--unset", "bakehouse.records")
        rc, out, err = self.plan()
        self.assertEqual((rc, out), (4, ""))
        self.assertTrue(err.startswith("bakehouse: "), err)

    def test_with_no_plan_file_it_prints_one_line_naming_the_path_and_the_example_and_exits_0(self):
        rc, out, err = self.plan()
        self.assertEqual((rc, err, len(out.splitlines())), (0, "", 1))
        self.assertIn(f"{self.records / 'plan.md'} is absent", out)
        self.assertIn(str(rf.RUNTIME.parent / "templates" / "plan.md"), out)

    def test_it_writes_nothing(self):
        self.put()
        self.git(self.records, "add", "-A")
        self.git(self.records, "commit", "-q", "-m", "the plan")
        for size in ("1", "2", "3"):
            self.assertEqual(self.plan("--size", size)[0], 0)
        self.assertEqual(self.git(self.records, "status", "--porcelain"), "")
        self.assertEqual(self.git(self.repo, "status", "--porcelain"), "")

    def test_bin_bakehouse_lists_plan_after_board(self):
        p = subprocess.run([sys.executable, str(rf.BAKEHOUSE)], capture_output=True, text=True, env=self.env)
        self.assertEqual(p.returncode, 2)
        self.assertIn("|board|plan|roles|", p.stderr)
        self.assertIn("\n  bakehouse plan [--size 1|2|3] [--repo <folder>]   ",
                      rf.BAKEHOUSE.read_text(encoding="utf-8"))


class Ledgers(rf.Project):
    """`bakehouse record ledgers` commits a changed plan.md, by name."""

    def test_a_changed_plan_file_is_committed_and_with_none_the_commit_is_as_before(self):
        self.write(self.records, {"TOOLS.md": "a lesson\n", "notes.md": "n\n"})
        rc, out = self.bakehouse("record", "ledgers", "-m", "W-1: records")
        self.assertEqual(rc, 0, out)
        names = ["show", "--format=", "--name-only", "HEAD"]
        self.assertEqual(self.git(self.records, *names).splitlines(), ["TOOLS.md"])
        self.write(self.records, {"plan.md": GOOD, "TOOLS.md": "a lesson\nanother\n"})
        rc, out = self.bakehouse("record", "ledgers", "-m", "W-1: the plan")
        self.assertEqual(rc, 0, out)
        self.assertEqual(sorted(self.git(self.records, *names).splitlines()), ["TOOLS.md", "plan.md"])
        self.write(self.records, {"plan.md": GOOD.replace(" <- in hand", "")})
        rc, out = self.bakehouse("record", "ledgers", "-m", "W-1: the mark moved")
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.git(self.records, *names).splitlines(), ["plan.md"])
        left = self.git(self.records, "status", "--porcelain").splitlines()
        self.assertIn("?? notes.md", left)  # a file that is not on the list is left
        self.assertEqual([x for x in left if "plan.md" in x], [])


class Built(unittest.TestCase):
    """The module as it is built: run directly, under Python 3.9, and what it imports."""
    FILE = rf.RUNTIME / "bakehouse_plan.py"

    def test_run_directly_the_module_names_its_command(self):
        p = subprocess.run([sys.executable, str(self.FILE)], capture_output=True, text=True)
        self.assertEqual((p.returncode, p.stdout), (2, ""))
        self.assertIn("bakehouse_plan.py is the `bakehouse plan` command", p.stderr)
        self.assertIn("bin/bakehouse plan", p.stderr)

    def test_the_example_is_a_plan_with_made_up_words_that_reads_with_no_problem(self):
        example = rf.RUNTIME.parent / "templates"
        self.assertEqual(bp.EXAMPLE, example / "plan.md")
        self.assertEqual((example / "plan.md").read_text(encoding="utf-8"), GOOD)  # this file's made-up plan
        t = bp.tree(SimpleNamespace(records=example))
        self.assertEqual((t["problems"], len(t["nodes"]), sum(n["inHand"] for n in t["nodes"])), ([], 8, 1))

    @unittest.skipUnless(pc.old_python(), "no python3 older than 3.10 on this machine")
    def test_the_module_loads_under_python_3_9_and_reads_a_plan_there(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "plan.md").write_text(GOOD, encoding="utf-8")
            code = ("import sys, types; sys.path.insert(0, sys.argv[1]); import bakehouse_plan as bp; "
                    "sys.stdout.buffer.write(bp.text(types.SimpleNamespace(records=sys.argv[2]), 1).encode())")
            p = subprocess.run([pc.old_python(), "-c", code, str(rf.RUNTIME), d], capture_output=True,
                               env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
        self.assertEqual((p.returncode, p.stdout.decode(), p.stderr), (0, SIZE_1, b""))

    @unittest.skipUnless(hasattr(sys, "stdlib_module_names"), "sys.stdlib_module_names is Python 3.10 or later")
    def test_it_imports_the_standard_library_and_locator_only_and_locator_inside_main(self):
        self.assertEqual(tf.imported(self.FILE) - set(sys.stdlib_module_names), {"bakehouse_counts", "locator"})
        with mock.patch.dict(sys.modules):
            sys.modules.pop("locator", None)
            sys.modules.pop("bakehouse_plan", None)
            __import__("bakehouse_plan")
            self.assertNotIn("locator", sys.modules)


if __name__ == "__main__":
    unittest.main()
