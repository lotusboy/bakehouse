"""BK68: a fix round and an andon are each one event in the ops ledger. Standard library only.

TestPins holds what must not move (written first, passing on 22fd33a): an ask that opens no fix round and names no
andon writes the decision row it wrote before and no ops event; a fix-round ask's decision row is unchanged; every
existing ops event kind keeps its keys. rounds() over the real records is pinned by the record folder's driver
table (drivers/rounds_table.py), not here. Every test writes to a scratch project, never to a real ledger."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_gate_events as tge  # noqa: E402  (by module: a class imported by name would run its tests here too)

KEYS = ["ts", "role", "kind", "task", "purpose", "model", "effort", "count", "tokens", "durationS", "outcome", "note",
        "commit"]
UPSTREAM = ["--upstream", "the extract step hands over merged cells"]
CHANGE = ["--layer", "in", "--owners", "1", "--area", "reader"]


class Project(tge.Scratch):
    def decision(self, *args, env=None):
        return self.run_([str(self.rt / "decision.sh"), *args], env=env)

    def ask(self, *extra, did=None, q="Go on?", env=None):
        args = ["ask", "--category", "spend", "--question", q, "--option", "yes", "--option", "no",
                "--recommendation", "yes", "--confidence", "0.9", "--evidence-kind", "measured", "--evidence", "x"]
        return self.decision(*args, *(["--id", did] if did else []), *extra, env=env)

    def asks(self):
        p = self.records / "decisions" / "ledger.jsonl"
        return [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []


class TestPins(Project):
    def test_an_ask_with_no_fix_round_and_no_andon_writes_todays_rows(self):
        p = self.ask("--task", "T1", did="d20260102-aaaaaa")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(self.asks(), [{
            "kind": "ask", "id": "d20260102-aaaaaa", "ts": "2026-01-02T12:00:00+00:00", "stream": "work",
            "project": None, "category": "spend", "question": "Go on?", "options": ["yes", "no"],
            "recommendation": "yes", "confidence": 0.9, "evidence": {"kind": "measured", "pointer": "x"},
            "blind": False, "autonomous": False, "questionsRef": None, "read": None, "task": "T1", "fixRound": None,
            "rechecked": None, "upstream": None, "steppedBack": None, "pmCause": None, "recheck": False,
            "change": False, "layer": None, "owners": None, "area": None, "architectOption": None, "triggers": [],
            "backfilled": True}])
        self.assertEqual(self.events(), [])

    def test_a_fix_round_asks_decision_row_is_unchanged(self):
        p = self.ask("--task", "T1", "--fix-round", "1", *UPSTREAM, *CHANGE, did="d20260102-bbbbbb")
        self.assertEqual(p.returncode, 0, p.stderr)
        (row,) = self.asks()
        self.assertEqual(list(row), [
            "kind", "id", "ts", "stream", "project", "category", "question", "options", "recommendation",
            "confidence", "evidence", "blind", "autonomous", "questionsRef", "read", "task", "fixRound", "rechecked",
            "upstream", "steppedBack", "pmCause", "recheck", "change", "layer", "owners", "area", "architectOption",
            "triggers", "backfilled"])
        self.assertEqual((row["fixRound"], row["change"], row["upstream"]), (1, True, UPSTREAM[1]))
        self.assertEqual([e for e in self.events() if e["kind"] != "fix-round"], [])

    def test_every_existing_kind_keeps_its_keys(self):
        for kind in ("agent-run", "fan-out", "loop", "handshake", "diagnosis", "decision-asked", "decision-answered",
                     "status-run", "session-start", "session-end", "work-order-closed", "note"):
            with self.subTest(kind=kind):
                p = self.run_([str(self.rt / "ops-event.sh"), kind, "T1", "a purpose"])
                self.assertEqual(p.returncode, 0, p.stderr)
                self.assertEqual(list(json.loads(p.stdout)), KEYS)
        p = self.run_([str(self.rt / "ops-event.sh"), "gate-refused", "T1", "x", "-", "-", "-", "-", "-", "refused",
                       "n", "decision:category"])
        self.assertEqual(list(json.loads(p.stdout)), KEYS + ["gate"])
        p = self.run_([str(self.rt / "ops-event.sh"), "door", "T1", "door", "-", "-", "-", "-", "-", "fast", "r"],
                      env={"OPS_TS": "2026-01-02T12:00:00+00:00"})
        self.assertEqual((p.returncode, p.stderr.strip()),
                         (1, "ops-event: a door event is stamped now: OPS_TS cannot back-date one"))
        self.assertEqual([e["kind"] for e in self.events()][-1], "gate-refused")


class TestFixRoundEvent(Project):
    def fix(self, n, *extra, did=None, env=None):
        return self.ask("--task", "T1", "--fix-round", str(n), *UPSTREAM, *CHANGE, *extra, did=did, env=env)

    def rounds_events(self):
        return [e for e in self.events() if e["kind"] == "fix-round"]

    def records_mode(self):
        """BK68 fix round 1 (F1): the binding in records mode (run folders under runs/ in the records worktree)."""
        b = {k: v for k, v in self.binding.items() if k != "reviews"}
        (self.work / ".team" / "binding.json").write_text(json.dumps(dict(b, runs="records")))

    def test_a_fix_round_ask_writes_one_fix_round_event(self):
        self.records_mode()  # fix round 1 (F1): a records file is taken in records mode only
        found = self.records / "runs" / "2026-01-02-T1-step1-review" / "findings.md"
        found.parent.mkdir(parents=True)
        found.write_text("# findings\n")
        p = self.fix(1, "--opener", "owner-blind-review", "--findings", str(found), did="d20260102-cccccc")
        self.assertEqual(p.returncode, 0, p.stderr)
        (ev,) = self.rounds_events()
        self.assertEqual(list(ev), KEYS + ["round", "ask", "opener", "findings"])
        self.assertEqual(
            {k: ev[k] for k in ("ts", "kind", "task", "purpose", "note", "round", "ask", "opener", "findings")},
            {"ts": "2026-01-02T12:00:00+00:00", "kind": "fix-round", "task": "T1", "purpose": "fix round 1",
             "note": "backfilled from decisions d20260102-cccccc", "round": 1, "ask": "d20260102-cccccc",
             "opener": "owner-blind-review", "findings": "runs/2026-01-02-T1-step1-review/findings.md"})

    def test_findings_is_stored_relative_to_the_records_in_records_mode(self):
        """BK68 fix round 1 (F1): one root, the records worktree in records mode; a typed path is read first."""
        self.records_mode()
        found = self.records / "runs" / "2026-01-02-T1-step1-review" / "findings.md"
        found.parent.mkdir(parents=True)
        found.write_text("# findings\n")
        p = self.fix(1, "--findings", str(found.parent / ".." / found.parent.name / "findings.md"))
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(self.rounds_events()[0]["findings"], "runs/2026-01-02-T1-step1-review/findings.md")

    def test_a_findings_file_in_the_repository_is_refused_in_records_mode(self):
        """BK68 fix round 1 (F1): a file outside the root that holds the run folders is refused, and nothing is
        written but the refusal."""
        self.records_mode()
        p = self.fix(1, "--findings", str(self.work / ".team" / "binding.json"))
        self.assertEqual(p.returncode, 1)
        self.assertIn("where this project keeps its run folders", p.stderr)
        self.assertEqual(self.refusals()[-1]["gate"], "decision:findings")
        self.assertEqual((self.asks(), self.rounds_events()), ([], []))

    def test_in_tree_mode_findings_is_relative_to_the_repository(self):
        """BK68 fix round 1 (F1): tree mode's root is the repository."""
        found = self.work / "notes" / "findings.md"
        found.parent.mkdir()
        found.write_text("# findings\n")
        p = self.fix(1, "--findings", str(found))
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(self.rounds_events()[0]["findings"], "notes/findings.md")

    def test_a_live_ask_is_stamped_now_and_unknown_fields_are_null(self):
        p = self.fix(1, did="d20260102-dddddd", env={"DECISION_NOW": ""})
        self.assertEqual(p.returncode, 0, p.stderr)
        (ev,) = self.rounds_events()
        self.assertEqual((ev["note"], ev["opener"], ev["findings"], ev["round"]), (None, None, None, 1))
        self.assertEqual(ev["ts"][:4], self.asks()[0]["ts"][:4])
        self.assertNotIn("backfilled", self.asks()[0])

    def test_a_live_ask_ignores_the_shells_ops_ts_and_ops_commit(self):
        """BK68 fix round 1 (F3): a parent shell's OPS_TS and OPS_COMMIT never reach the event (M6)."""
        p = self.fix(1, did="d20260102-ffffff",
                     env={"DECISION_NOW": "", "OPS_TS": "2020-01-01T00:00:00+00:00", "OPS_COMMIT": "deadbee"})
        self.assertEqual(p.returncode, 0, p.stderr)
        (ev,) = self.rounds_events()
        self.assertEqual(ev["ts"][:4], self.asks()[0]["ts"][:4])
        self.assertNotEqual(ev["ts"][:4], "2020")
        self.assertNotEqual(ev["commit"], "deadbee")

    def test_a_question_inside_a_round_writes_no_event(self):
        self.assertEqual(self.fix(1).returncode, 0)
        self.assertEqual(self.ask("--task", "T1").returncode, 0)
        self.assertEqual(len(self.rounds_events()), 1)

    def test_a_backfilled_round_with_no_task_writes_the_ask_and_no_event(self):
        p = self.ask("--fix-round", "1", *UPSTREAM, *CHANGE, did="d20260102-eeeeee", env={"DECISION_BACKFILL": "1"})
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual([e.get("fixRound") for e in self.asks()], [1])
        self.assertEqual(self.rounds_events(), [])

    def test_a_refused_ask_writes_no_event(self):
        self.assertEqual(self.fix(1).returncode, 0)
        for extra, said in (
                ((), "T1 already has fix round(s) [1]; this one is round 2."),
                (("--opener", "reviewer"), "--opener must be one of review | owner-blind-review | andon"),
                (("--findings", str(self.root / "none.md")), "no such file")):
            with self.subTest(extra=extra):
                p = self.fix(1 if not extra else 2, *extra)
                self.assertEqual(p.returncode, 1)
                self.assertIn(said, p.stderr)
        self.assertEqual([e["round"] for e in self.rounds_events()], [1])
        self.assertEqual(len(self.asks()), 1)

    def test_opener_and_findings_go_with_fix_round(self):
        for extra in (("--opener", "review"), ("--findings", str(self.work / ".team" / "binding.json"))):
            with self.subTest(extra=extra):
                p = self.ask("--task", "T1", *extra)
                self.assertEqual(p.returncode, 1)
                self.assertIn("goes with --fix-round", p.stderr)
        self.assertEqual((self.asks(), self.rounds_events()), ([], []))

    def test_ops_event_holds_the_fix_round_shape(self):
        ops = str(self.rt / "ops-event.sh")
        good = json.dumps({"round": 1, "ask": "d20260102-aaaaaa", "opener": None, "findings": None})
        for argv, env, said in (
                ([ops, "fix-round", "T1", "x"], {}, "a fix-round event needs OPS_FIELDS"),
                ([ops, "fix-round", "T1", "x"], {"OPS_FIELDS": '{"round": 1}'}, "a fix-round event needs OPS_FIELDS"),
                ([ops, "fix-round", "T1", "x"], {"OPS_FIELDS": json.dumps(dict(json.loads(good), extra=1))},
                 "a fix-round event needs OPS_FIELDS"),  # BK68 fix round 1 (F3): an extra key is refused (M1)
                ([ops, "note", "T1", "x"], {"OPS_FIELDS": good}, "OPS_FIELDS is written only on a fix-round"),
                ([ops, "fix-round", "T1", "x"], {"OPS_FIELDS": good, "OPS_TS": "2026-01-02T12:00:00+00:00"},
                 "a back-dated fix-round event needs a note")):
            with self.subTest(env=env):
                p = self.run_(argv, env=env)
                self.assertEqual(p.returncode, 1)
                self.assertIn(said, p.stderr)
        self.assertEqual(self.events(), [])


    def test_ops_event_checks_each_value(self):
        """BK68 fix round 1 (F2): each fix-round and andon value is of its kind; a back-dated note names its ask."""
        ops, d = str(self.rt / "ops-event.sh"), "d20260102-aaaaaa"
        fr = {"round": 1, "ask": d, "opener": None, "findings": None}
        an = {"round": None, "andonKind": "wrong-layer", "path": "a.py", "ask": d, "outsideGround": None}
        for kind, f, said in (
                ("fix-round", dict(fr, round="seven"), "wrong round"), ("fix-round", dict(fr, round=0), "wrong round"),
                ("fix-round", dict(fr, ask=3), "wrong ask"), ("fix-round", dict(fr, opener="x"), "wrong opener"),
                ("fix-round", dict(fr, findings=[]), "wrong findings"), ("andon", dict(an, andonKind="x"), "andonKind"),
                ("andon", dict(an, path=""), "wrong path"), ("andon", dict(an, outsideGround="no"), "outsideGround")):
            with self.subTest(f=f):
                p = self.run_([ops, kind, "T1", "x"], env={"OPS_FIELDS": json.dumps(f)})
                self.assertEqual(p.returncode, 1)
                self.assertIn(said, p.stderr)
        p = self.run_([ops, "fix-round", "T1", "x", "-", "-", "-", "-", "-", "-", "backfilled from decisions dX"],
                      env={"OPS_FIELDS": json.dumps(fr), "OPS_TS": "2026-01-02T12:00:00+00:00"})
        self.assertIn("names its ask", p.stderr)
        self.assertEqual(self.events(), [])


class TestAndonEvent(Project):
    def andon(self, kind, path, *extra, did=None):
        return self.ask("--task", "T1", "--andon", kind, "--andon-path", path, *extra, did=did)

    def andons(self):
        return [e for e in self.events() if e["kind"] == "andon"]

    def tracker(self, line='ground: "runtime/" "docs/"'):
        (self.work / "docs").mkdir(exist_ok=True)
        (self.work / "docs" / "TRACKER.md").write_text(f"## T1: a work order\n\nid: T1\n{line}\n")

    def test_an_andon_ask_writes_one_andon_event(self):
        self.tracker()
        p = self.andon("mustnotmove-moved", "lib/a.py", did="d20260102-eeeeee")
        self.assertEqual(p.returncode, 0, p.stderr)
        (ev,) = self.andons()
        self.assertEqual(list(ev), KEYS + ["round", "andonKind", "path", "ask", "outsideGround"])
        self.assertEqual(
            {k: ev[k] for k in ("kind", "task", "purpose", "round", "andonKind", "path", "ask", "outsideGround")},
            {"kind": "andon", "task": "T1", "purpose": "andon mustnotmove-moved", "round": None,
             "andonKind": "mustnotmove-moved", "path": "lib/a.py", "ask": "d20260102-eeeeee", "outsideGround": True})
        self.assertNotIn("andon", self.asks()[0])  # the decision row keeps today's fields

    def test_round_is_the_latest_fix_round_and_ground_is_read(self):
        self.tracker()
        fix = ("--task", "T1", *UPSTREAM, *CHANGE)
        self.assertEqual(self.ask(*fix, "--fix-round", "1").returncode, 0)
        self.assertEqual(self.andon("gate-cannot-pass", str(self.work / "runtime" / "x.py")).returncode, 0)
        p = self.ask(*fix, "--fix-round", "2", "--rechecked", "the extract step's rows at the source",
                     "--stepped-back", "the whole read path, end to end, against the owner's rule",
                     "--andon", "unpredicted-move", "--andon-path", "docs/a.md")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual([(e["round"], e["path"], e["outsideGround"]) for e in self.andons()],
                         [(1, "runtime/x.py", False), (2, "docs/a.md", False)])
        self.assertEqual([e["round"] for e in self.events() if e["kind"] == "fix-round"], [1, 2])

    def test_no_ground_line_gives_null(self):
        self.assertEqual(self.andon("wrong-layer", "lib/a.py").returncode, 0)
        self.assertIsNone(self.andons()[0]["outsideGround"])

    def test_every_kind_of_the_six_is_taken_and_no_other(self):
        for kind in ("unpredicted-move", "mustnotmove-moved", "gate-cannot-pass", "wrong-layer", "brief-contradicts",
                     "need-not-shown"):
            with self.subTest(kind=kind):
                self.assertEqual(self.andon(kind, "lib/a.py").returncode, 0)
        p = self.andon("stopped", "lib/a.py")
        self.assertEqual(p.returncode, 1)
        self.assertIn("--andon must be one of unpredicted-move | mustnotmove-moved", p.stderr)
        self.assertEqual(len(self.andons()), 6)

    def test_the_path_is_stored_normalised_and_an_empty_one_is_refused(self):
        """BK68 fix round 1 (F4): one file, one path; an andon about no file is refused."""
        self.tracker()
        self.assertEqual(self.andon("wrong-layer", "./docs/../runtime/a.py").returncode, 0)
        self.assertEqual([e["path"] for e in self.andons()], ["runtime/a.py"])
        p = self.andon("wrong-layer", "")
        self.assertEqual(p.returncode, 1)
        self.assertIn("--andon-path is empty", p.stderr)
        self.assertEqual(len(self.andons()), 1)

    def test_a_path_outside_the_repository_is_refused_and_an_alias_of_it_is_read(self):
        """BK68 fix round 2 (the owner's blind review, F1; backlog 86's N3): the path is resolved against the
        repository; one outside it is refused with no row and no event; one through an alias of it is stored
        from the repository root."""
        self.tracker()
        for path in ("../other/x.py", str(self.root / "elsewhere.py"), "/etc/hosts", "runtime/../../x.py"):
            with self.subTest(path=path):
                p = self.andon("wrong-layer", path)
                self.assertEqual(p.returncode, 1)
                self.assertIn(f"--andon-path {path}: not under", p.stderr)
        self.assertEqual((self.asks(), self.andons()), ([], []))
        (self.root / "alias").symlink_to(self.work)
        p = self.andon("wrong-layer", str(self.root / "alias" / "runtime" / "a.py"))
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual([(e["path"], e["outsideGround"]) for e in self.andons()], [("runtime/a.py", False)])

    def test_a_home_path_is_read_and_an_alias_root_is_resolved(self):
        """BK68 fix round 3 (the fix round 2 re-check, F1 and F2): ~ is the home folder, not a folder named ~ in the
        repository; the repository root given through an alias is resolved before the path is judged."""
        self.tracker()
        p = self.ask("--task", "T1", "--andon", "wrong-layer", "--andon-path", "~/notes.md",
                     env={"HOME": str(self.root)})
        self.assertEqual(p.returncode, 1)
        self.assertIn("--andon-path ~/notes.md: not under", p.stderr)
        self.assertEqual((self.asks(), self.andons()), ([], []))
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        import decision  # noqa: E402
        from types import SimpleNamespace
        (self.root / "alias").symlink_to(self.work)
        alias = SimpleNamespace(root=self.root / "alias")
        self.assertEqual(decision.repo_relative(alias, str(self.work / "runtime" / "a.py")), "runtime/a.py")

    def test_andon_needs_its_task_and_path(self):
        for extra in (("--andon", "wrong-layer"), ("--andon-path", "lib/a.py"),
                      ("--andon", "wrong-layer", "--andon-path", "lib/a.py")):
            with self.subTest(extra=extra):
                p = self.ask(*extra, *(("--task", "T1") if len(extra) == 2 else ()))
                self.assertEqual(p.returncode, 1)
                self.assertIn("--andon <kind> needs --task", p.stderr)
        self.assertEqual((self.asks(), self.andons()), ([], []))


class TestBackfillRounds(Project):
    def test_one_event_per_past_fix_round_ask_and_a_second_run_refused(self):
        fix = ("--task", "T1", *UPSTREAM, *CHANGE)
        self.assertEqual(self.ask(*fix, "--fix-round", "1", did="d20260102-ffffff").returncode, 0)
        self.ledger.write_text("")  # as before BK68: the ask with no event
        self.assertEqual(self.ask("--task", "T2", *UPSTREAM, *CHANGE, "--fix-round", "1").returncode, 0)
        p = self.decision("backfill-rounds")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("1 fix-round events written, for 1 work orders", p.stdout)
        (ev,) = [e for e in self.events() if e["kind"] == "fix-round" and e["task"] == "T1"]
        self.assertEqual((ev["ts"], ev["note"], ev["round"], ev["ask"], ev["opener"], ev["findings"]),
                         ("2026-01-02T12:00:00+00:00", "backfilled from decisions d20260102-ffffff", 1,
                          "d20260102-ffffff", None, None))
        p = self.decision("backfill-rounds")
        self.assertEqual(p.returncode, 1)
        self.assertIn("has its fix-round event: nothing to backfill", p.stderr)
        self.assertEqual(len([e for e in self.events() if e["kind"] == "fix-round"]), 2)
