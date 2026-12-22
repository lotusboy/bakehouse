"""BK68: a fix round and an andon are each one event in the ops ledger. Standard library only.

TestPins holds what must not move (written first, passing on 22fd33a): an ask that opens no fix round and names no
andon writes the decision row it wrote before and no ops event; a fix-round ask's decision row is unchanged; every
existing ops event kind keeps its keys. rounds() over the real records is pinned by the record folder's driver
table (drivers/rounds_table.py), not here. Every test writes to a scratch project, never to a real ledger."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_gate_events as tge  # noqa: E402  (by module: a class imported by name would run its tests here too)

KEYS = ["ts", "role", "kind", "task", "purpose", "model", "effort", "count", "tokens", "durationS", "outcome", "note",
        "commit"]
UPSTREAM = ["--upstream", "the extract step hands over merged cells"]
CHANGE = ["--layer", "in", "--owners", "1", "--area", "reader"]


class Project(tge.Scratch):
    def decision(self, *args, env=None):
        return self.run_([str(self.rt / "decision.sh"), *args], env=env)

    def ask(self, *extra, did=None, q="Go on?", env=None):
        args = ["ask", "--category", "spend", "--question", q, "--option", "yes", "--option", "no",
                "--recommendation", "yes", "--confidence", "0.9", "--evidence-kind", "measured", "--evidence", "x"]
        return self.decision(*args, *(["--id", did] if did else []), *extra, env=env)

    def asks(self):
        p = self.records / "decisions" / "ledger.jsonl"
        return [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []


class TestPins(Project):
    def test_an_ask_with_no_fix_round_and_no_andon_writes_todays_rows(self):
        p = self.ask("--task", "T1", did="d20260102-aaaaaa")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(self.asks(), [{
            "kind": "ask", "id": "d20260102-aaaaaa", "ts": "2026-01-02T12:00:00+00:00", "stream": "work",
            "project": None, "category": "spend", "question": "Go on?", "options": ["yes", "no"],
            "recommendation": "yes", "confidence": 0.9, "evidence": {"kind": "measured", "pointer": "x"},
            "blind": False, "autonomous": False, "questionsRef": None, "read": None, "task": "T1", "fixRound": None,
            "rechecked": None, "upstream": None, "steppedBack": None, "pmCause": None, "recheck": False,
            "change": False, "layer": None, "owners": None, "area": None, "architectOption": None, "triggers": [],
            "backfilled": True}])
        self.assertEqual(self.events(), [])

    def test_a_fix_round_asks_decision_row_is_unchanged(self):
        p = self.ask("--task", "T1", "--fix-round", "1", *UPSTREAM, *CHANGE, did="d20260102-bbbbbb")
        self.assertEqual(p.returncode, 0, p.stderr)
        (row,) = self.asks()
        self.assertEqual(list(row), [
            "kind", "id", "ts", "stream", "project", "category", "question", "options", "recommendation",
            "confidence", "evidence", "blind", "autonomous", "questionsRef", "read", "task", "fixRound", "rechecked",
            "upstream", "steppedBack", "pmCause", "recheck", "change", "layer", "owners", "area", "architectOption",
            "triggers", "backfilled"])
        self.assertEqual((row["fixRound"], row["change"], row["upstream"]), (1, True, UPSTREAM[1]))
        self.assertEqual([e for e in self.events() if e["kind"] != "fix-round"], [])

    def test_every_existing_kind_keeps_its_keys(self):
        for kind in ("agent-run", "fan-out", "loop", "handshake", "diagnosis", "decision-asked", "decision-answered",
                     "status-run", "session-start", "session-end", "work-order-closed", "note"):
            with self.subTest(kind=kind):
                p = self.run_([str(self.rt / "ops-event.sh"), kind, "T1", "a purpose"])
                self.assertEqual(p.returncode, 0, p.stderr)
                self.assertEqual(list(json.loads(p.stdout)), KEYS)
        p = self.run_([str(self.rt / "ops-event.sh"), "gate-refused", "T1", "x", "-", "-", "-", "-", "-", "refused",
                       "n", "decision:category"])
        self.assertEqual(list(json.loads(p.stdout)), KEYS + ["gate"])
        p = self.run_([str(self.rt / "ops-event.sh"), "door", "T1", "door", "-", "-", "-", "-", "-", "fast", "r"],
                      env={"OPS_TS": "2026-01-02T12:00:00+00:00"})
        self.assertEqual((p.returncode, p.stderr.strip()),
                         (1, "ops-event: a door event is stamped now: OPS_TS cannot back-date one"))
        self.assertEqual([e["kind"] for e in self.events()][-1], "gate-refused")
