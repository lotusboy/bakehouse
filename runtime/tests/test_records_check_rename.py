"""0.18.39, from the review of v0.18.34 (4 Dec): records-check read a file's first commit with
`git log --diff-filter=A -- <path>`, which takes a `git mv` as the file's add. The rounds flag tells a reviewer to
rename the findings file with `git mv`, so a test added between the review and the rename was refused as "no
commit changed after its findings file was first committed". The first commit now follows renames.
"""
import importlib.util
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

RUNTIME = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("records_check", RUNTIME / "records-check.py")
rc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rc)


class Rename(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name).resolve() / "r"
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env.update(GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t",
                        GIT_COMMITTER_EMAIL="t@t", GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True, env=self.env)

    def tearDown(self):
        self.tmp.cleanup()

    def git(self, *args):
        subprocess.run(["git", "-C", str(self.repo), *args], check=True, capture_output=True, env=self.env)

    def put(self, path, text):
        p = self.repo / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)

    def flow(self, renamed):
        folder = "runs/WO-1-step1-review"
        self.put("tests/test_x.py", "def test_a(): pass\n")
        self.git("add", ".")
        self.git("commit", "-q", "-m", "WO-1 base")
        self.put(f"{folder}/{'findings-2.md' if renamed else 'findings-fix1.md'}", "F-1 a finding\n")
        self.git("add", ".")
        self.git("commit", "-q", "-m", "WO-1 review")
        self.put("tests/test_x.py", "def test_a(): pass\ndef test_b(): pass\n")
        self.git("add", ".")
        self.git("commit", "-q", "-m", "WO-1 test added for the survivor")
        if renamed:
            self.git("mv", f"{folder}/findings-2.md", f"{folder}/findings-fix1.md")
        self.put(f"{folder}/mutations-fix1.json", "[]\n")
        self.git("add", ".")
        self.git("commit", "-q", "-m", "WO-1 rounds named")
        old = dict(os.environ)
        os.environ.clear()
        os.environ.update(self.env)
        try:
            record_at, added, changed_at = rc.history(str(self.repo), "HEAD", {}, "runs")
            return changed_at("WO-1-step1-review")("findings-fix1.md", "mutations-fix1.json")("tests/test_x.py")
        finally:
            os.environ.clear()
            os.environ.update(old)

    def test_a_findings_file_renamed_with_git_mv_keeps_its_first_commit(self):
        self.assertTrue(self.flow(renamed=True))

    def test_a_findings_file_written_under_its_name_is_as_before(self):
        self.assertTrue(self.flow(renamed=False))


if __name__ == "__main__":
    unittest.main()
