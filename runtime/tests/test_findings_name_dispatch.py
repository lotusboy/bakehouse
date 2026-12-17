"""0.18.8, from the first project: twice its reviewer briefs named the fix round's findings file findings.fix1.md
and findings.fix.md. The stop hook refuses a findings file no review round declares only when the reviewer stops,
after its work. A reviewer dispatch whose brief names a file starting "findings" that no round declares
(record-contracts.json, rounds) is now refused at dispatch (gate dispatch:findings-name), naming the declared pair.
Uses test_gate_events' scratch project and hook helpers; only the tests defined here run from this file.
"""

import unittest

import test_gate_events as ge


class FindingsNameAtDispatch(ge.TestRefusalsWriteOneEvent):
    def brief(self, name):
        rv = self.work / "runs" / "rv"
        rv.mkdir(parents=True, exist_ok=True)
        return (f"Review W1, the re-check of fix round 1.\nRecord folder: {rv}/\n"
                f"Write {name} and its paired mutations file into that record folder.\nStop line: 90,000\n")

    def test_a_brief_naming_an_undeclared_findings_file_is_refused_with_the_declared_pair(self):
        for wrong, fix in (("findings.fix1.md", "findings-fix1.md"), ("findings.fix.md", "findings.md"),
                           ("Findings_Fix2.md", "findings-fix2.md")):
            with self.subTest(name=wrong):
                p = self.hook(self.pre("role:reviewer", self.brief(wrong)))
                self.assertEqual(self.verdict(p), "deny", p.stdout + p.stderr)
                self.assertIn(wrong, p.stdout)
                self.assertIn(fix, p.stdout)
                self.assertEqual(self.refusals()[-1]["gate"], "dispatch:findings-name")

    def test_declared_names_pass(self):
        for name in ("findings.md", "findings-fix1.md", "`findings-fix12.md`"):
            with self.subTest(name=name):
                n = len(self.refusals())
                p = self.hook(self.pre("role:reviewer", self.brief(name)))
                self.assertNotEqual(self.verdict(p), "deny", p.stdout + p.stderr)
                self.assertEqual(len(self.refusals()), n)

    def test_other_md_names_in_a_brief_pass(self):
        p = self.hook(self.pre("role:reviewer", self.brief("findings-fix1.md") + "Inputs: review-fix1.md, notes.md\n"))
        self.assertNotEqual(self.verdict(p), "deny", p.stdout + p.stderr)

    def test_an_engineer_brief_is_not_checked(self):
        p = self.hook(self.pre("role:change:engineer",
                               f"Work order T7: x\nRecord folder: {self.work / 'runs' / 't7'}/\nSee findings.fix1.md.\nStop line: 90,000\n"))
        self.assertNotIn("dispatch:findings-name", [e["gate"] for e in self.refusals()])


def load_tests(loader, tests, pattern):
    """Only this file's own tests: the fixture's module holds the other hook tests."""
    names = [n for n in FindingsNameAtDispatch.__dict__ if n.startswith("test_")]
    return unittest.TestSuite(FindingsNameAtDispatch(n) for n in sorted(names))


if __name__ == "__main__":
    unittest.main()
