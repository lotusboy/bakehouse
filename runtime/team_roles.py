"""Role resolution for the project team: the one implementation of the rules in docs/PROJECT-TEAM.md, "Roles".

Used by team-preflight.py (check 5) and the agent-roles hook. Standard library only.

A dispatch names `<job>:<role>` or `<role>`. Resolution checks three levels in order: the repo
binding's `roles`, the owner's personal `agent-roles.json` in the machine folder (locator.machine_dir()), the
shipped `agent-roles.json` beside this file.
At each level the key `<job>:<role>` is tried first, then `<role>`. A level matches when it names an
agent installed for the working directory; a level that names only agents not installed is skipped,
and the skip is reported. The first match wins. When nothing matches, a review role resolves to the
built-in `general-purpose`; any other role is left to the session.
"""
import json
import os
import signal
import subprocess
import sys
from pathlib import Path

import locator

HERE = Path(__file__).resolve().parent
LOCATOR = HERE / "locator.py"

BUILT_IN = {"general-purpose", "Explore", "Plan", "claude-code-guide", "statusline-setup", "claude", "fork"}
REVIEW_ROLES = {"reviewer", "code-review"}
REVIEW_FALLBACK = "general-purpose"
RESOLVE_TIMEOUT = 10  # seconds for one locator call; a slow machine needs more than 2 (0.18.22)
# R0.1 renamed two agents (agents/refactor-engineer.md is agents/engineer.md, refactor-reviewer.md is reviewer.md);
# the roles they fill kept their names. An old name is refused with its new one (renamed_hint).
RENAMED = {"refactor-engineer": "engineer", "refactor-reviewer": "reviewer"}


class SetupProblem(str):
    """A problem that is the locator's "setup needed" message: the repo has a binding but no usable records
    pointer. A str, so it reads as any other problem; the dispatch hook lets a dispatch that is not the
    team's pass on it (R0.1 S15-2)."""


def frontmatter_name(path):
    try:
        lines = open(path, encoding="utf-8", errors="replace").read().split("\n")
    except (OSError, ValueError):
        return None
    if not lines or lines[0].strip() != "---":
        return path.stem
    for line in lines[1:]:
        if line.strip() == "---":
            break
        if line.startswith("name:"):
            return line.split(":", 1)[1].strip().strip("'\"")
    return path.stem


def project_top(cwd):
    """The folder the harness reads a project's .claude/ from: the cwd's git toplevel, else the cwd."""
    return locator.toplevel(cwd) or Path(cwd)


def enabled_plugins(cwd):
    enabled = {}
    top = project_top(cwd)
    for p in (Path.home() / ".claude" / "settings.json", top / ".claude" / "settings.json",
              top / ".claude" / "settings.local.json"):
        try:
            enabled.update(json.load(open(p)).get("enabledPlugins", {}))
        except (OSError, ValueError):
            pass
    return [k for k, v in enabled.items() if v]


def own_agents(env=os.environ):
    """The running plugin's own agents, as `<plugin name>:<agent name>`: a hook that runs is proof its plugin is
    switched on, whatever the settings files say (S16 fix2). The plugin name is the one in
    $CLAUDE_PLUGIN_ROOT/.claude-plugin/plugin.json; the harness reports a plugin agent with that prefix."""
    root = env.get("CLAUDE_PLUGIN_ROOT")
    if not root:
        return set()
    try:
        plugin = json.load(open(Path(root, ".claude-plugin", "plugin.json"))).get("name")
    except (OSError, ValueError, AttributeError):
        return set()
    if not isinstance(plugin, str) or not plugin:
        return set()
    return {f"{plugin}:{n}" for f in Path(root, "agents").glob("*.md") if (n := frontmatter_name(f))}


def user_agents(top):
    """The names of the user's own agents (~/.claude/agents) and the project's (<top>/.claude/agents); top is
    project_top(cwd)."""
    names = set()
    for d in (Path.home() / ".claude" / "agents", top / ".claude" / "agents"):
        for f in d.glob("*.md"):
            n = frontmatter_name(f)
            if n:
                names.add(n)
    return names


def installed_agents(cwd):
    """Every agent name this session could dispatch: built-ins, user, project, the running plugin's own,
    enabled plugins."""
    top = project_top(cwd)
    names = set(BUILT_IN) | own_agents() | user_agents(top)
    try:
        installs = json.load(open(Path.home() / ".claude" / "plugins" / "installed_plugins.json"))["plugins"]
    except (OSError, ValueError, KeyError):
        installs = {}
    for key in enabled_plugins(cwd):
        pick = pick_install(installs.get(key, []), top)
        if not pick:
            continue
        plugin = key.split("@")[0]
        for f in Path(pick["installPath"], "agents").glob("*.md"):
            n = frontmatter_name(f)
            if n:
                names.add(f"{plugin}:{n}")
    return names


def pick_install(entries, top):
    """The install that applies to the project at top: one for this project (local scope, then project scope: each
    with the project's path, compared resolved) wins over the user-scope one; None when there is none."""
    pick = next((e for s in ("local", "project") for e in entries if e.get("scope") == s
                 and isinstance(e.get("projectPath"), str) and Path(e["projectPath"]).resolve() == top.resolve()), None)
    return pick or next((e for e in entries if e.get("scope") == "user"), None)


def stale_hooks(project, env=os.environ):
    """(running version, installed version) when the plugin whose hook runs ($CLAUDE_PLUGIN_ROOT) is older than
    the install that applies to project, else None. A session keeps the hooks it started with, so an install made
    during it runs only after a restart (0.18.23). None whenever either version cannot be read: a plugin root
    outside the plugin cache (`<marketplace>/<plugin>/<version>`), no installs file, or a version not in X.Y.Z form."""
    root = env.get("CLAUDE_PLUGIN_ROOT")
    if not root:
        return None
    try:
        meta = json.load(open(Path(root, ".claude-plugin", "plugin.json")))
        installs = json.load(open(Path.home() / ".claude" / "plugins" / "installed_plugins.json"))["plugins"]
        key = f"{meta['name']}@{Path(root).resolve().parent.parent.name}"
        pick = pick_install(installs.get(key, []), Path(project))
        running, installed = meta["version"], (pick or {}).get("version")
        if tuple(map(int, installed.split("."))) > tuple(map(int, running.split("."))):
            return running, installed
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass
    return None


def table_roles(path):
    try:
        roles = json.loads(Path(path).read_text()).get("roles")
    except (OSError, ValueError, AttributeError):
        return {}
    return roles if isinstance(roles, dict) else {}


def table_problem(path):
    """Why the role table at path cannot be used (it cannot be read, does not parse, is not a JSON object, or
    its `roles` is not an object), or None when it can or does not exist. table_roles reads such a table as
    {}, so the agent-roles hook asks this first and fails open (R0.1 B-N2): the table is never read as one
    that names no such role."""
    try:
        t = json.loads(Path(path).read_text())
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as e:
        return f"the role table {path} cannot be read ({e})"
    if not isinstance(t, dict):
        return f"the role table {path} is not a JSON object"
    if "roles" in t and not isinstance(t["roles"], dict):
        return f"the role table {path} has a `roles` that is not an object"
    return None


def binding_roles_problem(binding):
    """Why the binding's `roles` cannot be used as a role table, or None: it is there and is not an object.
    levels() reads such a `roles` as {}, so the dispatch hook and preflight check 5 ask this first (R0.1 S6 #4).
    The caller names the binding file before it: "the binding <path> " + this."""
    if isinstance(binding, dict) and "roles" in binding and not isinstance(binding["roles"], dict):
        return "has a `roles` that is not an object"
    return None


def providers(entry):
    """A binding entry is an agent name, a list of names, or the table form {"providers": [...]}
    (which may also set a model); a table entry is {"providers": [...]}.
    Anything else names no agent (a string `providers` is not read character by character)."""
    if isinstance(entry, dict):
        entry = entry.get("providers")
    elif isinstance(entry, str):
        return [entry]
    return [p for p in entry if isinstance(p, str)] if isinstance(entry, list) else []


def locate(field, path, log=None, timeout=RESOLVE_TIMEOUT, env=os.environ, owner=False):
    """(the locator's `field` for the project of the repo at path, or None when it has no team; problem or
    None). The locator runs as its own process, so a slow git is cut at timeout. problem says why the project
    cannot be known: the locator cannot be run, did not answer within timeout, or timeout left it no time at
    all, or the project needs setup (the locator's own message); the reason also goes to log. env: a lookup
    for a path a brief names passes one without CLAUDE_PROJECT_DIR, so that path's own repo answers. owner: a path
    in a project's records worktree answers for that project (the locator's --owner)."""
    p = Path(path).expanduser()
    if not p.is_absolute():
        return None, None
    # git needs a folder that exists: a record folder named before it is made is in its nearest parent's repo
    while not p.is_dir() and p != p.parent:
        p = p.parent
    cmd = f"{LOCATOR} {'--owner ' if owner else ''}{field} {p}"
    if timeout <= 0:
        why = f"the project locator `{cmd}` was not run: no time was left before the deadline"
        if log:
            log(f"SKIP binding level: {why}")
        return None, why
    try:
        proc = subprocess.Popen([sys.executable, str(LOCATOR), *(["--owner"] if owner else []), field, str(p)],
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=dict(env),
                                start_new_session=True)
        try:
            out, err = proc.communicate(timeout=timeout)
        except subprocess.TimeoutExpired as e:
            # kill the whole group: a child left holding the pipe would block the read
            os.killpg(proc.pid, signal.SIGKILL)
            proc.communicate()
            if log:
                log(f"SKIP binding level: cannot locate the project for {path} ({e!r})")
            return None, f"the project locator `{cmd}` did not answer within {timeout:.1f} s"
    except (OSError, subprocess.SubprocessError, ValueError) as e:
        if log:
            log(f"SKIP binding level: cannot locate the project for {path} ({e!r})")
        return None, f"the project locator `{LOCATOR}` cannot be run ({e})"
    if proc.returncode == locator.NO_TEAM:
        return None, None
    if proc.returncode == locator.SETUP_NEEDED:
        return None, SetupProblem(err.strip())
    if proc.returncode or not out.strip():
        why = f"the project locator `{cmd}` cannot be run (exit {proc.returncode}: {err.strip()[-300:]})"
        if log:
            log(f"SKIP binding level: {why}")
        return None, why
    return out.strip(), None


def load_binding(path, log=None):
    """The binding for the repo at path, or {} when there is none or it cannot be read (read_binding
    tells the two apart)."""
    return read_binding(path, log)[0]


def read_binding(path, log=None, timeout=RESOLVE_TIMEOUT, env=os.environ, owner=False, found=None):
    """(binding, problem) for the repo at path. ({}, None): there is no binding (the locator finds no team
    there). ({}, problem): there may be one, and it cannot be read; problem names the cause and what to fix:
    the locator cannot be run or did not answer in time, the project needs setup, or binding.json does not
    parse, is not a JSON object, cannot be read or is a dangling symlink. found: a list, given the binding file's
    path when the locator names one (the stop hook reads its gate list in the repository that holds it, 0.18.3)."""
    where, why = locate("binding", path, log, timeout, env, owner)
    if found is not None and where:
        found.append(where)
    if why or not where:
        return {}, why
    bpath = Path(where)
    try:
        b = json.loads(bpath.read_text())
    except FileNotFoundError:
        if bpath.is_symlink():
            return {}, f"the binding {bpath} is a symlink to {os.readlink(bpath)}, which does not exist: fix the link"
        return {}, None
    except (OSError, ValueError) as e:
        return {}, f"the binding {bpath} cannot be read ({e}): fix that file (team-preflight.py names what is wrong)"
    if not isinstance(b, dict):
        return {}, f"the binding {bpath} is not a JSON object: fix that file"
    return b, None


def shipped_table():
    """The shipped table. Before the move-2 swap the new one waits beside the live one as
    agent-roles.next.json; preflight reads it so it agrees with the hook after the swap."""
    nxt = HERE / "agent-roles.next.json"
    return nxt if nxt.is_file() else HERE / "agent-roles.json"


def personal_table():
    return locator.machine_dir() / "agent-roles.json"


def levels(binding):
    """The three resolution levels, in order, as (label, table)."""
    roles = binding.get("roles") if isinstance(binding, dict) else None
    shipped = shipped_table()
    return [("binding roles", roles if isinstance(roles, dict) else {}),
            ("personal agent-roles.json", table_roles(personal_table())),
            (f"runtime/{shipped.name}", table_roles(shipped))]


def resolve(spec, lvls, have):
    """Resolve `<job>:<role>` or `<role>`.

    Returns {agent, where, key, skipped, fallback, entry}: agent is None when the session does it;
    skipped lists (where, key, providers) for each level passed over; fallback is None,
    "general-purpose" or "session". entry is the dispatched role's own table entry (first in
    level order, job-qualified key first), whatever level matched. agent-roles.py reads it only to
    know the role has an entry: a resolved agent that no table lists as a provider takes the first
    text model in the tables (table_model, BK57), not this entry's alone."""
    job, _, role = spec.rpartition(":")
    keys = [f"{job}:{role}", role] if job else [role]
    res = {"agent": None, "where": None, "key": None, "skipped": [], "fallback": None,
           "entry": next((t[k] for _, t in lvls for k in keys if isinstance(t.get(k), dict)), None)}
    for where, table in lvls:
        for key in keys:
            if key not in table:
                continue
            provs = providers(table[key])
            pick = next((p for p in provs if p in have), None)
            if pick:
                res.update(agent=pick, where=where, key=key)
                return res
            if provs:
                res["skipped"].append((where, key, provs))
    if role in REVIEW_ROLES:
        res.update(agent=REVIEW_FALLBACK, fallback=REVIEW_FALLBACK)
    else:
        res["fallback"] = "session"
    return res


def renamed_hint(st):
    """For a subagent_type that names an agent from before R0.1 in bakehouse's own namespaces, `bakehouse:<old>`
    or a `role:` spec whose role part is `<old>` (`role:<old>`, `role:<job>:<old>`), the sentence that gives its
    new name; None for any other subagent_type. A bare `<old>` or another plugin's `<plugin>:<old>` may be someone's
    own agent, so it gets None."""
    if st.startswith("role:"):
        old = st[len("role:"):].rpartition(":")[2]  # the role part, as resolve() reads a spec
    elif st.startswith("bakehouse:"):
        old = st[len("bakehouse:"):]
    else:
        return None
    new = RENAMED.get(old)
    if not new:
        return None
    return (f"`{old}` is the agent's name from before R0.1: it was renamed to `{new}`. Dispatch role:<job>:{new} "
            f"(for example role:refactor:{new}), or the agent bakehouse:{new}")


def known_role(spec, lvls):
    job, _, role = spec.rpartition(":")
    keys = [f"{job}:{role}", role] if job else [role]
    return any(k in table for _, table in lvls for k in keys)


def is_agent(agent_type, name, users=frozenset):
    """True when agent_type is the agent `name`: a plugin agent may be reported with or without its plugin prefix.
    A bare name is the plugin's agent only when no user or project agent has that name; else it is that agent of
    the user's own (R0.1 S6 #2). users: a function giving those names (user_agents), called only when a bare name
    matches a plugin agent's, so a dispatch that needs no such answer runs no git for it."""
    return agent_type == name or (name.split(":")[-1] == agent_type and agent_type not in users())


def role_of(agent_type, tables, users=frozenset):
    """(role name, entry) of the first table entry listing agent_type as a provider (is_agent, with users)."""
    if not agent_type:
        return None, None
    for table in tables:
        for name, r in table.items():
            if not isinstance(r, dict):
                continue
            for p in providers(r):
                if is_agent(agent_type, p, users):
                    return name, r
    return None, None


def binding_applies(e, picked):
    """BK56: the owner's ruling (d20261218-a7b267), the one test of it, for the role: path, its fallback and the plain
    path: a binding roles entry e sets the model and prompt_append only when picked (the caller found the agent that
    runs among e's own providers) or when e is model-only: it has no "providers" key, or an empty list. Any other
    "providers" (a string, a number, a list naming no agent that runs) sets nothing."""
    return isinstance(e, dict) and (picked or e.get("providers", []) == [])


def binding_entry(spec, res, binding):
    """BK56: the binding roles entry whose model and prompt_append a role: dispatch of spec takes, or None. Keys as
    resolve() reads them, `<job>:<role>` first. An entry applies only when resolve picked its own provider (res is
    resolve's result), or when it names no providers (a model-only entry): an entry whose providers are all
    uninstalled sets nothing for the agent that runs instead (the owner's ruling, d20261218-a7b267)."""
    roles = binding.get("roles") if isinstance(binding, dict) else None
    if not isinstance(roles, dict):
        return None
    job, _, role = spec.rpartition(":")
    for key in ([f"{job}:{role}", role] if job else [role]):
        e = roles.get(key)
        if binding_applies(e, res["where"] == "binding roles" and res["key"] == key):
            return e
    return None


def table_model(spec, lvls):
    """BK57: the model the fallback takes from the personal and shipped tables (lvls, resolve()'s levels without the
    binding): the first model that is text, read entry by entry in resolve()'s order (each table in turn, the
    `<job>:<role>` key first), so an entry with no model, or a model that is not text, leaves the next one's."""
    job, _, role = spec.rpartition(":")
    keys = [f"{job}:{role}", role] if job else [role]
    for _, table in lvls:
        for key in keys:
            e = table.get(key)
            m = e.get("model") if isinstance(e, dict) else None
            if isinstance(m, str) and m:
                return m
    return None


def table_entries(spec, lvls):
    """BK76: the entries table_model reads, in its order (each table in turn, the `<job>:<role>` key first), as
    (where, key, entry): the hook reads a fallback's model and effort from them, each field on its own."""
    job, _, role = spec.rpartition(":")
    keys = [f"{job}:{role}", role] if job else [role]
    return [(where, key, table[key]) for where, table in lvls for key in keys if isinstance(table.get(key), dict)]


def ignored_values(lvls):
    """BK76: (where, key, field, value) for every `model` and `effort` in the tables of lvls (levels()) that is text
    and is not a value (a ladder word or a `pm` form: role_levels.is_value), in the tables' order. A dispatch ignores
    such a value for its key (agent-roles.py role_levels_for, by the same test); preflight check 5 and the view name
    each one. role_levels is imported here, so that this module still loads without it."""
    import role_levels
    return [(where, key, field, e[field]) for where, table in lvls for key, e in table.items() if isinstance(e, dict)
            for field, ladder in (("model", role_levels.MODELS), ("effort", role_levels.EFFORTS))
            if isinstance(e.get(field), str) and e[field] and not role_levels.is_value(e[field], ladder)]


def table_file(where, bpath):
    """BK76: the file a level of levels() is read from, as a message names it; bpath: the binding file."""
    if where == "binding roles":
        return f"the binding {bpath}"
    return str(shipped_table() if where.startswith("runtime/") else personal_table())


def not_a_value(file, key, field, value):
    """BK76: how an ignored value is named, by its file, key and value: one text for the dispatch's message,
    preflight check 5 and the view."""
    return (f"{file} role '{key}' has `{field}` \"{value}\", which is neither a ladder word nor a `pm` form (`pm`, "
            "`pm-N`, `pm+N`), so it is ignored")


def role_chain(spec, binding, have, users=frozenset):
    """BK76: (resolve()'s result, the entries a `role:` dispatch of spec reads its model and effort from), the
    entries in the order of winners as (where, key, entry), for the view (bakehouse_roles.py). Built with the
    functions the dispatch hook's `role:` path calls, in its order: resolve picks the agent; binding_entry gives the
    binding's own entry under the ruling; then the entry of the first table that lists the agent (role_of), or, for an
    agent no table lists, the dispatched role's entries (table_entries). No agent: no entries (the hook refuses).
    shortcut: the hook builds its chain inside pre_tool_use and does not call this (moving that choice out of the
    hook is not BK76's); test_bk76_roles_view.py holds the two to the same answer; upgrade when that refactor is
    done, by having the hook call this."""
    lvls = levels(binding)
    res = resolve(spec, lvls, have)
    if not res["agent"]:
        return res, []
    own = binding_entry(spec, res, binding)
    rname, r = role_of(res["agent"], [t for _, t in lvls[1:]], users)
    if r:
        chain = [(next(where for where, t in lvls[1:] if any(e is r for e in t.values())), rname, r)]
    else:
        chain = table_entries(spec, lvls[1:])
    return res, ([("binding roles", spec, own)] if own else []) + chain
