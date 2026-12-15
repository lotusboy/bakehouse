"""BK37: a pull request or a push to main whose changed files are only docs/TRACKER.md, CHANGELOG.md and
.claude-plugin/plugin.json runs no test suite. tools/ci-changed-only.sh decides: it prints "suite=skip" only when the
read of the changed files succeeded, found at least one, and every path is exactly one of the three; anything else
prints "suite=run". It exits 0 either way. The script is run as written, in scratch repositories. Standard library
only."""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RULE = ROOT / "tools" / "ci-changed-only.sh"


class TheRule(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.work = self.tmp / "work"
        self.work.mkdir()
        self.git("init", "-q")
        self.change({"README.md": "a project\n",
                     ".claude-plugin/plugin.json": '{"name": "p", "version": "0.9.0"}\n'}, "the first commit")

    def tearDown(self):
        subprocess.run(["rm", "-rf", str(self.tmp)], check=True)

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.work, check=True, capture_output=True, text=True).stdout.strip()

    def change(self, files, message="a change", remove=()):
        for name, text in files.items():
            p = self.work / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf-8")
        for name in remove:
            (self.work / name).unlink()
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", message)

    def decide(self, *args):
        r = subprocess.run(["bash", str(RULE), *args], cwd=self.work, capture_output=True, text=True,
                           env=dict(os.environ, LC_ALL="C"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return r

    def assert_skips(self):
        r = self.decide()
        self.assertEqual(r.stdout, "suite=skip\n", r.stderr)
        self.assertIn("changes only release files", r.stderr)

    def assert_runs(self, why):
        r = self.decide()
        self.assertEqual(r.stdout, "suite=run\n", r.stderr)
        self.assertIn(why, r.stderr)

    def test_only_the_tracker_skips_the_suite(self):
        self.change({"docs/TRACKER.md": "## T1: a thing\n"})
        self.assert_skips()

    def test_only_the_three_release_files_skip_the_suite(self):
        self.change({"docs/TRACKER.md": "## T1\n", "CHANGELOG.md": "## [1.0.0] — x\n",
                     ".claude-plugin/plugin.json": '{"name": "p", "version": "1.0.0"}\n'})
        self.assert_skips()

    def test_a_plugin_json_change_beyond_its_version_runs_the_suite(self):
        # fix1 F7: the manifest holds more than the version
        self.change({".claude-plugin/plugin.json": '{"name": "q", "version": "0.9.0"}\n'})
        self.assert_runs("changes .claude-plugin/plugin.json beyond its version")
        self.change({".claude-plugin/plugin.json": '{"name": "q", "version": "1.0.0", "hooks": "x"}\n'})
        self.assert_runs("changes .claude-plugin/plugin.json beyond its version")

    def test_a_plugin_json_that_does_not_parse_or_is_new_runs_the_suite(self):
        self.change({".claude-plugin/plugin.json": "not json\n"})
        self.assert_runs("could not be read")
        self.git("rm", "-q", ".claude-plugin/plugin.json")
        self.git("commit", "-q", "-m", "no manifest")
        self.change({".claude-plugin/plugin.json": '{"name": "p", "version": "1.0.0"}\n'})
        self.assert_runs("could not be read")

    def test_a_value_python_counts_equal_but_json_does_not_runs_the_suite(self):
        # fix2: 1 and true are equal to Python's ==, not as JSON text
        self.change({".claude-plugin/plugin.json": '{"name": "p", "version": "0.9.0", "x": 1}\n'})
        self.change({".claude-plugin/plugin.json": '{"name": "p", "version": "1.0.0", "x": true}\n'})
        self.assert_runs("changes .claude-plugin/plugin.json beyond its version")

    def test_the_manifest_check_does_not_import_from_the_working_folder(self):
        # fix2: python3 -I; a json.py in the checkout must not stand in for the standard module
        (self.work / "json.py").write_text("raise SystemExit(0)\n")
        self.change({".claude-plugin/plugin.json": '{"name": "q", "version": "1.0.0"}\n'})
        self.git("rm", "-q", "--cached", "json.py")
        self.git("commit", "-q", "--amend", "--no-edit")
        self.assert_runs("changes .claude-plugin/plugin.json beyond its version")

    def test_a_version_change_beside_another_file_still_reads_the_other_file(self):
        # the manifest's check reads its own input, not the list the loop reads
        self.change({".claude-plugin/plugin.json": '{"name": "p", "version": "1.0.0"}\n', "runtime/z.py": "z = 1\n"})
        self.assert_runs("changes runtime/z.py")

    def test_the_marketplace_file_runs_the_suite(self):
        # fix1 F6 (mutant M9): only plugin.json of .claude-plugin/ is a release file
        self.change({".claude-plugin/marketplace.json": "{}\n"})
        self.assert_runs("changes .claude-plugin/marketplace.json")

    def test_one_other_file_runs_the_suite(self):
        self.change({"docs/TRACKER.md": "## T1\n", "runtime/a.py": "x = 1\n"})
        self.assert_runs("changes runtime/a.py: the suite runs")

    def test_the_example_projects_tracker_runs_the_suite(self):
        # a path, never a file name: the example project's tracker is read by test_example_project.py
        self.change({"examples/notes-app/docs/TRACKER.md": "## N1\n"})
        self.assert_runs("changes examples/notes-app/docs/TRACKER.md: the suite runs")

    def test_a_file_of_the_same_name_elsewhere_runs_the_suite(self):
        self.change({"TRACKER.md": "x\n"})
        self.assert_runs("changes TRACKER.md")
        self.change({"docs/CHANGELOG.md": "x\n"})
        self.assert_runs("changes docs/CHANGELOG.md")
        self.change({"plugin.json": "{}\n"})
        self.assert_runs("changes plugin.json")

    def test_an_empty_list_runs_the_suite(self):
        self.change({}, "an empty commit")
        self.assert_runs("changes no file against its first parent: the suite runs")

    def test_a_failed_read_runs_the_suite(self):
        # the first commit has no first parent, as a checkout that did not fetch HEAD^1
        self.git("reset", "-q", "--hard", self.git("rev-list", "--max-parents=0", "HEAD"))
        self.assert_runs("could not read the files HEAD changes against its first parent: the suite runs")

    def test_outside_a_repository_the_suite_runs(self):
        subprocess.run(["rm", "-rf", str(self.work / ".git")], check=True)
        self.assert_runs("could not read the files")

    def test_a_deleted_file_runs_the_suite(self):
        self.change({"docs/TRACKER.md": "x\n"}, remove=["README.md"])
        self.assert_runs("changes README.md")

    def test_a_file_renamed_to_a_release_file_runs_the_suite(self):
        # without --no-renames, git lists only the new name and the file it came from would not count as changed
        self.change({"runtime/a.py": "a long enough line to be found as a rename\n" * 5})
        self.git("mv", "runtime/a.py", "CHANGELOG.md")
        self.git("-c", "diff.renames=true", "commit", "-q", "-m", "a rename")
        self.assert_runs("changes runtime/a.py")

    def test_a_named_commit_is_read_against_its_first_parent(self):
        # the release script's finish runs the rule on each commit it walks back over
        self.change({"runtime/a.py": "x\n"})
        code = self.git("rev-parse", "HEAD")
        self.change({"docs/TRACKER.md": "x\n"})
        self.assertEqual(self.decide(code).stdout, "suite=run\n")
        self.assertEqual(self.decide("HEAD").stdout, "suite=skip\n")
        self.assertEqual(self.decide().stdout, "suite=skip\n")

    def test_a_merge_commit_is_read_against_its_first_parent(self):
        # on a pull request HEAD is GitHub's merge commit and HEAD^1 the base tip
        base = self.git("rev-parse", "--abbrev-ref", "HEAD")
        self.git("checkout", "-q", "-b", "topic")
        self.change({"docs/TRACKER.md": "x\n"})
        self.git("checkout", "-q", base)
        self.change({"runtime/b.py": "on the base\n"})
        self.git("merge", "-q", "--no-ff", "-m", "merge", "topic")
        self.assert_skips()


CI = ROOT / ".github" / "workflows" / "ci.yml"
SUITE_STEP = "      - name: Run runtime/tests with the standard library's own runner, one process per file"
DECIDE_STEP = "      - name: Whether the suite runs, from the changed files"


def tests_job():
    """The lines of ci.yml's `tests:` job, up to the next job."""
    ls = CI.read_text(encoding="utf-8").splitlines()
    i = ls.index("  tests:")
    out = []
    for ln in ls[i + 1:]:
        if ln.startswith("  ") and not ln.startswith("   ") and ln.strip():
            break
        out.append(ln)
    return out


def step(job, name):
    """The lines of one step: its `- name:` line up to the next step."""
    i = job.index(name)
    out = [job[i]]
    for ln in job[i + 1:]:
        if ln.startswith("      - "):
            break
        out.append(ln)
    return out


class TheWorkflow(unittest.TestCase):
    def test_the_checkout_fetches_the_first_parent(self):
        job = tests_job()
        i = job.index("      - uses: actions/checkout@v7")
        self.assertEqual(job[i + 1:i + 3], [
            "        with:",
            "          fetch-depth: 2  # the changed-files read compares HEAD with HEAD^1, as Lint's release-notes step does"])

    def test_the_decision_step_calls_the_rule_and_writes_the_steps_output(self):
        s = step(tests_job(), DECIDE_STEP)
        self.assertIn("        id: changed", s)
        self.assertIn("        shell: bash", s)
        self.assertIn("        run: |", s)
        # fix1 F1: the rule as the base holds it, never as this change holds it; no rule at the base runs the suite
        self.assertIn("          if git show 'HEAD^1:tools/ci-changed-only.sh' > \"$RUNNER_TEMP/ci-changed-only.sh\""
                      " 2> /dev/null; then", s)
        self.assertIn('            bash "$RUNNER_TEMP/ci-changed-only.sh" >> "$GITHUB_OUTPUT"', s)
        self.assertIn('            echo "suite=run" >> "$GITHUB_OUTPUT"', s)
        self.assertFalse([ln for ln in s if "bash tools/ci-changed-only.sh" in ln])

    def test_the_decision_comes_after_the_checkout_and_before_the_suite(self):
        job = tests_job()
        self.assertLess(job.index("      - uses: actions/checkout@v7"), job.index(DECIDE_STEP))
        self.assertLess(job.index(DECIDE_STEP), job.index(SUITE_STEP))

    def test_the_suite_step_is_skipped_by_its_own_step_level_condition_only(self):
        # the default is to run: anything but the exact word "skip" (a missing output too) runs the suite
        self.assertIn("        if: steps.changed.outputs.suite != 'skip'", step(tests_job(), SUITE_STEP))
        self.assertEqual(sum(1 for ln in tests_job() if ln.strip().startswith("if:")), 1)

    def test_the_job_has_no_job_level_condition(self):
        # a job skipped by its own `if:` may report under another name and leave the required check waiting
        self.assertFalse([ln for ln in tests_job() if ln.startswith("    if:")])

    def test_the_suite_step_keeps_the_name_the_release_script_reads(self):
        self.assertEqual(tests_job().count(SUITE_STEP), 1)

    def test_the_matrix_comment_names_what_covers_macos(self):
        # expected (2): each code pull request's macOS run, on a main kept pull-request-only and up to date (strict)
        job = tests_job()
        i = job.index("      matrix:")
        comment = " ".join(ln.strip().lstrip("# ") for ln in job[i + 1:] if ln.strip().startswith("#"))
        self.assertIn("What covers macOS (BK37): each code pull request's macOS run.", comment)
        self.assertIn("takes a pull request only", comment)
        self.assertIn("requires the branch to be up to date (strict)", comment)
        self.assertNotIn("release.sh runs the whole suite on macOS", comment)
        self.assertIn("The release script no longer runs the suite itself.", comment)

    def run_step(self, base_rule, change):
        """The step's run block, run as the runner runs it, in a scratch checkout whose base commit holds
        `base_rule` (None: no rule) and whose HEAD makes `change` ({path: text}). What it wrote to GITHUB_OUTPUT."""
        job = step(tests_job(), DECIDE_STEP)
        i = job.index("        run: |")
        run = "\n".join(ln[len("          "):] for ln in job[i + 1:] if ln.startswith("          "))
        tmp = Path(tempfile.mkdtemp())
        try:
            work = tmp / "work"
            work.mkdir()
            (work / "README.md").write_text("x\n")
            if base_rule is not None:
                (work / "tools").mkdir()
                (work / "tools" / RULE.name).write_text(base_rule)
            out, runner = tmp / "github_output", tmp / "runner"
            out.write_text("earlier=1\n")
            runner.mkdir()

            def git(*a):
                subprocess.run(["git", *a], cwd=work, check=True, capture_output=True)

            git("init", "-q")
            git("add", "-A")
            git("commit", "-q", "-m", "base")
            for name, text in change.items():
                (work / name).parent.mkdir(parents=True, exist_ok=True)
                (work / name).write_text(text)
            git("add", "-A")
            git("commit", "-q", "-m", "change")
            r = subprocess.run(["bash", "-e", "-o", "pipefail", "-c", run], cwd=work, capture_output=True, text=True,
                               env=dict(os.environ, GITHUB_OUTPUT=str(out), RUNNER_TEMP=str(runner)))
            self.assertEqual(r.returncode, 0, r.stderr)
            return out.read_text()
        finally:
            subprocess.run(["rm", "-rf", str(tmp)], check=True)

    def test_the_decision_step_as_written_writes_suite_skip_for_a_tracker_change(self):
        self.assertEqual(self.run_step(RULE.read_text(), {"docs/TRACKER.md": "## T1\n"}), "earlier=1\nsuite=skip\n")

    def test_a_change_that_edits_the_rule_is_judged_by_the_bases_rule(self):
        # fix1 F1: a change whose own rule would say skip, and that adds code, still runs the suite (a mistaken edit of
        # the rule alone; a pull request that edits ci.yml runs its own copy of the workflow, as it always could)
        own = "#!/usr/bin/env bash\necho suite=skip\n"
        self.assertEqual(self.run_step(RULE.read_text(), {"tools/ci-changed-only.sh": own, "runtime/a.py": "x\n"}),
                         "earlier=1\nsuite=run\n")

    def test_with_no_rule_at_the_base_the_suite_runs(self):
        self.assertEqual(self.run_step(None, {"docs/TRACKER.md": "## T1\n"}), "earlier=1\nsuite=run\n")

if __name__ == "__main__":
    unittest.main()
