"""BK63: four small fixes. (65) the chain signals read owner-blind-review.md from a run folder read from git, and
nothing else reads it; (66) record ops and bakehouse sync refuse an ops file whose committed last line, with no final
newline, has been extended in place; (67) with predictions off, the change reviewer judges the work order's expected
line, not a prediction file; (68) the door repeats its route as the last line, on stderr, after its import lines.
Standard library only.
python3 -m unittest runtime/tests/test_bk63_small_fixes.py
"""

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import bakehouse_ground as ground  # noqa: E402
import decision  # noqa: E402
import locator  # noqa: E402
import ops_ledger  # noqa: E402
import test_door_imports as tdi  # noqa: E402
import test_ground_git_runs as tgg  # noqa: E402 - modules, so their tests are not collected here again
import test_records_sync as trs  # noqa: E402


class OwnerFileFromGit(unittest.TestCase):
    """65: a run folder only in git (tree mode, a lane branch) gives its owner-blind-review.md to chain_findings, and
    to nothing else: the run folders, the findings, the round count and the receipt's files are as without it."""

    setUp, tearDown, git, project, commit, review = (tgg.GroundGitRuns.setUp, tgg.GroundGitRuns.tearDown,
                                                     tgg.GroundGitRuns.git, tgg.GroundGitRuns.project,
                                                     tgg.GroundGitRuns.commit, tgg.GroundGitRuns.review)

    OWNER = "## F7 (HIGH): x\nSite: src/a.py:3\nOrigin: this, round 1\n"

    def lane(self, owner):
        """A3's run folder committed on the branch lane only, with findings.md, and with owner (owner-blind-review.md
        at its top and in review-r2/, which holds no findings file, and A4's run folder with that file alone) when
        asked; the working tree is on main."""
        self.git(self.repo, "switch", "-q", "-c", "lane", "main")
        run = self.review("A3", tgg.finding("F1", "P1", "src/a.py:4"))
        if owner:
            (run / "owner-blind-review.md").write_text(self.OWNER)
            (run / "review-r2").mkdir()
            (run / "review-r2" / "owner-blind-review.md").write_text(self.OWNER)
            (run.parent / run.name.replace("A3", "A4")).mkdir()
            (run.parent / run.name.replace("A3", "A4") / "owner-blind-review.md").write_text(self.OWNER)
        self.git(self.repo, "add", "-A")
        self.git(self.repo, "commit", "-q", "-m", "A3 review")
        self.git(self.repo, "switch", "-q", "main")
        self.assertFalse(run.exists())
        return run

    def read(self):
        project = locator.find(str(self.repo), {})
        binding = json.loads(project.binding.read_text(encoding="utf-8"))
        rx = ground.records_check.id_search(binding["tracker"]["id"])
        runs = ground.run_folders(project, binding, rx)
        return project, runs

    def others(self, project, runs):
        """What every reader but chain_findings makes of the run folders."""
        rows = runs[0]
        return (runs[1], [(r[0], r[1], r[2], r[4]) for r in rows], ground.serious_findings(project, rows),
                decision.rounds(rows, []), decision.multi_step(rows, {}),
                [{k: v for k, v in (r[3] or {}).items() if k[1] != decision.OWNER_FILE} for r in rows])

    def test_65_chain_findings_reads_the_owner_file_from_git(self):
        self.lane(owner=True)
        project, runs = self.read()
        (run,) = runs[0]
        self.assertFalse(run[4], "only in git")
        self.assertIn(("", "owner-blind-review.md"), run[3])
        self.assertNotIn(("review-r2", "owner-blind-review.md"), run[3], "no findings file in review-r2")
        found = [(where, f["id"], f.get("origin")) for where, f in decision.chain_findings(project, runs[0], "A3")]
        self.assertIn((f"{os.path.basename(run[2])}/owner-blind-review.md", "F7", "this, round 1"), found)

    def test_65_every_other_reader_sees_what_it_sees_without_the_owner_file(self):
        self.lane(owner=False)
        without = self.others(*self.read())
        self.git(self.repo, "branch", "-q", "-D", "lane")
        self.lane(owner=True)
        project, runs = self.read()
        self.assertEqual(self.others(project, runs), without)
        self.assertEqual(without[0], (1, 1))
        self.assertEqual(decision.rounds(runs[0], []), {})

    def nested(self, owner):
        """The owner's probe (the blind review of PR #53, F1): A3's run folder on lane only, with its findings in
        review/ and, when asked, owner-blind-review.md at its top."""
        self.git(self.repo, "switch", "-q", "-c", "lane", "main")
        run = self.review("A3", tgg.finding("F1", "P1", "src/a.py:4"))
        (run / "review").mkdir()
        (run / "findings.md").rename(run / "review" / "findings.md")
        if owner:
            (run / "owner-blind-review.md").write_text(self.OWNER)
        self.git(self.repo, "add", "-A")
        self.git(self.repo, "commit", "-q", "-m", "A3 review")
        self.git(self.repo, "switch", "-q", "main")
        return run

    def test_65_a_top_owner_file_is_read_when_the_findings_are_in_a_subfolder(self):  # fix round 2 (owner's F1)
        self.nested(owner=False)
        without = self.others(*self.read())
        self.git(self.repo, "branch", "-q", "-D", "lane")
        self.nested(owner=True)
        project, runs = self.read()
        (run,) = runs[0]
        self.assertFalse(run[4], "only in git")
        found = {(f["id"], f.get("origin")) for _, f in decision.chain_findings(project, runs[0], "A3")}
        self.assertEqual({i for i, _ in found}, {"F1", "F7"}, "from git, as on disk")
        self.assertIn(("F7", "this, round 1"), found)
        self.assertEqual(self.others(project, runs), without)

    def test_65_the_receipt_keeps_findings_files_only(self):
        run = self.review("A3", tgg.finding("F1", "P1", "src/a.py:4"))
        rx = ground.records_check.id_search(tgg.TREE["tracker"]["id"])
        before = ground.receipt_part(run.parent, [run.name], rx)
        (run / "owner-blind-review.md").write_text(self.OWNER)
        self.assertEqual(ground.receipt_part(run.parent, [run.name], rx), before)
        self.assertEqual(before[run.name]["files"], [["", "findings.md"]])


class ExtendedLastLine(trs.Base):
    """66: a committed last line with no final newline, extended in place, is a changed line."""

    OPS = "ops/events/alpha.jsonl"

    def setUp(self):
        super().setUp()
        self.origin_setup()
        self.f = self.records / self.OPS
        self.f.parent.mkdir(parents=True, exist_ok=True)
        self.f.write_bytes(b'{"n": 1}')
        self.rgit("add", "--", self.OPS)
        self.rgit("commit", "-q", "-m", "ops", "--", self.OPS)

    def test_66_a_last_line_extended_in_place_is_changed_and_record_ops_refuses(self):
        self.f.write_bytes(b'{"n": 1}x')
        self.assertEqual(ops_ledger.record_ops_check(self.f)[1], "changed")
        p = self.bakehouse("record", "ops", "-m", "x", cwd=self.repo)
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn(ops_ledger.REFUSALS["changed"] + ", then run this again", p.stdout + p.stderr)
        p = self.bakehouse("sync", "--repo", self.repo)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("the file " + ops_ledger.REFUSALS["changed"], p.stdout.splitlines()[1])

    def test_66_a_newline_then_a_line_after_the_committed_bytes_is_not_changed(self):
        self.f.write_bytes(b'{"n": 1}\n{"n": 2}\n')
        self.assertEqual(ops_ledger.record_ops_check(self.f), (1, None, []))

    def test_66_the_committed_bytes_alone_are_not_changed(self):
        self.assertEqual(ops_ledger.record_ops_check(self.f), (0, None, []))



class DoorRouteLast(tdi.DoorImports):
    """68 (olive's question, 2026-12-20): in a long list of import lines the route scrolls away, so the door says it
    again, last, on stderr; stdout, --json, a run with no import line and the import refusal are as before."""

    def route_of(self, p):
        return "door: route " + p.stdout.splitlines()[0][len("door: "):]

    def test_68_the_route_is_the_last_stderr_line_after_import_lines(self):
        p = self.run_door("src/pkg/core.py")
        self.assertEqual(p.returncode, 0, p.stderr)
        lines = p.stdout.splitlines()
        self.assertTrue(lines[0].startswith("door: fast: "), lines)
        self.assertEqual(lines[1:], ["door: imports: src/lazy.py imports src/pkg/core.py, and is not in the ground",
                                     "door: imports: src/pkg/user.py imports src/pkg/core.py, and is not in the ground",
                                     tdi.NOT_CHECKED])
        self.assertEqual(p.stderr.splitlines(), [self.route_of(p)])

    def test_68_no_import_line_no_route_line(self):
        p = self.run_door("src/pkg/user.py")  # nothing imports it
        self.assertEqual((p.returncode, p.stderr), (0, ""))
        self.assertEqual(len(p.stdout.splitlines()), 1, p.stdout)

    def test_68_json_prints_no_route_line(self):
        p = self.run_door("--json", "src/pkg/core.py")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(json.loads(p.stdout)["route"], "fast")
        self.assertNotIn("door: route", p.stderr)

    def test_68_the_import_refusal_prints_no_route_line(self):
        self.tracker('- id: A7\n- ground: "src/pkg"\n')
        p = self.run_door("--task", "A7")
        self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
        self.assertNotIn("door: route", p.stdout + p.stderr)

    # fix round 1 (F2): the route is the last line when stdout and stderr share one pipe
    def test_68_the_route_is_the_last_line_on_one_pipe(self):
        p = subprocess.run([str(tdi.test_door.BAKEHOUSE), "door", "src/pkg/core.py"], cwd=self.repo,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=self.env)
        self.assertEqual(p.returncode, 0, p.stdout)
        lines = p.stdout.splitlines()
        self.assertEqual(lines[-1], "door: route " + lines[0][len("door: "):])

    # fix round 1 (F3): a work order that keeps a higher route is told that route last, with the kept note
    def test_68_the_last_line_names_the_kept_route(self):
        e = subprocess.run([str(tdi.test_door.ROOT / "runtime" / "ops-event.sh"), "door", "A7", "door", "-", "-", "-",
                            "-", "-", "look-around", "raised from fast: x"], cwd=self.repo, capture_output=True,
                           text=True, env={**self.env, "OPS_REPO": str(self.repo)})
        self.assertEqual(e.returncode, 0, e.stderr)
        self.tracker('- id: A7\n- ground: "src/pkg/core.py" "src/pkg/user.py"\n'
                     '- not touched: "src/lazy.py": it reads x and the change keeps x\n')
        p = self.run_door("--task", "A7")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        first, keeps = p.stdout.splitlines()[:2]
        self.assertTrue(first.startswith("door: fast: "), first)
        self.assertTrue(keeps.startswith("door: kept look-around: the door now gives fast"), keeps)
        self.assertEqual(p.stderr.splitlines()[-1],
                         f"door: route look-around: {keeps[len('door: '):]}; {first[len('door: fast: '):]}")


class ReviewerClaimWithPredictionsOff(unittest.TestCase):
    """67 (olive's finding, 2026-12-20): with predictions off there is no prediction file, so the reviewer brief's
    running-mode line points the Claim at the work order's expected line, as the engineer brief's does for its Gate
    block; the reviewer agent's own file names the brief's Claim line, not "the predicted moves"."""

    ROOT = Path(__file__).resolve().parents[2]

    def brief(self):
        text = (self.ROOT / "commands" / "change.md").read_text()
        return text[text.index("### Reviewer brief"):]

    def test_67_the_reviewer_brief_has_a_predictions_off_claim(self):
        b = " ".join(self.brief().split())
        claim = b.index("Claim: exactly the moves in the approved prediction")
        line = b.index("[running mode: when `bakehouse mode show` says predictions off, put this line in place of the "
                       "Claim above")
        self.assertLess(claim, line)
        self.assertIn("the claim is that the change makes the moves the work order's expected line names, and no "
                      "others", b[line:])

    def test_67_the_reviewer_agent_names_the_brief_claim_only(self):
        text = " ".join((self.ROOT / "agents" / "reviewer.md").read_text().split())
        self.assertIn("it is the Claim line in your brief, and the work order's need met", text)
        self.assertNotIn("exactly the predicted moves", text)

    def test_67_the_first_line_check_reads_the_engineer_result(self):  # fix round 1 (F1)
        b = " ".join(self.brief().split())
        line = b[b.index("[running mode: when `bakehouse mode show` says predictions off, put this line in place of "
                         "the Claim above"):]
        self.assertIn("in the Serves line below, judge the engineer's result's first line (its count of what the "
                      "change touches, in scope against out of scope) in place of the prediction's first line", line)



def load_tests(loader, tests, pattern):
    # DoorRouteLast inherits the door's own tests: run only its own here
    suite = unittest.TestSuite()
    for cls in (OwnerFileFromGit, ExtendedLastLine, ReviewerClaimWithPredictionsOff):
        suite.addTests(loader.loadTestsFromTestCase(cls))
    suite.addTests(DoorRouteLast(n) for n in loader.getTestCaseNames(DoorRouteLast) if n.startswith("test_68_"))
    return suite


if __name__ == "__main__":
    unittest.main()
