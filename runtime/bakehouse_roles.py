"""`bakehouse roles` (BK76): each role's model and effort for a base, with the entry and the file each one came from.
Standard library only. Run through bin/bakehouse. The view writes nothing; the three moves (BK87) write the project's
held levels file and nothing else.

  bakehouse roles [--pm-model M] [--pm-effort E] [--json]
  bakehouse roles normal [--as <model> <effort>]
  bakehouse roles set <role> [--model <value>] [--effort <value>] | --clear
  bakehouse roles follow

The base is the model and the effort of the session that dispatches. Outside a hook there is no hook input, so the
default base is the last one a dispatch on this machine read (pm-base.json in the machine folder), printed with its
age, its cwd and each value's source. With no such file it is opus at high, said as the default. A base held for the
project's team (BK87) is the default base in its place. --pm-model and --pm-effort give another base: a ladder word
each, checked here before the formula reads it.

A printed view: it holds no rule of its own. Each fact has one owner, and this module only prints it:
  - the base: pm_base.last (the adapter the dispatch hook reads the base through);
  - what is held for the team, and each move on it: team_levels, the module the dispatch hook reads it through;
  - the entries a `role:` dispatch of a role reads, in the order of winners: team_roles.role_chain;
  - the model and effort those entries give for the base, and the values ignored on the way: role_levels.read_chain,
    the function the dispatch hook calls;
  - every value in the tables that is no value: team_roles.ignored_values, named as preflight check 5 names it.
It shows a `role:` dispatch from the working folder. A plain dispatch of a listed agent reads that agent's own entry
(on that path a personal entry is the only table read), and `[model-approved]` keeps what was typed.
"""
import argparse
import datetime
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

# what Claude Code does with each variable when it is set (its documentation, read 26 Dec 2026)
ENV = {"CLAUDE_CODE_EFFORT_LEVEL": "Claude Code uses it over the effort a dispatch sets, so no agent gets the effort "
                                   "printed here",
       "CLAUDE_CODE_SUBAGENT_MODEL": "Claude Code uses it for an agent whose dispatch and agent file set no model; a "
                                     "role with a model printed here is not changed by it"}
FIELDS = ("model", "effort")
MOVES = {"normal": "Hold the team's base, and clear what was set on single roles.",
         "set": "Give one role a model or an effort of its own.",
         "follow": "Hold nothing: the team follows the PM's session again."}
WAIT = 3  # seconds a bare `normal` waits for its own call's row (BK87 expected 3)


def age(time, now):
    """How long before now the ISO time was, in words; None when time does not read."""
    try:
        s = (now - datetime.datetime.fromisoformat(time)).total_seconds()
    except (TypeError, ValueError):
        return None
    for unit, size in (("day", 86400), ("hour", 3600), ("minute", 60)):
        if s >= size:
            return f"{int(s // size)} {unit}{'s' if s >= 2 * size else ''} ago"
    return "under a minute ago"


def base_of(pm_model, pm_effort, kept, held=None):
    """The base the view resolves for, with each value's source: the flag, else the base held for the team (held:
    the state's `base`), else the last-base file (kept: pm_base.last's answer), else the default."""
    import pm_base
    import team_levels
    given = dict(zip(FIELDS, (pm_model, pm_effort)))
    out = {}
    for field, default in zip(FIELDS, pm_base.DEFAULT):
        if given[field]:
            out[field], out[f"{field}Source"] = given[field], f"--pm-{field}"
        elif held:
            out[field], out[f"{field}Source"] = held[field], team_levels.HELD
        elif kept:
            out[field], out[f"{field}Source"] = kept[field], pm_base.FILE
        else:
            out[field], out[f"{field}Source"] = default, "default"
    return out


def base_lines(base, kept, file, now):
    """The base as printed: one line, and a second when it is lowered."""
    import role_levels
    said = f"base: {base['model']} at {base['effort']}"
    flags = [f for f in FIELDS if base[f"{f}Source"].startswith("--")]
    if flags:
        said += f" ({' and '.join(f'{f} from --pm-{f}' for f in flags)})"
    held = [f for f in FIELDS if base[f"{f}Source"] == "held"]  # team_levels.HELD
    if held:
        said += f"; {' and '.join(held)} from the held base"
    elif kept and len(flags) < len(FIELDS):
        own = [f for f in FIELDS if f not in flags]
        said += (f"; {' and '.join(own)} from {file}, the last base a dispatch read: {age(kept.get('time'), now)} "
                 f"({kept.get('time')}) in {kept.get('cwd')}; "
                 + ", ".join(f"{f} from {kept.get(f + 'Source')}" for f in own)
                 + (f" ({kept['id']})" if "model" in own and kept.get("id") else ""))
    elif not kept and len(flags) < len(FIELDS):
        own = [f for f in FIELDS if f not in flags]
        # the re-check's G3: pm_base.last gives None for a file that is absent and for one that holds no base (torn,
        # or off the ladders): the view asks which, so that a file that is there is never said to be missing
        why = (f"{file} is there and cannot be read as a base (the next dispatch writes it again)"
               if os.path.lexists(file) else f"no dispatch has been read on this machine (no {file})")
        said += f"; {' and '.join(own)}: the default, because {why}"
    out = [said]
    low = role_levels.lowered((base["model"], base["effort"]))
    if low:
        out.append(f"this base is lowered: its {' and its '.join(low)} {'are' if len(low) > 1 else 'is'} below "
                   f"{' at '.join(role_levels.FULL)}, and every role that follows the base is lowered with it")
    return out


def rows(base, binding, bfile, cwd, root=None, state=None, held_file=None):
    """One row a role, for every role key the three tables hold (the shipped table's first, in its order): the agent a
    `role:` dispatch from cwd resolves to, the model and effort its entries give for base, and where each came
    from. root: the plugin folder of the launcher that runs this. Its agents count as installed, as the running
    plugin's own do in a hook (team_roles.own_agents: a hook that runs is proof its plugin is switched on, and so is
    its launcher); a shell has no CLAUDE_PLUGIN_ROOT to say so. state: what is held for the team, whose settings of
    a role go before its entries, as at a dispatch; held_file: the file they are named from."""
    import role_levels
    import team_levels
    import team_roles
    have = team_roles.installed_agents(str(cwd))
    if root:
        have |= team_roles.own_agents({"CLAUDE_PLUGIN_ROOT": str(root)})
    lvls = team_roles.levels(binding)

    def users():
        return team_roles.user_agents(team_roles.project_top(str(cwd)))

    out = []
    for role in dict.fromkeys(k for _, table in reversed(lvls) for k in table):
        res, chain = team_roles.role_chain(role, binding, have, users)
        if res["agent"]:
            chain = [*team_levels.entries(state, role), *chain]
        lv = role_levels.read_chain((base["model"], base["effort"]), chain)
        out.append({"role": role, "agent": res["agent"], "fallback": res["fallback"],
                    "model": lv["model"], "effort": lv["effort"],
                    "from": {f: {"file": held_file if where == team_levels.WHERE else
                                 team_roles.table_file(where, bfile), "key": key, "value": v}
                             for f, (where, key, v) in lv["from"].items()}})
    return out


def row_line(r, held_file=None):
    if not r["agent"]:
        return f"{r['role']}: no installed agent fills it here, so a `role:` dispatch of it is refused"
    got = " and ".join(f"{f} {r[f]}" if r[f] else f"no {f} (left as dispatched)" for f in FIELDS)
    src = r["from"]
    if len(src) == 2 and src["model"]["file"] == src["effort"]["file"]:
        came = f"model `{src['model']['value']}` and effort `{src['effort']['value']}` in {src['model']['file']}"
    else:
        came = "; ".join(f"{f} `{src[f]['value']}` in {src[f]['file']}" for f in FIELDS if f in src)
    agent = f"{r['agent']} (the fallback: no level names an installed agent)" if r["fallback"] else r["agent"]
    other = sorted({v["key"] for v in src.values() if v["key"] != r["role"] and v["file"] != held_file})
    if other:  # as at a dispatch: the values are those of the first entry that lists the agent
        came += f" (key '{other[0]}', the first entry that lists {r['agent']})"
    return f"{r['role']}: {got}; agent {agent}" + (f"; {came}" if came else "; no entry sets either")


def own_settings(state):
    """The roles set on their own, as one text: "reviewer (model opus, effort medium), engineer (effort low)"; "" with
    none. The view and the session start print it."""
    return ", ".join(f"{role} ({', '.join(f'{f} {e[f]}' for f in FIELDS if f in e)})"
                     for role, e in state["roles"].items())


def held_line(state, kept, now):
    """The view's first line when something is held (BK87 expected 9). kept: pm_base.last's answer."""
    base = state.get("base")
    held = f"{base['model']} at {base['effort']}, set {base['time']}" if base else "no base"
    last = (f"{kept['model']} at {kept['effort']}, {age(kept.get('time'), now)} ({kept.get('time')}) in "
            f"{kept.get('cwd')}" if kept else "none on this machine")
    return (f"held for this project's team: {held}; the last level a dispatch of the PM's session was read at: {last}; "
            f"set on their own: {own_settings(state) or 'none'}")


def fixed_line(got, held_file):
    """One line that names the roles whose value is a table's fixed name, which no base moves; None with none."""
    import role_levels
    said = []
    for r in got:
        fixed = [f"{f} {r['from'][f]['value']}" for f, ladder in zip(FIELDS, (role_levels.MODELS, role_levels.EFFORTS))
                 if f in r["from"] and r["from"][f]["file"] != held_file and r["from"][f]["value"] in ladder]
        if fixed:
            said.append(f"{r['role']} ({', '.join(fixed)})")
    return f"fixed by a table, not worked out from the base: {', '.join(said)}" if said else None


def without_project_dir():
    """The environment a lookup of the cwd's project uses: without CLAUDE_PROJECT_DIR, so the cwd's own repo answers."""
    return {k: v for k, v in os.environ.items() if k != "CLAUDE_PROJECT_DIR"}


def records_at(cwd):
    """(the records folder of the project at cwd, a records worktree counting as its project, or None; why it cannot
    be found, or None). (None, None): cwd has no team."""
    import locator
    env = without_project_dir()
    try:
        project = locator.records_owner(cwd, env) or locator.find(cwd, env)
    except locator.SetupNeeded as e:
        return None, str(e)
    return (project.records, None) if project else (None, None)


def unusable(binding, why, bfile):
    """Why the role tables cannot be read, one text each; [] when they can."""
    import team_roles
    broken = [w for t in (team_roles.personal_table(), team_roles.shipped_table())
              if (w := team_roles.table_problem(t))]
    if why:
        broken.append(str(why))
    elif team_roles.binding_roles_problem(binding):
        broken.append(f"the binding {bfile} {team_roles.binding_roles_problem(binding)}")
    return broken


def refuse(why):
    print(f"bakehouse roles: {why}", file=sys.stderr)
    return 1


def blocks(line):
    """The content blocks of the message of a line of a session record (a tool call, or its result); [] with none."""
    try:
        content = json.loads(line)["message"]["content"]
    except (ValueError, KeyError, TypeError):
        return []
    return [b for b in content if isinstance(b, dict)] if isinstance(content, list) else []


def runs_the_move(block):
    """Whether block is a Bash tool call, with an id, whose command holds `roles normal`."""
    given = block.get("input")
    command = given.get("command") if isinstance(given, dict) else None
    return (block.get("type") == "tool_use" and block.get("name") == "Bash" and isinstance(block.get("id"), str)
            and isinstance(command, str) and "roles normal" in command)


def own_call(path):
    """pm_base.own_row of the last row it accepts in the session record at path, when a row of that row's message
    (the same `message.id`: each tool call of a message has its own row) holds the running call: a Bash tool call
    whose command holds `roles normal` and whose id has no `tool_result` in what was read; else None. A reply's text,
    a call that has ended and an older message count for nothing."""
    import pm_base
    try:
        with open(path, "rb") as f:
            f.seek(max(0, os.path.getsize(path) - pm_base.LAST_READ))
            lines = f.read().split(b"\n")
    except OSError:
        return None
    last = message = None
    calls = set()  # the ids of that message's calls of the move
    for line in reversed(lines):
        row = pm_base.own_row(line)
        if not row:
            continue
        mid = json.loads(line)["message"].get("id")
        if not last:
            last, message = row, mid
        elif not message or mid != message:  # with no id, a row is a message of its own
            break
        calls.update(b["id"] for b in blocks(line) if runs_the_move(b))
    if not calls:
        return None
    # a result row can stand before its call's row in the file, so every row that was read is asked
    ended = {b.get("tool_use_id") for line in lines for b in blocks(line) if b.get("type") == "tool_result"}
    return last if calls - ended else None


def call_level():
    """The level of the PM's call that runs this command: ((model, effort), the exact model id, None), else (None,
    None, why). The row may land after the command starts, so it is waited for."""
    import bakehouse_usage
    import role_levels
    path, why = bakehouse_usage.find(Path.home() / ".claude" / "projects", os.environ.get("CLAUDE_CODE_SESSION_ID"))
    if why:
        return None, None, why
    until = time.monotonic() + WAIT
    while not (row := own_call(path)):
        if time.monotonic() >= until:
            return None, None, f"the last message {path} records holds no running `roles normal` call"
        time.sleep(0.1)
    return (role_levels.family(row[0]), row[1]), row[0], None


def move(name, argv, root=None):
    """The three moves (BK87 expected 3, 4, 5): each writes the project's held file (team_levels.write), or refuses in
    one line and writes nothing."""
    import role_levels
    import team_levels
    import team_roles
    ap = argparse.ArgumentParser(prog=f"bakehouse roles {name}", description=MOVES[name])
    if name == "normal":
        ap.add_argument("--as", dest="named", nargs=2, metavar=("<model>", "<effort>"),
                        help="the base to hold (default: the level of this call of the PM's)")
    elif name == "set":
        ap.add_argument("role")
        ap.add_argument("--model", help="a ladder word or a `pm` form")
        ap.add_argument("--effort", help="a ladder word or a `pm` form")
        ap.add_argument("--clear", action="store_true", help="take the role's setting away")
    a = ap.parse_args(argv)
    cwd = Path.cwd()
    records, why = records_at(cwd)
    if not records:
        return refuse(why or f"{cwd} has no team, so no level is held for it")
    now = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    state = cleared = None
    if name == "normal":
        if a.named:
            for v, field, ladder in zip(a.named, FIELDS, (role_levels.MODELS, role_levels.EFFORTS)):
                if v not in ladder:
                    return refuse(f"\"{v}\" is not a {field}: give one of {', '.join(ladder)}")
            level, said = a.named, "as named with --as"
        else:
            level, read_from, why = call_level()
            if why:
                return refuse(f"the level of this call was not read ({why}), so nothing was written: name it with "
                              "`bakehouse roles normal --as <model> <effort>`")
            said = f"read from {read_from} (the call that ran this command)"
        before = team_levels.read(records)[0]  # a file that does not read names no setting
        cleared = before and own_settings(before)
        state = team_levels.normal(level, now)
        done = f"held: {level[0]} at {level[1]}, {said}"
    elif name == "set":
        given = {field: getattr(a, field) for field in FIELDS if getattr(a, field) is not None}
        found = []
        binding, why = team_roles.read_binding(cwd, env=without_project_dir(), owner=True, found=found)
        broken = unusable(binding, why, found[0] if found else None)
        if broken:
            return refuse(f"{broken[0]}: fix that file")
        state, why = team_levels.read(records)
        # a role that has left every table keeps its setting: --clear takes it away
        if not (any(a.role in table for _, table in team_roles.levels(binding))
                or a.clear and state and a.role in state["roles"]):
            return refuse(f"no role table holds a role '{a.role}' (`bakehouse roles` lists them)")
        for field, ladder in zip(FIELDS, (role_levels.MODELS, role_levels.EFFORTS)):
            if field in given and not role_levels.is_value(given[field], ladder):
                return refuse(f"--{field} \"{given[field]}\" is neither one of {', '.join(ladder)} nor a `pm` form "
                              "(`pm`, `pm-N`, `pm+N`)")
        if a.clear and given:
            return refuse("--clear takes no --model or --effort")
        if not (a.clear or given):
            return refuse("give --model, --effort or --clear")
        if why:
            return refuse(f"{why}: {team_levels.way_out(records)}")
        if a.clear:
            state = team_levels.clear_role(state, a.role, now)
            done = f"cleared: {a.role} has no setting of its own"
        else:
            state = team_levels.set_role(state, a.role, a.model, a.effort, now)
            done = f"set: {own_settings({'roles': {a.role: state['roles'][a.role]}})}"
    else:
        done = "nothing is held now: the team follows the PM's session again"
    try:
        team_levels.write(records, state)
    except OSError as e:
        return refuse(f"the held levels file {team_levels.file_for(records)} was not written ({e}): nothing changed")
    print(done)
    if cleared:
        print(f"cleared the settings of single roles: {cleared}")
    return main([], root) if name == "normal" else 0


def main(argv, root=None) -> int:
    if argv and argv[0] in MOVES:  # before the view's parser, which knows none of them
        return move(argv[0], argv[1:], root)
    import pm_base
    import role_levels
    import team_levels
    import team_roles
    ap = argparse.ArgumentParser(prog="bakehouse roles", description="Each role's model and effort for a base.")
    ap.add_argument("--pm-model", choices=role_levels.MODELS, help="the base's model (default: the last base read)")
    ap.add_argument("--pm-effort", choices=role_levels.EFFORTS, help="the base's effort (default: the last base read)")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    cwd = Path.cwd()
    found = []
    binding, why = team_roles.read_binding(cwd, env=without_project_dir(), found=found)
    bfile = found[0] if found else None
    broken = unusable(binding, why, bfile)
    if broken:  # as preflight check 5: a table that cannot be used is never read as one that names no role
        for w in broken:
            print(f"bakehouse roles: {w}: fix that file", file=sys.stderr)
        return 1
    kept = pm_base.last()
    state = unread = held_file = way = None
    if team_levels.any_held():  # BK87: with no held file on the computer no project is looked for
        records, _ = records_at(cwd)  # records that are not found: the binding's read above has failed already
        if records:
            state, unread = team_levels.read(records)
            held_file = str(team_levels.file_for(records))
            way = unread and team_levels.way_out(records)
    base = base_of(a.pm_model, a.pm_effort, kept, state and state.get("base"))
    got = rows(base, binding, bfile, cwd, root, state, held_file)
    if unread:  # on stderr with --json, which stays as it was
        print(f"{unread}, so nothing is held ({way})", file=sys.stderr if a.json else sys.stdout)
    ignored = [{"file": team_roles.table_file(where, bfile), "key": key, "field": field, "value": v}
               for where, key, field, v in team_roles.ignored_values(team_roles.levels(binding))]
    env = {k: os.environ[k] for k in ENV if os.environ.get(k)}
    if a.json:
        print(json.dumps({"format": 1, "base": base, "last": kept, "lastFile": str(pm_base.last_file()),
                          "binding": bfile, "env": env, "roles": got, "ignored": ignored,
                          **({"held": {"file": held_file, **state}} if state else {})}, indent=2))
        return 0
    now = datetime.datetime.now().astimezone()
    if state:
        print(held_line(state, kept, now))
    for line in base_lines(base, kept, pm_base.last_file(), now):
        print(line)
    if env:
        print("set in this shell: " + "; ".join(f"{k}={v}: {ENV[k]}" for k, v in env.items()))
    print(f"a `role:` dispatch from {cwd} ({'the binding ' + bfile if bfile else 'no binding here'}):")
    for r in got:
        print(f"  {row_line(r, held_file)}")
    fixed = state and fixed_line(got, held_file)
    if fixed:
        print(fixed)
    for i in ignored:
        print(f"ignored: {team_roles.not_a_value(i['file'], i['key'], i['field'], i['value'])} at a dispatch")
    return 0


if __name__ == "__main__":  # run directly, it would print nothing: name the command that runs it (as 0.18.30)
    print("bakehouse_roles.py is the `bakehouse roles` command: run it as bin/bakehouse roles ... "
          "(in the plugin, ${CLAUDE_PLUGIN_ROOT}/bin/bakehouse roles)", file=sys.stderr)
    sys.exit(2)
