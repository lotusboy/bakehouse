"""Work order BK9 (in BK23): one owner decision whose ask names several waves (decision.sh ask --waves a,b,c)
approves an over-ceiling close of each of those waves, once each; a wave it did not name is refused, a raise still
needs its own decision, and an ask that names no waves approves one close, as before. Standard library only."""
import json
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_spend_and_save_report import Spend  # noqa: E402


class NamedWaves(Spend):
    def setUp(self):
        super().setUp()
        self.src = self.work / "rates.csv"
        self.src.write_text("Band,Rate\n1 to 25,0.5\n")
        self.decisions = self.records / "decisions" / "ledger.jsonl"

    def dec(self, *args):
        env = {k: v for k, v in self.env.items() if k != "DECISION_NOW"}  # the real clock: an answer that approves
        p = subprocess.run([str(self.rt / "decision.sh"), *args], cwd=self.work, capture_output=True, text=True,
                           env=env)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        return p.stdout.strip()

    def decided(self, *extra):
        did = self.dec("ask", "--category", "spend", "--question", "Close the finished waves over their ceilings?",
                       "--option", "accept", "--option", "no", "--recommendation", "accept", "--confidence", "0.9",
                       "--evidence-kind", "measured", "--evidence", "WIP.md", "--read", str(self.src),
                       "--read-what", "rows 1-2", "--approves", "accept", *extra).splitlines()[-1]
        self.dec("answer", did, "--choice", "accept")
        return did

    def over(self, *names):
        for w in names:
            self.run_("wave", "open", w, "--ceiling", "1000")
            self.rec(f"e{w}", 2000, "--wave", w)

    def close(self, wave, did):
        return self.run_("wave", "close", wave, "--decision", did, ok=False)

    def test_an_ask_names_its_waves_on_the_row(self):
        self.decided("--waves", "a,b,c")
        ask = json.loads(self.decisions.read_text().splitlines()[0])
        self.assertEqual((ask["kind"], ask["waves"]), ("ask", ["a", "b", "c"]))

    def test_an_ask_naming_waves_a_b_c_closes_each_over_its_ceiling(self):
        did = self.decided("--waves", "a,b,c")
        self.over("a", "b", "c")
        self.assertEqual([self.close(w, did).returncode for w in ("a", "b", "c")], [0, 0, 0])

    def test_a_wave_the_ask_did_not_name_is_refused(self):
        did = self.decided("--waves", "a,b,c")
        self.over("a", "b", "c", "d")
        for w in ("a", "b", "c"):
            self.close(w, did)
        p = self.close("d", did)
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn(f"decision {did} names the waves a, b, c, not wave d", p.stderr)
        self.assertEqual(self.refusals()[-1]["gate"], "spend:over-ceiling")

    def test_a_second_close_of_the_same_wave_is_refused(self):
        did = self.decided("--waves", "a,b,c")
        self.over("a")
        self.assertEqual(self.close("a", did).returncode, 0)
        p = self.close("a", did)
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn("wave a was already closed", p.stderr)

    def test_a_raise_still_needs_its_own_decision(self):
        did = self.decided("--waves", "a,b,c")
        self.over("a")
        self.assertEqual(self.close("a", did).returncode, 0)
        self.run_("wave", "open", "b", "--ceiling", "1000")
        p = self.run_("wave", "raise", "b", "--ceiling", "5000", "--decision", did, ok=False)
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn(f"decision {did} already approved an over-ceiling close (wave a,", p.stderr)

    def test_a_decision_naming_waves_approves_no_raise_of_a_wave_it_does_not_name(self):
        did = self.decided("--waves", "a,b")
        self.run_("wave", "open", "c", "--ceiling", "1000")
        p = self.run_("wave", "raise", "c", "--ceiling", "9000", "--decision", did, ok=False)
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn(f"decision {did} names the waves a, b: it approves closing them over their ceilings, not a raise",
                      p.stderr)
        self.assertEqual(self.refusals()[-1]["gate"], "spend:wave-raise")

    def test_a_refused_raise_of_a_named_wave_leaves_its_closes_approved(self):
        did = self.decided("--waves", "a,b")
        self.over("a", "b")
        p = self.run_("wave", "raise", "a", "--ceiling", "9000", "--decision", did, ok=False)
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertEqual([self.close(w, did).returncode for w in ("a", "b")], [0, 0])

    def test_an_ask_naming_no_waves_approves_one_close_as_today(self):
        did = self.decided()
        self.over("a", "b")
        self.assertEqual(self.close("a", did).returncode, 0)
        p = self.close("b", did)
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn(f"decision {did} already approved an over-ceiling close (wave a,", p.stderr)
        self.assertIn("each needs its own decision", p.stderr)


def load_tests(loader, tests, pattern):
    """Only this file's own tests: the fixture's module holds the other spend tests."""
    return unittest.TestSuite(NamedWaves(n) for n in sorted(NamedWaves.__dict__) if n.startswith("test_"))


if __name__ == "__main__":
    unittest.main()
