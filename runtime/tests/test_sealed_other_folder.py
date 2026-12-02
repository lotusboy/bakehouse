"""0.18.12: close reads the record at HEAD in every folder that holds a seal of the work order, not only in the
folder it finds by reviewName. A seal made in another folder (before 0.18.11's dispatch check) leaves through
predict-gate.sh retire into that folder's history/, and its retired copy there is seen; a live seal there refuses
and names the retire. Records mode and tree mode. Standard library only.
python3 -m unittest test_sealed_other_folder.py
"""

import json
import re
import sys
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))
import test_close_faults as cf  # noqa: E402
import test_run_folders as rf  # noqa: E402
import test_sealed_close as sc  # noqa: E402

OTHER = "runs/2026-11-28-W-1-wo2"
CODE = {"src/app.py": "v = 2\n"}
NAMES = ("moves.prediction.json", "moves.baseline.json")


def decision(led: Path, did: str):
    led.parent.mkdir(parents=True, exist_ok=True)
    with led.open("a") as fh:
        fh.write(json.dumps({"kind": "ask", "id": did, "ts": "2026-11-01T00:00:00+00:00", "stream": "repo",
                             "category": "process", "question": "q", "options": ["keep", "retire"],
                             "recommendation": "retire", "confidence": 0.9, "blind": False, "autonomous": False,
                             "task": "W-1", "approves": "retire"}) + "\n")
        fh.write(json.dumps({"kind": "answer", "id": did, "ts": "2026-11-01T01:00:00+00:00", "choice": "retire",
                             "agreed": True}) + "\n")


class RecordsMode(cf.Merge):
    """The record in the records worktree; the work order's folder is runs/<date>-W-1-step1-review."""

    def other(self, name=""):
        return self.records / OTHER / name

    def rfiles(self, msg, folder, files, rm=()):
        self._commit(self.records, msg, {f"{folder}/{n}": d for n, d in files.items()},
                     rm=[f"{folder}/{n}" for n in rm])

    def sealed_elsewhere(self):
        """A prediction and a baseline sealed in round first in a folder close does not find by reviewName."""
        self.rfiles("W-1: prediction in wo2", OTHER, {NAMES[0]: rf.GOOD_P, NAMES[1]: rf.BASE_M})
        for n in NAMES:
            rc, out = self.gate("seal", "W-1", "first", str(self.other(n)))
            self.assertEqual(rc, 0, out)
        self._commit(self.records, "W-1: wo2 seals", {})

    def retire_elsewhere(self, copy=None):
        self.rfiles("W-1: wo2 to history/", OTHER,
                    {f"history/{n}": copy or self.other(n).read_text() for n in NAMES}, rm=NAMES)
        decision(self.records / "decisions" / "ledger.jsonl", "d20261202-aaaaa1")
        self._commit(self.records, "decision", {})
        for n in NAMES:
            rc, out = self.gate("retire", "W-1", "first", str(self.other(f"history/{n}")),
                                "--decision", "d20261202-aaaaa1")
            self.assertEqual(rc, 0, out)
        self._commit(self.records, "W-1: retires", {})

    def fresh_round(self):
        """The round again in the reviewName folder: sealed prediction, code through seal-code, sealed measurement."""
        self.git(self.repo, "checkout", "-q", "-b", "job")
        self.write(self.rec(), {NAMES[0]: rf.GOOD_P, NAMES[1]: rf.BASE_M})
        self.commit_named("W-1: prediction", NAMES)
        for n in NAMES:
            rc, out = self.seal("first", n)
            self.assertEqual(rc, 0, out)
        base = self.git(self.repo, "rev-parse", "HEAD")
        rc, out = self.seal_code("W-1: the change", CODE)
        self.assertEqual(rc, 0, out)
        head = self.git(self.repo, "rev-parse", "HEAD")
        self.write(self.rec(), {"moves.measured.json": rf.PASS_M,
                                "measure-report.json": {"base": {"sha": base}, "head": {"sha": head}}})
        rc, out = self.seal("first", "moves.measured.json")
        self.assertEqual(rc, 0, out)
        self.commit_named("W-1: measurement", ("moves.measured.json", "measure-report.json"))

    def test_seals_retired_from_another_folder_then_a_fresh_round_close_with_no_override_and_merged_passes(self):
        self.sealed_elsewhere()
        self.retire_elsewhere()
        self.fresh_round()
        rc, out = self.gate("close", "W-1")
        self.assertEqual(rc, 0, out)
        self.assertNotIn("OVERRIDDEN", out)
        self.git(self.repo, "checkout", "-q", "main")
        self.git(self.repo, "merge", "-q", "--no-ff", "job", "-m", "Merge job")
        rc, out = self.merged()
        self.assertEqual(rc, 0, out)

    def test_a_live_seal_in_another_folder_refuses_and_names_the_retire(self):
        self.sealed_elsewhere()
        self.fresh_round()
        rc, out = self.gate("close", "W-1")
        self.assertEqual(rc, 1, out)
        for n in NAMES:
            self.assertIn(f"{OTHER}/{n} is sealed in {OTHER}, which is not this work order's record folder", out)
        self.assertIn("predict-gate.sh retire", out)
        self.assertNotIn("is sealed and is not at HEAD", out)

    def test_a_retired_copy_in_another_folder_with_other_bytes_still_refuses(self):
        self.sealed_elsewhere()
        self.retire_elsewhere()
        self.rfiles("W-1: a retired copy edited", OTHER, {f"history/{NAMES[1]}": {"out:v": 9, "out:w": 5}})
        self.fresh_round()
        rc, out = self.gate("close", "W-1")
        self.assertEqual(rc, 1, out)
        self.assertIn(f"{OTHER}/history/{NAMES[1]}, the retired copy, is not at HEAD with its sealed bytes", out)
        self.assertNotIn(f"{OTHER}/history/{NAMES[0]}, the retired copy", out)


class TreeMode(sc.Sealed):
    """The record in the code tree; the work order's folder is runs/2026-11-10-W-1-step1-review."""

    def other(self, name):
        return f"{OTHER}/{name}"

    def sealed_elsewhere(self):
        self.commit("W-1: prediction in wo2", {self.other(NAMES[0]): sc.GOOD_P, self.other(NAMES[1]): sc.BASE_M})
        for n in NAMES:
            self.assertEqual(self.gate("seal", "W-1", "first", str(self.repo / self.other(n))).returncode, 0)

    def test_seals_retired_from_another_folder_then_a_fresh_round_close(self):
        self.sealed_elsewhere()
        self.commit("W-1: wo2 to history/", mv=[(self.other(n), self.other(f"history/{n}")) for n in NAMES])
        self.decide("d20261202-aaaaa1", approves="retire", choice="retire", options=("keep", "retire"))
        for n in NAMES:
            p = self.gate("retire", "W-1", "first", str(self.repo / self.other(f"history/{n}")),
                          "--decision", "d20261202-aaaaa1")
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.flow()
        self.assertCloses()

    def test_a_live_seal_in_another_folder_refuses_and_names_the_retire(self):
        self.sealed_elsewhere()
        self.flow()
        rc, out = self.close()
        self.assertEqual(rc, 1, out)
        self.assertTrue(re.search(rf"{re.escape(OTHER)}/moves\.prediction\.json is sealed in {re.escape(OTHER)}, "
                                  r"which is not this work order's record folder", out), out)
        self.assertNotIn("is sealed and is not at HEAD", out)


def load_tests(loader, tests, pattern):
    """Only this file's own tests: TreeMode borrows the sealed-close harness, not its tests."""
    suite = unittest.TestSuite()
    for cls in (RecordsMode, TreeMode):
        for name in sorted(n for n in vars(cls) if n.startswith("test_")):
            suite.addTest(cls(name))
    return suite


if __name__ == "__main__":
    unittest.main()
