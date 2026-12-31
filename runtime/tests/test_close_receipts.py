"""Close receipts: `predict-gate.sh close` writes, on its work-order-closed event, what records-check and
health-signal later need from the record, so a record is used at close and never after. With "runs": "local"
the run folders sit in the checkout, never committed, and may be deleted once closed. Standard library only;
every test builds scratch repositories in a temporary folder.
python3 -m unittest runtime/tests/test_close_receipts.py
"""

import contextlib
import hashlib
import importlib.util
import io
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import MappingProxyType, SimpleNamespace
from unittest import mock

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))
import test_run_folders as rf  # noqa: E402

RUNTIME = rf.RUNTIME
REC = "2026-11-10-W-1-step1-review"
REC2 = "2026-11-09-W-1-step1-review"  # W-1's record for a later round, its first folder deleted
SHARED = "2026-11-10-W-1-W-2-review"
LOCAL = {"owned": True, "runs": "local", "reviews": "runs/", "reviewName": "{date}-{id}-step{n}-review",
         "tracker": {"file": "T.md", "id": "^W-[0-9]+$"},
         "signal": {"script": "health-signal", "ref": "HEAD", "codeRoots": ["src/"], "part": "^src/([^/]+)/"}}
FINDINGS = "# Review\n\nP1: src/app/main.py:2 drops the old value.\n\nP2: nothing in runner.py.\n"
MUTATIONS = [{"id": "M1", "mutation": "v = 1", "site": "src/app/main.py:1", "gate": "tests/test_main.py",
              "verdict": "killed"},
             {"id": "M2", "mutation": "drop line", "site": "src/app/main.py:2", "gate": "tests/test_main.py",
              "verdict": "survived", "disposition": "accepted: reach 0, the line is a comment"}]

DRIVER = "".join(f"def step_{i}(rows, limit):\n    total = sum(r * {i} for r in rows if r < limit)\n"
                 "    return total\n\n" for i in range(12))
SERIOUS = "# Review fix 2\n\n## F1 (P1): drops the old value\nSite: src/app/main.py:2\nOrigin: this\n"


# predict-gate close with one reader made to fail: "part" makes driver-signal's receipt_part raise ValueError,
# "load" makes loading records-check raise ImportError (BK47 expected 4: a reader's error never crashes close)
FAILING_READER = """
import importlib.util, sys
from pathlib import Path
spec = importlib.util.spec_from_file_location("predict_gate", Path(sys.argv[1]) / "predict-gate.py")
pg = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pg)
real, how = pg.reader_module, sys.argv[2]
def reader_module(name):
    if how == "load" and name == "records-check.py":
        raise ImportError("records-check.py cannot be loaded (test)")
    mod = real(name)
    if how == "part" and name == "driver-signal.py":
        def receipt_part(*a, **k):
            raise ValueError("a reader's part failed (test)")
        mod.receipt_part = receipt_part
    return mod
pg.reader_module = reader_module
sys.exit(pg.main(sys.argv[3:]))
"""


# predict-gate close, or records-check --backfill-receipts, with a receipt padded past 131,072 bytes and, as on
# Linux (MAX_ARG_STRLEN), any environment string longer than that refused with E2BIG (BK50)
LARGE_RECEIPT = """
import errno, importlib.util, os, subprocess, sys
from pathlib import Path
MAX = 131_072
real_run = subprocess.run
def run(*a, **k):
    if any(len(v.encode()) > MAX for v in (k.get("env") or os.environ).values()):
        raise OSError(errno.E2BIG, os.strerror(errno.E2BIG))
    return real_run(*a, **k)
subprocess.run = run
def load(name, file):
    spec = importlib.util.spec_from_file_location(name, Path(sys.argv[1]) / file)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod
tool = sys.argv[2]
mod = load("tool", "predict-gate.py" if tool == "close" else "records-check.py")
pg = mod if tool == "close" else mod.pg
real_receipt = pg.close_receipt
def close_receipt(*a, **k):
    r = real_receipt(*a, **k)
    return r if r is None else dict(r, findings={**r["findings"], "padding": [["p" * (MAX + 1)]]})
pg.close_receipt = close_receipt
sys.exit(mod.main(sys.argv[3:]))
"""


def close_with_failing_reader(t, how):
    return t.run_tool(["python3", "-c", FAILING_READER, str(RUNTIME), how, "close", "W-1"])


def edit_receipt(t, **fields):
    """Rewrite the latest work-order-closed event's receipt fields in the ledger (a test's stand-in for a close that
    found them)."""
    evs = [json.loads(x) for x in t.ledger.read_text().splitlines()]
    evs[max(n for n, e in enumerate(evs) if e["kind"] == "work-order-closed")]["receipt"].update(fields)
    t.ledger.write_text("".join(json.dumps(e) + "\n" for e in evs))


class Local(rf.Project):
    binding = LOCAL

    def setUp(self):
        super().setUp()
        self.commit("layout", {".gitignore": "runs/\n", "src/app/main.py": "v = 1\n",
                                    "tests/test_main.py": "def test_v():\n    pass\n"})

    def rec(self, name=""):
        return self.repo / "runs" / REC / name

    def local_flow(self):
        """A sealed round with its record and a review, all on disk and never committed."""
        self.write(self.rec(), {"moves.prediction.json": rf.GOOD_P, "moves.baseline.json": rf.BASE_M})
        for n in ("moves.prediction.json", "moves.baseline.json"):
            rc, out = self.gate("seal", "W-1", "first", str(self.rec(n)))
            self.assertEqual(rc, 0, out)
        base = self.git(self.repo, "rev-parse", "HEAD")
        rc, out = self.seal_code("W-1: the change", {"src/app/main.py": "v = 2\n"})
        self.assertEqual(rc, 0, out)
        head = self.git(self.repo, "rev-parse", "HEAD")
        self.write(self.rec(), {"moves.measured.json": rf.PASS_M, "result.md": "Result: 1 move, as predicted.\n",
                                "measure-report.json": {"base": {"sha": base}, "head": {"sha": head}},
                                "review/findings.md": FINDINGS, "review/mutations.json": MUTATIONS})
        rc, out = self.gate("seal", "W-1", "first", str(self.rec("moves.measured.json")))
        self.assertEqual(rc, 0, out)

    def records_check(self):
        rc, out = self.run_tool(["python3", str(RUNTIME / "records-check.py"), "--repo", str(self.repo),
                                 "--as-of", "2026-11-10", "--since", "2026-11-01", "--register",
                                 str(self.t / "records.json")])
        self.assertEqual(rc, 0, out)
        reg = json.loads((self.t / "records.json").read_text())
        reg["computed"].pop("ledger")
        return reg

    def health(self):
        rc, out = self.run_tool(["python3", str(RUNTIME / "health-signal.py"), "--repo", str(self.repo),
                                 "--as-of", "2026-11-10", "--register", str(self.t / "health.json")])
        self.assertEqual(rc, 0, out)
        reg = json.loads((self.t / "health.json").read_text())
        return reg["parts"]["app"]["reviewFindings"], reg["computed"]["reviewFolders"]

    def closed(self):
        return [e for e in self.events() if e["kind"] == "work-order-closed"]

    def test_close_then_delete_the_folder_and_both_checks_pass_and_count(self):
        self.local_flow()
        before = self.records_check()  # open: read from the folder on disk
        self.assertEqual(before["workOrders"]["W-1"]["close"], "not-closed")
        rc, out = self.gate("close", "W-1")
        self.assertEqual(rc, 0, out)
        r = self.closed()[-1]["receipt"]
        self.assertEqual(r["folders"], [REC])
        self.assertEqual(r["steps"], [REC])
        self.assertEqual(r["jobs"], ["change", "reviewer"])
        self.assertEqual(r["flags"], [])
        self.assertEqual(r["kill"], {f"{REC}/review/mutations.json": {"tests/test_main.py": [1, 1]}})
        self.assertEqual(r["findings"], {REC: [["src/app/main.py"]]})
        self.assertNotIn("drops the old value", json.dumps(r))  # citations, never the text
        at_close = self.records_check()
        self.assertEqual(at_close["workOrders"]["W-1"]["close"], "closed")
        self.assertEqual(self.health(), (1, 1))
        self.assertIsNone(r["baselines"])
        rc, out = self.run_tool(["python3", str(RUNTIME / "records-check.py"), "--repo", str(self.repo),
                                 "--as-of", "2026-11-10", "--since", "2026-11-01", "--deletable"])
        self.assertEqual(rc, 0, out)
        self.assertIn(f"W-1\truns/{REC}", out)  # listed, not deleted
        self.assertTrue(self.rec().is_dir())
        shutil.rmtree(self.repo / "runs")
        self.assertEqual(self.git(self.repo, "status", "--porcelain"), "")  # nothing to commit: it was ignored
        after = self.records_check()
        self.assertEqual(after["workOrders"], at_close["workOrders"])
        self.assertEqual(after["flags"], at_close["flags"])
        self.assertEqual(after["mutations"], at_close["mutations"])
        self.assertEqual(after["mutations"]["gates"]["tests/test_main.py"],
                         {"killed": 1, "survived": 1, "records": 1, "workOrders": ["W-1"]})
        self.assertEqual(self.health(), (1, 1))

    def deletable(self):
        rc, out = self.run_tool(["python3", str(RUNTIME / "records-check.py"), "--repo", str(self.repo),
                                 "--as-of", "2026-11-10", "--since", "2026-11-01", "--deletable"])
        self.assertEqual(rc, 0, out)
        return [x for x in out.splitlines() if "\t" in x]

    def test_deletable_leaves_a_folder_an_open_work_order_also_names(self):
        self.commit("W-2: open work", {"src/app/other.py": "w = 1\n"})
        self.local_flow()
        self.write(self.repo / "runs" / "2026-11-10-W-1-W-2-review", {"review/findings.md": "# r\n\nP2: none\n"})
        rc, out = self.gate("close", "W-1")
        self.assertEqual(rc, 0, out)
        self.assertIn("2026-11-10-W-1-W-2-review", self.closed()[-1]["receipt"]["folders"])
        self.assertEqual(self.records_check()["workOrders"]["W-2"]["close"], "not-closed")
        self.assertEqual(self.deletable(), [f"W-1\truns/{REC}"])

    def test_deletable_lists_nothing_of_a_close_judged_stale(self):
        self.local_flow()
        rc, out = self.gate("close", "W-1")
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.deletable(), [f"W-1\truns/{REC}"])
        self.commit("W-1: late code", {"src/app/main.py": "v = 9\n"})
        self.assertEqual(self.records_check()["workOrders"]["W-1"]["close"], "stale")
        self.assertEqual(self.deletable(), [])

    def test_a_local_test_added_row_is_not_judged_for_order_and_says_so(self):
        self.local_flow()
        rows = [dict(MUTATIONS[1], disposition="test-added tests/test_main.py")]
        self.write(self.rec(), {"review/mutations.json": rows})
        reg = self.records_check()
        self.assertEqual([f["rule"] for f in reg["flags"]], ["close"])  # open: no reviewer flag for the row
        (warning,) = reg["computed"]["warnings"]
        self.assertIn("1 test-added row(s) in local run folders are not judged for order", warning)
        self.assertIn(f"{REC}/review/mutations.json: tests/test_main.py", warning)

    # F3: ground (the door) and driver-signal read a closed work order's run folders from its close receipt, so a
    # local folder deleted after its close changes neither the door's route nor driver-signal's counts
    def door(self):
        rc, out = self.bakehouse("door", "--json", "--as-of", "2026-11-11T00:00:00", "src/app/main.py")
        self.assertEqual(rc, 0, out)
        return json.loads(out)

    def drivers(self):
        rc, out = self.run_tool(["python3", str(RUNTIME / "driver-signal.py"), "--repo", str(self.repo), "--as-of",
                                 "2026-11-10", "--register", str(self.t / "drivers.json"), "--window-days", "30"])
        self.assertEqual(rc, 0, out)
        reg = json.loads((self.t / "drivers.json").read_text())
        return reg["computed"], reg["families"]

    def test_deleting_a_closed_folder_changes_neither_the_door_nor_driver_signal(self):
        self.local_flow()
        self.write(self.rec(), {"review/findings-fix2.md": SERIOUS, "drivers/measure.py": DRIVER})
        self.write(self.repo / "runs" / "2026-11-09-W-3-scratch", {"drivers/measure_fix1.py": DRIVER})  # open
        rc, out = self.gate("close", "W-1")
        self.assertEqual(rc, 0, out)
        r = self.closed()[-1]["receipt"]
        self.assertEqual(r["ground"], {REC: {"files": [["review", "findings-fix2.md"], ["review", "findings.md"]],
                                             "serious": [["F1", "P1", "src/app/main.py:2", "this"]]}})
        self.assertEqual([f["path"] for f in r["drivers"][REC]["files"]], [f"{REC}/drivers/measure.py"])
        door, (computed, families) = self.door(), self.drivers()
        self.assertEqual(door["route"], "look-around")
        self.assertEqual([(x["rule"], x["workOrders"]) for x in door["reasons"]], [("look-fix-round", ["W-1"])])
        self.assertEqual(door["ground"]["paths"][0]["findings"], {"count": 1, "earlier": 0, "foundBy": ["W-1"]})
        self.assertEqual((computed["runFolders"], computed["driverFiles"]), (2, 2))
        self.assertEqual(families["name:measure"]["runs"], ["2026-11-09-W-3-scratch", REC])
        shutil.rmtree(self.rec())
        self.assertEqual(self.door(), door)
        self.assertEqual(self.drivers(), (computed, families))
        shutil.rmtree(self.repo / "runs")  # every run folder gone: the open one's drivers leave, the closed one's stay
        computed, families = self.drivers()
        self.assertEqual((computed["runFolders"], computed["driverFiles"]), (1, 1))

    # BK51: a receipt with a malformed inner part is refused by records-check's shape check, so every reader reads
    # the folder as for a close with no receipt: a refusal or a fallback read, never a traceback
    def malformed(self, **part):
        """W-1 closed with serious findings and a driver; each reader's answer; then the receipt's part made wrong."""
        self.local_flow()
        self.write(self.rec(), {"review/findings-fix2.md": SERIOUS, "drivers/measure.py": DRIVER})
        rc, out = self.gate("close", "W-1")
        self.assertEqual(rc, 0, out)
        before = self.door(), self.drivers(), self.health()
        edit_receipt(self, **part)
        return before

    def test_records_check_refuses_a_receipt_with_a_malformed_part(self):
        bad_file = {"path": "x", "name": "x", "lines": 1, "refused": 0}
        self.malformed()
        ledger = self.ledger.read_text()
        for part in ({"ground": {REC: {}}}, {"ground": {REC: {"files": [["review"]], "serious": []}}},
                     {"ground": {REC: {"files": [], "serious": [["a", "b", "c"]]}}},  # review F6: 4 strings each
                     {"drivers": {REC: {"files": [bad_file], "skipped": {}}}},
                     {"drivers": {REC: {"files": [dict(bad_file, tokens="not base64!")], "skipped": {}}}},
                     {"drivers": {REC: {"files": [], "skipped": {"unreadable": "x"}}}},
                     {"findings": {REC: "src/app/main.py"}}, {"findings": {REC: [[1]]}},
                     {"flags": [{}]}, {"flags": [{"rule": "r", "folders": "x"}]},  # KeyError, then a str read as a list
                     {"flags": [{"rule": "r"}]},  # the blind review's F1: no kind, NEXT[None] raised
                     {"flags": [dict(rule="r", folders=None, what=None, kind="nope", owner=None)]},
                     {"flags": [dict(rule="r", folders=None, what=None, kind=["close"], owner=None)]},
                     {"flags": [dict(rule="r", folders=None, what=None, kind="close", owner=5)]},
                     {"kill": {"x": 5}}, {"kill": {"x": {"unit": [1]}}}):  # AttributeError, then an unpack error
            with self.subTest(part=part):
                self.ledger.write_text(ledger)
                edit_receipt(self, **part)
                state, why = self.close_of()
                self.assertEqual(state, "not-its-record")
                self.assertIn(f"has the wrong type of: {next(iter(part))}", why)

    def test_the_door_reads_the_folder_when_the_ground_part_is_malformed(self):
        (door, _, _) = self.malformed(ground={REC: {}})
        after = self.door()  # bakehouse_ground run_folders: KeyError 'files' before BK51
        self.assertEqual(after["ground"]["paths"][0]["findings"], door["ground"]["paths"][0]["findings"])

    def test_driver_signal_reads_the_folder_when_the_drivers_part_is_malformed(self):
        (_, (computed, families), _) = self.malformed(
            drivers={REC: {"files": [{"path": "x", "name": "x", "lines": 1, "refused": 0}], "skipped": {}}})
        got, fams = self.drivers()  # no "tokens": KeyError before BK51
        self.assertEqual((got["runFolders"], got["driverFiles"]), (computed["runFolders"], computed["driverFiles"]))
        self.assertEqual(fams, families)

    def test_health_signal_reads_the_folder_when_the_findings_part_is_malformed(self):
        (_, _, health) = self.malformed(findings={REC: [[1, 2]]})
        self.assertEqual(self.health(), health)  # tokens that are not text: TypeError before BK51

    def second_round(self):
        """A later sealed round of W-1, in its own record folder REC2, with a review."""
        d = self.repo / "runs" / REC2
        self.write(d, {"moves.prediction.second.json": rf.GOOD_P, "moves.baseline.second.json": rf.BASE_M})
        for n in ("moves.prediction.second.json", "moves.baseline.second.json"):
            rc, out = self.gate("seal", "W-1", "second", str(d / n))
            self.assertEqual(rc, 0, out)
        base = self.git(self.repo, "rev-parse", "HEAD")
        rc, out = self.seal_code("W-1: more", {"src/app/main.py": "v = 3\n"}, rnd="second")
        self.assertEqual(rc, 0, out)
        head = self.git(self.repo, "rev-parse", "HEAD")
        self.write(d, {"moves.measured.second.json": rf.PASS_M, "result.md": "Result: 1 move, as predicted.\n",
                       "measure-second-report.json": {"base": {"sha": base}, "head": {"sha": head}},
                       "review/findings.md": "# r\n\nP3: none.\n", "review/mutations.json": MUTATIONS[:1]})
        rc, out = self.gate("seal", "W-1", "second", str(d / "moves.measured.second.json"))
        self.assertEqual(rc, 0, out)

    # N-F1: W-1 closes, --deletable lists its folder and it is deleted, W-1 gets more code and closes again: the
    # second receipt keeps what the first holds of the deleted folder, so no reader loses it
    def test_a_second_close_keeps_what_the_first_receipt_holds_of_a_deleted_folder(self):
        self.local_flow()
        self.rec("result.md").write_text("")  # rule (b): a flag the first close finds
        self.write(self.rec(), {"review/findings-fix2.md": SERIOUS, "drivers/measure.py": DRIVER})
        rc, out = self.gate("close", "W-1")
        self.assertEqual(rc, 0, out)
        first = self.closed()[-1]["receipt"]
        self.assertEqual(self.deletable(), [f"W-1\truns/{REC}"])
        shutil.rmtree(self.rec())
        self.second_round()
        rc, out = self.gate("close", "W-1")  # the deleted folder's seals refuse it; the owner overrides
        self.assertEqual(rc, 1, out)
        covers = ",".join(re.findall(r"^  - (R-[0-9a-f]{6}): ", out, re.M))
        rc, out = self.gate("close", "W-1",
                            env=dict(self.env, PREDICT_GATE_CLOSE_OVERRIDE=f"owner yes | covers: {covers}"))
        self.assertEqual(rc, 0, out)
        r = self.closed()[-1]["receipt"]
        self.assertEqual((r["folders"], r["steps"]), ([REC2, REC], [REC2, REC]))
        self.assertEqual(r["kill"], {**first["kill"], f"{REC2}/review/mutations.json": {"tests/test_main.py": [1, 0]}})
        for k in ("findings", "ground", "drivers"):
            self.assertEqual(r[k][REC], first[k][REC], k)
        self.assertIn("change.result", [f["rule"] for f in first["flags"]])
        self.assertEqual(r["flags"], first["flags"])  # every flag is the deleted folder's; the new one raises none
        reg = self.records_check()
        self.assertEqual(reg["workOrders"]["W-1"]["folders"], [REC2, REC])
        self.assertEqual(reg["mutations"]["gates"]["tests/test_main.py"],
                         {"killed": 2, "survived": 1, "records": 2, "workOrders": ["W-1"]})
        self.assertIn(("W-1", "change.result"), [(f["workOrder"], f["rule"]) for f in reg["flags"]])
        self.assertEqual(self.health(), (2, 2))
        self.assertEqual(self.door()["ground"]["paths"][0]["findings"], {"count": 1, "earlier": 0, "foundBy": ["W-1"]})
        computed, families = self.drivers()
        self.assertEqual((computed["runFolders"], computed["driverFiles"]), (1, 1))

    # N-F2: a folder W-1's receipt lists and the still-open W-2 also names is read from the disk, so W-2's later
    # findings and drivers in it reach the door, health-signal and driver-signal; once both are closed it is read from
    # the latest close's receipt
    def test_a_shared_folder_is_read_from_disk_until_every_work_order_in_it_is_closed(self):
        self.commit("W-2: open work", {"src/app/other.py": "w = 1\n"})
        self.local_flow()
        shared = self.repo / "runs" / SHARED
        self.write(shared, {"review/findings.md": "# r\n\nP3: none\n", "drivers/measure.py": DRIVER})
        rc, out = self.gate("close", "W-1")
        self.assertEqual(rc, 0, out)
        w1 = self.closed()[-1]["receipt"]
        self.assertEqual(w1["ground"][SHARED]["serious"], [])
        self.assertEqual(len(w1["drivers"][SHARED]["files"]), 1)
        self.write(shared, {"review/findings-fix1.md": SERIOUS, "drivers/measure_fix1.py": DRIVER})  # W-2's, after
        door = self.door()["ground"]["paths"][0].get("findings")
        self.assertEqual(door, {"count": 1, "earlier": 0, "foundBy": ["W-1"]})
        self.assertEqual(self.drivers()[0]["driverFiles"], 2)
        self.assertEqual(self.health(), (2, 2))
        # W-2 closes with the folder as it is now: of the two receipts that list it, the latest close's is read
        w2 = dict(w1, folders=[SHARED], steps=[], flags=[], kill={}, findings={SHARED: [["src/app/main.py"]]},
                  ground={SHARED: {"files": [["review", "findings-fix1.md"], ["review", "findings.md"]],
                                   "serious": [["F1", "P1", "src/app/main.py:2", "this"]]}}, drivers={})
        env = dict(self.env, OPS_REPO=str(self.repo), OPS_RECEIPT=json.dumps(w2))
        p = subprocess.run([str(RUNTIME / "ops-event.sh"), "work-order-closed", "W-2",
                            "work order closed behind the predicted-moves gate", "-", "-", "0", "-", "-", "done", "x"],
                           capture_output=True, text=True, env=env, cwd=self.repo)
        self.assertEqual(p.returncode, 0, p.stderr)
        shutil.rmtree(shared)
        self.assertEqual(self.door()["ground"]["paths"][0].get("findings"), door)
        self.assertEqual(self.health(), (2, 2))

    def test_a_flag_found_at_close_is_kept_after_the_folder_is_gone(self):
        self.local_flow()
        (self.rec("result.md")).write_text("")  # rule (b): an empty result
        rc, out = self.gate("close", "W-1")
        self.assertEqual(rc, 0, out)
        self.assertEqual([f["rule"] for f in self.closed()[-1]["receipt"]["flags"]], ["change.result"])
        shutil.rmtree(self.repo / "runs")
        reg = self.records_check()
        self.assertEqual([(f["workOrder"], f["rule"], f["state"]) for f in reg["flags"]],
                         [("W-1", "change.result", "open")])

    def test_code_after_the_close_is_still_stale_from_the_receipt(self):
        self.local_flow()
        rc, out = self.gate("close", "W-1")
        self.assertEqual(rc, 0, out)
        shutil.rmtree(self.repo / "runs")
        self.commit("W-1: late code", {"src/app/main.py": "v = 9\n"})
        reg = self.records_check()
        self.assertEqual(reg["workOrders"]["W-1"]["close"], "stale")

    def test_the_receipts_sealed_baseline_refusal_is_judged(self):
        self.local_flow()
        rc, out = self.gate("close", "W-1")
        self.assertEqual(rc, 0, out)
        edit_receipt(self, baselines="runs/x/moves.baseline.json changed after its measurement was sealed")
        w = self.records_check()["workOrders"]["W-1"]
        self.assertEqual(w["close"], "hash-mismatch")

    def test_a_local_receipt_close_with_a_hashed_file_gone_is_not_a_hash_mismatch(self):  # ruling B
        self.local_flow()
        rc, out = self.gate("close", "W-1")
        self.assertEqual(rc, 0, out)
        self.assertIn(f"runs/{REC}/moves.measured.json", self.closed()[-1]["note"])
        self.rec("moves.measured.json").unlink()  # local mode: a closed folder may lose its files
        self.assertEqual(self.records_check()["workOrders"]["W-1"]["close"], "closed")

    def test_a_local_close_that_cannot_make_its_receipt_is_refused(self):
        self.bind({**LOCAL, "signal": {**LOCAL["signal"], "reviewFinding": "("}})
        self.local_flow()
        rc, out = self.gate("close", "W-1")
        self.assertEqual(rc, 1, out)
        self.assertIn("no close receipt could be made", out)
        self.assertIn("in local mode the record is read only at close, so a close needs its receipt", out)
        self.assertEqual(self.closed(), [])

    def test_a_local_close_whose_reader_raises_is_refused_not_crashed(self):
        self.local_flow()
        rc, out = close_with_failing_reader(self, "part")
        self.assertEqual(rc, 1, out)
        self.assertNotIn("Traceback", out)
        self.assertIn("no close receipt could be made (a reader's part failed (test))", out)
        self.assertIn("in local mode the record is read only at close, so a close needs its receipt", out)
        self.assertEqual(self.closed(), [])

    def test_an_unsealed_local_record_is_refused(self):
        self.write(self.rec(), {"moves.prediction.json": rf.GOOD_P, "moves.baseline.json": rf.BASE_M})
        self.commit("W-1: the change", {"src/app/main.py": "v = 2\n"})
        self.write(self.rec(), {"moves.measured.json": rf.PASS_M})
        rc, out = self.gate("close", "W-1")
        self.assertEqual(rc, 1, out)
        self.assertIn('the run folders are local ("runs": "local")', out)

    def test_a_sealed_file_changed_before_close_is_refused_from_disk(self):
        self.local_flow()
        self.rec("moves.prediction.json").write_text(json.dumps({"moves": [{"what": "out:v", "from": 1, "to": 3}]}))
        rc, out = self.gate("close", "W-1")
        self.assertEqual(rc, 1, out)
        self.assertIn("a sealed file changes only through predict-gate.sh revise", out)

    def ops_event(self, kind, receipt, purpose="closed by hand"):
        env = dict(self.env, OPS_REPO=str(self.repo), OPS_RECEIPT=receipt)
        return subprocess.run([str(RUNTIME / "ops-event.sh"), kind, "W-1", purpose, "-", "-", "0", "-", "-", "done",
                               "by hand"], capture_output=True, text=True, env=env, cwd=self.repo)

    def test_a_receipt_close_did_not_write_is_not_its_record(self):
        self.local_flow()
        rc, out = self.gate("close", "W-1")
        self.assertEqual(rc, 0, out)
        real = self.closed()[-1]["receipt"]
        cases = [("{}", "closed by hand"),  # a hand-made close: not close's purpose
                 (json.dumps(real), "closed by hand"),  # close's own receipt, copied onto a hand-made event
                 ("{}", "work order closed behind the predicted-moves gate"),  # close's purpose, no keys
                 (json.dumps({**real, "kill": []}), "work order closed behind the predicted-moves gate"),
                 (json.dumps({**real, "folders": [1]}), "work order closed behind the predicted-moves gate")]
        for receipt, purpose in cases:
            with self.subTest(receipt=receipt[:40], purpose=purpose):
                p = self.ops_event("work-order-closed", receipt, purpose)
                self.assertEqual(p.returncode, 0, p.stderr)
                w = self.records_check()["workOrders"]["W-1"]
                self.assertEqual(w["close"], "not-its-record")
                self.assertEqual(w["folders"], [REC])  # judged from the folder, not from the receipt
        # BK49 catches this case: close's whole receipt under close's purpose, with no sha256 in its note
        self.ops_event("work-order-closed", json.dumps(real), "work order closed behind the predicted-moves gate")
        self.assertEqual(self.records_check()["workOrders"]["W-1"]["close"], "hash-mismatch")

    # BK49: in local mode a close with a receipt is judged by every check its files still allow
    def hand_close(self, note, receipt=None):
        """A hand-written work-order-closed event with close's purpose and a well-shaped receipt."""
        p = subprocess.run([str(RUNTIME / "ops-event.sh"), "work-order-closed", "W-1",
                            "work order closed behind the predicted-moves gate", "-", "-", "0", "-", "-", "done", note],
                           capture_output=True, text=True, cwd=self.repo,
                           env=dict(self.env, OPS_REPO=str(self.repo), OPS_RECEIPT=json.dumps(receipt or MINIMAL)))
        self.assertEqual(p.returncode, 0, p.stderr)

    def close_of(self):
        """W-1's close state and the close flag's what, from records-check."""
        reg = self.records_check()
        what = [w for f in reg["flags"] if f["workOrder"] == "W-1" and f["rule"] == "close" for w in f["what"]]
        return reg["workOrders"]["W-1"]["close"], " ".join(what)

    def sha(self, name):
        return f"runs/{REC}/{name} sha256:{hashlib.sha256(self.rec(name).read_bytes()).hexdigest()}"

    def refused_record(self, measured=rf.PASS_M):
        """W-1's record, never sealed, so close refuses it."""
        self.write(self.rec(), {"moves.prediction.json": rf.GOOD_P, "moves.baseline.json": rf.BASE_M})
        self.commit("W-1: the change", {"src/app/main.py": "v = 2\n"})
        self.write(self.rec(), {"moves.measured.json": measured})
        rc, out = self.gate("close", "W-1")
        self.assertEqual(rc, 1, out)

    def test_a_hand_written_receipt_close_with_no_sha256_is_a_hash_mismatch(self):  # the blind review's probe (F1)
        self.refused_record()
        self.assertEqual(self.records_check()["workOrders"]["W-1"]["close"], "not-closed")
        self.hand_close("closed by hand")
        self.assertEqual(self.close_of(), ("hash-mismatch", "the latest work-order-closed event carries no sha256"))

    def test_a_receipt_close_hashing_a_file_outside_its_folders_is_not_its_record(self):
        self.refused_record()
        self.write(self.repo / "runs" / "elsewhere", {"x.json": {}})
        digest = hashlib.sha256((self.repo / "runs" / "elsewhere" / "x.json").read_bytes()).hexdigest()
        self.hand_close(f"runs/elsewhere/x.json sha256:{digest}")
        state, why = self.close_of()
        self.assertEqual(state, "not-its-record")
        self.assertIn("outside this work order's record folders: runs/elsewhere/x.json", why)

    def test_a_carried_file_that_still_exists_is_rehashed(self):
        self.local_flow()
        rc, out = self.gate("close", "W-1")
        self.assertEqual(rc, 0, out)
        self.rec("moves.measured.json").write_text(json.dumps(rf.FAIL_M))  # changed after close
        state, why = self.close_of()
        self.assertEqual(state, "hash-mismatch")
        self.assertIn(f"does not match runs/{REC}/moves.measured.json", why)

    def test_a_carried_pair_that_still_exists_goes_through_the_gates_check(self):
        self.refused_record(measured=rf.FAIL_M)
        self.hand_close("; ".join(self.sha(n) for n in ("moves.prediction.json", "moves.baseline.json",
                                                         "moves.measured.json")))
        state, why = self.close_of()
        self.assertEqual(state, "not-its-record")
        self.assertIn("predict-gate's own check refuses a pair", why)

    # BK49 fix round 1 (review F1): the files close hashes in a folder still on disk must be carried, whatever the
    # receipt lists; the reviewer's probes p3 and p1 read closed before it
    def one_true_sha256(self, receipt=None):
        self.refused_record(measured=rf.FAIL_M)
        self.hand_close(self.sha("moves.baseline.json"), receipt)
        state, why = self.close_of()
        self.assertEqual(state, "hash-mismatch")
        self.assertIn(f"does not carry the sha256 of runs/{REC}/moves.measured.json", why)

    def test_a_receipt_close_carrying_one_true_sha256_of_a_present_folder_is_a_hash_mismatch(self):
        self.one_true_sha256()

    def test_a_receipt_that_lists_the_present_folder_does_not_hide_it(self):  # the architect's point
        self.one_true_sha256(dict(MINIMAL, folders=[REC], steps=[REC]))

    def test_a_receipt_close_carrying_an_invented_pair_in_a_present_folder_is_a_hash_mismatch(self):
        self.refused_record(measured=rf.FAIL_M)
        self.hand_close(f"runs/{REC}/invented.json sha256:" + "0" * 64)
        self.assertEqual(self.close_of()[0], "hash-mismatch")

    def test_a_receipt_step_that_does_not_fit_the_step_form_is_not_its_step(self):  # review F2, probe p2
        self.refused_record(measured=rf.FAIL_M)
        self.hand_close("runs/made-up-step/x.json sha256:" + "0" * 64, dict(MINIMAL, steps=["made-up-step"]))
        state, why = self.close_of()
        self.assertEqual(state, "not-its-record")
        self.assertIn("outside this work order's record folders: runs/made-up-step/x.json", why)

    def test_a_carried_file_that_is_gone_is_skipped(self):
        self.refused_record(measured=rf.FAIL_M)
        self.hand_close("; ".join(self.sha(n) for n in ("moves.prediction.json", "moves.baseline.json",
                                                         "moves.measured.json")))
        self.rec("moves.measured.json").unlink()  # the failing pair can no longer be checked: skipped, not refused
        self.assertEqual(self.records_check()["workOrders"]["W-1"]["close"], "closed")

    def large(self, *argv):
        return self.run_tool(["python3", "-c", LARGE_RECEIPT, str(RUNTIME), *argv])

    def left_receipt_files(self):
        return sorted(Path(self.env.get("TMPDIR") or tempfile.gettempdir()).glob("ops-receipt-*"))

    def test_a_receipt_past_the_environment_string_cap_is_recorded(self):  # BK50
        self.local_flow()
        before = self.left_receipt_files()
        rc, out = self.large("close", "close", "W-1")
        self.assertEqual(rc, 0, out)
        self.assertNotIn("Argument list too long", out)
        r = self.closed()[-1]["receipt"]
        self.assertGreater(len(json.dumps(r).encode()), 131_072)
        self.assertEqual(r["findings"]["padding"], [["p" * 131_073]])
        self.assertEqual(r["folders"], [REC])
        self.assertEqual(self.left_receipt_files(), before)  # the temporary file is removed after the write

    def test_a_backfilled_receipt_past_the_environment_string_cap_is_recorded(self):  # BK50
        self.local_flow()
        _, ts = self.close_before_receipts()
        before = self.left_receipt_files()
        rc, out = self.large("backfill", "--repo", str(self.repo), "--as-of", "2026-11-10", "--since",
                             "2026-11-01", "--backfill-receipts", "--write")
        self.assertEqual(rc, 0, out)
        ev = [e for e in self.events() if e["kind"] == "close-receipt"][-1]
        self.assertEqual(ev["close"], ts)
        self.assertEqual(ev["receipt"]["findings"]["padding"], [["p" * 131_073]])
        self.assertEqual(self.left_receipt_files(), before)

    def test_a_receipt_by_file_goes_only_on_a_work_order_closed_event(self):  # BK50: as by OPS_RECEIPT
        f = self.t / "receipt.json"
        f.write_text("{}")
        before = self.ledger.read_text() if self.ledger.exists() else ""
        p = subprocess.run([str(RUNTIME / "ops-event.sh"), "note", "W-1", "x", "-", "-", "0", "-", "-", "done", "x"],
                           capture_output=True, text=True, cwd=self.repo,
                           env=dict(self.env, OPS_REPO=str(self.repo), OPS_RECEIPT_FILE=str(f)))
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("a receipt is written only on a work-order-closed or close-receipt event, not on note", p.stderr)
        self.assertEqual(self.ledger.read_text() if self.ledger.exists() else "", before)

    def test_a_receipt_utf8_cannot_hold_is_refused_with_its_cause(self):  # BK50 fix round 1 (review F4)
        before = self.left_receipt_files()
        code = ("import importlib.util, sys\nfrom pathlib import Path\n"
                "spec = importlib.util.spec_from_file_location('pg', Path(sys.argv[1]) / 'predict-gate.py')\n"
                "pg = importlib.util.module_from_spec(spec); spec.loader.exec_module(pg)\n"
                "print(pg.ops_event(Path(sys.argv[2]), 'work-order-closed', 'W-1', 'x', 0, 'n',\n"
                "                   receipt={'ground': {'f': 'site \\udce9'}}))\n")
        p = subprocess.run(["python3", "-c", code, str(RUNTIME), str(self.repo)], capture_output=True, text=True,
                           env=self.env)
        self.assertEqual(p.returncode, 0, p.stderr)  # a UnicodeEncodeError traceback before the fix
        self.assertIn("cannot write the close receipt:", p.stdout)
        self.assertEqual(self.left_receipt_files(), before)  # the temporary file is still removed

    def test_a_receipt_file_that_cannot_be_written_says_so(self):  # the blind review's N1
        code = ("import importlib.util, sys, tempfile\nfrom pathlib import Path\n"
                "spec = importlib.util.spec_from_file_location('pg', Path(sys.argv[1]) / 'predict-gate.py')\n"
                "pg = importlib.util.module_from_spec(spec); spec.loader.exec_module(pg)\n"
                "def full(*a, **k): raise OSError(28, 'No space left on device')\n"
                "tempfile.mkstemp = full\n"
                "print(pg.ops_event(Path(sys.argv[2]), 'work-order-closed', 'W-1', 'x', 0, 'n', receipt={}))\n")
        p = subprocess.run(["python3", "-c", code, str(RUNTIME), str(self.repo)], capture_output=True, text=True,
                           env=self.env)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("cannot write the close receipt: No space left on device", p.stdout)

    def test_a_receipt_goes_only_on_a_work_order_closed_event(self):
        before = self.ledger.read_text() if self.ledger.exists() else ""
        p = self.ops_event("note", "{}")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("a receipt is written only on a work-order-closed or close-receipt event, not on note", p.stderr)
        self.assertEqual(self.ledger.read_text() if self.ledger.exists() else "", before)

    def test_a_close_receipt_event_needs_its_receipt_and_its_close(self):
        before = self.ledger.read_text() if self.ledger.exists() else ""
        for kind, env, said in [
                ("close-receipt", {"OPS_RECEIPT": "{}"}, "a close-receipt event needs OPS_RECEIPT and OPS_RECEIPT_CLOSE"),
                ("close-receipt", {"OPS_RECEIPT_CLOSE": "t"}, "a close-receipt event needs OPS_RECEIPT and "),
                ("note", {"OPS_RECEIPT_CLOSE": "t"}, "OPS_RECEIPT_CLOSE is written only on a close-receipt event")]:
            with self.subTest(kind=kind, env=env):
                p = subprocess.run([str(RUNTIME / "ops-event.sh"), kind, "W-1", "x", "-", "-", "0", "-", "-", "done",
                                    "x"], capture_output=True, text=True, check=False,
                                   env=dict(self.env, OPS_REPO=str(self.repo), **env), cwd=self.repo)
                self.assertNotEqual(p.returncode, 0)
                self.assertIn(said, p.stderr)
        self.assertEqual(self.ledger.read_text() if self.ledger.exists() else "", before)

    # receipt backfill: a close made before receipts gets, from records-check --backfill-receipts, the receipt close
    # would write, on a close-receipt event of its own; then its folder may be deleted and no reader changes
    def close_before_receipts(self, ts=None):
        """W-1 closed as before receipts: close's own event with its receipt taken off (and its time, when given)."""
        rc, out = self.gate("close", "W-1")
        self.assertEqual(rc, 0, out)
        evs = self.events()
        i = max(n for n, e in enumerate(evs) if e["kind"] == "work-order-closed")
        real = evs[i].pop("receipt")
        if ts:
            evs[i]["ts"] = ts
        self.ledger.write_text("".join(json.dumps(e) + "\n" for e in evs))
        return real, evs[i]["ts"]

    def backfill(self, *more):
        return self.run_tool(["python3", str(RUNTIME / "records-check.py"), "--repo", str(self.repo), "--as-of",
                              "2026-11-10", "--since", "2026-11-01", "--backfill-receipts", *more])

    def readers(self):
        reg = self.records_check()
        return reg["workOrders"], reg["flags"], reg["mutations"], self.health(), self.door(), self.drivers()

    def test_backfill_then_delete_and_every_reader_answers_as_before(self):
        self.local_flow()
        self.write(self.rec(), {"review/findings-fix2.md": SERIOUS, "drivers/measure.py": DRIVER})
        real, ts = self.close_before_receipts()
        before = self.readers()
        self.assertEqual(before[0]["W-1"]["close"], "closed")
        ledger = self.ledger.read_text()
        rc, out = self.backfill()
        self.assertEqual(rc, 0, out)
        self.assertIn(f"W-1\twrite\tclose {ts}\t1 folder(s)\t", out)
        self.assertIn("with a receipt: 0; to write: 1", out)
        self.assertIn("Dry run: nothing written.", out)
        self.assertEqual(self.ledger.read_text(), ledger)
        rc, out = self.backfill("--write")
        self.assertEqual(rc, 0, out)
        self.assertIn("Written: 1 close-receipt event(s).", out)
        ev = self.events()[-1]
        self.assertEqual((ev["kind"], ev["task"], ev["close"]), ("close-receipt", "W-1", ts))
        self.assertEqual(ev["receipt"], real)  # what close itself wrote
        self.assertEqual(self.closed()[-1].get("receipt"), None)  # the close is not edited
        ledger = self.ledger.read_text()
        rc, out = self.backfill("--write")  # a second run finds it
        self.assertEqual(rc, 0, out)
        self.assertIn("with a receipt: 1; to write: 0", out)
        self.assertEqual(self.ledger.read_text(), ledger)
        self.assertEqual(self.readers(), before)
        self.assertEqual(self.deletable(), [f"W-1\truns/{REC}"])
        shutil.rmtree(self.rec())
        self.assertEqual(self.readers(), before)

    def test_backfill_takes_only_closes_from_the_windows_start(self):
        self.local_flow()
        for ts, n in (("2026-10-31T23:59:00+00:00", 0), ("2026-11-01T00:00:00+00:00", 1)):
            with self.subTest(ts=ts):
                self.close_before_receipts(ts)
                rc, out = self.run_tool(["git", "-C", str(self.ledger.parent.parent), "commit", "-q", "-m",
                                         "W-1: a close from before receipts", "--", "ops/events.jsonl"])
                self.assertEqual(rc, 0, out)
                rc, out = self.backfill("--write")
                self.assertEqual(rc, 0, out)
                self.assertIn(f"Closes at or after 2026-11-01: {n}; with a receipt: 0; to write: {n}", out)
        self.assertEqual([e["kind"] for e in self.events()].count("close-receipt"), 1)

    def test_backfill_leaves_a_close_with_its_own_receipt(self):
        self.local_flow()
        rc, out = self.gate("close", "W-1")
        self.assertEqual(rc, 0, out)
        ledger = self.ledger.read_text()
        rc, out = self.backfill("--write")
        self.assertEqual(rc, 0, out)
        self.assertIn("with a receipt: 1; to write: 0; not written: 0", out)
        self.assertEqual(self.ledger.read_text(), ledger)

    def test_backfill_writes_none_for_a_close_rule_a_refuses_today(self):
        self.local_flow()
        self.close_before_receipts()
        self.rec("moves.measured.json").write_text(json.dumps({"out:v": 9}))  # the record no longer matches its close
        self.assertEqual(self.records_check()["workOrders"]["W-1"]["close"], "hash-mismatch")
        ledger = self.ledger.read_text()
        rc, out = self.backfill("--write")
        self.assertEqual(rc, 0, out)
        self.assertIn("W-1\tskip\trule (a) judges its close hash-mismatch today", out)
        self.assertEqual(self.ledger.read_text(), ledger)
        self.assertEqual(self.records_check()["workOrders"]["W-1"]["close"], "hash-mismatch")

    def edit_close(self, **fields):
        """Rewrite the latest work-order-closed event's fields in the ledger."""
        evs = self.events()
        evs[max(n for n, e in enumerate(evs) if e["kind"] == "work-order-closed")].update(fields)
        self.ledger.write_text("".join(json.dumps(e) + "\n" for e in evs))

    def test_backfill_writes_none_for_a_close_not_made_by_close(self):
        # a hand-written close: receipt_of would refuse a receipt after it, so a
        # second run would write another (review F1)
        self.local_flow()
        self.close_before_receipts()
        self.edit_close(purpose="closed by hand")
        self.assertEqual(self.records_check()["workOrders"]["W-1"]["close"], "closed")
        ledger = self.ledger.read_text()
        for _ in range(2):
            rc, out = self.backfill("--write")
            self.assertEqual(rc, 0, out)
            self.assertIn("W-1\tskip\tits close is not close's own event", out)
            self.assertIn("with a receipt: 0; to write: 0; not written: 1", out)
            self.assertEqual(self.ledger.read_text(), ledger)

    def test_backfill_writes_none_for_a_close_rule_a_judges_not_its_record(self):
        # review F2: a receipt hides what rule (a) finds (in local mode nothing is hashed again; ruling B)
        self.local_flow()
        self.close_before_receipts()
        note = self.closed()[-1]["note"]
        self.edit_close(note=note.replace(f"runs/{REC}/", "runs/elsewhere/"))
        self.assertEqual(self.records_check()["workOrders"]["W-1"]["close"], "not-its-record")
        ledger = self.ledger.read_text()
        rc, out = self.backfill("--write")
        self.assertEqual(rc, 0, out)
        self.assertIn("W-1\tskip\trule (a) judges its close not-its-record today", out)
        self.assertEqual(self.ledger.read_text(), ledger)
        self.assertEqual(self.records_check()["workOrders"]["W-1"]["close"], "not-its-record")

    def test_backfill_writes_only_the_projects_own_ledger(self):
        rc, out = self.backfill("--write", "--ledger", str(self.ledger))
        self.assertEqual(rc, 2, out)
        self.assertIn("--write writes the project's own ops ledger", out)

    def test_bakehouse_record_has_nothing_to_commit(self):
        self.write(self.rec(), {"notes.md": "x"})
        rc, out = self.bakehouse("record", "commit", str(self.rec()), "-m", "W-1: notes")
        self.assertEqual(rc, 2, out)
        self.assertIn("never committed", out)


BACKFILL_FAIL = """
import importlib.util, sys
from pathlib import Path
spec = importlib.util.spec_from_file_location("records_check", Path(sys.argv[1]) / "records-check.py")
rc = importlib.util.module_from_spec(spec); spec.loader.exec_module(rc)
real = rc.pg.reader_module
def reader_module(name):
    mod = real(name)
    if name == "driver-signal.py":
        def receipt_part(*a, **k):
            raise ValueError("a reader's part failed (test)")
        mod.receipt_part = receipt_part
    return mod
rc.pg.reader_module = reader_module
sys.exit(rc.main(sys.argv[2:]))
"""

BACKFILL_LOAD_FAIL = """
import importlib.util, sys
from pathlib import Path
spec = importlib.util.spec_from_file_location("records_check", Path(sys.argv[1]) / "records-check.py")
rc = importlib.util.module_from_spec(spec); spec.loader.exec_module(rc)
def records_check_module():
    raise SyntaxError("records-check.py cannot load (test)")
rc.pg.records_check_module = records_check_module
sys.exit(rc.main(sys.argv[2:]))
"""


class BackfillReaderError(Local):
    def test_a_backfill_whose_reader_raises_skips_with_the_reason(self):  # BK47 F2
        self.local_flow()
        self.close_before_receipts()
        ledger = self.ledger.read_text()
        for more in ((), ("--write",)):
            with self.subTest(more=more):
                rc, out = self.run_tool(["python3", "-c", BACKFILL_FAIL, str(RUNTIME), "--repo", str(self.repo),
                                         "--as-of", "2026-11-10", "--since", "2026-11-01", "--backfill-receipts",
                                         *more])
                self.assertEqual(rc, 0, out)
                self.assertNotIn("Traceback", out)
                self.assertIn("W-1\tskip\tno receipt could be made (a reader's part failed (test))", out)
                self.assertEqual(self.ledger.read_text(), ledger)

    def test_a_backfill_that_cannot_load_records_check_skips_with_the_reason(self):  # BK47 fix2: review N1
        self.local_flow()
        self.close_before_receipts()
        ledger = self.ledger.read_text()
        for more in ((), ("--write",)):
            with self.subTest(more=more):
                rc, out = self.run_tool(["python3", "-c", BACKFILL_LOAD_FAIL, str(RUNTIME), "--repo",
                                         str(self.repo), "--as-of", "2026-11-10", "--since", "2026-11-01",
                                         "--backfill-receipts", *more])
                self.assertEqual(rc, 0, out)
                self.assertNotIn("Traceback", out)
                self.assertIn("W-1\tskip\tno receipt could be made (records-check.py cannot be loaded: "
                              "records-check.py cannot load (test))", out)
                self.assertEqual(self.ledger.read_text(), ledger)


MINIMAL = {"folders": [], "steps": [], "jobs": [], "flags": [], "measuredAt": None, "baselines": None,
           "kill": {}, "findings": {}, "ground": {}, "drivers": {}}


class HandClose:
    """BK47 fix1: outside local mode records-check reads no receipt, so a close reads what it would with none."""

    def event(self, kind, purpose, note, **env):
        p = subprocess.run([str(RUNTIME / "ops-event.sh"), kind, "W-1", purpose, "-", "-", "0", "-", "-", "done",
                            note], capture_output=True, text=True, env=dict(self.env, OPS_REPO=str(self.repo), **env),
                           cwd=self.repo)
        self.assertEqual(p.returncode, 0, p.stderr)

    def check(self):
        rc, out = self.run_tool(["python3", str(RUNTIME / "records-check.py"), "--repo", str(self.repo),
                                 "--as-of", "2026-11-10", "--since", "2026-11-01", "--no-write"])
        self.assertEqual(rc, 0, out)
        return out

    def test_a_hand_close_with_a_minimal_receipt_and_no_sha256_is_a_hash_mismatch(self):
        for record in (False, True):  # no record folder (D3); a record the gate never closed (D4)
            with self.subTest(record=record):
                self.commit("W-1: the change", {"src/app.py": "v = 2\n"})
                if record:
                    self.record()
                self.event("work-order-closed", "work order closed behind the predicted-moves gate",
                           "closed by hand, no sha256", OPS_RECEIPT=json.dumps(MINIMAL))
                self.assertIn("| W-1 | 1 | hash-mismatch |", self.check())

    def test_a_hand_close_whose_receipt_close_did_not_write_is_not_its_record(self):  # BK47 fix2: review N2
        self.commit("W-1: the change", {"src/app.py": "v = 2\n"})
        self.event("work-order-closed", "work order closed behind the predicted-moves gate",
                   "closed by hand, no sha256", OPS_RECEIPT=json.dumps({"folders": []}))
        self.assertIn("| W-1 | 1 | not-its-record |", self.check())

    def test_an_override_with_no_sha256_and_a_backfilled_receipt_reads_as_an_override(self):
        self.commit("W-1: the change", {"src/app.py": "v = 2\n"})
        self.event("gate-refused", "work order close overridden", "refused")
        self.event("work-order-closed", "work order closed behind the predicted-moves gate", "OVERRIDDEN by the owner")
        ts = [e for e in self.events() if e["kind"] == "work-order-closed"][-1]["ts"]
        self.event("close-receipt", "close receipt for a close made before receipts", "backfill",
                   OPS_RECEIPT=json.dumps(MINIMAL), OPS_RECEIPT_CLOSE=ts)
        self.assertIn("| W-1 | 1 | overridden |", self.check())


class HandCloseTree(HandClose, rf.Project):
    binding = {"owned": True, "runs": "tree", "reviews": "runs/", "reviewName": "{date}-{id}-step{n}-review",
               "tracker": {"file": "T.md", "id": "^W-[0-9]+$"}, "signal": {"codeRoots": ["src/"]}}

    def record(self):
        self.commit("W-1: prediction", {f"runs/{REC}/moves.prediction.json": json.dumps(rf.GOOD_P)})


class HandCloseRecords(HandClose, rf.Project):
    def record(self):
        self.rcommit("W-1: prediction", {"moves.prediction.json": rf.GOOD_P})


def records_check_module():
    spec = importlib.util.spec_from_file_location("records_check_receipt_of", RUNTIME / "records-check.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class ReceiptOf(unittest.TestCase):
    """receipt_of: a close made before receipts has the receipt of the latest close-receipt event after it that names
    it; anything else is judged from its folders, as before."""
    rc = records_check_module()
    R = MappingProxyType({k: (None if t == (str, type(None)) else t()) for k, t in rc.RECEIPT_KEYS.items()})
    CLOSE = MappingProxyType({"kind": "work-order-closed", "ts": "2026-11-10T09:00:00+00:00",
                              "purpose": rc.CLOSE_PURPOSE})

    def later(self, **kw):
        return {"kind": "close-receipt", "purpose": self.rc.BACKFILL_PURPOSE, "close": self.CLOSE["ts"],
                "receipt": dict(self.R, folders=["f"]), **kw}

    def test_the_backfilled_receipt_is_read_for_the_close_it_names(self):
        self.assertEqual(self.rc.receipt_of([self.CLOSE, {"kind": "note"}, self.later()])["folders"], ["f"])

    def test_the_latest_of_two_is_read(self):
        second = self.later(receipt=dict(self.R, folders=["g"]))
        self.assertEqual(self.rc.receipt_of([self.CLOSE, self.later(), second])["folders"], ["g"])

    def test_a_later_refused_event_does_not_hide_an_earlier_good_one(self):
        # review F3: the latest close-receipt event backfill_problem passes, not only the last one
        bad = self.later(purpose="by hand", receipt=dict(self.R, folders=["bad"]))
        self.assertEqual(self.rc.receipt_of([self.CLOSE, self.later(), bad])["folders"], ["f"])
        stale = self.later(close=None)
        self.assertEqual(self.rc.receipt_of([self.CLOSE, self.later(), stale])["folders"], ["f"])

    def test_anything_else_is_no_receipt(self):
        cases = {"before its close": [self.later(), self.CLOSE],
                 "another close's time": [self.CLOSE, self.later(close="2026-11-09T09:00:00+00:00")],
                 "no close time": [self.CLOSE, self.later(close=None)],
                 "another purpose": [self.CLOSE, self.later(purpose="by hand")],
                 "a close of another purpose": [dict(self.CLOSE, purpose="by hand"), self.later()],
                 "a receipt missing a key": [self.CLOSE, self.later(receipt={"folders": []})],
                 "a later close": [self.CLOSE, self.later(), dict(self.CLOSE, ts="2026-11-11T09:00:00+00:00")],
                 "another kind": [self.CLOSE, dict(self.later(), kind="note")]}
        for why, events in cases.items():
            with self.subTest(why):
                self.assertIsNone(self.rc.receipt_of(events))

    def test_a_close_with_its_own_receipt_is_read_from_it(self):
        own = dict(self.CLOSE, receipt=dict(self.R, folders=["own"]))
        self.assertEqual(self.rc.receipt_of([own, self.later()])["folders"], ["own"])
        self.assertIsNone(self.rc.receipt_of([dict(own, purpose="by hand"), self.later()]))


class BackfillAnchor(unittest.TestCase):
    """review F4: in records format 2, a --write that fails part-way commits the lines it did
    write before it returns 1, as a full run commits them. predict-gate's writers are stood in
    for; ops_ledger.anchor itself is tested with the records repo (test_records_self_commit)."""

    SUBJECT = "close-receipt event(s) (records-check --backfill-receipts)"

    def run_backfill(self, fail_at):
        rc = records_check_module()
        wrote, anchored, synced = [], [], []

        def ops_event(repo, kind, wo, *a, **k):
            wrote.append(wo)
            return "disk full" if len(wrote) == fail_at else None

        pg = SimpleNamespace(
            ledger_lines=lambda ledger: ledger, runs_where=lambda *a: ("rec", "runs/", None),
            records_check_module=lambda: SimpleNamespace(BadInput=ValueError),
            sealed_scan=lambda ledger: None, sealed_state=lambda *a: (None, None),
            close_receipt=lambda *a: {"folders": ["f"]}, ops_event=ops_event,
            write_ledger=lambda project: Path("ops/events/me.jsonl"),
            ledger_module=lambda: SimpleNamespace(
                locked=lambda out: contextlib.nullcontext(),
                anchor=lambda out, ref, subject, trailer: anchored.append(subject)),
            sync_records=lambda project: synced.append(project))
        locator = SimpleNamespace(records_format=lambda records: 2, FORMAT=2)
        ledger = [json.dumps({"kind": "work-order-closed", "task": f"W-{n}",
                              "purpose": rc.CLOSE_PURPOSE, "ts": f"2026-11-0{n}T09:00:00+00:00"})
                  for n in (2, 3, 4)]
        reg = {"computed": {"since": "2026-11-01"}, "workOrders": {}}
        with mock.patch.object(rc, "pg", pg), mock.patch.object(rc, "locator", locator), \
                contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()) as err:
            code = rc.backfill(reg, {}, Path("."), SimpleNamespace(records="r"), ledger, True)
        return code, wrote, anchored, len(synced), err.getvalue()

    def test_a_run_failing_part_way_commits_what_it_wrote(self):
        code, wrote, anchored, synced, err = self.run_backfill(fail_at=3)
        self.assertEqual((code, wrote, synced), (1, ["W-2", "W-3", "W-4"], 1))
        self.assertEqual(anchored, [f"ops ledger: 2 {self.SUBJECT}"])
        self.assertIn("the close-receipt event of W-4 could not be written (disk full); 2 written",
                      err)

    def test_a_run_failing_at_its_first_commits_nothing(self):
        self.assertEqual(self.run_backfill(fail_at=1)[:4], (1, ["W-2"], [], 0))

    def test_a_full_run_commits_all(self):
        code, wrote, anchored, synced, _ = self.run_backfill(fail_at=0)
        self.assertEqual((code, len(wrote), synced), (0, 3, 1))
        self.assertEqual(anchored, [f"ops ledger: 3 {self.SUBJECT}"])


class Tree(rf.Project):
    """Tree mode keeps working; a close made now carries a receipt, and one made before receipts is read as before."""
    binding = {"owned": True, "runs": "tree", "reviews": "runs/", "reviewName": "{date}-{id}-step{n}-review",
               "tracker": {"file": "T.md", "id": "^W-[0-9]+$"}, "signal": {"codeRoots": ["src/"]}}

    def records_check(self):
        rc, out = self.run_tool(["python3", str(RUNTIME / "records-check.py"), "--repo", str(self.repo),
                                 "--as-of", "2026-11-10", "--since", "2026-11-01", "--no-write"])
        self.assertEqual(rc, 0, out)
        return out

    def flow(self):
        files = {f"runs/{REC}/moves.prediction.json": json.dumps(rf.GOOD_P),
                 f"runs/{REC}/moves.baseline.json": json.dumps(rf.BASE_M)}
        self.commit("W-1: prediction", files)
        self.commit("W-1: the change", {"src/app.py": "v = 2\n"})
        self.commit("W-1: measurement", {f"runs/{REC}/moves.measured.json": json.dumps(rf.PASS_M),
                                         f"runs/{REC}/result.md": "Result: as predicted.\n"})

    def test_a_tree_close_carries_a_receipt_and_is_not_rehashed(self):
        # result.md is not a file the close's note hashes; one it hashes is still compared (ruling B, below)
        self.flow()
        rc, out = self.gate("close", "W-1")
        self.assertEqual(rc, 0, out)
        ev = [e for e in self.events() if e["kind"] == "work-order-closed"][-1]
        self.assertEqual(ev["receipt"]["folders"], [REC])
        self.assertIn("| W-1 | 1 | closed | - |", self.records_check())
        self.commit("W-1: edit the record after close", {f"runs/{REC}/result.md": "Result: rewritten.\n"})
        self.assertIn("| W-1 | 1 | closed | - |", self.records_check())

    def test_a_folder_written_after_the_close_is_judged(self):
        self.flow()
        rc, out = self.gate("close", "W-1")
        self.assertEqual(rc, 0, out)
        late = "runs/2026-11-10-W-1-recheck/review"
        noisy = [{"id": "M1", "mutation": "x", "site": "src/app.py:1", "gate": "src/app.py", "verdict": "survived"}]
        self.commit("W-1: a later review", {f"{late}/findings.md": "# r\n\nP1: src/app.py bad\n",
                                            f"{late}/mutations.json": json.dumps(noisy)})
        out = self.records_check()
        self.assertIn("2026-11-10-W-1-recheck/review: mutations.json: M1 survived and has no disposition", out)
        self.assertIn("| src/app.py | 0 | 1 | W-1 |", out)  # its row counts in the kill rate
        evs = [json.loads(x) for x in self.ledger.read_text().splitlines()]
        evs[max(n for n, e in enumerate(evs) if e["kind"] == "work-order-closed")].pop("receipt")
        self.ledger.write_text("".join(json.dumps(e) + "\n" for e in evs))
        self.assertEqual(self.records_check(), out)  # as a close made before receipts reads it

    def test_the_receipts_measured_time_judges_code_order(self):
        self.flow()
        rc, out = self.gate("close", "W-1")
        self.assertEqual(rc, 0, out)
        closed = [e for e in self.events() if e["kind"] == "work-order-closed"][-1]
        self.assertIsNotNone(closed["receipt"]["measuredAt"])
        before = self.records_check()
        self.assertIn("| W-1 | 1 | closed | - |", before)
        edit_receipt(self, measuredAt="2026-11-01T00:00:00+00:00")  # measured before the code commit
        self.assertEqual(self.records_check(), before)  # BK47 fix1: outside local mode no receipt is read

    def test_a_tree_receipt_close_whose_hashed_file_changed_is_a_hash_mismatch(self):  # ruling B
        self.flow()
        rc, out = self.gate("close", "W-1")
        self.assertEqual(rc, 0, out)
        self.assertIn("receipt", [e for e in self.events() if e["kind"] == "work-order-closed"][-1])
        self.commit("W-1: edit the record after close",
                    {f"runs/{REC}/moves.measured.json": json.dumps({"out:v": 2, "out:w": 5, "x": 1})})
        self.assertIn("| W-1 | 1 | hash-mismatch |", self.records_check())

    def test_a_close_whose_reader_raises_closes_with_a_note(self):
        for how, why in (("part", "a reader's part failed (test)"), ("load", "records-check.py cannot be loaded (test)")):
            with self.subTest(how=how):
                self.flow() if how == "part" else None
                rc, out = close_with_failing_reader(self, how)
                self.assertEqual(rc, 0, out)
                self.assertNotIn("Traceback", out)
                self.assertIn(f"note: no close receipt could be made ({why}); records-check reads the record folders, "
                              "as for a close made before receipts", out)
                ev = [e for e in self.events() if e["kind"] == "work-order-closed"][-1]
                self.assertNotIn("receipt", ev)
        self.assertIn("| W-1 | 1 | closed | - |", self.records_check())  # judged from its folders, as before

    def test_deletable_is_for_local_mode_only(self):
        rc, out = self.run_tool(["python3", str(RUNTIME / "records-check.py"), "--repo", str(self.repo),
                                 "--as-of", "2026-11-10", "--deletable"])
        self.assertEqual(rc, 2, out)
        self.assertIn("lists local run folders", out)

    def test_an_old_close_with_no_receipt_is_rehashed_as_before(self):
        self.flow()
        rc, out = self.gate("close", "W-1")
        self.assertEqual(rc, 0, out)
        lines = self.ledger.read_text().splitlines()
        evs = [json.loads(x) for x in lines]
        i = max(n for n, e in enumerate(evs) if e["kind"] == "work-order-closed")
        evs[i].pop("receipt")  # a close made before receipts
        self.ledger.write_text("".join(json.dumps(e) + "\n" for e in evs))
        self.commit("W-1: edit the record after close",
                    {f"runs/{REC}/moves.measured.json": json.dumps({"out:v": 2, "out:w": 5, "x": 1})})
        self.assertIn("| W-1 | 1 | hash-mismatch |", self.records_check())


if __name__ == "__main__":
    unittest.main()
