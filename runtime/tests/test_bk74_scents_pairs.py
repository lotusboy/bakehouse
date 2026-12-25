"""BK74 expected (1) and (2): `bakehouse scents` holds each importer where/toward pair once in a block, with `from`
(the work orders it comes from, the block's own first); the text ends such a line "; also from <ids>" and gives one
line for the pairs under a ground folder. Standard library only. Each test builds a scratch project (test_scents');
nothing outside a temporary folder is read or written."""
import json
import sys
import unittest

import test_scents as scents  # by module: a class imported by name would run its tests here too

sys.path.insert(0, str(scents.RUNTIME))
import bakehouse_scents  # noqa: E402

PAIR = "points down toward src/c.py; where src/a.py; bakehouse door importers: src/c.py imports src/a.py (today's tree)"
SIX = ["evidence", "points", "smell", "task", "toward", "where"]


class TestPairs(scents.Scratch):
    def setUp(self):
        super().setUp()
        self.backlog('- id: A1\n- ground: "src/a.py"\n\n- id: A2\n- ground: "src/a.py" "src/b.py"\n\n'
                     '- id: A3\n- ground: "src/a.py"\n\n- id: A4\n- ground: "src/many/"\n\n'
                     '- id: A6\n- ground: "src/a.py" "src/c.py"\n')
        self.write("src/c.py", "import a\n")

    def write(self, rel, text):
        (self.repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (self.repo / rel).write_text(text)
        self.git(self.repo, "add", "--", rel)
        self.git(self.repo, "commit", "-q", "-m", rel)

    def window(self, *tasks):
        for task in tasks:  # a record in the window, so its scents enter the others' areas
            self.ask(task, upstream="the feed")

    def order(self, task):
        return json.loads(self.scents("--json", "--task", task).stdout)["workOrders"][0]

    def text(self, *args):
        return self.scents(*args).stdout.splitlines()

    def test_json_holds_a_pair_once_with_from(self):
        self.window("A1", "A2", "A3")
        o = self.order("A1")
        pairs = [s for s in o["scents"] if s["smell"] == "importer"]
        self.assertEqual([(s["task"], s["where"], s["toward"], s["from"]) for s in pairs],
                         [("A1", ["src/a.py"], "src/c.py", ["A1", "A2", "A3"])])
        self.assertEqual(sorted(pairs[0]), sorted([*SIX, "from"]))
        for s in o["scents"]:
            if s["smell"] != "importer":
                self.assertEqual(sorted(s), SIX, s)
        self.assertEqual(len(o["scents"]), 2, o["scents"])  # its upstream-named and the one pair (was 4 lines)
        self.assertEqual((o["reach"]["reach"], o["reach"]["side"]), ("R2", ["down"]))
        self.assertEqual(json.loads(self.scents("--json", "--task", "A1").stdout)["format"], 1)

    def test_text_one_source_prints_as_before_and_more_end_also_from(self):
        self.window("A1")
        out = self.text("--task", "A1")
        self.assertIn("  importer: " + PAIR, out)
        self.window("A2", "A3")
        out = self.text("--task", "A1")
        self.assertIn("  importer: " + PAIR + "; also from A2, A3", out)
        self.assertEqual(len([x for x in out if x.startswith("  importer")]), 1, out)
        self.assertTrue(out[0].startswith("scents: A1: 2 scents; start reach R2 "), out[0])

    def test_a_pair_only_others_have_names_the_first_and_the_rest(self):
        self.window("A1", "A3", "A6")  # src/c.py is in A6's ground: the pair is A1's and A3's, not its own
        o = self.order("A6")
        self.assertEqual([(s["task"], s["from"]) for s in o["scents"] if s["smell"] == "importer"],
                         [("A1", ["A1", "A3"])])
        self.assertIn("  importer (from A1): " + PAIR + "; also from A3", self.text("--task", "A6"))

    def test_the_paths_form_keeps_its_own_pair_with_no_task(self):
        self.window("A1", "A3")
        block = json.loads(self.scents("--json", "src/a.py").stdout)["paths"]
        self.assertEqual([(s["task"], s["from"]) for s in block["scents"] if s["smell"] == "importer"],
                         [(None, ["A1", "A3"])])
        out = self.text("src/a.py")
        self.assertIn("  importer: " + PAIR + "; also from A1, A3", out[out.index(
            next(x for x in out if x.startswith("scents: src/a.py:"))):])

    def test_fix1_f4_a_work_order_stands_once_in_from(self):
        """fix round 1, F4 (mutant M8): pairs() names a work order once in `from`, however often the pair comes
        from it, in the order first seen; the scents given are not changed. Through the function: the command gives
        a pair once a work order, so only pairs() itself can be handed a repeat."""
        one = bakehouse_scents.scent("importer", "A1", ["src/a.py"], "down", "src/c.py", "the record")
        two = bakehouse_scents.scent("importer", "A2", ["src/a.py"], "down", "src/c.py", "the record")
        got = bakehouse_scents.pairs([one, two, dict(one), dict(two), one])
        self.assertEqual([(s["task"], s["from"]) for s in got], [("A1", ["A1", "A2"])])
        self.assertNotIn("from", one)

    def test_a_ground_folder_prints_one_line_and_json_lists_each_pair(self):
        self.write("src/x.py", "import many.one\nimport many.two\n")
        self.write("src/y.py", "import many.one\n")
        self.window("A4")
        o = self.order("A4")
        self.assertEqual(sorted((s["where"][0], s["toward"]) for s in o["scents"] if s["smell"] == "importer"),
                         [("src/many/one.py", "src/x.py"), ("src/many/one.py", "src/y.py"),
                          ("src/many/two.py", "src/x.py")])
        out = self.text("--task", "A4")
        self.assertEqual([x for x in out if x.startswith("  importer")],
                         ["  importer: points down; where src/many/ (a ground folder): 3 pairs, 2 files in it imported "
                          "by 2 files, 2 of them outside it; most imported: src/many/one.py (2), src/many/two.py (1); "
                          "--json lists each pair"])
        self.assertTrue(out[0].startswith("scents: A4: 4 scents; "), out[0])  # the count is the pairs', not the lines'
        # fix round 1, F3: an importer inside the folder is counted as an importer, not as one outside it
        self.write("src/many/five.py", "import many.one\n")
        self.backlog('- id: A4\n- ground: "src/many/"\n\n- id: A7\n- ground: "src/many/one.py"\n')
        self.window("A7")
        self.assertEqual([x for x in self.text("--task", "A4") if x.startswith("  importer")],
                         ["  importer: points down; where src/many/ (a ground folder): 4 pairs, 2 files in it imported "
                          "by 3 files, 2 of them outside it; most imported: src/many/one.py (3), src/many/two.py (1); "
                          "--json lists each pair"])


def load_tests(loader, tests, pattern):
    """Only this file's own tests: Scratch's base, test_door.Door, holds the door's tests (as test_scents)."""
    return unittest.TestSuite(TestPairs(n) for n in sorted(TestPairs.__dict__) if n.startswith("test_"))


if __name__ == "__main__":
    unittest.main()
