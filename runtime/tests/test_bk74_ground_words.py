"""BK74 expected (5) and (6): a `ground:` line is read by one rule (bakehouse_door.ground_words: quoted paths only, a
comma after a closing quote dropped, words outside quotes never read as paths); the door, decision.py and scents each
show a note for a line with dropped words. Standard library only. Each test builds a scratch project (test_scents');
nothing outside a temporary folder is read or written."""
import json
import subprocess
import sys
import unittest

import test_door
import test_scents as scents  # by module: a class imported by name would run its tests here too

sys.path.insert(0, str(scents.RUNTIME))
import bakehouse_door  # noqa: E402

NOTE = ("A1's ground: line has 3 words outside quotes, not read as paths (and, the, tests); the form is ground: "
        '"<path>" "<path>"')
PROBE = ("import argparse, json, sys; sys.path.insert(0, sys.argv[1]); import bakehouse_ground as g, decision; "
         "a = argparse.Namespace(repo=sys.argv[2], paths=[], leave_out=sys.argv[3], json=False); "
         "p = g.prepare(argparse.ArgumentParser(), a, '--task', 'probe')[0]; "
         "print(json.dumps(decision.ground_paths(p, sys.argv[3], note=sys.argv[4] == 'note')))")


class TestGroundWords(unittest.TestCase):
    def test_the_rule(self):
        for raw, paths, dropped in (
                ('"src/a.py" "src/many"', ["src/a.py", "src/many"], []),
                ('"src/a.py" `src/b.py`', ["src/a.py", "src/b.py"], []),  # a backtick reads as a double quote
                ('"src/a.py", "src/b.py",', ["src/a.py", "src/b.py"], []),  # a comma after a closing quote
                ('"src/a.py" , "src/b.py"', ["src/a.py", "src/b.py"], []),  # a token that is only commas
                ('"src/a.py","src/b.py"', ["src/a.py", "src/b.py"], []),
                ('"src/a.py" and the tests', ["src/a.py"], ["and", "the", "tests"]),
                ("src/a.py src/many", [], ["src/a.py", "src/many"]),  # words outside quotes are never paths
                ("the parser, and its tests", [], ["the", "parser,", "and", "its", "tests"]),
                ("'src/a.py' src/b\\ c.py", [], ["'src/a.py'", "src/b\\", "c.py"]),  # no single quote, no escape
                ('"src/a b.py" ""', ["src/a b.py"], []),
                ('"src/a.py" "src/b', ["src/a.py"], ['"src/b']),  # a quote left open
                ("", [], [])):
            with self.subTest(raw=raw):
                self.assertEqual(bakehouse_door.ground_words(raw), (paths, dropped))

    def test_the_two_readers_stop_at_the_same_copy(self):
        for line, paths, dropped in (('"src/a.py", "src/b.py" and more', ["src/a.py", "src/b.py"], ["and", "more"]),
                                     ("only words here", [], ["only", "words", "here"]),  # an empty list, not None
                                     ('"src/a.py"', ["src/a.py"], []),
                                     ("", None, None)):
            with self.subTest(line=line):
                text = f"- id: A1\n- ground: {line}\n\n- id: A2\n- ground: \"src/z.py\" other\n"
                self.assertEqual(bakehouse_door.item_ground(text, "A1"), paths)
                self.assertEqual(bakehouse_door.item_ground_dropped(text, "A1"), dropped)
        self.assertIsNone(bakehouse_door.item_ground("- id: A2\n- ground: \"src/z.py\"\n", "A1"))
        self.assertIsNone(bakehouse_door.item_ground_dropped("- id: A2\n- ground: \"src/z.py\"\n", "A1"))


class TestNotes(scents.Scratch):
    def setUp(self):
        super().setUp()
        self.backlog('- id: A1\n- ground: "src/a.py", and the tests\n\n- id: A2\n- ground: "src/b.py"\n\n'
                     "- id: A3\n- ground: the parser and its tests\n")
        for task in ("A1", "A3"):  # an earlier work order: it has a door event on record
            self.event("ops/events.jsonl", ts=self.stamp(2), kind="door", task=task, outcome="normal")

    def run_door(self, *args):
        return subprocess.run([str(test_door.BAKEHOUSE), "door", *args], cwd=self.repo, capture_output=True,
                              text=True, env=self.env)

    def probe(self, task, note="note"):
        p = subprocess.run([sys.executable, "-c", PROBE, str(scents.RUNTIME), str(self.repo), task, note],
                           cwd=self.repo, capture_output=True, text=True, env=self.env)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout), p.stderr

    def test_the_door_notes_an_earlier_line_and_routes_as_without_the_words(self):
        noted = self.run_door("--json", "--task", "A1", "--as-of", self.stamp(0))
        self.assertEqual(noted.returncode, 0, noted.stderr)
        self.assertEqual(noted.stderr, f"bakehouse door: note: {NOTE}\n")
        self.backlog('- id: A1\n- ground: "src/a.py"\n')
        plain = self.run_door("--json", "--task", "A1", "--as-of", self.stamp(0))
        self.assertEqual(plain.stderr, "")  # nothing outside quotes: no note
        a, b = json.loads(noted.stdout), json.loads(plain.stdout)
        self.assertEqual([p["path"] for p in a["ground"]["paths"]], ["src/a.py"])
        self.assertEqual((a["route"], a["reasons"], sorted(a)), (b["route"], b["reasons"], sorted(b)))

    def test_the_door_stops_on_an_earlier_line_with_no_quoted_path(self):
        self.backlog("- id: A3\n- ground: the parser and its tests\n")
        self.git(self.repo, "checkout", "-q", "-b", "lane/older")
        self.backlog('- id: A3\n- ground: "src/b.py"\n')  # an older copy with a path: not read in its place
        self.git(self.repo, "checkout", "-q", "main")
        p = self.run_door("--task", "A3")
        self.assertEqual((p.returncode, p.stdout), (2, ""), p.stderr)
        self.assertIn("bakehouse door: note: A3's ground: line has 5 words outside quotes, not read as paths (the, "
                      "parser, and, its, tests)", p.stderr)
        self.assertIn("A3's ground: line (in the working tree) names no path in quotes", p.stderr)

    def test_decision_reads_no_ground_from_words_and_prints_the_note_when_asked(self):
        self.assertEqual(self.probe("A1"), (["src/a.py"], f"decision: note: {NOTE}\n"))
        self.assertEqual(self.probe("A1", "quiet"), (["src/a.py"], ""))
        self.assertEqual(self.probe("A2"), (["src/b.py"], ""))
        paths, err = self.probe("A3")  # None, not []: outside_ground([], [x]) would call every path outside
        self.assertIsNone(paths)
        self.assertIn("decision: note: A3's ground: line has 5 words outside quotes", err)

    def test_scents_gives_ground_dropped_the_text_line_and_the_brief_blocks_second_line(self):
        out = json.loads(self.scents("--json").stdout)["workOrders"]
        self.assertEqual({o["task"]: (o["ground"], o["groundDropped"]) for o in out},
                         {"A1": (["src/a.py"], ["and", "the", "tests"]),
                          "A3": (None, ["the", "parser", "and", "its", "tests"])})
        self.assertEqual(json.loads(self.scents("--json", "--task", "A2").stdout)["workOrders"][0]["groundDropped"], [])
        line = "  ground: 3 words outside quotes were not read as paths (and, the, tests)"
        text = self.scents("--task", "A1").stdout.splitlines()
        self.assertEqual(text[1], line)
        self.assertTrue(text[0].startswith("scents: A1: 0 scents; "), text[0])
        self.assertEqual(self.scents("--brief", "--task", "A1").stdout.splitlines()[1], line)
        self.assertFalse([x for x in self.scents("--task", "A2").stdout.splitlines() if x.startswith("  ground:")])
        self.assertTrue(self.scents("--brief", "--task", "A2").stdout.splitlines()[1].startswith("Scents: "))


def load_tests(loader, tests, pattern):
    """Only this file's own tests: Scratch's base, test_door.Door, holds the door's tests (as test_scents)."""
    return unittest.TestSuite(case(n) for case in (TestGroundWords, TestNotes)
                              for n in sorted(case.__dict__) if n.startswith("test_"))


if __name__ == "__main__":
    unittest.main()
