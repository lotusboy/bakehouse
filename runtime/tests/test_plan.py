"""Tests for BK80: a project's plan, one tree file `<records>/plan.md` with the owner's aim as its root
(runtime/bakehouse_plan.py). `tree()` is the one reader: the header's five keyed lines, the nodes in file order and the
problems as sentences. A fault never hides the tree. Standard library only; nothing outside a temporary folder is read
or written."""

import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))
sys.path.insert(0, str(TESTS.parent))
import bakehouse_plan as bp  # noqa: E402
import test_board as tb  # noqa: E402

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
NO_LEVEL = ("line {n}: its level does not read ({why}), so it is shown at level {level}, one level under the line "
            "above it")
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
            "said": "2026-03-01", "decision": "d20260301-aaaaaa",
            "measure": "41 of 60 loaves by six; the second oven moved it", "measured": "2026-03-09",
            "nodes": [{"level": lv, "words": w, "serves": s, "inHand": h} for lv, w, s, h in NODES], "problems": []})

    def test_with_no_plan_file_it_is_not_present_and_holds_nothing(self):
        t = bp.tree(self.project)
        self.assertEqual((t["present"], t["file"], t["aim"], t["nodes"], t["problems"]),
                         (False, str(self.file), None, [], []))
        self.assertEqual(bp.tree(SimpleNamespace(records=self.records / "gone"))["present"], False)
        (self.records / "a-file").write_text("x")  # a records path that is a file: no plan file either
        self.assertEqual(bp.tree(SimpleNamespace(records=self.records / "a-file"))["present"], False)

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
            f"line {n} of the header does not read: a header line is one of aim:, said:, decision:, measure:, "
            "measured:" for n in (3, 4)])
        self.assertEqual((t["aim"], t["said"], t["decision"], nodes(t)),
                         ("every loaf out of the oven by six", None, "d20260301-aaaaaa", NODES))

    def test_a_second_line_of_one_name_is_a_problem_and_the_first_counts(self):
        t = self.tree(GOOD.replace("said:", "aim: another aim\nsaid:").replace("## Tree", "# A second title\n## Tree"))
        self.assertEqual(t["problems"], [
            "line 3: a second `aim:` line; the first one counts",
            "line 9 of the header does not read: a header line is one of aim:, said:, decision:, measure:, measured:"])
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
    """A line whose level does not read is kept, one level under the line above it, with one problem line."""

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

    def test_lines_that_do_not_read_one_after_the_other_step_down_one_level_each(self):
        t = self.tree(under("- a", "\t- b", "\t- c", "- d"))
        self.assertEqual([n["level"] for n in t["nodes"]], [1, 2, 3, 1])
        self.assertEqual(t["problems"],
                         [NO_LEVEL.format(n=n, why=NOT_SPACES, level=lv) for n, lv in ((10, 2), (11, 3))])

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


if __name__ == "__main__":
    unittest.main()
