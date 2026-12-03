"""runtime/health-signal.py sees a bakehouse project's work orders (0.18.21; backlog Next up item 4).

Every bakehouse commit subject starts with the work-order id, so the shipped fix pattern "starts with fix"
counted none of them (0 of 397 code commits in one project, 0 of 5 in another). A fix round's commit, the
id and then "fix" with a number or "fix round", now counts as a fix beside the binding's own `fix`. The id
form comes from the binding's tracker.id; a register's own idPattern still wins, except the old shipped
default, which needed two digits and so missed an id like BD1."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_health_signal import Fixture  # noqa: E402

OLD_DEFAULT = r"\b[A-Z]+-?\d{2,}\b"


class TestWorkOrderCommits(Fixture):
    def bind(self, tracker_id=None, **signal):
        sig = {"script": "health-signal", "ref": "HEAD", "codeRoots": ["src/"], "part": "^src/([^/]+)/", **signal}
        b = {"owned": True, "register": "health.json", "signal": sig, "reviews": "reviews/"}
        if tracker_id:
            b["tracker"] = {"file": "docs/TRACKER.md", "id": tracker_id}
        self.binding.write_text(json.dumps(b))

    def test_fix_round_subjects_count_and_first_rounds_do_not(self):
        self.bind("^A[0-9]+[a-z]?$", fix=r"(?i)^fix\b")
        self.commit("init", {"src/a/x.py": 1})
        self.commit("A1716: the first round", {"src/a/x.py": 3})
        self.commit("A1716 fix1: a review finding", {"src/a/x.py": 4})
        self.commit("A1716 fix2: the re-check", {"src/a/x.py": 11})
        self.commit("A1607 fix 1: another", {"src/a/x.py": 5})
        self.commit("A1563 fix round 1: the review's findings", {"src/a/x.py": 6})
        self.commit("A1558 fix3b (F3): one more", {"src/a/x.py": 7})
        self.commit("A1685: a carried tail (fix1, review F1)", {"src/a/x.py": 8})
        self.commit("A1465: a comment (A1477 logs the fix)", {"src/a/x.py": 9})
        self.commit("fix: the binding's own form still counts", {"src/a/x.py": 10})
        code, out = self.run_signal()
        self.assertEqual(code, 0, out)
        r = self.reg()
        self.assertEqual(r["computed"]["fixCommits"], 6, out)
        self.assertEqual(r["parts"]["a"]["topIds"][:1], ["A1716"])

    def test_a_one_digit_tracker_id_is_found(self):
        self.bind("^BD[0-9]+$")
        self.commit("init", {"src/a/x.py": 1})
        self.commit("BD1: fix1 - read a null reply as empty", {"src/a/x.py": 4})
        self.run_signal()
        r = self.reg()
        self.assertEqual((r["computed"]["fixCommits"], r["parts"]["a"]["topIds"]), (1, ["BD1"]))
        self.assertNotIn("idPattern", r["settings"])

    def test_without_tracker_id_any_one_digit_id_is_found(self):
        self.bind()
        self.commit("init", {"src/a/x.py": 1})
        self.commit("T7 fix1: one", {"src/a/x.py": 4})
        self.commit("PRJ-12 fix thing", {"src/a/x.py": 5})
        self.run_signal()
        r = self.reg()
        self.assertEqual((r["computed"]["fixCommits"], r["parts"]["a"]["topIds"]), (1, ["T7"]))

    def test_the_old_stored_default_gives_way_and_a_persons_own_pattern_wins(self):
        self.bind("^BD[0-9]+$")
        self.commit("init", {"src/a/x.py": 1})
        self.commit("BD1: fix1 - one", {"src/a/x.py": 4})
        self.register.write_text(json.dumps({"settings": {"idPattern": OLD_DEFAULT}}))
        self.run_signal()
        r = self.reg()
        self.assertEqual((r["parts"]["a"]["topIds"], r["settings"]["idPattern"]), (["BD1"], OLD_DEFAULT))
        self.register.write_text(json.dumps({"settings": {"idPattern": r"\bB\d\b"}}))
        self.run_signal()
        self.assertEqual(self.reg()["parts"]["a"]["topIds"], [])
        self.assertEqual(self.reg()["computed"]["fixCommits"], 0)

    def test_a_tracker_id_that_does_not_compile_stops_with_its_name(self):
        self.bind("^A[0-9]+)$")
        self.commit("init", {"src/a/x.py": 1})
        code, out = self.run_signal()
        self.assertNotEqual(code, 0)
        self.assertIn("tracker.id", out)
        self.assertFalse(self.register.exists())

    def test_a_fix_round_record_commit_with_no_code_is_not_a_fix(self):
        self.bind("^A[0-9]+[a-z]?$")
        self.commit("init", {"src/a/x.py": 1})
        self.commit("A12 fix1 prediction and baseline (before any code edit)", {"records/A12/moves.json": 3})
        self.commit("A12 fix1: the code", {"src/a/x.py": 4})
        self.run_signal()
        r = self.reg()
        self.assertEqual((r["computed"]["fixCommits"], r["parts"]["a"]["fixCommits"]), (1, 1))
