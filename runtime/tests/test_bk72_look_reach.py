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

    def test_the_parser_reads_the_near_forms(self):  # fix round 1, F1 and F3: each of (a) to (e), and no other
        import bakehouse_look
        head, cols, rule, row = TABLE.split("\n\n")[1], *TABLE.split("\n\n")[2].splitlines()[:3]
        self.assertEqual((head, cols), ("## Findings table", "| id | finding | origin | where | disposition |"))
        for name, text in (
                ("(a) a numbered heading", TABLE.replace(head, "## 11. Findings table")),
                ("(a) a number with no dot", TABLE.replace(head, "## 11 Findings table")),
                ("(a) a number with a bracket", TABLE.replace(head, "## 11) Findings table")),
                ("(a) a two-part number", TABLE.replace(head, "### 5.2 Findings table")),
                ("(b) another case", TABLE.replace(head, "## Findings Table")),
                ("(b) capitals", TABLE.replace(head, "## FINDINGS TABLE")),
                ("(c) a colon", TABLE.replace(head, "## Findings table:")),
                ("(a) (b) (c) at once", TABLE.replace(head, "## 11. findings Table: ##")),
                ("(d) columns in another case", TABLE.replace(cols, "| ID | Finding | Origin | Where | Disposition |")),
                ("(d) columns with other spaces", TABLE.replace(cols, "|id|finding|  origin  |where|disposition")),
                ("(e) prose before the columns",
                 TABLE.replace(head, head + "\n\nThree findings, all open.\nSee part 9.")),
                ("(e) a list and a small table before the columns",
                 TABLE.replace(head, head + "\n\n- one\n\n| a | b |\n|---|---|\n| 1 | 2 |"))):
            with self.subTest(name):
                rows = bakehouse_look.findings(bk69.REPORT + text)
                self.assertIsNotNone(rows)
                self.assertEqual([(r["id"], r["disposition"]) for r in rows], [("F1", ""), ("F2", ""), ("F3", "")])
                self.assertEqual(list(rows[0]), bakehouse_look.COLUMNS)

    def test_the_parser_reads_no_other_form(self):  # fix round 1, F3: what "exactly the columns" still refuses
        import bakehouse_look
        head, cols, rule = TABLE.split("\n\n")[1], *TABLE.split("\n\n")[2].splitlines()[:2]
        six = TABLE.replace(rule, rule + "---|").replace(" |\n", " | |\n").replace("||\n", "|||\n")
        for name, text in (
                ("a sixth column, last", six.replace(cols, cols + " notes |")),
                ("a sixth column, in the middle", six.replace("| origin |", "| severity | origin |")),
                ("a missing column", TABLE.replace("| origin ", "")),
                ("the columns in another order", TABLE.replace("| origin | where |", "| where | origin |")),
                ("another column name", TABLE.replace("| where |", "| site |")),
                ("the table in a fence", "\n\n```markdown" + TABLE + "```\n"),
                ("the words inside a longer title", TABLE.replace(head, "## Notes on the findings table we kept")),
                ("words before", TABLE.replace(head, "## The findings table")),
                ("words after", TABLE.replace(head, "## Findings table, as kept")),
                ("a prefix that is not a number", TABLE.replace(head, "## Part 11: Findings table")),
                ("another word", TABLE.replace(head, "## Findings tables")),
                ("the columns under the next heading", TABLE.replace(head, head + "\n\nBelow.\n\n## Notes")),
                ("no heading", TABLE.replace(head, "Findings table")),
                ("no pipe before the columns", TABLE.replace(cols, cols[2:]).replace(rule, rule[1:])),
                ("a row of empty cells in place of the rule row", TABLE.replace(rule, "| | | | | |"))):  # G4
            with self.subTest(name):
                self.assertIsNone(bakehouse_look.findings(bk69.REPORT + text))

    def test_a_row_with_every_cell_empty_is_not_counted(self):  # fix round 1, F6
        import bakehouse_look
        empty = TABLE.split("| F1")[0]
        for name, rows, ids in (("only an empty row", "| | | | | |\n", []),
                                ("an empty row with no spaces", "||||||\n", []),
                                ("an empty row between two rows", "| F1 | a | here | x | |\n| | | | | |\n"
                                 "| F2 | b | here | y | |\n", ["F1", "F2"]),
                                ("a row with any text", "| - | none | - | - | |\n", ["-"]),
                                ("a row with one cell", "| | | | | open |\n", [""])):
            with self.subTest(name):
                self.assertEqual([r["id"] for r in bakehouse_look.findings(bk69.REPORT + empty + rows)], ids)

    def test_more_than_one_table_in_form_reads_as_no_table(self):  # fix round 3, G3 (round 2's G1 cases, re-read)
        import bakehouse_look
        head, form = "\n\n## Findings table\n\n", TABLE.split("\n\n")[2].split("| F1")[0]  # the columns and the rule
        cols = form.splitlines()[0]

        def rows(*ids):
            return "".join(f"| {i} | a | here | x | |\n" for i in ids)
        quoted, own = "The earlier look had:\n\n" + form + rows("E1", "E2", "E3"), form + rows("F1", "F2")
        for name, text, ids in (
                ("a quoted table, then the look's own", head + quoted + "\nThis look:\n\n" + own, None),
                ("the look's own, then a quoted table", head + own + "\n" + quoted, None),
                ("the look's own, then an empty table in form", head + own + "\nNothing more:\n\n" + form, None),
                ("three tables", head + quoted + "\n" + form + rows("D1") + "\n" + own, None),
                ("columns with no rule row between two tables",
                 head + quoted + "\n" + cols + "\n\nThis look:\n\n" + form + rows("F1"), None),
                ("the look's own table has no row", head + quoted + "\nThis look:\n\n" + form, None),
                ("two headings, each with a table in form", head + own + head + form + rows("G1"), None),
                ("two headings, the second table empty", head + own + head + form, None),
                # the last check's H1: an empty table in form counts as a table also when it stands first
                ("an empty table in form, then the look's own", head + form + "\nThis look:\n\n" + own, None),
                # a table not in form is passed over, and is not a second table
                ("the last table is not in form: the one in form is read",
                 head + quoted + "\nThis look:\n\n" + cols + "\n" + rows("F1"), ["E1", "E2", "E3"]),
                ("a table not in form before the one in form and after it",
                 head + cols + "\n" + rows("X1") + "\n" + own + "\n| a | b |\n|---|---|\n| 1 | 2 |\n\n" + cols + "\n",
                 ["F1", "F2"]),
                ("a fenced table in form beside the one in form", head + own + "\n```\n" + form + rows("X1") + "```\n",
                 ["F1", "F2"]),
                ("a second heading with no table in form", head + own + head + "Nothing more.\n", ["F1", "F2"]),
                ("one empty table in form, alone", head + form, []),
                # under a bold or a setext title the parser cannot tell an earlier look's table from this look's: the
                # only table under the heading is read
                ("a bold title before the only table",
                 head + "None here.\n\n**Appendix: the earlier look's table**\n\n" + form + rows("E1", "E2", "E3"),
                 ["E1", "E2", "E3"]),
                ("a setext title before the only table",
                 head + "None.\n\nAppendix\n--------\n\n" + form + rows("E1", "E2", "E3"), ["E1", "E2", "E3"])):
            with self.subTest(name):
                got = bakehouse_look.findings(bk69.REPORT + text)
                self.assertEqual(got if got is None else [r["id"] for r in got], ids)

    def test_a_rule_row_among_the_rows_is_not_counted(self):  # fix round 2, G2
        import bakehouse_look
        empty, one, two = TABLE.split("| F1")[0], "| F1 | a | here | x | |\n", "| F2 | b | here | y | |\n"
        for name, rows, ids in (("a rule row between two rows", one + "|---|---|---|---|---|\n" + two, ["F1", "F2"]),
                                ("an aligned rule row between", one + "| :-- | --- | --- | --- | --: |\n" + two,
                                 ["F1", "F2"]),
                                ("a rule row last", one + two + "|---|---|---|---|---|\n", ["F1", "F2"]),
                                ("a rule row only", "|---|---|---|---|---|\n", []),
                                ("a row of dashes and empty cells", one + "| - | - | - | - | |\n", ["F1"]),
                                ("a row with a word still counts", one + "| - | none | - | - | |\n", ["F1", "-"])):
            with self.subTest(name):
                self.assertEqual([r["id"] for r in bakehouse_look.findings(bk69.REPORT + empty + rows)], ids)

    def test_two_tables_under_two_headings_read_as_no_table(self):  # fix round 3, G3: was "the last table" is read
        import bakehouse_look
        self.assertIsNone(bakehouse_look.findings(bk69.REPORT + TABLE + TABLE.split("| F2")[0]))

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
