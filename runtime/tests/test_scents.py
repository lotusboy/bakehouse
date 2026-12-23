"""Tests for BK70: `bakehouse scents` (runtime/bakehouse_scents.py), the read-only scent script: each scent the records
give (smell, task, where, points, toward, evidence) and the proposed start reach. Standard library only. Each test
builds a scratch project (test_door's); nothing outside a temporary folder is read or written."""
import hashlib
import json
import subprocess
import time
import unittest
from datetime import datetime
from pathlib import Path

import test_door
from test_status import BAKEHOUSE

RUNTIME = Path(__file__).resolve().parents[1]
BUILT = (RUNTIME / "bakehouse_scents.py").is_file()
TRACKED = {**test_door.TREE, "tracker": {"id": "^A[0-9]+$", "file": "docs/BACKLOG.md"}}
LEDGERS = ("ops/events.jsonl", "decisions/ledger.jsonl", "spend/ledger.jsonl")


class Scratch(test_door.Door):
    """A scratch project with a tracker file, its three ledgers and a work order A1 whose ground is src/a.py."""

    def setUp(self):
        super().setUp()
        (self.repo / ".team" / "binding.json").write_text(json.dumps(TRACKED))
        self.backlog('- id: A1\n- ground: "src/a.py"\n\n- id: A2\n- ground: "src/b.py"\n')
        for rel in LEDGERS:
            (self.records() / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.records() / rel).touch()

    def backlog(self, text):
        (self.repo / "docs").mkdir(exist_ok=True)
        (self.repo / "docs" / "BACKLOG.md").write_text(text)
        self.git(self.repo, "add", "-A")
        self.git(self.repo, "commit", "-q", "-m", "backlog")

    def stamp(self, days_ago=1):
        return datetime.fromtimestamp(time.time() - days_ago * 86400).astimezone().isoformat(timespec="seconds")

    def event(self, rel, **fields):
        with (self.records() / rel).open("a") as out:
            out.write(json.dumps(fields) + "\n")

    def scents(self, *args, code=0):
        p = subprocess.run([str(BAKEHOUSE), "scents", *args], cwd=self.repo, capture_output=True, text=True,
                           env=self.env, timeout=300)
        self.assertEqual(p.returncode, code, p.stdout + p.stderr)
        return p

    def ledgers(self):
        """{ledger: (its line count, its sha256)}, and the records worktree's git status."""
        out = {}
        for rel in LEDGERS:
            data = (self.records() / rel).read_bytes()
            out[rel] = (data.count(b"\n"), hashlib.sha256(data).hexdigest())
        return out, self.git(self.records(), "status", "--porcelain", "--untracked-files=all")


@unittest.skipUnless(BUILT, "pins the command: skipped until runtime/bakehouse_scents.py exists (BK70 step 1)")
class WritesNothing(Scratch):
    """mustNotMove: a run of `bakehouse scents` leaves the ops, decision and spend ledgers and the records worktree
    unchanged, with every source a scent reads present."""

    def test_a_run_leaves_the_ledgers_and_the_records_unchanged(self):
        self.ask("A1", fixRound=2, triggers=["re-check", "upstream"], upstream="the feed", layer="out",
                 owners=2, pmCause="a PM workaround")
        self.event("ops/events.jsonl", ts=self.stamp(), kind="fix-round", task="A1", round=2)
        self.event("ops/events.jsonl", ts=self.stamp(), kind="door", task="A1", outcome="look-around")
        self.event("spend/ledger.jsonl", ts=self.stamp(2), kind="architect", task="A1", tokens=10)
        before = self.ledgers()
        for args in (["--task", "A1"], ["--json", "--task", "A1"], [], ["--json"], ["src/a.py"]):
            with self.subTest(args=args):
                self.scents(*args)
                self.assertEqual(self.ledgers(), before)


def load_tests(loader, tests, pattern):
    """Only this file's own tests: Scratch's base, test_door.Door, holds the door's tests."""
    suite = unittest.TestSuite()
    for case in [v for v in globals().values() if isinstance(v, type) and issubclass(v, Scratch) and v is not Scratch]:
        suite.addTests(case(n) for n in sorted(case.__dict__) if n.startswith("test_"))
    return suite


if __name__ == "__main__":
    unittest.main()
