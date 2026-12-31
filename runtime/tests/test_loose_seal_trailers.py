"""BK33: every commit ops_ledger.anchor makes carries a Sealed-line trailer for each sealed, revised or retired line of
the file that HEAD's file does not hold (ops_ledger.loose_sealed: a failed anchor's), so no such line reaches HEAD
without its trailer. A close's commit (records format 2) keeps its Closed-line and adds the seal's Sealed-line; a second
seal adds the first's; `record ops` still refuses a loose sealed line, through the same function; commit_own's decision
and spend commits carry no trailer. Standard library only; the scratch project is test_writer_files' (test_sealed_close's,
with a scratch HOME). A failed anchor is made as test_failed_anchor_unstages makes one: a signer that fails.
python3 -m unittest runtime/tests/test_loose_seal_trailers.py
"""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import locator  # noqa: E402
import ops_ledger  # noqa: E402
import test_sealed_close as tsc  # noqa: E402 - modules, so their tests are not collected here again
import test_writer_files as twf  # noqa: E402

RUNTIME = Path(__file__).resolve().parent.parent
LOOSE = "sealed event(s) of {} are not in a commit of the ledger"
W2 = "runs/2026-11-10-W-2-step1-review"


class LooseSealTrailers(twf.Base):
    def failing_signer(self, on=True):
        if on:
            self.rgit("config", "commit.gpgsign", "true")
            self.rgit("config", "gpg.program", "false")  # a signer that fails: the anchor's commit fails
        else:
            self.rgit("config", "--unset", "commit.gpgsign")

    def trailers(self, key):
        """The values of HEAD's trailers named key, as git parses the last paragraph of the message."""
        return self.rgit("log", "-1", f"--format=%(trailers:key={key},valueonly)").split()

    def refusals(self, wo):
        return " ".join(tsc.pg.sealed_state(locator.ledger_files(self.records, "ops_ledger"), wo)[2])

    def sha_of(self, ops_file, **match):
        """The sha256 of the one line of ops_file whose event has every field in match."""
        hit = [x for x in ops_ledger.lines_of((self.records / ops_file).read_bytes())
               if all((ops_ledger.parse(x) or {}).get(k) == v for k, v in match.items())]
        self.assertEqual(len(hit), 1, hit)
        return ops_ledger.line_sha(hit[0])

    def failed_seal(self, wo="W-1", name="moves.prediction.json", folder=tsc.REC):
        """A seal of wo whose anchor fails: its line is on disk, HEAD does not hold it."""
        before = self.rgit("rev-parse", "HEAD")
        self.failing_signer()
        p = self.gate("seal", wo, "first", str(self.repo / folder / name))
        self.failing_signer(False)
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn("ANCHOR REFUSED", p.stderr)
        self.assertEqual(self.rgit("rev-parse", "HEAD"), before)
        self.assertIn(LOOSE.format(wo), self.refusals(wo))

    # ---- expected (1): a close after a failed seal anchor ----

    def test_a_close_commits_another_work_orders_loose_seal_with_its_sealed_line(self):
        self.migrate("--writer", "alpha")
        ops = "ops/events/alpha.jsonl"
        self.flow()  # W-1: every seal anchored, the close still to come
        self.commit("W-2: prediction", {f"{W2}/moves.prediction.json": json.dumps(tsc.GOOD_P)})
        self.failed_seal("W-2", folder=W2)
        rc, out = self.close("sealed: judged by", "Result: CLOSED")
        self.assertEqual(rc, 0, out)
        self.assertNotIn("but not in a commit", out)
        self.assertEqual(self.rgit("log", "-1", "--format=", "--name-only").split(), [ops])
        closed = self.sha_of(ops, kind="work-order-closed", task="W-1")
        sealed = self.sha_of(ops, kind="sealed", task="W-2")
        self.assertEqual(self.trailers("Closed-line"), [closed])
        self.assertEqual(self.trailers("Sealed-line"), [sealed])
        head = self.rgit("rev-parse", "HEAD")
        self.assertIn((head, sealed, ops), ops_ledger.sealed_trailers(self.records / ops))
        # W-2's close now counts its seal as committed: sealed, kept at HEAD, nothing refused
        sealed_, kept, refused = tsc.pg.sealed_state(locator.ledger_files(self.records, "ops_ledger"), "W-2")
        self.assertEqual((sealed_, len(kept), refused), (True, 1, []))
        self.assertEqual(ops_ledger.loose_sealed(self.records / ops), [])

    def test_a_close_in_format_1_still_commits_nothing(self):
        self.flow()
        self.commit("W-2: prediction", {f"{W2}/moves.prediction.json": json.dumps(tsc.GOOD_P)})
        self.failed_seal("W-2", folder=W2)
        head = self.rgit("rev-parse", "HEAD")
        self.assertCloses()
        self.assertEqual(self.rgit("rev-parse", "HEAD~1"), head)
        self.assertNotIn(LOOSE.format("W-2"), self.refusals("W-2"))

    # ---- expected (2): a second seal after a failed anchor ----

    def second_seal_carries_both(self, ops):
        self.commit("W-1: prediction", {self.r("moves.prediction.json"): tsc.GOOD_P,
                                        self.r("moves.baseline.json"): tsc.BASE_M})
        self.failed_seal()
        self.assertEqual(self.seal("first", "moves.baseline.json"), 0)
        given = self.sha_of(ops, kind="sealed", fileKind="baseline")
        loose = self.sha_of(ops, kind="sealed", fileKind="prediction")
        self.assertEqual(self.trailers("Sealed-line"), [given, loose])  # one last paragraph, the given line first
        self.assertEqual(self.refusals("W-1"), "")
        self.assertEqual(ops_ledger.loose_sealed(self.records / ops), [])

    def test_a_second_seal_after_a_failed_anchor_in_format_2_carries_two_sealed_lines(self):
        self.migrate("--writer", "alpha")
        self.second_seal_carries_both("ops/events/alpha.jsonl")

    def test_a_second_seal_after_a_failed_anchor_in_format_1_carries_two_sealed_lines(self):
        self.second_seal_carries_both("ops/events.jsonl")

    def test_a_seal_code_after_a_failed_anchor_carries_the_loose_sealed_line(self):
        self.migrate("--writer", "alpha")
        ops = "ops/events/alpha.jsonl"
        self.commit("W-1: prediction", {self.r("moves.prediction.json"): tsc.GOOD_P,
                                        self.r("moves.baseline.json"): tsc.BASE_M})
        self.assertEqual(self.seal("first", "moves.prediction.json"), 0)
        self.failed_seal(name="moves.baseline.json")
        self.assertEqual(self.code("W-1: the change", {"src/app.py": "v = 2\n"}), 0)
        given = self.sha_of(ops, kind="sealed", fileKind="code")
        loose = self.sha_of(ops, kind="sealed", fileKind="baseline")
        self.assertEqual(self.trailers("Sealed-line"), [given, loose])
        self.assertEqual(self.refusals("W-1"), "")

    def test_a_seal_after_a_failed_revise_carries_the_revised_line(self):
        # BK33 fix1 (review F1): a revised line, not only a sealed one, is loose after a failed anchor
        ops = "ops/events.jsonl"
        self.commit("W-1: prediction", {self.r("moves.prediction.json"): tsc.GOOD_P,
                                        self.r("moves.baseline.json"): tsc.BASE_M})
        self.assertEqual(self.seal("first", "moves.prediction.json"), 0)
        self.put("moves.prediction.json", tsc.FIX_P)
        self.decide("d20261101-bbbbb1")
        head = self.rgit("rev-parse", "HEAD")
        self.failing_signer()
        p = self.gate("revise", "W-1", "first", str(self.repo / self.r("moves.prediction.json")),
                      "--decision", "d20261101-bbbbb1")
        self.failing_signer(False)
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertEqual(self.rgit("rev-parse", "HEAD"), head)
        revised = self.sha_of(ops, kind="revised")
        self.assertIn(revised, [ops_ledger.line_sha(x) for x in ops_ledger.loose_sealed(self.records / ops)])
        self.assertEqual(self.seal("first", "moves.baseline.json"), 0)
        given = self.sha_of(ops, kind="sealed", fileKind="baseline")
        self.assertEqual(self.trailers("Sealed-line"), [given, revised])
        self.assertEqual(ops_ledger.loose_sealed(self.records / ops), [])

    def test_a_seal_after_a_failed_retire_carries_the_retired_line(self):
        # BK33 fix1 (review F1): a retired line is loose after a failed anchor, and the next seal takes it
        ops = "ops/events.jsonl"
        self.commit("W-1: prediction", {self.r("moves.prediction.json"): tsc.GOOD_P,
                                        self.r("moves.baseline.json"): tsc.BASE_M})
        self.assertEqual(self.seal("first", "moves.prediction.json"), 0)
        self.commit("W-1: to history", mv=[(self.r("moves.prediction.json"), self.r("history/moves.prediction.json"))])
        self.decide("d20261101-bbbbb2", approves="retire", choice="retire", options=("keep", "retire"))
        head = self.rgit("rev-parse", "HEAD")
        self.failing_signer()
        p = self.gate("retire", "W-1", "first", str(self.repo / self.r("history/moves.prediction.json")),
                      "--decision", "d20261101-bbbbb2")
        self.failing_signer(False)
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertEqual(self.rgit("rev-parse", "HEAD"), head)
        self.assertEqual(self.rgit("diff", "--cached", "--name-only"), "")
        retired = self.sha_of(ops, kind="retired")
        self.commit("W-1: a fresh prediction", {self.r("moves.prediction.json"): tsc.WIDE_P})
        self.assertEqual(self.seal("first", "moves.prediction.json"), 0)
        given = ops_ledger.line_sha(ops_ledger.lines_of((self.records / ops).read_bytes())[-1])  # the fresh seal
        self.assertEqual(self.trailers("Sealed-line"), [given, retired])
        self.assertEqual(ops_ledger.loose_sealed(self.records / ops), [])

    def test_a_seal_with_no_loose_line_carries_one_trailer_as_before(self):
        self.migrate("--writer", "alpha")
        self.commit("W-1: prediction", {self.r("moves.prediction.json"): tsc.GOOD_P})
        self.assertEqual(self.seal("first", "moves.prediction.json"), 0)
        self.assertEqual(self.trailers("Sealed-line"),
                         [self.sha_of("ops/events/alpha.jsonl", kind="sealed", fileKind="prediction")])
        self.assertEqual(self.rgit("log", "-1", "--format=%B").count("-line:"), 1)

    # ---- expected (3): record ops still refuses a loose sealed line, through the shared function ----

    def test_record_ops_refuses_a_failed_anchors_line_then_commits_once_an_anchor_took_it(self):
        self.migrate("--writer", "alpha")
        self.commit("W-1: prediction", {self.r("moves.prediction.json"): tsc.GOOD_P,
                                        self.r("moves.baseline.json"): tsc.BASE_M})
        self.failed_seal()
        head = self.rgit("rev-parse", "HEAD")
        p = self.bakehouse("record", "ops", "-m", "W-1: ops ledger")
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn("1 sealed line(s) that no commit holds yet", p.stdout + p.stderr)
        self.assertIn("round first", p.stdout + p.stderr)
        self.assertEqual(self.rgit("rev-parse", "HEAD"), head)
        self.assertEqual(self.seal("first", "moves.baseline.json"), 0)  # seal again: the anchor takes the line
        self.assertEqual(self.note("a door row").returncode, 0)
        p = self.bakehouse("record", "ops", "-m", "W-1: ops ledger")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)

    def test_record_ops_has_no_copy_of_the_rule(self):
        # one rule, one owner (BK33): record ops calls ops_ledger.loose_sealed; a second copy would drift from anchor's
        src = (RUNTIME / "bakehouse_record.py").read_text(encoding="utf-8")
        self.assertNotIn("def loose_sealed", src)
        self.assertIn("ops_ledger.loose_sealed(path)", src)
        anchor = (RUNTIME / "ops_ledger.py").read_text(encoding="utf-8").split("def anchor(", 1)[1].split("\ndef ", 1)[0]
        self.assertIn("loose_sealed(path)", anchor)

    # ---- mustNotMove: commit_own's decision and spend commits carry no trailer ----

    def test_commit_owns_spend_commit_carries_no_trailer_beside_a_loose_seal(self):
        self.migrate("--writer", "alpha")
        self.commit("W-1: prediction", {self.r("moves.prediction.json"): tsc.GOOD_P})
        self.failed_seal()
        head = self.rgit("rev-parse", "HEAD")
        p = self.tool("spend.sh", "wave", "open", "w1", "--ceiling", "10", "--repo", self.repo)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(self.rgit("rev-list", "--count", f"{head}..HEAD"), "1")
        self.assertEqual(self.rgit("log", "-1", "--format=", "--name-only").split(), ["spend/ledger/alpha.jsonl"])
        self.assertEqual(self.rgit("log", "-1", "--format=%(trailers)"), "")
        self.assertNotIn("-line:", self.rgit("log", "-1", "--format=%B"))
        self.assertIn(LOOSE.format("W-1"), self.refusals("W-1"))  # the ops file is not commit_own's


if __name__ == "__main__":
    unittest.main()
