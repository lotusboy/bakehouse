"""BK26: one git-hook launcher per clone (work order BK26 and its amendment 1, docs/TRACKER.md). The launcher is
bakehouse/git-hook in the clone's common git folder; a session start works on its own project's launcher only and
moves it only when its target is gone, or is an older version folder beside the session's own root; move-over
rewrites marked hooks that exec any other path; the machine folder's git-hook is never written or deleted.
Standard library only. Each test builds scratch git repos, plugin roots and a scratch machine folder (test_setup's
Base); nothing outside a temporary folder is read or written.
python3 -m unittest runtime/tests/test_hook_launcher.py
"""
import json
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
RUNTIME = TESTS.parent
sys.path.insert(0, str(RUNTIME))
sys.path.insert(0, str(TESTS))
import bakehouse_setup  # noqa: E402
import test_setup as ts  # noqa: E402

SCRIPTS = ("predict-gate.sh", "ops-gap.sh")


class Case(ts.Base):
    def plugin_root(self, version, folder=None, parent=None):
        """A plugin root at <parent>/<folder>, by default a version folder in a scratch plugin cache folder: its two
        hook scripts executable, its .claude-plugin/plugin.json naming version (none when version is None)."""
        root = (parent or self.tmp / "cache" / "bakehouse") / (folder or version)
        (root / "runtime").mkdir(parents=True)
        for script in SCRIPTS:
            (root / "runtime" / script).write_text("#!/bin/sh\nexit 0\n")
            (root / "runtime" / script).chmod(0o755)
        if version is not None:
            (root / ".claude-plugin").mkdir()
            (root / ".claude-plugin" / "plugin.json").write_text(json.dumps({"name": "bakehouse", "version": version}))
        return root

    def launcher_of(self, repo):
        return repo / ".git" / "bakehouse" / "git-hook"

    def target(self, repo):
        return bakehouse_setup.launcher_target(self.launcher_of(repo))

    def start(self, folder, root):
        """The SessionStart hook in folder, on this interpreter, with root as $CLAUDE_PLUGIN_ROOT."""
        p = subprocess.run([sys.executable, str(ts.SESSION_START)], capture_output=True, text=True, cwd=str(folder),
                           env={**self.env, "CLAUDE_PROJECT_DIR": str(folder), "CLAUDE_PLUGIN_ROOT": str(root)})
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertNotIn("could not retarget", p.stderr)
        return p.stdout

    def set_up(self, repo):
        rc, out = self.setup_in(repo)
        self.assertEqual(rc, 0, out)

    def stub_hooks(self, repo, launcher):
        """The hooks an older `bakehouse setup` wrote: marked, exec'ing launcher."""
        for name in ("pre-commit", "post-commit"):
            bakehouse_setup.write_atomic(self.hook(repo, name), bakehouse_setup.hook_stub(launcher, name))


class Placement(Case):
    def test_setup_writes_the_launcher_in_the_clones_git_folder_and_the_hooks_exec_it(self):
        self.set_up(self.repo)
        launcher = self.launcher_of(self.repo)
        self.assertEqual(bakehouse_setup.launcher_path(self.repo), launcher)
        self.assertEqual(self.target(self.repo), str(ts.ROOT))
        self.assertTrue(os.access(launcher, os.X_OK))
        for name in ("pre-commit", "post-commit"):
            self.assertEqual(self.hook(self.repo, name).read_text(), bakehouse_setup.hook_stub(launcher, name))
        self.assertFalse(self.machine.exists())

    def test_a_linked_worktree_shares_its_main_clones_launcher(self):
        self.set_up(self.repo)
        wt = self.tmp / "wt"
        self.git(self.repo, "worktree", "add", "-q", "-b", "side", str(wt))
        self.assertEqual(bakehouse_setup.launcher_path(wt), self.launcher_of(self.repo))
        self.assertEqual(bakehouse_setup.launcher_path(self.repo / ".team"), self.launcher_of(self.repo))
        bakehouse_setup.write_launcher(self.tmp / "gone", self.repo)
        new = self.plugin_root("0.18.47")
        self.start(wt, new)
        self.assertEqual(self.target(self.repo), str(new))
        self.assertTrue((wt / ".git").is_file())  # no launcher of its own

    def test_a_lane_clone_gets_its_own_launcher(self):
        self.set_up(self.repo)
        before = self.launcher_of(self.repo).read_text()
        lane = self.tmp / "lane"
        self.git(self.tmp, "clone", "-q", str(self.repo), str(lane))
        rc, out = self.setup_in(lane, "--pointer", str(self.repo))
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.target(lane), str(ts.ROOT))
        for name in ("pre-commit", "post-commit"):
            self.assertEqual(self.hook(lane, name).read_text(),
                             bakehouse_setup.hook_stub(self.launcher_of(lane), name))
        self.assertEqual(self.launcher_of(self.repo).read_text(), before)
        self.assertFalse(self.machine.exists())

    def test_a_session_start_in_one_project_leaves_another_projects_launcher(self):
        other = self.make_repo("other", {"owned": True})
        old = self.plugin_root("0.18.9")
        for repo in (self.repo, other):
            self.set_up(repo)
            bakehouse_setup.write_launcher(old, repo)
        before = self.launcher_of(other).read_text()
        new = self.plugin_root("0.18.47")
        self.start(self.repo, new)
        self.assertEqual(self.target(self.repo), str(new))
        self.assertEqual(self.launcher_of(other).read_text(), before)


class VersionRule(Case):
    def moved(self, target, root):
        """Whether a session start with root moves this project's launcher from target."""
        bakehouse_setup.write_launcher(target, self.repo)
        self.start(self.repo, root)
        return self.target(self.repo) == str(root)

    def test_newer_moves_older_and_equal_at_another_path_are_left(self):
        self.set_up(self.repo)
        v46, v47, v48 = (self.plugin_root(v) for v in ("0.18.46", "0.18.47", "0.18.48"))
        twin = self.plugin_root("0.18.47", folder="0.18.47-copy")
        self.assertTrue(self.moved(v46, v47))
        self.assertFalse(self.moved(v48, v47))
        self.assertEqual(self.target(self.repo), str(v48))
        self.assertFalse(self.moved(twin, v47))

    def test_versions_compare_as_numbers_not_as_text(self):
        self.set_up(self.repo)
        v9, v47 = self.plugin_root("0.18.9"), self.plugin_root("0.18.47")
        self.assertTrue(self.moved(v9, v47))
        self.assertFalse(self.moved(v47, v9))
        self.assertEqual(bakehouse_setup.plugin_version(v9), (0, 18, 9))
        self.assertLess(bakehouse_setup.plugin_version(v9), bakehouse_setup.plugin_version(v47))

    def test_a_gone_target_is_moved_whatever_its_version_or_place(self):
        self.set_up(self.repo)
        new = self.plugin_root("0.18.47")
        for script in SCRIPTS:
            with self.subTest(not_executable=script):
                newer = self.plugin_root("0.19.0", folder=f"0.19.0-{script}")
                (newer / "runtime" / script).chmod(0o644)
                self.assertTrue(self.moved(newer, new))
        missing = self.plugin_root("0.19.1")
        (missing / "runtime" / "predict-gate.sh").unlink()
        self.assertTrue(self.moved(missing, new))
        self.assertTrue(self.moved(self.tmp / "deleted", new))
        copy = self.plugin_root("9.9.9", parent=self.tmp / "copies")
        (copy / "runtime" / "ops-gap.sh").chmod(0o644)
        self.assertTrue(self.moved(copy, new))

    def test_an_unreadable_version_is_left_by_a_session_start_and_moved_by_setup(self):
        self.set_up(self.repo)
        new = self.plugin_root("0.18.47")
        for name, target in (("no plugin.json", self.plugin_root(None, folder="0.18.1")),
                             ("not X.Y.Z", self.plugin_root("0.18.2-rc1"))):
            with self.subTest(target=name):
                self.assertFalse(self.moved(target, new))
                self.set_up(self.repo)
                self.assertEqual(self.target(self.repo), str(ts.ROOT))
        # the session root's own version unreadable: left as well
        self.assertFalse(self.moved(self.plugin_root("0.18.3"), self.plugin_root(None, folder="0.18.99")))

    def test_a_local_copy_outside_the_cache_folder_is_left_by_a_session_start_and_moved_by_setup(self):
        self.set_up(self.repo)
        copy = self.plugin_root("0.0.1", folder="bakehouse", parent=self.tmp / "copies")
        self.assertFalse(self.moved(copy, self.plugin_root("0.18.47")))
        self.assertEqual(self.target(self.repo), str(copy))
        self.set_up(self.repo)
        self.assertEqual(self.target(self.repo), str(ts.ROOT))

    def test_the_cache_folder_is_compared_through_a_symlink(self):
        # fix1 (F7): the session's root, or the launcher's target, may name the cache folder through a link
        self.set_up(self.repo)
        v9, v47 = self.plugin_root("0.18.9"), self.plugin_root("0.18.47")
        link = self.tmp / "link"
        link.symlink_to(self.tmp / "cache", target_is_directory=True)
        self.assertTrue(self.moved(v9, link / "bakehouse" / "0.18.47"))
        self.assertTrue(self.moved(link / "bakehouse" / "0.18.9", v47))
        self.assertFalse(self.moved(link / "bakehouse" / "0.18.47", v9))

    def test_plugin_version_reads_only_x_y_z(self):
        root = self.tmp / "r"
        self.assertIsNone(bakehouse_setup.plugin_version(root))
        meta = root / ".claude-plugin" / "plugin.json"
        meta.parent.mkdir(parents=True)
        for text, want in (('{"version": "0.18.47"}', (0, 18, 47)), ('{"version": "10.0.0"}', (10, 0, 0)),
                           ("not json", None), ("[]", None), ('"0.1.2"', None), ("{}", None),
                           ('{"version": 1}', None), ('{"version": "0.18"}', None), ('{"version": "0.18.4.7"}', None),
                           ('{"version": "0.19.0-rc1"}', None), ('{"version": " 0.1.2"}', None),
                           ('{"version": "0.1.\\u0662"}', None)):
            with self.subTest(text=text):
                meta.write_text(text)
                self.assertEqual(bakehouse_setup.plugin_version(root), want)


class MoveOver(Case):
    def test_hooks_that_exec_the_machine_launcher_are_moved_to_the_clones_own(self):
        self.set_up(self.repo)
        machine = self.machine / "git-hook"
        bakehouse_setup.write_atomic(machine, bakehouse_setup.LAUNCHER.replace("@ROOT@", str(ts.ROOT)))
        self.stub_hooks(self.repo, machine)
        self.launcher_of(self.repo).unlink()
        before = machine.read_text()
        new = self.plugin_root("0.18.1")  # the session's own root, whatever its version
        self.start(self.repo, new)
        self.assertEqual(self.target(self.repo), str(new))
        for name in ("pre-commit", "post-commit"):
            self.assertEqual(self.hook(self.repo, name).read_text(), self.hook_text(name))
        self.assertEqual(machine.read_text(), before)

    def test_a_copied_clone_is_moved_to_its_own_launcher(self):
        self.set_up(self.repo)
        copy = self.tmp / "copy"
        shutil.copytree(self.repo, copy, symlinks=True)
        before = {n: self.hook(self.repo, n).read_text() for n in ("pre-commit", "post-commit")}
        self.assertIn(str(self.launcher_of(self.repo)), self.hook(copy, "pre-commit").read_text())
        launcher = self.launcher_of(self.repo).read_text()
        new = self.plugin_root("0.18.47")
        self.start(copy, new)
        self.assertEqual(self.target(copy), str(ts.ROOT))  # fix1 (F2): the copied launcher keeps its target
        for name in ("pre-commit", "post-commit"):
            self.assertEqual(self.hook(copy, name).read_text(), self.hook_text(name, copy))
            self.assertEqual(self.hook(self.repo, name).read_text(), before[name])
        self.assertEqual(self.launcher_of(self.repo).read_text(), launcher)

    def test_move_over_keeps_an_existing_launchers_target_unless_the_version_rule_moves_it(self):
        # fix1 (F2): an older copy's `bakehouse setup` run again pointed the hooks at the machine launcher
        machine = self.machine / "git-hook"
        v9, v47, v48 = (self.plugin_root(v) for v in ("0.18.9", "0.18.47", "0.18.48"))
        copy = self.plugin_root("0.0.1", folder="bakehouse", parent=self.tmp / "copies")
        self.set_up(self.repo)
        for chosen, session, want in ((v47, v9, v47), (copy, v48, copy), (v47, v48, v48)):
            with self.subTest(chosen=chosen.name, session=session.name):
                bakehouse_setup.write_launcher(chosen, self.repo)
                self.stub_hooks(self.repo, machine)
                self.start(self.repo, session)
                self.assertEqual(self.target(self.repo), str(want))
                for name in ("pre-commit", "post-commit"):
                    self.assertEqual(self.hook(self.repo, name).read_text(), self.hook_text(name))

    def test_nothing_is_moved_over_under_core_hooks_path(self):
        # fix1 (F1): a core.hooksPath folder may be shared by other repositories
        shared = self.tmp / "shared-hooks"
        shared.mkdir()
        machine = self.machine / "git-hook"
        stubs = {n: bakehouse_setup.hook_stub(machine, n) for n in ("pre-commit", "post-commit")}
        for name, text in stubs.items():
            bakehouse_setup.write_atomic(shared / name, text)
        other = self.make_repo("other", {"owned": True})
        for repo in (self.repo, other):
            self.git(repo, "config", "core.hooksPath", str(shared))
        self.start(self.repo, self.plugin_root("0.18.47"))
        for name, text in stubs.items():
            self.assertEqual((shared / name).read_text(), text)
        self.assertFalse(self.launcher_of(self.repo).exists())
        self.assertFalse(self.launcher_of(other).exists())

    def test_under_core_hooks_path_a_hook_running_the_machine_launcher_is_named_and_nothing_is_written(self):
        # fix2 (the blind review's F1): the line an older `bakehouse setup` printed for a core.hooksPath folder
        shared = self.tmp / "own-hooks"
        shared.mkdir()
        machine = self.machine / "git-hook"
        stale = {"pre-commit": f"#!/bin/sh\n{machine} pre-commit || exit 1\n",
                 "post-commit": "#!/bin/sh\necho someone else's hook\n"}
        for name, text in stale.items():
            (shared / name).write_text(text)
        self.git(self.repo, "config", "core.hooksPath", str(shared))
        out = self.start(self.repo, self.plugin_root("0.18.47"))
        lines = [line for line in out.splitlines() if "machine folder's git-hook" in line]
        self.assertEqual(len(lines), 1, out)
        self.assertIn(str(shared / "pre-commit"), lines[0])
        self.assertNotIn(str(shared / "post-commit"), lines[0])
        self.assertIn("`bakehouse setup --pre-commit`", lines[0])  # fix3: setup prints a pre-commit line only then
        for name, text in stale.items():
            self.assertEqual((shared / name).read_text(), text)
        self.assertFalse(self.launcher_of(self.repo).exists())
        self.assertFalse(machine.exists())
        # fix3: a stale post-commit hook alone is sent to plain setup, which prints the post-commit line
        (shared / "pre-commit").write_text("#!/bin/sh\nexit 0\n")
        (shared / "post-commit").write_text(f"#!/bin/sh\n{machine} post-commit\n")
        out = self.start(self.repo, self.plugin_root("0.18.49"))
        lines = [line for line in out.splitlines() if "machine folder's git-hook" in line]
        self.assertEqual(len(lines), 1, out)
        self.assertIn(str(shared / "post-commit"), lines[0])
        self.assertIn("`bakehouse setup`", lines[0])
        (shared / "post-commit").write_text(stale["post-commit"])
        # a core.hooksPath folder whose hooks do not run the machine launcher gets no line
        (shared / "pre-commit").write_text("#!/bin/sh\nexit 0\n")
        out = self.start(self.repo, self.plugin_root("0.18.48"))
        self.assertNotIn("machine folder's git-hook", out)

    def test_a_hook_without_the_marker_is_untouched(self):
        self.set_up(self.repo)
        machine = self.machine / "git-hook"
        foreign = f"#!/bin/sh\nexec {machine} pre-commit\n"
        self.hook(self.repo, "pre-commit").write_text(foreign)
        self.stub_hooks(self.repo, machine)  # rewrites both: put the foreign one back
        self.hook(self.repo, "pre-commit").write_text(foreign)
        new = self.plugin_root("0.18.47")
        self.start(self.repo, new)
        self.assertEqual(self.hook(self.repo, "pre-commit").read_text(), foreign)
        self.assertEqual(self.hook(self.repo, "post-commit").read_text(), self.hook_text("post-commit"))
        # with no marked hook at all, a session start writes no launcher
        plain = self.make_repo("plain", None)
        self.hook(plain, "pre-commit").write_text(foreign)
        self.start(plain, new)
        self.assertEqual(self.hook(plain, "pre-commit").read_text(), foreign)
        self.assertFalse(self.launcher_of(plain).exists())

    def test_the_machine_launcher_is_never_written_or_deleted(self):
        machine = self.machine / "git-hook"
        bakehouse_setup.write_atomic(machine, "#!/bin/sh\nROOT=/somewhere/old\n")
        before = machine.read_text()
        self.set_up(self.repo)
        bakehouse_setup.write_launcher(self.tmp / "gone", self.repo)
        self.start(self.repo, self.plugin_root("0.18.47"))
        self.stub_hooks(self.repo, machine)
        self.start(self.repo, self.plugin_root("0.18.48"))
        self.set_up(self.repo)
        self.assertEqual(machine.read_text(), before)
        self.assertEqual(sorted(p.name for p in self.machine.iterdir()), ["git-hook"])


if __name__ == "__main__":
    unittest.main()
