#!/usr/bin/env python3
"""Team preflight: check a repository's binding before a team job or the health watch starts.

The checks are listed in docs/PROJECT-TEAM.md, "Preflight". Standard library only. Reads files and runs
read-only git commands; it never writes to the repository or its records.

Usage:
  team-preflight.py refactor <part>      [--repo DIR] [--binding FILE]
  team-preflight.py change <work-order>  [--repo DIR] [--binding FILE]
  team-preflight.py health               [--repo DIR] [--binding FILE]
  team-preflight.py startup              [--repo DIR] [--binding FILE]

--repo defaults to the working directory. The binding is the project's (runtime/locator.py: .team/ or
the sidecar folder); --binding replaces it (for a scratch copy). approvals.json is read from the
binding's folder.

Checks, in order: 1 binding exists; 2 it parses, has the fields its `owned` value requires (and
`register` and `signal` for `refactor` and `health`, the jobs that use them, an empty one counting as missing;
when present, `register` is a string and `signal` a string or an object), names code roots for `change`
(runtime/locator.py code_roots: signal.codeRoots, else records.codeRoots), names a machine-checked
prediction file (`gates.predictedMoves.prediction`, one predict-gate reads), only adds to the record
contracts (`records`, runtime/records-check.py), has a well-formed `mutation`
block when it has one (runtime/mutate.py), says where the run folders are with a `runs` the locator reads
("records", "tree" or "local", and "records" never beside `reviews`; runtime/locator.py runs_mode; a binding with
`reviews` and no `runs` is noted; with "local" the run folder is ignored by git and holds no committed file, check 3), has a `mainFollows` of the form {"branch": "<a branch>"} when it has one
(runtime/locator.py main_follows), and uses only the closed placeholder list (a careLimits.paths glob that can
match nothing under a code root is noted); 3 every path
field (each `records.codeRoots` entry among them, which is never a git pathspec or a glob; `reviews` by the
role hook's rule, locator.reviews_problem), and every test
path the `mutation` block names, exists in the checkout, and the main clone has the branch `mainFollows`
names; 4 every pointer finds its key (prose gates are listed, not failed), and a generic-script signal is valid (a
missing script is a note, except for `refactor`, which runs the signal); 5 every
role the job dispatches resolves (a `model` or `effort` in a role table that is neither a ladder word nor a `pm` form
is named in a note, never a failure: a dispatch ignores it for that key); 6 for a job when owned is false, an
unconsumed approval of this
exact scope exists; 7 for `change` when reservations are on (`tracker.reserve`, records format 2; runtime/reserve.py),
the work order has a reservation on the records branch or is at or under the floor, a reservation by another writer
being a note (check 2 checks `tracker.reserve`'s shape for every job); 8 for `change`, no commit subject older than
the work order's tracker item names its id (BK3). `startup` runs checks 1-4 and exits 0 when
the repository has no binding.

Prints one line per failure. Exits 1 on any failure, 0 otherwise.
"""
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import locator  # noqa: E402
import bakehouse_counts  # noqa: E402
import reserve  # noqa: E402
import team_roles  # noqa: E402

_gate = importlib.util.spec_from_file_location("predict_gate", Path(__file__).resolve().with_name("predict-gate.py"))
predict_gate = importlib.util.module_from_spec(_gate)
_gate.loader.exec_module(predict_gate)
_records = importlib.util.spec_from_file_location("records_check", Path(__file__).resolve().with_name("records-check.py"))
records_check = importlib.util.module_from_spec(_records)
_records.loader.exec_module(records_check)
_mutate = importlib.util.spec_from_file_location("mutate", Path(__file__).resolve().with_name("mutate.py"))
mutate = importlib.util.module_from_spec(_mutate)
try:  # an error in the runner must not stop preflight for every job; check 2 reports it for a mutation block
    _mutate.loader.exec_module(mutate)
    MUTATE_ERROR = None
except Exception as e:  # noqa: BLE001
    MUTATE_ERROR = f"{type(e).__name__}: {e}"

HERE = Path(__file__).resolve().parent
PLACEHOLDERS = {"root", "register", "id", "n", "date", "part", "name"}
REGEX_FIELDS = {("tracker", "id"), ("signal", "fix"), ("signal", "part"), ("signal", "parts", "match"),
                ("signal", "reviewFinding")}
# signal.parts[].id builds a part id from the match's groups: {1}, {2}, ... are its own placeholders
# (runtime/health-signal.py). The closed list above is for commands, and does not apply there.
GROUP_TEMPLATE_FIELDS = {("signal", "parts", "id")}
PATH_FIELDS = (("tracker", "file"), ("measure", "layerRules"), ("reviews",), ("leaveAlone",), ("records", "codeRoots"))
POINTER = re.compile(r"^([^\s#]+)#([^\s#]+)$")
JOB_ROLES = {"refactor": ["architect", "engineer", "reviewer"], "change": ["engineer", "reviewer"]}
GIT_ENV = dict(os.environ, GIT_OPTIONAL_LOCKS="0")


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, env=GIT_ENV)


def get(d, path):
    for k in path:
        if not isinstance(d, dict) or k not in d:
            return None
        d = d[k]
    return d


def strings(node, path=()):
    """Every string value with its field path, skipping _about."""
    if isinstance(node, str):
        yield path, node
    elif isinstance(node, dict):
        for k, v in node.items():
            if k != "_about":
                yield from strings(v, path + (k,))
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from strings(v, path + (i,))


def label(path):
    return ".".join(str(p) for p in path)


def find_binding(repo):
    try:
        project = locator.find(repo, {k: v for k, v in os.environ.items() if k != "CLAUDE_PROJECT_DIR"})
    except locator.SetupNeeded as e:
        return None, str(e)
    if project is None:
        return None, f"{repo} has no team (no .team/binding.json): the team does not apply to this repository"
    return project.binding, f"{project.binding} cannot be read as a file: the team does not apply to this repository"


def rel_path_ok(v):
    """A repository-relative path: text, not empty, not from / or ~, no `..` part (BK66, alwaysRunTests)."""
    return isinstance(v, str) and bool(v.strip("/ ")) and not v.startswith(("/", "~")) and ".." not in v.split("/")


def check_fields(b, job):
    fails = []
    if not isinstance(b.get("owned"), bool):
        return ["check 2: field 'owned' is missing or not true/false"]
    # only refactor and health read the register and run the signal; change and startup check them when present
    need = [("register",), ("signal",)] if job in ("refactor", "health") else []
    if b["owned"]:
        need += [("tracker", "file"), ("tracker", "id"), ("measure", "commands"),
                 ("gates", "byteIdentical"), ("gates", "predictedMoves", "gates"),
                 ("gates", "predictedMoves", "prediction"), ("branches", "refactor"),
                 ("branches", "change")]
    else:
        need += [("approver",)]
    # an empty `register` or `signal` is absent, as a missing key is (0.7.3)
    fails += [f"check 2: required field '{label(p)}' is missing" for p in need
              if get(b, p) is None or (p in (("register",), ("signal",)) and get(b, p) == "")]
    # a present field of the wrong type: `register` is a path; `signal` is a command or a pointer (a string), or
    # rules for the shipped script (an object), the forms check_pointers and check_signal_rules read
    if b.get("register") is not None and not isinstance(b["register"], str):
        fails.append(f"check 2: field 'register' = {json.dumps(b['register'])} is not a path (the register's file)")
    if b.get("signal") is not None and not isinstance(b["signal"], (str, dict)):
        fails.append(f"check 2: field 'signal' = {json.dumps(b['signal'])} is not a command, a pointer or rules "
                     "for the shipped script (an object)")
    try:
        roots = locator.code_roots(b)
        if job in ("change", "refactor") and roots is None:  # their code commits are told apart by them
            fails.append("check 2: the binding names no code roots: name the code folders in records.codeRoots "
                         "(or signal.codeRoots)")
    except locator.CodeRootsDisagree as e:  # every job: every tool that reads the roots refuses this binding
        fails.append(f"check 2: {e}")
    except locator.BadCodeRoots:
        pass  # records_check.binding_errors, below, names the form
    pred = get(b, ("gates", "predictedMoves", "prediction"))
    if pred is not None and pred not in predict_gate.PREDICTION_NAMES:
        fails.append(f"check 2: 'gates.predictedMoves.prediction' = {json.dumps(pred)} is not a file the "
                     f"predicted-moves gate reads; name {predict_gate.PREDICTION_NAMES[0]} (a prose "
                     "prediction may sit beside it)")
    fails += [f"check 2: {e}" for e in records_check.binding_errors(b)]
    if why := reserve.prefix_problem(b):
        fails.append(f"check 2: {why}")
    try:
        locator.runs_mode(b)
    except locator.BadRuns as e:
        fails.append(f"check 2: {e}")
    # BK66 (72): the tests a change engineer always runs under engineer_tests touched (agent-roles.py refuses a
    # dispatch whose brief misses one); each a file in the checkout (check 3)
    art = b.get("alwaysRunTests")
    if "alwaysRunTests" in b and not (isinstance(art, list) and all(map(rel_path_ok, art))):
        fails.append(f"check 2: field 'alwaysRunTests' = {json.dumps(art)} is not a list of repository-relative test "
                     "file paths (the tests a change engineer always runs under engineer_tests touched)")
    if "mutation" in b and MUTATE_ERROR:
        fails.append(f"check 2: the 'mutation' block cannot be checked: runtime/mutate.py fails to load ({MUTATE_ERROR})")
    elif "mutation" in b:
        fails += [f"check 2: {e}" for e in mutate.mutation_errors(b["mutation"])]
    for path, s in strings(b):
        named = tuple(p for p in path if isinstance(p, str))
        if named in REGEX_FIELDS:
            continue
        if named in GROUP_TEMPLATE_FIELDS:
            bad = [ph for ph in re.findall(r"\{([^{}]*)\}", s) if not ph.isdigit() or ph == "0"]
            if bad:
                fails.append(f"check 2: field '{label(path)}' may only use group numbers such as '{{1}}', got '{{{bad[0]}}}'")
            continue
        if re.search(r"<[^<>]*>", s):
            fails.append(f"check 2: field '{label(path)}' uses a '<...>' placeholder; the binding allows only '{{...}}' from the closed list")
        for ph in re.findall(r"\{([^{}]*)\}", s):
            if ph not in PLACEHOLDERS:
                fails.append(f"check 2: field '{label(path)}' uses placeholder '{{{ph}}}', which is not in the closed list")
    return fails


def check_paths(b, repo):
    fails = []
    root = repo.resolve()
    for path in PATH_FIELDS:
        val = get(b, path)
        if path == ("reviews",) and "reviews" in b:
            # the role hook's own rule (locator.reviews_problem, agent-roles.py reviews_folder), so both refuse
            # the same values: null, a full path, a `..` part (0.7.3, B7)
            why = locator.reviews_problem(val, root)
            if why:
                shown = json.dumps(val) if not isinstance(val, str) or not val.strip() else f"'{val}'"
                fails.append(f"check 3: path field 'reviews' = {shown} {why}")
                continue
        for v in val if isinstance(val, list) else [] if val is None else [val]:
            if not isinstance(v, str) or not v.strip():
                fails.append(f"check 3: path field '{label(path)}' = {json.dumps(v)} is not a path")
                continue
            if path == ("records", "codeRoots") and (v.startswith(":") or any(c in v for c in "*?[")):
                # git would read it as a pathspec, and close's code checks would then match other files or none
                fails.append(f"check 3: path field '{label(path)}' = '{v}' is a git pathspec or a glob: name a folder")
                continue
            target = (repo / v.split("{", 1)[0]).resolve()
            if target != root and root not in target.parents:
                fails.append(f"check 3: path field '{label(path)}' = '{v}' is outside {repo}")
            elif not target.exists():
                fails.append(f"check 3: path field '{label(path)}' = '{v}' does not exist in {repo}")
    art = b.get("alwaysRunTests")
    for v in art if isinstance(art, list) else []:
        if rel_path_ok(v) and not (repo / v).is_file():
            fails.append(f"check 3: path field 'alwaysRunTests' = '{v}' is not a file in {repo}")
    block = b.get("mutation")
    entries = block.get("tests") if isinstance(block, dict) else None
    if MUTATE_ERROR:
        return fails
    for i, e in enumerate(entries if isinstance(entries, list) else []):
        for v in e.get("tests", []) if isinstance(e, dict) and isinstance(e.get("tests"), list) else []:
            if mutate.repo_path_ok(v) and not (repo / v).exists():
                fails.append(f"check 3: path field 'mutation.tests[{i}].tests' = '{v}' does not exist in {repo}")
    links = block.get("links") if isinstance(block, dict) else None
    for k, v in links.items() if isinstance(links, dict) else []:
        if not mutate.repo_path_ok(v):
            continue
        t = (repo / v).resolve()
        if not t.exists():
            fails.append(f"check 3: path field 'mutation.links.{k}' = '{v}' does not exist in {repo}")
        elif (top := git(t, "rev-parse", "--show-toplevel")).returncode or Path(top.stdout.strip()).resolve() != t:
            fails.append(f"check 3: path field 'mutation.links.{k}' = '{v}' is not the top of a git repository "
                         "(the runner snapshots its HEAD)")
    return fails


def yaml_block(lines, key):
    """Lines under a top-level `key:` line, up to the next top-level key; None if absent."""
    for i, line in enumerate(lines):
        if re.match(rf"^{re.escape(key)}:(\s|$)", line):
            end = next((j for j in range(i + 1, len(lines)) if re.match(r"^[^\s#-][^:]*:", lines[j])), len(lines))
            return lines[i + 1:end]
    return None


def yaml_items(block):
    """{id: command's first word or None} for each `- id:` item in a YAML block, read as text."""
    items, cur, want_next = {}, None, False
    for line in block:
        m = re.match(r"^\s*-\s+id:\s*['\"]?([^'\"\s#]+)", line)
        if m:
            cur, want_next = m.group(1), False
            items[cur] = None
            continue
        if cur is None or not line.strip() or line.strip().startswith("#"):
            continue
        if want_next:
            items[cur], want_next = line.split()[0], False
            continue
        m = re.match(r"^\s+command:\s*(.*)$", line)
        if m:
            val = m.group(1).strip().strip("'\"")
            if val in ("", ">", ">-", "|", "|-"):
                want_next = True
            else:
                items[cur] = val.split()[0]
    return items


def runnable(word, repo):
    if not word:
        return False
    word = word.replace("{root}/", "")
    return bool(shutil.which(word)) or (repo / word).is_file() or (repo / ".venv" / "bin" / word).is_file()


def resolve_pointer(ptr, repo):
    """(error or None, {gate id: first word}) for a `file#key` or `file#key.id` pointer."""
    fname, ref = POINTER.match(ptr).groups()
    key, _, item = ref.partition(".")
    target = repo / fname
    if not target.is_file():
        return f"file '{fname}' does not exist", {}
    if target.suffix == ".json":
        try:
            data = json.loads(target.read_text())
        except ValueError as e:
            return f"file '{fname}' is not valid JSON ({e})", {}
        if not isinstance(data, dict) or key not in data:
            return f"key '{key}' not found in {fname}", {}
        node = data[key]
        rows = node if isinstance(node, list) else []
        cmds = {r["id"]: (str(r.get("command", "")).split() or [None])[0]
                for r in rows if isinstance(r, dict) and "id" in r}
    elif target.suffix in (".yaml", ".yml"):
        block = yaml_block(target.read_text().split("\n"), key)
        if block is None:
            return f"no top-level '{key}:' line in {fname}", {}
        cmds = yaml_items(block)
    else:
        return f"file '{fname}' is neither JSON nor YAML", {}
    if item:
        if item not in cmds:
            return f"no item 'id: {item}' under '{key}' in {fname}", {}
        cmds = {item: cmds[item]}
    return None, cmds


def check_pointers(b, repo, job):
    fails, notes = [], []
    entries = [(p, s) for p, s in strings(b)
               if p and p[0] in ("signal", "measure", "gates") and POINTER.match(s)]
    for path, s in entries:
        err, cmds = resolve_pointer(s, repo)
        if err:
            fails.append(f"check 4: pointer '{label(path)}' = '{s}': {err}")
        elif path[0] == "gates":
            prose = [g for g, w in cmds.items() if not runnable(w, repo)]
            if prose:
                notes.append(f"check 4: '{label(path)}' has prose gates, run by the reviewer: {', '.join(prose)}")
    sig = b.get("signal")
    if isinstance(sig, dict):
        f, n = check_signal_rules(sig, repo, job)
        fails += f
        notes += n
    return fails, notes


def check_signal_rules(sig, repo, job):
    """(fails, notes). A missing script fails only `refactor`, the one job that runs the signal;
    the health watch stops at its signal step instead, and `change` never runs it."""
    fails, notes = [], []
    script = sig.get("script")
    if not script:
        fails.append("check 4: signal.script is missing")
    elif not (HERE / f"{script}.py").is_file():
        msg = f"check 4: the generic signal script is not installed yet ({script}.py in {HERE})"
        (fails if job == "refactor" else notes).append(
            msg + ("; the refactor job refreshes the register with it" if job == "refactor" else ""))
    for k in ("fix", "part"):
        if k in sig:
            try:
                re.compile(sig[k])
            except (re.error, TypeError) as e:
                fails.append(f"check 4: signal.{k} does not compile ({e})")
    listed = sig.get("parts")
    if listed is not None and not isinstance(listed, list):
        fails.append("check 4: signal.parts is not a list")
    for i, rule in enumerate(listed if isinstance(listed, list) else []):
        try:
            if re.compile(rule["match"]).groups < 1:
                fails.append(f"check 4: signal.parts[{i}].match needs one group, the part id")
        except (re.error, TypeError, KeyError) as e:
            fails.append(f"check 4: signal.parts[{i}].match is missing or does not compile ({e})")
    if "part" not in sig and not listed:
        fails.append("check 4: signal has no part rule (signal.part or signal.parts)")
    roots = sig.get("codeRoots") or []
    if roots and not (isinstance(roots, list) and all(locator.is_code_root(r) for r in roots)):
        # the shipped script reads a list of folders (health-signal.py): any other form is one line here
        fails.append(f"check 4: signal.codeRoots = {json.dumps(roots)} is not a list of one or more folders, "
                     "each written from the repository's top, with no leading / and no .. that leaves it, "
                     'for example ["src/"]')
        roots = []
    ref = sig.get("ref")
    if not ref or git(repo, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}").returncode:
        return fails + [f"check 4: signal.ref '{ref}' does not resolve in {repo}"], notes
    for root in roots:
        if git(repo, "cat-file", "-e", f"{ref}:{root.rstrip('/')}").returncode:
            fails.append(f"check 4: signal.codeRoots '{root}' does not exist at {ref}")
    if not sig.get("codeRoots"):
        fails.append("check 4: signal.codeRoots is missing or empty")
    return fails, notes


def care_notes(b):
    """Check 2's notes: each careLimits.paths glob that can match nothing under a code root. A work order that
    changes only such files commits no code under the roots, so seal-code finds nothing to seal. A glob can match
    under a root when its text before the first wildcard is under the root, or the root's path starts with it."""
    care = b.get("careLimits")
    globs = care.get("paths") if isinstance(care, dict) else None
    try:
        roots = locator.code_roots(b)
    except locator.BadCodeRoots:
        return []  # check 2 names the form
    if not roots or not isinstance(globs, list):
        return []
    def plain(x):  # `./src/` and `src/` name one folder; a glob's leading `/` is the repository's top
        while x.startswith("./"):
            x = x[2:]
        return x.lstrip("/")

    tops = [plain(r).rstrip("/") for r in roots if isinstance(r, str)]
    notes = []
    for g in globs:
        if not isinstance(g, str) or not g:
            continue  # the door names a malformed careLimits
        lead = plain(re.split(r"[*?\[]", g, 1)[0])
        if not any(lead.startswith(t + "/") or (t + "/").startswith(lead) for t in tops):
            notes.append(f"check 2: careLimits.paths '{g}' is under no code root ({', '.join(roots)}): a work order "
                         "that changes only files it matches commits no code under the code roots, so seal-code "
                         "finds nothing to seal; if those files are code, add their folder to the code roots")
    return notes


def check_local_runs(b, repo):
    """Check 3, local mode ("runs": "local"): the run folders are never committed, so git ignores the folder and
    holds no file under it. Else close's receipt and the folder could disagree, and a deleted folder would show as a
    change to commit."""
    if b.get("runs") != "local" or locator.reviews_problem(b.get("reviews", locator.DEFAULT_REVIEWS), repo):
        return []
    folder = b.get("reviews", locator.DEFAULT_REVIEWS).rstrip("/")
    out = []
    if subprocess.run(["git", "-C", str(repo), "check-ignore", "-q", "--no-index", f"{folder}/x"],
                      capture_output=True).returncode != 0:
        out.append(f"check 3: \"runs\" is \"local\", and git does not ignore '{folder}/': add '{folder}/' to the "
                   ".gitignore, so the run folders are never committed")
    tracked = subprocess.run(["git", "-C", str(repo), "ls-files", "--", f"{folder}/"], capture_output=True,
                             text=True).stdout.split("\n")
    if any(tracked):
        out.append(f"check 3: \"runs\" is \"local\", and git holds {sum(1 for t in tracked if t)} file(s) under "
                   f"'{folder}/': remove them from git (git rm -r --cached '{folder}/') and commit")
    return out


def check_main_follows(b, repo):
    """Check 2: a `mainFollows` is {"branch": "<a branch>"} (locator.main_follows). Check 3: the main clone has that
    branch (locator.main_tip), the one the first baseline's seal reads."""
    try:
        branch = locator.main_follows(b)
    except locator.BadMainFollows as e:
        return [f"check 2: {e}"]
    if branch is None:
        return []
    try:
        project = locator.find(repo, {k: v for k, v in os.environ.items() if k != "CLAUDE_PROJECT_DIR"})
    except locator.SetupNeeded:
        project = None
    if project is None:
        return [f"check 3: 'mainFollows' names the branch {branch}, and {repo} has no records worktree, so its main "
                "clone cannot be found"]
    if locator.main_tip(project, branch) is None:
        return [f"check 3: 'mainFollows' names the branch {branch}, and the main clone {locator.main_clone(project)} "
                f"has no branch {branch}"]
    return []


def check_id_history(b, repo, wo):
    """Check 8, for `change` (BK3): no commit older than the work order's tracker item has its id as the subject's
    first tracker id (locator.names_wo, the rule close gives a commit to a work order by), so a work order never
    adopts commits that are not its own; a subject that names it only after another id is not counted. The item's first commit is the oldest commit of the tracker
    file whose copy holds the item's `id:` line; with no such commit (the item is not committed yet), every commit
    on HEAD is older. Commits from the item's first one on are the work order's own."""
    tracker = get(b, ("tracker", "file"))
    if not wo or not isinstance(tracker, str) or not tracker:
        return []
    first = None
    for c in git(repo, "log", "--reverse", "--format=%H", "-S", wo, "--", tracker).stdout.split():
        copy = git(repo, "show", f"{c}:{tracker}")
        if copy.returncode == 0 and any(m.group(1).lower() == wo.lower() for m in
                                        map(locator.ITEM_ID.match, copy.stdout.splitlines()) if m):
            first = c
            break
    if first is not None and git(repo, "rev-parse", "-q", "--verify", f"{first}^").returncode != 0:
        return []  # the item came with the first commit: nothing is older
    form = get(b, ("tracker", "id"))
    older = [(h, s) for h, s in locator.commits_naming(repo, records_check.id_search(re.escape(wo)),
                                                         *([f"{first}^"] if first else []))
             if locator.names_wo(s, wo, form)]
    if not older:
        return []
    named = "; ".join(f"{h} {subject}" for h, subject in older[:5]) + ("; ..." if len(older) > 5 else "")
    return [f"check 8: {len(older)} commit subject(s) older than {wo}'s tracker item name {wo}: {named}. A work order "
            f"{wo} would count them as its own: pick an id no older commit names"]


def check_roles(b, job, repo, bpath):
    """(fails, notes): resolve each role the job dispatches by §5.1 (team_roles.resolve). A role table that
    cannot be used fails, named; it is never read as one that names no role (S2 fix 2, as the hook's B-N2). So
    does the binding's `roles` when it is not an object (R0.1 S6 #4). bpath: the binding file."""
    broken = [f"check 5: {w}: fix that file" for t in (team_roles.personal_table(), team_roles.shipped_table())
              if (w := team_roles.table_problem(t))]
    if why := team_roles.binding_roles_problem(b):
        broken.append(f"check 5: the binding {bpath} {why}: fix that file")
    if broken:
        return broken, []
    have = team_roles.installed_agents(str(repo))
    lvls = team_roles.levels(b)
    # BK76: a `model` or `effort` that is no value is ignored for its key at a dispatch: named here, never a failure
    notes = [f"check 5: {team_roles.not_a_value(team_roles.table_file(where, bpath), key, field, v)} at a dispatch"
             for where, key, field, v in team_roles.ignored_values(lvls)]
    for role in JOB_ROLES.get(job, []):
        res = team_roles.resolve(f"{job}:{role}", lvls, have)
        for where, key, provs in res["skipped"]:
            notes.append(f"check 5: role {job}:{role}: {where} key '{key}' names {provs}, not installed; skipped")
        if res["fallback"] == "session":
            found = "the session does it"
        elif res["fallback"]:
            found = f"{res['agent']} (review roles never fall to the session)"
        else:
            found = f"{res['agent']} (from {res['where']}, key '{res['key']}')"
        notes.append(f"check 5: role {job}:{role} -> {found}")
    return [], notes


def check_approval(b, job, arg, approvals):
    want = {"refactor": {"part": arg}, "change": {"workOrder": arg}}[job]
    try:
        records = json.loads(approvals.read_text())
    except OSError:
        return [f"check 6: owned is false and {approvals} does not exist: no approval for {job} {arg}"]
    except ValueError as e:
        return [f"check 6: {approvals} is not valid JSON ({e})"]
    match = [r for r in records if isinstance(r, dict) and r.get("scope") == want] if isinstance(records, list) else []
    if any(not r.get("consumed") for r in match):
        return []
    if match:
        return [f"check 6: the approval for scope {json.dumps(want)} is consumed ({match[0]['consumed']}); a consumed approval never starts a job again"]
    return [f"check 6: owned is false and {approvals.name} holds no approval with scope {json.dumps(want)}"]


def main(argv):
    args, opts = [], {}
    it = iter(argv)
    for a in it:
        if a in ("--repo", "--binding"):
            opts[a] = next(it, None)
        else:
            args.append(a)
    job = args[0] if args else None
    if job not in ("refactor", "change", "health", "startup") or (job in JOB_ROLES and len(args) != 2) \
            or (job not in JOB_ROLES and len(args) != 1) or None in opts.values():
        print(__doc__.split("\n\n")[2], file=sys.stderr)
        return 2
    arg = args[1] if len(args) == 2 else None
    cwd = Path(opts.get("--repo") or os.getcwd()).resolve()
    top = git(cwd, "rev-parse", "--show-toplevel")
    repo = Path(top.stdout.strip()) if top.returncode == 0 else cwd

    if opts.get("--binding"):
        bpath, missing = Path(opts["--binding"]).resolve(), f"binding file {opts['--binding']} does not exist"
    else:
        bpath, missing = find_binding(repo)
    if bpath is None or not bpath.is_file():
        if job == "startup":
            print(f"preflight: {missing}")
            return 0
        print(f"FAIL check 1: {missing}")
        return 1

    try:
        b = json.loads(bpath.read_text())
    except ValueError as e:
        print(f"FAIL check 2: {bpath} does not parse as JSON ({e})")
        return 1
    if not isinstance(b, dict):
        print(f"FAIL check 2: {bpath} is not a JSON object")
        return 1

    fails = check_fields(b, job)
    notes = []
    if isinstance(b.get("owned"), bool):
        fails += check_paths(b, repo)
        f4, notes = check_pointers(b, repo, job)
        fails += f4
    fails += check_main_follows(b, repo)
    fails += check_local_runs(b, repo)
    notes += care_notes(b)
    notes += [f"check 2: {e}" for e in bakehouse_counts.entries(b)[1]]  # BK90: a note, never a failure
    if "reviews" in b and "runs" not in b:
        notes.append('check 2: the run folders stay in the code tree, under "reviews": the binding names "reviews" '
                     'and no "runs"; add "runs": "tree" to say so')
    if job in JOB_ROLES:
        f5, n5 = check_roles(b, job, repo, bpath)
        fails += f5
        notes += n5
        if b.get("owned") is False:
            fails += check_approval(b, job, arg, bpath.parent / "approvals.json")
    if job == "change":
        f7, n7 = reserve.preflight(repo, b, arg)
        fails += f7
        notes += n7
        fails += check_id_history(b, repo, arg)

    for n in notes:
        print(f"note {n}")
    for f in fails:
        print(f"FAIL {f}")
    print(f"preflight {job}{' ' + arg if arg else ''} on {repo}: "
          f"{'ok' if not fails else f'{len(fails)} failure(s)'} (binding {bpath})")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
