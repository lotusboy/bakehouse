#!/usr/bin/env python3
"""Agent roles — enforce the role tables on every agent dispatch.

Three entry points, all wired by the plugin's hooks:

  PreToolUse (matcher Agent)  stdin = hook JSON
      - subagent_type 'role:<job>:<role>' or 'role:<role>' is resolved by team_roles (design
        docs/PROJECT-TEAM.md, "Roles"): the repo binding's roles, then the personal agent-roles.json in
        the machine folder, then the shipped agent-roles.json. A review role nothing fills goes to general-purpose; any
        other unfilled role is denied, and the session does the work itself.
      - a dispatch of a role's provider gets the role's model and prompt_append.
      - an agent spawned BY a role's provider is held to that role's nested_model.
  SubagentStop                stdin = hook JSON
      - a role with run_record: the agent is sent back once if it wrote no record folder under the
        place of the run folders (runs_text): in records mode, runs/ in the project's records worktree; in
        tree mode, the binding's `reviews` (axis/runs/ when it names none). When the role is a job in
        runtime/record-contracts.json (the reviewer), every folder under that place, at any depth, in
        which it wrote a file the job's `marks` match (findings*.md) must also hold that job's artefacts,
        checked by records-check's own
        check_folder: a reviewer's mutation record beside each findings file (findings.md owes
        mutations.json, findings-fix1.md owes mutations-fix1.json), in the mutation-record format, every
        survivor with a disposition; each findings file not empty. A contract (a .md whose name holds
        "contract": contract.md, a round's contract-fix1.md) sits beside each findings file written or in
        a folder above it, inside the folder checked (this check is the stop's own). The folder is decided
        at dispatch (PreToolUse, for a change job and a run_record role; a plain-name reviewer only where
        the cwd has a binding, or a line names a folder under a bound repo's run folders): every line labelled
        as a record folder is read; a line record_line's reader does not read, a path that is not full
        (`/` or `~`), a full path under no bound repo's run folders (that repo found from the path, not the
        cwd), and two lines naming different folders are refused,
        naming the line and where it resolves. The decided folder is logged with the dispatch, and the
        stop checks it (a repo record with its own repo's binding), never re-reading the line from its cwd.
        The line holds one path and nothing else: backticks or straight quotes may wrap it (a space is
        allowed only inside them), trailing whitespace is fine, and any other text after the path refuses
        the line ("put notes on the next line"); nothing after a path is ever guessed away.
        With no dispatch decision, record_line reads the line from the cwd (bold, indented or a list
        item, backticks; `~`, `..`, symlinks resolved; a relative path from the cwd's repository root),
        and a line it cannot place is reported to the user, never refused: the stop runs as if the brief
        had no line. Each findings file written during the run needs its mutation record
        written during the run too. A findings-like file written during the run under a name the job's
        `rounds` do not declare (records-check's misnamed) is refused, naming the expected pair. Sent
        back once, with what is wrong.
      - the change engineer (`prediction_record` in the shipped table: change:engineer). PreToolUse
        marks a `role:change:engineer` dispatch, and a dispatch by the agent's plain name in a repo
        with a binding when its brief has a `Work order <id>:` line (without one it warns: close is
        the hard gate). A marked dispatch in a repo with a binding whose `Work order <id>:` line names
        a work order with no `door` event in the project's ops ledger is refused (gate dispatch:door),
        once the ledger holds a door event for any work order: a project that has never run the door is
        not gated (door_routes reads the ledger; one that cannot be read lets it pass with a message, and a
        line that is not JSON is skipped, the refusal naming its file). The
        marker is the prompt's own final line. At SubagentStop, only for the agent
        type change:engineer resolves to: PreToolUse logs every role: dispatch of that agent type, with or
        without a binding, and every plain-name one in a repo with a binding, with
        whether it is a change job, to logs/prediction-dispatch.jsonl in the machine folder (sha256 of the prompt
        before and after the rewrite). A stop whose transcript line 1 is a logged prompt follows the
        log, so a refactor job is never checked. Otherwise it is checked when line 1 ends with the
        marker, or holds a `Work order <id>:` line and the agent is not a built-in one (a built-in
        agent is marked only through a role: dispatch). A checked agent is sent back once unless the
        record folder its brief names (`Record folder:`, read by record_line; else the binding's folder
        for that id) holds
        a moves.prediction<R>.json that predict-gate's own checker accepts and that names at least one
        move, or declares "noMoves": true (accepted while its round has no measured file yet, and beside
        its measured pair when that pair moved 0 keys). Every
        stop of that agent type logs whether line 1 ends with the marker (PROMPT-SOURCE).
        Running mode (BK39, mode_off): when the project's running mode in force (runtime/run_mode.py, the owner's
        answered decision) turns predictions off, the marked dispatch gets no prediction rule and no marker (a note
        says why), and the stop runs no prediction check: the engineer is given one rule. A mode that cannot be
        read, or is not in force, changes nothing. BK66 (72): when the mode in force has engineer_tests touched
        (predictions on or off) and the binding lists alwaysRunTests, a marked dispatch from a repo with a binding
        whose prompt and brief file (read as the brief check reads them) do not name every listed file is refused,
        naming the missing ones (gate dispatch:always-run-tests).
  --check-new                 (SessionStart) print agents installed since the last check, once. It judges
                              the folder locator.hook_folder names ($CLAUDE_PROJECT_DIR, else the hook input's
                              cwd, else the process cwd).

Measured behaviour this relies on (2026-09-30, in a live session): PreToolUse fires for Agent calls
made inside subagents and carries agent_id/agent_type of the caller; updatedInput rewrites prompt
and model; SubagentStop {"decision":"block"} makes the agent continue, with stop_hook_active on
re-entry.

Fail-open, with two exceptions (the second is a broken role table, below). A dispatch whose decision needs a
binding that cannot be read is
refused, and the reason names the cause and what to fix (gate dispatch:binding-unreadable): binding.json
does not parse, is not a JSON object, cannot be read or is a dangling symlink, or its `reviews` field is not a
safe path (a record folder line names a folder in that repo); the project needs setup (the
locator's message; only a team dispatch is refused for it: a role: dispatch, an agent a role table lists, or a
brief with a `Work order <id>:` or record folder line); the project locator cannot be run or does not answer in time. The hook cannot tell
whether that dispatch is in its care, so it does not guess. Its event is kept in agent-roles.log with its
cause: the working folder's ledger is found through the input that cannot be read. A broken role table never
changes a dispatch silently (R0.1 S6 #3): while the personal table, or the binding's `roles` (not an object), cannot
be used, a role: dispatch is refused, the reason naming the file and the error (gate dispatch:role-table), and any
other dispatch skips that table, keeps the shipped table's rules and tells the user (systemMessage). A broken
shipped table is a bug in the plugin: every dispatch passes unchanged, and the user is told. Every other error
lets the dispatch through unchanged: a crash anywhere in the hook. A stop always fails open:
an unreadable binding there is read as none. A `Record folder:` line with any text after its path is
refused at dispatch, showing the line, and reported at a stop, never read; a refused full path under a
bound repo's run folders puts the dispatch in care. The whole run has one deadline, RUN_BUDGET_S, counted from hook
start (STARTUP_S allowed for the interpreter), well below the 60 s hooks.json gives the hook: the locator and git get what is
left of it less EVENT_S, the refusal event the rest less EXIT_S; each path's binding is read once per run. Every
change it makes is logged to logs/agent-roles.log in the machine folder (locator.machine_dir()). At an agent
dispatch it also tells the user, once per session, when this session runs an older bakehouse than the one
installed for the project (stale_note; 0.18.23): a session keeps the hooks it started with.

BK32, the brief check (brief_note): at bakehouse's own dispatch (a role: dispatch, or an agent a role table lists, never
the user's own agent of that name) from a repo with a binding, whose prompt is a brief (a `Work order <id>:` line, a
line labelled as a record folder, or a `Brief: <path>` line naming the brief's file), it adds one
warning line, naming each of: an unfilled `{...}`, `[PM: ...]` or `[work order: ...]`; a home path or user name (a line
locator.scrub would rewrite); a versioned plugin path (bakehouse_record.PINNED, BK7); and no must-not line (MUST_NOT:
"must not" or "mustNotMove" anywhere, or a rule line opening with No, Do not, Don't or Never and an action, BK36) in
the prompt or the named brief. It reads the prompt as the PM wrote it, and the
named file. It never refuses and never changes the dispatch, and a refused dispatch gets no such line.
"""
import time

STARTUP_S = 0.2  # allowed for the interpreter's start-up: the run's clock starts at hook start
START = time.monotonic() - STARTUP_S
import fnmatch
import functools
import importlib
import json
import os
import re
import subprocess
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    import locator  # noqa: E402 - the plugin's own module, beside this file
    LOCATOR_ERROR = None
    MACHINE = locator.machine_dir()
except Exception as e:  # fail open, as for team_roles below: logged, and every dispatch passes unchanged
    LOCATOR_ERROR = e
    # locator.machine_dir()'s rule, so the failure can still be logged
    MACHINE = Path(os.environ.get("BAKEHOUSE_MACHINE_DIR") or Path(
        os.environ.get("XDG_STATE_HOME") or Path(os.environ.get("HOME", str(Path.home()))) / ".local" / "state")
        / "bakehouse")
SEEN = MACHINE / "seen-agents"
LOG = MACHINE / "logs" / "agent-roles.log"
DISPATCHES = MACHINE / "logs" / "prediction-dispatch.jsonl"
# a lookup asks the repo of the path it is given (the hook input's cwd, or a path a brief names), never
# through $CLAUDE_PROJECT_DIR in its env: the session may have been launched in another folder (S16 M2). A cwd
# whose repo has no team falls back to that launch folder's repo by name (lookup_paths, S16 fix2).
NAMED_ENV = {k: v for k, v in os.environ.items() if k != "CLAUDE_PROJECT_DIR"}
MARKER = "[bakehouse:agent-roles]"
PREDICTION_MARKER = "[bakehouse:prediction-record]"
APPROVED = "[model-approved]"
DEFAULT_REVIEWS = "axis/runs/"
WORK_ORDER = re.compile(r"^Work order (\S+?):", re.M)
RECORD_FOLDER = re.compile(r"^[ \t]*(?:[-*][ \t]+)?(\*\*|__)?Record folder(?:\1)?:(?:\1)?[ \t]*(\S[^\n]*)", re.M)
# any line labelled as a record folder, in any form, so that no form is dropped at dispatch
RECORD_LABEL = re.compile(r"^[ \t>]*(?:(?:[-*+]|\d+[.)])[ \t]+)?[*_`]*(?:your[ \t]+)?record[ \t]+folder[^\w\n]{0,4}:",
                          re.MULTILINE | re.IGNORECASE)
# BK32 brief check: a brief's own file, an unfilled placeholder, a must-not line
BRIEF_FILE = re.compile(r"^[ \t>]*(?:[-*+][ \t]+)?[*_`]*brief[*_`]*:[*_`]*[ \t]*[`'\"]?([~/][^\s`'\"]*)",
                        re.MULTILINE | re.IGNORECASE)
# the templates' own placeholder names (commands/*.md, "Placeholders"), never a brace a brief quotes from code
# (fix round 2: a quoted f-string's {path} or {n} is not a hole)
PLACEHOLDER = re.compile(r"(?<![$\w])\{(?:id|n|records|root|name|date|part|register|route|reviews)\}"
                         r"|\[(?:PM|work order):[^\]\n]*\]")
FSTRING = re.compile(r"""\b[rRbB]?[fF][rR]?(["'])(?:\\.|(?!\1).)*\1""")
# a must-not line (BK36): "must not" or mustNotMove anywhere; or a line that opens (after quote marks, list marks,
# numbers and emphasis) with Do not, Don't or Never and an action the agent must not take ("Do not start agents.");
# or with No and such an action written as a rule: followed by the line's end, punctuation, or a joining word ("No
# push, merge, agents or AI calls", "No edits to code"), so a sentence whose subject it is ("No agent reviewed it.")
# is not one. After Do not, Don't or Never a rule verb counts too (change, modify, delete, remove, write, touch; fix
# round 2); after No it does not ("No changes needed."). An action ends at a letter, digit or hyphen, not at "_"
# (emphasis). shortcut: a sentence such as "No AI calls were made" still counts; upgrade if a brief relies on it
_LEAD = r"^[ \t>]*(?:(?:[-*+]|\d+[.)])[ \t]+)*[*_`]*"
_ACT = r"(?:push(?:es)?|merges?|commits?|amends?|installs?|network|edits?|sub-?agents?|agents?|AI)"
_RULE = r"(?:change|modify|delete|remove|write|touch)"
MUST_NOT = re.compile(r"must not|mustNotMove"
                      r"|" + _LEAD + r"(?:do[ \t]+not|don['\u2019]t|never)[*_`]*[ \t]+[*_`]*"
                      r"(?:(?:(?:start|spawn|dispatch|run|use|call)[ \t]+(?:any[ \t]+)?)?" + _ACT + "|" + _RULE
                      + r")(?![^\W_]|-)"
                      r"|" + _LEAD + r"no[*_`]*[ \t]+[*_`]*" + _ACT + r"(?![^\W_]|-)[*_`]*"
                      r"(?=[ \t]*(?:$|[,.;:!)/]|(?:or|and|to|on|in|into|with|from|of|calls?)\b))",
                      re.IGNORECASE | re.MULTILINE)
RUN_BUDGET_S = 30  # the whole hook run; hooks.json gives the hook 60 s (Claude Code's own default is 600 s)
EVENT_S = 2  # the end of the run kept for a refusal event
EXIT_S = 0.25  # the last of it kept for the hook to answer and exit


def log(msg):
    try:
        LOG.parent.mkdir(parents=True, exist_ok=True)
        with open(LOG, "a") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}\n")
    except OSError:
        pass


if LOCATOR_ERROR is not None:
    log(f"ERROR import locator: {LOCATOR_ERROR!r}")
try:
    import team_roles
    from team_roles import binding_applies, binding_entry, table_model  # BK76: moved there, word for word
except Exception as e:  # fail open: without the module every dispatch passes unchanged
    log(f"ERROR import team_roles: {e!r}")
    team_roles = None


def left(keep=EVENT_S):
    """Seconds left of the run's deadline, less keep."""
    return START + RUN_BUDGET_S - keep - time.monotonic()


class Unreadable(Exception):
    """A binding a dispatch decision needs cannot be read; the message names the cause."""


_BINDINGS = {}
_BINDING_FILES = {}
# records-check's words for a mutation row whose gate is in no gate list (and is no path)
NOT_A_GATE = "is neither a gate id from the binding's gate list"


def lookup_paths(path, named):
    """The paths a lookup asks, in order, until one has a team: the cwd's repo, then the session's launch
    project ($CLAUDE_PROJECT_DIR), the stricter of the two (S16 fix2); a path a brief names, its own repo only."""
    launch = None if named else os.environ.get("CLAUDE_PROJECT_DIR")
    return [str(path)] + ([launch] if launch else [])


def binding_at(path, named=False):
    """(binding, problem) for the repo at path (team_roles.read_binding; for the cwd, lookup_paths), read once
    per run, the locator given what is left of the run's deadline. named: a path a brief names, not the cwd; a
    named path in a project's records worktree reads that project's binding (the locator's --owner)."""
    k = str(path)
    if (k, named) not in _BINDINGS:
        for at in lookup_paths(k, named):
            t, found = min(team_roles.RESOLVE_TIMEOUT, left()), []
            b, why = team_roles.read_binding(at, log, timeout=t, env=NAMED_ENV, owner=named, found=found)
            if b or why:
                break
        _BINDING_FILES[k, named] = found[0] if found else None
        if why and t < team_roles.RESOLVE_TIMEOUT and ("did not answer" in why or "was not run" in why):
            why = (f"the hook's {RUN_BUDGET_S} s run deadline ran out: earlier calls in this run (a slow locator or "
                   f"git) used {time.monotonic() - START:.1f} s of it, so {why}")
        _BINDINGS[k, named] = b, why
        if why:
            log(f"UNREADABLE binding for {k}: {why}")
    return _BINDINGS[k, named]


def binding_path(path, named=False):
    """The binding file binding_at(path, named) read, or None (not read in this run, or the locator named none)."""
    return _BINDING_FILES.get((str(path), named))


def bound(path, named=False):
    """The binding a dispatch decision reads: raises Unreadable when it cannot be read."""
    b, why = binding_at(path, named)
    if why:
        raise Unreadable(why)
    return b


def record_demanded(binding, personal=False):
    """Whether the stop demands a run record of a run-record role, with this binding: the owner's own (personal)
    table's rule applies everywhere; the shipped table's only in a repository that has opted in with a binding the
    owner owns, or whose binding names a reviews folder (review 2026-10-11, H1). The dispatch refusal (BK60) and the
    stop read this one rule."""
    return bool(personal or (binding and (binding.get("owned") is True or "reviews" in binding)))


def record_place(binding, where):
    """Whether the binding's run folders resolve, as subagent_stop reads them: a good `runs` (runs_mode) and, in tree
    mode, a safe `reviews` (reviews_folder). Where they do not, the stop checks no record, so BK60's dispatch refusal
    does not fire (the owner's blind review of PR #47, F1)."""
    mode, why = runs_mode(binding)
    return why is None and (mode != "tree" or reviews_folder(binding, where)[0] is not None)


def refusal_event(gate, reason, prompt, where, keep=False):
    """One gate-refused event for a deny or a block (docs/PROJECT-TEAM.md, "Gate refusals"), in the ledger of
    the project `where` belongs to. keep: kept in agent-roles.log with the reason instead, when no ledger can be
    found without the input that failed. Fail-open like the rest of this hook: it never changes what the hook
    returns."""
    if keep:
        log(f"GATE-EVENT {gate} kept in this log, not written to a ledger: the working folder's ledger is found "
            f"through the input that cannot be read. {reason}")
        return
    try:
        import gate_event
        m = WORK_ORDER.search(prompt or "")
        purpose = "agent dispatch refused" if gate.startswith("dispatch:") else "agent stop refused"
        err = gate_event.refused(gate, purpose, reason, task=m.group(1) if m else None, path=str(where),
                                 wait=left(EXIT_S))
        if err:
            log(f"GATE-EVENT {gate} not written: {err}")
    except Exception as e:  # noqa: BLE001 - fail open
        log(f"ERROR gate event {gate}: {e!r}")


def door_routes(cwd):
    """(the work orders, lower case, with a door event in the ops ledger of cwd's project, None, the first file
    with a line that is not JSON or None), or (None, why the ledger cannot be read, None). A line that is not JSON
    is skipped and the other lines are read. Read as `bakehouse status` reads it: the
    ledger file, then each writer file on disk; the files read once, with no git (the hook's deadline;
    finding the records worktree may use git)."""
    try:
        import ops_ledger
        rec = records_of(cwd)
        if rec is None:
            return None, "the project's records worktree cannot be found", None
        legacy = rec / locator.LEDGERS["ops_ledger"]
        folder = locator.writer_folder(legacy)
        files = [legacy] + (sorted(f for f in folder.glob("*.jsonl") if locator.WRITER.fullmatch(f.stem))
                            if folder.is_dir() else [])
        seen, bad = set(), None
        for f in files:
            if not os.path.lexists(f) and f == legacy:
                continue  # no single file (yet, or ever): an empty ledger
            try:
                raw = f.read_bytes()
            except OSError as e:
                return None, f"the ops ledger {f} cannot be read ({e.strerror or e})", None
            for line in ops_ledger.lines_of(raw):
                ev = ops_ledger.parse(line)
                if ev is None:
                    bad = bad or f  # skipped: the other lines are read
                elif ev.get("kind") == "door" and isinstance(ev.get("task"), str):
                    seen.add(ev["task"].lower())
        return seen, None, bad
    except Exception as e:  # noqa: BLE001 - fail open: the gate is for a forgotten step, not a broken ledger
        log(f"ERROR door routes: {e!r}")
        return None, f"the ops ledger cannot be read ({e!r})", None


def predict_gate():
    import importlib.util
    spec = importlib.util.spec_from_file_location("predict_gate", Path(__file__).resolve().with_name("predict-gate.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def prediction_jobs():
    """The `<job>:<role>` dispatches that must leave a machine prediction. Read from the shipped
    table only: neither a binding nor the owner's table can take the rule away."""
    try:
        v = json.loads(team_roles.shipped_table().read_text()).get("prediction_record")
    except (OSError, ValueError, AttributeError):
        return set()
    return {x for x in v if isinstance(x, str)} if isinstance(v, list) else set()


def change_engineers(binding, cwd):
    """The agent(s) the prediction_record jobs resolve to in this repo."""
    lvls, have = team_roles.levels(binding), installed_at(cwd)
    return {a for spec in prediction_jobs() if (a := team_roles.resolve(spec, lvls, have)["agent"])}


def digest(text):
    import hashlib
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()


def record_dispatch(agent, before, after, change, record=None):
    """One line per dispatch of the change engineer's agent type (is it a change job?) and per dispatch
    whose record folder was decided (record). change None: not the change engineer's agent type."""
    e = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "agent": agent}
    if change is not None:
        e["change"] = change
    if record:
        e["record"] = record
    e["prompts"] = sorted({digest(before), digest(after)})
    try:
        DISPATCHES.parent.mkdir(parents=True, exist_ok=True)
        with open(DISPATCHES, "a") as f:
            f.write(json.dumps(e) + "\n")
    except OSError as e:
        log(f"ERROR prediction-dispatch log: {e!r}")


def logged(prompt):
    """The dispatch-log entries for this prompt, oldest first."""
    try:
        lines = DISPATCHES.read_text().splitlines()[-2000:]
    except OSError:
        return []
    h, out = digest(prompt), []
    for line in lines:
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if isinstance(e, dict) and h in (e.get("prompts") or []):
            out.append(e)
    return out


def dispatched(prompt):
    """True / False when the prompt is a logged dispatch of a change / other job; None when not logged."""
    job = None
    for e in logged(prompt):
        if "change" in e:
            job = e.get("change") is True
    return job


def dispatch_record(prompt):
    """The record folder decided at dispatch for this prompt, as a line (kind, root, folder, shown,
    path); None when no dispatch decided one."""
    rec = None
    for e in logged(prompt):
        r = e.get("record")
        if isinstance(r, dict) and r.get("kind") == "repo" and all(
                isinstance(r.get(k), str) for k in ("root", "folder", "line", "path")):
            rec = (r["kind"], Path(r["root"]), r["folder"], r["line"], r["path"])
    return rec


def work_order(prompt, binding):
    """The id on the brief's `Work order <id>:` line, when it has the binding's tracker id form."""
    m = WORK_ORDER.search(prompt or "")
    form = (binding.get("tracker") or {}).get("id") if isinstance(binding.get("tracker"), dict) else None
    if not m or (isinstance(form, str) and not re.fullmatch(form, m.group(1))):
        return None
    return m.group(1)


def line_value(prompt):
    """The path on the brief's `Record folder:` line, less its quotes, a final `.` and `/`; None when there
    is no line. For a line that holds more than its path (line_reading's problem), the text up to the first
    space."""
    return line_reading(prompt)[0]


def line_reading(prompt):
    """(path, problem). The line holds one path and nothing else: backticks or straight quotes may wrap it
    (a space is allowed only inside them); trailing whitespace is fine. problem is None for such a line;
    else it says what is wrong (text after the path, or a quote that is not closed), and path is the text up
    to the first space. (None, None) when there is no line."""
    m = RECORD_FOLDER.search(prompt or "")
    if not m:
        return None, None
    v = m.group(2).rstrip()
    if v[0] in "`'\"":
        j = v.find(v[0], 1)
        if j < 0:
            return v.split()[0].strip("`'\"").rstrip(".").rstrip("/"), "opens a quote it does not close"
        path, rest = v[1:j], v[j + 1:]
    else:
        parts = v.split(None, 1)
        path, rest = parts[0], parts[1] if len(parts) > 1 else ""
    if rest.strip():
        return path.rstrip(".").rstrip("/"), ("holds text after its path (a path with a space goes in backticks; "
                                              "notes go on the next line)")
    # a path never holds a quote, a backtick, `*`, a format character or whitespace other than a quoted space:
    # refused, never stripped
    bad = next((c for c in path if c in "`'\"*" or unicodedata.category(c) == "Cf" or (c.isspace() and c != " ")), None)
    if bad:
        return path.rstrip(".").rstrip("/"), (f"holds {bad!r} (U+{ord(bad):04X}) in its path, which a path never holds; "
                                              "write the path alone, in backticks if it has a space")
    return path.rstrip(".").rstrip("/"), None


def care_path(t):
    """The path a labelled line names, for the in-care test, whatever the reader makes of the line: the first
    path after the label's colon (label markup and whitespace skipped; in quotes, the text inside them, an
    unclosed quote running to the line's end), less wrapping quotes and `*`; None when it is not full."""
    m = RECORD_LABEL.match(t)
    rest = (t[m.end():] if m else t).lstrip("*_").strip()
    if not rest:
        return None
    if rest[0] in "`'\"":
        j = rest.find(rest[0], 1)
        tok = rest[1:j] if j > 0 else rest[1:].strip()
    else:
        tok = rest.split()[0]
    tok = tok.strip("`'\"*")
    return tok if tok.startswith(("/", "~")) else None


def shown(path):
    home = str(Path.home())
    s = str(path)
    return "~" + s[len(home):] if s == home or s.startswith(home + "/") else s


def place(v):
    """A full path's record folder: (kind, root, folder, v, path) for a folder under the `reviews` folder
    of the bound repo the path itself is in (not the cwd's), or, for a binding in records mode, under runs/ in
    the records worktree of the path's project (root: that worktree); None when it is not. path is the line
    expanded, unresolved."""
    path = Path(os.path.normpath(Path(v).expanduser()))
    p = path.resolve()
    b = bound(path, named=True)
    mode, bad = runs_mode(b) if b else (None, None)
    q = path
    while not q.exists() and q != q.parent:
        q = q.parent
    reviews, why = reviews_folder(b, q) if mode == "tree" else (None, bad)
    if why:
        # the binding's own field is the cause, never the brief (R0.1 B-N4)
        where = team_roles.locate("binding", path, log, timeout=min(team_roles.RESOLVE_TIMEOUT, left()),
                                  env=NAMED_ENV, owner=True)[0]
        raise Unreadable(f"the binding {where or 'of the repository ' + str(path)} has a bad field "
                         f"`{'runs' if bad else 'reviews'}` ({why}): fix that field")
    if mode == "records":
        # records mode: a folder under runs/ in the project's records worktree (the path's own project)
        rec = records_of(path, named=True)
        why = _RECORDS_WHY.get((str(path), True)) if rec is None else None
        if why and ("did not answer" in why or "was not run" in why):
            # the lookup did not happen: the hook's own input, never a path in no project (0.18.9)
            raise Unreadable(why)
        if rec and (rec / locator.RUNS).resolve() in p.parents:
            return "repo", rec, p.relative_to(rec).as_posix(), v, str(path)
        return None
    if reviews:
        top = repo_root(str(q)).resolve()
        if (top / reviews).resolve() in p.parents:
            return "repo", top, p.relative_to(top).as_posix(), v, str(path)
    return None


def dispatch_decision(prompt, cwd, in_care, records=False):
    """The record folder a brief names, decided once, at dispatch: ("record", line) / ("refuse", why) /
    None (no line, or not this hook's: no line's full path is under a bound repository's reviews folder
    and in_care is False). Every line labelled as a record folder is read; a line round 1's reader cannot read, a
    path that is not full, a full path no check reads and two lines naming different folders are
    refused, each naming the line and where it resolves from the dispatch's cwd. records: the cwd's binding is in
    records mode, so a refusal names the records runs/ folder, not a reviews folder (R0.3 D5)."""
    texts = [m.group(0) + prompt[m.end():].split("\n", 1)[0] for m in RECORD_LABEL.finditer(prompt or "")]
    if not texts:
        return None
    top = repo_root(cwd).resolve()
    # in this hook's care, decided once, for every labelled line, before it is read: through its path,
    # under a bound repository's reviews folder
    for t in texts:
        c = care_path(t)
        if in_care or c is None:
            continue
        in_care = bool(place(c))
    places, refusals = [], []
    for t in texts:
        r = RECORD_FOLDER.match(t)
        v, problem = line_reading(t) if r else (None, None)
        if v is None:
            refusals.append(f"`{t.strip()}` is not in the form the record check reads: the full path goes on the "
                            "same line as the label, `Record folder: ~/<path>/`")
        elif problem:
            refusals.append(f"`{t.strip()}` {problem}")
        elif not v.startswith(("/", "~")):
            refusals.append(f"`{t.strip()}` is not a full path: read from this working folder it would be "
                            f"{shown((top / v).resolve())}, and from another one somewhere else")
        else:
            got = place(v)
            p = Path(os.path.normpath(Path(v).expanduser())).resolve()
            if got:
                places.append(got)
            else:
                refusals.append(f"`{t.strip()}` resolves to {shown(p)}, which is not under "
                                + ("a project's records runs/ folder" if records
                                   else "a bound repository's reviews folder"))
    if not in_care:
        return None
    if not refusals and len({(k, str(root), f) for k, root, f, _, _ in places}) > 1:
        refusals.append(f"{len(texts)} `Record folder:` lines name different folders: "
                        + ", ".join(f"`{t.strip()}`" for t in texts))
    if refusals:
        return "refuse", "; ".join(refusals)
    return "record", places[0]


def record_line(prompt, cwd, binding):
    """The brief's `Record folder:` line, placed. None when there is no line, or when the line is not
    this hook's to check (no binding: the opt-in rule). Else (kind, root, folder, shown), shown being the
    path as written:
      "repo"     under the binding's `reviews`; root is the cwd's repository, folder is relative to it
      "refused"  not; root is the cwd's repository, folder is why
    A relative path is read from the cwd's repository root; `~`, `..` and symlinks are resolved. A
    "refused" line carries the path it resolved to last. Only a stop with no dispatch decision reads here."""
    v, problem = line_reading(prompt)
    if v is None:
        return None
    top = repo_root(cwd)
    p = Path(v).expanduser()
    p = (p if p.is_absolute() else top / p).resolve()
    if not binding:
        return None
    if problem:
        return "refused", top, f"which {problem}", v, p
    mode, bad = runs_mode(binding)
    if bad:
        # the binding's `runs` is the cause: no run folder can be placed (0.7.3)
        return "refused", top, f"which cannot be placed: the binding's `runs` field is bad ({bad})", v, p
    if mode == "records":
        rec = records_of(top)
        if rec and (rec / locator.RUNS).resolve() in p.parents:
            return "repo", rec, p.relative_to(rec).as_posix(), v
        return "refused", top, f"which is not under this project's {runs_text(binding, top)}", v, p
    reviews = reviews_folder(binding)[0]
    if reviews and (top.resolve() / reviews).resolve() in p.parents:
        return "repo", top, p.relative_to(top.resolve()).as_posix(), v
    return "refused", top, f"which is not under this repository's {reviews or 'reviews folder'}", v, p


def refusal(line):
    return f"your brief's `Record folder:` line names {line[3]}, {line[2]}"


def stop_line(prompt, cwd, binding):
    """(line, note) for a stop. line is the record folder decided at dispatch, never re-read from the
    stop's cwd: (kind, root, folder, shown, path), path being the line as written, expanded. Without a
    dispatch decision, round 1's reading from the cwd (path None), where a line no check can read is not
    refused but reported (note), and the stop runs as if the brief had no line."""
    rec = dispatch_record(prompt)
    if rec:
        return rec, None
    line = record_line(prompt, cwd, binding)
    if line and line[0] == "refused":
        return None, (f"bakehouse agent-roles: {refusal(line)} (it resolves to {shown(line[4])}), so the record "
                      "it names was not checked. Its folder was not decided at dispatch (a dispatch by the agent's "
                      "plain name, or one from before that check); name it as a full path, "
                      "`Record folder: ~/<path>/`.")
    return (line + (None,) if line else None), None


def with_note(out, note):
    """out, with the note added to what the user is told."""
    if not note:
        return out
    out = dict(out or {})
    out["systemMessage"] = f"{out['systemMessage']} {note}" if out.get("systemMessage") else note
    return out


def tables():
    """Role entries in lookup order: the owner's overrides, then the shipped table."""
    return [team_roles.table_roles(team_roles.personal_table()),
            team_roles.table_roles(team_roles.shipped_table())]


_USERS = {}


_INSTALLED = {}


def installed_at(cwd):
    """team_roles.installed_agents(cwd), read once per run for each cwd (BK64, 61): pre_tool_use asks it, and again
    through change_engineers; each read asks git twice. The set is only read, never changed."""
    k = str(cwd)
    if k not in _INSTALLED:
        _INSTALLED[k] = team_roles.installed_agents(cwd)
    return _INSTALLED[k]


def users_at(cwd):
    """A function giving the names of the user's and the project's own agents for cwd (team_roles.user_agents): a
    bare agent name among them is that agent, never a plugin agent of the same name (R0.1 S6 #2). Read once per
    run, and only when asked; the project's folder is found by repo_root, inside the run's deadline."""
    def users():
        k = str(cwd)
        if k not in _USERS:
            _USERS[k] = team_roles.user_agents(repo_root(k))
        return _USERS[k]
    return users


def reviews_folder(binding, where=None):
    """(folder, None) for the binding's `reviews`, or (None, reason) when it is not a safe path, by the rule
    preflight check 3 uses (locator.reviews_problem). where: a path in the binding's repository, so the reason
    says whether a full path is inside it (that repository is asked only then)."""
    v = binding.get("reviews", DEFAULT_REVIEWS)
    root = repo_root(str(where)) if where is not None and isinstance(v, str) and os.path.isabs(v) else None
    why = locator.reviews_problem(v, root)
    if why:
        return None, f"reviews {v!r} {why}"
    return v.rstrip("/") + "/", None


def runs_mode(binding):
    """(mode, None): where the binding keeps its run folders (locator.runs_mode: "records", runs/ in the records
    worktree, or "tree", its `reviews` in the code tree); (None, why) for a bad `runs` field. "local" answers
    "tree": its folders sit where tree mode's do, and the hook reads them from disk in both."""
    try:
        mode = locator.runs_mode(binding)
    except locator.BadRuns as e:
        return None, str(e)
    return ("tree" if mode == "local" else mode), None


_RECORDS = {}
_RECORDS_WHY = {}  # (path, named) -> why the last records lookup gave no answer, when it gave a reason


def records_of(path, named=False):
    """The records worktree of the project of path (a path inside a records worktree: that project's), resolved,
    or None; asked once per run, inside the run's deadline, in the paths the binding lookup asks (lookup_paths:
    for the cwd, then the launch project). In records mode the run folders are runs/ in it."""
    k = (str(path), named)
    if k not in _RECORDS:
        rec = None
        for at in lookup_paths(str(path), named):
            rec, why = team_roles.locate("records", at, log, timeout=min(team_roles.RESOLVE_TIMEOUT, left()),
                                         env=NAMED_ENV, owner=True)
            if why:
                log(f"NO records worktree for {at}: {why}")
            if rec:
                break
        _RECORDS[k] = Path(rec).resolve() if rec else None
        _RECORDS_WHY[k] = None if rec else why
    return _RECORDS[k]


def runs_text(binding, where):
    """The run folders' place as a brief names it: the binding's `reviews` (default axis/runs/), or, in records
    mode, the full path of runs/ in the records worktree of the project of where."""
    if binding and runs_mode(binding)[0] == "records":
        rec = records_of(where)
        return f"{shown(rec)}/{locator.RUNS}" if rec else locator.RUNS
    return reviews_folder(binding or {})[0] or DEFAULT_REVIEWS


def dispatch_runs_text(binding, cwd):
    """runs_text, for the text a dispatch writes into the agent's prompt: a bad `runs` or `reviews` field refuses
    the dispatch, naming the field and the binding file, as place() does (R0.3 B7), where runs_text would put
    axis/runs/ in its place without a word."""
    mode, bad = runs_mode(binding) if binding else (None, None)
    why = bad or (reviews_folder(binding, cwd)[1] if binding and mode == "tree" else None)
    if why:
        raise Unreadable(f"the binding {binding_file(cwd) or 'of the repository ' + str(cwd)} has a bad field "
                         f"`{'runs' if bad else 'reviews'}` ({why}): fix that field")
    return runs_text(binding, cwd)


def code_root(cwd, rec, bfile):
    """The code checkout a records-mode record's code paths are read in: the cwd's repository when it is a
    checkout of the project whose records worktree is rec, else the repository that holds bfile, the binding
    file this run read for the record (0.18.3: no second locator call, whose failure fell back to the cwd's
    repository without a word). With no bfile, the cwd's repository, logged."""
    top = repo_root(cwd)
    if top.resolve() != rec and records_of(top) == rec:
        return top
    if bfile and Path(bfile).parent.name == ".team":
        return Path(bfile).parent.parent  # <repo>/.team/binding.json, as the locator printed it: no git call
    # a sidecar team's binding is outside the repository (fix1 F1): ask the locator once, and say when it cannot answer
    root, why = team_roles.locate("root", str(rec), log, timeout=min(team_roles.RESOLVE_TIMEOUT, left()), env=NAMED_ENV,
                                  owner=True)
    if root:
        return Path(root)
    log(f"CODE-ROOT for {rec}: the locator gave no project root ({why or 'no answer'}), so its code paths are read "
        f"in {top}")
    return top


def is_above(model, ceiling):
    """True when model (None = inherit, which may be opus) is above the ceiling. The ladder is role_levels.MODELS,
    written there once (BK76)."""
    import role_levels
    order = {k: i for i, k in enumerate(role_levels.MODELS)}
    m = next((k for k in order if model and k in model), None)
    c = next((k for k in order if k in ceiling), None)
    if c is None:
        return False
    return m is None or order[m] > order[c]


# BK76 (the first review's F3): the level step's modules, in the order they load (BK87: team_levels first, which
# imports role_levels only inside its functions; pm_base imports role_levels), each with what a dispatch goes without
# when it cannot be loaded, and what it passed with (the re-check's G2: a ceiling written as a fixed name is still
# applied without pm_base, so that dispatch's model may not be the one given)
LEVEL_MODULES = {
    "team_levels": "no held level of this project was read for this dispatch: it went as with no level held.",
    "role_levels": "no model and no effort was worked out for this dispatch, and no nested ceiling was applied. The "
                   "dispatch passed with the model and effort it was given.",
    "pm_base": "no model and no effort was worked out for this dispatch; a nested ceiling written as a fixed model "
               "name is still applied, and one written as a `pm` form is not. The dispatch passed with the effort it "
               "was given, and with the model it was given unless such a ceiling lowered it."}


def level_module(name, seen):
    """BK76 (the first review's F3): the plugin's own module `name` (a key of LEVEL_MODULES), imported where the level
    step uses it, so that a failed import fails open: None, one ERROR line in the log, and the module named in
    seen["unloaded"] for the dispatch's message (unloaded_message). The hook's output is never lost for it."""
    try:
        return importlib.import_module(name)
    except Exception as e:  # fail open
        if name not in seen.setdefault("unloaded", []):
            seen["unloaded"].append(name)
            log(f"ERROR role levels: {e!r} (import {name})")
        return None


def unloaded_message(name):
    """BK76 (the first review's F3): what the user is told when the level step's module `name` could not be loaded:
    which one, what this dispatch went without and what it passed with (LEVEL_MODULES)."""
    return (f"bakehouse agent-roles: the plugin's own module runtime/{name}.py could not be loaded, so "
            f"{LEVEL_MODULES[name]} The reason is in the hook's log (logs/agent-roles.log in the machine folder); "
            "update or reinstall the plugin.")


def held_levels(cwd, key, seen):
    """BK87: the levels this computer holds for the team of the project at cwd (team_levels.read), read once a
    dispatch: (the entries of key's setting, for the head of its chain; a message, or None). The state goes into
    seen["held"], where role_levels_for takes the base in force from it. With no held file on the computer no project
    is looked for. A file that does not read, and a records folder that is not found, hold nothing, and the message
    says why; a folder with no team holds nothing and gets none. Fail open."""
    team_levels = level_module("team_levels", seen)
    try:
        if team_levels and team_levels.any_held():
            records = records_of(cwd)
            if records:
                seen["held"], why = team_levels.read(records)
                said = why and (f"bakehouse agent-roles: {why}, so nothing is held for this dispatch "
                                f"({team_levels.way_out(records, new='the file')}).")
                return team_levels.entries(seen["held"], key), said
            why = _RECORDS_WHY.get((str(cwd), False))
            if why:
                return [], ("bakehouse agent-roles: a level is held on this computer and this project's records folder "
                            f"was not found ({why}), so no held level was read for this dispatch.")
    except Exception as e:  # fail open
        log(f"ERROR role levels: {e!r}")
    return [], None


def role_levels_for(d, chain, seen):
    """BK76: the one place a dispatch's model and effort are worked out; the model step and the nested cap both call
    it. chain: the entries they are read from, in the order of winners, as (where, key, entry). Each of `model` and
    `effort` is read on its own: the first entry whose value for it is a value (a ladder word or a `pm` form) gives
    it, resolved by role_levels.resolve against the base of the session that dispatches. The base is pm_base.read(d)'s,
    read once a dispatch and kept in seen: the hook reads no Claude Code field for it itself. A text that is no value
    is passed over for its field and listed. Gives {"model", "effort": the word or None; "from": {field: (where, key,
    value)}; "ignored": [(where, key, field, value)]; "base": pm_base's}. Entries that give neither field resolve
    nothing: the base is then not read ("base": None), and the dispatch is as it was before BK76. BK87: a held base
    (seen["held"], held_levels) is the base in force in place of pm_base's. The two modules are
    imported here (level_module, role_levels first: pm_base imports it), so a failed import fails open: None, the
    dispatch keeps the model and effort it was given, and seen["unloaded"] names the module for the message."""
    out = {"model": None, "effort": None, "from": {}, "ignored": [], "base": None}
    if not any(isinstance(e.get(f), str) and e[f] for _, _, e in chain for f in ("model", "effort")):
        return out
    role_levels = level_module("role_levels", seen)
    pm_base = role_levels and level_module("pm_base", seen)
    if not pm_base:
        return None
    try:
        if "base" not in seen:
            own = pm_base.read(d)  # BK87: runs with a base held too: pm-base.json keeps the session's own level
            held = seen.get("held")
            seen["base"] = level_module("team_levels", seen).base_in_force(held, own) if held else own
        base = seen["base"]
        # the walk is role_levels.read_chain, which the view (bakehouse_roles.py) reads a chain through too
        return {**role_levels.read_chain((base["model"], base["effort"]), chain), "base": base}
    except Exception as e:  # fail open
        log(f"ERROR role levels: {e!r}")
        return None


def base_message(base):
    """BK76: what the user is told of a dispatch's base (role_levels_for's seen["base"]), or None. Only for a lowered
    one (its model below opus or its effort below high: role_levels.lowered), naming the session or the held level
    (BK87), and for a value no source gave, naming which."""
    import role_levels
    said = []
    unread = [k for k in ("model", "effort") if base[f"{k}Source"] == "default"]
    if unread:
        said.append(f"no source gave the {' and the '.join(unread)} of the session that dispatches, so the default "
                    f"was used for {'them' if len(unread) > 1 else 'it'}")
    low = role_levels.lowered((base["model"], base["effort"]))
    if low:
        below = (f"its {' and its '.join(low)} {'are' if len(low) > 1 else 'is'} below "
                 f"{' at '.join(role_levels.FULL)}")
        if base["modelSource"] == "held":  # BK87: team_levels.HELD
            said.append(f"the level held for this project's team is lowered: {below}, and every role worked out from "
                        "it is lowered with it (`bakehouse roles normal --as <model> <effort>` raises it, and clears "
                        "the settings of single roles)")
        else:
            said.append(f"the session that dispatches is lowered: {below}, and every role that follows the session is "
                        "lowered with it (raise the session's model or effort to raise the team)")
    if not said:
        return None
    return (f"bakehouse agent-roles: {'; '.join(said)}. This dispatch was worked out from a base of {base['model']} "
            f"at {base['effort']}.")


def ignored_message(ignored, cwd):
    """BK76: what the user is told of the values a dispatch ignored (role_levels_for's "ignored"): each one's file,
    key and value, as preflight check 5 and the view name it (team_roles.not_a_value)."""
    bfile = None
    if any(where == "binding roles" for where, *_ in ignored):
        bfile = binding_file(cwd) or f"of the repository {cwd}"
    return ("bakehouse agent-roles: "
            + "; ".join(team_roles.not_a_value(team_roles.table_file(where, bfile), key, field, v)
                        for where, key, field, v in ignored)
            + ". No dispatch is refused for it: for that key this dispatch read the next role table where one is "
              "read, and else left it as dispatched. Write a ladder word or a `pm` form there.")


def binding_file(cwd):
    """The binding file of the project at cwd, found as binding_at finds it (lookup_paths), for a message; None
    when the locator names none."""
    for at in lookup_paths(str(cwd), False):
        where = team_roles.locate("binding", at, log, timeout=min(team_roles.RESOLVE_TIMEOUT, left()), env=NAMED_ENV)[0]
        if where:
            return where
    return None


def read_already(cwd):
    """The cwd's binding when this run has read it already, else None: a dispatch whose decision never needed its
    binding never reads its `roles`."""
    return _BINDINGS.get((str(cwd), False), (None, None))[0]


def broken_tables(cwd, binding):
    """Why each role table a dispatch from cwd reads cannot be used (R0.1 S6 #3, #4): the personal table, and the
    `roles` of binding (the cwd's, when it was read)."""
    out = [w for w in [team_roles.table_problem(team_roles.personal_table())] if w]
    why = team_roles.binding_roles_problem(binding)
    if why:
        out.append(f"the binding {binding_file(cwd) or 'of the repository ' + str(cwd)} {why}")
    return out


def pre_tool_use(d):
    # The shipped table is the plugin's own: one that cannot be used is a bug in the plugin. The dispatch passes
    # unchanged, never read as naming no such role (R0.1 B-N2), and the user is told (R0.1 S6 #3).
    shipped = team_roles.table_problem(team_roles.shipped_table())
    if shipped:
        msg = (f"bakehouse agent-roles: {shipped}. That table is the plugin's own, so this is a bug in bakehouse: "
               "this dispatch passes unchanged, with no role rule applied. Reinstall or update the plugin.")
        log(f"ERROR {msg}")
        return {"systemMessage": msg}
    ti = dict(d.get("tool_input") or {})
    tabs = tables()
    st = ti.get("subagent_type") or "general-purpose"
    cwd = d.get("cwd") or os.getcwd()
    users = users_at(cwd)
    notes = []
    seen = {}  # BK76: the base of this dispatch, read once (role_levels_for)
    chain = []  # BK76: the entries this dispatch's model and effort are read from, in the order of winners
    role_entry = None
    own = None  # BK56: the binding's own entry for this dispatch, which sets its model and prompt_append
    binding = None

    mark = False
    warn = None
    engineer = False
    before = ti.get("prompt")
    by_role = st.startswith("role:")
    # an agent's name from before R0.1 in bakehouse's own namespaces (role:, bakehouse:) is refused with its new
    # name (R0.3 B1); a bare old name, or another plugin's, may be someone's own agent: it is left as it was
    renamed = team_roles.renamed_hint(st)
    if by_role or renamed:
        spec = st[5:] if by_role else st.split(":")[-1]
        binding = bound(cwd)
        broken = broken_tables(cwd, binding)
        if broken:
            # a role: dispatch passed unchanged reaches no agent; resolved without the broken table, it may be
            # another agent than the owner meant: it is refused, naming the file (R0.1 S6 #3)
            reason = (f"bakehouse agent-roles: role '{spec}' cannot be resolved, because a role table it reads cannot "
                      f"be used: {'; '.join(broken)}. Fix that file and dispatch again; nothing in the brief is the "
                      "cause.")
            log(f"DENY {reason}")
            refusal_event("dispatch:role-table", reason, before, cwd)
            return {"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                           "permissionDecision": "deny",
                                           "permissionDecisionReason": reason}}
        lvls = team_roles.levels(binding)
        res = team_roles.resolve(spec, lvls, installed_at(cwd))
        for where, key, provs in res["skipped"]:
            log(f"SKIP role:{spec}: {where} key '{key}' names {provs}, not installed")
        if not res["agent"]:
            what = "no installed agent fills it" if team_roles.known_role(spec, lvls) else "no level names it"
            who = f"role '{spec}'" if by_role else f"agent '{st}'"
            then = f"{renamed}." if renamed else "Do the work in this session instead, behind the same gates."
            reason = f"bakehouse agent-roles: {who} is unresolved ({what}). {then}"
            log(f"DENY {reason}")
            refusal_event("dispatch:role-unresolved", reason, before, cwd)
            return {"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                           "permissionDecision": "deny",
                                           "permissionDecisionReason": reason}}
        ti["subagent_type"] = st = res["agent"]
        src = "fallback, no level matched" if res["fallback"] else f"{res['where']} key '{res['key']}'"
        notes.append(f"role:{spec} -> {st} ({src})")
        own = binding_entry(spec, res, binding)
        # the fallback's entry is the personal and shipped tables' (resolve over them, in its order); the binding's
        # own entry is applied field by field by the overlay below, as on every dispatch (d20261218-df5728)
        role_entry = team_roles.resolve(spec, lvls[1:], ())["entry"]
        mark = spec in prediction_jobs()
        engineer = st in change_engineers(binding, cwd)
    elif st not in team_roles.BUILT_IN and prediction_jobs():
        b = bound(cwd)
        if b and any(team_roles.is_agent(st, a, users) for a in change_engineers(b, cwd)):
            engineer = True
            if work_order(ti.get("prompt"), b):
                mark, binding = True, b
            else:
                warn = (f"bakehouse agent-roles: {st} was dispatched by its plain name with no `Work order <id>:` "
                        "line, so the prediction stop check cannot tell whether this is a change job. A change "
                        "engineer is dispatched as role:change:engineer; `predict-gate.sh close` is the hard gate.")
                log(f"WARN {warn}")

    # The record folder of an agent the stop checks is decided here, once, from the cwd the PM dispatched
    # from, and logged for its stop; a line that cannot be decided is refused before any work runs.
    decided = None
    parts = dispatch_parts(d, st)
    run_record = parts.run_record
    if mark or run_record:
        bcwd = binding if binding is not None else bound(cwd)
        records = bool(bcwd) and runs_mode(bcwd)[0] == "records"
        dec = dispatch_decision(before, cwd, mark or by_role or bool(bcwd), records)
        if dec is None and run_record and bcwd and record_demanded(bcwd, parts.personal) and record_place(bcwd, cwd):
            # BK60: a run-record role (a reviewer) dispatched in a bound repository whose stop demands its record,
            # in a place the stop can read, with no record folder line (dispatch_decision is None only then), is
            # refused, so its stop never falls back to the session's checkout. BK64 (62): the stop's own rule, with
            # its personal flag; only in a bound repository (bcwd), as place() places no line where there is none
            dec = "refuse", "the brief has no line labelled as a record folder"
        if dec and dec[0] == "refuse":
            under = (f"the records runs/ folder, {runs_text(bcwd, cwd)}" if records
                     else "a bound repository's reviews folder")
            reason = (f"bakehouse agent-roles: the stop check reads this agent's record folder from its brief's "
                      f"`Record folder:` line, decided now, at dispatch: {dec[1]}. Write one line, the full path "
                      f"of a folder under {under} (`Record folder: ~/<path>/`), and dispatch again.")
            log(f"DENY {reason}")
            refusal_event("dispatch:record-folder", reason, before, cwd)
            return {"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                           "permissionDecision": "deny",
                                           "permissionDecisionReason": reason}}
        decided = dec[1] if dec else None

    # A change job's engineer with a `Work order <id>:` line needs the door's route recorded first (change.md step
    # 4.3): refused without a door event for that id. A later engineer on it (a fix round) finds the event there.
    # Only in a project that uses the door: a ledger with no door event at all is a project that has never run it.
    wo = work_order(before, binding) if mark and binding else None  # no team here: no ledger, no gate
    if wo:
        doors, why, bad = door_routes(cwd)
        if doors and wo.lower() not in doors:
            reason = (f"bakehouse agent-roles: work order {wo} has no door route recorded (change.md step 4.3). "
                      f"Run bakehouse door --task {wo}; it records the route. Then dispatch again.")
            if bad:  # the skipped line may have been its door event: the reason names the file
                reason += f" (The ops ledger {bad} has a line that is not a JSON object; its other lines were read.)"
            log(f"DENY {reason}")
            refusal_event("dispatch:door", reason, before, cwd)
            return {"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                           "permissionDecision": "deny",
                                           "permissionDecisionReason": reason}}
        if why:  # the ledger cannot be read (no records worktree, or a file that cannot be read)
            msg = (f"bakehouse agent-roles: the door check for work order {wo} was not made: {why}. This dispatch "
                   "passes; `bakehouse status` reports the ledger.")
            log(f"WARN {msg}")
            warn = f"{warn} {msg}" if warn else msg

    # close finds a work order's record folder only by the binding's reviewName (predict-gate.py record_name); a
    # change engineer's `Record folder:` that close would never find is refused here, before any work (0.18.11)
    if wo and decided:
        gate = predict_gate()
        try:
            in_records = runs_mode(binding)[0] == "records"
            reviews, pattern, exact = gate.record_name(binding, wo, locator.RUNS if in_records else None)
        except gate.BadInput:
            reviews = None  # a bad binding field: the stop and close checks report it
        under = Path(reviews or ".").as_posix().rstrip("/")
        rel = Path(decided[2])
        if reviews and (rel.parent.as_posix() != under or not exact.fullmatch(rel.name)):
            reason = (f"bakehouse agent-roles: work order {wo}'s `Record folder:` line names {decided[3]}, but close "
                      f"finds work order {wo}'s record only as {under}/{pattern} (the binding's reviewName, with "
                      "{n} as 1), so close would never see this folder. Name the folder to match it (a second "
                      "piece of work under one id needs its own work order id), then dispatch again.")
            log(f"DENY {reason}")
            refusal_event("dispatch:record-name", reason, before, cwd)
            return {"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                           "permissionDecision": "deny",
                                           "permissionDecisionReason": reason}}

    # Without a `role:` dispatch, the SHIPPED table touches a plain agent name only in a repository
    # that has opted in with a binding: anywhere else a same-named agent may be the user's own
    # (review 2026-10-11, H2). The owner's own table (the personal one) is their explicit choice and
    # applies everywhere.
    if binding is None and (team_roles.role_of(st, tabs, users)[1]
                            or team_roles.role_of(d.get("agent_type"), tabs, users)[1]):
        binding = bound(cwd)
        if not binding:
            tabs = tabs[:1]
    rname, r = team_roles.role_of(st, tabs, users)
    # a brief naming a findings file no review round declares: the stop hook refuses that file only after the
    # review; refused here instead, naming the declared pair (0.18.8)
    wrong = misnamed_findings(rname, lambda: binding if binding is not None else bound(cwd), before)
    if wrong:
        reason = (f"bakehouse agent-roles: this {rname} brief names "
                  + "; ".join(f"{n}, which no review round declares: write {exp} and its rows as {mut}"
                              for n, exp, mut in wrong)
                  + " (record-contracts.json, rounds). Correct the brief and dispatch again.")
        log(f"DENY {reason}")
        refusal_event("dispatch:findings-name", reason, before, cwd)
        return {"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                       "permissionDecision": "deny",
                                       "permissionDecisionReason": reason}}
    # BK52: a dispatch the brief check reads (d's own subagent_type, before the role: rewrite above) whose prompt has
    # no stop line the stop-line hook reads would run with no limit, unseen: refused, an unreadable line too
    sl = stop_line_module() if parts.brief_marked else None
    if sl and sl.stop_line(before) is None:
        said = "has a Stop line the stop-line hook cannot read as tokens" if sl.STOP_LABEL.search(before) else (
            "has no Stop line")
        reason = (f"bakehouse agent-roles: this team dispatch's prompt {said}, so the agent would run with no limit. "
                  "Write it in the dispatch prompt on a line of its own, as `Stop line: 90,000` or `Stop line: 90k` "
                  "(a line only in a brief file is not read), and dispatch again.")
        log(f"DENY {reason}")
        refusal_event("dispatch:stop-line", reason, before, cwd)
        return {"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                       "permissionDecision": "deny",
                                       "permissionDecisionReason": reason}}
    # BK66 (72): a change engineer's dispatch from a bound repository, under a running mode whose engineer_tests is
    # touched, whose prompt and brief file miss a file the binding's alwaysRunTests lists, is refused, naming them
    shown_mode, missing, unread = always_run_missing(binding, cwd, before) if mark and binding else (None, [], None)
    if missing:
        reason = (f"bakehouse agent-roles: the running mode {shown_mode} has engineer_tests touched, and this change "
                  f"engineer's dispatch does not name {', '.join(missing)}, which the binding's alwaysRunTests lists: "
                  "the engineer runs each listed file beside the tests it touches. Name every listed file on one line "
                  "of the prompt or its brief file that starts `Always run` (change.md's engineer brief, its always-run "
                  "line), each path written as the binding writes it, and dispatch again.")
        if unread:  # BK66 review F2
            reason += (f" The brief file {unread} could not be read (no such file, not a regular file, or not "
                       "readable), so only the prompt was checked: check the path on its Brief: line.")
        elif isinstance(before, str) and not BRIEF_FILE.search(before):  # BK82: no Brief: line, so say how a brief file is named
            reason += (" No line of the prompt starts `Brief:` with a full path, so the prompt alone was checked: a "
                       "brief file is read from such a line (`Brief: <path>`, the path starting `~` or `/`), and a "
                       "path inside a sentence is not read.")
        log(f"DENY {reason}")
        refusal_event("dispatch:always-run-tests", reason, before, cwd)
        return {"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                       "permissionDecision": "deny",
                                       "permissionDecisionReason": reason}}
    if not r and role_entry is not None:  # an empty entry {} is an entry too (BK57 review F1)
        # an agent no table lists takes only the dispatched role's model: the first text one in the tables (BK57)
        r = {"model": table_model(spec, lvls[1:])}
        chain = team_roles.table_entries(spec, lvls[1:])  # BK76: each field from those entries, in that order
    elif r:
        chain = [("personal agent-roles.json" if any(e is r for e in tabs[0].values())
                  else f"runtime/{team_roles.shipped_table().name}", rname, r)]
    if not (by_role or renamed) and binding and rname:
        # a plain dispatch of an agent the personal or shipped table lists: only the binding's entry under that same
        # role key (rname), and only under the ruling; a listed parent or the prediction branch is never enough
        roles = binding.get("roles")
        e = roles.get(rname) if isinstance(roles, dict) else None
        if binding_applies(e, any(team_roles.is_agent(st, p, users) for p in team_roles.providers(e))):
            own = e
    # BK56: the binding's own entry sets the model and prompt_append, each field before the personal and shipped
    # tables' when it is non-empty text (binding_entry says when an entry is the dispatch's own)
    over = {k: own[k] for k in ("model", "prompt_append") if isinstance((own or {}).get(k), str) and own[k]}
    if over:
        r = {**(r or {}), **over}
    if own:
        chain = [("binding roles", spec if by_role or renamed else rname, own), *chain]
    # BK87: a role's held setting goes at the head, before the chain is tested for being empty, so that a role whose
    # entries give no value takes it too; a held base is left in seen for role_levels_for and the nested cap
    setting, unheld = held_levels(cwd, spec if by_role or renamed else rname, seen)
    chain = [*setting, *chain]
    # BK76: model and effort are set to the resolved words, and a typed one is overwritten and logged. [model-approved]
    # keeps both as typed: the dispatch's own model and effort are not worked out from the base, so the base is not
    # read for them (a nested dispatch's cap is resolved against the base with the marker too, further down)
    approved = APPROVED in (ti.get("description") or "")
    lv = role_levels_for(d, chain, seen) if chain and not approved else None
    if approved and chain:
        log(f"LEVELS {st}: role {rname or st}, model {ti.get('model')}, effort {ti.get('effort')}, kept as typed "
            f"({APPROVED}): the base was not read for the dispatch's own model and effort")
    if lv and lv["base"]:
        for field in ("model", "effort"):
            want = lv[field]
            if want and ti.get(field) != want:
                notes.append(f"{field} {ti.get(field)} -> {want}")
                ti[field] = want
        base = lv["base"]
        log(f"LEVELS {st}: role {rname or st}, model {ti.get('model')}, effort {ti.get('effort')}; "
            + "; ".join(f"{f} from {lv['from'][f][0]} key '{lv['from'][f][1]}' ({lv['from'][f][2]})" if f in lv["from"]
                        else f"{f} from no entry" for f in ("model", "effort"))
            + f"; base {base['model']} ({base['modelSource']}) at {base['effort']} ({base['effortSource']})")
        if lv["ignored"]:  # a value that is no value: named, never refused (step 5)
            said = ignored_message(lv["ignored"], cwd)
            log(f"WARN {said}")
            warn = f"{warn} {said}" if warn else said
    if r:
        extra = r.get("prompt_append")
        if isinstance(extra, str) and extra and MARKER not in (ti.get("prompt") or ""):
            if "{reviews}" in extra:
                if binding is None:
                    binding = bound(cwd)
                extra = extra.replace("{reviews}", dispatch_runs_text(binding, cwd))
            ti["prompt"] = (ti.get("prompt") or "") + f"\n\n{MARKER}\n{extra}"
            notes.append("prompt_append added")

    off = mode_off(cwd) if mark else None  # the running mode turns predictions off: no prediction rule (BK39)
    if off:
        notes.append(f"prediction-record rule not added: predictions off by the running mode {off}")
    if mark and not off and PREDICTION_MARKER not in (ti.get("prompt") or ""):
        reviews = dispatch_runs_text(binding, cwd)
        where = f"your record folder {decided[3]}/" if decided else f"the record folder your brief names under {reviews}"
        # the marker is the prompt's own final line: the stop check reads it there and nowhere else
        ti["prompt"] = (ti.get("prompt") or "") + (
            f"\n\nBefore you stop, {where} must hold the prediction as moves.prediction.json (a fix round: "
            "moves.prediction.<round>.json, for example moves.prediction.fix1.json), in the format "
            "`predict-gate.sh check` reads, naming at least one move (a round that moves nothing declares "
            "\"noMoves\": true, and is accepted before its round is measured, and beside its measured pair "
            "when that pair moved 0 keys). "
            "A prose prediction may sit beside it. "
            f"Seal it at the commit that adds it: `predict-gate.sh seal {wo or '<work order>'} <round> <file>`, "
            "<round> being `first` or the round label. "
            f"The stop hook sends you back once if it is missing, empty or does not parse.\n{PREDICTION_MARKER}")
        notes.append(f"prediction-record rule added ({decided[3] if decided else 'no Record folder line'})")

    if engineer or decided:
        record_dispatch(st, before, ti.get("prompt"), mark if engineer else None,
                        decided and dict(zip(("kind", "root", "folder", "line", "path"), map(str, decided))))

    parent = d.get("agent_type")
    if parent:
        pname, pr = team_roles.role_of(parent, tabs, users)
        cap = (pr or {}).get("nested_model")
        if isinstance(cap, str) and cap:
            # BK76: a `pm` form is resolved against the same base before is_above reads it; a cap the formula does
            # not read is read as before
            lv = role_levels_for(d, [("nested_model", pname, {"model": cap})], seen)
            cap = (lv and lv["model"]) or cap
        # the first review's F3: is_above reads role_levels' ladder; without that module no ceiling can be judged
        if isinstance(cap, str) and cap and level_module("role_levels", seen) and is_above(ti.get("model"), cap):
            notes.append(f"nested spawn by {parent}: model {ti.get('model')} -> {cap}")
            ti["model"] = cap

    if unheld:  # BK87: a held file that does not read, or a project that could not be found for it
        log(f"WARN {unheld}")
        warn = f"{warn} {unheld}" if warn else unheld
    said = base_message(seen["base"]) if "base" in seen else None  # BK76: a lowered or an unread base
    if said:
        log(f"WARN {said}")
        warn = f"{warn} {said}" if warn else said
    if seen.get("unloaded"):  # the first review's F3: the level step went without one of its modules, and says so
        said = unloaded_message(seen["unloaded"][0])
        log(f"WARN {said}")
        warn = f"{warn} {said}" if warn else said

    if not by_role:
        # a broken table was skipped, and the rest applied: the user is told, naming the file (R0.1 S6 #3)
        skipped = broken_tables(cwd, read_already(cwd))
        if skipped:
            msg = (f"bakehouse agent-roles: {'; '.join(skipped)}. This dispatch skipped that table and used the "
                   "other role tables, so the shipped table's rules still apply; fix that file.")
            log(f"WARN {msg}")
            warn = f"{warn} {msg}" if warn else msg

    if not notes:
        return {"systemMessage": warn} if warn else None
    log(f"REWRITE {st} ({ti.get('description', '')}): " + "; ".join(notes))
    out = {"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                  "permissionDecision": "allow",
                                  "updatedInput": ti}}
    if warn:
        out["systemMessage"] = warn
    return out


class Dispatch:
    """BK64 (60): the one test of a team dispatch, its parts named; each place reads the parts it needs, and a part is
    worked out only when a place reads it. d is the hook's input as sent; agent, the agent type pre_tool_use rewrote a
    role: dispatch to (else d's own). The places and their parts:
      - the setup-problem pass (on_pre_tool_use): team
      - the record-folder refusal (pre_tool_use): run_record, personal
      - the Stop line refusal (pre_tool_use, BK52) and the brief note (brief_note, BK32): brief_marked
      - the Stop line note (stop_room_note, BK53): bound_team
    Constraints, kept from the three tests this replaces (team_dispatch, bound_team_dispatch, brief_dispatch):
      1. team reads no binding: the setup-problem pass runs exactly when the binding cannot be read.
      2. listed, bound_team and brief_marked read d's own subagent_type (before the role: rewrite); run_record and
         personal read the rewritten agent type, as subagent_stop reads the stop's agent_type.
      3. bound (the binding) is read only after the listed test passes, and only for an Agent dispatch whose prompt is
         text: it raises Unreadable, and a dispatch that is not the team's never reads it.
      4. A bare name is the user's own agent when the user has one of that name (R0.1 S6 #2): listed and team ask
         users_at, which runs git only when a bare name matches a plugin agent's.
      5. personal reads the personal table only (tables()[:1]), as subagent_stop does."""

    def __init__(self, d, agent=None):
        ti = d.get("tool_input") or {}
        self.d = d
        self.original = ti.get("subagent_type") or "general-purpose"
        self.agent = agent or self.original
        self.prompt = ti.get("prompt")
        self.cwd = d.get("cwd") or os.getcwd()
        self.by_role = self.original.startswith("role:")

    @functools.cached_property
    def tabs(self):
        return tables()

    @functools.cached_property
    def users(self):
        return users_at(self.cwd)

    @functools.cached_property
    def listed(self):
        """A role: dispatch, or an agent a role table lists (never the user's own agent of that name)."""
        return self.by_role or bool(team_roles.role_of(self.original, self.tabs, self.users)[0])

    @functools.cached_property
    def team(self):
        """True when the dispatch is the team's: a role: dispatch, an agent a role table lists (dispatched, or
        dispatching), or a brief with a `Work order <id>:` line or a line labelled as a record folder."""
        prompt = self.prompt or ""
        return (self.listed or bool(team_roles.role_of(self.d.get("agent_type"), self.tabs, self.users)[0])
                or bool(WORK_ORDER.search(prompt) or RECORD_LABEL.search(prompt)))

    @property
    def bound(self):
        """The binding of the dispatch's cwd (bound: raises Unreadable when it cannot be read)."""
        return bound(self.cwd)

    @property
    def bound_team(self):
        """The prompt when d is a PreToolUse Agent dispatch of bakehouse's team (listed) from a repo with a binding,
        else None: brief_marked's test without its brief-marker part (BK53, stop_room_note)."""
        if self.d.get("hook_event_name") != "PreToolUse" or self.d.get("tool_name") != "Agent":
            return None
        if not isinstance(self.prompt, str):
            return None
        if not self.listed or not self.bound:
            return None
        return self.prompt

    @property
    def brief_marked(self):
        """(the prompt, its `Brief:` match or None) when the brief check reads this dispatch, else None: BK32's test,
        shared with BK52's stop-line deny in pre_tool_use: a team dispatch (bound_team) whose prompt names a brief
        file, a `Work order <id>:` line or a Record folder line."""
        if not isinstance(self.prompt, str):
            return None
        named = BRIEF_FILE.search(self.prompt)
        if not (named or WORK_ORDER.search(self.prompt) or RECORD_LABEL.search(self.prompt)):
            return None
        return (self.prompt, named) if self.bound_team is not None else None

    @functools.cached_property
    def run_record(self):
        """The run_record of the rewritten agent's entry in the role tables (personal, then shipped), or None."""
        return (team_roles.role_of(self.agent, self.tabs, self.users)[1] or {}).get("run_record")

    @functools.cached_property
    def personal(self):
        """Whether the personal table lists the rewritten agent (the stop's `personal`, subagent_stop)."""
        return bool(team_roles.role_of(self.agent, self.tabs[:1], self.users)[1])


def dispatch_parts(d, agent=None):
    """BK64 (60): the one test of a team dispatch (Dispatch), which every place that asks reads."""
    return Dispatch(d, agent)


def on_pre_tool_use(d):
    """pre_tool_use, refused when a binding its decision needs cannot be read: the reason names the cause
    and what to fix, never the brief. A project that needs setup refuses only a team dispatch; any other
    dispatch passes unchanged (R0.1 S15-2: a clone with a binding and no records pointer)."""
    try:
        return pre_tool_use(d)
    except Unreadable as e:
        if isinstance(e.args[0], team_roles.SetupProblem) and not dispatch_parts(d).team:
            log(f"PASS a dispatch that is not the team's, unchanged: {e}")
            return None
        reason = (f"bakehouse agent-roles: this dispatch cannot be decided, because the hook cannot read its own "
                  f"input: {e}. Nothing in the brief is the cause; fix that and dispatch again.")
        log(f"DENY {reason}")
        prompt = (d.get("tool_input") or {}).get("prompt") or ""
        # the event is kept in the log, never sent through the working folder's ledger, which is found through
        # the input that failed
        refusal_event("dispatch:binding-unreadable", reason, prompt, d.get("cwd") or os.getcwd(), keep=True)
        return {"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                       "permissionDecision": "deny",
                                       "permissionDecisionReason": reason}}


_ROOTS = {}


def repo_root(cwd):
    """The top folder of cwd's repository, else cwd. BK64 (61): each answer is kept for the run (one hook run is one
    process), per argument: place() asks it of other paths than the cwd. A fallback is kept too: git said no, or ran
    past its limit or the run's deadline, and asking again would spend the run's time for the same answer. No
    process-wide cache in locator.toplevel: bakehouse_setup.py runs git init and then toplevel."""
    k = str(cwd)
    if k not in _ROOTS:
        _ROOTS[k] = _repo_root(cwd)
    return _ROOTS[k]


def _repo_root(cwd):
    wait = min(2, left())
    if wait <= 0:  # past the run's deadline: read as git failing
        return Path(cwd)
    try:
        out = subprocess.run(["git", "-C", cwd, "rev-parse", "--show-toplevel"],
                             capture_output=True, text=True, timeout=wait)
        if out.returncode == 0:
            return Path(out.stdout.strip())
    except (OSError, subprocess.SubprocessError):
        pass
    return Path(cwd)


def run_started(d):
    try:
        st = os.stat(d["agent_transcript_path"])
        return getattr(st, "st_birthtime", st.st_mtime)
    except (KeyError, OSError):
        return time.time() - 3600


def round_started(d):
    """When the agent's round began (BK98; stop-line.py's round_start): a continued agent keeps one transcript, so
    run_started is its first round's. None for an agent never continued, or a transcript that cannot be read."""
    try:
        return stop_line_module().round_start(Path(d["agent_transcript_path"]).read_bytes().splitlines())
    except Exception as e:  # noqa: BLE001 - fail open, as the hook does
        log(f"WARN the round's start could not be read: {e!r}")
        return None


def fresh_folders(runs, started):
    """Record folders under runs with a file written since the agent started."""
    if not runs.is_dir():
        return []
    return sorted({p.parent for p in runs.glob("*/*") if p.is_file() and not locator.BRIEF.fullmatch(p.name)
                   and p.stat().st_mtime >= started - 5})


def first_prompt(path):
    """The dispatch prompt: the agent's transcript record that stop-line.py's prompt_at names, the first of type
    "user" with content, after any attachment records (BK42); "" when there is none or it cannot be read."""
    try:
        with open(path, "rb") as f:
            lines = f.read().splitlines()
        c = json.loads(lines[stop_line_module().prompt_at(lines)])["message"]["content"]
    except (OSError, ValueError, TypeError, KeyError, ImportError):
        return ""
    if isinstance(c, list):
        c = " ".join(b.get("text", "") for b in c if isinstance(b, dict))
    return c if isinstance(c, str) else ""


def unsealed_moves(folders, where, named, wo=None):
    """The top-level moves files of the record folders whose bytes no seal in their project's ops ledger names:
    the project of `where`, the path the hook's binding lookup used (the cwd, or the record line's path:
    named), found by the binding's own rule (lookup_paths). Returns [(file, why the gate refuses its seal now, or
    None)]. With the work order wo, each file is judged by predict-gate's seal_refusal, the seal's own rules: a
    file whose refusal no action can clear (a round's prediction or baseline after its measured seal) is logged
    as "cannot be sealed" and not listed; any other refusal is listed with the gate's text. Fail-open, like the
    rest of this hook: an error reads as sealed, and says so."""
    try:
        gate = predict_gate()
        led, why = None, None
        for at in lookup_paths(where, named) if where else []:
            led, why = team_roles.locate("records", at, log, env=NAMED_ENV, owner=named)
            if led or why:
                break
        if not led:
            log(f"SEAL check skipped: no project for {where}" + (f" ({why})" if why else ""))
            return []
        ol = gate.ledger_module()
        # the ops ledger's files in read order (locator.ledger_files): the ledger itself, then each writer's file
        events = [ol.parse(x) for f in locator.ledger_files(Path(led), "ops_ledger")
                  for x in ol.lines_of(f.read_bytes() if f.is_file() else b"")]
        sealed = {e.get("sha256") for e in events if isinstance(e, dict) and e.get("kind") in ("sealed", "revised")}
        out = []
        for p in [p for f in folders for p in (sorted(f.iterdir()) if f.is_dir() else [])
                  if p.is_file() and gate.SEAL_FILE.match(p.name) and ol.line_sha(p.read_bytes()) not in sealed]:
            why = None
            if wo:
                try:
                    kind, rnd = gate.file_round(p.name)
                    why, final = gate.seal_refusal(p, f"{p.parent.name}/{p.name}", wo, rnd, kind,
                                                   ol.line_sha(p.read_bytes()), events) or (None, False)
                except gate.BadInput as e:
                    why, final = str(e), False
                if final:
                    log(f"SEAL {p.parent.name}/{p.name} cannot be sealed, so the stop does not ask for it: {why}")
                    continue
            out.append((p, why))
        return out
    except Exception as e:  # noqa: BLE001 - fail-open: the stop is never blocked by this check's own error
        log(f"SEAL check skipped: {e!r}")
        return []


def prediction_stop(d):
    """The change engineer may stop only when its own record folder holds a prediction file that
    predict-gate's own checker accepts and that names at least one move, or that declares "noMoves": true:
    accepted while its round has no measured file yet, and beside its measured pair when that pair moved 0 keys
    (predict-gate's no_move_refusal)."""
    prompt = first_prompt(d.get("agent_transcript_path"))
    lines = [x.strip() for x in prompt.splitlines() if x.strip()]
    marked = bool(lines) and lines[-1] == PREDICTION_MARKER
    agent = d.get("agent_type")
    cwd = d.get("cwd") or os.getcwd()
    users = users_at(cwd)
    binding = binding_at(cwd)[0]
    line, note = stop_line(prompt, cwd, binding)
    kind = line[0] if line else None
    bfile = binding_path(cwd)
    if kind == "repo" and line[4]:
        # decided at dispatch: the bound repo the line names, not the stop's cwd
        binding, bfile = binding_at(line[4], named=True)[0], binding_path(line[4], named=True)
    if not binding:
        if marked:
            log(f"PREDICTION check skipped for {agent}: no binding for {cwd}")
        # a line the fallback cannot place, in a change job's brief, is reported
        if note and any(team_roles.is_agent(agent, a, users) for a in change_engineers(binding, cwd)) \
                and dispatched(prompt) is not False and (
                marked or (work_order(prompt, binding) and agent not in team_roles.BUILT_IN)):
            return with_note(None, note)
        return None
    if not any(team_roles.is_agent(agent, a, users) for a in change_engineers(binding, cwd)):
        return None
    log(f"PROMPT-SOURCE {agent}: transcript line 1 {'ends' if marked else 'does not end'} with "
        f"{PREDICTION_MARKER} (a marked dispatch shows here whether line 1 holds the rewritten prompt)")
    wo = work_order(prompt, binding)
    job = dispatched(prompt)
    if job is False or (job is None and not marked and (not wo or agent in team_roles.BUILT_IN)):
        if wo:
            log(f"PREDICTION check not run for {agent}: " + ("dispatched as a job that is not a change job"
                if job is False else "a built-in agent, unmarked"))
        return None
    off = mode_off(line[4], named=True) if kind == "repo" and line[4] else mode_off(cwd)
    if off:  # the running mode turns predictions off: no prediction is asked, so none is checked (BK39)
        log(f"PREDICTION check not run for {agent}: predictions off by the running mode {off}")
        return with_note(None, note)
    mode, why = runs_mode(binding)
    if mode == "tree":
        reviews, why = reviews_folder(binding, cwd)
    else:
        reviews = None if why else runs_text(binding, cwd)
    if not reviews:
        log(f"PREDICTION check skipped for {agent}: binding {why}")
        return with_note(None, note)
    repo = repo_root(cwd)
    gate = predict_gate()
    if kind == "repo":
        folders, named = [line[1] / line[2]], line[2]
    elif wo and mode == "records":
        rec = records_of(repo)
        folders = gate.record_folders(rec, binding, wo, locator.RUNS)[1] if rec else []
        named = f"the {reviews} folder of work order {wo}"
    elif wo:
        folders, named = gate.record_folders(repo, binding, wo)[1], f"the {reviews} folder of work order {wo}"
    else:
        folders, named = [], None
    good, bad = [], []

    def event_at():
        # where a refusal event goes: the record folder's project. In records mode the folder is in the records
        # worktree, which has no binding: the project's code checkout instead (code_root, as the run-record
        # check reads it), so the event reaches the project's ledger as in tree mode (0.17.5)
        if mode == "records" and folders:
            return code_root(cwd, (line[1] if kind == "repo" else rec).resolve(), bfile)
        return folders[0] if folders else cwd

    for f in folders:
        for p in sorted(f.iterdir()) if f.is_dir() else []:
            if p.is_file() and gate.PREDICTION_RE.match(p.name):
                try:
                    pred = gate.check_prediction(gate.load(p), p)
                    rnd = gate.PREDICTION_RE.match(p.name).group(1)
                    if pred["noMoves"] and not (f / f"moves.measured{rnd}.json").is_file():
                        # the prediction is written before the round is measured, so its measured file does
                        # not exist yet: accepted here; close is the hard gate, and needs the pair (R0.1 S6 #1)
                        good.append(p)
                        continue
                    moved = None if pred["moves"] else gate.pair_moved(
                        p.name, pred, lambda n, f=f: (f / n).is_file(), lambda n, f=f: (f / n).read_text(encoding="utf-8"))
                    why = gate.no_move_refusal(len(pred["moves"]), pred["noMoves"], moved)
                    if why:
                        bad.append(f"{p.name} {why}")
                    else:
                        good.append(p)
                except gate.BadInput as e:
                    bad.append(str(e))
    if good and not bad:
        decided = kind == "repo" and bool(line[4])
        unsealed = unsealed_moves(folders, line[4] if decided else cwd, decided, wo)
        if not unsealed:
            log(f"PREDICTION ok for {agent}: {', '.join(p.parent.name + '/' + p.name for p in good)}")
            return with_note(None, note)
        what = (f"moves file(s) with no seal in the ops ledger: "
                f"{', '.join(p.parent.name + '/' + p.name for p, _ in unsealed)}")
        # the "seal each one" list names only the files the gate would seal now (R0.3 D8)
        sealable = [f"{p.parent.name}/{p.name}" for p, why in unsealed
                    if not why and not p.name.startswith("moves.measured")]
        if sealable:
            what += (f". Seal each one as you write it (predict-gate.sh seal {wo or '<work order>'} <round> <file>): "
                     + ", ".join(sealable))
        # a measured seal is refused without its measure report, so its command names --report (0.17.5 fix1)
        measured = [f"{p.parent.name}/{p.name}" for p, why in unsealed
                    if not why and p.name.startswith("moves.measured")]
        if measured:
            what += (f". Seal each measured file with its measure report (predict-gate.sh seal "
                     f"{wo or '<work order>'} <round> <file> --report <measure report>): " + ", ".join(measured))
        refused = [f"{p.parent.name}/{p.name}: {why}" for p, why in unsealed if why]
        if refused:
            what += ". The gate refuses these seals as the files are now: " + "; ".join(refused)
        if not d.get("stop_hook_active"):
            log(f"SEAL missing for {agent} — sent back: {what}")
            out = with_note({"decision": "block", "reason": f"bakehouse agent-roles: this change job has {what}, "
                                                            "then stop."}, note)
            refusal_event("stop:seal", out["reason"], prompt, event_at())
            return out
        log(f"SEAL still missing for {agent} — let it stop, told the user")
        return with_note({"systemMessage": f"bakehouse agent-roles: {agent} stopped with {what}. The work order "
                                           "cannot close until they are sealed."}, note)
    if bad:
        what = "; ".join(bad)
    elif named is None:
        what = "your brief names no record folder (no 'Record folder:' line and no 'Work order <id>:' line)"
    else:
        what = f"{named} holds no moves.prediction.json"
    if not d.get("stop_hook_active"):
        log(f"PREDICTION missing or bad for {agent} — sent back: {what}")
        out = with_note({"decision": "block",
                         "reason": f"bakehouse agent-roles: this change job needs a machine prediction before you "
                                   f"stop: {what}. Write moves.prediction.json (a fix round: "
                                   f"moves.prediction.<round>.json) in the record folder your brief names, in the "
                                   f"format `predict-gate.sh check` reads, then stop."}, note)
        refusal_event("stop:prediction", out["reason"], prompt, event_at())
        return out
    log(f"PREDICTION still missing or bad for {agent} — let it stop, told the user")
    return with_note({"systemMessage": f"bakehouse agent-roles: {agent} stopped without a machine prediction the "
                                       f"stop check accepts: {what}. It was let stop this time; "
                                       "`predict-gate.sh close` is the hard gate, and checks the round's prediction "
                                       "again."}, note)


def mode_off(path, named=False):
    """The running mode and its decision, as a note names them (runtime/run_mode.py), when the mode in force in path's
    project turns predictions off; else None. Read after binding_at(path, named), whose binding file names the team
    folder. Fails closed: a mode that cannot be read, or one not in force, is None, so the prediction rule and its stop
    check stand."""
    try:
        import run_mode
        rec, bfile = records_of(path, named), binding_path(path, named)
        if not rec or not bfile:
            return None
        off, why = run_mode.predictions_off(locator.Project(Path(path), Path(bfile).parent, rec))
        if why:
            log(f"MODE not in force for {path}: {why}")
        return run_mode.named(off) if off else None
    except Exception as e:  # noqa: BLE001 - fail closed, as the docstring says
        log(f"WARN running mode not read for {path}: {e!r}")
        return None


def misnamed_findings(rname, get_binding, prompt) -> list:
    """[(name, the declared findings name, its mutations name)] for each file name in a dispatch's brief that
    starts with "findings" and that no round of the role's record job declares. [] when the dispatch is no role's,
    the brief names no such file, the role has no such job, the repository no binding, or the contracts cannot be
    read (fail open). get_binding is called only for a role's brief that names such a file, so a built-in agent's
    dispatch never reads the binding."""
    if not rname or not isinstance(prompt, str):
        return []
    names = sorted({n for n in re.findall(r"[\w.\-]+\.md", prompt) if n.lower().startswith("findings")})
    if not names:
        return []
    binding = get_binding()
    if not binding:
        return []
    try:
        rc = records_check()
        jobs = rc.merged_jobs(binding, rc.load_contracts())
        job = jobs.get(rname)
        return rc.misnamed(names, job, rc.claimed(jobs, rname)) if job and job.get("rounds") else []
    except Exception as e:  # noqa: BLE001 - fail open, as the hook does
        log(f"WARN findings-name check skipped: {e}")
        return []


def records_check():
    import importlib.util
    spec = importlib.util.spec_from_file_location("records_check", Path(__file__).resolve().with_name("records-check.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class DiskReader:
    """records-check's Reader, on the working tree: the stop check runs before the record is committed."""

    def __init__(self, root):
        self.root = root

    def text(self, path):
        return Path(path).read_text(encoding="utf-8", errors="replace")

    def exists(self, path):
        return (self.root / path).exists()

    def file_text(self, path):
        p = self.root / path
        return p.read_text(encoding="utf-8", errors="replace") if p.is_file() else None


class BranchReader(DiskReader):
    """BK19: a record folder's files on disk, and the code paths its rows name at a commit through git (records-check's
    Reader): the tip of the work order's branch, when the code checkout is not on it."""

    def __init__(self, root, tip, rc):
        super().__init__(root)
        self.at = rc.Reader(root, tip)

    def exists(self, path):
        return self.at.exists(path)

    def file_text(self, path):
        return self.at.file_text(path)


def branch_reader(rc, binding, code, name):
    """A BranchReader at the tip of the branch of the work order that `name`, a record folder's path in the records
    worktree (runs/<run>/...), names (the binding's tracker id form; locator.work_order_branch), when the checkout code is not on it
    (locator.off_branch); else None and the disk is read: a gate path present only on an unmerged work order's branch is not "not a path in the repository" (BK19)."""
    form = binding.get("tracker", {}).get("id") if isinstance(binding.get("tracker"), dict) else None
    m = rc.id_search(form).search(name) if isinstance(form, str) else None
    branch = locator.work_order_branch(code, binding, m.group()) if m else None
    tip = locator.branch_tip(code, branch) if branch and locator.off_branch(code, branch) else None
    return BranchReader(code, tip, rc) if tip else None


def record_problems(rname, root, folder, started, binding, code=None, began=None):
    """[what is wrong] in the record folders this run wrote, against the role's job contract; [] when
    the role is not a job in the record contracts. began: when the agent's round began (BK98), for an agent its
    parent continued: only the files written since then are held to the contract. code: the checkout the record's
    code paths (tests, gate files) are read in, when it is not root (records mode); there a mutation row's gate path
    may also name a file in root, a driver in the record folder. Fail open: an error is logged and passes."""
    try:
        rc = records_check()
        contracts = rc.load_contracts()
        jobs = rc.merged_jobs(binding, contracts)
        job = jobs.get(rname)
        if not job or not any(r.get("active") is not False for r in job["require"]):
            return []
        runs = root / folder
        # BK98: ran is what the agent wrote since its own start, wrote what it wrote in this round; made is ran's
        # marked files, in the folders this round wrote in
        ran, wrote, made = {}, {}, {}
        for q in runs.rglob("*"):
            if q.is_file() and not locator.BRIEF.fullmatch(q.name) and (at := q.stat().st_mtime) >= started - 5:
                ran.setdefault(q.parent, set()).add(q.name)
                if at >= (began or started) - 5:
                    wrote.setdefault(q.parent, set()).add(q.name)
        for f in wrote:
            if marked_names := {n for n in ran[f] if any(fnmatch.fnmatchcase(n, g) for g in job["marks"])}:
                made[f] = marked_names
        others = rc.claimed(jobs, rname)
        # a findings file under a name no round declares is read by nothing: refuse it while it can be renamed
        out = [f"{f.relative_to(root)}: {n} is not a declared findings name; write it as {exp} and its rows as "
               f"{mut} (record-contracts.json, rounds)"
               for f in sorted(wrote) for n, exp, mut in rc.misnamed([q.name for q in f.iterdir() if q.is_file()],
                                                                     job, others) if n in wrote[f]]
        # BK67 (R3b): a fix round never edits an earlier round's findings or mutations file; it settles an earlier
        # survivor with a settles row in its own mutations file
        for f in sorted(made):
            k = max((r for n in ran[f] if (r := rc.declared(n, job)) is not None), default=0)
            for n in sorted(wrote[f]) if k else []:
                j = rc.declared(n, job)
                j = rc.mutations_round(job, n) if j is None else j
                if j is not None and j < k:
                    out.append(f"{f.relative_to(root)}: {n} is an earlier round's file, and this run changed it: no "
                               "round edits an earlier round's file; put it back as it was, and settle its survivor "
                               f"with a row in {rc.round_name(job, k, 'mutations')} that carries \"settles\": "
                               f"\"{rc.round_name(job, j, 'mutations')}#<row id>\"")
        if not made:
            return out
        code = code or root
        unread = []  # the gate files a `gates` pointer names that cannot be read in code (0.18.3)

        def text_at(x):
            if (code / x).is_file():
                return (code / x).read_text(encoding="utf-8", errors="replace")
            unread.append(x)
            return None
        gates = rc.gate_ids(binding, text_at)
        unchecked = 0  # rows whose gate may be in an unread gate file: not blamed (fix1 F2, F3)
        read = DiskReader(code)
        # records mode: a mutation row's gate may name a driver in the record folder, in the records worktree
        # (runs/<run>/drivers/<file>); only the gate check reads there
        also = (lambda n, rec=DiskReader(root): rec.exists) if code != root else None
        roots = rc.test_roots(binding, contracts)
        for f in sorted(made):
            files = {q.name: q for q in f.iterdir() if q.is_file()}
            # with a gate file unread, a row's gate may be in it: name the file (below), not the row
            at = branch_reader(rc, binding, code, f.relative_to(root).as_posix()) if code != root else None  # BK19
            # BK66 (A2): only the files this run wrote are checked; an earlier round's are read as context only
            for _, _, what in rc.check_folder(files, job, at or read, gates, roots=roots, open_ok=True, also=also,
                                              mine=wrote.get(f, set())):
                if unread and NOT_A_GATE in what:
                    unchecked += 1
                else:
                    out.append(f"{f.relative_to(root)}: {what}")
            # a findings file this run wrote owes rows this run wrote, not an earlier round's file
            out += [f"{f.relative_to(root)}: {n} was not written during this run (owed by {m})"
                    for r in job["require"] if r.get("per") and r.get("active") is not False
                    for m in sorted(made[f] & wrote[f]) if fnmatch.fnmatchcase(m, r["per"])
                    for n in [rc.owed_name(r, m)] if n in files and files[n].stat().st_mtime < started - 5]
            # a review writes its contract first: beside its findings file, or in a folder above it in the record
            above = [f] + [p for p in f.parents if p == runs or runs in p.parents]
            if rname == "reviewer" and not any(q.is_file() for d in above for q in d.glob("*contract*.md")):
                out.append(f"{f.relative_to(root)}: no contract.md here or in a folder above it, inside {folder}")
        if unchecked:  # named only when it stopped a row's check: a gate file nothing needed is preflight's to report
            out += [f"the gate list could not be read: {x} (a `gates` pointer of the binding) cannot be read in {code}, "
                    f"so the gates of {unchecked} row{'s' if unchecked != 1 else ''} were not checked"
                    for x in dict.fromkeys(unread)]
        return out
    except Exception as e:  # fail open, as the hook does
        log(f"ERROR record check for {rname}: {e!r}")
        return []


def marked(rname, folder, started, binding):
    """([folder] when a file written since the agent started, at any depth under it, matches one of the
    role's job marks (record-contracts.json, with the binding's jobs), else []; and those marks. A role
    that is not a job there has no marks (None): any new file counts. Fail open: an error is logged
    and any new file counts."""
    try:
        rc = records_check()
        job = rc.merged_jobs(binding, rc.load_contracts()).get(rname)
        marks = job["marks"] if job else None
    except Exception as e:  # noqa: BLE001 - fail open, as the hook does
        log(f"ERROR record marks for {rname}: {e!r}")
        marks = None
    hit = folder.is_dir() and any(
        q.is_file() and not locator.BRIEF.fullmatch(q.name) and q.stat().st_mtime >= started - 5
        and (marks is None or any(fnmatch.fnmatchcase(q.name, g) for g in marks)) for q in folder.rglob("*"))
    return ([folder] if hit else []), marks


def subagent_stop(d):
    out = prediction_stop(d)
    if out:
        return out
    tabs = tables()
    users = users_at(d.get("cwd") or os.getcwd())
    rname, r = team_roles.role_of(d.get("agent_type"), tabs, users)
    if not r or not r.get("run_record"):
        return None
    personal = bool(team_roles.role_of(d.get("agent_type"), tabs[:1], users)[1])
    started = run_started(d)
    cwd = d.get("cwd") or os.getcwd()
    binding = binding_at(cwd)[0]
    # The line's folder is the one decided at dispatch; a repo record decided there is checked in that
    # folder alone, with the binding of the repo it names, whatever the stop's cwd.
    prompt = first_prompt(d.get("agent_transcript_path"))
    line, note = stop_line(prompt, cwd, binding)
    kind = line[0] if line else None
    rroot, rbind = ((line[1], binding_at(line[4], named=True)[0]) if kind == "repo" and line[4]
                    else (repo_root(cwd), binding))
    # checks: (root, folder, binding); fresh None = no run record demanded; want: the marks a decided folder lacks
    checks, named, fresh, want = [], None, None, None
    # The shipped table demands a record only in a repository that has opted in with a binding and
    # that the owner owns (or whose binding names a reviews folder). A rule in the owner's own table
    # is their explicit choice and applies everywhere (review 2026-10-11, H1).
    mode = None
    if record_demanded(rbind, personal):
        mode, why = runs_mode(rbind) if rbind else ("tree", None)
        folder, why = reviews_folder(rbind, rroot) if mode == "tree" else (None if why else locator.RUNS, why)
        if mode == "records" and folder and not (kind == "repo" and line[4]):
            rroot = records_of(rroot)  # the run folders are runs/ in the records worktree
            folder, why = (folder, None) if rroot else (None, "has no records worktree the locator finds")
        if not folder:
            log(f"RUN-RECORD check skipped for {d.get('agent_type')}: binding {why}")
        elif kind == "repo" and line[4]:
            # decided at dispatch: that folder alone, never another work order's under the same reviews
            named, rf = line[3], rroot / line[2]
            checks.append((rroot, line[2], rbind))
            # written when a new file at any depth matches the job's marks
            fresh, want = marked(rname, rf, started, rbind)
        else:
            checks.append((rroot, folder, rbind))
            if kind is None or kind == "repo":
                fresh = fresh_folders(checks[-1][0] / folder, started)
    if not checks:
        return with_note(None, note)
    bfile = binding_path(line[4], named=True) if kind == "repo" and line[4] else binding_path(cwd)
    code = code_root(cwd, checks[0][0].resolve(), bfile) if mode == "records" else None
    began = round_started(d)
    bad = [x for root, f, b in checks for x in record_problems(rname, root, f, started, b, code, began)]
    fix = (f" Role '{rname}' must also leave its job's artefacts in each record folder it wrote: "
           + "; ".join(bad) + ". A reviewer writes mutations.json beside findings.md (a re-check's "
           "findings-fix1.md: its own mutations-fix1.json, written in this run): one row per mutation "
           "performed, {id, mutation, site, gate, verdict, disposition}; a survivor's disposition is "
           "`open: <finding id>` until a later round settles it with a settles row, "
           "`test-added <test file or path::name>`, or `accepted: <reason>` stating its reach as a "
           "count.") if bad else ""
    if fresh is None and not bad:
        return with_note(None, note)
    if fresh and not bad:
        log(f"RUN-RECORD ok for {d.get('agent_type')}: {fresh[0].name}")
        return with_note(None, note)
    # where the record is: the folder decided at dispatch, else the working directory; in records mode the
    # project's code checkout, since the records worktree has no binding to find the ledger by (0.17.5)
    where = code or ((line[1] / line[2]) if kind == "repo" and line[4] else cwd)
    if fresh or fresh is None:
        if not d.get("stop_hook_active"):
            log(f"RECORD-ARTEFACTS missing or bad for {d.get('agent_type')} — sent back: {'; '.join(bad)}")
            refusal_event("stop:record-artefacts", "bakehouse agent-roles:" + fix, prompt, where)
            return with_note({"decision": "block", "reason": "bakehouse agent-roles:" + fix}, note)
        log(f"RECORD-ARTEFACTS still missing or bad for {d.get('agent_type')} — let it stop, told the user")
        return with_note({"systemMessage": f"bakehouse agent-roles: {d.get('agent_type')} stopped with its record "
                                           f"incomplete: {'; '.join(bad)}."}, note)
    if not d.get("stop_hook_active"):
        log(f"RUN-RECORD missing for {d.get('agent_type')} — sent back")
        # BK58 fix round 2: a prompt that names its folder in full but has no dispatch decision is not told it has
        # no line (the decision may be from before the check, or past the dispatch log's last lines)
        has_line = (line_reading(prompt)[0] or "").startswith(("/", "~"))
        refusal_event("stop:run-record", f"bakehouse agent-roles: role '{rname}' requires a run record"
                      + (f" in {named}/" if named else "") + "." + fix, prompt, where)
        return with_note({"decision": "block",
                          "reason": f"bakehouse agent-roles: role '{rname}' requires a run record. Before stopping, "
                                    + (f"write contract.md and findings.md in the record folder your brief names, "
                                       f"{named}/, or in a subfolder of it, as your dispatch prompt describes"
                                       + (f": no file written in this run there matches {' or '.join(want)}." if want
                                          else ".") if named else
                                       (f"write {checks[-1][1]}<YYYY-MM-DD>-<subject>-<protocol>/ in the checkout "
                                        f"{shown(checks[-1][0])}/" if mode != "records" else
                                        f"write {shown(checks[-1][0])}/{checks[-1][1]}<YYYY-MM-DD>-<subject>-"
                                        "<protocol>/ in the records worktree")
                                       + (" with contract.md and findings.md, as your dispatch prompt describes. "
                                          + ("No record folder was decided at dispatch: the dispatch prompt names one, "
                                             "but the dispatch has no record of deciding it (a dispatch from before "
                                             "that check, or one no longer in the dispatch log)" if has_line else
                                             "No record folder was decided at dispatch, because the dispatch prompt "
                                             "had no one-line full-path `Record folder:` line")
                                          + (("." if has_line else "; a run in another clone (a lane clone) names "
                                              "this records runs/ folder on that line too.") if mode == "records" else
                                             ". If you worked in another clone (a lane clone), do not copy your "
                                             "record here: the gate paths are checked in this checkout, not in "
                                             "yours. Leave it in your clone and say where in your final message"
                                             + ("." if has_line else "; the PM names that clone's folder on that "
                                                "line next time."))))
                                    + fix}, note)
    log(f"RUN-RECORD still missing for {d.get('agent_type')} — let it stop, told the user")
    return with_note({"systemMessage": f"bakehouse agent-roles: {d.get('agent_type')} stopped without writing a record "
                                       f"{'in ' + named if named else 'under ' + checks[-1][1]}."
                                       + (f" Its record is also incomplete: {'; '.join(bad)}." if bad else "")}, note)


def check_new(cwd):
    have = team_roles.installed_agents(cwd)
    entries = [(rn, r) for t in tables() for rn, r in t.items() if isinstance(r, dict)]
    known = {p for _, r in entries for p in team_roles.providers(r)}
    try:
        seen = set(SEEN.read_text().split())
        first = False
    except OSError:
        seen, first = set(), True
    # A provider that has gone missing while its plugin is still installed is almost always a rename
    # upstream. Said every session until the table is fixed. A plugin that is not installed at all is
    # the normal case for someone without it, so that stays silent.
    # A missing shipped agent is said only in a repository with a binding: someone who does not use
    # the team may have removed the agents on purpose.
    plugins = {n.split(":")[0] for n in have if ":" in n}
    bound = bool(team_roles.load_binding(cwd, log))
    gone = [(rn, p) for rn, r in entries for p in team_roles.providers(r)
            if p not in have and (p.split(":")[0] in plugins if ":" in p else bound)]
    for rn, p in gone:
        print(f"[bakehouse] Agent role '{rn}': provider '{p}' is not installed"
              + (f", but the {p.split(':')[0]} plugin is — it was probably renamed or removed. "
                 if ":" in p else " — reinstall the plugin. ")
              + "Tell the owner, and offer to update the role table that names it "
                f"(runtime/agent-roles.json or {team_roles.personal_table()}).")
    new = sorted(have - seen - known - team_roles.BUILT_IN)
    if new and not first:
        print("[bakehouse] New agent(s) installed since the last check: " + ", ".join(new) + ". "
              "If one does the same job as a bakehouse role (runtime/agent-roles.json), tell the owner and "
              "offer to add it to that role's providers. It is shown only once.")
    SEEN.parent.mkdir(parents=True, exist_ok=True)
    SEEN.write_text("\n".join(sorted(seen | have)) + "\n")


def stale_note(d):
    """One line telling the user to restart, the first time in a session that an agent dispatch runs this hook
    while an older bakehouse runs than the one installed for the project (team_roles.stale_hooks); else None.
    It never refuses or changes the dispatch."""
    if d.get("hook_event_name") != "PreToolUse" or d.get("tool_name") != "Agent":
        return None
    # no git here: a slow or hung git would hold every dispatch past the run's budget
    project = os.environ.get("CLAUDE_PROJECT_DIR") or d.get("cwd") or os.getcwd()
    got = team_roles.stale_hooks(project)
    if not got:
        return None
    sid = d.get("session_id")
    if isinstance(sid, str) and sid:
        mark = locator.machine_dir() / "stale-hooks-told" / re.sub(r"[^\w.-]", "_", sid)
        if mark.exists():
            return None
        try:
            mark.parent.mkdir(parents=True, exist_ok=True)
            mark.write_text(f"{got[0]} {got[1]}\n")
        except OSError:
            pass
    log(f"STALE hooks {got[0]}, installed {got[1]}, for {project}")
    return (f"bakehouse {got[0]} is running in this session; {got[1]} is installed for this project. A session "
            f"keeps the hooks it started with, so {got[1]}'s hooks (stop line, roles, limits) do not run here until "
            "you restart the session.")


START_LOAD = 32_600  # an agent's tokens before its first turn: its instructions and tools (measured 2026-12-03)
STOP_ROOM = 30_000  # the room above the start load below which a dispatch's stop line is noted (owner, 2026-12-04)


def stop_line_module():
    """runtime/stop-line.py as a module: the one reading of a stop line and an agent's spend."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("stop_line", Path(__file__).resolve().parent / "stop-line.py")
    sl = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sl)
    return sl


def past_stop_line(d) -> bool:
    """True when the stopping agent's transcript shows it at or past its stop line (its dispatch prompt's, or its
    parent's latest message's), read by the stop-line hook's own reader; False when it is not, or that cannot be
    read."""
    try:
        sl = stop_line_module()
        lines = sl.transcript(d).read_bytes().splitlines()
        limit = sl.line(lines)
        used = sl.spent(lines[1:])
        return limit is not None and used is not None and used >= limit
    except Exception:  # noqa: BLE001 - unreadable: the stop checks run as before
        return False


def let_stop_past_the_line(out, d):
    """A send-back to an agent at or past its stop line becomes a note to the user (0.18.36): the stop-line hook
    would deny the work the send-back asks for."""
    if not (isinstance(out, dict) and out.get("decision") == "block" and past_stop_line(d)):
        return out
    told = f"{out['systemMessage']} " if out.get("systemMessage") else ""
    return {"systemMessage": f"{told}bakehouse agent-roles: {d.get('agent_type') or 'the agent'} stopped at or past "
                             f"its stop line, so it is let stop, not sent back. What it left undone: "
                             f"{out.get('reason', '')}"}


MARK_DAYS = 7  # BK52: a stop-line mark older than this is swept (inference: no agent runs for a week)


def sweep_stop_line_marks():
    """BK52: any stop-line mark (stop-line.py notice_due's stop-line-notice/<agent>-<line>-<count> and
    spend_closing_commit's stop-line-commit/<agent>, in the machine folder) older than MARK_DAYS is deleted. An
    agent's own fresh marks stay, even at its final stop: a parent may resume it, and the marks hold its once-only
    notice and closing commit (review F2). A mark another process removes first is skipped (review F4)."""
    old = time.time() - MARK_DAYS * 86_400
    for kind in ("stop-line-notice", "stop-line-commit"):
        folder = MACHINE / kind
        if not folder.is_dir():
            continue
        for f in folder.iterdir():
            try:
                if f.stat().st_mtime < old:
                    f.unlink(missing_ok=True)
            except FileNotFoundError:
                continue


def keep_start_up(d):
    """BK5: at SubagentStop, the agent's start-up (its tokens at its transcript's first usage record, read by
    stop-line.py) is kept in the machine folder under its agent id, for `spend.sh record` to put on its row. It
    never changes what the hook returns. BK78: a transcript that is not on disk is no failure (SubagentStop also
    fires for the harness's own agents, which leave none): nothing is kept, and the log gets one plain line only
    when the stop's agent is one a role table names (team_roles.role_of, as subagent_stop reads it)."""
    if not d.get("agent_id"):
        return
    env = {k: v for k, v in os.environ.items() if k != "CLAUDE_PROJECT_DIR"}
    if locator.find(d.get("cwd") or os.getcwd(), env) is None:  # review F6: no team, nothing kept
        return
    import spend
    sl = stop_line_module()
    path = sl.transcript(d)
    try:
        f = open(path, "rb")
    except FileNotFoundError:
        if team_roles.role_of(d.get("agent_type"), tables(), users_at(d.get("cwd") or os.getcwd()))[0]:
            log(f"start-up: no transcript for {d.get('agent_type')} at {path}")
        return
    with f:
        n = sl.start_up(f)
    if n is None:
        return
    out = spend.start_up_file(d["agent_id"])
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"agent": d["agent_id"], "agentType": d.get("agent_type"), "startUp": n}) + "\n",
                   encoding="utf-8")


def start_up_transcript(d):
    """BK78: the transcript keep_start_up reads at the stop d (stop-line.py's rule), for the log line of a failure;
    None when the input names none."""
    try:
        return stop_line_module().transcript(d)
    except Exception:  # noqa: BLE001 - a log line's detail; it never changes the stop
        return None


def role_start_up(d):
    """(the dispatch's role, (its median measured start-up, how many agents) or None, whether that median is the
    role's own) from the spend ledger of the dispatch's project (BK5), through spend.py's one median; a role with none
    measured gets the median over every row with a start-up (BK52); (None, None, False) when it cannot be read."""
    try:
        import contextlib
        import io
        import spend
        st = (d.get("tool_input") or {}).get("subagent_type") or "general-purpose"
        cwd = d.get("cwd") or os.getcwd()
        role = st.split(":")[-1] if st.startswith("role:") else team_roles.role_of(st, tables(), users_at(cwd))[0]
        if not role:
            return None, None, False
        project = locator.find(cwd, {k: v for k, v in os.environ.items() if k != "CLAUDE_PROJECT_DIR"})
        if project is None:
            return role, None, False
        with contextlib.redirect_stderr(io.StringIO()):  # a line that is not JSON is skipped here, unsaid
            rows = spend.agents(spend.read_events(project))
        own = spend.start_up_medians(rows).get(role)
        return role, own or spend.start_up_medians(rows, all_kinds=True).get(None), own is not None
    except Exception as e:  # noqa: BLE001 - the note falls back to START_LOAD
        log(f"ERROR start-up median: {e!r}")
        return None, None, False


def stop_room_note(d):
    """One line telling the user that an agent dispatch's stop line leaves less than STOP_ROOM tokens above an
    agent's start load (0.18.27), read as the stop-line hook reads it (runtime/stop-line.py); else None. It never
    refuses or changes the dispatch. BK5: when the dispatch's role has a measured start-up (its median over the
    spend ledger's rows; BK52: else the median over every row with one), or the prompt has a `Predicted tokens:`
    line, the line is compared with that start-up (else START_LOAD) plus the predicted tokens (else STOP_ROOM), and
    the note names both figures. With neither, the note is the one above, which names START_LOAD's date (BK52).
    BK53: a team dispatch (Dispatch.bound_team) whose prompt has no Stop line, and that the dispatch:stop-line deny lets
    through, gets a note that it runs with no limit, naming the form `Stop line: 90,000`."""
    if d.get("hook_event_name") != "PreToolUse" or d.get("tool_name") != "Agent":
        return None
    prompt = (d.get("tool_input") or {}).get("prompt")
    if not isinstance(prompt, str):
        return None
    sl = stop_line_module()
    line = sl.stop_line(prompt)
    if line is None and sl.STOP_LABEL.search(prompt):  # 0.18.36: "1.5k" or "**Stop line:**" was read wrong, silently
        return ("bakehouse: the dispatch prompt has a Stop line the stop-line hook cannot read as tokens, so this "
                "agent is not stopped at a line: write it on a line of its own as `Stop line: 90,000` or "
                "`Stop line: 90k`. The dispatch goes ahead.")
    if line is None:
        # BK53: a team dispatch whose prompt has no Stop line and names no brief (so the dispatch:stop-line deny lets
        # it through) runs with no limit: said, not silent
        if dispatch_parts(d).bound_team is None:
            return None
        return ("bakehouse: this team dispatch's prompt has no Stop line, so the agent runs with no limit. To set one, "
                "write it in the dispatch prompt on a line of its own, as `Stop line: 90,000` or `Stop line: 90k`. "
                "The dispatch goes ahead with no limit.")
    role, measured, own = role_start_up(d)
    predicted = sl.stop_line(prompt, sl.PREDICTED)
    if measured is not None or predicted is not None:
        start = measured[0] if measured else START_LOAD
        need = start + (predicted if predicted is not None else STOP_ROOM)
        if line >= need:
            return None
        agents = f"measured on {measured[1]} agent{'s' if measured[1] != 1 else ''}" if measured else None
        start_said = (f"the {role} role's median start-up, {start:,} ({agents})" if measured and own
                      else f"the median start-up of every agent in the spend ledger, {start:,} ({agents}; no {role} "
                           "agent's start-up is measured yet)" if measured
                      else f"an agent's start load, about {START_LOAD:,}, measured 2026-12-03 (no {role or 'such'} "
                           "agent's start-up is measured yet)")
        room_said = (f"the brief's predicted tokens, {predicted:,}" if predicted is not None
                     else f"{STOP_ROOM:,} for the agent's own work")
        return (f"bakehouse: the dispatch prompt's stop line, {line:,}, is under {need:,}: {start_said} plus "
                f"{room_said}. The agent may stop before it writes its records. The dispatch goes ahead.")
    if line - START_LOAD >= STOP_ROOM:
        return None
    room = line - START_LOAD
    left = f"leaves about {room:,} tokens" if room > 0 else "leaves no tokens"
    return (f"bakehouse: the dispatch prompt's stop line, {line:,}, {left} above an agent's start load (about "
            f"{START_LOAD:,}: its instructions and tools), measured 2026-12-03. A line under "
            f"{START_LOAD + STOP_ROOM:,} leaves less than {STOP_ROOM:,} for the agent's own work, so it may stop "
            "before it writes its records. The dispatch goes ahead.")


BRIEF_BYTES = 1_000_000  # the most of a named brief file the brief check reads (fix round 1, F8)


def brief_texts(prompt, named):
    """[(where, text)]: the prompt, and the brief file its `Brief:` match (named) names, as the brief check reads them
    (brief_note; BK66's always-run check reads them the same way)."""
    texts = [("the prompt", prompt)]
    if named:
        path = Path(os.path.expanduser(named.group(1)))
        try:  # a regular file only (a pipe or a device would hold the hook), and at most BRIEF_BYTES of it
            if not path.is_file():
                raise OSError("not a regular file")
            with path.open("rb") as f:
                texts.append((shown(path), f.read(BRIEF_BYTES).decode("utf-8", errors="replace")))
        except OSError as e:
            texts.append((shown(path), ""))
            log(f"WARN brief check: cannot read {path}: {e}")
    return texts


# BK66 review F1: the brief's always-run line (change.md's engineer brief), a list item or bold mark allowed before it
ALWAYS_RUN = re.compile(r"^[ \t>]*(?:[-*+][ \t]+)?[*_`]*always run\b(.*)$", re.I | re.M)


def always_run_missing(binding, cwd, prompt):
    """BK66 (72): (the running mode as a note names it, the files the binding's alwaysRunTests lists that no
    always-run line of the prompt or its brief file names as a whole path, the brief file as shown when its Brief:
    path cannot be read or else None), when the mode in force in cwd's project has engineer_tests touched
    (predictions on or off); else (None, [], None). Read as mode_off reads the mode: a mode that cannot be read, or
    is not in force, refuses nothing (fail open)."""
    tests = [v for v in binding.get("alwaysRunTests") or [] if isinstance(v, str) and v.strip()] \
        if isinstance(binding.get("alwaysRunTests"), list) else []
    if not tests:
        return None, [], None
    try:
        import run_mode
        rec, bfile = records_of(cwd), binding_path(cwd)
        if not rec or not bfile:
            return None, [], None
        m, why = run_mode.in_force(locator.Project(Path(cwd), Path(bfile).parent, rec))
    except Exception as e:  # noqa: BLE001 - fail open, as the docstring says
        log(f"WARN running mode not read for {cwd}: {e!r}")
        return None, [], None
    if not m or m["levels"].get("engineer_tests") != "touched":
        return None, [], None
    named = BRIEF_FILE.search(prompt) if isinstance(prompt, str) else None
    lines = [ln.group(1) for _, x in brief_texts(prompt, named) if isinstance(x, str) for ln in ALWAYS_RUN.finditer(x)]
    unread = None  # BK66 review F2: a Brief: path that cannot be read is named in the refusal, not hidden
    if named:
        path = Path(os.path.expanduser(named.group(1)))
        if not (path.is_file() and os.access(path, os.R_OK)):
            unread = shown(path)
    # BK66 review F1: a file counts only on an always-run line, as a whole path (not a.py.bak, not x/a.py)
    return run_mode.named(m), [f for f in tests if not any(
        re.search(r"(?<![\w/.-])" + re.escape(f) + r"(?![\w/-]|\.\w)", ln) for ln in lines)], unread


def brief_note(d):
    """BK32: one warning line naming what a team brief still holds (the module's header, "the brief check"); else
    None. It never refuses or changes the dispatch."""
    got = dispatch_parts(d).brief_marked
    if got is None:
        return None
    prompt, named = got
    texts = brief_texts(prompt, named)
    import bakehouse_record  # lazy: only a brief's dispatch reads it (PINNED, the BK7 form)
    said = []
    for where, text in texts:
        holes, home, pinned = [], [], []
        for n, ln in enumerate(text.splitlines(), 1):
            holes += [f"{m.group(0)} (line {n})" for m in PLACEHOLDER.finditer(FSTRING.sub(" ", ln))]
            home += [str(n)] * (locator.scrub(ln) != ln)
            pinned += [str(n)] * bool(bakehouse_record.PINNED.search(ln))
        found = ([f"unfilled {', '.join(holes)}"] * bool(holes)
                 + [f"a home path or user name on line {', '.join(home)}"] * bool(home)
                 + [f"a versioned plugin path on line {', '.join(pinned)} (name the script as `bakehouse run "
                    "<script>`)"] * bool(pinned))
        if found:
            said.append(f"{where}: {'; '.join(found)}")
    if not any(MUST_NOT.search(t) for _, t in texts):
        said.append("no must-not line (what must not change, and what the agent must not do)")
    if not said:
        return None
    note = f"bakehouse agent-roles: the brief holds {' | '.join(said)}. The dispatch goes ahead unchanged."
    log(f"WARN {note}")
    return note


def main():
    if team_roles is None:
        return
    if "--check-new" in sys.argv:
        try:
            # the project, never the process cwd first: after a compaction it is wherever the shell last was
            check_new(str(locator.hook_folder(os.environ, sys.stdin)))
        except Exception as e:  # never break session start
            log(f"ERROR check-new: {e!r}")
        return
    d = {}
    try:
        d = json.load(sys.stdin)
        ev = d.get("hook_event_name")
        out = on_pre_tool_use(d) if ev == "PreToolUse" else subagent_stop(d) if ev == "SubagentStop" else None
        if ev == "SubagentStop":
            out = let_stop_past_the_line(out, d)
    except Exception as e:  # fail open
        log(f"ERROR: {e!r}")
        out = None
    if d.get("hook_event_name") == "SubagentStop":
        try:
            keep_start_up(d)
        except Exception as e:  # noqa: BLE001 - the start-up is a measure; it never changes the stop
            log(f"ERROR start-up: {e!r} for {d.get('agent_type')} at {start_up_transcript(d)}")
    if d.get("hook_event_name") == "SubagentStop" and not (isinstance(out, dict) and out.get("decision") == "block"):
        try:  # BK52: at a final stop only, after let_stop_past_the_line
            sweep_stop_line_marks()
        except Exception as e:  # noqa: BLE001 - housekeeping: it never changes what the hook returns
            log(f"ERROR stop-line marks: {e!r}")
    try:
        out = with_note(out, stale_note(d))
    except Exception as e:  # the warning never breaks a dispatch
        log(f"ERROR stale-hooks: {e!r}")
    try:  # a denied dispatch does not go ahead, so it gets no note saying it does (0.18.35)
        if ((out or {}).get("hookSpecificOutput") or {}).get("permissionDecision") != "deny":
            out = with_note(out, stop_room_note(d))
    except Exception as e:  # nor does this note
        log(f"ERROR stop-room: {e!r}")
    try:  # BK32: nor does the brief check, which only warns
        if ((out or {}).get("hookSpecificOutput") or {}).get("permissionDecision") != "deny":
            out = with_note(out, brief_note(d))
    except Exception as e:
        log(f"ERROR brief check: {e!r}")
    if out:
        print(json.dumps(out))


if __name__ == "__main__":
    main()
