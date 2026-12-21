"""BK64: the dispatch hook's checks (one test of a team dispatch, a slow locator, a personal review role).

TestTodaysVerdicts pins, before any BK64 edit, what the PreToolUse hook answers today (main 20c811d) for each kind
of dispatch: a role: dispatch, a plain name a role table lists, a plain agent type, the user's own agent; from a
bound repository, one whose binding demands no record, and one with no binding; with no line, each of the Work
order, Stop line, Record folder and Brief lines alone, and all four. The pin is the hook's whole output (verdict,
refusal words, notes, rewritten input), with one normalisation: the test's scratch folder is written <tmp>, because
it differs on every run. The table is fixtures/bk64-dispatch-pins.json.
"""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_team_roles import DecisionFixture  # noqa: E402

PINS = Path(__file__).resolve().parent / "fixtures" / "bk64-dispatch-pins.json"
# the kinds of dispatch: role: dispatches (a run-record role, and one without), a plain name the shipped table lists
# (the plugin's agent only), the user's own agent of a listed name, two plain agent types, the user's own agent
KINDS = ("role:reviewer", "role:architect", "reviewer", "architect", "general-purpose", "Explore", "my-own")
REPOS = ("bound", "no-record", "unbound")
LINES = {
    "wo": "Work order T7: x",
    "stop": "Stop line: 90,000",
    "record": "Record folder: ~/repo/records/2026-01-03-T7-x/",
    "brief": "Brief: ~/brief.md",
}
SETS = {"none": (), "wo": ("wo",), "stop": ("stop",), "record": ("record",), "brief": ("brief",),
        "all": ("wo", "stop", "record", "brief")}


class PinFixture(DecisionFixture):
    """The cases of the pin table, each run through the hook as DecisionFixture.decide runs it."""

    def setUp(self):
        super().setUp()
        self.install("my-own")
        (self.home / "brief.md").write_text("Brief for T7.\n")

    def bind(self, repo):
        """The cwd for repo, its binding written: bound demands a record (owned, a reviews folder); no-record demands
        none (owned false, no reviews); unbound is the repository `ws`, which has no team, beside the bound repo
        (the Record folder line names a folder in the bound repo's reviews folder)."""
        if repo in ("bound", "unbound"):
            self.bpath.write_text(json.dumps({"owned": True, "reviews": "records/", "tracker": {"id": "^T[0-9]+$"}}))
        elif repo == "no-record":
            self.bpath.write_text(json.dumps({"owned": False, "tracker": {"id": "^T[0-9]+$"}}))
        return self.ws if repo == "unbound" else self.repo

    def output(self, st, prompt, cwd):
        """The hook's whole stdout for one dispatch, the scratch folder written <tmp>."""
        d = {"hook_event_name": "PreToolUse", "tool_name": "Agent", "cwd": str(cwd),
             "tool_input": {"subagent_type": st, "description": "x", "prompt": prompt}}
        p = subprocess.run(["python3", str(self.hook)], input=json.dumps(d), capture_output=True, text=True,
                           env=self.env(), check=False)
        self.assertEqual(p.stderr, "")
        t = str(Path(self.tmp.name).resolve())
        out = p.stdout.replace(t, "<tmp>")
        return out.replace(t[len("/private"):], "<tmp>") if t.startswith("/private/") else out

    def cases(self, repo):
        """(key, subagent_type, prompt) for each case from repo."""
        for st in KINDS:
            for name, lines in SETS.items():
                yield f"{repo} | {st} | {name}", st, "\n".join(["Review T7."] + [LINES[x] for x in lines]) + "\n"

    def observed(self, repo):
        cwd = self.bind(repo)
        return {k: self.output(st, prompt, cwd) for k, st, prompt in self.cases(repo)}


class TestTodaysVerdicts(PinFixture):
    """(T) BK64's first part: today's verdicts, refusal words and notes, one test per kind of repository."""

    def check(self, repo):
        pins = json.loads(PINS.read_text())
        got = self.observed(repo)
        self.assertEqual(sorted(got), sorted(k for k in pins if k.startswith(f"{repo} | ")))
        for k, out in got.items():
            with self.subTest(case=k):
                self.assertEqual(out, pins[k])

    def test_from_a_bound_repository(self):
        self.check("bound")

    def test_from_a_repository_whose_binding_demands_no_record(self):
        self.check("no-record")

    def test_from_a_repository_with_no_binding(self):
        self.check("unbound")


class TestAPersonalRunRecordRole(PinFixture):
    """(62) a run-record role from the owner's own (personal) table, dispatched with no Record folder line: refused
    where a Record folder line can be decided (a bound repository, one whose binding demands no record too), with
    today's BK60 words; from a repository with no binding, as today (no line can be placed there, BACKLOG 70)."""

    BRIEF = "Review T7.\nStop line: 90,000\n"

    def setUp(self):
        super().setUp()
        self.personal({"architect": {"providers": ["architect"], "run_record": True}})

    def test_refused_from_a_bound_repository_whose_binding_demands_no_record(self):
        cwd = self.bind("no-record")
        for st in ("role:architect", "architect"):
            with self.subTest(st=st):
                got, why = self.decide(st, self.BRIEF, cwd)
                self.assertEqual(got, "DENY")
                self.assertTrue(why.startswith(
                    "bakehouse agent-roles: the stop check reads this agent's record folder from its brief's "
                    "`Record folder:` line, decided now, at dispatch: the brief has no line labelled as a record "
                    "folder. Write one line, the full path of a folder under the records runs/ folder, "), why)

    def test_from_a_repository_with_no_binding_it_goes_ahead_as_today(self):
        cwd = self.bind("unbound")
        for st in ("role:architect", "architect"):
            with self.subTest(st=st):
                self.assertEqual(self.decide(st, self.BRIEF, cwd)[0], "ok")


class TestTheFivePlacesReadOneTest(PinFixture):
    """(60) the five places that decide which lines a team dispatch must carry read the one test, dispatch_parts:
    the setup-problem pass, the record-folder refusal, the Stop line refusal, the Stop line note and the brief note.
    The hook is loaded in this process, its dispatch_parts replaced by one that records which place called it and
    which parts that place read; one dispatch is driven through each place."""

    def setUp(self):
        super().setUp()
        self.bind("bound")
        spec = importlib.util.spec_from_file_location("agent_roles_bk64_60", self.hook)
        self.mod = importlib.util.module_from_spec(spec)
        patched = mock.patch.dict(os.environ, self.env(), clear=True)
        patched.start()
        self.addCleanup(patched.stop)
        spec.loader.exec_module(self.mod)
        self.reads = []
        real, reads = self.mod.dispatch_parts, self.reads

        class Seen:
            def __init__(self, parts, place):
                self.parts, self.place = parts, place

            def __getattr__(self, name):
                reads.append((self.place, name))
                return getattr(self.parts, name)

        def recording(d, agent=None):
            return Seen(real(d, agent), sys._getframe(1).f_code.co_name)

        self.mod.dispatch_parts = recording

    def d(self, st, prompt):
        return {"hook_event_name": "PreToolUse", "tool_name": "Agent", "cwd": str(self.repo),
                "tool_input": {"subagent_type": st, "description": "x", "prompt": prompt}}

    def test_each_place_reads_dispatch_parts(self):
        mod = self.mod
        # the setup-problem pass: a binding that needs setup, for a dispatch that is not the team's
        with mock.patch.object(mod, "pre_tool_use", side_effect=mod.Unreadable(mod.team_roles.SetupProblem("s"))):
            self.assertIsNone(mod.on_pre_tool_use(self.d("Explore", "Review T7.\n")))
        # the record-folder refusal: a run-record role with no Record folder line
        out = mod.pre_tool_use(self.d("role:reviewer", "Review T7.\nStop line: 90,000\n"))
        self.assertIn("no line labelled as a record folder", out["hookSpecificOutput"]["permissionDecisionReason"])
        # the Stop line refusal: a brief with a Work order line and no Stop line
        out = mod.pre_tool_use(self.d("role:architect", "Review T7.\nWork order T7: x\n"))
        self.assertIn("has no Stop line", out["hookSpecificOutput"]["permissionDecisionReason"])
        # the Stop line note: a team dispatch with no Stop line and no brief
        self.assertIn("has no Stop line", mod.stop_room_note(self.d("role:architect", "Review T7.\n")))
        # the brief note: a brief with no must-not line
        self.assertIn("no must-not line", mod.brief_note(self.d("role:architect", "Review T7.\nWork order T7: x\n")))
        self.assertEqual(self.reads, [
            ("on_pre_tool_use", "team"),
            ("pre_tool_use", "run_record"), ("pre_tool_use", "personal"),
            ("pre_tool_use", "run_record"), ("pre_tool_use", "brief_marked"),
            ("stop_room_note", "bound_team"),
            ("brief_note", "brief_marked"),
        ])


class TestTheLocatorAsksTheRecordsTopOnce(DecisionFixture):
    """(61) locator.find asks git for the records worktree's top folder once, not twice; its answer is the same."""

    def test_find_answers_as_before_with_one_fewer_call(self):
        import locator
        self.bpath.write_text(json.dumps({"owned": True, "tracker": {"id": "^T[0-9]+$"}}))  # records mode
        calls = Path(self.tmp.name) / "calls"
        calls.write_text("")
        self.slow_git(f"echo x >> {calls}")
        with mock.patch.dict(os.environ, self.env(), clear=True):
            got = locator.find(self.repo, {})
        self.assertEqual(got, locator.Project(root=self.repo, team=self.repo / ".team", records=self.records))
        # 3 before BK64: the project's top folder, then the records worktree's twice
        self.assertEqual(len(calls.read_text().splitlines()), 2)


class TestTheCallsBeforeTheVerdict(DecisionFixture):
    """(61) git --show-toplevel calls before the verdict (on_pre_tool_use, in process) for a role:change:reviewer
    with a one-line Record folder line, fast git: 12 and 18 before BK64, tree and records mode."""

    def count(self, record_folder):
        calls = Path(self.tmp.name) / "calls"
        calls.write_text("")
        self.slow_git(f"echo x >> {calls}")
        spec = importlib.util.spec_from_file_location("agent_roles_bk64_61", self.hook)
        mod = importlib.util.module_from_spec(spec)
        prompt = f"Review T7.\nWork order T7: x\nStop line: 90,000\nRecord folder: {record_folder}/\n"
        with mock.patch.dict(os.environ, self.env(), clear=True):
            spec.loader.exec_module(mod)
            out = mod.on_pre_tool_use({"hook_event_name": "PreToolUse", "tool_name": "Agent", "cwd": str(self.repo),
                                       "tool_input": {"subagent_type": "role:change:reviewer", "description": "x",
                                                      "prompt": prompt}})
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "allow")
        return len(calls.read_text().splitlines())

    def test_tree_mode(self):
        self.assertEqual(self.count(self.rf), 7)

    def test_records_mode(self):
        self.bpath.write_text(json.dumps({"owned": True, "tracker": {"id": "^T[0-9]+$"}}))
        self.assertEqual(self.count(f"{self.records}/runs/2026-12-20-T7-step1-review"), 13)


EXTRA = Path(__file__).resolve().parent / "fixtures" / "bk64-dispatch-pins-extra.json"
# owner's personal tables: a run-record role of its own, and one overriding the shipped reviewer
TABLES = {"arch-rr": {"architect": {"providers": ["architect"], "run_record": True}},
          "rev-rr": {"reviewer": {"providers": ["reviewer"], "run_record": True}}}


class TestOtherKinds(PinFixture):
    """(T, fix round 1, the review's F4) kinds the first table does not hold, which 60's Dispatch also reads: a
    dispatching agent's agent_type, a prompt that is not text, a tool other than Agent, the owner's personal table,
    and a binding that cannot be read. The pin is the hook's whole stdout and stderr, the scratch folder written
    <tmp>; fixtures/bk64-dispatch-pins-extra.json. Every case equals main 20c811d's output except the personal
    run-record ones from a repository whose binding demands no record: 62's case, now refused."""

    def run_d(self, d):
        p = subprocess.run(["python3", str(self.hook)], input=json.dumps(d), capture_output=True, text=True,
                           env=self.env(), check=False)
        t = str(Path(self.tmp.name).resolve())
        out = (p.stdout + "|stderr|" + p.stderr).replace(t, "<tmp>")
        return out.replace(t[len("/private"):], "<tmp>") if t.startswith("/private/") else out

    def d(self, st, prompt, cwd, **extra):
        d = {"hook_event_name": "PreToolUse", "tool_name": "Agent", "cwd": str(cwd),
             "tool_input": {"subagent_type": st, "description": "x", "prompt": prompt}}
        d.update(extra)
        return d

    def observed_other(self):
        res, wo = {}, "Review T7.\nWork order T7: x\n"
        cwd = self.bind("bound")
        for st in ("Explore", "reviewer", "role:reviewer"):
            for at in ("reviewer", "architect"):
                for pn, prompt in (("none", "Review T7.\n"), ("wo", wo)):
                    res[f"agent_type | {st} | {at} | {pn}"] = self.run_d(self.d(st, prompt, cwd, agent_type=at))
        for st in ("reviewer", "role:reviewer"):
            for pv in (None, ["Work order T7: x"], 5):
                res[f"prompt | {st} | {pv!r}"] = self.run_d(self.d(st, pv, cwd))
            res[f"tool Task | {st}"] = self.run_d(self.d(st, wo, cwd, tool_name="Task"))
        for repo in REPOS:
            cwd = self.bind(repo)
            for name, table in TABLES.items():
                self.personal(table)
                for st in ("architect", "role:architect", "reviewer"):
                    res[f"personal {name} | {repo} | {st}"] = self.run_d(
                        self.d(st, "Review T7.\nStop line: 90,000\n", cwd))
            self.personal({})
        for bname in ("bad json", "records with no worktree"):
            if bname == "bad json":
                self.bpath.write_text("{bad")
            else:
                self.bpath.write_text(json.dumps({"owned": True, "tracker": {"id": "^T[0-9]+$"}}))
                shutil.rmtree(self.records, ignore_errors=True)
            for st in ("Explore", "reviewer", "role:reviewer"):
                for pn, prompt in (("none", "Review T7.\n"), ("wo", wo)):
                    res[f"binding {bname} | {st} | {pn}"] = self.run_d(self.d(st, prompt, self.repo))
        return res

    def test_other_kinds_as_pinned(self):
        pins = json.loads(EXTRA.read_text())
        got = self.observed_other()
        self.assertEqual(sorted(got), sorted(pins))
        for k, out in got.items():
            with self.subTest(case=k):
                self.assertEqual(out, pins[k])

def load_tests(loader, tests, pattern):
    # only this file's classes: DecisionFixture's own module holds the harness's tests
    suite = unittest.TestSuite()
    for cls in (TestTodaysVerdicts, TestAPersonalRunRecordRole, TestTheFivePlacesReadOneTest,
                TestTheLocatorAsksTheRecordsTopOnce, TestTheCallsBeforeTheVerdict, TestOtherKinds):
        suite.addTests(loader.loadTestsFromTestCase(cls))
    return suite
