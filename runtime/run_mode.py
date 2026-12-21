"""`bakehouse mode`: the project's running mode (fast, normal or full), set only by the owner with a decision id, and
the level each mode gives each dial. Standard library only, Python 3.9 or later (agent-roles, a hook, reads it). Run
through bin/bakehouse.

  bakehouse mode show [--repo <folder>]
  bakehouse mode set <fast|normal|full> --decision <id> [--why <text>] [--repo <folder>]

Why. The owner's ruling (2026-12-10 17:28): a project owner changes how bakehouse runs at any time, predictions off
included; a gate is lowered only through the mode, by the owner, recorded; lowering one by editing gate code stays
forbidden. Until BK39 the mode was a project hook (a machine tool, modes.py, and its guard) that no bakehouse step
read: 11 of 11 fast-mode work orders needed the owner's override to close, and close --merged could not pass one.

The floor is never a dial: the door, the decision ledger, spend waves, stop lines, a reviewer before merge, the whole
suite at merge, no push. No mode lowers any of them, and a profile that makes one a dial is refused (floor_problems).

Files.
  runtime/run-modes.json         the stock profile: each dial's levels, low to high, and each mode's level per dial.
  .team/run-modes.json           a project's own profile, merged over the stock one key by key (as
                                 .team/decision-config.json is over runtime/decision-config.json: decision.merge).
  <records>/modes/current.json   the mode in force: mode, by, decision, why, ts. Written by `set` only.
  <records>/modes/events.jsonl   append only: one switch event per `set`. `bakehouse record ledgers` commits modes/.
  A modes/profile.json the machine tool wrote is not read.

The one reader is in_force(project). A mode counts only when its current.json reads, the profile passes validate,
and its decision approves that mode (owner_answer); otherwise it is not in force, and
every gate keeps its own level (it fails closed, never open). predictions_off(project) is what close (predict-gate.py),
agent-roles and the door's event read; records-check reads the close's own record of the skip (SKIP), not the mode
now, so a record closed under fast stays judged as closed after the mode changes.

Constraints (each is why a line is where it is):
  1. The decision is checked on every read, not only by `set`: a current.json written by hand, or one whose decision
     does not approve its mode, lowers no gate (owner's ruling: a gate is lowered only by the owner, recorded).
     "Approves" is predict-gate's decision_refusal, the one rule for "the owner approved this" (BK39 review F1),
     plus: asked with --approves, that option naming the mode and no other mode, and not reversed.
  5. A project's profile may make fast lower, never normal or full below the stock profile (BK39 review F3): the
     owner who chose "normal" chose the stock's normal.
  2. Two dials change a bakehouse step: predictions "off", and engineer_tests "touched" (BK66: agent-roles refuses a
     change engineer's dispatch whose brief misses a file the binding's alwaysRunTests lists,
     dispatch:always-run-tests).
     Every other dial is printed (show, session start) for the PM and the engineer, and enforced by the people it
     names. shortcut: no step reads whole_suite, reviewer, mutants, architect, checkers or trial_cuts; give each a
     reader when one needs a machine check.
  3. The machine tool's stop_line_headroom dial is dropped: stop lines are sized natively (runtime/stop-line.py), and
     a stop line is floor, so a profile naming it is refused. Its care_uplift dial is dropped too: the door already
     holds a careLimits path at normal or above (the route), and no bakehouse step here knows a work order's paths.
  4. SKIP starts the part of a work-order-closed note that records the skip; records-check reads that prefix, so the
     two change together.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

MODES = ("fast", "normal", "full")
STOCK = HERE / "run-modes.json"
OWN = "run-modes.json"  # in the project's team folder (.team/)
MODES_DIR = "modes"  # in the records worktree
FLOOR = ("the door", "the decision ledger", "spend waves", "stop lines", "a reviewer before merge",
         "the whole suite at merge", "no push")
# a dial whose name holds one of these words names a floor item (the name lower-cased, each run of other characters
# read as "_")
FLOOR_WORDS = {"door": "the door", "decision": "the decision ledger", "ledger": "the decision ledger",
               "spend": "spend waves", "wave": "spend waves", "stop_line": "stop lines", "stopline": "stop lines",
               "push": "no push", "merge": "a reviewer before merge and the whole suite at merge"}
# the two floor items that are also dials: every level of these is a reviewer run, or the whole suite at merge at least
FLOOR_DIALS = {"reviewer": ("diff_scoped", "two_pass", "two_pass_checkers"), "whole_suite": ("merge", "every_round")}
SKIP = "predictions off by the running mode"  # starts the skip's part of a work-order-closed note (constraint 4)


class ProfileError(Exception):
    pass


def floor_problems(p) -> list:
    """Every way the profile makes a floor item a dial, as sentences (empty when it makes none)."""
    bad = []
    for d, v in (p.get("dials") or {}).items():
        name = re.sub(r"[^a-z0-9]+", "_", str(d).lower())
        hit = next((item for w, item in FLOOR_WORDS.items() if w in name), None)
        if d not in FLOOR_DIALS and (hit or "review" in name or "suite" in name):
            bad.append(f"dial {d} names a floor item ({hit or 'a reviewer before merge, the whole suite at merge'}): "
                       "the floor is never a dial")
        levels = v.get("levels") if isinstance(v, dict) else None
        if d in FLOOR_DIALS and isinstance(levels, list):
            extra = [x for x in levels if x not in FLOOR_DIALS[d]]
            if extra:
                bad.append(f"dial {d} has the level(s) {', '.join(map(str, extra))}; its levels are "
                           f"{', '.join(FLOOR_DIALS[d])} only, because {FLOOR_WORDS['merge']} are floor")
    return bad


def validate(p) -> list:
    """Every rule the profile breaks, as sentences (empty when it is sound): the modes are exactly fast, normal and
    full; each dial's levels are distinct names; every mode maps every dial to one of its levels; no floor item is a
    dial."""
    if not isinstance(p, dict):
        return ["the profile is not a JSON object"]
    dials, modes = p.get("dials"), p.get("modes")
    if not isinstance(dials, dict) or not dials:
        return ["the profile has no dials"]
    if not isinstance(modes, dict) or sorted(modes) != sorted(MODES):
        return [f"the profile's modes must be exactly {', '.join(MODES)}"]
    bad = []
    for d, v in dials.items():
        lv = v.get("levels") if isinstance(v, dict) else None
        if not isinstance(lv, list) or not lv or not all(isinstance(x, str) for x in lv) or len(set(lv)) != len(lv):
            bad.append(f"dial {d}: levels must be a non-empty list of distinct names")
    bad += floor_problems(p)
    if bad:
        return bad
    for m in MODES:
        got = modes[m].get("levels") if isinstance(modes[m], dict) else None
        if not isinstance(got, dict):
            bad.append(f"mode {m} has no levels")
            continue
        for d in dials:
            if d not in got:
                bad.append(f"mode {m} does not map dial {d}")
            elif got[d] not in dials[d]["levels"]:
                bad.append(f"mode {m}: dial {d} has no level {got[d]!r}")
        bad += [f"mode {m} maps unknown dial {d}" for d in got if d not in dials]
    return bad


def below_stock(stock, p) -> list:
    """Each dial normal or full sets below the stock profile's level for it, as sentences (constraint 5). A level is
    below when it comes earlier in the stock dial's levels (low to high), or is not one of them: the order is the
    stock's, so a project that reorders a dial's levels lowers nothing (BK39 fix2, the owner's blind review F1)."""
    bad = []
    for m in ("normal", "full"):
        for d, want in stock["modes"][m]["levels"].items():
            lv, got = stock["dials"][d]["levels"], p["modes"][m]["levels"].get(d)
            if want not in lv or got not in lv or lv.index(got) < lv.index(want):
                bad.append(f"mode {m}: dial {d} is {got}, below the stock profile's {want}; a project's profile may "
                           "lower fast only")
    return bad


def load_profile(project) -> dict:
    """The stock profile with the project's .team/run-modes.json merged over it; ProfileError when either cannot be
    read or the result breaks a rule."""
    import decision  # lazy: decision.py is read only when a profile is
    try:
        stock = p = json.loads(STOCK.read_text(encoding="utf-8"))
        own = Path(project.team) / OWN if project is not None else None
        if own is not None and own.exists():
            over = json.loads(own.read_text(encoding="utf-8"))
            if not isinstance(over, dict):
                raise ValueError(f"{own} is not a JSON object")
            p = decision.merge(p, over)
    except (OSError, ValueError) as e:  # json.JSONDecodeError is a ValueError
        raise ProfileError(f"the profile cannot be read: {e}")
    bad = validate(p) or below_stock(stock, p)
    if bad:
        raise ProfileError("the profile is refused: " + "; ".join(bad))
    return p


_GATE = None


def gate():
    """predict-gate.py as a module, loaded once (its name has a hyphen), as records-check and agent-roles load it."""
    global _GATE
    if _GATE is None:
        import importlib.util
        spec = importlib.util.spec_from_file_location("predict_gate", HERE / "predict-gate.py")
        _GATE = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(_GATE)
    return _GATE


def owner_answer(project, did, mode) -> str | None:
    """Why decision did does not approve running mode `mode`, or None when it does (constraint 1): in the decision
    ledger, not decided autonomously, asked with --approves and that option naming the mode and no other, predict-gate's
    decision_refusal passes (the latest answer chose the approving option; not assumed, not backfilled), and its
    latest outcome is not reversed."""
    import decision
    if not isinstance(did, str) or not did.strip():
        return "no decision id: a mode is the owner's decision; ask it in the decision ledger, then give its id"
    did = did.strip()
    decided = decision.decisions(project)[0]
    d = decided.get(did)
    if not d:
        return f"decision {did} is not in the decision ledger ({project.decisions_ledger})"
    ask = d["ask"]
    if ask.get("autonomous"):
        return f"decision {did} was decided autonomously; a mode needs the owner's answer"
    if not ask.get("approves"):
        return (f"decision {did} was asked without --approves; a mode needs a decision asked with --approves <the "
                f"option that sets {mode}>")
    named = [m for m in MODES if re.search(rf"\b{m}\b", decision.norm(ask["approves"]))]
    if mode not in named:
        return f"decision {did}: its approving option {ask['approves']!r} does not name the mode {mode}"
    if len(named) > 1:  # "stay normal, not fast" approves neither (BK39 fix2, the owner's blind review NOTE)
        return (f"decision {did}: its approving option {ask['approves']!r} names more than one mode "
                f"({', '.join(named)}); a mode needs an option that names it alone")
    why = gate().decision_refusal(decided, did, ask.get("task"), None, before="now")
    if why:
        return why
    if decision.reversed_(d):
        return f"decision {did} was reversed (its latest outcome)"
    return None


def current_file(project) -> Path:
    return Path(project.records) / MODES_DIR / "current.json"


def in_force(project) -> tuple[dict | None, str | None]:
    """(the mode in force, None), or (None, why not), or (None, None) when no mode is set. The mode: its current.json
    fields and "levels", the level per dial. Never raises: a mode that cannot be read is not in force."""
    f = None
    try:
        f = current_file(project)
        if not f.exists():
            return None, None
        cur = json.loads(f.read_text(encoding="utf-8"))
        if not isinstance(cur, dict) or cur.get("mode") not in MODES:
            return None, f"{f} names no mode of {', '.join(MODES)}"
        p = load_profile(project)
        why = owner_answer(project, cur.get("decision"), cur["mode"])
        if why:
            return None, why
    except ProfileError as e:
        return None, str(e)
    except Exception as e:  # noqa: BLE001 - a mode that cannot be read lowers nothing
        return None, f"cannot read the running mode ({f}): {e}"
    return dict(cur, levels=dict(p["modes"][cur["mode"]]["levels"])), None


def predictions_off(project) -> tuple[dict | None, str | None]:
    """(the mode in force, None) when its predictions dial is off; else (None, why the mode is not in force, or
    None)."""
    m, why = in_force(project)
    return (m if m and m["levels"].get("predictions") == "off" else None), why


def named(m) -> str:
    """The mode and its decision, as a note names them."""
    return f"{m['mode']} (decision {m.get('decision')})"


def line(project) -> str | None:
    """One line: the mode in force, its decision and every dial's level; why a mode written is not in force; or None
    when no mode is set."""
    m, why = in_force(project)
    if why:
        return (f"Running mode: not in force ({why}); every gate keeps its own level. The owner sets one: "
                "bakehouse mode set <fast|normal|full> --decision <id>")
    if not m:
        return None
    dials = ", ".join(f"{d} {lv}" for d, lv in m["levels"].items())
    return (f"Running mode: {m['mode']} (set by {m.get('by')}, decision {m.get('decision')}, {m.get('ts')}): {dials}. "
            f"Never a dial: {', '.join(FLOOR)}.")


def cmd_show(a, project) -> int:
    print(line(project) or "Running mode: not set; every gate keeps its own level. The owner sets one: "
          "bakehouse mode set <fast|normal|full> --decision <id>")
    return 0


def cmd_set(a, project) -> int:
    try:
        load_profile(project)
    except ProfileError as e:
        print(f"bakehouse mode: refused: {e}", file=sys.stderr)
        return 1
    why = owner_answer(project, a.decision, a.mode)
    if why:
        print(f"bakehouse mode: refused: {why}. A mode switch is the owner's decision: ask it in the decision ledger "
              "(decision.sh ask), record the owner's answer, then give its id with --decision <id>.", file=sys.stderr)
        return 1
    d = Path(project.records) / MODES_DIR
    old = None
    try:
        if (d / "current.json").exists():
            old = json.loads((d / "current.json").read_text(encoding="utf-8")).get("mode")
    except (OSError, ValueError, AttributeError):
        old = None
    ts = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    row = {"ts": ts, "event": "switch", "from": old, "to": a.mode, "by": "owner", "decision": a.decision.strip(),
           "why": (a.why or "").strip()}
    d.mkdir(parents=True, exist_ok=True)
    with open(d / "events.jsonl", "a", encoding="utf-8") as fh:
        fh.write(json.dumps(row) + "\n")
    tmp = d / "current.json.tmp"
    tmp.write_text(json.dumps({"mode": a.mode, "by": "owner", "decision": row["decision"], "why": row["why"],
                               "ts": ts}, indent=1) + "\n", encoding="utf-8")
    os.replace(tmp, d / "current.json")
    print(f"bakehouse mode: {old or 'not set'} -> {a.mode} (decision {row['decision']}). Commit it: bakehouse record "
          "ledgers -m <message>")
    return 0


def main(argv, root=None) -> int:
    import locator
    ap = argparse.ArgumentParser(prog="bakehouse mode", description="The project's running mode and its dials.")
    repo = argparse.ArgumentParser(add_help=False)
    repo.add_argument("--repo", help="a folder in the project (default: the working folder)")
    s = ap.add_subparsers(dest="cmd", required=True)
    s.add_parser("show", parents=[repo]).set_defaults(fn=cmd_show)
    st = s.add_parser("set", parents=[repo])
    st.add_argument("mode", choices=MODES)
    st.add_argument("--decision", required=True)
    st.add_argument("--why")
    st.set_defaults(fn=cmd_set)
    a = ap.parse_args(argv)
    folder = a.repo or Path.cwd()
    try:
        project = locator.find(folder, {k: v for k, v in os.environ.items() if k != "CLAUDE_PROJECT_DIR"})
    except locator.SetupNeeded as e:
        print(f"bakehouse: {e}", file=sys.stderr)
        return locator.SETUP_NEEDED
    if project is None:
        print(f"bakehouse mode: {folder}: no team here (no .team/binding.json)", file=sys.stderr)
        return locator.NO_TEAM
    return a.fn(a, project)


if __name__ == "__main__":  # run directly: name the command that runs it, as bakehouse_door.py does
    print("run_mode.py is the `bakehouse mode` command: run it as bin/bakehouse mode ...", file=sys.stderr)
    sys.exit(2)
