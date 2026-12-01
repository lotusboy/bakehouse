"""0.18.7: code roots and three notes of `close --merged`, from 0.18.6's last review.
1. A code root written with a leading / (`/src/`), or one whose .. leaves the repository, is not a repository folder:
   git refuses it as a path (seal-code exited 128). It is refused wherever the binding's code roots are read.
2. Review F1: a root such as `src/..` names the whole repository; --merged says so in a note, unless it is written
   `.` or `./`.
3. Review F2: building the commit of the job's code changes leaves no shared index file in .git when the repository
   sets core.splitIndex.
4. Review F3: the cap message names both walks: the commits that touch the code roots, and all first-parent commits.
Standard library only; every test builds scratch repositories in a temporary folder.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_close_faults as cf  # noqa: E402
import test_lighter_setup as tls  # noqa: E402
import test_run_folders as rf  # noqa: E402


class LeadingSlashRecordsRoot(tls.BadCodeRoots):
    """A records.codeRoots entry with a leading / or a .. that leaves the repository: close, seal-code and the
    measured seal refuse it in one line naming the field, as any malformed records.codeRoots."""
    BAD = (["/src/"], ["src/", "../src/"], ["src/../../x/"], [".."])


class LeadingSlashSignalRoot(tls.BadSignalCodeRoots):
    BAD = (["/src/"], ["src/", "../lib/"])


class WholeTreeRoot(cf.Merge):
    binding = dict(rf.BINDING, signal={"codeRoots": ["src/.."]})

    def test_a_root_that_names_the_whole_repository_is_noted(self):
        self.commit("a", {"src/app.py": "v = 1\n"})
        self.sealed_job({"src/app.py": "v = 2\n"})
        self.squash()
        rc, out = self.merged()
        self.assertEqual(rc, 0, out)
        self.assertIn("the code root src/.. names the whole repository", out)


class DotRootIsNotNoted(cf.Merge):
    binding = dict(rf.BINDING, signal={"codeRoots": ["./"]})

    def test_a_root_written_dot_slash_has_no_whole_repository_note(self):
        self.commit("a", {"src/app.py": "v = 1\n"})
        self.sealed_job({"src/app.py": "v = 2\n"})
        self.squash()
        rc, out = self.merged()
        self.assertEqual(rc, 0, out)
        self.assertNotIn("names the whole repository", out)


class SplitIndex(cf.Merge):
    def test_building_the_job_commit_leaves_no_shared_index(self):
        self.commit("a", {"src/app.py": "v = 1\n"})
        self.git(self.repo, "config", "core.splitIndex", "true")
        self.git(self.repo, "update-index", "--split-index")
        self.sealed_job({"src/app.py": "v = 2\n"})

        def shared():
            return sorted(p.name for p in (self.repo / ".git").glob("sharedindex.*"))

        before, status = shared(), self.git(self.repo, "status", "--porcelain")
        rc, out = self.merged()  # refuses before the merge, after building the job commit
        self.assertEqual(rc, 1, out)
        self.assertEqual(shared(), before)
        self.assertEqual(self.git(self.repo, "status", "--porcelain"), status)


class CapMessageNamesBothWalks(cf.Merge):
    def test_the_cap_message_counts_the_root_commits_and_all_commits(self):
        self.sealed_job({"src/app.py": "v = 2\n"})
        base = self.git(self.repo, "rev-parse", "HEAD")
        tree = self.git(self.repo, "rev-parse", "HEAD^{tree}")
        tip = base
        for i in range(305):  # unrelated commits, made fast: same tree, own message
            tip = self.git(self.repo, "commit-tree", tree, "-p", tip, "-m", f"unrelated {i}")
        self.git(self.repo, "reset", "-q", "--hard", tip)
        rc, out = self.merged()
        self.assertEqual(rc, 1, out)
        self.assertIn("cap of 300", out)
        self.assertIn("walked 0 of the 0 that touch the code roots and the first 300 of all 305", out)


if __name__ == "__main__":
    unittest.main()
