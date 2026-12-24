"""BK74 expected (3) and (4): `bakehouse scents --brief [N]` prints one bounded block for an architect look's brief
(Reach:, Scents: with a line per scent, Earlier looks:), and the three prompt texts ask for that block. Standard
library only. Each test builds a scratch project (test_scents'); nothing outside a temporary folder is read or
written."""
import sys
import unittest

import test_scents as scents  # by module: a class imported by name would run its tests here too

sys.path.insert(0, str(scents.RUNTIME))
import bakehouse_scents  # noqa: E402

ROOT = scents.RUNTIME.parent
PAIR = ("  importer: points down toward src/c.py; where the ground; bakehouse door importers: src/c.py imports "
        "src/a.py (today's tree)")


class TestBrief(scents.Scratch):
    def setUp(self):
        super().setUp()
        self.backlog('- id: A1\n- ground: "src/a.py"\n\n- id: A2\n- ground: "src/b.py"\n\n'
                     '- id: A3\n- ground: "src/a.py" "src/b.py"\n')
        (self.repo / "src" / "c.py").write_text("import a\n")
        self.git(self.repo, "add", "-A")
        self.git(self.repo, "commit", "-q", "-m", "c")
        self.ask("A1", upstream="the feed", pmCause="a PM workaround")

    def brief(self, *args):
        return self.scents("--brief", *args).stdout.splitlines()

    def andon(self, task, days_ago):
        self.event("ops/events.jsonl", ts=self.stamp(days_ago), kind="andon", task=task, andonKind="wrong-layer",
                   path="src/a.py")

    def test_the_block_for_a_work_order(self):
        ts = self.stamp(3)
        self.event("ops/events.jsonl", ts=ts, kind="look", task="A1", look="l1", reach=["src/b.py"],
                   verdict="method", report="looks/l1.md", reachLevel="R2")
        before = self.ledgers()
        out = self.brief("--task", "A1")
        self.assertEqual(self.ledgers(), before)  # mustNotMove: scents writes nothing
        self.assertEqual(out[0], "Reach: R2 on the down side (a scent points down with a toward), on src/a.py.")
        self.assertRegex(out[1], r"^Scents: 3 scents \(upstream-named 1, pm-cause 1, importer 1\); bakehouse scents "
                                 r"--task A1, as of \d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.$")
        self.assertRegex(out[2], r"^  upstream-named: points up; where the ground; ask \S+: upstream: the feed$")
        self.assertEqual(out[4:], [PAIR, "Earlier looks: 1.",
                                   f"  earlier look l1 ({ts}): R2, verdict method, report looks/l1.md"])
        default = self.scents("--task", "A1").stdout.splitlines()  # the default text keeps the full where
        self.assertIn(out[2].replace("where the ground", "where src/a.py"), default)

    def test_no_scents_and_no_looks(self):
        out = self.brief("--task", "A2")
        self.assertEqual(out[0], "Reach: R1 (every scent points here, or none points up, down or out with a toward), "
                                 "on src/b.py.")
        self.assertRegex(out[1], r"^Scents: none; bakehouse scents --task A2, as of \S+\.$")
        self.assertEqual(out[2:], ["Earlier looks: none."])

    def test_the_bound_keeps_own_then_others_newest_first_then_pairs(self):
        self.andon("A3", 3)
        self.andon("A2", 1)
        full = self.brief("8", "--task", "A1")
        self.assertEqual(len(full), 8, full)
        self.assertFalse([x for x in full if "left out" in x], full)
        got = self.brief("--task", "A1")  # the default bound holds it all; line 1 holds the run's own time
        self.assertEqual(got[:1] + got[2:], full[:1] + full[2:])
        counts = "Scents: 5 scents (upstream-named 1, pm-cause 1, importer 1, andon 2); "
        for n, kept, left in ((7, ["upstream-named", "pm-cause", "andon (from A2)"],
                               "2 scent lines (andon 1, importer 1)"),
                              (6, ["upstream-named", "pm-cause"], "3 scent lines (andon 2, importer 1)")):
            with self.subTest(n=n):
                out = self.brief(str(n), "--task", "A1")
                self.assertEqual(len(out), n, out)
                self.assertTrue(out[1].startswith(counts), out[1])  # the full counts, whatever is left out
                self.assertEqual([x[2:].split(":")[0] for x in out[2:-2]], kept)
                self.assertEqual(out[-2], f"  left out: {left}: this block is bounded at {n} lines; bakehouse scents "
                                          "--brief 8 --task A1 prints them all, and --json lists every scent")
                self.assertEqual(out[-1], "Earlier looks: none.")

    def test_fix1_f1_the_block_is_at_most_n_lines_for_every_n(self):
        """fix round 1, F1: with more look lines than fit, the newest are kept and the rest counted in the one
        `left out:` line; no count is 0; the block is at most N lines from N = 5, with and without scents."""
        self.andon("A3", 3)
        ts = [self.stamp(d) for d in (6, 5, 4)]
        for task in ("A1", "A2"):  # A2 has no scents
            for n, t in enumerate(ts):
                self.event("ops/events.jsonl", ts=t, kind="look", task=task, look=f"l{task}{n}", reach=["src/z.py"])
        for task, full in (("A1", 10), ("A2", 6)):
            for n in range(5, full + 1):
                with self.subTest(task=task, n=n):
                    out = self.brief(str(n), "--task", task)
                    self.assertEqual(len(out), min(n, full), out)
                    self.assertEqual(len([x for x in out if x.startswith("  left out: ")]), int(n < full), out)
                    self.assertFalse([x for x in out if " 0 scent" in x or " 0 earlier" in x or "()" in x], out)
                    self.assertIn("Earlier looks: 3.", out)
        out = self.brief("5", "--task", "A1")
        self.assertEqual(out[2:], ["  left out: 4 scent lines (upstream-named 1, pm-cause 1, andon 1, importer 1) and "
                                   "2 earlier look lines: this block is bounded at 5 lines; bakehouse scents --brief "
                                   "10 --task A1 prints them all, and --json lists every scent", "Earlier looks: 3.",
                                   f"  earlier look lA12 ({ts[2]}): R1, verdict -, report -"])
        out = self.brief("5", "--task", "A2")
        self.assertEqual(out[2:], ["  left out: 2 earlier look lines: this block is bounded at 5 lines; bakehouse "
                                   "scents --brief 6 --task A2 prints them all, and --json lists every scent",
                                   "Earlier looks: 3.", f"  earlier look lA22 ({ts[2]}): R1, verdict -, report -"])

    def test_the_paths_form_prints_one_block(self):
        out = self.brief("src/a.py")
        self.assertTrue(out[0].startswith("Reach: R2 on the down side (") and out[0].endswith(", on src/a.py."), out)
        self.assertRegex(out[1], r"^Scents: 1 scent \(importer 1\); bakehouse scents src/a.py, as of \S+\.$")
        self.assertEqual(len([x for x in out if x.startswith(("Reach:", "Scents:", "Earlier looks:"))]), 3, out)
        self.assertFalse([x for x in out if x.startswith(("scents:", "  door replay"))], out)

    def test_bad_usage_exits_2_with_a_usage_line(self):
        for args in (["--brief"], ["--brief", "12"], ["--brief", "4", "--task", "A1"],
                     ["--brief", "--json", "--task", "A1"]):
            with self.subTest(args=args):
                p = self.scents(*args, code=2)
                self.assertTrue(p.stderr.startswith("usage: bakehouse scents"), p.stderr)
                self.assertEqual(p.stdout, "")

    def test_the_help_and_the_prompts_name_the_bound_and_the_command(self):
        """The bound is one constant: the help prints it, and the prompt texts that state it agree with it."""
        self.assertEqual(bakehouse_scents.BRIEF_LINES, 40)
        self.assertIn(f"at most N lines, {bakehouse_scents.BRIEF_LINES} when N is not given",
                      " ".join(self.scents("--help").stdout.split()))
        for rel, said in (("commands/change.md", True), ("commands/refactor.md", True), ("skills/pm/SKILL.md", False)):
            with self.subTest(rel=rel):
                text = " ".join((ROOT / rel).read_text(encoding="utf-8").split())
                self.assertIn("bakehouse scents --brief --task", text)
                self.assertIn("bakehouse scents --brief <", text)
                if said:
                    self.assertIn(f"at most {bakehouse_scents.BRIEF_LINES} lines", text)


def load_tests(loader, tests, pattern):
    """Only this file's own tests: Scratch's base, test_door.Door, holds the door's tests (as test_scents)."""
    return unittest.TestSuite(TestBrief(n) for n in sorted(TestBrief.__dict__) if n.startswith("test_"))


if __name__ == "__main__":
    unittest.main()
