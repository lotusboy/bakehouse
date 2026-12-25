"""BK72 expected (4): `bakehouse scents` gives each earlier look that overlaps a work order (id, date, level, verdict,
report path): `--json` under `looks`, the text above its last line. Expected (2): the findings table the architect's
prompt shows is one the parser reads. Standard library only. Each test builds a scratch project (test_scents');
nothing outside a temporary folder is read or written."""
import json
import re
import sys
import unittest

import test_scents as scents  # by module: a class imported by name would run its tests here too


class TestScentsLooks(scents.Scratch):
    def setUp(self):
        super().setUp()
        (self.repo / ".team" / "binding.json").write_text(json.dumps(
            {**scents.TRACKED, "tracker": {"id": "^W[0-9]+$", "file": "docs/BACKLOG.md"}}))
        self.backlog('- id: W1\n- ground: "src/a.py"\n\n- id: W2\n- ground: "src/b.py"\n')

    def look(self, task, look, days_ago, reach, **fields):
        ts = self.stamp(days_ago)
        self.event("ops/events.jsonl", ts=ts, kind="look", task=task, look=look, reach=reach, **fields)
        return ts

    def order(self, task):
        return json.loads(self.scents("--json", "--task", task).stdout)["workOrders"][0]

    def test_json_has_each_overlapping_look_under_looks(self):
        self.assertEqual(self.order("W1")["looks"], [])
        old = self.look("W2", "l1", 5, ["src"])  # another work order's look, its reach over W1's ground
        new = self.look("W1", "l2", 3, ["src/a.py"], verdict="method", report="looks/l2.md", reachLevel="R2")
        self.look("W2", "l3", 2, ["src/b.py"])  # no overlap
        o = self.order("W1")
        self.assertEqual(o["looks"], [
            {"id": "l1", "date": old, "level": "R1", "verdict": None, "report": None},
            {"id": "l2", "date": new, "level": "R2", "verdict": "method", "report": "looks/l2.md"}])
        # BK74: was ["door", "ground", "looks", "reach", "scents", "task"], now with groundDropped (the ground note)
        self.assertEqual(sorted(o), ["door", "ground", "groundDropped", "looks", "reach", "scents", "task"])
        self.assertEqual([x["id"] for x in self.order("W2")["looks"]], ["l1", "l3"])

    def test_an_architect_spend_row_shows_once(self):
        row = self.stamp(2)
        self.event("spend/ledger.jsonl", ts=row, kind="architect", task="W1", tokens=10)
        alone = {"id": None, "date": row, "level": "R1", "verdict": None, "report": None}
        self.assertEqual(self.order("W1")["looks"], [alone])
        self.look("W1", "l1", 4, ["src/a.py"])  # an earlier look: the row is another look, and both show
        self.assertEqual([x["id"] for x in self.order("W1")["looks"]], ["l1", None])
        self.look("W2", "l2", 1, ["src"])  # a later look of another work order: the row still shows
        self.assertEqual([x["id"] for x in self.order("W1")["looks"]], ["l1", None, "l2"])
        self.event("ops/events.jsonl", ts=row, kind="look", task="W1", look="l3", reach=["src/a.py"])
        self.assertEqual([x["id"] for x in self.order("W1")["looks"]], ["l1", "l3", "l2"])  # the row's own event

    def test_a_correction_row_after_the_look_event_does_not_list_the_look_twice(self):  # fix round 1, item 7
        row = self.stamp(3)
        self.event("spend/ledger.jsonl", ts=row, kind="architect", task="W1", tokens=10, corrects=False)
        self.event("ops/events.jsonl", ts=row, kind="look", task="W1", look="l1", reach=["src/a.py"])
        self.event("spend/ledger.jsonl", ts=self.stamp(1), kind="architect", task="W1", tokens=12, corrects=True)
        self.assertEqual([x["id"] for x in self.order("W1")["looks"]], ["l1"])
        out = self.scents("--task", "W1").stdout.splitlines()
        self.assertEqual(len([x for x in out if "earlier look" in x]), 1, out)

    def test_the_text_prints_the_looks_above_the_last_line(self):
        before = self.scents("--task", "W1").stdout.splitlines()
        self.assertFalse([x for x in before if "earlier look" in x], before)
        row = self.stamp(2)  # after the look: another architect run, so both are listed
        self.event("spend/ledger.jsonl", ts=row, kind="architect", task="W1", tokens=10)
        ts = self.look("W1", "l2", 3, ["src/a.py"], verdict="method", report="looks/l2.md", reachLevel="R2")
        out = self.scents("--task", "W1").stdout.splitlines()
        self.assertEqual([x for x in out if "earlier look" in x],
                         [f"  earlier look l2 ({ts}): R2, verdict method, report looks/l2.md",
                          f"  earlier look (an architect spend row) ({row}): R1, verdict -, report -"])
        self.assertEqual(out[-1], before[-1])
        self.assertTrue(out[0].startswith("scents: W1: ") and out[-2].startswith("  door replay as of "), out)


class TestPromptForm(unittest.TestCase):
    def test_the_parser_reads_the_table_the_architect_prompt_shows(self):
        """A prompt whose example drifts from runtime/bakehouse_look.py (another heading, a column renamed) fails."""
        sys.path.insert(0, str(scents.RUNTIME))
        import bakehouse_look
        text = (scents.RUNTIME.parent / "agents" / "architect.md").read_text(encoding="utf-8")
        self.assertIsNone(bakehouse_look.findings(text))  # the prompt shows the form in a fence: not a table of its own
        shown = [b for b in re.findall(r"^```markdown\n(.*?)^```$", text, re.S | re.M) if bakehouse_look.HEADING in b]
        self.assertEqual(len(shown), 1, shown)
        rows = bakehouse_look.findings(shown[0])
        self.assertEqual([r["id"] for r in rows], ["F1", "F2"])
        for r in rows:
            self.assertEqual((list(r), r["disposition"]), (bakehouse_look.COLUMNS, ""))
            self.assertTrue(all(r[c] for c in bakehouse_look.COLUMNS[:4]), r)
        self.assertIn(" | ".join(bakehouse_look.COLUMNS), shown[0])


def load_tests(loader, tests, pattern):
    """Only this file's own tests: Scratch's base, test_door.Door, holds the door's tests (as test_scents)."""
    return unittest.TestSuite(case(n) for case in (TestScentsLooks, TestPromptForm)
                              for n in sorted(case.__dict__) if n.startswith("test_"))


if __name__ == "__main__":
    unittest.main()
