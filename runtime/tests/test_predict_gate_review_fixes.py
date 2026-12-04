"""0.18.36, from the review of v0.18.34 (4 Dec), predict-gate:
1. Close's rule 6 looked only at the first merge of the measured lane: a second merge of the same lane that
   brought in code naming the work order, never measured, passed. Now code after the measured lane's merge that
   names the work order refuses whether it came on HEAD's own line or by a later merge.
2. The commit hook took a PREDICT_GATE_OVERRIDE of only spaces as an override with a blank reason. Now it is no
   override (check --override already refused it).
3. NaN, Infinity or an integer too large for a float in a moves file read an unchanged key as moved, or crashed
   with OverflowError. Now each is bad input (exit 2), named.
"""
import json
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_predict_gate as tpg  # noqa: E402
import test_sealed_close as tsc  # noqa: E402

GATE = Path(__file__).resolve().parent.parent / "predict-gate.sh"


class SecondMerge(tsc.Sealed):
    def merge_lane_twice(self, msg, files):
        self.flow(branch="lane")
        self.git("checkout", "-q", self.default)
        self.git("merge", "-q", "--no-ff", "lane", "-m", "Merge lane")
        self.git("checkout", "-q", "lane")
        self.commit(msg, files)
        self.git("checkout", "-q", self.default)
        self.git("merge", "-q", "--no-ff", "lane", "-m", "Merge lane again")

    def test_the_work_orders_code_in_a_later_merge_of_its_lane_refuses(self):
        self.merge_lane_twice("W-1: more code, never measured", {"src/app.py": "v = 3\n"})
        self.assertRefuses("names W-1, touches the code roots and came into HEAD by a later merge")

    def test_another_work_orders_code_in_a_later_merge_does_not_refuse(self):
        self.merge_lane_twice("W-2: its own code", {"src/other.py": "o = 2\n"})
        self.assertCloses()


class BlankOverride(tpg.RepoFixture):
    def test_an_override_of_only_spaces_is_no_override(self):
        self.install_hook()
        self.write({"moves": []}, {**tpg.BASE, "gaps:unfaithful-logic": 11})
        self.git("add", "-A")
        p = self.git("commit", "-m", "x", env=dict(self.env, PREDICT_GATE_OVERRIDE="   "), check=False)
        self.assertNotEqual(p.returncode, 0)
        self.assertNotIn("overridden", self.ledger.read_text() if self.ledger.exists() else "")


class NonFinite(tpg.RepoFixture):
    def check(self, base, measured):
        d = self.run_dir
        d.mkdir(parents=True, exist_ok=True)
        (d / "moves.prediction.json").write_text('{"moves": [{"what": "other", "to": 2}]}')
        (d / "moves.baseline.json").write_text('{"k": %s, "other": 1}' % base)
        (d / "moves.measured.json").write_text('{"k": %s, "other": 2}' % measured)
        p = subprocess.run([str(GATE), "check", "--measured", str(d / "moves.measured.json")], capture_output=True,
                           text=True, env=self.env)
        return p.returncode, p.stdout + p.stderr

    def test_nan_infinity_and_huge_integers_are_bad_input(self):
        for base, measured in (("Infinity", "Infinity"), ("NaN", "NaN"), ("-Infinity", "1"), ("1e308", "1" + "0" * 400)):
            with self.subTest(base=base, measured=measured):
                rc, out = self.check(base, measured)
                self.assertEqual(rc, 2, out)
                self.assertNotIn("Traceback", out)
                self.assertIn("key 'k'", out)

    def test_ordinary_numbers_still_pass(self):
        rc, out = self.check("5", "5")
        self.assertEqual(rc, 0, out)


def load_tests(loader, tests, pattern):
    """Only this file's own tests: the fixtures' modules hold their own."""
    suite = unittest.TestSuite()
    for cls in (SecondMerge, BlankOverride, NonFinite):
        suite.addTests(cls(n) for n in sorted(cls.__dict__) if n.startswith("test_"))
    return suite


if __name__ == "__main__":
    unittest.main()
