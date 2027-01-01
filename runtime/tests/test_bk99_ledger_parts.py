"""BK99: a large ledger file is left for the next one at its writer's next line, once HEAD holds every line of it."""

import importlib.util
import json
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import decision  # noqa: E402
import locator  # noqa: E402
import ops_ledger  # noqa: E402
import test_bk92_one_format as b92  # noqa: E402 - modules, so their tests are not collected here again
import test_close_run_mode as crm  # noqa: E402

NEXT = "alpha0-0002"


def gate_module():
    spec = importlib.util.spec_from_file_location("predict_gate_bk99", Path(ops_ledger.__file__).with_name("predict-gate.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Names(unittest.TestCase):
    """Each name reads after the one before it on 0.18.85 too: WRITER's form, sorted by name (ledger_files)."""

    def test_every_name_sorts_after_the_last_one_and_fits(self):
        for w in ("alpha", "w1a2b3c4d", "a" * 26, "b" * 27, "bob-of-the-long-machine-name-012", "z" * 17 + "a" * 15):
            names = [w] + [f"{locator.part_start(w)}{n:04d}" for n in (2, 3, 9, 10, 99, 100, 1000, 9999)]
            self.assertEqual([n + ".jsonl" for n in names], sorted(n + ".jsonl" for n in names), w)
            self.assertTrue(all(locator.WRITER.fullmatch(n) for n in names), names)

    def test_two_long_ids_and_a_hand_changed_id_share_no_file(self):
        self.assertNotEqual(locator.part_start("c" * 31 + "1"), locator.part_start("c" * 31 + "2"))
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "ops" / "events"
            f.mkdir(parents=True)
            for n in ("name", "name0-0002", "name2"):
                (f / f"{n}.jsonl").write_text("{}\n")
            self.assertEqual(locator.latest_file(f / "name2.jsonl").stem, "name2")
            self.assertEqual(locator.latest_file(f / "name.jsonl").stem, "name0-0002")
            long = "c" * 30
            (f / f"{long}.jsonl").write_text("{}\n")
            part = f / f"{locator.part_start(long)}0002.jsonl"
            self.assertEqual(ops_ledger.lock_path(part), ops_ledger.lock_path(f / f"{long}.jsonl"))


class Parts(b92.Base):
    def setUp(self):
        super().setUp()
        self.writer("alpha")

    def big(self, field="ops_ledger", name="alpha", commit=True):
        """The writer's file, over the limit by one long line."""
        p = self.wfile(field, name)
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("a") as f:
            f.write(json.dumps({"kind": "note", "event": "note", "note": "x" * locator.PART_LIMIT}) + "\n")
        if commit:
            self.commit_records()
        return p

    def uncommitted(self, folder):  # the scratch records have no .gitignore, which names the lock files
        return [x for x in self.rgit("status", "--porcelain", "--", folder).splitlines() if not x.endswith(".lock")]

    def spend(self, wave):
        return ["spend.sh", "wave", "open", wave, "--ceiling", "500", "--repo", self.repo]

    def start(self, cmd):
        return subprocess.Popen([str(self.rt / cmd[0]), *map(str, cmd[1:])], cwd=self.repo, text=True,
                                env=dict(self.env, OPS_REPO=str(self.repo)), stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE)

    def test_each_ledger_starts_its_next_file_on_its_own(self):
        tools = {"ops_ledger": ["ops-event.sh", "note", "-", "n"], "lanes_ledger": ["lane-event.sh", "merge", "lane=a"],
                 "spend_ledger": self.spend("W1"),
                 "decisions_ledger": ["decision.sh", "ask", "--repo", self.repo, "--category", "scope", "--question",
                                      "Which?", "--option", "a", "--option", "b", "--recommendation", "a", "--confidence", "0.9",
                                      "--confidence-why", "w", "--proper-fix", "yes", "--evidence-kind", "inference",
                                      "--evidence", "e"]}
        for field, cmd in tools.items():
            old = self.big(field)
            size = old.stat().st_size
            p = self.start(cmd)
            err = p.communicate()[1]
            self.assertEqual(p.returncode, 0, f"{field}: {err}")
            self.assertNotIn("not committed", err)
            self.assertEqual((old.stat().st_size, len(self.rows(self.wfile(field, NEXT)))), (size, 1), field)
        old = self.big("ratify_ledger")
        self.assertEqual(ops_ledger.add_text(old, "{}\n").stem, NEXT)
        self.assertEqual(self.rgit("config", locator.WRITER_KEY), "alpha")

    def test_a_line_in_no_commit_keeps_the_file_until_it_is_committed(self):
        old = self.big(commit=False)
        self.note()
        self.assertEqual(len(self.rows(old)), 2)
        self.assertEqual(self.bakehouse("record", "ops", "-m", "ops").returncode, 0)
        self.note()
        self.assertEqual((len(self.rows(old)), len(self.rows(self.wfile("ops_ledger", NEXT)))), (2, 1))

    def test_a_loose_line_after_committed_ones_keeps_the_file(self):
        old = self.big()
        with old.open("a") as f:
            f.write('{"kind": "note"}\n')
        self.note()
        self.assertEqual((len(self.rows(old)), self.wfile("ops_ledger", NEXT).exists()), (3, False))

    def left_behind(self, row):
        """An older session's row in the file this writer has left, and one loose row in the next file."""
        old = self.big()
        self.note()
        with old.open("a") as f:
            f.write(json.dumps(row) + "\n")
        self.rgit("remote", "add", "origin", str(self.tmp_remote()))
        self.rgit("push", "-q", "-u", "origin", "HEAD:refs/heads/bakehouse-records")
        return old

    def tmp_remote(self):
        d = Path(tempfile.mkdtemp(dir=self.records.parent)) / "remote.git"
        subprocess.run(["git", "init", "-q", "--bare", str(d)], env=self.env, check=True)
        return d

    def test_sync_counts_and_record_ops_commits_a_line_an_older_session_added_to_the_old_file(self):
        old = self.left_behind({"kind": "note", "note": "late"})
        other = self.wfile("ops_ledger", "beta")
        other.write_text('{"kind": "note"}\n')
        p = self.bakehouse("sync", "--repo", self.repo)
        self.assertIn("2 of this writer's ops lines are in no commit", p.stdout + p.stderr)
        before = self.rgit("rev-parse", "HEAD")
        p = self.bakehouse("record", "ops", "-m", "ops")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(self.rgit("rev-parse", "HEAD^"), before)
        self.assertEqual(sorted(self.names()), [f"ops/events/{n}.jsonl" for n in ("alpha", NEXT)])
        self.assertEqual(ops_ledger.committed(old), old.read_bytes())
        self.assertNotIn("in no commit", self.bakehouse("sync", "--repo", self.repo).stdout)

    def test_a_loose_sealed_line_in_the_old_file_is_refused_by_name(self):
        old = self.left_behind({"kind": "sealed", "task": "W-1", "round": "first", "path": "p", "prev": None})
        head = self.rgit("rev-parse", "HEAD")
        p = self.bakehouse("record", "ops", "-m", "ops")
        self.assertEqual(p.returncode, 1)
        self.assertIn(f"{old.resolve()} holds 1 sealed line(s) that no commit holds yet", p.stdout)
        self.assertIn(ops_ledger.REFUSALS["sealed"], p.stdout)
        self.assertEqual(self.rgit("rev-parse", "HEAD"), head)
        self.assertIn("no commit can take them yet", self.bakehouse("sync", "--repo", self.repo).stdout)

    def crosses(self, at):
        self.prediction()
        for n, f in enumerate(("moves.prediction.json", "moves.baseline.json")):
            if at == n:
                self.big()
            elif at == 1:  # the first seal's anchor commits the long line, and the second seal starts the next file
                self.big(commit=False)
                at = None
            self.assertEqual(self.seal("first", f), 0)
            if n == 0 and at is None:
                self.assertEqual(self.rows(self.wfile("ops_ledger"))[-1]["kind"], "sealed")
        if at == 2:  # committed by a seal's anchor: the long line goes before the first seal, outside the chain
            self.big(name="alpha0-0002", commit=True)
        self.change()
        self.assertCloses()
        kinds = {p.stem: [x["kind"] for x in self.rows(p)] for p in self.wfile("ops_ledger").parent.glob("*.jsonl")}
        self.assertIn("work-order-closed", kinds[max(kinds)])
        self.assertEqual(self.uncommitted("ops"), [])
        return kinds

    def test_a_work_order_closes_over_a_change_before_its_seals(self):
        self.assertEqual(self.crosses(0)[NEXT][:2], ["sealed", "sealed"])

    def test_a_work_order_closes_over_a_change_between_its_seals(self):
        self.assertEqual(self.crosses(1)[NEXT][0], "sealed")

    def test_a_failed_anchors_line_keeps_the_file_until_the_next_seal_commits_it(self):
        old = self.big(commit=False)
        self.prediction()
        self.failed_seal("W-1")
        self.note()
        self.assertEqual(self.seal("first", "moves.prediction.json"), 0)
        self.assertEqual(ops_ledger.committed(old), old.read_bytes())
        self.assertFalse(self.wfile("ops_ledger", NEXT).exists())
        self.assertEqual(len(self.trailers("Sealed-line")), 2)
        self.assertEqual(self.seal("first", "moves.baseline.json"), 0)
        self.assertEqual(len(self.rows(self.wfile("ops_ledger", NEXT))), 1)
        self.change()
        self.assertCloses()

    def test_a_close_line_another_command_committed_is_not_reported(self):
        old = self.big(commit=False)
        self.run_([self.rt / "ops-event.sh", "work-order-closed", "W-1", "closed"], env={"OPS_REPO": str(self.repo)})
        self.commit_records()
        self.note()
        self.assertTrue(self.wfile("ops_ledger", NEXT).exists())
        head = self.rgit("rev-parse", "HEAD")
        project = locator.find(self.repo, self.env)
        self.assertIsNone(gate_module().commit_close_line(project, old, "work-order-closed", "W-1"))
        self.assertEqual(self.rgit("rev-parse", "HEAD"), head)

    def test_a_work_order_closes_over_a_change_after_its_seals(self):
        self.assertIn("alpha0-0003", self.crosses(2))

    def test_an_answer_after_the_change_still_decides_over_a_backfilled_one_before_it(self):
        f = self.wfile("decisions_ledger")
        f.parent.mkdir(parents=True, exist_ok=True)
        ts = "2026-12-01T10:00:0%d+00:00"
        f.write_text(json.dumps({"kind": "ask", "id": "d1", "ts": ts % 1}) + "\n" + json.dumps(
            {"kind": "answer", "id": "d1", "ts": ts % 2, "backfilled": True, "chosen": "a"}) + "\n")
        f.with_name(f"{NEXT}.jsonl").write_text(json.dumps({"kind": "answer", "id": "d1", "ts": ts % 3, "chosen": "b"}) + "\n")
        answers = decision.decisions(locator.find(self.repo, self.env))[0]["d1"]["answers"]
        self.assertEqual(decision.latest_answer(answers)["chosen"], "b")

    def test_small_files_ask_git_nothing_more_and_a_read_leaves_no_file(self):
        """Pins what stays: the one git call is the writer id's, as before."""
        self.note()
        with mock.patch.object(locator.subprocess, "run", wraps=subprocess.run) as run:
            locator.writer_file(self.records, "ops_ledger")
        self.assertEqual([c.args[0][3] for c in run.call_args_list], ["cat-file", "config"])
        self.big()
        self.status()
        self.assertEqual(locator.writer_file(self.records, "ops_ledger").stem, NEXT)
        self.assertFalse(self.wfile("ops_ledger", NEXT).exists())

    def test_a_command_that_waited_writes_to_the_file_started_meanwhile(self):
        """The waiting process worked its path out while the old file was the latest."""
        for field, cmd, lock in (("ops_ledger", ["ops-event.sh", "note", "-", "n"], ops_ledger.locked),
                                 ("spend_ledger", self.spend("W2"), ops_ledger.folder_locked)):
            old = self.big(field, commit=False)
            with lock(old):
                p = self.start(cmd)
                time.sleep(2)
                self.assertIsNone(p.poll(), "it waits for the lock")
                self.commit_records()
                self.wfile(field, NEXT).write_text('{"kind": "note", "event": "note"}\n')
            self.assertEqual(p.wait(60), 0, p.communicate()[1])
            self.assertEqual((len(self.rows(old)), len(self.rows(self.wfile(field, NEXT)))), (1, 2), field)

    def test_commands_at_the_same_moment_lose_no_line_and_break_no_chain(self):
        ops, spend = self.big(), self.big("spend_ledger")
        self.prediction()
        procs = [self.start(c) for n in range(5) for c in (["ops-event.sh", "note", "-", f"n{n}"], self.spend(f"P{n}"))]
        procs.append(self.start(["predict-gate.sh", "seal", "W-1", "first", self.repo / self.r("moves.prediction.json")]))
        errs = [p.communicate(timeout=90)[1] for p in procs]
        self.assertEqual([p.returncode for p in procs], [0] * 11, errs)
        self.assertNotIn("not committed", "".join(errs))
        self.assertEqual((len(self.rows(ops)), len(self.rows(spend))), (1, 1))
        new = self.wfile("ops_ledger", NEXT)
        self.assertEqual((len(self.rows(new)), len(self.rows(self.wfile("spend_ledger", NEXT)))), (6, 5))
        self.assertTrue(ops_ledger.verify(new)[0], ops_ledger.verify(new)[1])
        self.assertEqual(self.uncommitted("spend"), [])


class NoSeals(crm.ModeProject):
    def test_a_work_order_with_no_seals_closes_over_a_change(self):
        """A running mode with predictions off: its door row is in the old file, its close in the next."""
        self.set_mode("fast")
        git = ["git", "-C", str(self.records)]
        subprocess.run([*git, "config", locator.WRITER_KEY, "alpha"], env=self.env, check=True)
        folder = self.records / "ops" / "events"
        folder.mkdir(parents=True, exist_ok=True)
        old = folder / "alpha.jsonl"
        old.write_text(json.dumps({"kind": "note", "note": "x" * locator.PART_LIMIT}) + "\n")
        p = subprocess.run([str(Path(ops_ledger.__file__).with_name("ops-event.sh")), "door", "W-1", "door", "-", "-",
                            "-", "-", "-", "fast", "small"], env=dict(self.env, OPS_REPO=str(self.repo)),
                           capture_output=True, text=True, check=False)
        self.assertEqual(p.returncode, 0, p.stderr)
        for a in (["add", "ops"], ["commit", "-q", "-m", "ops"]):
            subprocess.run([*git, *a], env=self.env, check=True)
        self.commit("W-1: the change", {"src/app.py": "v = 2\n"})
        self.rcommit("W-1: record", {"result.md": "built\n", "brief.md": "the brief\n"})
        rc, out = self.gate("close", "W-1")
        self.assertEqual(rc, 0, out)
        self.assertNotIn("not in a commit", out)
        kinds = [[json.loads(x)["kind"] for x in f.read_text().splitlines()] for f in (old, folder / f"{NEXT}.jsonl")]
        self.assertEqual(kinds, [["note", "door"], ["work-order-closed"]])


if __name__ == "__main__":
    unittest.main()
