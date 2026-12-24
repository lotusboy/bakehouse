"""BK72 (smells step 4): a look event records its reach level and one of six verdicts, and a look report's findings
table is counted. Standard library only. Every test writes to a scratch project, never to a real ledger."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_bk69_look_event as bk69  # noqa: E402  (by module: a class imported by name would run its tests here too)

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

FIELDS = ["look", "area", "signs", "reach", "read", "report", "verdict", "tally"]
TABLE = ("\n\n## Findings table\n\n| id | finding | origin | where | disposition |\n|---|---|---|---|---|\n"
         "| F1 | the reader gets a flat table | upstream | runtime/a.py:10 | |\n"
         "| F2 | two owners of one rule, a \\| b | contract | docs/X.md | |\n"
         "| F3 | a brief with no reach | method | commands/change.md:291 ||\n")
NO_TABLE = 'has no findings table (a "Findings table" heading, then the columns id, finding, origin, where, disposition)'


class TestLookLevel(bk69.Looks):
    refused = bk69.TestLookRefusals.refused

    def test_a_look_level_is_written_as_reach_level_last(self):
        p = self.look("a1", *bk69.LOOK, "--look-level", "R2")
        self.assertEqual(p.returncode, 0, p.stderr)
        (ev,) = self.looks()
        self.assertEqual(list(ev), bk69.KEYS + FIELDS + ["reachLevel"])
        self.assertEqual(ev["reachLevel"], "R2")
        self.assertEqual(ev["tally"], {"findings": 3, "disposed": None})

    def test_a_look_without_a_level_has_no_reach_level(self):  # a pin: passes before BK72 too
        p = self.look("a1", *bk69.LOOK)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(list(self.looks()[0]), bk69.KEYS + FIELDS)

    def test_a_level_outside_the_list_is_refused(self):
        for level in ("R5", "r1", "2", ""):
            with self.subTest(level=level):
                self.setUp()
                self.refused(self.look("a1", *bk69.LOOK, "--look-level", level), "spend:look-level",
                             f"--look-level {level!r} is not one of R1, R2, R3, R4")

    def test_a_level_without_a_look_report_is_refused(self):
        self.refused(self.record("a1", "architect", "--look-level", "R2"), "spend:look-flags",
                     "--look-level goes with --look-report only")

    def test_each_of_the_six_verdicts_is_written(self):
        for verdict in ("restructure", "redesign", "refactor", "method", "accept", "partial"):
            with self.subTest(verdict=verdict):
                self.setUp()
                p = self.look("a1", *bk69.LOOK[:4], "--look-verdict", verdict, *bk69.LOOK[6:])
                self.assertEqual(p.returncode, 0, p.stderr)
                self.assertEqual(self.looks()[0]["verdict"], verdict)


class TestLookEventLevel(bk69.TestLookEventValues):
    test_a_good_look_event_is_written = test_each_wrong_value_is_refused = None  # BK69's own, run in its file

    def test_ops_event_takes_each_level_and_writes_it_last(self):
        for level in ("R1", "R2", "R3", "R4"):
            with self.subTest(level=level):
                p = self.write(reachLevel=level)
                self.assertEqual(p.returncode, 0, p.stderr)
                self.assertEqual(list(json.loads(p.stdout)), bk69.KEYS + FIELDS + ["reachLevel"])

    def test_ops_event_refuses_a_wrong_level_and_another_key(self):
        for level in ("R5", 2, None, ""):
            with self.subTest(level=level):
                p = self.write(reachLevel=level)
                self.assertEqual(p.returncode, 1, p.stdout)
                self.assertIn("a look event's OPS_FIELDS has a wrong reachLevel", p.stderr)
        p = self.write(reach_level="R2")
        self.assertEqual(p.returncode, 1, p.stdout)
        self.assertIn("a look event needs OPS_FIELDS, a JSON object with look, area, signs, reach, read, report, "
                      "verdict, tally (spend.sh writes it)", p.stderr)  # the words before BK72: any other key

    def test_ops_event_refuses_a_reach_level_on_a_fix_round_and_on_an_andon(self):  # fix round 1, F4
        ask = "d20260102-aaaaaa"
        for kind, good in (("fix-round", {"round": 1, "ask": ask, "opener": None, "findings": None}),
                           ("andon", {"round": None, "andonKind": "wrong-layer", "path": "a.py", "ask": ask,
                                      "outsideGround": None})):
            with self.subTest(kind=kind):
                argv = [str(self.rt / "ops-event.sh"), kind, "T1", "x"]
                self.assertEqual(self.run_(argv, env={"OPS_FIELDS": json.dumps(good)}).returncode, 0)
                p = self.run_(argv, env={"OPS_FIELDS": json.dumps(dict(good, reachLevel="R2"))})
                self.assertEqual(p.returncode, 1, p.stdout)
                self.assertIn(f"a {kind} event needs OPS_FIELDS, a JSON object with {', '.join(good)} "
                              "(decision.sh writes it)", p.stderr)

    def test_ops_event_takes_the_two_new_verdicts(self):
        for verdict in ("refactor", "method"):
            with self.subTest(verdict=verdict):
                self.assertEqual(self.write(verdict=verdict).returncode, 0)


class TestFindingsTable(bk69.Looks):
    refused = bk69.TestLookRefusals.refused

    def with_table(self, table=TABLE):
        self.report.write_bytes((bk69.REPORT + table).encode("utf-8"))

    def test_the_parser_reads_the_rows_of_the_table(self):
        import bakehouse_look
        rows = bakehouse_look.findings(bk69.REPORT + TABLE)
        self.assertEqual([r["id"] for r in rows], ["F1", "F2", "F3"])
        self.assertEqual(rows[1], {"id": "F2", "finding": "two owners of one rule, a \\| b", "origin": "contract",
                                   "where": "docs/X.md", "disposition": ""})
        self.assertEqual(rows[2]["disposition"], "")
        self.assertEqual(bakehouse_look.findings(bk69.REPORT + TABLE.split("| F1")[0]), [])  # a table with no row

    def test_the_parser_finds_no_table(self):
        import bakehouse_look
        for text in (bk69.REPORT,  # no heading
                     bk69.REPORT + "\n\n## Findings table\n\nNone.\n",  # the heading with no table
                     bk69.REPORT + TABLE.replace("| origin ", ""),  # other columns
                     bk69.REPORT + TABLE.replace("## Findings table", "## Findings"),  # another heading
                     bk69.REPORT + "\n\n```text" + TABLE + "```\n"):  # inside a fence
            with self.subTest(text=text[-60:]):
                self.assertIsNone(bakehouse_look.findings(text))

    def test_the_parser_reads_the_last_table(self):
        import bakehouse_look
        rows = bakehouse_look.findings(bk69.REPORT + TABLE + TABLE.split("| F2")[0])
        self.assertEqual([r["id"] for r in rows], ["F1"])

    def test_a_findings_count_that_differs_from_the_table_is_refused(self):
        self.with_table()
        self.refused(self.look("a1", *bk69.LOOK[:6], "--look-findings", "2"), "spend:look-report",
                     '--look-findings 2 differs from the report\'s findings table ("Findings table"): 3 rows')

    def test_a_findings_count_above_the_table_is_refused(self):  # fix round 1, F2: the other direction
        self.with_table()
        self.refused(self.look("a1", *bk69.LOOK[:6], "--look-findings", "4"), "spend:look-report",
                     '--look-findings 4 differs from the report\'s findings table ("Findings table"): 3 rows')

    def test_a_findings_count_above_an_empty_table_is_refused(self):  # fix round 1, F2
        self.with_table(TABLE.split("| F1")[0])
        self.refused(self.look("a1", *bk69.LOOK[:6], "--look-findings", "1"), "spend:look-report",
                     '--look-findings 1 differs from the report\'s findings table ("Findings table"): 0 rows')
        self.setUp()
        self.with_table(TABLE.split("| F1")[0])
        p = self.look("a1", *bk69.LOOK[:6], "--look-findings", "0")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(self.looks()[0]["tally"], {"findings": 0, "disposed": None})
        self.assertNotIn("findings table", p.stdout)

    def test_a_findings_count_that_matches_the_table_is_written_with_no_extra_line(self):
        self.with_table()
        p = self.look("a1", *bk69.LOOK)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(self.looks()[0]["tally"], {"findings": 3, "disposed": None})
        self.assertNotIn("findings table", p.stdout)
        self.assertTrue((self.records / self.looks()[0]["report"]).read_bytes().endswith(
            b"\n---\n\n" + (bk69.REPORT + TABLE).encode("utf-8")))

    def test_a_report_without_the_table_is_recorded_and_one_line_says_so(self):
        p = self.look("a1", *bk69.LOOK)
        self.assertEqual(p.returncode, 0, p.stderr)
        (ev,) = self.looks()
        out = p.stdout.splitlines()
        at = [i for i, x in enumerate(out) if x.startswith("ops ledger: look event")]
        self.assertEqual(len(at), 1, p.stdout)
        self.assertEqual(out[at[0] + 1:], [f"look {ev['look']}: its report {NO_TABLE}; --look-findings 3 is not "
                                           "checked against it"])
        self.assertEqual(p.stderr, "")
