"""Tests for BK70: `bakehouse scents` (runtime/bakehouse_scents.py), the read-only scent script: each scent the records
give (smell, task, where, points, toward, evidence) and the proposed start reach. Standard library only. Each test
builds a scratch project (test_door's); nothing outside a temporary folder is read or written."""
import hashlib
import json
import subprocess
import time
import unittest
from datetime import datetime
from pathlib import Path

import test_door
from test_status import BAKEHOUSE

RUNTIME = Path(__file__).resolve().parents[1]
BUILT = (RUNTIME / "bakehouse_scents.py").is_file()
TRACKED = {**test_door.TREE, "tracker": {"id": "^A[0-9]+$", "file": "docs/BACKLOG.md"}}
LEDGERS = ("ops/events.jsonl", "decisions/ledger.jsonl", "spend/ledger.jsonl")


class Scratch(test_door.Door):
    """A scratch project with a tracker file, its three ledgers and a work order A1 whose ground is src/a.py."""

    def setUp(self):
        super().setUp()
        (self.repo / ".team" / "binding.json").write_text(json.dumps(TRACKED))
        self.backlog('- id: A1\n- ground: "src/a.py"\n\n- id: A2\n- ground: "src/b.py"\n')
        for rel in LEDGERS:
            (self.records() / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.records() / rel).touch()

    def backlog(self, text):
        (self.repo / "docs").mkdir(exist_ok=True)
        (self.repo / "docs" / "BACKLOG.md").write_text(text)
        self.git(self.repo, "add", "-A")
        self.git(self.repo, "commit", "-q", "-m", "backlog")

    def stamp(self, days_ago=1):
        return datetime.fromtimestamp(time.time() - days_ago * 86400).astimezone().isoformat(timespec="seconds")

    def event(self, rel, **fields):
        with (self.records() / rel).open("a") as out:
            out.write(json.dumps(fields) + "\n")

    def scents(self, *args, code=0):
        p = subprocess.run([str(BAKEHOUSE), "scents", *args], cwd=self.repo, capture_output=True, text=True,
                           env=self.env, timeout=300)
        self.assertEqual(p.returncode, code, p.stdout + p.stderr)
        return p

    def ledgers(self):
        """{ledger: (its line count, its sha256)}, and the records worktree's git status."""
        out = {}
        for rel in LEDGERS:
            data = (self.records() / rel).read_bytes()
            out[rel] = (data.count(b"\n"), hashlib.sha256(data).hexdigest())
        return out, self.git(self.records(), "status", "--porcelain", "--untracked-files=all")


@unittest.skipUnless(BUILT, "pins the command: skipped until runtime/bakehouse_scents.py exists (BK70 step 1)")
class WritesNothing(Scratch):
    """mustNotMove: a run of `bakehouse scents` leaves the ops, decision and spend ledgers and the records worktree
    unchanged, with every source a scent reads present."""

    def test_a_run_leaves_the_ledgers_and_the_records_unchanged(self):
        self.ask("A1", fixRound=2, triggers=["re-check", "upstream"], upstream="the feed", layer="out",
                 owners=2, pmCause="a PM workaround")
        self.event("ops/events.jsonl", ts=self.stamp(), kind="fix-round", task="A1", round=2)
        self.event("ops/events.jsonl", ts=self.stamp(), kind="door", task="A1", outcome="look-around")
        self.event("spend/ledger.jsonl", ts=self.stamp(2), kind="architect", task="A1", tokens=10)
        before = self.ledgers()
        for args in (["--task", "A1"], ["--json", "--task", "A1"], [], ["--json"], ["src/a.py"]):
            with self.subTest(args=args):
                self.scents(*args)
                self.assertEqual(self.ledgers(), before)


class Behaviour(Scratch):
    """BK70's expected lines, each through the command as a user runs it."""

    def run_json(self, *args):
        return json.loads(self.scents("--json", *args).stdout)

    def order(self, task, *args):
        """task's work order from a `--json --task task` run."""
        return self.run_json("--task", task, *args)["workOrders"][0]

    def write(self, rel, text):
        (self.repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (self.repo / rel).write_text(text)
        self.git(self.repo, "add", "--", rel)
        self.git(self.repo, "commit", "-q", "-m", rel)

    def test_each_smell_from_its_record(self):
        """expected (2): the 11 smells, each from the record it reads, with its points and toward."""
        self.ask("A1", triggers=["fix-of-fix", "outside-ground"], layer="out", area="the platform", owners=2,
                 upstream="the feed", pmCause="a PM workaround")
        self.event("ops/events.jsonl", ts=self.stamp(), kind="fix-round", task="A1", round=1)
        self.event("ops/events.jsonl", ts=self.stamp(), kind="andon", task="A1", andonKind="wrong-layer")
        self.event("ops/events.jsonl", ts=self.stamp(3), kind="look", task="A1", look="l1", reach=["src/a.py"])
        self.review("A1", test_door.finding("F1", "P1", "src/a.py:3"))
        self.write("src/c.py", "import a\n")
        got = {(s["smell"], s["points"], s["toward"]) for s in self.order("A1")["scents"]}
        self.assertEqual(got, {("rounds", "here", ""), ("fix-of-fix", "here", ""), ("outside-ground", "out", ""),
                               ("layer-out", "out", "the platform"), ("two-owners", "out", ""),
                               ("upstream-named", "up", ""), ("pm-cause", "method", ""),
                               ("serious-finding", "here", ""), ("importer", "down", "src/c.py"),
                               ("andon", "out", ""), ("look-did-not-settle", "wider", "")})

    def test_area_scents_overlap_the_ground(self):
        """expected (2), added after round 1: a --task run gathers the scents of other work orders in the window whose
        where paths overlap its ground: a shared file, or a file under a ground folder; a scent on a path outside the
        ground is not gathered; each keeps the task it came from, and the start reach reads them."""
        self.backlog('- id: A1\n- ground: "src/a.py"\n\n- id: A2\n- ground: "src/b.py"\n\n'
                     '- id: A3\n- ground: "src/a.py" "src/b.py"\n\n- id: A4\n- ground: "src/many"\n\n'
                     '- id: A5\n- ground: "src/many/one.py"\n')
        self.ask("A1", triggers=["fix-of-fix"])
        self.ask("A2", upstream="the b feed")
        self.ask("A3", layer="out", area="the platform")
        self.ask("A5", pmCause="a PM workaround")
        self.ask("A4", owners=2)
        a1 = self.order("A1")
        # BK71: was [("A1", "fix-of-fix"), ("A3", "layer-out")], now A1's own only: A3's layer-out has no place
        self.assertEqual(sorted((s["task"], s["smell"]) for s in a1["scents"]),
                         [("A1", "fix-of-fix")])
        # BK71: was ("R2", ["out"]) from A3's scent, now ("R1", []): A3's layer-out is not gathered
        self.assertEqual((a1["reach"]["reach"], a1["reach"]["side"]), ("R1", []))
        # BK71: was assertIn, now assertNotIn: the layer-out's where is A3's whole ground
        self.assertNotIn("  layer-out (from A3): points out toward the platform; where src/a.py, src/b.py",
                         self.scents("--task", "A1").stdout)
        # BK71: was [("A4", "two-owners"), ("A5", "pm-cause")], now A4's own only: A5's pm-cause has no place
        self.assertEqual(sorted((s["task"], s["smell"]) for s in self.order("A4")["scents"]),
                         [("A4", "two-owners")])
        self.assertEqual(sorted((s["task"], s["smell"]) for s in self.order("A5")["scents"]),
                         [("A5", "pm-cause")])  # A4's where is a folder, not a file under A5's ground
        every = {o["task"]: o for o in self.run_json()["workOrders"]}
        # BK71: was [("A1", "fix-of-fix"), ("A3", "layer-out")], now [("A1", "fix-of-fix")]
        self.assertEqual(sorted((s["task"], s["smell"]) for s in every["A1"]["scents"]),
                         [("A1", "fix-of-fix")])  # a run of every work order gathers the same

    def test_start_reach_rule(self):
        """expected (3): here only, or no toward: R1; up, down or out with a toward: R2 on that side;
        look-did-not-settle: one reach above that look's; at R3 or above: R4, offered; work order B's rules named."""
        self.backlog("".join(f'- id: A{n}\n- ground: "src/{n}.py"\n\n' for n in range(1, 7)))
        self.ask("A2", triggers=["fix-of-fix"])
        self.ask("A3", upstream="the feed")
        self.ask("A4", layer="out", area="the platform")
        for task, level in (("A5", None), ("A6", "R3")):
            self.event("ops/events.jsonl", ts=self.stamp(3), kind="look", task=task, look="l" + task,
                       **({"reachLevel": level} if level else {}))
            self.ask(task, triggers=["fix-of-fix"])
        for task, want, side in (("A1", "R1", []), ("A2", "R1", []), ("A3", "R1", []), ("A4", "R2", ["out"]),
                                 ("A5", "R2", []), ("A6", "R4", [])):
            with self.subTest(task=task):
                got = self.order(task)["reach"]
                self.assertEqual((got["reach"], got["side"]), (want, side), got["rule"])
                self.assertIn("work order B are not applied", got["notApplied"])
        self.assertIn("look-did-not-settle on the area, one reach above that look's R1",
                      self.order("A5")["reach"]["rule"])
        self.assertIn("R4, offered: look-did-not-settle at R3", self.order("A6")["reach"]["rule"])

    def test_json_six_fields_and_the_reach(self):
        """expected (5): --json gives each scent's six fields and the proposed reach with its rule."""
        self.ask("A1", layer="out", area="the platform", upstream="the feed")
        out = self.run_json("--task", "A1")
        self.assertEqual((out["format"], out["team"]), (1, True))
        o = out["workOrders"][0]
        self.assertEqual((o["task"], o["ground"]), ("A1", ["src/a.py"]))
        self.assertEqual(len(o["scents"]), 2)
        for s in o["scents"]:
            self.assertEqual(sorted(s), ["evidence", "points", "smell", "task", "toward", "where"])
        self.assertEqual(sorted(o["reach"]), ["notApplied", "reach", "rule", "side"])
        self.assertEqual(o["reach"]["reach"], "R2")
        self.assertTrue(o["reach"]["rule"].startswith("R2 on the out side"), o["reach"]["rule"])

    def test_bad_usage_exits_2_with_a_usage_line(self):
        """mustNotMove: no new gate id; bad usage exits 2 with a usage line, as `bakehouse ground` does."""
        for args in (["--task", "A1", "src/a.py"], ["--nope"], ["--task"]):
            with self.subTest(args=args):
                p = self.scents(*args, code=2)
                self.assertTrue(p.stderr.startswith("usage: bakehouse scents"), p.stderr)
                self.assertEqual(p.stdout, "")

    def test_the_door_is_run_only_as_a_replay(self):
        """expected (4): the door runs only with --as-of. Without it, `door --json --task A1` here refuses (an
        importer of A1's ground outside it, exit 2) and records a door event; the scents' replay gives a route and
        no door event is written."""
        self.write("src/c.py", "import a\n")
        self.trouble("A1")
        before = self.ledgers()
        out = self.run_json("--task", "A1")
        d = out["workOrders"][0]["door"]
        self.assertEqual(d["asOf"], out["asOf"])
        self.assertIsNotNone(d["route"], d)
        self.assertEqual(self.ledgers(), before)
        self.assertNotIn('"door"', (self.records() / "ops" / "events.jsonl").read_text())
        plain = subprocess.run([str(BAKEHOUSE), "door", "--json", "--task", "A1"], cwd=self.repo,
                               capture_output=True, text=True, env=self.env)
        self.assertEqual(plain.returncode, 2, plain.stdout + plain.stderr)  # without --as-of, this fixture refuses

    def test_fix1_f1_a_serious_findings_site_is_its_file(self):
        """fix round 1, F1: a serious finding's where is its Site's file (decision.site_path), so (a) a work order
        whose ground is that exact file gathers another work order's finding there, and (b) a finding after a look on
        that exact file is a scent in the look's reach (look-did-not-settle)."""
        self.review("A2", test_door.finding("F1", "P1", "src/a.py:3"))
        got = [(s["task"], s["where"]) for s in self.order("A1")["scents"] if s["smell"] == "serious-finding"]
        self.assertEqual(got, [("A2", ["src/a.py"])])
        self.event("ops/events.jsonl", ts=self.stamp(3), kind="look", task="A1", look="l1", reach=["src/a.py"])
        self.review("A1", test_door.finding("F1", "P1", "src/a.py:5"))
        self.assertIn("look-did-not-settle", {s["smell"] for s in self.order("A1")["scents"]})

    def test_fix1_f3_a_door_replay_that_times_out_is_not_replayed(self):
        """fix round 1, F3: a door replay past its timeout gives that work order's door as not replayed, with the
        reason, in replay()'s error shape; the run goes on."""
        import sys
        from types import SimpleNamespace
        from unittest import mock
        sys.path.insert(0, str(RUNTIME))
        import bakehouse_scents
        with mock.patch.object(bakehouse_scents.subprocess, "run",
                               side_effect=subprocess.TimeoutExpired("door", 600)):
            got = bakehouse_scents.replay(SimpleNamespace(root=self.repo), "2026-12-23T22:00:00", task="A1")
        self.assertEqual(got, {"asOf": "2026-12-23T22:00:00", "route": None,
                               "error": "the door replay timed out after 600 s"})

    def test_fix1_f4_the_paths_form_gathers_the_area(self):
        """fix round 1, F4: the paths form's own block gathers the scents of the work orders whose where paths
        overlap the paths, its reach reads them, and its text names the task each came from."""
        self.ask("A1", layer="out", area="the platform")
        block = self.run_json("src/a.py")["paths"]
        # BK71: was assertIn, now assertNotIn: A1's layer-out has no place (its where is A1's whole ground)
        self.assertNotIn(("A1", "layer-out"), [(s["task"], s["smell"]) for s in block["scents"]])
        self.assertEqual(block["reach"]["reach"], "R1")  # BK71: was "R2", now "R1"
        text = self.scents("src/a.py").stdout.split("scents: src/a.py:", 1)[1]
        # BK71: was assertIn, now assertNotIn
        self.assertNotIn("  layer-out (from A1): points out toward the platform", text)

    def test_fix2_r2_a_task_typed_in_another_case_names_no_source_for_its_own(self):
        """fix round 2, R2: where the binding's id pattern takes both cases, a --task id typed in another case from
        its records (a1 for A1) prints its own scents with no "(from ...)"; another work order's scent still names
        its task."""
        (self.repo / ".team" / "binding.json").write_text(
            json.dumps({**TRACKED, "tracker": {**TRACKED["tracker"], "id": "^[Aa][0-9]+$"}}))
        self.backlog('- id: A1\n- ground: "src/a.py"\n\n- id: A3\n- ground: "src/a.py"\n')
        self.ask("A1", triggers=["fix-of-fix"])
        self.ask("A3", layer="out", area="the platform")
        # BK71: added, so another work order's scent is still gathered: A3's layer-out has no place (1)
        self.event("ops/events.jsonl", ts=self.stamp(), kind="andon", task="A3", andonKind="wrong-layer",
                   path="src/a.py")
        text = self.scents("--task", "a1").stdout
        self.assertIn("  fix-of-fix: points here", text)
        self.assertNotIn("(from A1)", text)
        # BK71: was "  layer-out (from A3): points out toward the platform", now A3's placed andon
        self.assertIn("  andon (from A3): points out; where src/a.py", text)


    def test_fix2_g1_the_paths_form_prints_an_importer_scent_with_no_task(self):
        """fix round 2 review, G1: the paths form's text prints an importer scent (its task is None) with no
        "(from ...)" and no error."""
        self.write("src/c.py", "import a\n")
        text = self.scents("src/a.py").stdout
        self.assertIn("  importer: points down toward src/c.py", text)
        self.assertNotIn("(from None)", text)

    def test_bk71_5_grounds_sharing_only_the_tracker_file_gather_nothing(self):
        """BK71 expected (5), the owner's blind review's probe (F1): two work orders whose grounds share only the
        tracker file; one has a layer-out ask; the other gathers nothing from it, and its reach stays R1."""
        self.backlog('- id: A1\n- ground: "src/a.py" "docs/BACKLOG.md"\n\n'
                     '- id: A2\n- ground: "src/b.py" "docs/BACKLOG.md"\n')
        self.ask("A2", layer="out", area="the platform")
        a1 = self.order("A1")
        self.assertEqual(a1["scents"], [])
        self.assertEqual(a1["reach"]["reach"], "R1", a1["reach"]["rule"])

    def test_bk71_1_a_placed_scent_on_the_ground_is_gathered(self):
        """BK71 expected (1): another work order's scent with a place of its own in this ground is gathered: an
        andon's path (a shared file, and a file under a ground folder) and a serious finding's Site file; its
        whole-ground scents are not; the paths form gathers the placed ones too."""
        self.backlog('- id: A1\n- ground: "src/a.py"\n\n- id: A2\n- ground: "src/a.py" "src/b.py"\n\n'
                     '- id: A4\n- ground: "src/many"\n')
        self.ask("A2", layer="out", area="the platform", pmCause="a PM workaround")
        self.event("ops/events.jsonl", ts=self.stamp(), kind="andon", task="A2", andonKind="wrong-layer",
                   path="src/a.py")
        self.event("ops/events.jsonl", ts=self.stamp(), kind="andon", task="A2", andonKind="unpredicted-move",
                   path="src/many/one.py")
        self.review("A2", test_door.finding("F1", "P1", "src/a.py:3"))
        got = sorted((s["task"], s["smell"], tuple(s["where"])) for s in self.order("A1")["scents"])
        self.assertEqual(got, [("A2", "andon", ("src/a.py",)), ("A2", "serious-finding", ("src/a.py",))])
        got = sorted((s["task"], s["smell"], tuple(s["where"])) for s in self.order("A4")["scents"])
        self.assertEqual(got, [("A2", "andon", ("src/many/one.py",))])
        block = self.run_json("src/a.py")["paths"]
        self.assertEqual(sorted((s["task"], s["smell"]) for s in block["scents"]),
                         [("A2", "andon"), ("A2", "serious-finding")])
    def test_bk71_1_a_look_on_the_ground_and_a_finding_with_no_site_have_no_place(self):
        """BK71 expected (1), the PM's answer 1: a look-did-not-settle whose reach falls back to its work order's
        ground (a look event with no reach) and a serious finding with no Site have no place: another work order on
        the same file gathers neither."""
        self.backlog('- id: A1\n- ground: "src/a.py"\n\n- id: A2\n- ground: "src/a.py"\n')
        self.event("ops/events.jsonl", ts=self.stamp(3), kind="look", task="A2", look="l2")
        self.review("A2", test_door.finding("F1", "P1", ""))
        self.assertEqual({s["smell"] for s in self.order("A2")["scents"]}, {"serious-finding", "look-did-not-settle"})
        self.assertEqual(self.order("A1")["scents"], [])
    def test_bk71_2_a_file_three_troubled_grounds_name_gives_one_same_file_scent(self):
        """BK71 expected (2): a tracked file under the code roots named in the ground lines of 3 or more troubled
        work orders, with different ground lines, gives one same-file scent (points here, where the file, evidence the
        work orders) to each work order whose ground holds it, and to the paths form's paths; 2 give none; a folder,
        the tracker file, a file outside the code roots and 3 identical ground lines give none. expected (3): it is
        a here scent, so the reach stays R1."""
        (self.repo / ".team" / "binding.json").write_text(  # docs a code root: only the tracker rule leaves it out
            json.dumps({**TRACKED, "records": {"codeRoots": ["src", "docs"]}}))
        for rel in ("src/s.py", "src/a.py", "src/many/one.py", "top.md", "src/d.py"):
            self.write(rel, "x = 1\n")
        common = '"src/many" "docs/BACKLOG.md" "top.md"'
        self.backlog(f'- id: A1\n- ground: "src/s.py" "src/a.py" {common}\n\n'
                     f'- id: A2\n- ground: "src/s.py" "src/a.py" "src/b.py" {common}\n\n'
                     f'- id: A3\n- ground: "src/s.py" "src/c.py" {common}\n\n'
                     '- id: A4\n- ground: "src/s.py"\n\n- id: A5\n- ground: "src/x.py"\n\n'
                     + "".join(f'- id: A{n}\n- ground: "src/d.py"\n\n' for n in (7, 8, 9)))
        for task in ("A1", "A2", "A3", "A7", "A8", "A9"):
            self.trouble(task)
        self.ask("A4", upstream="the feed")
        self.ask("A5", upstream="the feed")
        every = {o["task"]: o for o in self.run_json()["workOrders"]}

        def same(o):
            return [(s["task"], s["where"], s["points"], s["toward"]) for s in o["scents"] if s["smell"] == "same-file"]
        self.assertEqual(same(every["A4"]), [("A4", ["src/s.py"], "here", "")])
        self.assertEqual(same(every["A1"]), [("A1", ["src/s.py"], "here", "")])
        self.assertEqual(same(every["A5"]), [])
        self.assertEqual(same(every["A7"]), [])  # three identical ground lines
        self.assertEqual(every["A4"]["reach"]["reach"], "R1", every["A4"]["reach"]["rule"])
        text = self.scents("--task", "A4").stdout
        head = ("  same-file: points here; where src/s.py; the ground lines of 3 troubled work orders in the last 14 "
                "days name it: ")
        self.assertIn(head, text)
        self.assertEqual(sorted(text.split(head, 1)[1].split("\n", 1)[0].split(", ")), ["A1", "A2", "A3"])
        self.assertEqual(same(self.run_json("src/s.py")["paths"]), [(None, ["src/s.py"], "here", "")])
        self.assertEqual(same(self.run_json("src/a.py")["paths"]), [])
    def test_bk71_3_4_same_file_is_said_counted_and_the_help_names_the_replays(self):
        """BK71 expected (3): the text and --json say same-file is counted; expected (4): the help line says a run
        with no --task or paths starts one door replay per work order in the window."""
        self.assertIn("same-file is counted, as a here scent", self.run_json()["notApplied"])
        self.assertIn("same-file is counted, as a here scent", self.order("A1")["reach"]["notApplied"])
        self.assertIn("same-file is counted, as a here scent", self.scents().stdout.splitlines()[-1])
        self.assertIn("starts one door replay (bakehouse door --as-of) per work order in the window",
                      " ".join(self.scents("--help").stdout.split()))

    def test_bk71_fix1_f1_whole_ground_rounds_and_a_pathless_andon_are_not_gathered(self):
        """BK71 fix round 1, F1 (mutants R4, R7): another work order's rounds and its andon with no path sit on its
        whole ground, so a work order sharing a code file with it gathers neither."""
        self.backlog('- id: A1\n- ground: "src/a.py"\n\n- id: A2\n- ground: "src/a.py"\n')
        self.event("ops/events.jsonl", ts=self.stamp(), kind="fix-round", task="A2", round=1)
        self.event("ops/events.jsonl", ts=self.stamp(), kind="andon", task="A2", andonKind="wrong-layer")
        self.assertEqual({s["smell"] for s in self.order("A2")["scents"]}, {"rounds", "andon"})
        self.assertEqual(self.order("A1")["scents"], [])

    def test_bk71_fix1_f1_chain_signals_outside_ground_is_placed_on_its_files(self):
        """BK71 fix round 1, F1 (mutant R5): chain_signals' outside-ground sits on the files it names, so a work order
        whose ground holds one of them gathers it."""
        for rel in ("src/c.py", "src/d.py"):
            self.write(rel, "x = 1\n")
        self.backlog('- id: A2\n- ground: "src/b.py"\n\n- id: A3\n- ground: "src/c.py"\n')
        self.review("A2", "## F1 (P3): what\nSite: src/c.py:3\nOrigin: this\n\n## F2 (P3): what\nSite: src/d.py:3\n"
                          "Origin: this\n")
        self.ask("A2", upstream="the feed")
        got = [s for s in self.order("A3")["scents"] if s["smell"] == "outside-ground"]
        self.assertEqual([(s["task"], s["toward"]) for s in got], [("A2", "src/c.py, src/d.py")])

    def test_bk71_fix1_f1_a_look_with_a_reach_is_placed_on_its_reach(self):
        """BK71 fix round 1, F1 (mutant R6): a look-did-not-settle whose look event names a reach sits on that reach,
        so another work order whose ground holds it gathers it."""
        self.backlog('- id: A2\n- ground: "src/b.py"\n\n- id: A5\n- ground: "src/b.py"\n')
        self.event("ops/events.jsonl", ts=self.stamp(3), kind="look", task="A2", look="l2", reach=["src/b.py"])
        self.event("ops/events.jsonl", ts=self.stamp(1), kind="andon", task="A2", andonKind="wrong-layer",
                   path="src/b.py")
        got = sorted((s["task"], s["smell"]) for s in self.order("A5")["scents"])
        self.assertIn(("A2", "look-did-not-settle"), got)

    def test_bk71_fix1_f2_same_file_reaches_a_work_order_through_a_ground_folder(self):
        """BK71 fix round 1, F2 (mutant R1): a work order whose ground names a folder holding a same-file file gets
        that file's same-file scent."""
        (self.repo / ".team" / "binding.json").write_text(json.dumps({**TRACKED, "records": {"codeRoots": ["src"]}}))
        self.write("src/s.py", "x = 1\n")
        self.backlog('- id: A1\n- ground: "src/s.py" "src/x1.py"\n\n- id: A2\n- ground: "src/s.py" "src/x2.py"\n\n'
                     '- id: A3\n- ground: "src/s.py" "src/x3.py"\n\n- id: A4\n- ground: "src"\n')
        for task in ("A1", "A2", "A3"):
            self.trouble(task)
        self.ask("A4", upstream="the feed")
        got = [(s["task"], s["where"]) for s in self.order("A4")["scents"] if s["smell"] == "same-file"]
        self.assertEqual(got, [("A4", ["src/s.py"])])

    def test_bk71_fix1_f3_fix_rounds_make_troubled_only_inside_the_window(self):
        """BK71 fix round 1, F3 (mutants R2, R3): fix rounds of 2 or more make a work order troubled for same-file
        when they are dated inside the window; asks and run folders dated before it do not count."""
        (self.repo / ".team" / "binding.json").write_text(json.dumps({**TRACKED, "records": {"codeRoots": ["src"]}}))
        self.write("src/s.py", "x = 1\n")
        self.backlog('- id: A1\n- ground: "src/s.py" "src/x1.py"\n\n- id: A2\n- ground: "src/s.py" "src/x2.py"\n\n'
                     '- id: A3\n- ground: "src/s.py" "src/x3.py"\n\n- id: A4\n- ground: "src/s.py"\n')
        self.ask("A4", upstream="the feed")

        def same():
            return [s["where"] for s in self.order("A4")["scents"] if s["smell"] == "same-file"]
        for task in ("A1", "A2", "A3"):  # in the window by an ask; their fix rounds are 30 days old
            self.ask(task, upstream="the feed")
            self.ask(task, days_ago=30, fixRound=2)
        with self.subTest("old asks"):
            self.assertEqual(same(), [])
        for task in ("A1", "A2", "A3"):
            for name in ("findings.md", "findings-fix1.md", "findings-fix2.md"):
                self.review(task, "## F1 (P3): what\nSite: elsewhere.py:1\n", days_ago=30, file=name)
        with self.subTest("old run folders"):
            self.assertEqual(same(), [])
        for task in ("A1", "A2", "A3"):
            self.ask(task, fixRound=2)
        with self.subTest("fix rounds inside the window"):
            self.assertEqual(same(), [["src/s.py"]])


def load_tests(loader, tests, pattern):
    """Only this file's own tests: Scratch's base, test_door.Door, holds the door's tests."""
    suite = unittest.TestSuite()
    for case in [v for v in globals().values() if isinstance(v, type) and issubclass(v, Scratch) and v is not Scratch]:
        suite.addTests(case(n) for n in sorted(case.__dict__) if n.startswith("test_"))
    return suite


if __name__ == "__main__":
    unittest.main()
