"""0.18.24: a binding whose signal.codeRoots and records.codeRoots name different folders is refused.
Before, every tool used signal.codeRoots and ignored records.codeRoots without saying so (BACKLOG C1). The two
lists are compared as sets of paths, so order, a trailing slash and a leading ./ do not count. A records.codeRoots
of the wrong shape is left to its own check, as before.
Standard library only; the tool tests build scratch repositories in a temporary folder.
"""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import locator  # noqa: E402
import test_lighter_setup as tls  # noqa: E402
import test_run_folders as folders  # noqa: E402
import test_team_preflight as tp  # noqa: E402

SAID = "name different folders"


class Locator(unittest.TestCase):
    def roots(self, sig, rec):
        return locator.code_roots({"signal": {"codeRoots": sig}, "records": {"codeRoots": rec}})

    def test_the_same_folders_written_differently_agree(self):
        for rec in (["src/"], ["src"], ["./src/"], ["src", "src/"]):
            with self.subTest(rec=rec):
                self.assertEqual(self.roots(["src/"], rec), ["src/"])
        self.assertEqual(self.roots(["lib/", "src/"], ["src", "lib"]), ["lib/", "src/"])

    def test_different_folders_are_refused_naming_both_fields_and_the_fix(self):
        self.assertTrue(issubclass(locator.CodeRootsDisagree, locator.BadCodeRoots))
        for rec in (["docs/"], ["src/", "lib/"], ["src/app/"]):
            with self.subTest(rec=rec):
                with self.assertRaises(locator.CodeRootsDisagree) as c:
                    self.roots(["src/"], rec)
                m = str(c.exception)
                self.assertIn('signal.codeRoots = ["src/"]', m)
                self.assertIn(f"records.codeRoots = {json.dumps(rec)}", m)
                self.assertIn(SAID, m)
                self.assertIn("list the same folders in both, or remove records.codeRoots", m)

    def test_one_field_alone_is_read_as_before(self):
        self.assertEqual(locator.code_roots({"signal": {"codeRoots": ["src/"]}}), ["src/"])
        self.assertEqual(locator.code_roots({"records": {"codeRoots": ["docs/"]}}), ["docs/"])
        for sig in ("recipe.yaml#steps.signal", {"codeRoots": []}, {"script": "health-signal"}):
            with self.subTest(sig=sig):
                self.assertEqual(locator.code_roots({"signal": sig, "records": {"codeRoots": ["docs/"]}}), ["docs/"])

    def test_a_malformed_records_field_is_left_to_its_own_check(self):
        for rec in ("docs/", [5], ["/src/"], []):
            with self.subTest(rec=rec):
                self.assertEqual(self.roots(["src/"], rec), ["src/"])


class ToolsRefuse(tls.BadSignalCodeRoots):
    """Close, seal-code, the measured seal and records-check refuse in one line naming both fields, exit 2."""
    BAD = (["docs/"], ["src/", "lib/"])

    def bad(self, roots):
        self.bind(dict(folders.BINDING, records={"codeRoots": roots}))

    def refused(self, rc, out):
        super().refused(rc, out)
        self.assertIn("records.codeRoots", out)
        self.assertIn(SAID, out)


class ToolsAccept(folders.Project):
    binding = dict(folders.BINDING, records={"codeRoots": ["./src"]})

    def test_seal_code_runs_when_the_two_fields_agree(self):
        self.write(self.rec(), {"moves.prediction.json": folders.GOOD_P})  # 0.18.25: the round's prediction first
        self.commit_named("W-1: prediction", ("moves.prediction.json",))
        self.assertEqual(self.seal("first", "moves.prediction.json")[0], 0)
        rc, out = self.seal_code("W-1: the change", {"src/app.py": "v = 2\n"})
        self.assertEqual(rc, 0, out)


class Preflight(tp.Fixture):
    def test_check_2_names_both_fields_for_every_job(self):
        for job in (("health",), ("startup",), ("change", "T1")):
            with self.subTest(job=job):
                self.owned(signal={"codeRoots": ["src/"]}, records={"codeRoots": ["docs/"]})
                code, out = self.pre(*job)
                self.assertNotEqual(code, 0, out)
                got = [x for x in out.splitlines() if SAID in x]
                self.assertEqual(len(got), 1, out)
                self.assertIn("check 2: the binding's signal.codeRoots", got[0])

    def test_agreeing_fields_add_no_line(self):
        self.owned(signal={"codeRoots": ["src/"]}, records={"codeRoots": ["src"]})
        _, out = self.pre("health")
        self.assertNotIn(SAID, out)


def load_tests(loader, tests, pattern):
    """Only this file's own tests: the imported fixtures' modules hold other tests."""
    suite = unittest.TestSuite()
    for cls in (Locator, ToolsRefuse, ToolsAccept, Preflight):
        suite.addTests(loader.loadTestsFromTestCase(cls))
    return suite


if __name__ == "__main__":
    unittest.main()
