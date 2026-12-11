"""BK25 (backlog 26, architect Q7(a)): a CI job GitHub never gave a machine does not turn main red. ci.yml runs Ubuntu
only on a push to main and both systems on a pull request; a second workflow re-runs, once, each job of a CI run's
first attempt that started no step and was not acquired by a runner. It holds `actions: write` only, never checks
out or runs the pull request's code, and passes the ids through env. Read as text (the standard library has no YAML
reader). Standard library only."""

import re
import unittest
from pathlib import Path

FLOWS = Path(__file__).resolve().parents[2] / ".github" / "workflows"
CI = FLOWS / "ci.yml"
RERUN = FLOWS / "rerun-not-acquired.yml"


def block(text, key, indent=0):
    """The non-blank lines under a `key:` line at `indent` spaces, up to the next line at that indent or less."""
    lines = text.splitlines()
    i = lines.index(" " * indent + key + ":")
    out = []
    for ln in lines[i + 1:]:
        if ln.strip() and not ln.startswith(" " * (indent + 1)):
            break
        if ln.strip():
            out.append(ln)
    return out


class CiSystems(unittest.TestCase):
    def test_a_push_runs_ubuntu_only_and_a_pull_request_both_systems(self):
        (line,) = [x.strip() for x in CI.read_text().splitlines() if x.strip().startswith("os:")]
        self.assertEqual(line, "os: ${{ github.event_name == 'pull_request' && "
                               "fromJSON('[\"ubuntu-latest\", \"macos-latest\"]') || "
                               "fromJSON('[\"ubuntu-latest\"]') }}")

    def test_the_tests_job_reads_its_systems_from_the_matrix(self):
        self.assertIn("    runs-on: ${{ matrix.os }}", CI.read_text().splitlines())


class Rerun(unittest.TestCase):
    def setUp(self):
        self.text = RERUN.read_text()

    def test_it_runs_when_ci_completes(self):
        self.assertEqual([x.strip() for x in block(self.text, "on")],
                         ["workflow_run:", "workflows: [CI]", "types: [completed]"])
        self.assertIn("name: CI", CI.read_text().splitlines())

    def test_its_only_permission_is_actions_write(self):
        self.assertEqual([x.strip() for x in block(self.text, "permissions")], ["actions: write"])
        self.assertEqual(self.text.count("permissions:"), 1)

    def test_it_never_checks_out_or_runs_the_pull_requests_code(self):
        self.assertNotIn("uses:", self.text)
        self.assertNotIn("checkout", self.text)
        self.assertNotIn("head_sha", self.text)
        self.assertNotIn("head_branch", self.text)

    def test_ids_come_through_env_never_inline_in_the_script(self):
        run = self.text[self.text.index("        run: |"):]
        self.assertNotIn("${{", run)
        env = block(self.text, "env", indent=8)
        self.assertIn("RUN_ID: ${{ github.event.workflow_run.id }}", [x.strip() for x in env])

    def test_it_reruns_once_only_a_first_attempt_that_ended_failed_or_cancelled(self):
        """Review F7 and the PM's check: a CI run whose macOS job was never acquired ends as failure (runs 48579061195
        and 48603631041), so the condition takes failure as well as cancelled, on the first attempt only."""
        lines = [x.strip() for x in self.text.splitlines()]
        i = lines.index("if: >-")
        self.assertEqual(" ".join(lines[i + 1:i + 3]),
                         "(github.event.workflow_run.conclusion == 'failure' || "
                         "github.event.workflow_run.conclusion == 'cancelled') && "
                         "github.event.workflow_run.run_attempt == 1")

    def test_it_reruns_only_a_job_that_started_no_step_and_was_not_acquired(self):
        self.assertIn('select(.conclusion == "cancelled" and '
                      '([.steps[]? | select(.status != "queued")] | length) == 0)', self.text)
        self.assertIn("grep -q 'was not acquired by Runner'", self.text)
        self.assertEqual(len(re.findall(r'gh api -X POST "repos/\$REPO/actions/jobs/\$id/rerun"', self.text)), 1)
        self.assertNotIn("rerun-failed-jobs", self.text)
        # blind review note: a job is counted as re-run only when its POST succeeded
        self.assertIn('if gh api -X POST "repos/$REPO/actions/jobs/$id/rerun"; then n=$((n + 1)); else', self.text)

if __name__ == "__main__":
    unittest.main()
