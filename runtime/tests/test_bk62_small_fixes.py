"""BK62: five small fixes. (63) an ask with --waves is told its answer approves no raise, and wave raise's refusal names
the route that works; (48) the door's import scan opens only regular files; (55) mutate's slow-run warning names every
route past the limit and the load checks to come; (59) bakehouse sync sends the writer to `bakehouse record ops` only
when record ops would commit the lines, counted by line. (47 is a rename in test_agent_roles_door.py.) Standard
library only. python3 -m unittest runtime/tests/test_bk62_small_fixes.py
"""

import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import decision  # noqa: E402
import mutate  # noqa: E402
import ops_ledger  # noqa: E402
import test_gate_events as tge  # noqa: E402 - modules, so their tests are not collected here again
import test_mutate as tm  # noqa: E402
import test_records_sync as trs  # noqa: E402

RUNTIME = Path(__file__).resolve().parents[1]


class WavesRoute(tge.Scratch):
    """63: one route sentence, decision.WAVES_ROUTE, in the ask's note and in wave raise's refusal."""

    def setUp(self):
        super().setUp()
        self.src = self.work / "rates.csv"
        self.src.write_text("Band,Rate\n1 to 25,0.5\n")

    def tool(self, name, *args):
        env = {k: v for k, v in self.env.items() if k != "DECISION_NOW"}  # the real clock: an answer that approves
        return subprocess.run([str(self.rt / name), *args], cwd=self.work, capture_output=True, text=True, env=env)

    def ask(self, *extra):
        p = self.tool("decision.sh", "ask", "--category", "spend", "--question", "Close the waves over their ceilings?",
                      "--option", "accept", "--option", "no", "--recommendation", "accept", "--confidence", "0.9",
                      "--evidence-kind", "measured", "--evidence", "WIP.md", "--read", str(self.src),
                      "--read-what", "rows 1-2", "--approves", "accept", *extra)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        return p

    def test_63a_an_ask_with_waves_prints_the_route_on_stderr_and_the_id_last_on_stdout(self):
        p = self.ask("--waves", "a,b")
        notes = [x for x in p.stderr.splitlines() if x.startswith("decision: note: ")]
        self.assertEqual(notes, [f"decision: note: {decision.WAVES_ROUTE}"], p.stderr)
        self.assertIn("never a raise", decision.WAVES_ROUTE)
        self.assertIn("--approves <the option that names it> and no --waves", decision.WAVES_ROUTE)
        did = p.stdout.strip().splitlines()[-1]
        rows = [json.loads(x) for x in (self.records / "decisions" / "ledger.jsonl").read_text().splitlines() if x]
        (ask,) = [r for r in rows if r.get("kind") == "ask" and r.get("id") == did]
        self.assertEqual(ask["waves"], ["a", "b"])

    def test_63a_an_ask_with_no_waves_prints_no_route_note(self):
        p = self.ask()
        self.assertNotIn("never a raise", p.stderr)

    def test_63b_wave_raise_refusal_keeps_its_text_then_names_the_route(self):
        p = self.ask("--waves", "a,b")
        did = p.stdout.strip().splitlines()[-1]
        self.assertEqual(self.tool("decision.sh", "answer", did, "--choice", "accept").returncode, 0)
        self.assertEqual(self.tool("spend.sh", "wave", "open", "c", "--ceiling", "1000").returncode, 0)
        p = self.tool("spend.sh", "wave", "raise", "c", "--ceiling", "9000", "--decision", did)
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn(f"decision {did} names the waves a, b: it approves closing them over their ceilings, not a "
                      f"raise: {decision.WAVES_ROUTE}", p.stderr)
        self.assertNotIn("ask the owner a decision for the raise", p.stderr)
        self.assertEqual(self.refusals()[-1]["gate"], "spend:wave-raise")


class DoorRegularFiles(unittest.TestCase):
    """48: importers() opens a file only when os.stat says it is a regular file; it returns, it does not block."""

    def setUp(self):
        self.repo = Path(tempfile.mkdtemp())
        self.addCleanup(subprocess.run, ["rm", "-rf", str(self.repo)])
        (self.repo / "src").mkdir()
        files = {"src/core.py": "x = 1\n", "src/user.py": "import core\n", "src/pipe.py": "import core\n",
                 "src/tool": "#!/usr/bin/env python3\nimport core\n", "src/real.py": "import core\n"}
        for f, text in files.items():
            (self.repo / f).write_text(text)
        os.symlink("real.py", self.repo / "src/link.py")  # a link to a regular file: read as today
        os.symlink("nowhere.py", self.repo / "src/broken.py")  # os.stat cannot find it: skipped as today
        self.git("init", "-q")
        self.git("add", "-A")
        self.git("-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "-m", "modules")
        for f in ("src/pipe.py", "src/tool"):  # tracked, then a FIFO in the working tree
            (self.repo / f).unlink()
            os.mkfifo(self.repo / f)

    def git(self, *args):
        subprocess.run(["git", "-C", str(self.repo), *args], check=True, capture_output=True)

    def scan(self):
        code = ("import json, sys; import bakehouse_door as d; "
                "print(json.dumps(d.importers(sys.argv[1], ['src'], ['src/core.py'])))")
        p = subprocess.run([sys.executable, "-c", code, str(self.repo)], cwd=RUNTIME, capture_output=True, text=True,
                           timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout)

    def test_48_a_tracked_fifo_is_not_opened_and_the_scan_returns(self):
        try:
            found, unread = self.scan()
        except subprocess.TimeoutExpired:
            self.fail("importers() blocked on a FIFO")
        self.assertEqual(sorted(found["src/core.py"]), ["src/link.py", "src/real.py", "src/user.py"])
        self.assertEqual(unread, ["src/pipe.py"], "a .py that is not a regular file is unread; the script is not one")


class SlowWarning(unittest.TestCase):
    """55: slow_warning names every route whose own estimate passes TIMEOUT, costliest first; the load checks."""

    def test_55_two_routes_past_the_limit_are_both_named_costliest_first(self):
        took = {("a",): 400.0, ("b",): 500.0}
        todo = [{"file": "x.py", "argv": ["a"]}, {"file": "y.py", "argv": ["b"]}]
        w = mutate.slow_warning(took, todo)
        self.assertIn("The routes: b (its control took 500.0 s); a (its control took 400.0 s).", w)
        self.assertNotIn("load check", w)

    def test_55_the_costliest_alone_when_none_passes_alone(self):
        took = {("a",): 200.0, ("b",): 150.0}
        todo = [{"file": "x.py", "argv": ["a"]}, {"file": "y.py", "argv": ["b"]}]
        w = mutate.slow_warning(took, todo)
        self.assertIn("The route: a (its control took 200.0 s). Fixes:", w)
        self.assertNotIn(" b (", w)

    def test_55_the_load_checks_to_come_are_named(self):
        took = {("a",): 400.0}
        todo = [{"file": "x.py", "argv": ["a"]}]
        w = mutate.slow_warning(took, todo, 3)
        self.assertIn(" 3 load check(s) run too, after this warning; the estimate leaves their time out.", w)
        self.assertNotIn("load check", mutate.slow_warning(took, todo, 0))
        self.assertIsNone(mutate.slow_warning({("a",): 200.0}, todo, 5))


class SlowWarningBatch(tm.Fixture):
    """55: batch counts the load checks with the match it runs them by, and passes the count."""

    def test_55_batch_names_its_load_checks_in_the_warning(self):
        self.bind(env={"PYTHONPATH": "{root}"}, loads={"files": "*.py", "command": [sys.executable, "-c", tm.LOADS]})
        argv = ["--mutants", str(self.mutants(tm.KILL, tm.LIVE)), "--repo", str(self.repo), "--binding",
                str(self.binding), "--record", str(self.rec), "--round", "first", "--work", str(self.work)]
        clock = iter(range(0, 10**6, 400))  # each control reads 400 s: 1 probe + 2 mutants = 1200 s
        fake = types.SimpleNamespace(monotonic=lambda: next(clock))
        err, out = io.StringIO(), io.StringIO()
        with mock.patch.object(mutate, "time", fake), contextlib.redirect_stderr(err), contextlib.redirect_stdout(out):
            code = mutate.main(argv)
        self.assertEqual(code, 0, err.getvalue() + out.getvalue())
        (w,) = [x for x in err.getvalue().splitlines() if x.startswith("mutate: warning:")]
        self.assertIn("about 1200 s", w)
        self.assertIn(" 1 load check(s) run too", w)
        self.assertIn("loads ok: lib.py", out.getvalue())

    def test_55_a_file_the_loads_glob_misses_gets_no_load_check(self):  # fix round 1, review F5 (mutant M6)
        self.bind(env={"PYTHONPATH": "{root}"}, loads={"files": "nomatch_*.py", "command": [sys.executable, "-c",
                                                                                          tm.LOADS]})
        argv = ["--mutants", str(self.mutants(tm.KILL, tm.LIVE)), "--repo", str(self.repo), "--binding",
                str(self.binding), "--record", str(self.rec), "--round", "first", "--work", str(self.work)]
        clock = iter(range(0, 10**6, 400))
        fake = types.SimpleNamespace(monotonic=lambda: next(clock))
        err, out = io.StringIO(), io.StringIO()
        with mock.patch.object(mutate, "time", fake), contextlib.redirect_stderr(err), contextlib.redirect_stdout(out):
            code = mutate.main(argv)
        self.assertEqual(code, 0, err.getvalue() + out.getvalue())
        (w,) = [x for x in err.getvalue().splitlines() if x.startswith("mutate: warning:")]
        self.assertNotIn("load check", w)
        self.assertNotIn("loads ok", out.getvalue())


class SyncLine(trs.Base):
    """59: the sync line names `bakehouse record ops` only when record ops would commit the lines."""

    OPS = "ops/events/alpha.jsonl"

    def setUp(self):
        super().setUp()
        self.origin_setup()
        self.f = self.records / self.OPS
        self.f.parent.mkdir(parents=True, exist_ok=True)

    def commit_ops(self, data):
        self.f.write_bytes(data)
        self.rgit("add", "--", self.OPS)
        self.rgit("commit", "-q", "-m", "ops", "--", self.OPS)

    def sync_line(self):
        p = self.bakehouse("sync", "--repo", self.repo)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        lines = p.stdout.splitlines()
        self.assertEqual(len(lines), 2, p.stdout)
        return lines[1]

    def test_59_a_changed_committed_line_gives_the_refusal_not_record_ops(self):
        self.commit_ops(b'{"kind": "note", "n": 0}\n{"kind": "note", "n": 1}\n')
        self.f.write_bytes(b'{"kind": "note", "n": 0}\n{"kind": "note", "n": 9}\n{"kind": "note", "n": 2}\n')
        line = self.sync_line()
        self.assertIn("bakehouse sync: 2 of this writer's ops lines are in no commit", line)
        self.assertNotIn("record ops", line)
        self.assertIn(ops_ledger.REFUSALS["changed"], line)

    def test_59_a_loose_sealed_line_gives_the_refusal_not_record_ops(self):
        self.commit_ops(b'{"kind": "note", "n": 0}\n')
        with self.f.open("ab") as h:
            h.write(b'{"kind": "sealed", "task": "T1", "round": "first", "path": "runs/x"}\n')
        line = self.sync_line()
        self.assertIn("bakehouse sync: 1 of this writer's ops lines are in no commit", line)
        self.assertNotIn("record ops", line)
        self.assertIn(ops_ledger.REFUSALS["sealed"], line)

    def test_59_a_committed_last_line_with_no_final_newline_is_not_counted(self):
        self.commit_ops(b'{"kind": "note", "n": 0}\n{"kind": "note", "n": 1}')
        with self.f.open("ab") as h:
            h.write(b'\n{"kind": "note", "n": 2}\n')
        line = self.sync_line()
        self.assertIn("bakehouse sync: 1 of this writer's ops lines are in no commit", line)
        self.assertIn("`bakehouse record ops", line)

    def test_59_a_blank_line_appended_is_counted_as_at_base(self):  # fix round 1, review F1
        self.commit_ops(b'{"kind": "note", "n": 0}\n')
        with self.f.open("ab") as h:
            h.write(b'\n   \n')
        line = self.sync_line()
        self.assertIn("bakehouse sync: 2 of this writer's ops lines are in no commit", line)
        self.assertIn("`bakehouse record ops", line)

    def test_59_lines_only_removed_gives_the_refusal(self):  # fix round 1, review F3 (mutant M4)
        self.commit_ops(b'{"kind": "note", "n": 0}\n{"kind": "note", "n": 1}\n')
        self.f.write_bytes(b'{"kind": "note", "n": 0}\n')
        line = self.sync_line()
        self.assertEqual(line, "bakehouse sync: no commit can take this writer's ops file as it is: the file "
                               + ops_ledger.REFUSALS["changed"])

    def test_59_record_ops_builds_its_changed_refusal_from_the_shared_words(self):  # fix round 1, F2 (mutant M1)
        self.commit_ops(b'{"kind": "note", "n": 0}\n{"kind": "note", "n": 1}\n')
        self.f.write_bytes(b'{"kind": "note", "n": 0}\n{"kind": "note", "n": 9}\n')
        p = self.bakehouse("record", "ops", "-m", "x", cwd=self.repo)
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn(" changes or removes lines its last commit holds, and the ops ledger only grows: put those "
                      "lines back as they were committed, then run this again", p.stdout + p.stderr)
        self.assertIn(ops_ledger.REFUSALS["changed"] + ", then run this again", p.stdout + p.stderr)
        self.assertIn("the file " + ops_ledger.REFUSALS["changed"], self.sync_line())

    def test_59_plain_added_lines_are_named_with_record_ops_as_today(self):
        self.commit_ops(b'{"kind": "note", "n": 0}\n')
        with self.f.open("ab") as h:
            h.write(b'{"kind": "note", "n": 1}\n{"kind": "note", "n": 2}\n')
        line = self.sync_line()
        self.assertEqual(line, "bakehouse sync: 2 of this writer's ops lines are in no commit, so no sync moves them: "
                               "`bakehouse record ops -m \"<message>\"` commits them")


if __name__ == "__main__":
    unittest.main()
