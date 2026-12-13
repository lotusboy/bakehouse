"""BK32: `bakehouse record register -m ...` and `bakehouse record ops -m ...`, the PM's two remaining hand records
commits as commands. Each is `record ledgers` with a list of one file: the health register (the binding's `register`,
under registers/, as commands/health.md resolves it), or this writer's ops ledger file. `record ops` refuses while the
file holds a sealed line no commit holds yet, so no commit carries a sealed line without its Sealed-line trailer.
Standard library only; every test builds scratch repositories in a temporary folder (test_record_ledgers' Base).
python3 -m unittest runtime/tests/test_record_register_ops.py
"""

import json
import subprocess
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_record_ledgers as trl  # noqa: E402
import bakehouse_setup  # noqa: E402 - test_run_folders puts runtime/ on the path

locator = trl.locator
rf = trl.rf


def row(kind, **more):
    return json.dumps({"ts": "2026-12-13T10:00:00+00:00", "kind": kind, "task": "W-1", **more}) + "\n"


class Cmd(trl.Base):
    def run_cmd(self, sub, *msgs, cwd=None):
        return self.bakehouse("record", sub, *[x for m in msgs or ("W-1: records",) for x in ("-m", m)], cwd=cwd)

    def set_binding(self, **fields):
        binding = self.repo / ".team" / "binding.json"
        b = json.loads(binding.read_text())
        b.update(fields)
        binding.write_text(json.dumps(b))


class Register(Cmd):
    """record register, records format 1."""

    def test_the_bindings_register_alone_is_committed(self):
        self.set_binding(register="repo-health.json")
        self.write(self.records, {"registers/repo-health.json": '{"parts": {}}\n', "registers/health.json": "{}\n",
                                  "decisions/ledger.jsonl": "{}\n", "ops/events.jsonl": "{}\n{}\n"})
        rc, out = self.run_cmd("register", "health(repo): register as of 2026-12-13",
                               "Co-Authored-By: Bob <bob@example.com>")
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.committed(), ["registers/repo-health.json"])
        self.assertEqual(self.git(self.records, "log", "-1", "--format=%B").strip(),
                         "health(repo): register as of 2026-12-13\n\nCo-Authored-By: Bob <bob@example.com>")
        self.assertEqual(self.status(), [" M ops/events.jsonl", "?? decisions/ledger.jsonl",
                                         "?? registers/health.json"])
        self.assertIn("left uncommitted, not on the list", out)

    def test_no_register_in_the_binding_is_registers_health_json(self):
        self.write(self.records, {"registers/health.json": "{}\n"})
        rc, out = self.run_cmd("register")
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.committed(), ["registers/health.json"])

    def test_records_json_is_committed_in_format_1(self):  # fix round 1, F4
        self.write(self.records, {"registers/records.json": '{"runs": {}}\n'})
        rc, out = self.run_cmd("register", "records(repo): as of 2026-12-13")
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.committed(), ["registers/records.json"])

    def test_an_unchanged_register_is_nothing_to_commit_exit_0(self):
        self.set_binding(register="health.json")
        self.write(self.records, {"registers/health.json": "{}\n"})
        self._commit(self.records, "register", {})
        head = self.git(self.records, "rev-parse", "HEAD")
        rc, out = self.run_cmd("register")
        self.assertEqual(rc, 0, out)
        self.assertEqual(out.strip(), "bakehouse record: nothing to commit: no file on the list changed")
        self.assertEqual(self.git(self.records, "rev-parse", "HEAD"), head)

    def test_a_refused_commit_exits_1_and_leaves_nothing_staged(self):
        hook = Path(self.git(self.records, "rev-parse", "--path-format=absolute", "--git-path", "hooks")) / "pre-commit"
        hook.parent.mkdir(parents=True, exist_ok=True)
        hook.write_text("#!/bin/sh\necho 'the project hook says no' >&2\nexit 1\n")
        hook.chmod(0o755)
        self.write(self.records, {"registers/health.json": "{}\n"})
        rc, out = self.run_cmd("register")
        self.assertEqual(rc, 1, out)
        self.assertIn("the project hook says no", out)
        self.assertEqual(self.git(self.records, "rev-parse", "HEAD"), self.head)
        self.assertEqual(self.status(), ["?? registers/health.json"])

    def test_no_project_exits_2(self):
        (self.t / "plain").mkdir()
        rc, out = self.run_cmd("register", cwd=self.t / "plain")
        self.assertEqual(rc, 2, out)
        self.assertIn("no project with a team", out)

    def test_bad_usage_exits_2_naming_both_new_commands(self):
        for sub in ("register", "ops"):
            with self.subTest(sub=sub):
                rc, out = self.bakehouse("record", sub, "x")
                self.assertEqual(rc, 2, out)
                self.assertIn(f"bakehouse record {sub} -m <message>", out)


class OpsFormatOne(Cmd):
    """record ops, records format 1: the ops ledger is ops/events.jsonl."""

    def test_the_ops_ledger_alone_is_committed(self):
        self.write(self.records, {"ops/events.jsonl": "{}\n" + row("door", purpose="door") + row("agent-run"),
                                  "decisions/ledger.jsonl": "{}\n"})
        rc, out = self.run_cmd("ops", "W-1: ops ledger")
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.committed(), ["ops/events.jsonl"])
        self.assertEqual(self.status(), ["?? decisions/ledger.jsonl"])

    def test_a_sealed_line_no_commit_holds_is_refused_and_nothing_is_staged(self):
        self.write(self.records, {"ops/events.jsonl": "{}\n" + row("door") + row("sealed", round="first",
                                                                                  path="runs/x/moves.prediction.json")})
        rc, out = self.run_cmd("ops")
        self.assertEqual(rc, 1, out)
        self.assertIn("nothing committed", out)
        self.assertIn("sealed W-1 round first", out)
        self.assertIn("Sealed-line", out)
        self.assertEqual(self.git(self.records, "rev-parse", "HEAD"), self.head)
        self.assertEqual(self.status(), [" M ops/events.jsonl"])

    def test_a_sealed_line_head_holds_does_not_stop_a_later_row(self):
        sealed = row("sealed", round="first", path="runs/x/moves.prediction.json")
        self.write(self.records, {"ops/events.jsonl": "{}\n" + sealed})
        self._commit(self.records, "anchor", {})
        for kind in ("revised", "retired"):
            with self.subTest(kind=kind):
                self.write(self.records, {"ops/events.jsonl": "{}\n" + sealed + row(kind, round="first")})
                rc, out = self.run_cmd("ops")
                self.assertEqual(rc, 1, out)
                self.assertIn(f"{kind} W-1", out)
        self.write(self.records, {"ops/events.jsonl": "{}\n" + sealed + row("work-order-closed")})
        rc, out = self.run_cmd("ops")
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.committed(), ["ops/events.jsonl"])

    def test_an_edit_or_removal_of_committed_lines_is_refused(self):  # fix round 1, F6
        door = row("door", purpose="door")
        self.write(self.records, {"ops/events.jsonl": "{}\n" + door})
        self._commit(self.records, "door", {})
        head = self.git(self.records, "rev-parse", "HEAD")
        for case, text in (("edited", "{}\n" + door.replace("door", "doors", 1) + row("agent-run")),
                           ("removed", "{}\n" + row("agent-run"))):
            with self.subTest(case=case):
                self.write(self.records, {"ops/events.jsonl": text})
                rc, out = self.run_cmd("ops")
                self.assertEqual(rc, 1, out)
                self.assertIn("the ops ledger only grows", out)
                self.assertEqual(self.git(self.records, "rev-parse", "HEAD"), head)
                self.assertEqual(self.status(), [" M ops/events.jsonl"])
        self.write(self.records, {"ops/events.jsonl": "{}\n" + door + row("agent-run")})
        rc, out = self.run_cmd("ops")
        self.assertEqual(rc, 0, out)

    def test_a_committed_ops_ledger_is_nothing_to_commit(self):
        rc, out = self.run_cmd("ops")
        self.assertEqual(rc, 0, out)
        self.assertIn("nothing to commit", out)
        self.assertEqual(self.git(self.records, "rev-parse", "HEAD"), self.head)


class OpsFormatTwo(Cmd):
    """record ops, records format 2: this writer's file, ops/events/<writer id>.jsonl, and no other."""

    def setUp(self):
        super().setUp()
        frozen = {rel: locator.file_sha(self.records / rel) for rel in sorted(locator.LEDGERS.values())}
        self.write(self.records, {locator.FORMAT_FILE: json.dumps({"format": 2, "bakehouse": "0.8.0", "frozen": frozen}),
                                  ".gitignore": bakehouse_setup.GITIGNORE + "registers/records.json\n"})
        self._commit(self.records, "records format 2", {})
        self.git(self.records, "config", locator.WRITER_KEY, "alpha")
        self.head = self.git(self.records, "rev-parse", "HEAD")

    def test_record_register_leaves_records_json_in_format_2(self):  # fix round 1, F4: it is ignored there
        self.write(self.records, {"registers/health.json": "{}\n", "registers/records.json": '{"runs": {}}\n'})
        rc, out = self.run_cmd("register")
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.committed(), ["registers/health.json"])

    def test_this_writers_file_alone_is_committed(self):
        self.write(self.records, {"ops/events/alpha.jsonl": row("door") + row("agent-run"),
                                  "ops/events/beta.jsonl": row("door"), "spend/ledger/alpha.jsonl": "{}\n"})
        rc, out = self.run_cmd("ops")
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.committed(), ["ops/events/alpha.jsonl"])
        self.assertEqual(self.status(), ["?? ops/events/beta.jsonl", "?? spend/ledger/alpha.jsonl"])

    def test_another_writers_loose_sealed_line_is_not_this_writers(self):
        self.write(self.records, {"ops/events/alpha.jsonl": row("door"),
                                  "ops/events/beta.jsonl": row("sealed", round="first")})
        rc, out = self.run_cmd("ops")
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.committed(), ["ops/events/alpha.jsonl"])

    def test_this_writers_loose_sealed_line_is_refused(self):
        self.write(self.records, {"ops/events/alpha.jsonl": row("door") + row("sealed", round="fix1")})
        rc, out = self.run_cmd("ops")
        self.assertEqual(rc, 1, out)
        self.assertIn("ops/events/alpha.jsonl", out)
        self.assertIn("round fix1", out)
        self.assertEqual(self.git(self.records, "rev-parse", "HEAD"), self.head)

    def test_no_writer_id_exits_1_naming_setup(self):
        self.git(self.records, "config", "--unset", locator.WRITER_KEY)
        rc, out = self.run_cmd("ops")
        self.assertEqual(rc, 1, out)
        self.assertIn("bakehouse setup", out)

    def test_it_waits_for_the_writer_lock(self):
        # a seal's append and anchor hold this lock: the check and the commit never run between them
        import records_sync
        self.write(self.records, {"ops/events/alpha.jsonl": row("door")})
        with records_sync.writer_lock(self.records):
            run = subprocess.Popen(["python3", str(rf.BAKEHOUSE), "record", "ops", "-m", "W-1: ops ledger"],
                                   cwd=self.repo, env=self.env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                   text=True)
            time.sleep(1.5)
            waiting = run.poll() is None
            # a sealed line written while the lock is held (as a seal whose anchor then failed) is seen
            with open(self.records / "ops" / "events" / "alpha.jsonl", "a") as f:
                f.write(row("sealed", round="first"))
        out = run.communicate(timeout=60)[0]
        self.assertTrue(waiting, out)
        self.assertEqual(run.returncode, 1, out)
        self.assertEqual(self.git(self.records, "rev-parse", "HEAD"), self.head)


if __name__ == "__main__":
    unittest.main()
