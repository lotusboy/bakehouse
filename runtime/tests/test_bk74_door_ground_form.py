"""BK74 expected (7): at the door, a new work order (no door event on record) whose `ground:` line has words outside
quotes is refused under the gate id door:ground-form: exit 2, one gate-refused event, no route printed or recorded.
A work order with a door event gets the note; a replay (--as-of) and a run with paths refuse nothing. Standard library
only. Each test builds a scratch project (test_scents'); nothing outside a temporary folder is read or written."""
import json
import subprocess
import unittest

import test_door
import test_scents as scents  # by module: a class imported by name would run its tests here too

REFUSAL = ("bakehouse door: A1's ground: line (in the working tree) has text outside quotes (and, the, tests): "
           'write it as ground: "<path>" "<path>", each path in double quotes with a space between; no route is '
           "recorded\n")


class TestGroundForm(scents.Scratch):
    def setUp(self):
        super().setUp()
        self.backlog('- id: A1\n- ground: "src/a.py", and the tests\n\n- id: A2\n- ground: "src/a.py", "src/b.py",\n\n'
                     "- id: A3\n- ground: the parser and its tests\n")

    def run_door(self, *args):
        return subprocess.run([str(test_door.BAKEHOUSE), "door", *args], cwd=self.repo, capture_output=True,
                              text=True, env=self.env)

    def events(self):
        return [json.loads(x) for x in (self.records() / "ops" / "events.jsonl").read_text().splitlines()]

    def test_a_new_work_orders_line_with_words_is_refused_with_one_gate_event(self):
        for args in (["--task", "A1"], ["--json", "--task", "A1"]):
            with self.subTest(args=args):
                p = self.run_door(*args)
                self.assertEqual((p.returncode, p.stdout, p.stderr), (2, "", REFUSAL))
        got = self.events()
        self.assertEqual([(e["kind"], e["task"], e["gate"], e["outcome"], e["purpose"]) for e in got],
                         [("gate-refused", "A1", "door:ground-form", "refused", "bakehouse door refused")] * 2)
        self.assertEqual(got[0]["note"], REFUSAL.strip())  # no route recorded: no door event, so it stays new

    def test_a_new_line_with_no_quoted_path_is_refused_under_the_same_gate(self):
        p = self.run_door("--task", "A3")
        self.assertEqual((p.returncode, p.stdout), (2, ""), p.stderr)
        self.assertIn("A3's ground: line (in the working tree) has text outside quotes (the, parser, and, its, tests)",
                      p.stderr)
        self.assertEqual([e.get("gate") for e in self.events()], ["door:ground-form"])

    def test_a_comma_after_a_closing_quote_refuses_nothing(self):
        p = self.run_door("--json", "--task", "A2")
        self.assertEqual((p.returncode, p.stderr), (0, ""), p.stdout)
        self.assertEqual([x["path"] for x in json.loads(p.stdout)["ground"]["paths"]], ["src/a.py", "src/b.py"])
        self.assertEqual([e["kind"] for e in self.events()], ["door"])  # its route is recorded, as before

    def test_a_work_order_with_a_door_event_gets_the_note_and_its_route(self):
        self.event("ops/events.jsonl", ts=self.stamp(2), kind="door", task="A1", outcome="normal")
        p = self.run_door("--json", "--task", "A1")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(p.stderr, "bakehouse door: note: A1's ground: line has 3 words outside quotes, not read as "
                                   'paths (and, the, tests); the form is ground: "<path>" "<path>"\n')
        self.assertIsNotNone(json.loads(p.stdout)["route"])
        self.assertEqual([e["kind"] for e in self.events()], ["door", "door"])  # no gate event

    def test_a_replay_refuses_nothing_and_writes_nothing(self):
        before = self.ledgers()
        p = self.run_door("--json", "--task", "A1", "--as-of", self.stamp(0))
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("bakehouse door: note: A1's ground: line has 3 words outside quotes", p.stderr)
        p = self.run_door("--json", "--task", "A3", "--as-of", self.stamp(0))  # no ground to read: stops as a stop
        self.assertEqual((p.returncode, p.stdout), (2, ""), p.stderr)
        self.assertIn("A3's ground: line (in the working tree) names no path in quotes", p.stderr)
        self.assertNotIn("has text outside quotes", p.stderr)
        order = json.loads(self.scents("--json", "--task", "A1").stdout)["workOrders"][0]  # scents' own replay
        self.assertIsNotNone(order["door"]["route"], order["door"])
        p = self.run_door("--json", "--task", "A1", "--as-of", self.stamp(0), "src/b.py")  # a replay with paths
        self.assertEqual((p.returncode, p.stderr), (0, ""), p.stdout)
        self.assertEqual(self.ledgers(), before)

    def test_fix1_f2_given_paths_refuse_a_new_work_order_whose_line_has_words(self):
        """fix round 1, F2: with --task and given paths the same refusal, one event a refused run, no route."""
        p = self.run_door("--json", "--task", "A1", "src/b.py")
        self.assertEqual((p.returncode, p.stdout, p.stderr), (2, "", REFUSAL))
        p = self.run_door("--task", "A3", "src/b.py")  # words alone
        self.assertEqual((p.returncode, p.stdout), (2, ""), p.stderr)
        self.assertIn("bakehouse door: A3's ground: line (in the working tree) has text outside quotes (the, parser, "
                      "and, its, tests)", p.stderr)
        self.assertEqual([(e["kind"], e["task"], e.get("gate")) for e in self.events()],
                         [("gate-refused", "A1", "door:ground-form"), ("gate-refused", "A3", "door:ground-form")])

    def test_fix1_f2_the_paths_runs_that_stay_as_they_were(self):
        """fix round 1, F2, unchanged: paths with no --task; a work order with no ground: line; a line with only a
        comma outside quotes; a work order that has a door event (no refusal and no note)."""
        self.event("ops/events.jsonl", ts=self.stamp(2), kind="door", task="A1", outcome="normal")
        for args in (["src/a.py"], ["--task", "A5", "src/a.py"], ["--task", "A2", "src/a.py"],
                     ["--task", "A1", "src/b.py"]):
            with self.subTest(args=args):
                p = self.run_door("--json", *args)
                self.assertEqual((p.returncode, p.stderr), (0, ""), p.stdout)
                self.assertEqual([x["path"] for x in json.loads(p.stdout)["ground"]["paths"]], args[-1:])
        self.assertNotIn("gate-refused", (self.records() / "ops" / "events.jsonl").read_text())

    def test_fix2_g1_the_refusal_names_the_copy_the_line_was_read_from(self):
        """fix round 2, G1: a line that stands only on a branch tip refuses with that branch named, the paths given
        or not, so the reader knows which copy to put right."""
        self.git(self.repo, "checkout", "-q", "-b", "lane/a9")
        self.backlog('- id: A9\n- ground: "src/a.py", and the tests\n')
        self.git(self.repo, "checkout", "-q", "main")
        for args in (["--task", "A9"], ["--task", "A9", "src/b.py"]):
            with self.subTest(args=args):
                p = self.run_door(*args)
                self.assertEqual((p.returncode, p.stdout), (2, ""), p.stderr)
                self.assertIn("A9's ground: line (in refs/heads/lane/a9) has text outside quotes (and, the, tests)",
                              p.stderr)

    def test_fix3_m1_a_line_of_bare_paths_stops_the_door_in_flight_too(self):
        """fix round 3, M1 (the owner's ruling d20261225-0784df): a ground: line with no quoted path gives no ground.
        A work order with a door event gets the note, then the plain stop that names the form: exit 2, no gate event
        and no new door event. Before BK74 such a line read as two paths."""
        self.backlog("- id: A4\n- ground: src/a.py src/b.py\n")
        self.event("ops/events.jsonl", ts=self.stamp(2), kind="door", task="A4", outcome="normal")
        p = self.run_door("--json", "--task", "A4")
        self.assertEqual((p.returncode, p.stdout), (2, ""), p.stderr)
        self.assertEqual(p.stderr, "bakehouse door: note: A4's ground: line has 2 words outside quotes, not read as "
                                   'paths (src/a.py, src/b.py); the form is ground: "<path>" "<path>"\n'
                                   "bakehouse door: A4's ground: line (in the working tree) names no path in quotes, "
                                   'so the door has no ground to read: write it as ground: "<path>" "<path>"\n')
        self.assertEqual([e["kind"] for e in self.events()], ["door"])  # the one written above: no refusal, no route


def load_tests(loader, tests, pattern):
    """Only this file's own tests: Scratch's base, test_door.Door, holds the door's tests (as test_scents)."""
    return unittest.TestSuite(TestGroundForm(n) for n in sorted(TestGroundForm.__dict__) if n.startswith("test_"))


if __name__ == "__main__":
    unittest.main()
