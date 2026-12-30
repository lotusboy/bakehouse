"""The levels held for a project's team, apart from the PM's (BK87): a base (a model and an effort), and the model
or effort of single roles. This module owns the state and its one file; the moves are functions from state to state
that read and write nothing. What a role gets stays the one formula (role_levels.read_chain), given base_in_force's
base and, at the head of its chain, entries()'s. Standard library only; loads under Python 3.9.

The file is <machine folder>/team-levels/<records folder's name>-<12 characters of its path's sha256>.json: this
owner's choice on this computer, never in the records or the binding. It holds
{"format": 1, "records": <path>, "base": {"model", "effort", "time"} or null,
 "roles": {<role key>: {"model"?, "effort"?}}, "time": <the last move's>}
The base keeps its own time: a later move on one role changes "time", not when the base was set.

Constraints:
  1. "Nothing is held" means "no file": write() removes it for a state with no base and no setting (follow is
     write(records, None)), so that any_held() keeps the hook from looking for a project (BK87 expected 11).
  2. role_levels is imported inside the functions, never at the top: a broken role_levels.py must be reported under
     its own name, not as this module failing to load (runtime/tests/test_bk76_hook.py, FailOpen).
  3. read() checks every value against the ladders, so no held value is ever an "ignored" one: the hook's message for
     those (team_roles.table_file) would name the personal table as its file.
  4. The temporary file write() makes does not end in .json, which any_held() counts.
"""
import hashlib
import json
import os
import tempfile
from pathlib import Path

import locator

FOLDER = WHERE = "team-levels"  # the folder in the machine folder; and the source a setting's entry names
HELD = "held"  # the source of a held base, as pm_base names a base's sources


def folder(env=os.environ):
    return locator.machine_dir(env) / FOLDER


def any_held(env=os.environ):
    """Whether any project has a held file on this computer. Reads no project."""
    try:
        return any(name.endswith(".json") for name in os.listdir(folder(env)))
    except FileNotFoundError:
        return False
    except OSError:
        return True  # the folder cannot be listed: read() then says why


def file_for(records, env=os.environ):
    """The held file of the project whose records folder is records: its worktrees and lane clones share it."""
    real = Path(records).resolve()
    return folder(env) / f"{real.name}-{hashlib.sha256(os.fsencode(real)).hexdigest()[:12]}.json"


def blocked(records, env=os.environ):
    """What keeps every move from clearing the project's held file: `team-levels` that is no folder, or a folder that
    holds something at the file's path; None with neither. The owner moves it away: nothing of theirs is removed."""
    path = file_for(records, env)
    if os.path.exists(path.parent) and not path.parent.is_dir():
        return path.parent
    try:
        if path.is_dir() and not path.is_symlink() and os.listdir(path):
            return path
    except OSError:
        pass  # a folder that cannot be listed: write() raises with the reason when it cannot remove it
    return None


def way_out(records, env=os.environ, new="it"):
    """What a message says to do about a held file that does not read. new: what it calls the file `normal` makes."""
    stuck = blocked(records, env)
    if stuck:
        return f"move {stuck} away by hand, no move of `bakehouse roles` clears it"
    return f"`bakehouse roles normal` makes {new} new, `bakehouse roles follow` clears it"


def _problem(state):
    """Why a parsed held file is not a state, or None."""
    import role_levels
    ladders = (("model", role_levels.MODELS), ("effort", role_levels.EFFORTS))
    if not isinstance(state, dict):
        return "it is not a JSON object"
    base, roles = state.get("base"), state.get("roles")
    if base is not None and not (isinstance(base, dict) and isinstance(base.get("time"), str)
                                 and all(base.get(field) in ladder for field, ladder in ladders)):
        return "its `base` is not a model and an effort on the ladders, with its time"
    if not isinstance(roles, dict) or not all(isinstance(e, dict) for e in roles.values()):
        return "its `roles` is not an object of objects"
    if not isinstance(state.get("time"), str):
        return "it has no `time`"
    for key, e in roles.items():
        for field, ladder in ladders:
            if field in e and not role_levels.is_value(e[field], ladder):
                return (f"role '{key}' has `{field}` {json.dumps(e[field])}, which is neither a ladder word nor a "
                        "`pm` form")
    return None


def read(records, env=os.environ):
    """(state, None); (None, None) when the project has no held file; (None, why) when its file does not read, why
    naming the file."""
    path = file_for(records, env)
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
        why = _problem(state)
    except FileNotFoundError:
        return None, None
    except (OSError, ValueError, RecursionError) as e:  # RecursionError: nested too deep for the parser
        why = str(e)
    if why:
        return None, f"the held levels file {path} does not read ({why})"
    return state, None


def write(records, state, env=os.environ):
    """Keep state as the project's held file, whole or not at all: a file beside it, then a rename. A state that
    holds nothing (None too) removes the file, whether or not it reads. An empty folder at the file's path is removed.
    Over what blocked() names, nothing is changed and OSError is raised."""
    path = file_for(records, env)
    stuck = blocked(records, env)
    if stuck:
        raise OSError(f"{stuck} stands in the way: move it away by hand")
    if path.is_dir() and not path.is_symlink():
        path.rmdir()
    if not state or not (state.get("base") or state.get("roles")):
        if os.path.lexists(path):
            path.unlink()
        return
    text = json.dumps({"format": 1, "records": str(Path(records).resolve()), **state}) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(temp, path)
    finally:
        if os.path.lexists(temp):
            os.unlink(temp)


def normal(base, now):
    """The `normal` move: base, a (model, effort) pair of ladder words, is held, and no role has a setting."""
    return {"base": {"model": base[0], "effort": base[1], "time": now}, "roles": {}, "time": now}


def set_role(state, role, model, effort, now):
    """The `set` move: the role's setting; a field given as None keeps what it had. The caller checks the role and
    the values (role_levels.is_value) before it writes."""
    state = state or {"base": None, "roles": {}}
    given = {field: v for field, v in (("model", model), ("effort", effort)) if v is not None}
    return {**state, "roles": {**state["roles"], role: {**state["roles"].get(role, {}), **given}}, "time": now}


def clear_role(state, role, now):
    """The `set <role> --clear` move: the role's setting is taken away; None when nothing is then held."""
    if not state or role not in state["roles"]:
        return state
    roles = {key: e for key, e in state["roles"].items() if key != role}
    return {**state, "roles": roles, "time": now} if roles or state.get("base") else None


def base_in_force(state, own):
    """The base a dispatch is worked out from, in pm_base.read's shape: the held one, or own, the session's."""
    base = state.get("base") if state else None
    if not base:
        return own
    return {"id": None, "model": base["model"], "effort": base["effort"], "modelSource": HELD, "effortSource": HELD}


def entries(state, spec):
    """The settings a dispatch of spec (`<job>:<role>`, `<role>` or None) reads, as role_levels.read_chain's
    (where, key, entry), in the order of winners: `<job>:<role>` first, then `<role>`."""
    if not state or not spec:
        return []
    job, _, role = spec.rpartition(":")
    return [(WHERE, key, state["roles"][key]) for key in ([spec, role] if job else [role]) if key in state["roles"]]
