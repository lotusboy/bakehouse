"""`bakehouse setup`: make a clone ready for its team (design 05 §4.5, §4.6, §4.8, §10.1 item 8). Standard
library only. Run through bin/bakehouse.

  bakehouse setup [--writer <name>] [--pre-commit] [--no-remote-check]   in the main clone
  bakehouse setup --pointer <main clone> [--pre-commit]                  in a lane clone
  bakehouse setup migrate [--writer <name>]   freeze the single files, where an older bakehouse may still write

In the main clone it makes the records worktree in the sibling folder `<repo>.bakehouse-records`, on the
orphan branch `bakehouse-records` (checked out instead when the branch already exists, here or on origin),
and writes git config `bakehouse.records`. With --no-remote-check the owner asserts that origin has never held
the records branch: setup makes the orphan branch here without asking origin (for a remote that needs a login
setup cannot give). In a lane clone it only copies the main clone's pointer. Both
then write the clone's git-hook launcher, `bakehouse/git-hook` in the clone's common git folder (`git rev-parse
--git-common-dir`: a linked worktree and the records worktree share their main clone's; a lane clone has its own),
and install the git hooks, which exec it: the
post-commit drift report, and the pre-commit gate only with --pre-commit (as Permanence's
`predict-gate.sh install-hook`, never run automatically; owner ruling 2026-11-14).

The launcher holds one target line naming the plugin root. setup writes it, always with its own root; the
plugin's SessionStart hook moves the target of its own project's launcher only, by BK26's rules
(runtime/session-start.py). The hooks never name the plugin folder, which changes on every update. setup never
writes or deletes the machine folder's git-hook, the launcher before BK26: older copies still write and run it.

The writer id: in the main clone setup also sets the records worktree's git config `bakehouse.writer`, when it is
unset, to --writer <name> (1 to 32 letters, digits or hyphens), else `w` and 8 random hex characters. It names the
records worktree, so every lane clone that points at it shares it. `bakehouse setup migrate` freezes the five
single ledger files in place and writes `FORMAT` (locator.has_format; docs/PROJECT-TEAM.md, "One records file per
writer"), committed by path in the records worktree only; from then on each tool appends to its writer's own file.
Before that commit it stops committing the derived register `registers/records.json` (records_sync.untrack_register).
"""

from __future__ import annotations

import json
import os
import re
import secrets
import shlex
import subprocess
import tempfile
from pathlib import Path

import locator
import records_sync
import setup_defaults

BRANCH = "bakehouse-records"
MARKER = "# installed-by: bakehouse"
USAGE = """\
usage: bakehouse setup [--pointer <main clone>] [--pre-commit] [--no-remote-check]
       bakehouse setup [--writer <name>] [--token-file <path> --token-key <NAME> --token-user <name>]
                       [--pre-commit] [--no-remote-check]   (main clone)
       bakehouse setup migrate [--writer <name>]
  --pointer <main clone>  in a lane clone (any clone but the main one). setup copies the main clone's
                     records pointer and makes no records worktree.
  --pre-commit       also install the pre-commit hook, the predict-gate commit check. Without it, setup
                     installs the post-commit drift report only.
  --no-remote-check  main clone only. By giving it, the owner asserts that origin has never held the
                     bakehouse-records branch. setup then makes a new orphan bakehouse-records branch here without
                     asking origin (for a remote that needs a login setup cannot give). Without it, setup asks
                     origin first.
  --token-file <path> --token-key <NAME> --token-user <name>
                     main clone only, all three together. A token for the records remote: setup stores the
                     three values (a path and two names, never the token) in the records worktree's local git
                     config; each sync reads NAME from the KEY=VALUE file and gives it to git for that command only.
  --writer <name>    main clone only. The writer id of this clone's records worktree (1 to 32 letters, digits or
                     hyphens), set when it has none. Without it, setup sets `w` and 8 random hex characters.
  migrate            freeze the five single ledger files, for a project where an older bakehouse may still write:
                     write and commit FORMAT in the records worktree, and set the writer id when it is unset. Every
                     machine runs bakehouse 0.8.0 or later first. A second run changes nothing.
  --help             print this text and exit 0. setup changes nothing."""
GITIGNORE = """\
# The ledger lock files (ops_ledger.lock_path, decision.locked): never committed.
.*.lock
# The decision view, rebuilt from decisions/ledger.jsonl after every write: never committed (R2-17).
DECISIONS.md
"""
LAUNCHER = """\
#!/bin/sh
# The bakehouse git-hook launcher: the hooks `bakehouse setup` installs exec this file.
# `bakehouse setup` writes it, one per clone; the plugin's SessionStart hook moves ROOT to a newer installed plugin.
# Usage: git-hook pre-commit|post-commit
ROOT=@ROOT@
# The records worktree shares its clone's hooks: a commit there (known by its branch) runs no team hook.
[ "$(git symbolic-ref -q HEAD)" = refs/heads/bakehouse-records ] && exit 0
case "$1" in
  pre-commit)
    gate="$ROOT/runtime/predict-gate.sh"
    [ -x "$gate" ] || { echo "bakehouse: $gate is gone, so the pre-commit gate cannot run. Run \\`bakehouse setup\\` to point the git hooks at the installed plugin." >&2; exit 1; }
    exec "$gate" hook ;;
  post-commit)
    gap="$ROOT/runtime/ops-gap.sh"
    [ -x "$gap" ] || { echo "bakehouse: $gap is gone, so the ops-ledger drift report did not run. Run \\`bakehouse setup\\` to point the git hooks at the installed plugin." >&2; exit 0; }
    "$gap" 5 2>/dev/null
    exit 0 ;;
  *)
    echo "usage: git-hook pre-commit|post-commit" >&2; exit 2 ;;
esac
"""


def say(text):
    print(f"bakehouse setup: {text}")


def git(where, *args):
    """git in the repository where names, never the one a hook's GIT_DIR or GIT_INDEX_FILE points at (0.18.38)."""
    return subprocess.run(["git", "-C", str(where), *args], capture_output=True, text=True, check=False,
                          env=locator.git_env())


def launcher_path(where) -> Path | None:
    """The launcher of the clone `where` is in: bakehouse/git-hook in its common git folder (BK26). None when
    `where` is not inside a git repository."""
    try:
        p = git(where, "rev-parse", "--path-format=absolute", "--git-common-dir")
    except OSError:  # no git at all (BK26 fix1, F5)
        return None
    if p.returncode or not p.stdout.strip():
        return None
    return Path(p.stdout.strip()) / "bakehouse" / "git-hook"


def hooks_path_set(where) -> str:
    """The core.hooksPath `where` sets, or "": git then ignores the clone's hooks folder, so neither setup nor a
    session start writes hooks there."""
    return git(where, "config", "--get", "core.hooksPath").stdout.strip()


def launcher_target(path: Path) -> str | None:
    """The plugin root the launcher's one target line names."""
    for line in path.read_text().splitlines():
        if line.startswith("ROOT="):
            words = shlex.split(line[len("ROOT="):])
            return words[0] if words else None
    return None


def write_atomic(path: Path, text: str):
    """A temp file beside it, then a rename: never half-written, and never written through a symlink."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        with os.fdopen(fd, "w") as f:
            f.write(text)
        os.chmod(tmp, 0o755)
        os.replace(tmp, path)
    except BaseException:
        if os.path.lexists(tmp):
            os.unlink(tmp)
        raise


def plugin_version(root) -> tuple[int, ...] | None:
    """The version in root's .claude-plugin/plugin.json as a tuple of integers (0.18.47 is newer than 0.18.9, as
    team_roles.stale_hooks compares); None when it cannot be read or is not X.Y.Z."""
    try:
        v = json.loads(Path(root, ".claude-plugin", "plugin.json").read_text())["version"]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    if not isinstance(v, str) or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", v):
        return None
    return tuple(map(int, v.split(".")))


def write_launcher(root, where) -> Path:
    """Writes the launcher of the clone `where` is in, its target root."""
    path = launcher_path(where)
    if path is None:
        raise ValueError(f"{where} is not inside a git repository")
    write_atomic(path, LAUNCHER.replace("@ROOT@", shlex.quote(str(root))))
    return path


def hook_stub(launcher: Path, name: str) -> str:
    """The git hook: it does nothing in the records worktree (known by its branch, as the launcher knows it), else
    execs the launcher, and names `bakehouse setup` when the launcher is missing (the pre-commit hook then stops
    the commit, as a missing gate does; the post-commit hook does not)."""
    q = shlex.quote(str(launcher))
    return (f"#!/bin/sh\n{MARKER}\n"
            f"[ \"$(git symbolic-ref -q HEAD)\" = refs/heads/{BRANCH} ] && exit 0\n"
            f"[ -x {q} ] || {{ echo \"bakehouse: the git-hook launcher \"{q}\" is missing or not executable, so the {name} hook "
            f"cannot run. Run \\`bakehouse setup\\` to write it again.\" >&2; exit {1 if name == 'pre-commit' else 0}; }}\n"
            f"exec {q} {name}\n")


def owned(project) -> bool:
    try:
        return json.loads(project.binding.read_text()).get("owned") is True
    except (OSError, ValueError, AttributeError):
        return False


def install_hooks(project, launcher: Path, pre_commit: bool) -> bool:
    """pre-commit only when asked; post-commit only when the binding says "owned": true (another party's
    commits are not the owner's to log). A hook without the marker is left alone, and core.hooksPath stops
    the install: each is reported with the line to add instead. False when a hook was not installed."""
    names = []
    if pre_commit:
        names.append("pre-commit")
    else:
        earlier = Path(git(project.root, "rev-parse", "--path-format=absolute", "--git-path", "hooks/pre-commit")
                       .stdout.strip())
        try:
            left = MARKER in earlier.read_text(errors="replace")
        except OSError:
            left = False
        if left:
            say(f"pre-commit: {earlier}, installed earlier, is left in place; setup without --pre-commit does not "
                "remove it")
        else:
            say("pre-commit: not installed; the predict-gate commit check is opt-in: bakehouse setup --pre-commit")
    if owned(project):
        names.append("post-commit")
    else:
        say('post-commit: not installed, because the binding does not say "owned": true')
    add = {"pre-commit": f"{shlex.quote(str(launcher))} pre-commit || exit 1",
           "post-commit": f"{shlex.quote(str(launcher))} post-commit"}
    hp = hooks_path_set(project.root)
    if hp:
        say(f"{project.root} sets core.hooksPath ({hp}), so git ignores its hooks folder. Hooks not installed. "
            "Add these lines instead:")
        for n in names:
            print(f"  to {hp}/{n}:  {add[n]}")
        return False
    hooks = Path(git(project.root, "rev-parse", "--path-format=absolute", "--git-path", "hooks").stdout.strip())
    ok = True
    for n in names:
        hook = hooks / n
        if os.path.lexists(hook):
            try:
                mine = MARKER in hook.read_text(errors="replace")
            except OSError:
                mine = False
            if not mine:
                say(f"{hook} exists and was not written by bakehouse. Left alone. Add this line to it instead:\n"
                    f"  {add[n]}")
                ok = False
                continue
        write_atomic(hook, hook_stub(launcher, n))
        say(f"{hook} written")
    return ok


def id_form_note(project) -> str | None:
    """BK3: a note when the binding's tracker id form already matches commit subjects (locator.commits_naming), with
    the count, so a project picks a clean prefix before its first work order; None when none match or there is no
    form to read."""
    try:
        form = json.loads(project.binding.read_text()).get("tracker", {}).get("id")
    except (OSError, ValueError, AttributeError):
        return None
    if not isinstance(form, str) or not form:
        return None
    import importlib.util
    spec = importlib.util.spec_from_file_location("records_check", Path(__file__).resolve().with_name("records-check.py"))
    rc = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(rc)
        hits = locator.commits_naming(project.root, rc.id_search(form))
    except Exception:  # noqa: BLE001 - a note only: setup goes on without it
        return None
    if not hits:
        return None
    return (f"note: the tracker id form {form} already matches {len(hits)} commit subject(s) (the newest: "
            f"{hits[0][0]} {hits[0][1]}). A work order whose id an older commit names is refused by preflight "
            "(check 8): pick an id prefix no commit subject uses before the first work order")


def finish(project, root, env, pre_commit) -> int:
    launcher = write_launcher(root, project.root)
    say(f"{launcher} written, target {root}")
    note = id_form_note(project)
    if note:
        say(note)
    ok = install_hooks(project, launcher, pre_commit)
    return 0 if ok else 1


def is_worktree_here(top: Path, folder: Path) -> bool:
    """`folder` is a worktree of this repo, at its own top."""
    if not folder.is_dir() or locator.toplevel(folder) is None or locator.toplevel(folder).resolve() != folder.resolve():
        return False
    common = [git(w, "rev-parse", "--path-format=absolute", "--git-common-dir").stdout.strip() for w in (top, folder)]
    return bool(common[0]) and Path(common[0]).resolve() == Path(common[1]).resolve()


def is_records_checkout(top: Path, folder: Path) -> bool:
    """`folder` is a worktree of this repo, at its own top, on the records branch."""
    return is_worktree_here(top, folder) and \
        git(folder, "symbolic-ref", "-q", "HEAD").stdout.strip() == f"refs/heads/{BRANCH}"


def links_here(top: Path, folder: Path) -> bool:
    """folder's .git file names, by a path that is gone, a worktree entry this repo still has: this repo's
    records worktree, whose link broke when the main clone (or both) moved."""
    try:
        line = (folder / ".git").read_text().strip()
    except OSError:
        return False
    if not line.startswith("gitdir: "):
        return False
    gitdir = Path(line[len("gitdir: "):])
    common = git(top, "rev-parse", "--path-format=absolute", "--git-common-dir").stdout.strip()
    return (gitdir.parent.name == "worktrees" and not gitdir.exists() and bool(common)
            and (Path(common) / "worktrees" / gitdir.name).is_dir())


def registered_at(top: Path) -> Path | None:
    """Where this repo's worktree list has the records branch checked out, or None."""
    path = None
    for line in git(top, "worktree", "list", "--porcelain").stdout.splitlines():
        if line.startswith("worktree "):
            path = Path(line[len("worktree "):])
        elif line == f"branch refs/heads/{BRANCH}":
            return path
    return None


def repair(top: Path, folder: Path) -> bool:
    """`git worktree repair` of this repo's records worktree at folder; True when it is then the checkout."""
    p = git(top, "worktree", "repair", str(folder))
    if is_records_checkout(top, folder):
        say(f"{folder} is this repo's {BRANCH} checkout: reconnected after a move (git worktree repair)")
        return True
    say(f"{folder} holds this repo's records, and `git worktree repair` could not reconnect it:\n"
        f"{(p.stderr or p.stdout).strip()}\nLeft as it is. Run `git -C {top} worktree repair {folder}`, then "
        "`bakehouse setup` again.")
    return False


def origin_path(top: Path) -> Path | None:
    """origin's folder when origin is a local path (a file:// URL, or no scheme and no `host:`), else None."""
    url = git(top, "config", "--get", "remote.origin.url").stdout.strip()
    if not url or ("://" in url and not url.startswith("file://")) or ":" in url.split("/")[0]:
        return None
    path = Path(url[len("file://"):] if url.startswith("file://") else url).expanduser()
    return path if path.is_absolute() else top / path


def origin_main_clone(top: Path) -> Path | None:
    """origin's folder when origin is a local clone with team records (git config bakehouse.records), else None."""
    path = origin_path(top)
    if path is not None and path.is_dir() and git(path, "config", "--local", "--get", "bakehouse.records").stdout.strip():
        return path.resolve()
    return None


def lane_reason(top: Path) -> str | None:
    """Why this clone looks like a lane, whose records are its main clone's: a records pointer that is neither
    its own sibling folder nor a worktree this repo lists, or a local origin path that no longer exists."""
    rec = git(top, "config", "--get", "bakehouse.records").stdout.strip()
    if rec:
        r = Path(os.path.normpath(top / rec)).resolve()
        own = {Path(line[len("worktree "):]).resolve()
               for line in git(top, "worktree", "list", "--porcelain").stdout.splitlines()
               if line.startswith("worktree ")}
        if r != (top.parent / f"{top.name}.{BRANCH}").resolve() and r not in own:
            return f"its records pointer (git config bakehouse.records) names {rec}, which is not this clone's own"
    path = origin_path(top)
    if path is not None and not path.exists():
        return f"its origin, {path}, is a local path that no longer exists (the main clone may have moved)"
    return None


def fetch_origin_records(top: Path) -> bool | None:
    """Look for the records branch on origin before a new one is made: True when it was there and is now
    fetched as origin/<branch>; False when origin has none (or there is no origin); None (after saying why)
    when origin cannot be asked."""
    if not git(top, "config", "--get", "remote.origin.url").stdout.strip():
        return False
    p = git(top, "ls-remote", "--heads", "origin", BRANCH)
    if p.returncode:
        say(f"could not look for {BRANCH} on origin, so a new records branch is not made:\n{p.stderr.strip()}\n"
            "Nothing changed. Run `bakehouse setup` again when origin can be reached.")
        return None
    if not p.stdout.strip():
        return False
    # a single-branch clone fetches only its branch: add this one, so origin/<branch> can be tracked
    specs = git(top, "config", "--get-all", "remote.origin.fetch").stdout
    if f"refs/heads/{BRANCH}:" not in specs and "refs/heads/*:" not in specs:
        git(top, "remote", "set-branches", "--add", "origin", BRANCH)
    p = git(top, "fetch", "-q", "origin", f"+refs/heads/{BRANCH}:refs/remotes/origin/{BRANCH}")
    if p.returncode:
        say(f"origin has {BRANCH}, but it could not be fetched:\n{p.stderr.strip()}\nNothing changed.")
        return None
    say(f"fetched {BRANCH} from origin")
    return True


def make_records(top: Path, remote_check=True) -> Path | None:
    """The records checkout in the sibling folder, made or reused. None (after saying why) when it cannot be.
    remote_check=False (--no-remote-check): origin is never asked for the records branch."""
    folder = top.parent / f"{top.name}.{BRANCH}"
    used = None if os.path.lexists(folder) else registered_at(top)
    if used is not None and os.path.lexists(used):
        # the branch is checked out at another path that still exists: the main clone moved alone
        if not repair(top, used):
            return None
        say(setup_defaults.left(used))
        return used
    if used is not None:
        # moved or deleted cannot be told apart from here, so nothing is pruned and no replacement is made
        say(f"this repo's {BRANCH} branch is checked out at {used}, which no longer exists. Refused, nothing "
            f"changed. If you moved that folder, run `git worktree repair <new path>` here, then `bakehouse setup` "
            f"again. If you deleted it, run `git worktree prune`, then `bakehouse setup` again.")
        return None
    if os.path.lexists(folder):
        if not is_records_checkout(top, folder):
            if links_here(top, folder):
                if not repair(top, folder):
                    return None
            elif is_worktree_here(top, folder):
                say(f"{folder} is this repo's records worktree, but it is not on the branch {BRANCH} (a detached "
                    f"HEAD, as in a rebase, or another branch). Refused, nothing changed. Run "
                    f"`git -C {folder} switch {BRANCH}`, then `bakehouse setup` again.")
                return None
            else:
                say(f"{folder} exists and is not this repo's {BRANCH} checkout. Refused: move it away, then run "
                    "`bakehouse setup` again.")
                return None
        else:
            say(f"{folder} is already the {BRANCH} checkout; using it")
    elif git(top, "show-ref", "--verify", "--quiet", f"refs/heads/{BRANCH}").returncode == 0:
        p = git(top, "worktree", "add", str(folder), BRANCH)
        if p.returncode:
            say(f"could not check out {BRANCH} into {folder}:\n{p.stderr.strip()}")
            return None
        say(f"checked out the branch {BRANCH} into {folder}")
    else:
        on_origin = git(top, "show-ref", "--verify", "--quiet", f"refs/remotes/origin/{BRANCH}").returncode == 0
        if not on_origin and not remote_check:
            say(f"origin was not asked for {BRANCH} (--no-remote-check): the owner asserts it has never held it")
        elif not on_origin:
            on_origin = fetch_origin_records(top)
        if on_origin is None:
            return None  # origin could not be asked; fetch_origin_records said why
        if on_origin:
            p = git(top, "worktree", "add", "--track", "-b", BRANCH, str(folder), f"origin/{BRANCH}")
            if p.returncode:
                say(f"could not check out origin/{BRANCH} into {folder}:\n{p.stderr.strip()}")
                return None
            say(f"checked out origin/{BRANCH} into {folder}")
        else:
            p = git(top, "worktree", "add", "--orphan", "-b", BRANCH, str(folder))
            if p.returncode:
                say(f"could not create {folder}:\n{p.stderr.strip()}")
                return None
            say(f"created {folder} on the new branch {BRANCH}")
    if git(folder, "rev-parse", "-q", "--verify", "HEAD").returncode:
        (folder / ".gitignore").write_text(GITIGNORE)
        files, line = setup_defaults.write(folder)  # BK95: a new project's plan, schedule and boards
        git(folder, "add", "-f", "--", ".gitignore", *files)
        p = git(folder, "commit", "-q", "-m", "bakehouse records: the branch's first commit")
        if p.returncode:
            say(f"could not make the branch's first commit in {folder} (is this repo's git identity set?):\n"
                f"{(p.stderr or p.stdout).strip()}\nThen run `bakehouse setup` again.")
            return None
    else:
        line = setup_defaults.left(folder)
    say(line)
    return folder


def writer_conflict(records: Path, given: str | None) -> bool:
    """True (after saying why) when given differs from the writer id the records worktree has."""
    have = locator.writer_id(records)
    if have and given and have != given:
        say(f"the records worktree {records} already has the writer id {have} (git config {locator.WRITER_KEY}), "
            f"not {given}: the id names the records worktree, so setup does not change it. Refused, nothing changed")
        return True
    return False


def ensure_writer(records: Path, given: str | None) -> bool:
    """Set the records worktree's writer id (git config bakehouse.writer) when it has none: given, else `w` and 8
    random hex characters. False (after saying why) when given differs from the one it has."""
    if writer_conflict(records, given):
        return False
    have = locator.writer_id(records)
    if have:
        say(f"writer id: {have} ({locator.WRITER_KEY} in {records})")
        return True
    w = given or f"w{secrets.token_hex(4)}"
    p = git(records, "config", locator.WRITER_KEY, w)
    if p.returncode:
        say(f"could not set the writer id in {records}:\n{(p.stderr or p.stdout).strip()}")
        return False
    say(f"writer id: {w} ({locator.WRITER_KEY} in {records}, set now)")
    return True


def porcelain(out: str) -> list:
    """`git status --porcelain -z` as (XY, name) pairs (F4). With -z git prints each name as it holds it: a name with
    a space is not put inside double quotes, so commit_advice quotes it once. A rename's or copy's old name follows
    its entry as a field of its own, and is skipped."""
    entries, fields = [], iter(out.split("\0"))
    for x in fields:
        if not x:
            continue
        entries.append((x[:2], x[3:]))
        if "R" in x[:2] or "C" in x[:2]:
            next(fields, None)
    return entries


def commit_advice(rec: Path, files: list) -> str:
    """How to commit the records files a migration found uncommitted (BK35). The ops ledger goes through `bakehouse
    record ops`, never a plain git commit: a sealed, revised or retired line HEAD's file does not hold (a failed
    anchor's) goes into git only through an anchor, with its Sealed-line trailer (ops_ledger.anchor, loose_sealed),
    and record ops refuses such a line, naming the way out. The other legacy ledgers go through `bakehouse record
    ledgers`; any other file keeps the git line, which never lists the ops ledger."""
    ops = locator.LEDGERS["ops_ledger"]
    ledgers = [f for f in files if f in locator.LEDGERS.values() and f != ops]
    rest = [f for f in files if f not in locator.LEDGERS.values()]
    ways = []
    if ops in files:
        ways.append(f"{ops} with `bakehouse record ops -m records` (a sealed, revised or retired line that no commit "
                    "holds goes in only through a seal's anchor, with its Sealed-line trailer: when record ops refuses "
                    "one, seal again once the anchor's cause is gone)")
    if ledgers:
        ways.append(f"{', '.join(ledgers)} with `bakehouse record ledgers -m records`")
    if rest:
        q, r = " ".join(shlex.quote(f) for f in rest), shlex.quote(str(rec))
        ways.append(f"{', '.join(rest)} with `git -C {r} add -- {q} && git -C {r} commit -m records -- {q}`")
    return "Commit them first, from this project: " + "; ".join(ways)


def migrate(top: Path, env, writer: str | None) -> int:
    """`bakehouse setup migrate`: freeze the single files. Writes FORMAT (the format, the bakehouse version that reads it,
    each legacy ledger's sha256 or "absent"), commits it by path in the records worktree only, and sets the writer
    id when unset. A second run changes nothing and says so. Refused: no project here, a records worktree with
    uncommitted changes to tracked files, a legacy ledger git does not hold, or a writer id given that differs from
    the one set. The writer id is set only after FORMAT is committed, so a refused migration changes nothing."""
    try:
        project = locator.find(top, env)
    except locator.SetupNeeded as e:
        say(f"{e}. Nothing migrated.")
        return 1
    if project is None:
        say(f"{top} has no team: no .team/binding.json, and no bakehouse.sidecar in its git config. Nothing migrated.")
        return 1
    rec = project.records
    if locator.has_format(rec):
        if not ensure_writer(rec, writer):
            return 1
        say(f"the records in {rec} are already in records format {locator.FORMAT} ({locator.FORMAT_FILE} is there): "
            "nothing to migrate, nothing changed")
        return 0
    dirty = porcelain(git(rec, "status", "--porcelain", "-z", "--untracked-files=no").stdout)
    if dirty:
        files = [name for _, name in dirty]
        say(f"the records worktree {rec} has uncommitted changes to tracked files ({', '.join(files)}), "
            "and migration freezes the ledgers as git holds them. Refused, nothing changed. "
            f"{commit_advice(rec, files)}. Then run `{locator.MIGRATE}` again.")
        return 1
    loose = [name for xy, name in porcelain(git(rec, "status", "--porcelain", "-z", "--untracked-files=all", "--",
                                                *locator.LEDGERS.values()).stdout) if xy == "??"]
    if loose:
        say(f"the legacy ledger(s) {', '.join(loose)} in {rec} are not committed, and migration freezes the ledgers as "
            "git holds them (a file only this machine has would refuse every other clone). Refused, nothing changed. "
            f"{commit_advice(rec, loose)}. Then run `{locator.MIGRATE}` again.")
        return 1
    if writer_conflict(rec, writer):
        return 1
    # with a FORMAT file the derived register is not committed: untracked first, in its own commit (records_sync)
    untracked, err = records_sync.untrack_register(rec)
    if err:
        say(f"could not stop committing {records_sync.REGISTER} in {rec}:\n{err}\nNothing migrated.")
        return 1
    frozen = {rel: locator.file_sha(rec / rel) for rel in sorted(locator.LEDGERS.values())}
    path = rec / locator.FORMAT_FILE
    path.write_text(json.dumps({"format": locator.FORMAT, "bakehouse": locator.FORMAT_VERSION,
                                "about": "One records file per writer (docs/PROJECT-TEAM.md). The frozen ledgers are "
                                         "never appended again; each tool appends to <ledger without .jsonl>/"
                                         "<writer>.jsonl.",
                                "frozen": frozen}, indent=2) + "\n")
    p = git(rec, "add", "--", locator.FORMAT_FILE)
    if p.returncode == 0:
        p = git(rec, "commit", "-q", "-m", f"bakehouse records: format {locator.FORMAT}, one records file per writer",
                "--", locator.FORMAT_FILE)
    if p.returncode:
        git(rec, "reset", "-q", "--", locator.FORMAT_FILE)
        path.unlink()
        if untracked:  # take the register's commit back too: a refused migration changes nothing
            git(rec, "reset", "-q", "HEAD~1")
            if git(rec, "checkout", "-q", "--", ".gitignore").returncode:
                (rec / ".gitignore").unlink(missing_ok=True)
        say(f"could not commit {path}:\n{(p.stderr or p.stdout).strip()}\nNothing migrated.")
        return 1
    if not ensure_writer(rec, writer):
        say(f"{path} is committed: the records are in format {locator.FORMAT}, and nothing can be written until "
            "the writer id is set: run `bakehouse setup` in the main clone")
        return 1
    say(f"{path} written and committed: records format {locator.FORMAT}. The five legacy ledgers are frozen ("
        + ", ".join(f"{rel} {'absent' if h == locator.ABSENT else h[:12]}" for rel, h in frozen.items())
        + "); each tool now appends to its writer's own file")
    return 0


TOKEN_OPTIONS = ("--token-file", "--token-key", "--token-user")
TOKEN_KEY = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def set_token(records: Path, given) -> bool:
    """Store the token settings (records_sync.TOKEN_CONFIG: the file's absolute path, the key, the user) in the records
    worktree's local git config; never the token. A file that cannot be read, or that has no value for the key, is
    said, and stored all the same: each sync reads the file again."""
    if given is None:
        return True
    path, key, user = given
    path = str(Path(path).expanduser().absolute())
    if Path(records).resolve() in [Path(path).resolve(), *Path(path).resolve().parents]:
        say(f"the token file {path} is inside the records worktree {records}, where a commit of more than one file "
            "(a `git add -A`, say) would commit it. Refused, nothing stored: keep it outside the records worktree")
        return False
    for k, v in zip(records_sync.TOKEN_CONFIG, (path, key, user)):
        p = git(records, "config", "--local", k, v)
        if p.returncode:
            say(f"could not set {k} in {records}:\n{(p.stderr or p.stdout).strip()}")
            return False
    try:
        found = bool(records_sync.token_file_value(Path(path), key))
    except OSError as e:
        say(f"note: the token file {path} cannot be read now ({e.strerror}); each sync reads it again")
        found = True
    if not found:
        say(f"note: the token file {path} has no {key} now; each sync reads it again")
    say(f"records token: {key} from {path}, user {user} (git config {', '.join(records_sync.TOKEN_CONFIG)} in "
        f"{records}; the token itself is never stored)")
    return True


def setup_main(top: Path, root, env, pre_commit, remote_check=True, writer=None, token=None) -> int:
    try:
        project = locator.find(top, env)
    except locator.BadFormat as e:  # the records are there, in a format or state this bakehouse refuses
        say(f"{e}. Nothing set up.")
        return 1
    except locator.SetupNeeded:
        project = None
    else:
        if project is None:
            say(f"{top} has no team: no .team/binding.json, and no bakehouse.sidecar in its git config. "
                "Nothing set up.")
            return 1
    if project is not None:
        say(f"already set up: records at {project.records}. Installing the hooks again.")
        if not ensure_writer(project.records, writer) or not set_token(project.records, token):
            return 1
        if is_worktree_here(top, project.records):  # not a lane clone, whose records are its main clone's (BK95)
            say(setup_defaults.left(project.records))
        return finish(project, root, env, pre_commit)
    main_clone = origin_main_clone(top)
    if main_clone is not None:
        say(f"this clone's origin, {main_clone}, is a main clone with team records: a clone of it uses those. "
            f"Refused, nothing changed. Run `bakehouse setup --pointer {main_clone}` instead.")
        return 1
    why = lane_reason(top)
    if why:
        say(f"this clone looks like a lane clone: {why}. A lane uses its main clone's records. Refused, nothing "
            "changed. Run `bakehouse setup --pointer <main clone>` instead.")
        return 1
    folder = make_records(top, remote_check)
    if folder is None:
        return 1
    git(top, "config", "bakehouse.records", str(folder))
    say(f"bakehouse.records = {folder}")
    if not ensure_writer(folder, writer) or not set_token(folder, token):
        return 1
    return finish(locator.find(top, env), root, env, pre_commit)


def setup_pointer(top: Path, main_clone: str, root, env, pre_commit) -> int:
    try:
        if locator.find(top, env) is None:
            say(f"{top} has no team: no .team/binding.json, and no bakehouse.sidecar in its git config. "
                "Nothing set up.")
            return 1
    except locator.SetupNeeded:
        pass
    try:
        main = locator.find(Path(main_clone), env)
    except locator.SetupNeeded as e:
        say(f"{main_clone} has no usable records: {e}. Refused.")
        return 1
    if main is None:
        say(f"{main_clone} is not a clone with a team. Refused: give the main clone.")
        return 1
    why = locator.main_clone_problem(top, main.root)
    if why:
        say(f"{why}. Refused: give this project's main clone.")
        return 1
    git(top, "config", "bakehouse.records", str(main.records))
    say(f"bakehouse.records = {main.records} (the records of {main.root})")
    return finish(locator.find(top, env), root, env, pre_commit)


def main(argv, root) -> int:
    if "--help" in argv:
        print(USAGE)
        return 0
    env ={k: v for k, v in os.environ.items() if k != "CLAUDE_PROJECT_DIR"}
    writer, argv = None, list(argv)
    if "--writer" in argv:
        i = argv.index("--writer")
        if i + 1 >= len(argv) or not locator.WRITER.fullmatch(argv[i + 1]) or argv.count("--writer") > 1:
            say("--writer takes one name of 1 to 32 letters, digits or hyphens")
            print(USAGE)
            return 2
        writer = argv[i + 1]
        del argv[i:i + 2]
    token = None
    if any(o in argv for o in TOKEN_OPTIONS):
        vals = []
        for o in TOKEN_OPTIONS:
            i = argv.index(o) if o in argv else -1
            if i < 0 or i + 1 >= len(argv) or argv.count(o) > 1 or not argv[i + 1].strip():
                say("--token-file, --token-key and --token-user go together, each with one value")
                print(USAGE)
                return 2
            vals.append(argv[i + 1])
            del argv[i:i + 2]
        if not TOKEN_KEY.fullmatch(vals[1]):
            say("--token-key takes a variable name: letters, digits and underscores, not starting with a digit")
            print(USAGE)
            return 2
        if argv[:1] == ["migrate"] or "--pointer" in argv:
            say("the token options are for the main clone's setup, not migrate or --pointer")
            print(USAGE)
            return 2
        token = tuple(vals)
    if argv[:1] == ["migrate"]:
        top = locator.toplevel(Path.cwd())
        if len(argv) > 1 or top is None:
            print(USAGE if len(argv) > 1 else f"bakehouse setup: {Path.cwd()} is not inside a git repository")
            return 2 if len(argv) > 1 else 1
        return migrate(top, env, writer)
    pre_commit = "--pre-commit" in argv
    remote_check = "--no-remote-check" not in argv
    argv = [a for a in argv if a not in ("--pre-commit", "--no-remote-check")]
    if (argv and not (len(argv) == 2 and argv[0] == "--pointer")) or (argv and not remote_check) \
            or (argv and writer):
        print(USAGE)
        return 2
    top = locator.toplevel(Path.cwd())
    if top is None:
        say(f"{Path.cwd()} is not inside a git repository")
        return 1
    side = git(top, "config", "--get", "bakehouse.sidecar").stdout.strip()
    if not os.path.lexists(top / ".team" / "binding.json") and side and os.path.lexists(Path(side) / "binding.json"):
        say("bakehouse R0 does not set up records for a repo another party owns (a known limit); nothing was "
            "changed")
        return 1
    if argv:
        return setup_pointer(top, argv[1], root, env, pre_commit)
    return setup_main(top, root, env, pre_commit, remote_check, writer, token)


if __name__ == "__main__":  # run directly, it printed nothing (0.18.30): name the command that runs it
    import sys
    print("bakehouse_setup.py is the `bakehouse setup` command: run it as bin/bakehouse setup ... "
          "(in the plugin, ${CLAUDE_PLUGIN_ROOT}/bin/bakehouse setup)", file=sys.stderr)
    sys.exit(2)
