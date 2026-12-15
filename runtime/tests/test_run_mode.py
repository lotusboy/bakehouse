"""BK39 (1), (2): `bakehouse mode` (runtime/run_mode.py). The mode is set only by the owner, with a decision the
decision ledger holds an owner's answer for; it lives in the records worktree's modes/; the stock profile ships in
runtime/run-modes.json and a project's own in .team/run-modes.json; a profile that makes a floor item a dial is
refused. The machine tool's tests that still apply are carried over (marked "carried").
Standard library only; every test builds scratch repositories in a temporary folder.
"""

import json
import sys
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))
sys.path.insert(0, str(TESTS.parent))
import run_mode  # noqa: E402
import test_run_folders as rf  # noqa: E402

DID = "d20261210-aaaaaa"
STOCK = json.loads(run_mode.STOCK.read_text())


def profile():
    return json.loads(json.dumps(STOCK))


class ModeProject(rf.Project):
    """A records-mode project (test_run_folders.Project) with a decision ledger and the mode commands."""

    def decide(self, did=DID, answer="yes", assumed=False, autonomous=False, mode="fast", approves=True,
               backfilled=False, later=None, reversed_=False, option=None):
        """An ask of did whose approving option names mode and, unless answer is None, its answer ("yes": that
        option; else the choice as given), in the records worktree's decision ledger. later: a second answer, three
        minutes on; reversed_: a reversed outcome after them."""
        f = self.records / "decisions" / "ledger.jsonl"
        f.parent.mkdir(parents=True, exist_ok=True)
        opt = option or f"{mode} mode"
        rows = [{"kind": "ask", "id": did, "ts": "2026-12-10T18:13:00+00:00", "category": "process",
                 "question": f"{mode} mode?", "options": [opt, "stay as is"], "recommendation": opt,
                 "confidence": 0.9, "autonomous": autonomous, **({"approves": opt} if approves else {})}]
        if answer is not None:
            rows.append({"kind": "answer", "id": did, "ts": "2026-12-10T18:17:00+00:00",
                         "choice": opt if answer == "yes" else answer, "agreed": True,
                         **({"assumed": True} if assumed else {}), **({"backfilled": True} if backfilled else {})})
        if later is not None:
            rows.append({"kind": "answer", "id": did, "ts": "2026-12-10T18:20:00+00:00", "choice": later,
                         "agreed": False})
        if reversed_:
            rows.append({"kind": "outcome", "id": did, "ts": "2026-12-11T09:00:00+00:00", "verdict": "reversed",
                         "by": "owner"})
        with f.open("a") as fh:
            fh.writelines(json.dumps(r) + "\n" for r in rows)

    def mode(self, *args, env=None):
        return self.bakehouse("mode", *args, env=env)

    def set_mode(self, mode="fast", did=DID, answer="yes"):
        self.decide(did, answer, mode=mode)
        rc, out = self.mode("set", mode, "--decision", did)
        self.assertEqual(rc, 0, out)

    def modes_dir(self):
        return self.records / "modes"

    def switches(self):
        f = self.modes_dir() / "events.jsonl"
        return [json.loads(x) for x in f.read_text().splitlines()] if f.exists() else []

    def own_profile(self, data):
        (self.repo / ".team" / "run-modes.json").write_text(json.dumps(data))


class Profile(unittest.TestCase):
    def test_stock_is_sound(self):  # carried: test_stock_is_sound
        self.assertEqual(run_mode.validate(profile()), [])
        self.assertEqual(sorted(STOCK["modes"]), sorted(run_mode.MODES))
        for d, v in STOCK["dials"].items():
            self.assertEqual(STOCK["modes"]["full"]["levels"][d], v["levels"][-1], d)
        self.assertEqual(STOCK["modes"]["fast"]["levels"]["predictions"], "off")
        self.assertEqual([STOCK["modes"][m]["levels"]["predictions"] for m in ("normal", "full")], ["sealed"] * 2)
        # bakehouse's own fast (d20261210-bbda92): predictions off, the two-pass reviewer kept
        self.assertEqual(STOCK["modes"]["fast"]["levels"]["reviewer"], "two_pass")

    def test_every_mode_maps_every_dial(self):  # carried
        p = profile()
        del p["modes"]["normal"]["levels"]["mutants"]
        self.assertTrue(any("does not map dial mutants" in b for b in run_mode.validate(p)))
        p = profile()
        p["modes"]["full"]["levels"]["reviewer"] = "three_pass"
        self.assertTrue(any("no level 'three_pass'" in b for b in run_mode.validate(p)))
        p = profile()
        p["modes"]["full"]["levels"]["ghost"] = "on"
        self.assertTrue(any("unknown dial ghost" in b for b in run_mode.validate(p)))
        p = profile()
        del p["modes"]["full"]
        self.assertTrue(run_mode.validate(p))
        p = profile()
        p["modes"]["quick"] = p["modes"]["fast"]
        self.assertTrue(run_mode.validate(p))

    def test_no_floor_item_is_a_stock_dial(self):  # carried: test_no_floors_no_gate_copies
        self.assertEqual(run_mode.floor_problems(STOCK), [])
        self.assertFalse({"door", "no_push", "stop_lines", "reviewer_before_merge", "stop_line_headroom"}
                         & set(STOCK["dials"]))

    def test_a_floor_item_as_a_dial_is_refused(self):
        for name in ("door", "decision_ledger", "spend_waves", "stop_lines", "stop_line_headroom", "Stop-Line",
                     "no_push", "push", "reviewer_before_merge", "review", "suite_at_merge", "merge_gate", "suite_runs"):
            with self.subTest(dial=name):
                p = profile()
                p["dials"][name] = {"levels": ["off", "on"]}
                for m in run_mode.MODES:
                    p["modes"][m]["levels"][name] = "off"
                bad = run_mode.validate(p)
                self.assertTrue(any("floor" in b and name in b for b in bad), bad)

    def test_a_reviewer_or_whole_suite_level_below_the_floor_is_refused(self):
        for dial, low in (("reviewer", "none"), ("reviewer", "off"), ("whole_suite", "never"), ("whole_suite", "off")):
            with self.subTest(dial=dial, level=low):
                p = profile()
                p["dials"][dial]["levels"] = [low] + p["dials"][dial]["levels"]
                p["modes"]["fast"]["levels"][dial] = low
                bad = run_mode.validate(p)
                self.assertTrue(any(dial in b and low in b and "floor" in b for b in bad), bad)

    def test_fewer_reviewer_levels_are_not_a_floor_problem(self):
        p = profile()
        p["dials"]["reviewer"]["levels"] = ["two_pass", "two_pass_checkers"]
        self.assertEqual(run_mode.validate(p), [])


class Command(ModeProject):
    def test_set_refuses_an_id_with_no_owners_answer(self):
        cases = (("not in the decision ledger", None), ("has no answer", dict(answer=None)),
                 ("decided autonomously", dict(autonomous=True)), ("assumed yes", dict(assumed=True)))
        for i, (why, how) in enumerate(cases):
            with self.subTest(why=why):
                did = f"d20261210-00000{i}"
                if how is not None:
                    self.decide(did, **how)
                rc, out = self.mode("set", "fast", "--decision", did)
                self.assertEqual(rc, 1, out)
                self.assertIn("refused", out)
                self.assertIn(why, out)
        self.assertFalse(self.modes_dir().exists())

    def test_set_refuses_a_decision_that_does_not_approve_the_mode(self):  # BK39 review F1
        cases = (("not the approving option", dict(answer="stay as is")),
                 ("not the approving option", dict(later="stay as is")),
                 ("without --approves", dict(approves=False)),
                 ("does not name the mode fast", dict(mode="normal")),
                 ("backfilled", dict(backfilled=True)),
                 ("reversed", dict(reversed_=True)))
        for i, (why, how) in enumerate(cases):
            with self.subTest(why=why, how=how):
                did = f"d20261210-10000{i}"
                self.decide(did, **how)
                rc, out = self.mode("set", "fast", "--decision", did)
                self.assertEqual(rc, 1, out)
                self.assertIn(why, out)
        self.assertFalse(self.modes_dir().exists())

    def test_a_hand_written_mode_whose_decision_said_no_is_not_in_force(self):  # BK39 review F1
        self.decide(DID, answer="stay as is")
        self.modes_dir().mkdir()
        (self.modes_dir() / "current.json").write_text(json.dumps({"mode": "fast", "by": "owner", "decision": DID}))
        project = rf.locator.find(self.repo, env={})
        off, why = run_mode.predictions_off(project)
        self.assertIsNone(off)
        self.assertIn("not the approving option", why)
        self.assertEqual(run_mode.in_force(None)[0], None)  # F7: never raises

    def test_a_projects_profile_cannot_lower_normal_or_full(self):  # BK39 review F3
        for mode, dial, level in (("normal", "predictions", "off"), ("full", "reviewer", "diff_scoped")):
            with self.subTest(mode=mode, dial=dial):
                self.own_profile({"modes": {mode: {"levels": {dial: level}}}})
                did = f"d20261210-2{mode[:5]:0<5}"
                self.decide(did, mode=mode)
                rc, out = self.mode("set", mode, "--decision", did)
                self.assertEqual(rc, 1, out)
                self.assertIn(f"mode {mode}: dial {dial}", out)
                self.assertIn("below the stock", out)

    def test_an_approving_option_that_names_another_mode_too_approves_neither(self):  # BK39 fix2 (blind NOTE)
        self.decide(DID, option="B: stay normal, not fast")
        for mode in ("fast", "normal"):
            with self.subTest(mode=mode):
                rc, out = self.mode("set", mode, "--decision", DID)
                self.assertEqual(rc, 1, out)
                self.assertIn("names more than one mode", out)
        self.assertFalse(self.modes_dir().exists())

    def test_a_projects_profile_cannot_lower_normal_by_reordering_a_dials_levels(self):  # BK39 fix2 (blind F1)
        self.own_profile({"dials": {"predictions": {"levels": ["sealed", "shadow", "off"]}},
                          "modes": {"normal": {"levels": {"predictions": "off"}},
                                    "full": {"levels": {"predictions": "off"}}}})
        self.decide(DID, mode="normal")
        rc, out = self.mode("set", "normal", "--decision", DID)
        self.assertEqual(rc, 1, out)
        self.assertIn("mode normal: dial predictions is off, below the stock profile's sealed", out)

    def test_set_needs_a_decision(self):  # carried: test_set_needs_decision_and_why (--why is optional here)
        rc, out = self.mode("set", "fast")
        self.assertEqual(rc, 2, out)
        rc, out = self.mode("set", "fast", "--decision", "  ")
        self.assertEqual(rc, 1, out)
        rc, out = self.mode("set", "quick", "--decision", DID)
        self.assertEqual(rc, 2, out)
        self.assertFalse(self.modes_dir().exists())

    def test_set_writes_one_switch_and_show_prints_one_line(self):  # carried: test_set_writes_one_switch
        self.set_mode("fast")
        cur = json.loads((self.modes_dir() / "current.json").read_text())
        self.assertEqual((cur["mode"], cur["by"], cur["decision"]), ("fast", "owner", DID))
        (ev,) = self.switches()
        self.assertEqual((ev["event"], ev["from"], ev["to"], ev["decision"]), ("switch", None, "fast", DID))
        rc, show = self.mode("show")
        self.assertEqual(rc, 0, show)
        self.assertEqual(len(show.strip().splitlines()), 1, show)
        for word in ("Running mode: fast", "owner", DID, "predictions off", "reviewer two_pass", "whole_suite merge",
                     "the door", "no push"):
            self.assertIn(word, show)
        self.decide("d20261210-bbbbbb", mode="normal")
        rc, out = self.mode("set", "normal", "--decision", "d20261210-bbbbbb", "--why", "owner: back to normal")
        self.assertEqual(rc, 0, out)
        self.assertIn("fast -> normal", out)
        self.assertEqual([(e["from"], e["to"]) for e in self.switches()], [(None, "fast"), ("fast", "normal")])
        self.assertIn("predictions sealed", self.mode("show")[1])

    def test_show_never_fails(self):  # carried
        rc, out = self.mode("show")
        self.assertEqual(rc, 0, out)
        self.assertIn("not set", out)
        self.modes_dir().mkdir()
        (self.modes_dir() / "current.json").write_text("{")
        rc, out = self.mode("show")
        self.assertEqual(rc, 0, out)
        self.assertIn("not in force", out)

    def test_a_hand_written_mode_with_an_unanswered_decision_is_not_in_force(self):
        self.modes_dir().mkdir()
        (self.modes_dir() / "current.json").write_text(json.dumps({"mode": "fast", "by": "owner", "decision": DID}))
        project = rf.locator.find(self.repo, env={})
        self.assertEqual(run_mode.predictions_off(project)[0], None)
        self.assertIn("not in the decision ledger", run_mode.predictions_off(project)[1])
        self.decide(DID)
        self.assertEqual(run_mode.predictions_off(project)[0]["mode"], "fast")

    def test_a_projects_own_profile_merges_over_the_stock_one(self):
        self.own_profile({"modes": {"fast": {"levels": {"reviewer": "diff_scoped"}}}})
        self.set_mode("fast")
        self.assertIn("reviewer diff_scoped", self.mode("show")[1])
        self.own_profile({"modes": {"fast": {"levels": {"predictions": "sealed"}}}})
        project = rf.locator.find(self.repo, env={})
        self.assertEqual(run_mode.predictions_off(project), (None, None))

    def test_a_projects_profile_with_a_floor_dial_refuses_set_and_lowers_nothing(self):  # carried: bad profile
        self.set_mode("fast")
        self.own_profile({"dials": {"stop_line_headroom": {"levels": ["1.25", "1.5"]}},
                          "modes": {m: {"levels": {"stop_line_headroom": "1.5"}} for m in run_mode.MODES}})
        self.decide("d20261210-cccccc")
        rc, out = self.mode("set", "fast", "--decision", "d20261210-cccccc")
        self.assertEqual(rc, 1, out)
        self.assertIn("stop_line_headroom", out)
        self.assertEqual(len(self.switches()), 1)
        project = rf.locator.find(self.repo, env={})
        off, why = run_mode.predictions_off(project)
        self.assertIsNone(off)
        self.assertIn("floor", why)
        self.assertIn("not in force", self.mode("show")[1])

    def test_no_team_is_exit_3(self):
        rc, out = self.mode("show", "--repo", str(self.t / "home"))
        self.assertEqual(rc, 3, out)


if __name__ == "__main__":
    unittest.main()
