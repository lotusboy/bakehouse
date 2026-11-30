"""0.18.6: preflight notes a careLimits.paths glob that can match nothing under a code root. A work order that
changes only such files commits no code under the roots, so seal-code finds nothing to seal (a second project's
report: its pipeline file was a hard limit and outside its code roots).
Uses test_team_preflight's fixture; only the tests defined here run from this file.
"""

import unittest

import test_team_preflight as tp

NOTE = "is under no code root"


class CareLimitsUnderCodeRoots(tp.Fixture):
    def notes(self, care, roots=("docs/",), job=("health",)):
        self.owned(records={"codeRoots": list(roots)}, careLimits={"paths": care})
        code, out = self.pre(*job)
        self.assertEqual(code, 0, out)
        return [x for x in out.splitlines() if NOTE in x]

    def test_a_file_outside_every_code_root_is_noted_and_preflight_passes(self):
        got = self.notes(["ci/pipeline.yml"])
        self.assertEqual(len(got), 1, got)
        self.assertTrue(got[0].startswith("note check 2: careLimits.paths 'ci/pipeline.yml' is under no code root"))
        self.assertIn("seal-code finds nothing to seal", got[0])
        self.assertIn("add their folder to the code roots", got[0])

    def test_globs_under_a_root_or_able_to_reach_one_are_not_noted(self):
        for g in ("docs/**", "docs", "docs/billing/*.md", "**/*.md", "d*/x", "*", "do?s/a"):
            with self.subTest(glob=g):
                self.assertEqual(self.notes([g]), [])

    def test_a_folder_that_only_starts_like_a_root_is_noted(self):
        self.assertEqual(len(self.notes(["docsx/**", "schema/*.sql", "docs/ok"])), 2)

    def test_a_leading_dot_slash_or_slash_is_the_same_path(self):
        """0.18.6 review F3: `./src/a.py` and `/src/x` against root `src`, and `src/a.py` against root `./src/`."""
        for g in ("./docs/a.md", "/docs/x", "././docs/**"):
            with self.subTest(glob=g):
                self.assertEqual(self.notes([g]), [])
        self.assertEqual(self.notes(["docs/a.md"], roots=("./docs/",)), [])
        self.assertEqual(len(self.notes(["./ci/x"])), 1)

    def test_signal_code_roots_count_when_they_are_the_roots(self):
        self.owned(signal={"codeRoots": ["src/"]}, records={"codeRoots": ["docs/"]},
                   careLimits={"paths": ["docs/a.md"]})
        code, out = self.pre("health")
        self.assertIn("careLimits.paths 'docs/a.md' is under no code root (src/)", out)

    def test_no_care_limits_no_roots_or_a_malformed_one_adds_nothing(self):
        for over in ({"careLimits": {"predictionKeys": ["*.price"]}}, {"careLimits": "x"},
                     {"careLimits": {"paths": [3, ""]}}):
            with self.subTest(over=over):
                self.owned(records={"codeRoots": ["docs/"]}, **over)
                _, out = self.pre("health")
                self.assertNotIn(NOTE, out)
        self.owned(careLimits={"paths": ["ci/x"]})
        _, out = self.pre("health")
        self.assertNotIn(NOTE, out)


def load_tests(loader, tests, pattern):
    """Only this file's own tests: the fixture's module holds the other preflight tests."""
    names = [n for n in CareLimitsUnderCodeRoots.__dict__ if n.startswith("test_")]
    return unittest.TestSuite(CareLimitsUnderCodeRoots(n) for n in sorted(names))


if __name__ == "__main__":
    unittest.main()
