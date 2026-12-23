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
