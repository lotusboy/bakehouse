"""`bakehouse roles` (BK76): each role's model and effort for a base, with the entry and the file each one came from.
Standard library only. Run through bin/bakehouse. It writes nothing.

  bakehouse roles [--pm-model M] [--pm-effort E] [--json]

The base is the model and the effort of the session that dispatches. Outside a hook there is no hook input, so the
default base is the last one a dispatch on this machine read (pm-base.json in the machine folder), printed with its
age, its cwd and each value's source. With no such file it is opus at high, said as the default. --pm-model and
--pm-effort give another base: a ladder word each, checked here before the formula reads it.

A printed view: it holds no rule of its own. Each fact has one owner, and this module only prints it:
  - the base: pm_base.last (the adapter the dispatch hook reads the base through);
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
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

# what Claude Code does with each variable when it is set (its documentation, read 26 Dec 2026)
ENV = {"CLAUDE_CODE_EFFORT_LEVEL": "Claude Code uses it over the effort a dispatch sets, so no agent gets the effort "
                                   "printed here",
       "CLAUDE_CODE_SUBAGENT_MODEL": "Claude Code uses it for an agent whose dispatch and agent file set no model; a "
                                     "role with a model printed here is not changed by it"}
FIELDS = ("model", "effort")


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


def base_of(pm_model, pm_effort, kept):
    """The base the view resolves for, with each value's source: the flag, else the last-base file (kept:
    pm_base.last's answer), else the default."""
    import pm_base
    given = dict(zip(FIELDS, (pm_model, pm_effort)))
    out = {}
    for field, default in zip(FIELDS, pm_base.DEFAULT):
        if given[field]:
            out[field], out[f"{field}Source"] = given[field], f"--pm-{field}"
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
    if kept and len(flags) < len(FIELDS):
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


def rows(base, binding, bfile, cwd, root=None):
    """One row a role, for every role key the three tables hold (the shipped table's first, in its order): the agent a
    `role:` dispatch from cwd resolves to, the model and effort its entries give for base, and where each came
    from. root: the plugin folder of the launcher that runs this. Its agents count as installed, as the running
    plugin's own do in a hook (team_roles.own_agents: a hook that runs is proof its plugin is switched on, and so is
    its launcher); a shell has no CLAUDE_PLUGIN_ROOT to say so."""
    import role_levels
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
        lv = role_levels.read_chain((base["model"], base["effort"]), chain)
        out.append({"role": role, "agent": res["agent"], "fallback": res["fallback"],
                    "model": lv["model"], "effort": lv["effort"],
                    "from": {f: {"file": team_roles.table_file(where, bfile), "key": key, "value": v}
                             for f, (where, key, v) in lv["from"].items()}})
    return out


def row_line(r):
    if not r["agent"]:
        return f"{r['role']}: no installed agent fills it here, so a `role:` dispatch of it is refused"
    got = " and ".join(f"{f} {r[f]}" if r[f] else f"no {f} (left as dispatched)" for f in FIELDS)
    src = r["from"]
    if len(src) == 2 and src["model"]["file"] == src["effort"]["file"]:
        came = f"model `{src['model']['value']}` and effort `{src['effort']['value']}` in {src['model']['file']}"
    else:
        came = "; ".join(f"{f} `{src[f]['value']}` in {src[f]['file']}" for f in FIELDS if f in src)
    agent = f"{r['agent']} (the fallback: no level names an installed agent)" if r["fallback"] else r["agent"]
    other = sorted({v["key"] for v in src.values() if v["key"] != r["role"]})
    if other:  # as at a dispatch: the values are those of the first entry that lists the agent
        came += f" (key '{other[0]}', the first entry that lists {r['agent']})"
    return f"{r['role']}: {got}; agent {agent}" + (f"; {came}" if came else "; no entry sets either")


def main(argv, root=None) -> int:
    import pm_base
    import role_levels
    import team_roles
    ap = argparse.ArgumentParser(prog="bakehouse roles", description="Each role's model and effort for a base.")
    ap.add_argument("--pm-model", choices=role_levels.MODELS, help="the base's model (default: the last base read)")
    ap.add_argument("--pm-effort", choices=role_levels.EFFORTS, help="the base's effort (default: the last base read)")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    cwd = Path.cwd()
    found = []
    binding, why = team_roles.read_binding(
        cwd, env={k: v for k, v in os.environ.items() if k != "CLAUDE_PROJECT_DIR"}, found=found)
    bfile = found[0] if found else None
    broken = [w for t in (team_roles.personal_table(), team_roles.shipped_table())
              if (w := team_roles.table_problem(t))]
    if why:
        broken.append(str(why))
    elif team_roles.binding_roles_problem(binding):
        broken.append(f"the binding {bfile} {team_roles.binding_roles_problem(binding)}")
    if broken:  # as preflight check 5: a table that cannot be used is never read as one that names no role
        for w in broken:
            print(f"bakehouse roles: {w}: fix that file", file=sys.stderr)
        return 1
    kept = pm_base.last()
    base = base_of(a.pm_model, a.pm_effort, kept)
    got = rows(base, binding, bfile, cwd, root)
    ignored = [{"file": team_roles.table_file(where, bfile), "key": key, "field": field, "value": v}
               for where, key, field, v in team_roles.ignored_values(team_roles.levels(binding))]
    env = {k: os.environ[k] for k in ENV if os.environ.get(k)}
    if a.json:
        print(json.dumps({"format": 1, "base": base, "last": kept, "lastFile": str(pm_base.last_file()),
                          "binding": bfile, "env": env, "roles": got, "ignored": ignored}, indent=2))
        return 0
    for line in base_lines(base, kept, pm_base.last_file(), datetime.datetime.now().astimezone()):
        print(line)
    if env:
        print("set in this shell: " + "; ".join(f"{k}={v}: {ENV[k]}" for k, v in env.items()))
    print(f"a `role:` dispatch from {cwd} ({'the binding ' + bfile if bfile else 'no binding here'}):")
    for r in got:
        print(f"  {row_line(r)}")
    for i in ignored:
        print(f"ignored: {team_roles.not_a_value(i['file'], i['key'], i['field'], i['value'])} at a dispatch")
    return 0


if __name__ == "__main__":  # run directly, it would print nothing: name the command that runs it (as 0.18.30)
    print("bakehouse_roles.py is the `bakehouse roles` command: run it as bin/bakehouse roles ... "
          "(in the plugin, ${CLAUDE_PLUGIN_ROOT}/bin/bakehouse roles)", file=sys.stderr)
    sys.exit(2)
