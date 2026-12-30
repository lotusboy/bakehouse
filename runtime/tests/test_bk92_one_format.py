"""BK92: one way to read and write the records, with or without a FORMAT file."""

import json
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import locator  # noqa: E402
import ops_ledger  # noqa: E402
import test_loose_seal_trailers as tlst  # noqa: E402 - modules, so their tests are not collected here again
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


if __name__ == "__main__":
    unittest.main()
