"""0.18.1: no absolute home paths in records. locator.scrub, every ledger writer, the ops chain after scrubbed
writes, and the `bakehouse status` count line. Standard library only; every project is a scratch one in a
temporary folder (test_gate_events.Scratch)."""
import json
import os
import re
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import locator  # noqa: E402
from test_gate_events import Scratch  # noqa: E402

HOME_PATH = re.compile(r"/(Users|home)/[^/\s\"]+/")
BAKEHOUSE = Path(__file__).resolve().parents[2] / "bin" / "bakehouse"


class Scrub(unittest.TestCase):
    ROOTS = ["/srv/x/notes-app", "/srv/x/notes-app.records"]

    def test_a_whole_path_under_the_project_root_is_relative(self):
        self.assertEqual(locator.scrub("/srv/x/notes-app/src/a.py", self.ROOTS), "src/a.py")

    def test_a_path_under_the_records_worktree_is_relative_to_it(self):
        self.assertEqual(locator.scrub("/srv/x/notes-app.records/ops/events.jsonl", self.ROOTS), "ops/events.jsonl")

    def test_the_longest_root_wins(self):
        roots = ["/srv/x/notes-app", "/srv/x/notes-app/vendor/lib"]
        self.assertEqual(locator.scrub("/srv/x/notes-app/vendor/lib/a.c", roots), "a.c")
        self.assertEqual(locator.scrub("/srv/x/notes-app/vendor/b.c", roots), "vendor/b.c")

    def test_a_home_path_outside_every_root_becomes_tilde(self):
        self.assertEqual(locator.scrub("/Users/Alex/notes/plan.md", self.ROOTS), "~/notes/plan.md")

    def test_another_users_home_becomes_tilde(self):
        self.assertEqual(locator.scrub("/home/Sam/x.txt", self.ROOTS), "~/x.txt")

    def test_the_current_home_becomes_tilde_whatever_its_shape(self):
        old = os.environ.get("HOME")
        os.environ["HOME"] = "/opt/people/alex"
        try:
            self.assertEqual(locator.scrub("/opt/people/alex/a/b", self.ROOTS), "~/a/b")
        finally:
            os.environ["HOME"] = old

    def test_a_path_inside_a_sentence_is_scrubbed_in_place(self):
        s = "refused: python3 /srv/x/notes-app/runtime/tool.py --read '/Users/Alex/notes/a.md' /usr/bin/env"
        self.assertEqual(locator.scrub(s, self.ROOTS),
                         "refused: python3 runtime/tool.py --read '~/notes/a.md' /usr/bin/env")

    def test_a_non_path_string_and_a_lookalike_root_are_unchanged(self):
        for s in ("run it?", "a/b and c", "/srv/x/notes-appendix/a", "http://example.invalid/srv/x/notes-app/a"):
            self.assertEqual(locator.scrub(s, self.ROOTS), s)

    def test_nested_dicts_and_lists_and_non_strings(self):
        v = {"a": [{"p": "/srv/x/notes-app/a"}, 3, None, True], "b": {"c": "/home/Sam/q"}, "n": 1.5}
        self.assertEqual(locator.scrub(v, self.ROOTS),
                         {"a": [{"p": "a"}, 3, None, True], "b": {"c": "~/q"}, "n": 1.5})


class ScrubFix1(unittest.TestCase):
    """fix1 (0.18.1 review F2 to F5, F9): edges, punctuation, a root with a bare slash or before a full stop."""
    ROOTS = ["/srv/x/notes-app"]

    def s(self, v):
        return locator.scrub(v, self.ROOTS)

    def test_f2_a_file_url_and_an_option_glued_to_a_home_path_are_scrubbed(self):
        self.assertEqual(self.s("file:///Users/Bob/a"), "file://~/a")
        self.assertEqual(self.s("cc -I/Users/Bob/inc -L/home/Sam/lib"), "cc -I~/inc -L~/lib")
        old = os.environ.get("HOME")
        os.environ["HOME"] = "/opt/people/alex"
        try:
            self.assertEqual(self.s("ld -L/opt/people/alex/lib"), "ld -L~/lib")
        finally:
            os.environ["HOME"] = old

    def test_f2_a_url_host_path_is_left_alone(self):
        for v in ("https://example.invalid/Users/Bob/a", "http://example.invalid/home/Sam/x"):
            self.assertEqual(self.s(v), v)

    def test_f3_punctuation_after_a_user_name_is_kept(self):
        self.assertEqual(self.s("see /Users/John, then /Users/Amy) ok"), "see ~, then ~) ok")
        self.assertEqual(self.s("PATH=/Users/Bob:/Users/Amy/bin"), "PATH=~:~/bin")
        self.assertEqual(self.s("(/home/Sam)"), "(~)")
        self.assertEqual(self.s("ask /Users/Jo.smith."), "ask ~.")

    def test_f4_a_root_with_a_bare_or_doubled_slash(self):
        self.assertEqual(self.s("/srv/x/notes-app/"), ".")
        self.assertEqual(self.s("cd /srv/x/notes-app/ && ls"), "cd . && ls")
        self.assertEqual(self.s("/srv/x/notes-app//a"), "a")
        self.assertEqual(self.s("/srv/x/notes-app:/srv/x/notes-app/bin"), ".:bin")

    def test_f5_a_root_before_a_full_stop(self):
        self.assertEqual(self.s("see /srv/x/notes-app."), "see ./.")  # 0.18.38: ".." read as the parent folder
        self.assertEqual(self.s("/srv/x/notes-app.bak/a"), "/srv/x/notes-app.bak/a")

    def test_f2_the_status_count_sees_what_scrub_might_miss(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "l.jsonl"
            f.write_text("ok\nfile:///Users/Bob/a\ncc -I/Users/Bob/inc\nhttps://example.invalid/Users/B/a\n")
            self.assertEqual(locator.home_path_lines(f), (2, 2))


class ScrubFix2(unittest.TestCase):
    """fix2 (0.18.1 re-check F10, F11): a root before a glob, brace, quote or $; the count's false alarms."""
    ROOTS = ["/srv/x/notes-app"]

    def s(self, v):
        return locator.scrub(v, self.ROOTS)

    def test_f10_a_root_before_a_glob_brace_quote_or_dollar_is_dropped_with_its_slash(self):
        for v, want in (("/srv/x/notes-app/*.py", "*.py"), ("ls /srv/x/notes-app/{a,b}", "ls {a,b}"),
                        ("/srv/x/notes-app/$f", "$f"), ("/srv/x/notes-app/'a b'", "'a b'"),
                        ("/srv/x/notes-app/[ab].py", "[ab].py")):
            self.assertEqual(self.s(v), want, v)

    def test_f10_a_root_that_ends_a_path_is_still_a_dot(self):
        for v, want in (("/srv/x/notes-app/", "."), ("cd /srv/x/notes-app/ && ls", "cd . && ls"),
                        ("(/srv/x/notes-app/)", "(.)"), ("cd '/srv/x/notes-app/'", "cd '.'"),
                        ("cd /srv/x/notes-app// && ls", "cd . && ls"), ("/srv/x/notes-app:/srv/x/notes-app/bin", ".:bin")):
            self.assertEqual(self.s(v), want, v)

    def test_f11_the_count_skips_a_relative_path_and_scrubs_own_output(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "l.jsonl"
            f.write_text("src/home/Page.tsx\napp/Users/List.py\n~/a/Users/Amy/b\nsee /Users/Bob/x\n")
            self.assertEqual(locator.home_path_lines(f), (1, 4))


class RatifyWriter(unittest.TestCase):
    """fix1 (0.18.1 review F1): the ratify ledger is scrubbed like the others."""

    def test_the_ratify_ledger(self):
        import test_ratify
        r = test_ratify.Ratify("test_record_rows")
        r.setUp()
        try:
            r.run_dir = r.proj / "run"
            rows = r.recorded()
            text = r.ledger.read_text()
            self.assertNotIn(str(r.t) + "/", text)
            self.assertEqual({x["evidence"] for x in rows}, {"run/agreement.json"})
            self.assertTrue(all(not p.startswith("/") for x in rows for p in x["reports"]), rows[0]["reports"])
        finally:
            r.tearDown()


class Writers(Scratch):
    """Each writer, given fields that hold absolute paths, writes a line that holds none."""

    def setUp(self):
        super().setUp()
        self.git("commit", "-q", "--allow-empty", "-m", "start", repo=self.records)
        c = self.rt / "decision-config.json"
        c.write_text(json.dumps(dict(json.loads(c.read_text()), whyBelow=0)))
        self.env["DECISION_NOW"] = "2026-10-10T12:00:00+01:00"
        self.here = Path(os.environ["HOME"]) / "elsewhere" / "notes.md"
        self.paths = [str(self.work / "src" / "a.py"), str(self.records / "ops" / "x.json"),
                      "/Users/Alex/notes-app/b.py", str(self.here)]

    def sh(self, tool, *args):
        p = subprocess.run([str(self.rt / tool), *args], cwd=self.work, capture_output=True, text=True,
                           env=self.env)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        return p

    def clean(self, path: Path):
        text = path.read_text()
        self.assertTrue(text.strip(), path)
        for bad in (str(self.work), str(self.records), str(Path(os.environ["HOME"]).resolve()),
                    os.environ["HOME"]):
            self.assertNotIn(bad + "/", text, path)
        self.assertIsNone(HOME_PATH.search(text), text)
        return text

    def test_the_ops_ledger(self):
        self.sh("ops-event.sh", "note", "-", "a note", "-", "-", "-", "-", "-", "done", "ran " + " ".join(self.paths))
        text = self.clean(self.ledger)
        self.assertIn("ran src/a.py ops/x.json ~/notes-app/b.py ~/elsewhere/notes.md", json.loads(text)["note"])

    def test_the_decision_ledger_and_decisions_md(self):
        src = self.work / "rates.csv"
        src.write_text("Band,Rate\n1,0.5\n")
        self.sh("decision.sh", "ask", "--category", "spend", "--question", f"Run {self.paths[2]}?", "--option", "yes",
                "--option", "no", "--recommendation", "yes", "--confidence", "0.9", "--evidence-kind", "measured",
                "--evidence", self.paths[0], "--read", str(src), "--read-what", "rows 1-2")
        ev = json.loads(self.clean(self.records / "decisions" / "ledger.jsonl"))
        self.assertEqual(ev["read"][0]["path"], "rates.csv")
        self.assertEqual(ev["evidence"]["pointer"], "src/a.py")
        self.clean(self.records / "DECISIONS.md")

    def test_decisions_md_is_clean_even_where_an_older_line_is_not(self):
        self.test_the_decision_ledger_and_decisions_md()
        led = self.records / "decisions" / "ledger.jsonl"
        ev = json.loads(led.read_text())
        ev.update(id="d20261010-bbbbbb", question=f"Older {self.paths[2]}?")
        led.write_text(led.read_text() + json.dumps(ev) + "\n")
        self.sh("decision.sh", "answer", "d20261010-bbbbbb", "--choice", "yes")
        md = self.clean(self.records / "DECISIONS.md")
        self.assertIn("Older ~/notes-app/b.py?", md)

    def test_the_spend_ledger_and_its_lesson_stub(self):
        (self.records / "TOOLS.md").write_text("# TOOLS\n")
        self.sh("spend.sh", "record", "--agent", "x1", "--label", "job x1", "--tokens", "10000", "--kind", "engineer",
                "--why", "read " + self.paths[0], "--predicted", "p", "--predicted-tokens", "10000",
                "--result", "wrote " + self.paths[3], "--outcome", "worse")
        self.clean(self.records / "spend" / "ledger.jsonl")
        self.assertIn("wrote ~/elsewhere/notes.md", self.clean(self.records / "TOOLS.md"))

    def test_the_lanes_ledger(self):
        self.sh("lane-event.sh", "lane-opened", "lane=a", "note=" + " ".join(self.paths))
        self.clean(self.records / "ops" / "lanes.jsonl")

    def test_the_ops_chain_stays_whole_after_scrubbed_writes(self):
        sys.path.insert(0, str(self.rt))
        import ops_ledger
        ops_ledger.append(self.ledger, lambda e: {"kind": "sealed", "task": "T1", "path": self.paths[0],
                                                  "sha256": "a" * 64}, start=True)
        self.sh("ops-event.sh", "note", "T1", "a note", "-", "-", "-", "-", "-", "done", " ".join(self.paths))
        self.clean(self.ledger)
        p = subprocess.run(["python3", str(self.rt / "predict-gate.py"), "verify-chain", "--ledger", str(self.ledger)],
                           cwd=self.work, capture_output=True, text=True, env=self.env)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)


class StatusCount(Scratch):
    def status(self):
        p = subprocess.run([str(BAKEHOUSE), "status"], cwd=self.work, capture_output=True, text=True, env=self.env)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        return p.stdout

    def test_status_counts_old_absolute_lines_and_says_nothing_for_a_clean_ledger(self):
        led = self.records / "decisions" / "ledger.jsonl"
        led.parent.mkdir(parents=True)
        led.write_text("")
        self.assertNotIn("absolute home path", self.status())
        self.ledger.parent.mkdir(parents=True)
        self.ledger.write_text(json.dumps({"kind": "note", "note": "clean"}) + "\n"
                               + json.dumps({"kind": "note", "note": "ledger: /Users/Alex/notes-app/x"}) + "\n"
                               + json.dumps({"kind": "note", "note": "/home/Sam/y"}) + "\n")
        out = self.status()
        self.assertIn("records lines holding an absolute home path: ops/events.jsonl 2 (first line 2)", out)


if __name__ == "__main__":
    unittest.main()
