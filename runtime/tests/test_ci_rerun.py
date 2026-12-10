"""BK25 (backlog 26, architect Q7(a)): a CI job GitHub never gave a machine does not turn main red. ci.yml runs Ubuntu
only on a push to main and both systems on a pull request; a second workflow re-runs, once, a CI run that ended
cancelled on its first attempt when a cancelled job started no step. It holds `actions: write` only, never checks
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

    def test_it_reruns_once_only_a_cancelled_first_attempt_with_a_job_that_started_no_step(self):
        (cond,) = [x.strip() for x in self.text.splitlines() if x.strip().startswith("if:")]
        self.assertEqual(cond, "if: github.event.workflow_run.conclusion == 'cancelled' && "
                               "github.event.workflow_run.run_attempt == 1")
        self.assertIn('select(.conclusion == "cancelled" and '
                      '([.steps[]? | select(.status != "queued")] | length) == 0)', self.text)
        self.assertEqual(len(re.findall(r'gh api -X POST "repos/\$REPO/actions/runs/\$RUN_ID/rerun-failed-jobs"',
                                        self.text)), 1)


if __name__ == "__main__":
    unittest.main()
