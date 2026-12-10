"""BK24 (load): a command's gate-refused event is written with no time cap, and a write that still fails is said
in one stderr line naming the gate and the reason; the command's exit code and message do not change. The
agent-roles hook keeps its cut (gate_event.WAIT_S, and what is left of its own run). A project that keeps no ops
ledger gets no line (test_gate_events.TestRefusalsWriteOneEvent.test_decision_refusal_output_is_unchanged_without_a
_ledger). Standard library only; every test writes to a scratch project (test_gate_events.Scratch)."""

import json
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_gate_events as tge  # noqa: E402


class CommandWait(tge.SpendScratch):
    # the helpers of test_gate_events' refusal tests, borrowed as they are (their tests are not: no TestCase of
    # that module is bound in this one, so the loader runs this file's own tests only)
    decision, trio, pg, rc, hook, home, pre = (getattr(tge.TestRefusalsWriteOneEvent, n) for n in
                                               ("decision", "trio", "pg", "rc", "hook", "home", "pre"))

    def writer(self, body):
        """Replace the scratch runtime's ops-event.sh with a shell script; the real one stays beside it."""
        ops = self.rt / "ops-event.sh"
        real = self.rt / "ops-event-real.sh"
        if not real.exists():
            ops.rename(real)
        ops.write_text("#!/bin/sh\n" + body)
        ops.chmod(0o755)

    def failing(self):
        self.writer('echo "ops-event: the disk is full" >&2\nexit 1\n')

    def test_a_command_refusal_writes_its_event_when_the_write_takes_longer_than_3_s(self):
        self.writer(f'sleep 4\nexec "{self.rt / "ops-event-real.sh"}" "$@"\n')
        t0 = time.monotonic()
        p = self.decision("ask", "--category", " ")
        self.assertGreaterEqual(time.monotonic() - t0, 4)
        self.assertEqual((p.returncode, p.stdout, p.stderr), (1, "", "decision: --category is empty\n"))
        self.assertEqual([e["gate"] for e in self.refusals()], ["decision:category"])

    def test_decision_prints_one_line_naming_the_gate_and_reason_when_its_event_cannot_be_written(self):
        self.failing()
        p = self.decision("ask", "--category", " ")
        self.assertEqual(
            (p.returncode, p.stdout, p.stderr),
            (1, "", "decision: gate event decision:category not written: ops-event: the disk is full\n"
                    "decision: --category is empty\n"),
        )
        self.assertEqual(self.refusals(), [])

    def test_spend_prints_one_line_naming_the_gate_and_reason_when_its_event_cannot_be_written(self):
        fast = self.spend("wave", "open")
        self.failing()
        p = self.spend("wave", "open")
        self.assertEqual(fast.stderr, "spend: wave open needs a name\n")
        self.assertEqual(
            (p.returncode, p.stdout, p.stderr),
            (fast.returncode, fast.stdout,
             "spend: gate event spend:wave-args not written: ops-event: the disk is full\n" + fast.stderr),
        )

    def test_predict_gate_prints_one_line_naming_the_gate_and_reason_when_its_event_cannot_be_written(self):
        m = self.trio(self.work / "runs" / "x", {**tge.PG_BASE, "rules:fired": 121, "gaps:open": 11})
        fast = self.pg("check", "--measured", str(m), "--task", "T7")
        self.failing()
        p = self.pg("check", "--measured", str(m), "--task", "T7")
        self.assertEqual((p.returncode, p.stdout), (fast.returncode, fast.stdout))
        self.assertEqual(fast.returncode, 1)
        self.assertEqual(
            p.stderr,
            fast.stderr + "predict-gate: gate event predict-gate:check not written: ops-event: the disk is full\n",
        )

    def test_records_check_prints_one_line_naming_the_gate_and_reason_when_its_event_cannot_be_written(self):
        bad = self.root / "bad.json"
        bad.write_text("[]")
        args = ("--binding", str(bad), "--repo", str(self.work), "--no-write")
        fast = self.rc(*args)
        self.failing()
        p = self.rc(*args)
        self.assertEqual((p.returncode, p.stdout), (fast.returncode, fast.stdout))
        self.assertEqual(fast.returncode, 2)
        self.assertEqual(
            p.stderr,
            fast.stderr
            + "records-check: gate event records-check:input not written: ops-event: the disk is full\n",
        )

    def test_a_command_write_is_cut_at_its_own_cap_and_says_so(self):
        # review F5: a lock that never frees cannot hang a command; the cap is gate_event.COMMAND_WAIT_S (30 s),
        # lowered here to 1 s in this process
        sys.path.insert(0, str(self.rt))
        import importlib.util
        spec = importlib.util.spec_from_file_location("gate_event_f5", self.rt / "gate_event.py")
        ge = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(ge)
        ge.COMMAND_WAIT_S = 1
        self.writer("sleep 10\n")
        t0 = time.monotonic()
        why = ge.refused("decision:category", "p", "n", path=str(self.root), wait=None)
        self.assertLess(time.monotonic() - t0, 5)
        self.assertEqual(why, "ops-event.sh did not finish in 1 s; cut")
        self.assertFalse(isinstance(why, ge.NoLedger))

    def test_a_git_repository_with_no_team_gets_no_line(self):
        # review F10 (option B): no team, so the reason is a NoLedger and lost() prints nothing
        import contextlib
        import importlib.util
        import io
        import subprocess as sp
        repo = self.root / "no-team"
        repo.mkdir()
        sp.run(["git", "init", "-q", str(repo)], check=True)
        spec = importlib.util.spec_from_file_location("gate_event_f10", self.rt / "gate_event.py")
        ge = importlib.util.module_from_spec(spec)
        sys.path.insert(0, str(self.rt))
        spec.loader.exec_module(ge)
        why = ge.refused("decision:category", "p", "n", path=str(repo), wait=None)
        self.assertIsInstance(why, ge.NoLedger)
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            ge.lost("decision", "decision:category", why)
        self.assertEqual(err.getvalue(), "")

    def test_a_hook_write_is_still_cut_at_3_s(self):
        d = self.pre("role:no-such-role", "p")
        fast = self.hook(d)
        self.writer("sleep 30\n")
        t0 = time.monotonic()
        slow = self.hook(d)
        took = time.monotonic() - t0
        self.assertEqual((slow.returncode, slow.stdout, slow.stderr), (fast.returncode, fast.stdout, fast.stderr))
        self.assertEqual(json.loads(slow.stdout)["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertLess(took, 8)
        self.assertGreaterEqual(took, 2)
        self.assertEqual(len(self.refusals()), 1)
        log = (self.machine / "logs" / "agent-roles.log").read_text()
        self.assertRegex(log, r"GATE-EVENT dispatch:role-unresolved not written: ops-event\.sh did not finish in "
                              r"[0-9.]+ s; cut")


if __name__ == "__main__":
    unittest.main()
