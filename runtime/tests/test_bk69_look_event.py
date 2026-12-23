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
