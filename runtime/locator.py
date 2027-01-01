"""The one place bakehouse finds a project and the files it keeps. Standard library only.

Every hook and script asks this module, so path identity is computed once (design 05 §5):
1. The project folder is the given folder, else the current one: the repo git runs in comes first.
   $CLAUDE_PROJECT_DIR is used only when that folder is in no git repo. The harness sets the variable for
   plugin hooks only, not for Bash tool commands or git hooks, so it cannot be the first answer.
2. `git rev-parse --show-toplevel` there gives the repo.
3. The repo's team facts are in `<repo>/.team/` when `.team/binding.json` exists, else in the sidecar
   folder named by the repo's git config `bakehouse.sidecar` (a repo another party owns).
4. The team records are in the folder named by git config `bakehouse.records`, which `bakehouse setup`
   writes: the records worktree beside the main clone, or, for a lane clone, the main clone's one.
5. No repo, or no binding: the repo has no team, and the caller does nothing. Inside the records
   worktree itself (on the records branch, with no `.team/binding.json` at its top) the answer is the same.

Ledgers: each of the five is read from its single file and then from one file per writer, in the folder named like
the single file without `.jsonl` (`ops/events/<writer>.jsonl`, ...). A tool appends to its own writer's file; the
writer id is the records worktree's git config `bakehouse.writer`, and a records folder with no usable id is written
in the single file. ledger_files is the one read order, writer_file the one write path. `bakehouse setup migrate`
writes `FORMAT` at the records root: it freezes the single files, which are then never appended again, and a write
with no usable writer id is refused. This module alone reads FORMAT; has_format answers for every other module.

There is no registry and no text matching of paths. git gives the repo's real path; the records path
is compared after resolving both sides.

Usage from a shell script: `python3 locator.py [--owner] [--read | --write] <field> [folder]` prints one path; with
--read, a ledger's files in read order, one per line; with --write, the file this writer appends to. Exit 3: no team here.
Exit 4: a team, but setup is needed; the message says what to run. --owner: a folder inside a project's records
worktree answers for that project (records_owner), as a path a brief names is judged.

Run folders (record folders): runs_location says where a project keeps them, from its binding's `runs` field:
`runs/` in the records worktree (records mode), the binding's `reviews` in the code tree (tree mode), or the
binding's `reviews` in the checkout, not committed (local mode: read from disk, gitignored by the project, and free
to delete once its work order is closed, because close writes a receipt that later readers use instead).
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

NO_TEAM, SETUP_NEEDED = 3, 4
RECORDS_BRANCH = "bakehouse-records"


class SetupNeeded(Exception):
    """The repo has a binding, but its records cannot be found. The message names the fix."""


class BadFormat(SetupNeeded):
    """The records folder's FORMAT is one this bakehouse cannot read, or a frozen ledger changed after
    `bakehouse setup migrate`. The message names the file and the fix."""


# The five ledgers: the locator field and the single file, a path in the records worktree. Each one's writer files
# are <the single file without .jsonl>/<writer>.jsonl.
LEDGERS = {"ops_ledger": "ops/events.jsonl", "lanes_ledger": "ops/lanes.jsonl",
           "decisions_ledger": "decisions/ledger.jsonl", "spend_ledger": "spend/ledger.jsonl",
           "ratify_ledger": "ratifications/ledger.jsonl"}
FORMAT_FILE = "FORMAT"
FORMAT = 2  # the number a FORMAT file holds, as `bakehouse setup migrate` writes it
FORMAT_VERSION = "0.8.0"  # the first bakehouse that reads FORMAT, written into it for an older one to name
ABSENT = "absent"
WRITER_KEY = "bakehouse.writer"
WRITER = re.compile(r"[A-Za-z0-9-]{1,32}")
MIGRATE = "bakehouse setup migrate"
# Bytes at which a writer's file is left for the next one (line_file). Measured: a pushed line adds about 60 KB to a
# host at 256 KB (120 at 512, 240 at 1024), and each ops file adds 0.1 s to a close.
PART_LIMIT = 256 * 1024
PART = re.compile(r"(.+0-)([0-9]{4})")  # a later file's name without .jsonl: part_start, and its number from 0002


def machine_dir(env=os.environ) -> Path:
    """The fixed per-machine folder: logs, locks, the seen-agents file, the personal role table, the role
    choice. Outside git and outside the plugin's folders, which the harness replaces on update."""
    if env.get("BAKEHOUSE_MACHINE_DIR"):
        return Path(env["BAKEHOUSE_MACHINE_DIR"])
    state = env.get("XDG_STATE_HOME") or str(Path(env.get("HOME", str(Path.home()))) / ".local" / "state")
    return Path(state) / "bakehouse"


# git's repository variables, which git exports to a hook for the repository the hook runs in. Passed on to
# `git -C <another repository>` they win over -C, so a linked worktree's hook read the lane's branch as the records
# worktree's (0.18.38). Every git call here names its repository with -C, so it drops them.
GIT_REPO_VARS = ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE", "GIT_PREFIX",
                 "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES")


def git_env(env=None) -> dict:
    """env (default the process's) without git's repository variables."""
    return {k: v for k, v in (os.environ if env is None else env).items() if k not in GIT_REPO_VARS}


def _git(where: Path, *args: str) -> str | None:
    try:
        p = subprocess.run(["git", "-C", str(where), *args], capture_output=True, text=True, check=False,
                           env=git_env())
    except OSError:
        return None
    return p.stdout.strip() if p.returncode == 0 else None


def toplevel(folder) -> Path | None:
    out = _git(Path(folder), "rev-parse", "--show-toplevel")
    return Path(out) if out else None


@dataclass(frozen=True)
class Project:
    root: Path
    team: Path
    records: Path

    # Project facts: committed with the project (design 05 §6).
    @property
    def binding(self) -> Path:
        return self.team / "binding.json"

    @property
    def expert_role(self) -> Path:
        return self.team / "expert-role.md"

    @property
    def operations(self) -> Path:
        return self.team / "OPERATIONS.md"

    @property
    def rows_to_keep(self) -> Path:
        return self.team / "rows-to-keep.md"

    @property
    def decision_config(self) -> Path:
        return self.team / "decision-config.json"

    # Team records: the records branch (design 05 §7.1).
    @property
    def ops_ledger(self) -> Path:
        return self.records / LEDGERS["ops_ledger"]

    @property
    def lanes_ledger(self) -> Path:
        return self.records / LEDGERS["lanes_ledger"]

    @property
    def decisions_ledger(self) -> Path:
        return self.records / LEDGERS["decisions_ledger"]

    @property
    def decisions_view(self) -> Path:
        return self.records / "DECISIONS.md"

    @property
    def spend_ledger(self) -> Path:
        return self.records / LEDGERS["spend_ledger"]

    @property
    def ratify_ledger(self) -> Path:
        return self.records / LEDGERS["ratify_ledger"]

    @property
    def tool_lessons(self) -> Path:
        return self.records / "TOOLS.md"

    @property
    def health_register(self) -> Path:
        return self.records / "registers" / "health.json"

    @property
    def driver_register(self) -> Path:
        return self.records / "registers" / "drivers.json"

    # A ledger's files: ledger_files and writer_file, below.
    def read_files(self, field: str) -> list:
        return ledger_files(self.records, field)

    def write_file(self, field: str) -> Path:
        return writer_file(self.records, field)


FIELDS = sorted(n for n, v in vars(Project).items() if isinstance(v, property)) + ["root", "team", "records"]


def project_dir(folder=None, env=os.environ) -> Path:
    """The folder the project is found from: the given folder, else the current one, when it is in a git repo;
    else $CLAUDE_PROJECT_DIR when set (R0.1 R2-8: the repo git runs in comes first)."""
    here = Path(folder) if folder else Path.cwd()
    if env.get("CLAUDE_PROJECT_DIR") and toplevel(here) is None:
        return Path(env["CLAUDE_PROJECT_DIR"])
    return here


def hook_folder(env=os.environ, stream=None) -> Path:
    """The folder a SessionStart hook judges: $CLAUDE_PROJECT_DIR when set, else the hook input's `cwd` (JSON on
    stream, read only then), else the process cwd. A hook never judges the process cwd first: after a
    compaction it is wherever the shell last was (S2 fix 1). Scripts keep project_dir's rule."""
    if env.get("CLAUDE_PROJECT_DIR"):
        return Path(env["CLAUDE_PROJECT_DIR"])
    try:
        import json
        import select
        if stream is not None and not stream.isatty() and select.select([stream], [], [], 0.5)[0]:
            cwd = json.loads(stream.read() or "{}").get("cwd")
            if isinstance(cwd, str) and cwd:
                return Path(cwd)
    except (OSError, ValueError, AttributeError):
        pass
    return Path.cwd()


def find(folder=None, env=os.environ) -> Project | None:
    """The project at `folder`, or None when it has no team. Raises SetupNeeded when it has a binding
    but no usable records pointer; never falls back to a ledger inside the project tree (R2-16)."""
    top = toplevel(project_dir(folder, env))
    if top is None:
        return None
    # A binding that exists but cannot be read (a dangling link, a folder) still means a team: the caller
    # then fails reading it and refuses, naming it, instead of treating the repo as having no team.
    if os.path.lexists(top / ".team" / "binding.json"):
        team = top / ".team"
    else:
        side = _git(top, "config", "--get", "bakehouse.sidecar")
        if not side or not os.path.lexists(Path(side) / "binding.json"):
            return None
        team = Path(side)
    if team != top / ".team" and _git(top, "symbolic-ref", "-q", "HEAD") == f"refs/heads/{RECORDS_BRANCH}":
        # inside the records worktree (known by its branch, with no binding of its own): nothing to do here
        return None
    rec = _git(top, "config", "--get", "bakehouse.records")
    if not rec:
        raise SetupNeeded(f"{top} has a team binding but no records folder: run `bakehouse setup` in the "
                          "main clone, or `bakehouse setup --pointer <main clone>` in a lane clone")
    records = Path(rec)
    if not records.is_absolute():  # a hand-set relative pointer is read from the repo root
        records = Path(os.path.normpath(top / records))
    if records.resolve() == top.resolve() or top.resolve() in records.resolve().parents:
        raise SetupNeeded(f"{top}: the records folder {records} is the project's own folder or inside it, and "
                          "records never live in the project tree: run `bakehouse setup` in the main clone, or "
                          "`bakehouse setup --pointer <main clone>` in a lane clone")
    gitdirs = {_git(records, "rev-parse", "--path-format=absolute", d) for d in ("--git-dir", "--git-common-dir")}
    # BK64 (61): the records worktree's top folder asked once (each ask is a git process), in the same order
    if not records.is_dir() or (rtop := toplevel(records)) is None or rtop.resolve() != records.resolve() \
            or (_git(records, "symbolic-ref", "-q", "HEAD") != f"refs/heads/{RECORDS_BRANCH}" and len(gitdirs) == 1):
        raise SetupNeeded(f"{top}: the records folder {records} is missing or is not a records checkout (a "
                          f"worktree on the branch {RECORDS_BRANCH}; the main clone may have moved): run "
                          "`bakehouse setup` again")
    if _git(records, "symbolic-ref", "-q", "HEAD") != f"refs/heads/{RECORDS_BRANCH}":
        # a linked worktree off its branch: the records worktree, detached or switched
        raise SetupNeeded(f"{top}: the records folder {records} is not on the branch {RECORDS_BRANCH} (a detached "
                          f"HEAD, as in a rebase, or another branch): run `git -C {records} switch {RECORDS_BRANCH}`")
    if len(gitdirs) == 1:
        # a checkout on the records branch with its own git folder: records committed there never reach the project
        raise SetupNeeded(f"{top}: the records folder {records} is a separate clone on the branch {RECORDS_BRANCH}, "
                          f"not a worktree of {top} or of its main clone, so records committed there never reach the "
                          "project: run `bakehouse setup` in the main clone, or `bakehouse setup --pointer <main "
                          "clone>` in a lane clone")
    common = Path(_git(records, "rev-parse", "--path-format=absolute", "--git-common-dir"))
    own = _git(top, "rev-parse", "--path-format=absolute", "--git-common-dir")
    if not own or common.resolve() != Path(own).resolve():
        # a lane clone: its records worktree is a worktree of its main clone, judged as `setup --pointer` judges it
        why = main_clone_problem(top, common.parent)
        if why:
            raise SetupNeeded(f"{top}: the records folder {records} is a worktree of {common.parent}, and {why}: run "
                              "`bakehouse setup --pointer <main clone>` in a lane clone, or `bakehouse setup` in the "
                              "main clone")
    has_format(records)  # BadFormat: an unknown FORMAT, or a frozen ledger that changed
    return Project(root=top, team=team, records=records)


def file_sha(path: Path) -> str:
    """A file's sha256, or ABSENT when it does not exist: what FORMAT records for each frozen ledger."""
    try:
        return hashlib.sha256(Path(path).read_bytes()).hexdigest()
    except FileNotFoundError:
        return ABSENT


def changed_frozen(frozen: dict, sha):
    """The one rule for a frozen ledger, its sha256 is the one FORMAT holds: yields (file, its sum) for each that
    breaks it, the files read through sha(file)."""
    for rel in sorted(frozen):
        got = sha(rel)
        if got != frozen[rel]:
            yield rel, got


def would_break(read) -> tuple | None:
    """(file, whether FORMAT lists it as absent) for the first frozen ledger that would break the rule in a records folder whose files read(path) gives (bytes, or
    None for no file): what records_sync asks of a merge's result before it merges. None with no FORMAT file there."""
    try:
        frozen = json.loads(read(FORMAT_FILE))["frozen"]
    except (TypeError, ValueError, KeyError):  # no FORMAT file, or one has_format refuses for its own reason
        return None
    if not isinstance(frozen, dict):
        return None

    def sha(rel):
        data = read(rel)
        return ABSENT if data is None else hashlib.sha256(data).hexdigest()

    return next(((rel, frozen[rel] == ABSENT) for rel, _ in changed_frozen(frozen, sha)), None)


def has_format(records) -> bool:
    """Whether the records folder has a FORMAT file. BadFormat: a FORMAT this bakehouse cannot read (naming the
    bakehouse version it says it needs), one that is missing while HEAD holds it, or a frozen ledger whose sha256 is
    not the one FORMAT records (naming it: an older bakehouse may still be writing it)."""
    path = Path(records) / FORMAT_FILE
    if not os.path.lexists(path):
        if _git(Path(records), "cat-file", "-e", f"HEAD:{FORMAT_FILE}") is not None:
            # git holds it and the disk does not: read as absent, the tools would append to the frozen files
            raise BadFormat(f"{path} is missing, and the records branch's HEAD holds it: "
                            f"restore it with `git -C {records} checkout -- {FORMAT_FILE}`")
        return False
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise BadFormat(f"{path} cannot be read as a records format ({e}): restore it from git "
                        f"(`git -C {records} checkout -- {FORMAT_FILE}`)")
    fmt = data.get("format") if isinstance(data, dict) else None
    if fmt != FORMAT:
        need = data.get("bakehouse") if isinstance(data, dict) else None
        raise BadFormat(f"{path} says records format {fmt!r}, which this bakehouse does not read (it reads "
                        f"format {FORMAT}): it needs bakehouse "
                        f"{need if isinstance(need, str) else 'of a later version'}; update bakehouse on this machine")
    frozen = data.get("frozen")
    if not isinstance(frozen, dict) or set(frozen) != set(LEDGERS.values()):
        raise BadFormat(f"{path} does not list the five frozen ledgers ({', '.join(sorted(LEDGERS.values()))}): "
                        f"restore it from git (`git -C {records} checkout -- {FORMAT_FILE}`)")
    for rel, got in changed_frozen(frozen, lambda rel: file_sha(Path(records) / rel)):
        raise BadFormat(f"the frozen ledger {rel} in {records} is not the file {FORMAT_FILE} froze (sha256 "
                        f"{frozen[rel]}, now {got}): since migration only writer files are appended, so another "
                        f"bakehouse, older than {FORMAT_VERSION}, may still be writing it. Update bakehouse on every "
                        f"machine, then restore {rel} as {FORMAT_FILE} froze it (`git -C {records} log -- "
                        f"{FORMAT_FILE}` names the commit) and record its new lines again with this bakehouse")
    return True


def writer_folder(legacy: Path) -> Path:
    """A ledger's writer files' folder: the legacy file's path without `.jsonl` (ops/events.jsonl -> ops/events/)."""
    return Path(legacy).with_suffix("")


def writer_id(records) -> str | None:
    """The records worktree's writer id (git config bakehouse.writer), or None when it has none. One per records
    worktree: a lane clone's records worktree is its main clone's, so its lanes share the main clone's id."""
    return _git(Path(records), "config", "--local", "--get", WRITER_KEY) or None  # never a global or system value


def ledger_files(records, field: str) -> list:
    """The files of the ledger `field` (a key of LEDGERS), in read order: the single file first (it may not exist),
    then every writer file, sorted by name: those on disk and those the records worktree's HEAD holds, so a deleted
    writer file is still read as git holds it. The one read order for every reader. BadFormat: as has_format."""
    legacy = Path(records) / LEDGERS[field]
    has_format(records)
    folder = writer_folder(legacy)
    names = {p.name for p in folder.glob("*.jsonl")} if folder.is_dir() else set()
    held = _git(Path(records), "ls-tree", "--name-only", "HEAD", "--", f"{writer_folder(LEDGERS[field])}/")
    names |= {Path(x).name for x in (held or "").splitlines() if x.strip()}
    return [legacy] + [folder / n for n in sorted(names) if n.endswith(".jsonl") and WRITER.fullmatch(n[:-6])]


def part_start(writer: str) -> str:
    """What the names of a writer's later files start with. `0` sorts after the `.` of <writer>.jsonl, so they are read
    after it. An id with no room for the six characters keeps its first part, its last letter there raised to z (so
    the name still sorts after the id's), and a hash of the whole id, so two long ids do not share a file."""
    if len(writer) <= 26:
        return f"{writer}0-"
    return f"{writer[:18].rstrip('z')[:-1]}z{hashlib.sha256(writer.encode()).hexdigest()[:7]}0-"


def in_writer_folder(path: Path) -> bool:
    return f"{path.parent.parent.name}/{path.parent.name}.jsonl" in LEDGERS.values()


def first_file(path: Path) -> Path:
    """The first of the files of path's writer in path's ledger: it names their one lock (ops_ledger.lock_path)."""
    m = PART.fullmatch(path.stem)
    if not m or not in_writer_folder(path):
        return path
    long = (p for p in path.parent.glob("*.jsonl") if len(p.stem) > 26 and part_start(p.stem) == m[1])
    return next(long, path.with_name(f"{m[1][:-2]}.jsonl"))


def writer_files(path: Path) -> list:
    """The files on disk of path's writer in path's ledger, in the order they were written; path alone, when it is on
    disk, outside the writer folders."""
    if not in_writer_folder(path):
        return [path] if path.is_file() else []
    first = first_file(path)
    start = part_start(first.stem)
    parts = [p for p in path.parent.glob(f"{start}*.jsonl") if (m := PART.fullmatch(p.stem)) and m[1] == start]
    return [first] * first.is_file() + sorted(parts)


def latest_file(path: Path) -> Path:
    """The last file on disk of path's writer in path's ledger; path itself when there is none."""
    return (writer_files(path) or [path])[-1]


def line_file(path: Path) -> Path:
    """The file that takes the next line of path's writer (BK99): its latest one, or, once that one has PART_LIMIT
    bytes and HEAD holds every byte of it, the next, which the line then makes. The one rule for the change of file.
    A writer asks it again under the ledger's lock, since another command may have started the next file meanwhile."""
    path = latest_file(path)
    if not in_writer_folder(path) or not path.is_file() or path.stat().st_size < PART_LIMIT:
        return path
    data = path.read_bytes()
    held = subprocess.run(["git", "-C", str(path.parent), "show", f"HEAD:./{path.name}"], capture_output=True,
                          check=False, env=git_env())
    if held.returncode or held.stdout != data:
        return path
    m = PART.fullmatch(path.stem)
    after = path.with_name(f"{part_start(first_file(path).stem)}{int(m[2]) + 1 if m else 2:04d}.jsonl")
    return after if after.name > path.name else path  # no name sorts after it (9999 files, an id of z's): go on in it


def writer_file(records, field: str) -> Path:
    """The file this records worktree's writer appends to for the ledger `field`: with a valid writer id (1 to 32
    letters, digits or hyphens), the one line_file gives from <writer folder>/<writer id>.jsonl; with
    none, the single file. SetupNeeded: a FORMAT file, which freezes the single file, and no valid writer id;
    BadFormat: as has_format."""
    legacy = Path(records) / LEDGERS[field]
    frozen = has_format(records)
    w = writer_id(records)
    if w and WRITER.fullmatch(w):
        return line_file(writer_folder(legacy) / f"{w}.jsonl")
    if not frozen:
        return legacy
    if not w:
        raise SetupNeeded(f"the records folder {records} keeps one file per writer, and its records worktree has no "
                          f"writer id (git config {WRITER_KEY}), so nothing is written: run `bakehouse setup` in the "
                          "main clone, which sets one")
    raise SetupNeeded(f"the writer id {w!r} (git config {WRITER_KEY} in {records}) is not 1 to 32 letters, digits "
                      f"or hyphens, so nothing is written: set it with `git -C {records} config {WRITER_KEY} "
                      "<name>`, or unset it and run `bakehouse setup` in the main clone")


def lacks_merge_tree(returncode: int, stderr: str) -> bool:
    """Whether `git merge-tree --write-tree` ended as a git older than 2.38 ends it, which does not know the option:
    the one rule, for close's --merged check (predict-gate.py) and the records sync. Such a git ends a call with more
    than three arguments with its usage (129), and reads the sync's three as revisions (128, unknown rev)."""
    return returncode == 129 or "usage" in stderr.lower() or "unknown rev --write-tree" in stderr


def main_clone_problem(top: Path, main: Path) -> str | None:
    """Why the clone at main is not the main clone of the clone at top, or None when it is: a shallow top's HEAD
    commit is not in main, or the two share no root commit. The one rule for `bakehouse setup --pointer` and for
    find, which judges a lane clone's records worktree by its repository."""
    if _git(top, "rev-parse", "--is-shallow-repository") == "true":
        # a shallow clone's root commit is its cut-off point: the main clone must hold its HEAD commit instead
        head = _git(top, "rev-parse", "HEAD")
        if not head or _git(main, "cat-file", "-e", f"{head}^{{commit}}") is None:
            return (f"{main} does not hold {top}'s HEAD commit ({head or 'none'}), so it is not the main clone of "
                    "this shallow clone")
        return None
    roots = [set((_git(w, "rev-list", "--max-parents=0", "HEAD") or "").split()) for w in (top, main)]
    if not roots[0] & roots[1]:
        return f"{main} shares no root commit with {top}, so it is not a clone of this project"
    return None


DEFAULT_REVIEWS = "axis/runs/"
RUNS = "runs/"
# A brief the PM saved in a record folder before a dispatch (skills/pm/SKILL.md, "The records the PM keeps"):
# brief.<role>.<round>.md. It is the PM's, so no reader of a record folder takes it as findings or as an agent's
# own record.
BRIEF = re.compile(r"brief\..+\.md")


def reviews_problem(v, root=None) -> str | None:
    """Why the binding's `reviews` value v is not a folder in the code tree, or None when it is one: it is not
    text, or is blank, or is a full path, or has a `..` part. The one rule for the role hook (agent-roles.py
    reviews_folder) and preflight check 3. root: the repository, so a full path is said to be inside it or
    outside it; without root a full path is only named as one."""
    if not isinstance(v, str) or not v.strip():
        return "is not a path"
    if os.path.isabs(v):
        if root is None:
            return "is a full path: name the folder relative to the repository root"
        p, top = Path(v).resolve(), Path(root).resolve()
        if p != top and top not in p.parents:
            return "is outside the repository"
        return "is a full path inside the repository: name the folder relative to the repository root" + (
            f", as '{p.relative_to(top).as_posix()}/'" if p != top else "")
    if ".." in Path(v).parts:
        n = os.path.normpath(v)
        if n == ".." or n.startswith("../"):
            return "is outside the repository"
        return f"has a '..' part: name the folder without one, as '{n}/'"
    return None


class BadRuns(ValueError):
    """The binding's `runs` field is not one the run-folder rule reads; the message names the fix."""


def runs_mode(binding: dict) -> str:
    """"records", "tree" or "local": the binding's `runs`; without it, "tree" when the binding names `reviews` (a
    binding from before records mode keeps its run folders where they are), else "records". BadRuns: `runs` is any
    other value, or "records" beside a `reviews` folder."""
    if "runs" not in binding:
        return "tree" if "reviews" in binding else "records"
    runs = binding["runs"]
    if runs not in ("records", "tree", "local"):
        raise BadRuns(f'the binding\'s "runs" is {runs!r}: it is "records" (run folders on the records branch, '
                      f'under {RUNS}), "tree" (in the code tree, under "reviews") or "local" (in the checkout under '
                      '"reviews", not committed)')
    if runs == "records" and "reviews" in binding:
        raise BadRuns('the binding says "runs": "records" and names a "reviews" folder: in records mode the run '
                      f'folders are {RUNS} in the records worktree, so drop "reviews", or say "runs": "tree"')
    return runs


def runs_location(project, binding: dict, repo=None) -> tuple[Path, str, str]:
    """Where the project keeps its run (record) folders: (the checkout git reads them in, the folder in it, mode).
    The one answer for every reader of a record folder (close, seal, records-check, the signals, the role hook).
    Records mode: (the records worktree, "runs/", "records"). Tree mode, as before records mode: (repo, else the
    project's root; the binding's `reviews` as written, or "axis/runs/" when it names none; "tree"). Local mode:
    as tree mode, with "local": the folders are in the checkout and never in git, so a reader reads them from disk,
    and a closed work order's are read from its close receipt, never from the folder. Each reader
    checks a `reviews` value as it did before. With no project (a binding file given for a repo with no team)
    there is no records worktree: tree mode in repo with the default folder, as before records mode. BadRuns: a
    bad `runs` (runs_mode)."""
    mode = runs_mode(binding)
    if mode == "records" and project is None and repo is not None:
        mode = "tree"
    if mode in ("tree", "local"):
        return (Path(repo) if repo is not None else project.root), binding.get("reviews", DEFAULT_REVIEWS), mode
    if project is None:
        raise BadRuns(f"the binding keeps run folders on the {RECORDS_BRANCH} branch, and no project was given, "
                      "so there is no records worktree")
    return project.records, RUNS, mode


class BadCodeRoots(ValueError):
    """The binding's signal.codeRoots or records.codeRoots is not a list of folders; the message names the field
    and the fix."""


class CodeRootsDisagree(BadCodeRoots):
    """The binding names signal.codeRoots and records.codeRoots, and they are different folders; the message names
    both and the fix."""


OUTSIDE_RECORDS = "(outside the records worktree)"


def ledger_name(ledger, project) -> str:
    """The ops ledger as a register or a refusal names it, never by a machine path: in the project's records
    worktree, by its path there; anywhere else (or with no project), by its file name under OUTSIDE_RECORDS."""
    if project is not None:
        try:
            return Path(ledger).resolve().relative_to(Path(project.records).resolve()).as_posix()
        except ValueError:
            pass
    return f"{OUTSIDE_RECORDS}/{Path(ledger).name}"


def is_code_root(r) -> bool:
    """One entry of a code-roots list: a path inside the repository, written from its top: a string with more than
    slashes in it, with no leading / (git reads `/src/` as a path outside the repository) and no .. that leaves the
    repository. The one rule for code_roots and preflight check 4."""
    if not (isinstance(r, str) and r.strip("/")) or r.startswith("/"):
        return False
    n = os.path.normpath(r)
    return n != ".." and not n.startswith("../")


def code_roots(binding: dict):
    """The folders whose commits are code: the binding's signal.codeRoots when `signal` is an object that names
    them, else its records.codeRoots, else None. The one answer for close, seal, seal-code, records-check and
    preflight. BadCodeRoots: the field used is not a list of folder names (preflight check 2 and records-check
    name the full rule for records.codeRoots, check 4 for signal.codeRoots). CodeRootsDisagree: both fields are
    lists of folders and name different ones (compared as sets of paths, so `src` is `src/` and `./src/`)."""
    sig = binding.get("signal")
    if isinstance(sig, dict) and sig.get("codeRoots"):
        field, roots = "signal.codeRoots", sig["codeRoots"]
    else:
        rec = binding.get("records")
        field, roots = "records.codeRoots", rec.get("codeRoots") if isinstance(rec, dict) else None
    if not roots:
        return None
    if not isinstance(roots, list) or not all(is_code_root(r) for r in roots):
        raise BadCodeRoots(f"the binding's {field} = {json.dumps(roots)} is not a list of repository folders, "
                           'each written from the repository\'s top, with no leading / and no .. that leaves it, '
                           'for example ["src/"]')
    rec = binding.get("records")
    other = rec.get("codeRoots") if field == "signal.codeRoots" and isinstance(rec, dict) else None
    if other and isinstance(other, list) and all(is_code_root(r) for r in other):
        if {os.path.normpath(r) for r in roots} != {os.path.normpath(r) for r in other}:
            raise CodeRootsDisagree(
                f"the binding's signal.codeRoots = {json.dumps(roots)} and records.codeRoots = {json.dumps(other)} "
                "name different folders, and every tool would use signal.codeRoots alone: list the same folders in "
                "both, or remove records.codeRoots")
    return roots


class BadMainFollows(ValueError):
    """The binding's mainFollows is not {"branch": "<a branch>"}; the message names the fix."""


def main_follows(binding: dict) -> str | None:
    """The branch the binding's mainFollows names: engine changes merge into it as each work order closes, and it
    merges into a product branch only between work orders, before the next baseline. None when the binding has no
    mainFollows (the check is off). BadMainFollows: any other form. The one rule for seal, close, session-start and
    preflight."""
    if "mainFollows" not in binding:
        return None
    v = binding["mainFollows"]
    if not isinstance(v, dict) or not isinstance(v.get("branch"), str) or not v["branch"].strip():
        raise BadMainFollows(f'the binding\'s "mainFollows" = {json.dumps(v)} is not an object naming a branch: '
                             'write {"branch": "main"}, naming the branch engine changes merge into')
    return v["branch"]


def main_clone(project: Project) -> Path | None:
    """The main clone: the repository of the project's records worktree, its git common dir's parent (find makes
    sure a lane clone's records worktree is a worktree of its main clone). None when git cannot say."""
    common = _git(project.records, "rev-parse", "--path-format=absolute", "--git-common-dir")
    return Path(common).parent if common else None


def main_tip(project: Project, branch: str) -> str | None:
    """The commit the main clone's own `branch` names, read in the main clone with no fetch: never a checkout's own
    `branch` or its origin/<branch>, which can be stale. None when the main clone has no such branch."""
    main = main_clone(project)
    return _git(main, "rev-parse", "-q", "--verify", f"refs/heads/{branch}^{{commit}}") if main else None


def base_branch(repo: Path, follows: str | None) -> str | None:
    """The base branch in `repo`: the branch mainFollows names (`follows`), else main, else master, the first that is
    a local branch there; None when none is. The one rule for bakehouse_door's binding check and mutate.py's route
    line (BK25)."""
    return next((b for b in ([follows] if follows else []) + ["main", "master"]
                 if _git(repo, "rev-parse", "-q", "--verify", f"refs/heads/{b}^{{commit}}")), None)


ITEM_ID = re.compile(r"^[\s>*\-]*id:\s*`?([^\s`]+)`?\s*$", re.I)  # an item's `id:` line, as bakehouse_door reads it
ITEM_BRANCH = re.compile(r"^[\s>*\-]*branch:\s*`?([^\s`]+)`?\s*$", re.I)


def item_branch(text: str, wo: str) -> str | None:
    """The branch the `branch:` line of the item whose `id:` field is wo names, or None. The only reader of that line
    (BK23, the architect's option B): the item runs from its `id:` line to the next `id:` line, as
    bakehouse_door.item_ground reads an item; its first `branch:` line counts."""
    mine = False
    for line in text.splitlines():
        m = ITEM_ID.match(line)
        if m:
            mine = m.group(1).lower() == wo.lower()
            continue
        b = ITEM_BRANCH.match(line) if mine else None
        if b:
            return b.group(1)
    return None


def work_order_branch(code, binding: dict, wo: str) -> str | None:
    """wo's branch (item_branch) in the binding's tracker file of the checkout code: its working tree first, else the
    newest local branch tip (committer date) whose copy names one, as bakehouse_door.ground_line reads an item's
    ground: line. None when the binding names no tracker file or no copy names a branch for wo."""
    tracker = binding.get("tracker", {}).get("file") if isinstance(binding.get("tracker"), dict) else None
    if not isinstance(tracker, str) or not tracker:
        return None
    try:
        found = item_branch((Path(code) / tracker).read_text(encoding="utf-8", errors="replace"), wo)
    except OSError:
        found = None
    for ref in [] if found else (_git(Path(code), "for-each-ref", "--sort=-committerdate", "--format=%(refname)",
                                      "refs/heads") or "").split():
        text = _git(Path(code), "show", f"{ref}:{tracker}")
        found = item_branch(text, wo) if text else None
        if found:
            break
    return found


def branch_tip(code, branch: str) -> str | None:
    """The commit the local branch names in the checkout code's repository, or None."""
    return _git(Path(code), "rev-parse", "-q", "--verify", f"refs/heads/{branch}^{{commit}}")


def off_branch(code, branch: str, tip: bool = True) -> str | None:
    """None when the checkout code is on branch, or (tip) its HEAD is that branch's tip (BK18's settled wording);
    else the head found, as "<its branch, or a detached HEAD> at <commit>", for a refusal line. The rule for seal and
    seal-code (BK18) and the stop hook's gate-path reader (BK19). seal-code passes tip=False: `git commit` moves the
    branch checked out, so at the tip on another branch or a detached HEAD it would commit off the work order's
    branch (the owner's blind review F2)."""
    on = _git(Path(code), "symbolic-ref", "-q", "--short", "HEAD")
    head = _git(Path(code), "rev-parse", "HEAD")
    if on == branch or (tip and head and head == branch_tip(code, branch)):
        return None
    return f"{on or 'a detached HEAD'} at {(head or 'no commit')[:8]}"


def commits_naming(code, token: "re.Pattern", *rev: str) -> list:
    """[(commit, subject)] of the commits rev reaches (default HEAD), newest first, whose subject holds token (a
    whole-token search, records-check.id_search). [] when git cannot read them. BK3: preflight's check of a work
    order id's history and setup's note on the tracker id form read commit subjects only through this."""
    out = _git(Path(code), "log", "--format=%h%x09%s", *(rev or ("HEAD",)))
    pairs = [line.split("\t", 1) for line in (out or "").splitlines() if "\t" in line]
    return [(h, subject) for h, subject in pairs if token.search(subject)]


def first_id(subject: str, wo: str, form) -> str | None:
    """The first tracker id the subject holds, by the binding's id form (with no form, wo itself is the only id
    looked for); None when it holds none. The one place that reads an id out of a subject: names_wo's reading, and
    predict-gate's released_view asks it whether a commit names no work order at all (BK75 fix round 1)."""
    body = re.sub(r"(\$|\\Z)$", "", re.sub(r"^(\^|\\A)", "", form)) if isinstance(form, str) else re.escape(wo)
    m = re.compile(rf"(?<![A-Za-z0-9])(?:{body})(?![A-Za-z0-9])").search(subject)
    return m.group() if m else None


def names_wo(subject: str, wo: str, form) -> bool:
    """The subject's first tracker id is the work order, by the binding's id form: the one rule that gives a commit
    to a work order, for close's code order (predict-gate) and preflight's check 8 (BK3; the owner's blind review
    F1: a subject that names the id only after another id is that other id's)."""
    return first_id(subject, wo, form) == wo


def missing_engine_commits(project: Project, tip: str, since: str, roots) -> int | None:
    """How many commits reachable from tip (a main clone commit) and not from since (a commit of the project's
    checkout) touch the code roots (any commit when roots is None); None when git cannot count them. Counted in the
    checkout with the main clone's objects readable too, so a lane clone needs no fetch."""
    env = dict(os.environ)
    common = _git(project.records, "rev-parse", "--path-format=absolute", "--git-common-dir")
    if common:  # git skips it silently when it is the checkout's own object folder (the main clone itself)
        env["GIT_ALTERNATE_OBJECT_DIRECTORIES"] = str(Path(common) / "objects")
    try:
        p = subprocess.run(["git", "-C", str(project.root), "rev-list", "--count", tip, "--not", since, "--",
                            *(roots or [])], capture_output=True, text=True, check=False, env=env)
    except OSError:
        return None
    return int(p.stdout.strip()) if p.returncode == 0 and p.stdout.strip().isdigit() else None


def records_owner(folder, env=os.environ) -> Project | None:
    """The project whose records worktree holds folder (a folder not made yet: its nearest parent), or None. git's
    common dir names the main clone, and that clone's `bakehouse.records` pointer must name this checkout.
    SetupNeeded: folder is in a checkout on the records branch that is not a linked worktree (a separate clone)."""
    p = Path(folder)
    while not p.is_dir() and p != p.parent:
        p = p.parent
    top = toplevel(p)
    common = _git(p, "rev-parse", "--path-format=absolute", "--git-common-dir") if top else None
    if not common or Path(common).parent.resolve() == top.resolve():
        if common and not os.path.lexists(top / ".team" / "binding.json") \
                and _git(top, "symbolic-ref", "-q", "HEAD") == f"refs/heads/{RECORDS_BRANCH}":
            raise SetupNeeded(f"{folder} is in {top}, a separate clone on the branch {RECORDS_BRANCH}, not a records "
                              "worktree (a worktree of a main clone), so it maps back to no project: run "
                              "`bakehouse setup` in the main clone, which makes its records worktree")
        return None  # not in a git repo, or in a main checkout: no records worktree
    try:
        project = find(Path(common).parent, env)
    except SetupNeeded:
        return None
    return project if project is not None and project.records.resolve() == top.resolve() else None


# No home paths in records (0.18.1): every path bakehouse writes into a record is relative to the repository root it is
# under, or ~/... under a home folder outside every root. A path is matched only at its start (not inside another).
# A path starts at the start of the text or after a character that cannot be inside a path. A home path may also follow
# file:// or a one-letter option glued to it (-I/Users/<name>/inc); a root path may not (it would read as -Iinc).
_EDGE = r"(?P<pre>^|(?<=[^\w.~/-]))"
# A home path's edge: the start, a non-path character, file://, or glued to a short or (0.18.18) long option.
_HOME_EDGE = r"(?P<pre>^|(?<=[^\w.~/-])|file://|(?<![\w-])-[A-Za-z]|(?<![\w-])--[A-Za-z][\w-]*)"
_STOP = r"(?=/|$|[^\w.-]|\.(?![\w-]))"  # a path's end: a slash, the end, a non-path character, or a closing full stop
# "/+": extra leading slashes (//Users/b) are the same absolute path (0.18.18); they go with the home part.
_HOMES = re.compile(_HOME_EDGE + r"/+(?i:users|home)/[\w-]+(?:\.[\w-]+)*(?![\w-])(?!\.[\w-])")  # any case (0.18.38)
# After a root's slashes, what ends the path (the root becomes "."): the end, a space, a slash, closing punctuation, or a
# closing quote. Anything else (a name, a glob, a brace, $, an opening quote) continues it (the root and slashes go).
_ENDS = r"""$|[\s/)\]},;:]|["'`](?:$|[\s)\]},;:])"""
# the status count: scrub's edges, with a looser name, so it sees a home path scrub leaves; never a relative path
_COUNTED = re.compile(_HOME_EDGE + r"/+(?i:users|home)/[\w-]+")
_URL_HOST = re.compile(r"[A-Za-z][\w+.-]*://[^/\s]+$")


def scrub(value, roots=()):
    """A copy of a JSON-able value with only its strings changed: inside each string, an absolute path under one of
    roots becomes relative to the longest such root (the root itself becomes "."); any other path under a home folder
    (/Users/<name>, /home/<name>, or $HOME) becomes ~/...; every other path is left alone."""
    if isinstance(value, dict):
        return {k: scrub(v, roots) for k, v in value.items()}
    if isinstance(value, list):
        return [scrub(v, roots) for v in value]
    if not isinstance(value, str) or "/" not in value:
        return value
    forms = set()
    for r in roots:
        if r:
            forms |= {str(r).rstrip("/"), os.path.realpath(str(r))}
    forms |= {f[len("/private"):] for f in forms if f.startswith("/private/")}
    for r in sorted((f for f in forms if f and f != "/"), key=len, reverse=True):
        value = re.sub(_EDGE + re.escape(r) + r"(?:(?P<sl>/+)(?!" + _ENDS + r")|/*(?=$|[^\w.~/-]|\.(?![\w-])))",
                       lambda m: m.group("pre") + ("" if m.group("sl") else
                                                   "./" if m.string[m.end():m.end() + 1] == "." else "."), value)
    # a root then a closing full stop is "./." (0.18.38: ".." read as the parent folder)
    home = os.environ.get("HOME", "").rstrip("/")
    for h in sorted({home, os.path.realpath(home)} if home and home != "/" else set(), key=len, reverse=True):
        value = re.sub(_HOME_EDGE + re.escape(h) + _STOP, lambda m: m.group("pre") + "~", value)
    return _HOMES.sub(lambda m: m.group("pre") + "~", value)


def record_roots(path, *more) -> list:
    """The repository roots a record file's writer knows: the repo that holds path (the records worktree), its main
    clone (git's common dir), and any more given (the project's own repo)."""
    here = Path(path)
    while not here.is_dir() and here != here.parent:
        here = here.parent
    roots = [str(m) for m in more if m]
    top = _git(here, "rev-parse", "--show-toplevel")
    if top:
        roots.append(top)
        common = _git(here, "rev-parse", "--path-format=absolute", "--git-common-dir")
        if common and Path(common).name == ".git":
            roots.append(str(Path(common).parent))
    return roots


def _home_hit(line) -> bool:
    """True when the line holds a home path anywhere except as a path on a URL's host (https://host/Users/x)."""
    return any(not _URL_HOST.search(line[:m.start()]) for m in _COUNTED.finditer(line))


def home_path_lines(path) -> tuple:
    """(how many lines of a record file still hold an absolute home path, the first one's number); (0, None) when
    none do or the file is missing."""
    try:
        lines = Path(path).read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return 0, None
    hit = [n for n, line in enumerate(lines, 1) if _home_hit(line)]
    return len(hit), (hit[0] if hit else None)


def main(argv) -> int:
    owner = bool(argv) and argv[0] == "--owner"
    argv = argv[1:] if owner else argv
    files = argv[0] if argv and argv[0] in ("--read", "--write") else None
    argv = argv[1:] if files else argv
    if not argv or argv[0] not in FIELDS or (files and argv[0] not in LEDGERS):
        print(f"usage: locator.py [--owner] <{'|'.join(FIELDS)}> [folder]\n"
              f"       locator.py [--owner] --read|--write <{'|'.join(LEDGERS)}> [folder]", file=sys.stderr)
        return 2
    try:
        p = find(argv[1] if len(argv) > 1 else None)
        if p is None and owner:
            p = records_owner(argv[1] if len(argv) > 1 else Path.cwd())
    except SetupNeeded as e:
        print(f"bakehouse: {e}", file=sys.stderr)
        return SETUP_NEEDED
    if p is None:
        return NO_TEAM
    try:
        if files == "--read":
            print("\n".join(str(x) for x in p.read_files(argv[0])))
        elif files == "--write":
            print(p.write_file(argv[0]))
        else:
            print(getattr(p, argv[0]))
    except SetupNeeded as e:
        print(f"bakehouse: {e}", file=sys.stderr)
        return SETUP_NEEDED
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
