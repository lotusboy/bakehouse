"""Close receipts: `predict-gate.sh close` writes, on its work-order-closed event, what records-check and
health-signal later need from the record, so a record is used at close and never after. With "runs": "local"
the run folders sit in the checkout, never committed, and may be deleted once closed. Standard library only;
every test builds scratch repositories in a temporary folder.
python3 -m unittest runtime/tests/test_close_receipts.py
"""

import json
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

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

    def test_a_local_close_that_cannot_make_its_receipt_is_refused(self):
        self.bind({**LOCAL, "signal": {**LOCAL["signal"], "reviewFinding": "("}})
        self.local_flow()
        rc, out = self.gate("close", "W-1")
        self.assertEqual(rc, 1, out)
        self.assertIn("no close receipt could be made", out)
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
        # the limit: close's whole receipt under close's purpose is close's own shape, so it reads closed
        self.ops_event("work-order-closed", json.dumps(real), "work order closed behind the predicted-moves gate")
        self.assertEqual(self.records_check()["workOrders"]["W-1"]["close"], "closed")

    def test_a_receipt_goes_only_on_a_work_order_closed_event(self):
        before = self.ledger.read_text() if self.ledger.exists() else ""
        p = self.ops_event("note", "{}")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("a receipt is written only on a work-order-closed event, not on note", p.stderr)
        self.assertEqual(self.ledger.read_text() if self.ledger.exists() else "", before)

    def test_bakehouse_record_has_nothing_to_commit(self):
        self.write(self.rec(), {"notes.md": "x"})
        rc, out = self.bakehouse("record", "commit", str(self.rec()), "-m", "W-1: notes")
        self.assertEqual(rc, 2, out)
        self.assertIn("never committed", out)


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
        self.assertIn("| W-1 | 1 | closed | - |", self.records_check())
        edit_receipt(self, measuredAt="2026-11-01T00:00:00+00:00")  # measured before the code commit
        self.assertIn("| W-1 | 1 | stale |", self.records_check())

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
