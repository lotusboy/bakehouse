"""BK69: an architect look is one event in the ops ledger, with its report kept in the records. Standard library only.

TestPins holds what must not move (written first, passing on f310aa4): `spend.sh record` without --look-report writes
the spend row and the ops agent-run row it wrote before, and nothing else; the existing ops event kinds keep their
keys and their OPS_FIELDS. The door's looks() over the real records is pinned by the record folder's driver table
(drivers/looks_table.py), not here. Every test writes to a scratch project, never to a real ledger."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_gate_events as tge  # noqa: E402  (by module: a class imported by name would run its tests here too)
import test_writer_files as twf  # noqa: E402

KEYS = ["ts", "role", "kind", "task", "purpose", "model", "effort", "count", "tokens", "durationS", "outcome", "note",
        "commit"]
FIRST = ["--why", "w", "--predicted", "p", "--predicted-tokens", "100", "--result", "r", "--outcome", "as-predicted"]


class Project(tge.SpendScratch):
    def record(self, agent, kind, *extra, env=None):
        return self.spend("record", "--agent", agent, "--label", f"job {agent}", "--tokens", "100", "--kind", kind,
                          "--task", "T1", *FIRST, *extra, env=env)


class TestPins(Project):
    def row(self, agent, kind):
        return {"event": "agent", "agent": agent, "label": f"job {agent}", "tokens": 100, "wave": None, "kind": kind,
                "source": "harness", "task": "T1", "model": None, "note": None, "corrects": False, "backfilled": False,
                "why": "w", "predicted": "p", "predictedTokens": 100, "result": "r", "outcome": "as-predicted",
                "steppedBack": None}

    def test_a_record_without_a_look_report_writes_todays_rows(self):
        for agent, kind in (("a1", "architect"), ("e1", "engineer")):
            with self.subTest(kind=kind):
                before = len(self.events())
                p = self.record(agent, kind)
                self.assertEqual(p.returncode, 0, p.stderr)
                row = self.rows()[-1]
                self.assertRegex(row.pop("ts"), r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d[+-]\d\d:\d\d$")
                self.assertEqual(row, self.row(agent, kind))
                new = self.events()[before:]
                self.assertEqual(len(new), 1)
                ev = new[0]
                self.assertEqual(list(ev), KEYS)
                ev.pop("ts"), ev.pop("commit")
                self.assertEqual(ev, {
                    "role": "engine", "kind": "agent-run", "task": "T1", "purpose": f"job {agent}", "model": None,
                    "effort": None, "count": None, "tokens": 100, "durationS": None, "outcome": "done",
                    "note": f"spend.sh: agent={agent} kind={kind} source=harness"})
                self.assertFalse((self.records / "looks").exists())
        self.assertEqual(len(self.rows()), 2)

    def test_the_existing_fields_kinds_keep_their_fields(self):
        good = {"fix-round": {"round": 1, "ask": "d20260102-aaaaaa", "opener": None, "findings": None},
                "andon": {"round": None, "andonKind": "wrong-layer", "path": "x", "ask": "d20260102-aaaaaa",
                          "outsideGround": None}}
        for kind, fields in good.items():
            with self.subTest(kind=kind):
                p = self.run_([str(self.rt / "ops-event.sh"), kind, "T1", "x"], env={"OPS_FIELDS": json.dumps(fields)})
                self.assertEqual(p.returncode, 0, p.stderr)
                self.assertEqual(list(json.loads(p.stdout)), KEYS + list(fields))
        p = self.run_([str(self.rt / "ops-event.sh"), "note", "T1", "x"], env={"OPS_FIELDS": "{}"})
        self.assertEqual(p.returncode, 1)
        self.assertIn("ops-event: OPS_FIELDS is written only on a fix-round or andon", p.stderr)


LOOK = ["--look-area", "spend-ledger", "--look-signs", "look-visits,asked", "--look-verdict", "redesign",
        "--look-findings", "3"]
REPORT = "# Architect report\n\nThe body, byte for byte: \u00e9 \t tab, no final newline"


class Looks(Project):
    def setUp(self):
        super().setUp()
        self.report = self.root / "architect-report.md"
        self.report.write_bytes(REPORT.encode("utf-8"))

    def look(self, agent, *extra, env=None, kind="architect"):
        return self.record(agent, kind, "--look-report", str(self.report), *extra, env=env)

    def looks(self):
        return [e for e in self.events() if e["kind"] == "look"]


class TestLookEvent(Looks):
    def test_a_look_saves_its_report_and_writes_one_look_event(self):
        here = self.work / "runtime" / "spend.py"
        p = self.look("a1", *LOOK, "--look-reach", f"{here},docs/", "--look-read", "runtime/spend.py",
                      env={"SAVE_REPORT_NOW": "2026-01-02 12:00+00:00"})
        self.assertEqual(p.returncode, 0, p.stderr)
        (row,) = self.rows()
        row.pop("ts")
        self.assertEqual(row, TestPins.row(self, "a1", "architect"))  # the spend row is the one without a look
        self.assertEqual([e["kind"] for e in self.events()], ["agent-run", "look"])
        (ev,) = self.looks()
        look = ev["look"]
        self.assertRegex(look, r"^l\d{8}-spend-ledger-1$")
        self.assertEqual(list(ev), KEYS + ["look", "area", "signs", "reach", "read", "report", "verdict", "tally"])
        self.assertEqual({k: ev[k] for k in ("task", "purpose", "note", "area", "signs", "reach", "read", "report",
                                             "verdict", "tally")},
                         {"task": "T1", "purpose": "look", "note": "spend.sh: agent=a1", "area": "spend-ledger",
                          "signs": ["look-visits", "asked"], "reach": ["runtime/spend.py", "docs"],
                          "read": ["runtime/spend.py"], "report": f"looks/{look}.md", "verdict": "redesign",
                          "tally": {"findings": 3, "disposed": None}})
        saved = (self.records / ev["report"]).read_bytes()
        self.assertTrue(saved.endswith(b"\n---\n\n" + REPORT.encode("utf-8")))  # save-report's rule, then the bytes
        self.assertTrue(saved.startswith(f"# {look}\n\n> Saved verbatim by the PM on 2026-01-02 12:00+00:00 from "
                                         "agent a1.\n".encode("utf-8")))
        self.assertIn(f"ops ledger: look event {look} written; report saved as looks/{look}.md", p.stdout)

    def test_the_look_number_counts_up_for_an_area_and_date(self):
        for agent, area in (("a1", "spend-ledger"), ("a2", "spend-ledger"), ("a3", "door"), ("a4", "spend")):
            extra = ["--stepped-back", "the first look's report read again"] if agent != "a1" else []
            p = self.look(agent, *LOOK[:0], "--look-area", area, *LOOK[2:], *extra)
            self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual([e["look"][9:] for e in self.looks()],
                         ["-spend-ledger-1", "-spend-ledger-2", "-door-1", "-spend-1"])
        self.assertEqual(sorted(f.name[9:] for f in (self.records / "looks").iterdir()),
                         ["-door-1.md", "-spend-1.md", "-spend-ledger-1.md", "-spend-ledger-2.md"])

    def test_a_look_is_written_with_repo_and_no_ops_too(self):
        p = self.look("a1", *LOOK, "--repo", str(self.work), "--no-ops")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual([e["kind"] for e in self.events()], ["look"])  # no agent-run row, as today


class TestLookInFormat2(twf.Base):
    def test_the_saved_report_is_committed_by_path(self):
        self.migrate("--writer", "alpha")
        report = self.repo.parent / "report.md"
        report.write_text("the report\n")
        p = self.tool("spend.sh", "record", "--agent", "a1", "--label", "look", "--tokens", "100", "--kind",
                      "architect", "--task", "T1", *FIRST, "--repo", self.repo, "--look-report", report, *LOOK)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        (f,) = (self.records / "looks").iterdir()
        self.assertEqual(self.rgit("log", "--format=%s", "--name-only", "--", "looks").split("\n"),
                         [f"look: {f.stem} (spend.sh)", "", f"looks/{f.name}"])
        self.assertEqual(self.rgit("status", "--porcelain", "--", "looks"), "")


class TestLookRefusals(Looks):
    """Each refusal writes no spend row, no look event and no looks/ file; its one ops event names its gate."""

    def refused(self, p, gate, words):
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn(words, p.stderr)
        self.assertEqual(self.rows(), [])
        self.assertEqual([e["kind"] for e in self.events()], ["gate-refused"])
        self.assertIn(gate, json.dumps(self.events()[0]))
        self.assertFalse((self.records / "looks").exists())

    def test_a_look_report_on_another_kind_or_a_correction_is_refused(self):
        with self.subTest("engineer"):
            self.refused(self.look("e1", *LOOK, kind="engineer"), "spend:look-kind",
                         "--look-report is for --kind architect, and not on --correct")

    def test_a_look_report_on_a_correction_is_refused(self):
        self.assertEqual(self.record("a1", "architect").returncode, 0)
        rows, events = self.rows(), self.events()
        p = self.look("a1", *LOOK, "--correct")
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn("a correction is not a new look", p.stderr)
        self.assertEqual(self.rows(), rows)
        self.assertEqual([e["kind"] for e in self.events()[len(events):]], ["gate-refused"])
        self.assertFalse((self.records / "looks").exists())

    def test_a_missing_look_flag_is_refused_and_named(self):
        self.refused(self.look("a1", *LOOK[:4]), "spend:look-flags", "give --look-verdict, --look-findings")

    def test_a_look_flag_without_a_look_report_is_refused(self):
        self.refused(self.record("a1", "architect", "--look-area", "door", "--look-read", "x"), "spend:look-flags",
                     "--look-area, --look-read go with --look-report only")

    def test_a_missing_or_empty_report_is_refused(self):
        self.report.write_bytes(b"")
        self.refused(self.look("a1", *LOOK), "spend:look-report", "no such file, or it is empty")
        self.report.unlink()
        p = self.look("a2", *LOOK)
        self.assertEqual(p.returncode, 1)
        self.assertIn("no such file, or it is empty", p.stderr)

    def test_an_area_that_is_not_a_slug_is_refused(self):
        for area in ("My Area", "../up", "a--b", "a-"):
            with self.subTest(area=area):
                self.setUp()
                self.refused(self.look("a1", "--look-area", area, *LOOK[2:]), "spend:look-area",
                             "a slug of lower-case letters, digits and single hyphens")

    def test_a_sign_not_in_the_list_is_refused(self):
        for signs in ("lots", "asked,lots", ","):
            with self.subTest(signs=signs):
                self.setUp()
                self.refused(self.look("a1", *LOOK[:2], "--look-signs", signs, *LOOK[4:]), "spend:look-signs",
                             "is not one of look-visits, look-findings, look-fix-round, look-altitude, asked")

    def test_a_verdict_not_in_the_list_is_refused(self):
        self.refused(self.look("a1", *LOOK[:4], "--look-verdict", "maybe", *LOOK[6:]), "spend:look-verdict",
                     "'maybe' is not one of restructure, redesign, refactor, method, accept, partial")  # BK72: was
        # "restructure, redesign, accept, partial", now the six verdicts

    def test_a_reach_or_read_path_outside_the_repository_is_refused(self):
        for flag in ("--look-reach", "--look-read"):
            with self.subTest(flag=flag):
                self.setUp()
                self.refused(self.look("a1", *LOOK, flag, "docs,/Users/Bob/elsewhere"), "spend:look-path",
                             f"{flag} /Users/Bob/elsewhere: not under")


class TestLookEventValues(Project):
    """ops-event.sh checks each value of a look event, as it does for fix-round and andon (BK68 fix round 1, F2)."""

    GOOD = {"look": "l20260102-door-1", "area": "door", "signs": ["asked"], "reach": [], "read": ["x"],
            "report": "looks/l20260102-door-1.md", "verdict": "accept", "tally": {"findings": 0, "disposed": None}}

    def write(self, **change):
        return self.run_([str(self.rt / "ops-event.sh"), "look", "T1", "look"],
                         env={"OPS_FIELDS": json.dumps(dict(self.GOOD, **change))})

    def test_a_good_look_event_is_written(self):
        p = self.write()
        self.assertEqual(p.returncode, 0, p.stderr)

    def test_each_wrong_value_is_refused(self):
        for key, value in (("look", "l2026-door-1"), ("area", "spend"), ("signs", []), ("signs", ["lots"]),
                           ("reach", [""]), ("read", "x"), ("report", "looks/other.md"), ("verdict", "maybe"),
                           ("tally", {"findings": -1, "disposed": None}), ("tally", {"findings": 1, "disposed": 1}),
                           ("tally", {"findings": True, "disposed": None})):
            with self.subTest(key=key, value=value):
                p = self.write(**{key: value})
                self.assertEqual(p.returncode, 1, p.stdout)
                self.assertRegex(p.stderr, rf"a look event's OPS_FIELDS has a wrong ([a-zA-Z]+, )*{key}\b")


class TestFixRound1(Looks):
    """BK69 fix round 1: the first review's F1 to F7 (findings.md in the record folder)."""

    GOOD = TestLookEventValues.GOOD

    def test_f1_an_area_that_is_a_prefix_of_the_ids_area_is_refused(self):
        p = self.run_([str(self.rt / "ops-event.sh"), "look", "T1", "look"], env={"OPS_FIELDS": json.dumps(dict(
            TestLookEventValues.GOOD, look="l20260102-spend-ledger-1", area="spend",
            report="looks/l20260102-spend-ledger-1.md"))})
        self.assertEqual(p.returncode, 1, p.stdout)
        self.assertIn("a look event's OPS_FIELDS has a wrong area (spend.sh writes it)", p.stderr)

    def test_f2_a_back_dated_look_is_refused(self):
        p = self.look("a1", *LOOK, env={"SPEND_TS": "2026-01-02T12:00:00+00:00"})
        TestLookRefusals.refused(self, p, "spend:look-kind", "--look-report is not back-dated (SPEND_TS)")

    def test_f3_a_report_that_cannot_be_saved_is_refused_under_its_gate(self):
        looks = self.records / "looks"
        looks.mkdir(parents=True)
        looks.chmod(0o500)
        try:
            p = self.look("a1", *LOOK)
        finally:
            looks.chmod(0o700)
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn("the report was not saved (save-report's words above); nothing is written", p.stderr)
        self.assertEqual(self.rows(), [])
        self.assertEqual([e["kind"] for e in self.events()], ["gate-refused"])
        self.assertIn("spend:look-report", json.dumps(self.events()[0]))
        self.assertEqual(list(looks.iterdir()), [])

    def test_f4_f6_the_number_is_one_above_the_highest_ascii_number(self):
        self.assertEqual(self.look("a1", *LOOK[:0], "--look-area", "door", *LOOK[2:]).returncode, 0)
        (first,) = self.looks()
        stem = first["look"][:-1]  # l<date>-door-
        for tail in ("3", "\u00b2"):  # a hand-made file numbered 3, and one whose "number" is not ASCII (F4)
            (self.records / "looks" / f"{stem}{tail}.md").write_text("by hand\n")
        p = self.look("a2", "--look-area", "door", *LOOK[2:], "--stepped-back", "the first look's report read again")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(self.looks()[-1]["look"], f"{stem}4")  # the highest plus one, not the count plus one (F6)

    def test_f5_a_look_event_path_from_outside_the_root_and_a_back_date_are_refused(self):
        for value in (["/Users/Bob/x"], ["../x"], ["docs/../../x"], ["~/x"]):
            for key in ("reach", "read"):
                with self.subTest(key=key, value=value):
                    p = TestLookEventValues.write(self, **{key: value})
                    self.assertEqual(p.returncode, 1, p.stdout)
                    self.assertIn(f"has a wrong {key} (spend.sh writes it)", p.stderr)
        p = self.run_([str(self.rt / "ops-event.sh"), "look", "T1", "look"],
                      env={"OPS_FIELDS": json.dumps(TestLookEventValues.GOOD), "OPS_TS": "2026-01-02T12:00:00+00:00"})
        self.assertEqual(p.returncode, 1, p.stdout)
        self.assertIn("a look event is not back-dated (OPS_TS)", p.stderr)

    def test_f7_an_empty_look_report_is_refused(self):
        p = self.record("a1", "architect", "--look-report", "", *LOOK)
        TestLookRefusals.refused(self, p, "spend:look-report", "--look-report : no such file, or it is empty")


class TestFixRound2(Looks):
    """BK69 fix round 2: the re-check's N1 and N2 (findings-fix1.md), tests only."""

    def write(self, **change):
        return self.run_([str(self.rt / "ops-event.sh"), "look", "T1", "look"],
                         env={"OPS_FIELDS": json.dumps(dict(TestLookEventValues.GOOD, **change))})

    def test_n1_the_area_must_be_the_whole_of_the_ids_area(self):
        # door-1-2 is area door-1, number 2: the area door matches its start only (re.match would pass it)
        for area, look in (("door", "l20260102-door-1-2"), ("spend.ledger", "l20260102-spendxledger-1")):
            with self.subTest(area=area):
                p = self.write(area=area, look=look, report=f"looks/{look}.md")
                self.assertEqual(p.returncode, 1, p.stdout)
                self.assertIn("a look event's OPS_FIELDS has a wrong area (spend.sh writes it)", p.stderr)

    def test_n2_a_name_that_starts_with_two_dots_is_a_path_inside_the_root(self):
        for key in ("reach", "read"):
            with self.subTest(key=key):
                p = self.write(**{key: ["docs/..x", "..y"]})
                self.assertEqual(p.returncode, 0, p.stderr)
