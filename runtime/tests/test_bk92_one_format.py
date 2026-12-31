"""BK92: one way to read and write the records, with or without a FORMAT file."""

import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import locator  # noqa: E402
import ops_ledger  # noqa: E402
import reserve  # noqa: E402
import test_loose_seal_trailers as tlst  # noqa: E402 - modules, so their tests are not collected here again
import test_records_sync as trs  # noqa: E402
import test_sealed_close as tsc  # noqa: E402
import test_writer_files as twf  # noqa: E402

SINGLE = "ops/events.jsonl"
MINE = "ops/events/alpha.jsonl"


class Base(twf.Base):
    """test_writer_files' scratch project, not migrated: a records folder with no FORMAT file."""

    failing_signer = tlst.LooseSealTrailers.failing_signer
    trailers = tlst.LooseSealTrailers.trailers
    refusals = tlst.LooseSealTrailers.refusals
    sha_of = tlst.LooseSealTrailers.sha_of
    failed_seal = tlst.LooseSealTrailers.failed_seal

    def writer(self, name="alpha"):
        self.rgit("config", locator.WRITER_KEY, name)

    def prediction(self):
        self.commit("W-1: prediction", {self.r("moves.prediction.json"): tsc.GOOD_P,
                                        self.r("moves.baseline.json"): tsc.BASE_M})

    def change(self):
        """flow's steps after the two seals."""
        b = self.head()
        self.code("W-1: the change", {"src/app.py": "v = 2\n"})
        self.measure("first", tsc.PASS_M, b, self.head())
        self.commit("W-1: measurement")

    def names(self, rev="HEAD"):
        return self.rgit("log", "-1", "--format=", "--name-only", rev).split()


class OneReadOrder(Base):
    """Expected (1) and (2): the case table, one test per row."""

    def test_the_single_file_is_read_first_then_each_writers_file_with_no_format_file(self):
        for name in ("beta", "alpha"):
            f = self.records / "ops" / "events" / f"{name}.jsonl"
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text("{}\n")
        got = [p.relative_to(self.records).as_posix() for p in locator.ledger_files(self.records, "ops_ledger")]
        self.assertEqual(got, [SINGLE, MINE, "ops/events/beta.jsonl"])

    def test_row_1_an_unreadable_format_file_is_refused(self):
        self.writer()
        (self.records / "FORMAT").write_text("not json")
        for ask in (locator.writer_file, locator.ledger_files):
            with self.assertRaises(locator.BadFormat):
                ask(self.records, "ops_ledger")

    def test_row_2_a_valid_writer_id_writes_its_own_file(self):
        self.writer()
        self.assertEqual(self.note().returncode, 0)
        self.assertEqual([x["purpose"] for x in self.rows(self.records / MINE)], ["a note"])
        self.assertFalse((self.records / SINGLE).exists())

    def test_row_3_a_format_file_and_no_usable_writer_id_is_refused(self):
        self.migrate("--writer", "alpha")
        for bad in (None, "not an id"):
            self.rgit("config", "--unset", locator.WRITER_KEY)
            if bad:
                self.writer(bad)
            with self.assertRaises(locator.SetupNeeded):
                locator.writer_file(self.records, "ops_ledger")

    def test_row_4_no_format_file_and_no_usable_writer_id_writes_the_single_file(self):
        for bad in (None, "not an id"):
            if bad:
                self.writer(bad)
            self.assertEqual(locator.writer_file(self.records, "ops_ledger"), self.records / SINGLE)
        p = self.note()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(len(self.rows(self.records / SINGLE)), 1)


class SingleFileThenWritersFile(Base):
    """Expected (11), for seals."""

    def test_a_work_order_sealed_in_the_single_file_closes_in_a_writers_file(self):
        self.prediction()
        self.assertEqual(self.seal("first", "moves.prediction.json"), 0)
        self.assertEqual(self.seal("first", "moves.baseline.json"), 0)
        self.writer()
        self.change()
        self.assertCloses()
        kinds = [x["kind"] for x in self.rows(self.records / MINE)]
        self.assertIn("work-order-closed", kinds)
        self.assertNotIn("work-order-closed", [x["kind"] for x in self.rows(self.records / SINGLE)])

    def test_a_loose_sealed_line_in_the_single_file_is_committed_by_the_next_seal_and_the_order_closes(self):
        self.prediction()
        self.failed_seal()
        loose = self.sha_of(SINGLE, kind="sealed", fileKind="prediction")
        self.writer()
        self.assertEqual(self.seal("first", "moves.prediction.json"), 0)
        self.assertEqual(ops_ledger.loose_sealed(self.records / SINGLE), [])
        self.assertIn(loose, [sha for _, sha, _ in ops_ledger.sealed_trailers(self.records / SINGLE)])
        self.assertEqual(self.seal("first", "moves.baseline.json"), 0)
        self.change()
        self.assertCloses()

    def test_a_seal_goes_on_and_says_so_when_the_single_file_changes_a_committed_line(self):
        self.assertEqual(self.note().returncode, 0)
        self.commit_records()
        (self.records / SINGLE).write_text('{"kind": "note"}\n')
        head_has = ops_ledger.committed(self.records / SINGLE)
        self.writer()
        self.prediction()
        p = self.gate("seal", "W-1", "first", str(self.repo / self.r("moves.prediction.json")))
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn(ops_ledger.REFUSALS["changed"], p.stderr)
        self.assertEqual(ops_ledger.committed(self.records / SINGLE), head_has)


class ToolsCommit(Base):
    """Expected (3): each tool commits its own line in a folder with no FORMAT file."""

    def head_names(self, p, subject):
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn(subject, self.rgit("log", "-1", "--format=%s"))
        return self.names()

    def test_an_ask_commits_the_writers_decisions_file(self):
        self.writer()
        p = self.ask()
        self.assertEqual(self.head_names(p, "decisions: ask"), ["decisions/ledger/alpha.jsonl"])

    def test_a_spend_record_commits_the_single_spend_file_with_no_writer_id(self):
        p = self.tool("spend.sh", "record", "--repo", self.repo, "--agent", "a-1", "--label", "one run",
                      "--tokens", "1000", "--kind", "no-role", "--why", "it fits", "--predicted", "it works",
                      "--predicted-tokens", "1000", "--result", "it worked", "--outcome", "as-predicted")
        self.assertEqual(self.head_names(p, "spend: agent a-1"), ["spend/ledger.jsonl"])

    def test_a_close_commits_its_own_line_with_no_writer_id(self):
        self.flow()
        self.assertCloses()
        self.assertEqual(self.names(), [SINGLE])
        self.assertEqual(self.trailers("Closed-line"), [self.sha_of(SINGLE, kind="work-order-closed")])

    def ask(self):
        return self.tool("decision.sh", "ask", "--repo", self.repo, "--question", "Run it?", "--category", "spend",
                         "--option", "yes", "--option", "no", "--recommendation", "yes", "--confidence", "0.9",
                         "--evidence-kind", "measured", "--evidence", "WIP.md")


class RecordCommands(Base):
    """Expected (6), and (11) for ordinary lines."""

    def test_verify_chain_reports_each_ops_file_on_its_own_line(self):
        self.assertEqual(self.note().returncode, 0)
        self.writer()
        self.assertEqual(self.note().returncode, 0)
        p = self.gate("verify-chain", "--repo", str(self.repo))
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual([x.split(": ")[0] for x in p.stdout.splitlines()], [SINGLE, MINE])

    def test_status_gives_the_sync_field(self):
        self.assertEqual(self.status()["sync"], {"upstream": None, "waiting": None, "lastFailure": None})

    def register(self):
        for name in ("health.json", "records.json"):
            f = self.records / "registers" / name
            f.parent.mkdir(exist_ok=True)
            f.write_text(json.dumps({"n": name}))
        p = self.bakehouse("record", "register", "-m", "the registers")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        return self.names()

    def test_record_register_commits_records_json_that_gitignore_does_not_name(self):
        self.assertEqual(self.register(), ["registers/health.json", "registers/records.json"])

    def test_record_register_leaves_records_json_that_gitignore_names(self):
        with (self.records / ".gitignore").open("a") as f:
            f.write("registers/records.json\n")
        self.assertEqual(self.register(), ["registers/health.json"])

    def test_record_ops_commits_the_single_files_last_lines_and_setup_migrate_then_runs(self):
        self.assertEqual(self.note().returncode, 0)
        self.writer()
        self.assertEqual(self.note("mine").returncode, 0)
        p = self.bakehouse("record", "ops", "-m", "the last lines")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn(f"committed {SINGLE}", p.stdout)
        self.assertEqual(self.names("HEAD~1"), [SINGLE])
        self.assertEqual(self.names(), [MINE])
        self.commit_records("the rest")  # the single file is clean already
        self.migrate("--writer", "alpha")

    def test_record_ops_refuses_a_single_file_that_removes_a_committed_line(self):
        self.assertEqual(self.note().returncode, 0)
        self.commit_records()
        (self.records / SINGLE).unlink()
        self.writer()
        self.assertEqual(self.note("mine").returncode, 0)
        head = self.rgit("rev-parse", "HEAD")
        p = self.bakehouse("record", "ops", "-m", "rows")
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn(ops_ledger.REFUSALS["changed"], p.stdout + p.stderr)
        self.assertEqual(self.rgit("rev-parse", "HEAD"), head)

    def test_record_ops_with_no_writer_id_takes_one_lock_and_does_not_hang(self):
        self.assertEqual(self.note().returncode, 0)
        p = subprocess.run([sys.executable, twf.BAKEHOUSE, "record", "ops", "-m", "rows"], cwd=self.repo,
                           capture_output=True, text=True, env=self.env, timeout=60, check=False)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(self.names(), [SINGLE])


class Sync(trs.Base):
    """Expected (4)."""

    def published(self):
        self.origin_setup(migrate=False)
        self.other = self.repo.parent / "other"
        self.g(self.repo.parent, "clone", "-q", "-b", "bakehouse-records", str(self.origin), str(self.other))

    def test_a_branch_on_its_remote_syncs_with_no_format_file(self):
        self.published()
        self.assertEqual(self.note().returncode, 0)
        self.assertIn("level with origin/bakehouse-records", self.sync(self.repo))
        self.assertIn("registers/records.json", (self.records / ".gitignore").read_text().splitlines())
        self.assertEqual(self.tip(), self.rgit("rev-parse", "HEAD"))

    def test_with_no_branch_on_a_remote_it_does_nothing_and_commits_nothing(self):
        self.assertEqual(self.note().returncode, 0)
        self.rgit("config", locator.WRITER_KEY, "alpha")
        before = self.rgit("rev-parse", "HEAD"), self.rgit("status", "--porcelain")
        self.assertEqual(self.sync(self.repo), "")
        self.assertEqual((self.rgit("rev-parse", "HEAD"), self.rgit("status", "--porcelain")), before)

    def test_the_single_files_last_lines_are_committed_before_the_merge_of_a_moved_remote(self):
        self.published()
        self.local_commit(self.other, "TOOLS.md", "a lesson\n")
        self.g(self.other, "push", "-q")
        self.assertEqual(self.note().returncode, 0)
        self.rgit("config", locator.WRITER_KEY, "alpha")
        self.assertIn("level with origin/bakehouse-records", self.sync(self.repo))
        self.assertEqual(ops_ledger.committed(self.records / SINGLE), (self.records / SINGLE).read_bytes())
        self.assertTrue((self.records / "TOOLS.md").is_file())
        self.assertEqual(self.tip(), self.rgit("rev-parse", "HEAD"))

    def test_a_single_file_that_removes_a_committed_line_stops_the_sync_and_says_so(self):
        self.published()
        self.assertEqual(self.note().returncode, 0)
        self.sync(self.repo)
        self.commit_records()
        (self.records / SINGLE).write_text("")
        self.rgit("config", locator.WRITER_KEY, "alpha")
        head = self.rgit("rev-parse", "HEAD")
        self.assertIn(ops_ledger.REFUSALS["changed"], self.sync(self.repo, rc=1))
        self.assertEqual(self.rgit("rev-parse", "HEAD"), head)


class Reserve(trs.Base):
    """Expected (5): a records folder with no FORMAT file."""

    TRACKER = {"tracker": {"reserve": {"prefix": "W-"}}}

    def reserving(self):
        self.origin_setup(migrate=False)
        path = self.repo / ".team" / "binding.json"
        b = json.loads(path.read_text())
        b["tracker"]["reserve"] = {"prefix": "W-"}
        path.write_text(json.dumps(b))

    def test_check_7_says_nothing_until_the_folder_holds_a_floor(self):
        self.reserving()
        self.assertEqual(reserve.preflight(self.repo, self.TRACKER, "W-9999"), ([], []))
        self.local_commit(self.records, reserve.FLOOR, '{"floor": 7}\n')
        fails, _ = reserve.preflight(self.repo, self.TRACKER, "W-9999")
        self.assertEqual([x.split(":")[0] for x in fails], ["check 7"])

    def test_reserve_asks_for_a_writer_id_and_not_for_a_format(self):
        self.reserving()
        p = self.bakehouse("reserve", "--start", "--repo", self.repo)
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn("writer id", p.stderr)
        self.rgit("config", locator.WRITER_KEY, "alpha")
        for args in (("--start",), ()):
            p = self.bakehouse("reserve", *args, "--repo", self.repo)
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)


class OneReader(unittest.TestCase):
    """Expected (7) and (8): only locator reads FORMAT, and only the named callers ask it."""

    def sources(self):
        runtime = Path(__file__).resolve().parent.parent
        return {f.name: f.read_text(encoding="utf-8") for f in runtime.glob("*.py")}

    def test_only_the_named_callers_ask_whether_the_folder_has_a_format_file(self):
        src = self.sources()
        self.assertEqual({n for n, s in src.items() if "has_format(" in s},
                         {"locator.py", "bakehouse_setup.py",  # setup migrate
                          "records_sync.py",  # the sync's step order, and the step of (11)
                          "reserve.py",  # check 7
                          "bakehouse_record.py"})  # record register
        self.assertEqual([n for n, s in src.items() if "records_format" in s], [])

    def test_only_setup_migrate_itself_names_its_command(self):
        self.assertEqual({n for n, s in self.sources().items() if "locator.MIGRATE" in s}, {"bakehouse_setup.py"})


class Runner(unittest.TestCase):
    """Expected (10)."""

    def test_run_tests_names_the_temporary_folder_after_the_test_file(self):
        with tempfile.TemporaryDirectory() as t:
            top = Path(t)
            (top / "tools").mkdir()
            (top / "runtime" / "tests").mkdir(parents=True)
            runner = Path(__file__).resolve().parent.parent.parent / "tools" / "run-tests.sh"
            shutil.copy(runner, top / "tools" / "run-tests.sh")
            (top / "runtime" / "tests" / "test_probe.py").write_text(
                "import os\nimport unittest\n\n\nclass Probe(unittest.TestCase):\n    def test_path(self):\n"
                "        self.assertIn('test_probe', os.environ['TMPDIR'])\n")
            p = subprocess.run(["bash", str(top / "tools" / "run-tests.sh"), "runtime/tests/test_probe.py"], cwd=top,
                               capture_output=True, text=True, check=False)
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)


class FrozenMerge(trs.Base):
    """F1: after a sync, a folder that holds a FORMAT file holds the files it froze."""

    REL = "decisions/ledger.jsonl"
    published = Sync.published

    def setUp(self):
        super().setUp()
        self.published()
        self.local_commit(self.records, self.REL, "{}\n")
        self.sync(self.repo)
        self.g(self.other, "pull", "-q")

    def freeze(self, rec):
        frozen = {rel: locator.file_sha(rec / rel) for rel in locator.LEDGERS.values()}
        self.local_commit(rec, "FORMAT", json.dumps({"format": 2, "bakehouse": "0.8.0", "frozen": frozen}))

    def state(self):
        return (self.rgit("rev-parse", "HEAD"), self.rgit("status", "--porcelain"), self.tip(),
                (self.records / self.REL).read_bytes())

    def stopped(self):
        before = self.state()
        out = self.sync(self.repo, rc=1)
        self.assertIn(f"would change a frozen ledger, so nothing is merged or pushed", out)
        self.assertIn(self.REL, out)
        self.assertEqual(self.state(), before)

    def level(self):
        self.assertIn("level with origin/bakehouse-records", self.sync(self.repo))
        locator.has_format(self.records)  # BadFormat: a frozen file that changed
        self.assertEqual(self.tip(), self.rgit("rev-parse", "HEAD"))

    def test_a_format_file_from_the_remote_over_a_committed_line_here_and_the_way_back(self):
        self.freeze(self.other)
        self.g(self.other, "push", "-q")
        self.local_commit(self.records, self.REL, "{}\n{}\n")
        self.stopped()
        self.rgit("checkout", "origin/bakehouse-records", "--", self.REL)
        self.rgit("commit", "-q", "-m", "records", "--", self.REL)
        self.level()

    def test_a_format_file_here_and_a_new_line_on_the_remote_and_the_way_back(self):
        self.freeze(self.records)
        self.local_commit(self.other, self.REL, "{}\n{}\n")
        self.g(self.other, "push", "-q")
        self.rgit("config", "bakehouse.writer", "alpha")
        self.stopped()
        self.rgit("merge", "--no-commit", "origin/bakehouse-records")
        self.rgit("checkout", "HEAD", "--", self.REL)
        self.rgit("commit", "-q", "--no-edit")
        self.level()

    def test_a_format_file_from_the_remote_over_a_line_here_that_no_commit_holds(self):
        self.freeze(self.other)
        self.g(self.other, "push", "-q")
        (self.records / self.REL).write_text("{}\n{}\n")
        self.stopped()

    ABSENT_REL = "ratifications/ledger.jsonl"

    def printed_way_back(self, rel):
        """The sync stops naming rel; then the commands its line prints, taken out of the line, and level."""
        before = self.state()
        out = self.sync(self.repo, rc=1)
        self.assertIn(f"{rel} has lines the freeze did not see", out)
        self.assertEqual(self.state(), before)
        commands = [x for x in out.split("`")[1::2] if x.startswith("git ")]
        self.assertTrue(commands, out)
        for command in commands:
            p = self.run_(shlex.split(command))
            self.assertEqual(p.returncode, 0, command + p.stdout + p.stderr)
        self.level()
        return commands

    def test_the_printed_way_back_for_an_absent_file_that_is_committed_here(self):
        self.freeze(self.other)
        self.g(self.other, "push", "-q")
        self.local_commit(self.records, self.ABSENT_REL, "{}\n")
        self.printed_way_back(self.ABSENT_REL)

    def test_the_printed_way_back_for_an_absent_file_that_git_does_not_hold(self):
        self.freeze(self.other)
        self.g(self.other, "push", "-q")
        (self.records / self.ABSENT_REL).parent.mkdir(exist_ok=True)
        (self.records / self.ABSENT_REL).write_text("{}\n")
        self.printed_way_back(self.ABSENT_REL)

    def test_the_printed_way_back_for_an_absent_file_the_remote_added(self):
        self.freeze(self.records)
        self.local_commit(self.other, self.ABSENT_REL, "{}\n")
        self.g(self.other, "push", "-q")
        self.rgit("config", "bakehouse.writer", "alpha")
        self.printed_way_back(self.ABSENT_REL)

    def test_the_printed_way_back_for_a_line_that_no_commit_holds(self):
        self.freeze(self.other)
        self.g(self.other, "push", "-q")
        (self.records / self.REL).write_text("{}\n{}\n")
        commands = self.printed_way_back(self.REL)
        self.assertEqual(len(commands), 1, commands)

    def test_the_printed_way_back_when_this_machine_is_strictly_behind_the_remote(self):
        self.freeze(self.records)
        self.sync(self.repo)
        self.g(self.other, "pull", "-q")
        self.local_commit(self.other, self.REL, "{}\n{}\n")  # a session on an older bakehouse appends
        self.g(self.other, "push", "-q")
        self.printed_way_back(self.REL)

    def test_n3_a_stopped_sync_commits_nothing_of_a_line_no_commit_holds(self):
        self.freeze(self.other)
        self.g(self.other, "push", "-q")
        self.assertEqual(self.note().returncode, 0)
        self.rgit("config", "bakehouse.writer", "alpha")
        before = self.rgit("rev-parse", "HEAD"), self.rgit("status", "--porcelain", "--", SINGLE)
        self.assertIn("lines the freeze did not see", self.sync(self.repo, rc=1))
        self.assertEqual((self.rgit("rev-parse", "HEAD"), self.rgit("status", "--porcelain", "--", SINGLE)), before)

    def old_git(self, code, words):
        """A git on PATH whose merge-tree ends with code, saying words."""
        bin_ = self.repo.parent / "oldgit"
        bin_.mkdir(exist_ok=True)
        (bin_ / "git").write_text('#!/bin/sh\nfor a in "$@"; do [ "$a" = merge-tree ] && { echo "' + words + '" '
                                  f'>&2; exit {code}; }}; done\nexec {shutil.which("git")} "$@"\n')
        (bin_ / "git").chmod(0o755)
        if not self.env["PATH"].startswith(str(bin_)):
            self.env["PATH"] = f"{bin_}{os.pathsep}{self.env['PATH']}"

    def test_n1_an_old_git_merges_nothing_it_cannot_judge_and_says_why(self):
        # a git older than 2.38 ends the sync's call 128 (O1), and close's longer call 129
        old = ((128, "fatal: unknown rev --write-tree"), (129, "usage: git merge-tree"))
        self.old_git(*old[0])
        self.local_commit(self.other, "TOOLS.md", "a lesson\n")
        self.g(self.other, "push", "-q")
        self.level()  # neither side holds a FORMAT file
        self.g(self.other, "pull", "-q")
        self.freeze(self.other)
        self.g(self.other, "push", "-q")
        before = self.state()
        for code, words in (*old, (128, "fatal: unknown rev nosuch")):
            with self.subTest(words=words):
                self.old_git(code, words)
                out = self.sync(self.repo, rc=1)
                self.assertIn("nothing is merged or pushed", out)
                if (code, words) in old:
                    self.assertIn("(bakehouse asks for git 2.42 or later)", out)
                else:
                    self.assertIn(f"git merge-tree failed ({words})", out)
                    self.assertNotIn("2.42", out)
                self.assertEqual(self.state(), before)

    def test_a_machine_that_is_only_behind_is_brought_level(self):
        self.local_commit(self.other, self.REL, "{}\n{}\n")
        self.freeze(self.other)
        self.g(self.other, "push", "-q")
        self.level()


class RecordsSyncRound1(trs.Base):
    """F2, F3 and F8."""

    published = Sync.published

    def test_f2_a_branch_gone_from_the_remote_is_not_made_again(self):
        self.published()
        self.assertEqual(self.note().returncode, 0)
        self.g(self.origin, "update-ref", "-d", "refs/heads/bakehouse-records")
        before = self.rgit("rev-parse", "HEAD")
        self.assertEqual(self.sync(self.repo).count("level with"), 0)
        self.assertEqual(self.g(self.origin, "for-each-ref", "refs/heads/bakehouse-records"), "")
        self.assertEqual(self.rgit("rev-parse", "HEAD"), before)

    def test_n2_bakehouse_sync_says_a_gone_branch_and_the_other_tools_say_nothing(self):
        self.published()
        self.g(self.origin, "update-ref", "-d", "refs/heads/bakehouse-records")
        out = self.sync(self.repo)
        self.assertEqual(len(out.splitlines()), 1, out)
        self.assertIn("not on origin now, so nothing was pushed", out)
        self.assertIn(f"git -C {self.records} push -u origin bakehouse-records", out)
        p = self.tool("decision.sh", "ask", "--repo", self.repo, "--question", "Run it?", "--category", "spend",
                      "--option", "yes", "--option", "no", "--recommendation", "yes", "--confidence", "0.9",
                      "--evidence-kind", "measured", "--evidence", "WIP.md")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertNotIn("bakehouse sync", p.stderr)

    def test_n4_a_folder_with_a_format_file_still_makes_its_branch_on_the_remote(self):
        self.published()
        FrozenMerge.freeze(self, self.records)
        self.g(self.origin, "update-ref", "-d", "refs/heads/bakehouse-records")
        self.assertIn("level with", self.sync(self.repo))
        self.assertEqual(self.tip(), self.rgit("rev-parse", "HEAD"))

    def test_f3_record_ops_with_only_the_single_files_lines_says_so_and_syncs(self):
        self.published()
        self.assertEqual(self.note().returncode, 0)
        self.rgit("config", "bakehouse.writer", "alpha")
        p = self.bakehouse("record", "ops", "-m", "rows", cwd=self.repo)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn(f"committed {SINGLE}", p.stdout)
        self.assertNotIn("nothing to commit", p.stdout)
        self.assertEqual(self.tip(), self.rgit("rev-parse", "HEAD"))

    def test_f8_the_syncs_own_commit_is_never_signed(self):
        self.published()
        self.assertEqual(self.note().returncode, 0)
        self.rgit("config", "bakehouse.writer", "alpha")
        self.rgit("config", "commit.gpgsign", "true")
        self.rgit("config", "gpg.program", "false")
        self.assertIn("level with", self.sync(self.repo))
        self.assertEqual(ops_ledger.committed(self.records / SINGLE), (self.records / SINGLE).read_bytes())


class SealCode(Base):
    """F9."""

    def test_f9_seal_code_commits_the_single_files_last_lines(self):
        self.writer()
        self.prediction()
        for name in ("moves.prediction.json", "moves.baseline.json"):
            self.assertEqual(self.seal("first", name), 0)
        with (self.records / SINGLE).open("a") as f:  # a session on an older bakehouse appends
            f.write('{"kind": "note"}\n')
        self.code("W-1: the change", {"src/app.py": "v = 2\n"})
        self.assertEqual(ops_ledger.committed(self.records / SINGLE), (self.records / SINGLE).read_bytes())


if __name__ == "__main__":
    unittest.main()
