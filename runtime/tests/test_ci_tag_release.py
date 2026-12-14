"""BK34: a release is published by the owner's merge of its release pull request. ci.yml's Tag Release job runs on a
push to main only, after every other job of the run; it alone may write; it reads the version from
.claude-plugin/plugin.json, tags the commit v<version> and publishes the Release "bakehouse <version>" from
CHANGELOG.md's section, refuses when there is no section, and does nothing when the tag and the Release exist.
The workflow is read as text (the standard library has no YAML reader); the job's script is run as written, in a
scratch repository with a stand-in `gh`. Standard library only."""

import os
import re
import stat
import subprocess
import tempfile
import textwrap
import unittest
from pathlib import Path

CI = Path(__file__).resolve().parents[2] / ".github" / "workflows" / "ci.yml"
JOB = "tag-release"


def lines():
    return CI.read_text(encoding="utf-8").splitlines()


def jobs():
    """{job id: its lines} of the workflow's top-level `jobs:` block."""
    ls, out, cur = lines(), {}, None
    for ln in ls[ls.index("jobs:") + 1:]:
        if ln and not ln.startswith(" "):
            break
        m = re.fullmatch(r"  ([A-Za-z0-9_-]+):", ln)
        if m:
            cur = m.group(1)
            out[cur] = []
        elif cur:
            out[cur].append(ln)
    return out


def under(block, key, indent):
    """The stripped non-blank lines under `key:` at `indent` spaces in `block`, up to the next line at that indent or
    less."""
    i = block.index(" " * indent + key + ":")
    out = []
    for ln in block[i + 1:]:
        if ln.strip() and not ln.startswith(" " * (indent + 1)):
            break
        if ln.strip():
            out.append(ln.strip())
    return out


def script():
    """The job's `run: |` script, dedented, as the runner gets it."""
    block = jobs()[JOB]
    i = block.index("        run: |")
    body = []
    for ln in block[i + 1:]:
        if ln.strip() and not ln.startswith(" " * 10):
            break
        body.append(ln)
    return textwrap.dedent("\n".join(body)).strip("\n") + "\n"


class TheJob(unittest.TestCase):
    def test_it_runs_on_a_push_to_main_only(self):
        self.assertIn("    if: github.event_name == 'push' && github.ref == 'refs/heads/main'", jobs()[JOB])

    def test_it_needs_every_other_job_of_the_workflow(self):
        (needs,) = [ln.strip() for ln in jobs()[JOB] if ln.startswith("    needs:")]
        named = [x.strip() for x in needs[len("needs:"):].strip().strip("[]").split(",")]
        self.assertEqual(sorted(named), sorted(j for j in jobs() if j != JOB))
        self.assertEqual(len(named), len(set(named)))

    def test_it_alone_may_write(self):
        self.assertEqual(under(jobs()[JOB], "permissions", 4), ["contents: write"])
        self.assertEqual(under(lines(), "permissions", 0), ["contents: read"])
        self.assertEqual(CI.read_text(encoding="utf-8").count("permissions:"), 2)

    def test_its_actions_are_pinned_by_commit_id(self):
        uses = [ln.strip() for ln in jobs()[JOB] if ln.strip().startswith("- uses:")]
        self.assertTrue(uses)
        for u in uses:
            self.assertRegex(u, r"^- uses: actions/checkout@[0-9a-f]{40} # v\d+\.\d+\.\d+$")

    def test_the_version_comes_from_plugin_json(self):
        s = script()
        self.assertIn("json.load(open('.claude-plugin/plugin.json'))['version']", s)
        self.assertIn('TAG="v$VERSION"', s)

    def test_no_expression_is_written_into_the_script(self):
        self.assertNotIn("${{", script())


class TheScript(unittest.TestCase):
    """The job's script, run in a clone of a scratch origin with a stand-in `gh` that keeps its Releases in a folder."""

    GH = textwrap.dedent("""\
        #!/usr/bin/env bash
        # a stand-in for gh: `release view <tag>` and `release create <tag> ... --notes-file <f>`
        echo "$*" >> "$GH_STATE/calls"
        [ "$1" = release ] || exit 3
        case "$2" in
          view) [ -f "$GH_STATE/release-$3" ] ;;
          create) tag="$3"; git rev-parse -q --verify "refs/tags/$tag" > /dev/null || exit 4
                  while [ "$#" -gt 0 ]; do [ "$1" = --notes-file ] && cp "$2" "$GH_STATE/release-$tag"; shift; done ;;
          *) exit 3 ;;
        esac
        """)

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.origin = self.tmp / "origin.git"
        self.work = self.tmp / "work"
        self.state = self.tmp / "gh"
        self.runner = self.tmp / "runner"
        for d in (self.state, self.runner, self.tmp / "bin"):
            d.mkdir()
        gh = self.tmp / "bin" / "gh"
        gh.write_text(self.GH)
        gh.chmod(gh.stat().st_mode | stat.S_IXUSR)
        self.git("init", "-q", "--bare", str(self.origin), cwd=self.tmp)
        self.git("clone", "-q", str(self.origin), str(self.work), cwd=self.tmp)

    def tearDown(self):
        subprocess.run(["rm", "-rf", str(self.tmp)], check=True)

    def git(self, *args, cwd=None):
        return subprocess.run(["git", *args], cwd=cwd or self.work, check=True, capture_output=True,
                              text=True).stdout.strip()

    def commit(self, version, changelog):
        (self.work / ".claude-plugin").mkdir(exist_ok=True)
        (self.work / ".claude-plugin" / "plugin.json").write_text('{"name": "bakehouse", "version": "%s"}\n' % version)
        if changelog is not None:
            (self.work / "CHANGELOG.md").write_text(changelog, encoding="utf-8")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", version + ": version")
        self.git("push", "-q", "origin", "HEAD:main")

    def run_job(self):
        env = dict(os.environ, PATH=f"{self.tmp / 'bin'}{os.pathsep}{os.environ['PATH']}", GH_STATE=str(self.state),
                   RUNNER_TEMP=str(self.runner))
        return subprocess.run(["bash", "-c", script()], cwd=self.work, env=env, capture_output=True, text=True)

    def origin_tags(self):
        return self.git("for-each-ref", "--format=%(refname:short)", "refs/tags", cwd=self.origin).split()

    def calls(self):
        f = self.state / "calls"
        return f.read_text().splitlines() if f.exists() else []

    LOG = ("# Changelog\n\nHow a release is made: a heading `## [X.Y.Z] — <title>` per release.\n\n"
           "## [1.2.3] — the new one\n\nWhat changed.\n\n- one\n\n## [1.2.2] — the old one\n\nOlder notes.\n")

    def test_it_tags_the_commit_and_publishes_the_release_from_the_section(self):
        self.commit("1.2.3", self.LOG)
        r = self.run_job()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.origin_tags(), ["v1.2.3"])
        self.assertEqual(self.git("rev-parse", "v1.2.3^{commit}", cwd=self.origin), self.git("rev-parse", "HEAD"))
        self.assertEqual(self.git("cat-file", "-t", "v1.2.3", cwd=self.origin), "tag")
        self.assertEqual(self.git("for-each-ref", "--format=%(contents:subject)", "refs/tags/v1.2.3",
                                  cwd=self.origin), "v1.2.3 — the new one")
        (create,) = [c for c in self.calls() if c.startswith("release create")]
        self.assertRegex(create, r"^release create v1\.2\.3 --verify-tag --latest --title bakehouse 1\.2\.3 "
                                 r"--notes-file \S+$")
        self.assertEqual((self.state / "release-v1.2.3").read_text(encoding="utf-8"),
                         "bakehouse 1.2.3: the new one\n\nWhat changed.\n\n- one\n\n")

    def test_it_refuses_naming_why_when_the_changelog_has_no_section_for_the_version(self):
        self.commit("1.2.4", self.LOG)
        r = self.run_job()
        self.assertEqual(r.returncode, 1)
        self.assertIn("CHANGELOG.md has no section for 1.2.4", r.stdout)
        self.assertIn("refusing to tag or publish v1.2.4", r.stdout)
        self.assertEqual(self.origin_tags(), [])
        self.assertFalse([c for c in self.calls() if c.startswith("release create")])

    def test_it_refuses_with_no_changelog_or_a_heading_with_no_notes(self):
        for log in (None, "# Changelog\n\n## [1.2.3] — a title\n\n## [1.2.2] — older\n\nnotes\n"):
            with self.subTest(changelog=log):
                if log is None:
                    (self.work / "CHANGELOG.md").unlink(missing_ok=True)
                self.commit("1.2.3", log)
                r = self.run_job()
                self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
                self.assertIn("CHANGELOG.md has no section for 1.2.3", r.stdout)
                self.assertEqual(self.origin_tags(), [])

    def test_it_does_nothing_when_the_tag_and_the_release_exist(self):
        self.commit("1.2.3", self.LOG)
        self.git("tag", "-a", "v1.2.3", "-m", "made before")
        self.git("push", "-q", "origin", "v1.2.3")
        (self.state / "release-v1.2.3").write_text("made before\n")
        r = self.run_job()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("v1.2.3 is tagged and has its Release: nothing to do.", r.stdout)
        self.assertEqual(self.git("for-each-ref", "--format=%(contents:subject)", "refs/tags/v1.2.3",
                                  cwd=self.origin), "made before")
        self.assertEqual(self.calls(), ["release view v1.2.3"])

    def test_with_the_tag_there_it_publishes_only_the_release(self):
        self.commit("1.2.3", self.LOG)
        self.git("tag", "-a", "v1.2.3", "-m", "made before")
        self.git("push", "-q", "origin", "v1.2.3")
        r = self.run_job()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.git("for-each-ref", "--format=%(contents:subject)", "refs/tags/v1.2.3",
                                  cwd=self.origin), "made before")
        self.assertTrue((self.state / "release-v1.2.3").read_text(encoding="utf-8").startswith(
            "bakehouse 1.2.3: the new one\n"))

    def test_with_the_release_there_it_makes_only_the_tag(self):
        self.commit("1.2.3", self.LOG)
        (self.state / "release-v1.2.3").write_text("made before\n")
        r = self.run_job()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.origin_tags(), ["v1.2.3"])
        self.assertFalse([c for c in self.calls() if c.startswith("release create")])


if __name__ == "__main__":
    unittest.main()
