"""`bakehouse record commit <record folder> -m <message> [-m <message> ...]`: commit one run folder on the records
branch. `bakehouse record ledgers -m <message> [-m <message> ...]`: commit the ledgers and the other records files a
work order writes outside its run folder (below). `bakehouse record register -m ...` and `bakehouse record ops -m ...`
(BK32): commit the health register, or this writer's ops ledger file, the same way (below). Standard library only.
Run through bin/bakehouse.

In records mode (locator.runs_location) a project's run folders sit under `runs/` in its records worktree. That
worktree shares the main clone's git hooks, and bakehouse's hook launcher exits early on the records branch, so
bakehouse's pre-commit check does not run there (a project's own pre-commit hook still does). This command is the
commit that check would have judged:
1. The folder must be under the records worktree's `runs/` (exit 2). A project that keeps its run folders in
   its code tree commits them with git (exit 2).
2. It runs the predicted-moves gate's commit-time check (predict-gate.py run_hook, the hook's own function) on
   the folder's files, as they would be staged, in a scratch copy of the index. A refusal exits 1 and commits
   nothing. PREDICT_GATE_OVERRIDE="<reason>" [PREDICT_GATE_TASK=<id>] works as it does for the hook.
3. It stages and commits that folder only, by path (`git add -- <folder>`, `git commit -m ... -- <folder>`),
   retrying while git's index.lock is held, as the ledger's anchor does, then reports. Each -m passes to git
   unchanged, and each -m is its own paragraph. git reads trailers from the last paragraph only, so a trailer
   such as `Prediction-approved: <decision id>` goes in the last -m, with any Co-Authored-By line, each on its own
   line. Before anything else, a `Prediction-approved:` line that git would not read as a trailer (in the
   subject, or in an earlier paragraph) is refused (exit 2): close could never see that approval. When git does not
   commit (a project's own pre-commit hook refuses, say), the folder is unstaged again: nothing is left staged.
4. BK7: a driver (a file in a drivers* folder directly inside the run folder, where the driver signal reads them)
   that names a versioned plugin folder (.../plugins/cache/<marketplace>/<plugin>/<version>/) is noted with its
   file and line, and committed all the same: after an upgrade it runs the old copy, and it breaks once that
   folder goes. `bakehouse run <script>` names a plugin script for every version.

Exit 0 committed; 1 the gate refused, or git did not commit (its message is shown); 2 bad usage or a folder this
command does not commit.

`bakehouse record ledgers` (BK29) is the PM's records commit after `record commit`: the tools commit their own lines
(the seal anchors and close lines, and each decision and spend line), and this commits the rest of
what a work order writes in the records worktree, by name, and nothing else:
1. The records worktree is the project's, found from the current folder through the locator (locator.records_owner,
   else locator.find), as `record commit` finds it: no path is typed. No project, or no usable records worktree (no
   pointer, or one that is not a records worktree): exit 2, with the locator's reason.
2. The fixed list: the lane, decisions, spend and ratify ledgers' files (locator.ledger_files: the single file and
   every writer file), TOOLS.md (locator `tool_lessons`), the driver register (the binding's
   `drivers.register`, resolved as driver-signal.py resolves it; registers/drivers.json by default), the project's
   plan (BK80: `plan.md` at the top of the records, runtime/bakehouse_plan.py) and every file under modes/. The ops
   ledger is never on it: the seal anchors and close lines
   commit it by path, each with its line's trailer, and no commit of other files may carry a line without its
   trailer (ops_ledger.anchor). A run folder is never on it: `record commit` gates and commits one run folder, and
   another session's may be half written.
3. `git status` names the changed paths (staged, unstaged, untracked, deleted; a rename as its two paths). The
   listed ones are staged (those with a change in the worktree: git add finds no path that is gone from both the
   worktree and the index, as a `git mv`'s old path is) and committed by name (`--literal-pathspecs`, so a name like `o*` is read as that name,
   never as a pattern) with `commit --only`, so nothing another session staged goes into the commit. A listed path
   staged as new and then deleted (AD) is only added, which clears it: it has nothing to commit. Every other
   changed path is named in one line and left as it was.
4. Nothing listed changed: exit 0, one line (naming what it left), no commit. git refuses the add or the commit (a
   project's own pre-commit hook, say): exit 1, git's message shown, and the listed paths unstaged again (a reset that fails too is named in that
   message). A held
   index.lock is retried as `record commit` retries it (retried, below).
5. The status, the add and the commit hold this writer's ops ledger lock (records_sync.writer_lock), as the seal anchors, close
   commits and decision and spend commits do, so they never run between another tool's line and its commit. After a
   commit it syncs (records_sync.quiet), outside that lock, since the sync's merge takes it: where the branch is on its remote the
   records go to the other machines; a sync that fails is its one line, and the commit stays local.
Each -m passes to git as `record commit` passes it.

`bakehouse record register` and `bakehouse record ops` (BK32) are `record ledgers` with a list of one file, found and
committed the same way (points 1 and 3 to 5: the locator, the lock, the add and `commit --only` by name, the reset of
only that file on a refusal, the sync after; nothing to commit is exit 0):
- register: the health register, the binding's `register` resolved as commands/health.md resolves it,
  `{records}/registers/<register>` (registers/health.json when the binding names none), and in a folder with no FORMAT
  file whose .gitignore does not name it yet, registers/records.json, which health.md step 9 writes. health.md steps 7 and 9 and
  refactor.md's register commits run it.
- ops: this writer's ops ledger files (locator.writer_files: ops/events/<writer id>.jsonl and its next files, or
  ops/events.jsonl with no writer id). It first commits the last lines of an ops/events.jsonl that is no longer this writer's file
  (records_sync.finish_single). ops-event.sh appends the door, agent-run and gate-refused rows and commits none, and close
  commits its own line only when its commit works, so change.md's and refactor.md's
  close steps run it. A sealed, revised or retired line goes into git only through an anchor of its file (its seal's,
  a later seal's, or a close's), with its Sealed-line trailer (ops_ledger.anchor, BK33): under the lock, a file holding such a line that HEAD's file does not hold
  (an anchor that failed) is refused, exit 1, naming the line, and nothing is committed: seal again, and the anchor
  commits it. The lock is the one every seal's append holds, so no sealed line is written between the check and the
  commit.
"""

from __future__ import annotations

import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import locator
import ops_ledger
import records_sync

USAGE = ("usage: bakehouse record commit <record folder> -m <message> [-m <message> ...]\n"
         "       bakehouse record ledgers -m <message> [-m <message> ...]\n"
         "       bakehouse record register -m <message> [-m <message> ...]\n"
         "       bakehouse record ops -m <message> [-m <message> ...]")
MODES = "modes/"  # record ledgers commits every file under it; no locator field names it
PLAN = "plan.md"  # BK80: the project's plan, at the top of the records (bakehouse_plan.FILE); record ledgers commits it
PINNED = re.compile(r"/plugins/cache/[^/\s\"'`]+/[^/\s\"'`]+/\d+(?:\.\d+)+(?:[-+][0-9A-Za-z.]+)?(?![0-9A-Za-z.])")  # a versioned plugin folder (BK7)


def say(text):
    print(f"bakehouse record: {text}")


def git(where, *args, env=None):
    return subprocess.run(["git", "-C", str(where), *args], capture_output=True, text=True, check=False, env=env)


def predict_gate():
    spec = importlib.util.spec_from_file_location("predict_gate", Path(__file__).resolve().with_name("predict-gate.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def parse(argv):
    """(folder, messages), or None for bad usage."""
    if len(argv) < 4 or argv[0] != "commit" or argv[1].startswith("-"):
        return None
    msgs = messages(argv[2:])
    return None if msgs is None else (argv[1], msgs)


def messages(rest):
    """The messages of `-m <message> [-m <message> ...]`, or None for bad usage."""
    msgs = []
    while rest:
        if rest[0] != "-m" or len(rest) < 2:
            return None
        msgs.append(rest[1])
        rest = rest[2:]
    return msgs


def lost_trailers(msgs: list) -> list:
    """The `Prediction-approved:` lines of the message git would not read as trailers (git matches the key without
    regard to case, and reads trailers from the last paragraph only, never the subject)."""
    key = "prediction-approved:"
    text = "\n\n".join(msgs) + "\n"
    lines = [ln.strip() for ln in text.splitlines() if ln.lower().startswith(key)]
    if not lines:
        return []
    p = subprocess.run(["git", "interpret-trailers", "--parse", "--only-input"], input=text, capture_output=True,
                       text=True, check=False)
    read = [ln.strip() for ln in p.stdout.splitlines() if ln.lower().startswith(key)]
    lost = []
    for ln in lines:
        if ln in read:
            read.remove(ln)
        else:
            lost.append(ln)
    return lost


def checked(rec: Path, rel: str, team: Path) -> int:
    """The hook's check on the folder, staged into a copy of the records worktree's index: the real index is
    never touched before the check passes."""
    index = Path(git(rec, "rev-parse", "--path-format=absolute", "--git-path", "index").stdout.strip())
    with tempfile.TemporaryDirectory() as tmp:
        scratch = Path(tmp) / "index"
        if index.is_file():
            shutil.copyfile(index, scratch)
        env = dict(os.environ, GIT_INDEX_FILE=str(scratch))
        p = git(rec, "add", "-A", "--", rel, env=env)
        if p.returncode:
            say(f"cannot stage {rel} to check it: {(p.stderr or p.stdout).strip()}")
            return 1
        return predict_gate().run_hook(rec, env, [rel], team)


def pinned(folder: Path) -> list:
    """(file relative to the folder, line number) of each driver line that names a versioned plugin folder (BK7)."""
    hits = []
    for d in sorted(x for x in folder.glob("drivers*") if x.is_dir() and not x.is_symlink()):
        for f in sorted(x for x in d.rglob("*") if x.is_file() and not x.is_symlink()):
            try:
                text = f.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                continue  # not a text file: not a script
            hits += [(f.relative_to(folder).as_posix(), n) for n, ln in enumerate(text.splitlines(), 1)
                     if PINNED.search(ln)]
    return hits


def commit(rec: Path, rel: str, msgs: list) -> str | None:
    """Stage and commit the folder by path; None when committed, else git's reason. A held index.lock is
    retried as ops_ledger.anchor retries it. A driver that names a versioned plugin folder is noted first (BK7)."""
    for f, n in pinned(rec / rel):
        say(f"note: {f}:{n} names a versioned plugin folder: after an upgrade it runs that version's copy, and it "
            "breaks once the folder goes. Name the script as `bakehouse run <script>`, which serves every version.")
    return retried(rec, [("add", "-A", "--", rel), ("commit", "-q", *[x for m in msgs for x in ("-m", m)], "--", rel)])


def retried(rec: Path, steps: list) -> str | None:
    """Run each git step (a tuple of git's arguments) in rec, in turn, until one fails; None when every step ran,
    else git's reason. A held index.lock is retried from the first step, as ops_ledger.anchor retries it."""
    why = ""
    for i in range(ops_ledger.ANCHOR_TRIES):
        for step in steps:
            p = git(rec, *step)
            if p.returncode:
                break
        else:
            return None
        why = (p.stderr or p.stdout).strip()
        if "index.lock" not in why:
            break
        time.sleep(0.2 * 2**i)
    return why or "git commit failed"


def project_at(folder: Path):
    """The project whose records worktree serves folder (a folder in that worktree counts), or None after saying
    why there is none."""
    env = {k: v for k, v in os.environ.items() if k != "CLAUDE_PROJECT_DIR"}
    try:
        project = locator.records_owner(folder, env) or locator.find(folder, env)
    except locator.SetupNeeded as e:
        say(str(e))
        return None
    if project is None:
        say(f"{folder} is in no project with a team (no .team/binding.json), so it has no records worktree")
    return project


def driver_register(project) -> Path:
    """The driver register driver-signal.py writes: the binding's drivers.register, resolved as driver-signal.py
    resolves it (beside registers/drivers.json, unless absolute), else registers/drivers.json (BK29 fix round 1, F2).
    A binding that cannot be read gives the default: driver-signal.py stops on that binding itself."""
    try:
        name = json.loads(Path(project.binding).read_text(encoding="utf-8")).get("drivers", {}).get("register")
    except (OSError, ValueError, AttributeError):
        name = None
    return project.driver_register.parent / name if isinstance(name, str) and name.strip() else project.driver_register


def listed(project) -> set:
    """record ledgers' fixed list but modes/, as paths in the records worktree (the module's header, point 2). A
    driver register outside the records worktree is not on it."""
    rec = project.records
    files = [p for f in locator.LEDGERS if f != "ops_ledger" for p in locator.ledger_files(rec, f)]
    out = {PLAN}
    for p in files + [project.tool_lessons, driver_register(project)]:
        try:
            out.add(Path(p).resolve().relative_to(rec.resolve()).as_posix())
        except ValueError:
            pass
    return out


class Refused(Exception):
    """A list's reason to commit nothing (record ops: a sealed line no commit holds yet)."""


def in_records(project, paths) -> set:
    """The paths that are in the records worktree, as paths in it."""
    out = set()
    for p in paths:
        try:
            out.add(Path(p).resolve().relative_to(project.records.resolve()).as_posix())
        except ValueError:
            pass
    return out


def ledgers_list(project):
    """record ledgers' list (the module's header, point 2), as a test of a changed path."""
    files = listed(project)
    return lambda x: x in files or x.startswith(MODES)


def health_register(project) -> Path:
    """The health register, as commands/health.md step 2 resolves it: `{records}/registers/<the binding's register>`;
    registers/health.json when the binding names none or cannot be read."""
    try:
        name = json.loads(Path(project.binding).read_text(encoding="utf-8")).get("register")
    except (OSError, ValueError, AttributeError):
        name = None
    return project.health_register.parent / name if isinstance(name, str) and name.strip() else project.health_register


def register_list(project):
    """record register's list: the health register, and registers/records.json in a records folder with no FORMAT file
    whose .gitignore does not name it yet (each machine rewrites its own: records_sync.untrack_register)."""
    regs = [health_register(project)]
    try:
        frozen = locator.has_format(project.records)
    except locator.BadFormat as e:
        raise Refused(str(e))
    gi = Path(project.records) / ".gitignore"
    if not frozen and records_sync.REGISTER not in (gi.read_text() if gi.is_file() else "").splitlines():
        regs.append(Path(project.records) / records_sync.REGISTER)
    files = in_records(project, regs)
    return lambda x: x in files


def ops_list(project):
    """record ops' list: this writer's ops ledger files alone (an older session may still add to one this writer left,
    BK99). Refused when one changes or removes a line its last commit holds (the ledger only grows), or holds a sealed
    line no commit holds."""
    try:
        path = locator.writer_file(project.records, "ops_ledger")
    except locator.SetupNeeded as e:
        raise Refused(str(e))
    paths = locator.writer_files(path)
    paths += [path] * (path not in paths)  # gone from the disk, or not made yet
    for path in paths:
        if ops_ledger.record_ops_check(path)[1] == "changed":  # BK62 (59): the check bakehouse sync reads too
            raise Refused(f"{path} {ops_ledger.REFUSALS['changed']}, then run this again")
        loose = ops_ledger.loose_sealed(path)  # record_ops_check's "sealed": the lines, read again (one owner, BK33)
        if loose:
            ev = ops_ledger.parse(loose[0])
            raise Refused(f"{path} holds {len(loose)} sealed line(s) that no commit holds yet (the first: "
                          f"{ev.get('kind')} {ev.get('task')} round {ev.get('round')}, {ev.get('path')}). "
                          f"{ops_ledger.REFUSALS['sealed']}, then run this again")
    done, why = records_sync.finish_single(project.records)  # BK92 (11); ledgers() holds this writer's lock
    if why:
        raise Refused(f"{why}, then run this again")
    if done:
        say(f"committed {locator.LEDGERS['ops_ledger']}'s last lines on the {locator.RECORDS_BRANCH} branch")
    files = in_records(project, paths)
    on_list = lambda x: x in files  # noqa: E731
    on_list.committed = done  # BK92 F3: a commit was made before the list's own
    return on_list


def ledgers(argv, listing=ledgers_list) -> int:
    """`bakehouse record ledgers -m <message> [-m ...]` (the module's header); with listing, record register and record
    ops: listing(project), under the lock, gives the test of a changed path that puts it on the list."""
    msgs = messages(argv)
    if not msgs:
        print(USAGE, file=sys.stderr)
        return 2
    project = project_at(Path.cwd())
    if project is None:
        return 2
    rec = project.records
    m = [x for msg in msgs for x in ("-m", msg)]
    # the list (it globs the writer files) and git status are read under the lock, so no seal
    # anchor or ledger commit moves the files or the index between the read and the commit (BK29 fix round 1, F5)
    with records_sync.writer_lock(rec):
        try:
            on_list = listing(project)
        except Refused as e:
            say(f"nothing committed: {e}")
            return 1
        p = git(rec, "status", "--porcelain", "-z", "--no-renames", "--untracked-files=all")
        if p.returncode:
            say(f"nothing committed: git status failed in {rec}: {(p.stderr or p.stdout).strip()}")
            return 1
        changed = [(e[:2], e[3:]) for e in p.stdout.split("\0") if e]  # (git's XY status, the path)
        mine = [x for _, x in changed if on_list(x)]
        left = [x for _, x in changed if x not in mine]
        # staged only, with no change in the worktree (a `git mv`'s old path, say): git add finds no such path, and
        # `commit --only` commits it from HEAD and the worktree without an add
        add = [x for xy, x in changed if x in mine and xy[1] != " "]
        # staged as new, then deleted (AD): the add clears its index entry, and it is in neither HEAD nor the
        # worktree, so `commit --only` would refuse it (BK29 fix round 1, F1)
        mine = [x for xy, x in changed if x in mine and xy != "AD"]
        leftline = f"left uncommitted, not on the list: {', '.join(left)}"
        why = retried(rec, [("--literal-pathspecs", "add", "-A", "--", *add)] * bool(add) +
                      [(*records_sync.LOCAL, "--literal-pathspecs", "commit", "-q", "--only", *m, "--", *mine)]
                      * bool(mine))
        if why:
            # shortcut: a listed file another session had staged is unstaged too, its change kept in the worktree;
            # upgrade to ops_ledger.anchor's saved index entries if a refusal must keep such a file staged
            # (never a bare `git reset --`, which would unstage everything)
            r = git(rec, "--literal-pathspecs", "reset", "-q", "--", *mine) if mine else None
            if r is not None and r.returncode:  # BK29 fix round 1, F6
                why += (f"; the reset that unstages them failed too, so these may still be staged: "
                        f"{', '.join(mine)}: {(r.stderr or r.stdout).strip()}")
    if why:
        say(f"nothing committed: git did not commit in {rec}: {why}")
        return 1
    if not mine and not getattr(on_list, "committed", False):
        say("nothing to commit: no file on the list changed" + (f"; {leftline}" if left else ""))
        return 0
    if mine:
        say(f"committed {', '.join(mine)} on the {locator.RECORDS_BRANCH} branch: "
            f"{git(rec, 'rev-parse', '--short', 'HEAD').stdout.strip()} in {rec}")
    if left:
        say(leftline)
    line = records_sync.quiet(rec)
    if line:
        print(line, file=sys.stderr)
    return 0


def main(argv, root) -> int:
    if argv[:1] == ["ledgers"]:
        return ledgers(argv[1:])
    if argv[:1] == ["register"]:
        return ledgers(argv[1:], register_list)
    if argv[:1] == ["ops"]:
        return ledgers(argv[1:], ops_list)
    got = parse(argv)
    if got is None:
        print(USAGE, file=sys.stderr)
        return 2
    lost = lost_trailers(got[1])
    if lost:
        say(f"nothing committed: '{lost[0]}' is not in the message's last paragraph, so git does not read it as a "
            "trailer and close would not see the approval. Put it and any Co-Authored-By line in one last -m, each on "
            "its own line: -m $'Prediction-approved: <decision id>\\nCo-Authored-By: <name> <email>'")
        return 2
    folder = Path(os.path.normpath(Path(got[0]).expanduser().absolute()))
    if not folder.is_dir():
        say(f"{folder} is not a folder")
        return 2
    project = project_at(folder)
    if project is None:
        return 2
    try:
        binding = json.loads(project.binding.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        say(f"cannot read the binding {project.binding}: {e}")
        return 2
    try:
        rec, runs, mode = locator.runs_location(project, binding if isinstance(binding, dict) else {"runs": None})
    except locator.BadRuns as e:
        say(f"the binding {project.binding}: {e}")
        return 2
    if mode == "tree":
        say("this project keeps run folders in its code tree; commit them with git")
        return 2
    if mode == "local":
        say("this project keeps run folders in its checkout, never committed (\"runs\": \"local\"): nothing to commit")
        return 2
    base = (rec / runs).resolve()
    real = folder.resolve()
    if base not in real.parents:
        say(f"{folder} is not a run folder: it commits a folder under {base}/ only")
        return 2
    rel = real.relative_to(rec.resolve()).as_posix()
    if checked(rec, rel, project.root):
        say(f"nothing committed: the predicted-moves gate refused {rel}")
        return 1
    why = commit(rec, rel, got[1])
    if why:
        git(rec, "reset", "-q", "--", rel)  # git add staged it; a failed commit leaves the index as it found it
        say(f"nothing committed: git did not commit {rel} in {rec}: {why}")
        return 1
    say(f"committed {rel} on the {locator.RECORDS_BRANCH} branch: "
        f"{git(rec, 'rev-parse', '--short', 'HEAD').stdout.strip()} in {rec}")
    return 0


if __name__ == "__main__":  # run directly, it printed nothing (0.18.30): name the command that runs it
    import sys
    print("bakehouse_record.py is the `bakehouse record` command: run it as bin/bakehouse record ... "
          "(in the plugin, ${CLAUDE_PLUGIN_ROOT}/bin/bakehouse record)", file=sys.stderr)
    sys.exit(2)
