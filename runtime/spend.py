#!/usr/bin/env python3
"""Measured spend: the token count the harness reported for each agent, grouped into waves with a
ceiling. Pure computation; no AI. Called through runtime/spend.sh.

Why it exists: an agent's own report of its token use was off by up to 2x (2026-10-10). The figure
the harness puts in the completion notification (`subagent_tokens`) is the measured one, so that is
the figure recorded here, and `source` says when a row is anything less.

Ledger: <records>/spend/ledger.jsonl, append-only, a sibling of decisions/ledger.jsonl. It is not
the ops ledger, because a wave can run in any project, owned repo or not. The project is found by
runtime/locator.py.
Event kinds:
  wave-open   wave, ceiling
  wave-close  wave
  wave-raise  wave, ceiling (the new one), from (the one it replaces), decision (the owner's decision id)
  agent       agent, label, tokens, wave, kind, source, task, model, note, corrects,
              why, predicted, predictedTokens, result, outcome; startUp when measured (BK5: the agent's tokens at
              its first usage record, which the agent-roles hook keeps at SubagentStop in the machine folder's
              start-up/<agent id>.json; record removes the file once the row is written, a correction keeps
              the earlier row's figure, and a first record with no file says so in one line)
Every first record of an agent states the role it ran as (`--kind`), why that tool was chosen, what was
predicted (result and tokens), what happened and the outcome (owner, 2026-09-27 and 2026-10-14: track tool
use in results, not only stats). A run that went worse or failed, or whose tokens are off the prediction
by more than half, gets a stub entry in <records>/TOOLS.md for the lesson to be written.
A wrong agent row is never edited: `record --correct` appends a new row for the same agent id, and
the latest row for an agent id is the one that counts. Its `tokens` is the agent's total so far; a wave's
figure is the tokens its agents added while in it (`segments`).
"""
import argparse
import datetime
import json
import os
import re
import statistics
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import locator  # noqa: E402



def kinds():
    """The spend kinds: the roles of the shipped role table, runtime/agent-roles.json, plus its
    `spend_kinds` (kinds in use that are not roles). One list, kept in that file. Returns (every kind,
    the kinds a new first record may not take: a spend kind marked "newRecords": false)."""
    table = json.loads((Path(__file__).resolve().parent / "agent-roles.json").read_text(encoding="utf-8"))
    extra = table["spend_kinds"]
    return (tuple(sorted(set(table["roles"]) | set(extra))),
            frozenset(k for k, v in extra.items() if v.get("newRecords") is False))


KINDS, OLD_ROWS_ONLY = kinds()


def binding_kinds(project):
    """BK57: the project's own spend kinds, the role keys of its binding's `roles` (a key with a job part,
    `review:reader`, gives the part after its last colon, `reader`, as the shipped kinds are bare role names). A
    binding that cannot be read adds no kinds. Read here with json, not through team_roles, so spend.py needs only
    locator.py beside it."""
    try:
        roles = json.loads(project.binding.read_text(encoding="utf-8")).get("roles")
    except (OSError, ValueError, AttributeError):
        return frozenset()
    if not isinstance(roles, dict):
        return frozenset()
    return frozenset(k.rpartition(":")[2] for k in roles if k.rpartition(":")[2])
SOURCES = ("harness", "self-reported", "estimate")
OUTCOMES = ("as-predicted", "better", "worse", "failed", "stopped")  # stopped: at its stop line, part done (0.18.29)
WARN, STOP = 0.8, 1.0


_PROJECT = None  # the project resolve_project found, for the refusal event
_TASK = None


def fail(msg, gate=None):
    """Refuse: exit 1 with the message. A refusal with a gate id first writes one gate-refused event to
    the project's ops ledger (docs/PROJECT-TEAM.md, "Gate refusals"), waiting up to gate_event.COMMAND_WAIT_S; a failed write changes
    nothing but one stderr line before the message (gate_event.lost)."""
    if gate and _PROJECT:
        try:
            import gate_event
            err = gate_event.refused(gate, "spend.sh refused", f"spend: {msg}", task=_TASK, path=_PROJECT.root,
                                     wait=None)
            gate_event.lost("spend", gate, err)
        except Exception:  # noqa: BLE001, S110 - the event reports a refusal; it never changes one
            pass
    sys.exit(f"spend: {msg}")


def stamp(check=True):
    """The row's ts: SPEND_TS when it is set, else now. A SPEND_TS that fails decision.py's one stamp check
    (decision.stamp_ok: a full date and time with a numeric zone, 2026-12-04T09:00:00+00:00) is refused before the
    row is written (BK23), as decision.sh refuses DECISION_TS. check=False only for owner_decision_problem, which
    reads the clock to judge an answer and says itself when it does not read as a time (BK16)."""
    ts = os.environ.get("SPEND_TS")
    if ts and check:
        import decision
        if not decision.stamp_ok(ts):
            fail(f"SPEND_TS {ts} does not read as a time: give it as 2026-12-04T09:00:00+00:00",
                 "spend:stamp-not-a-time")
    return ts or datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def resolve_project(repo, write=False):
    """The project of --repo, else of the current folder (runtime/locator.py). write: the command appends to the
    ledger, so its records must name a file to append to (locator.writer_file: in records format 2, a writer id)."""
    env = {k: v for k, v in os.environ.items() if k != "CLAUDE_PROJECT_DIR"} if repo else os.environ
    try:
        project = locator.find(repo, env)
        if write and project is not None:
            project.write_file("spend_ledger")
    except locator.SetupNeeded as e:
        fail(str(e))
    if project is None:
        fail(f"{repo or os.getcwd()} has no team (no .team/binding.json); pass --repo")
    global _PROJECT
    _PROJECT = project
    return project


def name_of(project):
    """The project's short name, for a row, a heading or a message (its repository folder's name)."""
    return project.root.name


def read_events(project):
    """Every event, from the ledger's files in read order (locator.ledger_files): the ledger itself, then in
    records format 2 each writer's file."""
    rows = []
    for p in project.read_files("spend_ledger"):
        if not p.exists():
            continue
        for n, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
            if line.strip():
                try:
                    rows.append(json.loads(line))
                except json.JSONDecodeError:
                    print(f"spend: {p} line {n} is not JSON; skipped", file=sys.stderr)
    return rows


def append(project, event):
    event = locator.scrub(event, locator.record_roots(project.records, project.root))  # no absolute home paths
    p = project.write_file("spend_ledger")  # the ledger, or this writer's own file; resolve_project(write=True) checked it
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as f:
        f.write(json.dumps(event, ensure_ascii=False) + "\n")
    if locator.records_format(project.records) != locator.FORMAT:
        return  # format 1 commits nothing, and needs no more of the runtime than locator
    # records format 2: this writer's file, committed by path and synced (records_sync.commit_own)
    import records_sync
    what = event.get("agent") or event.get("wave") or ""
    records_sync.commit_own(project.records, p, f"spend: {event.get('event')} {what} (spend.sh)",
                            json.dumps(event, ensure_ascii=False) + "\n")


def tokens_arg(v):
    s = v.replace(",", "").replace("_", "")
    if not s.isdigit() or int(s) <= 0:
        raise argparse.ArgumentTypeError(f"'{v}' is not a whole number of tokens above 0")
    return int(s)


def date_arg(v):
    """--since: a real date in the form YYYY-MM-DD (BK30), kept as that text. The pattern comes first because
    date.fromisoformat from Python 3.11 also takes forms such as 20261202."""
    try:
        ok = re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", v) and datetime.date.fromisoformat(v)
    except ValueError:
        ok = False
    if not ok:
        raise argparse.ArgumentTypeError(f"'{v}' is not a date in the form YYYY-MM-DD")
    return v


def count_arg(v):
    """--look-findings (BK69): a whole number of 0 or more."""
    if not re.fullmatch(r"[0-9]+", v):
        raise argparse.ArgumentTypeError(f"'{v}' is not a whole number of 0 or more")
    return int(v)


# ---------- state ----------

def waves(events):
    """name -> {ceiling, opened, closed} in the order they were opened. A raise replaces the ceiling."""
    out = {}
    for e in events:
        if e["event"] == "wave-open":
            out[e["wave"]] = {"ceiling": e["ceiling"], "opened": e["ts"], "closed": None}
        elif e["event"] == "wave-close" and e["wave"] in out:
            out[e["wave"]]["closed"] = e["ts"]
        elif e["event"] == "wave-raise" and e["wave"] in out:
            out[e["wave"]]["ceiling"] = e["ceiling"]
    return out


def open_waves(events):
    return [n for n, w in waves(events).items() if w["closed"] is None]


def agents(events):
    """The latest row per agent id: a correction replaces the row it corrects."""
    latest = {}
    for e in events:
        if e["event"] == "agent":
            latest[e["agent"]] = e
    return list(latest.values())


def start_up_file(agent):
    """The machine-folder file that holds one agent's measured start-up (BK5): written by the agent-roles hook at
    SubagentStop, read by record."""
    name = re.sub(r"[^\w.-]", "_", str(agent))  # outside the f-string: Python 3.9 refuses a backslash inside one
    return locator.machine_dir(os.environ) / "start-up" / f"{name}.json"


def start_up_of(agent):
    """The agent's measured start-up, kept by the agent-roles hook at SubagentStop (BK5), or None."""
    try:
        n = json.loads(start_up_file(agent).read_text(encoding="utf-8")).get("startUp")
    except (OSError, ValueError, AttributeError):
        return None
    return n if isinstance(n, int) and not isinstance(n, bool) and n > 0 else None


def start_up_medians(rows, all_kinds=False):
    """{kind: (the median start-up of its rows that hold one, how many)}: the one median, read by spend.sh report
    and by the agent-roles hook's stop-line note (BK5). With all_kinds, every such row counts under the one key None:
    the note's fallback for a role with none measured (BK52)."""
    by = defaultdict(list)
    for r in rows:
        n = r.get("startUp")
        if isinstance(n, int) and not isinstance(n, bool) and n > 0:
            by[None if all_kinds else str(r.get("kind"))].append(n)
    return {k: (round(statistics.median(v)), len(v)) for k, v in by.items()}


def spend_by_kind(rows):
    """{kind: (how many agents, the median, the highest of their spend)}, from agents()'s rows, one per agent, so a
    correction counts once: what the PM skill sizes a stop line above (BK27). Measured rows only: an estimate or a
    self-reported figure is left out (blind review F2)."""
    by = defaultdict(list)
    for r in rows:
        n = r.get("tokens")
        if r.get("source") == "harness" and isinstance(n, int) and not isinstance(n, bool):
            by[str(r.get("kind"))].append(n)
    return {k: (len(v), round(statistics.median(v)), max(v)) for k, v in by.items()}


def segments(events):
    """agent -> [[wave, amount], ...]: the tokens the agent added in each wave it was in, from its rows in ledger
    order. A row's `tokens` is the agent's total so far. Amounts are never negative, and an agent's sum to its
    latest total."""
    out = {}
    for e in events:
        if e["event"] != "agent":
            continue
        if not isinstance(e.get("tokens"), int):  # a hand-edited row with no count adds nothing (0.18.20)
            out.setdefault(e["agent"], [])
            continue
        wave, tokens, segs = e.get("wave"), e["tokens"], out.setdefault(e["agent"], [])
        before = sum(n for _, n in segs)
        if segs and (wave == segs[-1][0] or tokens <= before):
            before -= segs.pop()[1]  # a corrected figure, or a wrong wave put right: it replaces the last segment
        segs.append([wave, tokens - before])
        for i in range(len(segs) - 1, 0, -1):  # fewer than the segments before it held: taken from them
            if segs[i][1] < 0:
                segs[i - 1][1] += segs[i][1]
                segs[i][1] = 0
    return out


def share(segs, wave):
    """The tokens of one agent's segments that are in the wave (None: in no wave)."""
    return sum(n for w, n in segs if w == wave)


def wave_summary(events, name):
    w = waves(events)[name]
    segs = segments(events)
    rows = [(a, share(segs[a["agent"]], name)) for a in agents(events)]
    rows = [{"agent": a["agent"], "label": a.get("label"), "kind": a.get("kind"), "tokens": n, "total": a["tokens"],
             "source": a.get("source"), "ts": a.get("ts")} for a, n in rows if n]
    spent = sum(r["tokens"] for r in rows)
    frac = spent / w["ceiling"]
    level = "over" if frac >= STOP else "warn" if frac >= WARN else "ok"
    return {"wave": name, "ceiling": w["ceiling"], "spent": spent, "fraction": round(frac, 4), "level": level,
            "open": w["closed"] is None, "opened": w["opened"], "closed": w["closed"],
            "agents": rows}


def flag(s):
    pct = f"{s['fraction'] * 100:.0f}%"
    if s["level"] == "over":
        return f"STOP: wave {s['wave']} has spent {s['spent']:,} of its {s['ceiling']:,} ceiling ({pct})."
    if s["level"] == "warn":
        return f"WARNING: wave {s['wave']} has spent {s['spent']:,} of its {s['ceiling']:,} ceiling ({pct}); 80% reached."
    return None


def bar(frac, width=20):
    filled = min(width, int(frac * width))
    return "[" + "#" * filled + "." * (width - filled) + "]"


# ---------- commands ----------

def cmd_wave(a):
    project = resolve_project(a.repo, write=True)
    label = name_of(project)
    ev = read_events(project)
    known = waves(ev)
    if a.action == "open":
        if not a.name:
            fail("wave open needs a name", "spend:wave-args")
        if a.ceiling is None:
            fail("wave open needs --ceiling <tokens>", "spend:wave-args")
        if a.name in known:
            fail(f"wave {a.name} already exists in {label} (opened {known[a.name]['opened']}); pick a new name",
                 "spend:wave-exists")
        append(project, {"ts": stamp(), "event": "wave-open", "wave": a.name, "ceiling": a.ceiling})
        print(f"wave {a.name} open in {label}: ceiling {a.ceiling:,} tokens")
        return
    if a.action == "raise":
        stamp()  # the clock first: a bad SPEND_TS is refused under its own gate (the owner's blind review F3)
        why = raise_problem(project, known, a, ev)
        if why:
            fail(f"wave raise {a.name or '(no name)'}: {why}", "spend:wave-raise")
        was = known[a.name]["ceiling"]
        append(project, {"ts": stamp(), "event": "wave-raise", "wave": a.name, "ceiling": a.ceiling, "from": was,
                         "decision": a.decision})
        s = wave_summary(read_events(project), a.name)
        print(f"wave {a.name} in {label}: ceiling raised from {was:,} to {a.ceiling:,} tokens (decision {a.decision});"
              f" spent {s['spent']:,}, {a.ceiling - s['spent']:,} left")
        return
    stamp()  # close: the clock first, as at a raise (the owner's blind review F3)
    name = a.name
    if not name:
        live = open_waves(ev)
        if len(live) != 1:
            fail(f"{len(live)} waves are open in {label}; name the one to close", "spend:wave-ambiguous")
        name = live[0]
    if name not in known:
        fail(f"no wave {name} in {label}", "spend:wave-unknown")
    if known[name]["closed"]:
        fail(f"wave {name} was already closed at {known[name]['closed']}", "spend:wave-closed")
    before = wave_summary(ev, name)
    if before["spent"] > before["ceiling"]:  # 0.18.40: an overrun closes only on the owner's word, recorded
        pct = f"{before['fraction'] * 100:.0f}%"
        if not a.decision:
            fail(f"wave {name} has spent {before['spent']:,} of its {before['ceiling']:,} ceiling ({pct}) with no "
                 f"raise covering it: closing it over its ceiling needs the owner's decision accepting the overrun. "
                 f"Ask the owner (decision.sh ask --approves <the option that accepts it>), record the answer, then "
                 f"spend.sh wave close {name} --decision <id>", "spend:over-ceiling")
        why = owner_decision_problem(project, a.decision, ev, "closing a wave over its ceiling", wave=name)
        if why:
            fail(f"wave close {name}: {why}", "spend:over-ceiling")
    row = {"ts": stamp(), "event": "wave-close", "wave": name}
    if a.decision:
        row["decision"] = a.decision
    append(project, row)
    s = wave_summary(read_events(project), name)
    print(f"wave {name} closed in {label}: spent {s['spent']:,} of {s['ceiling']:,} "
          f"({s['fraction'] * 100:.0f}%) across {len(s['agents'])} agents"
          + (f" (decision {a.decision})" if a.decision else ""))
    if not s["agents"]:  # closed before its records were saved (0.18.26): a later record still counts
        print(f"note: wave {name} has no spend records yet. If one of its agents is still running, or its record "
              f"is not saved, record it with --wave {name}: a record saved after the close still counts in this "
              "wave's total")


DECISION_ID = re.compile(r"d\d{8}-[0-9a-f]{6}")


def raise_problem(project, known, a, events):
    """Why `wave raise` is refused, or None. It needs an open wave by name, a --ceiling above the wave's ceiling, and
    --decision naming an owner's decision in this project's decision ledger whose latest answer is the owner's
    (not assumed, not set by hand) and chose the ask's approving option; an ask with no --approves approves nothing (0.18.42). A decision approves
    one raise: one an earlier wave-raise line names is refused."""
    if not a.name:
        return "name the wave to raise"
    if a.name not in known:
        return f"no wave {a.name} in {name_of(project)}"
    w = known[a.name]
    if w["closed"]:
        return f"the wave was closed at {w['closed']}; a closed wave's ceiling stays as it was"
    if a.ceiling is None:
        return "give --ceiling <tokens>, the wave's new ceiling for this wave alone"
    if a.ceiling <= w["ceiling"]:
        return f"--ceiling {a.ceiling:,} is not above the wave's ceiling of {w['ceiling']:,}"
    if not a.decision:
        return "give --decision <id>, the owner's decision that approves the new ceiling"
    if not DECISION_ID.fullmatch(a.decision):
        return f"--decision {a.decision} is not a decision id (d<yyyymmdd>-<6 hex>)"
    return owner_decision_problem(project, a.decision, events, "a raise")


def owner_decision_problem(project, did, events, what, wave=None):
    """Why decision did cannot approve `what` (a raise, or closing a wave over its ceiling), or None: it must be
    in the decision ledger, not autonomous, answered, its latest answer (decision.latest_answer, as predict-gate
    reads it, BK16) neither assumed nor set by hand, and its ask's approving option chosen (an ask with no --approves
    approves nothing, 0.18.42); and it approves one raise or one over-ceiling close (0.18.40: shared by both).
    wave: the wave a close names (None for a raise). An ask that names waves (decision.sh ask --waves a,b,c) approves
    one over-ceiling close of each of them and of no other wave, and no raise (BK9; review F1); a raise needs its own
    decision."""
    a = argparse.Namespace(decision=did)
    import decision
    d = decision.decisions(project)[0].get(did)
    named = d["ask"].get("waves") if d else None
    # with named waves, an earlier close of another named wave does not use the decision up
    used = next((e for e in events if e.get("event") in ("wave-raise", "wave-close") and e.get("decision") == did
                 and not (named and wave is not None and e.get("event") == "wave-close" and e.get("wave") != wave)),
                None)
    if used:
        if used.get("event") == "wave-raise":
            return (f"decision {did} already approved a raise (wave {used.get('wave')} to {used.get('ceiling')}, "
                    f"{used.get('ts')}): each raise needs its own decision")
        return (f"decision {did} already approved an over-ceiling close (wave {used.get('wave')}, {used.get('ts')}): "
                "each needs its own decision")
    if named and wave is None:  # review F1: a decision that names waves approves their closes, never a raise
        return (f"decision {did} names the waves {', '.join(named)}: it approves closing them over their ceilings, not "
                "a raise: " + decision.WAVES_ROUTE)
    if named and wave not in named:
        return (f"decision {did} names the waves {', '.join(named)}, not wave {wave}: ask the owner a decision that "
                "names it (decision.sh ask --waves)")
    d = decision.decisions(project)[0].get(a.decision)
    if not d:
        return f"decision {a.decision} is not in {name_of(project)}'s decision ledger"
    if d["ask"].get("autonomous"):  # the PM's own: it never takes an answer, so it cannot approve (0.18.31)
        return (f"decision {a.decision} was decided autonomously, and {what} needs the owner's answer: ask the owner "
                "with decision.sh ask --approves <the option that approves it>, without --autonomous; record the "
                "owner's answer (decision.sh answer); then give that decision")
    if not d["answers"]:
        return f"decision {a.decision} has no answer yet"
    # the latest answer by the owner's rule, as predict-gate reads it (BK16): a real answer counts when stamped at or
    # before the time this raise or close is stamped (spend's own clock), as the gate counts one stamped before the
    # commit (review F3)
    at = decision.stamp_time(stamp(check=False))
    if at is None:  # blind review F1: an unreadable clock would count every answer, one stamped later included
        return (f"spend's clock (SPEND_TS {stamp(check=False)!r}) does not read as a time, so no answer can be counted by it, "
                f"and it cannot approve {what}: give SPEND_TS as 2026-12-04T09:00:00+00:00, or unset it")
    last, ask = decision.latest_answer(d["answers"], at), d["ask"]
    if last is None:
        return f"decision {a.decision} has no answer stamped now or before (an answer stamped later does not count)"
    if last.get("assumed"):
        return f"decision {a.decision}: its latest answer is an assumed yes, not the owner's"
    if last.get("backfilled") or not decision.stamp_time(last.get("ts")):
        return (f"decision {a.decision}: its latest answer was set by hand (backfilled, or its ts does not read as a "
                f"time), so it cannot approve {what}: ask a new decision with --approves, or record the owner's "
                "answer again from the same writer (an answer in another writer's ledger file does not decide over "
                "it)")
    if ask.get("approves") is None:  # 0.18.42: an agreed "keep" approved a raise; the ask names what approves
        return (f"decision {a.decision} was asked with no approving option, so no answer to it approves {what}: ask "
                "the owner with decision.sh ask --approves <the option that approves it>, record the answer, then "
                "give that decision")
    if decision.norm(last.get("choice")) != decision.norm(ask["approves"]):
        return (f"decision {a.decision}: its latest answer chose {last.get('choice')!r}, not the approving option "
                f"{ask['approves']!r}")
    return None


def cmd_headroom(a):
    """Before a dispatch: does the wave's spend plus the agent's estimate fit its ceiling? Writes nothing."""
    project = resolve_project(a.repo)
    ev = read_events(project)
    if a.wave not in waves(ev):
        fail(f"no wave {a.wave} in {name_of(project)}", "spend:wave-unknown")
    closed = waves(ev)[a.wave]["closed"]
    if closed:
        fail(f"wave {a.wave} was closed at {closed}; no agent spends from it", "spend:wave-closed")
    s = wave_summary(ev, a.wave)
    total = s["spent"] + a.est
    if total > s["ceiling"]:
        fail(f"wave {a.wave}: {s['spent']:,} spent + {a.est:,} estimated is over the ceiling of {s['ceiling']:,}"
             f" by {total - s['ceiling']:,}; {max(0, s['ceiling'] - s['spent']):,} left", "spend:headroom")
    print(f"wave {a.wave}: {s['spent']:,} spent + {a.est:,} estimated fits the ceiling of {s['ceiling']:,};"
          f" {s['ceiling'] - total:,} left after it")


def mirror_to_ops(project, a):
    """One write for the PM: an agent-run row in the repo ops ledger, when this project keeps one."""
    try:
        owned = json.loads(project.binding.read_text()).get("owned") is True
    except (OSError, json.JSONDecodeError):
        owned = False
    if not owned:
        return "ops ledger: not written (this project keeps no ops ledger)"
    note = f"spend.sh: agent={a.agent} kind={a.kind} source={a.source}" + (f" wave={a.wave}" if a.wave else "")
    if a.note:
        note += f"; {a.note}"
    tokens = str(a.tokens) if a.source == "harness" else "-"
    p = subprocess.run([str(HERE / "ops-event.sh"), "agent-run", a.task or "-", a.label,
                        a.model or "-", "-", "-", tokens, "-", "done", note],
                       capture_output=True, text=True, env=dict(os.environ, OPS_REPO=str(project.root)))
    if p.returncode != 0:
        return f"ops ledger: NOT written ({p.stderr.strip()}); the spend row stands"
    return "ops ledger: agent-run row written"


LOOK_SIGNS = ("look-visits", "look-findings", "look-fix-round", "look-altitude", "asked")  # BK69: the door's four
# look reasons (bakehouse_door.py), and a look asked for with no door reason
LOOK_VERDICTS = ("restructure", "redesign", "refactor", "method", "accept", "partial")  # BK69; BK72: refactor and
# method (the smells design's verdicts, d20261222-c053dd)
LOOK_LEVELS = ("R1", "R2", "R3", "R4")  # BK72: a look's reach level, the look event's reachLevel
LOOK_NEEDS = ("look_area", "look_signs", "look_verdict", "look_findings")
LOOK_FLAGS = LOOK_NEEDS + ("look_reach", "look_read", "look_level")


def check_look(project, a):
    """BK69: refuse a look record before anything is written; returns the look's signs, reach and read (reach and
    read from the repository root), or None with no --look-report."""
    flag = lambda f: "--" + f.replace("_", "-")  # noqa: E731
    if a.look_report is None:  # fix round 1 (F7): an empty --look-report is refused below, not a plain record
        given = [flag(f) for f in LOOK_FLAGS if getattr(a, f) is not None]
        if given:
            fail(f"{', '.join(given)} go{'es' if len(given) == 1 else ''} with --look-report only", "spend:look-flags")
        return None
    if a.kind != "architect" or a.correct:
        fail("--look-report is for --kind architect, and not on --correct: a correction is not a new look",
             "spend:look-kind")
    if os.environ.get("SPEND_TS"):  # fix round 1 (F2): no backfill of past looks (the owner, d20261223-9520f5)
        fail("--look-report is not back-dated (SPEND_TS): a look is recorded when it ends, and past looks stay "
             "spend rows", "spend:look-kind")
    missing = [flag(f) for f in LOOK_NEEDS if getattr(a, f) is None or str(getattr(a, f)).strip() == ""]
    if missing:
        fail(f"--look-report needs --look-area, --look-signs, --look-verdict and --look-findings: give "
             f"{', '.join(missing)}", "spend:look-flags")
    report = Path(a.look_report).expanduser()
    if not report.is_file() or report.stat().st_size == 0:
        fail(f"--look-report {a.look_report}: no such file, or it is empty", "spend:look-report")
    if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", a.look_area):
        fail(f"--look-area {a.look_area!r}: a slug of lower-case letters, digits and single hyphens (it is part of "
             "the look id and its file name)", "spend:look-area")
    signs = [s.strip() for s in a.look_signs.split(",") if s.strip()]
    bad = [s for s in signs if s not in LOOK_SIGNS]
    if bad or not signs:
        fail(f"--look-signs: {', '.join(bad) or 'none given'} is not one of {', '.join(LOOK_SIGNS)}",
             "spend:look-signs")
    if a.look_verdict not in LOOK_VERDICTS:
        fail(f"--look-verdict {a.look_verdict!r} is not one of {', '.join(LOOK_VERDICTS)}", "spend:look-verdict")
    if a.look_level is not None and a.look_level not in LOOK_LEVELS:  # BK72
        fail(f"--look-level {a.look_level!r} is not one of {', '.join(LOOK_LEVELS)}", "spend:look-level")
    import bakehouse_look  # BK72; lazy: only a look reads it
    rows = bakehouse_look.findings(report.read_text(encoding="utf-8", errors="replace"))
    if rows is not None and len(rows) != a.look_findings:
        fail(f"--look-findings {a.look_findings} differs from the report's findings table "
             f"(\"{bakehouse_look.HEADING}\"): {len(rows)} row{'s' if len(rows) != 1 else ''}", "spend:look-report")
    import decision  # lazy, as stamp(): decision imports spend
    out = {"signs": signs, "table": rows is not None}
    for k in ("reach", "read"):
        out[k] = []
        for x in (getattr(a, f"look_{k}") or "").split(","):
            if x.strip():
                rel = decision.repo_relative(project, x.strip())
                if rel is None:
                    fail(f"--look-{k} {x.strip()}: not under {project.root}, the repository", "spend:look-path")
                out[k].append(rel)
    return out


def look_id(project, area, ts):
    """BK69: l<YYYYMMDD>-<area>-<n>, n one above the highest n of that area and date in the records' looks/."""
    stem = f"l{ts[:10].replace('-', '')}-{area}-"
    ns = [int(p.stem[len(stem):]) for p in (project.records / "looks").glob(f"{stem}*.md")
          if p.stem[len(stem):].isascii() and p.stem[len(stem):].isdigit()]  # F4
    return stem + str(max(ns, default=0) + 1)


def save_look(project, a, look):
    """BK69: the look's report into the records as looks/<look id>.md, byte for byte below save-report's header, then in
    records format 2 that file committed by path (records_sync.commit_own), as append commits this writer's file.
    Returns its path from the records root, or None with save-report's own words on stderr."""
    dest = project.records / "looks" / f"{look}.md"
    p = subprocess.run([str(HERE / "save-report.sh"), str(dest), "--title", look, "--source-agent", a.agent],
                       input=Path(a.look_report).expanduser().read_bytes(), capture_output=True)
    if p.returncode != 0:
        print(p.stderr.decode("utf-8", "replace").strip(), file=sys.stderr)
        return None
    rel = f"looks/{look}.md"
    if locator.records_format(project.records) == locator.FORMAT:
        import records_sync
        records_sync.commit_own(project.records, dest, f"look: {look} (spend.sh)", dest.read_text(encoding="utf-8"))
    return rel


def look_event(project, a, look, report, fields):
    """BK69: one look event in the ops ledger (decision.ops_event, as BK68 writes fix-round and andon), its fields
    in ops-event.sh's FIELDS order and its task the event's own; one line saying what was written."""
    import decision  # lazy, as stamp(): decision imports spend
    import gate_event
    fields = {"look": look, "area": a.look_area, "signs": fields["signs"], "reach": fields["reach"],
              "read": fields["read"], "report": report, "verdict": a.look_verdict,
              "tally": {"findings": a.look_findings, "disposed": None}}  # disposed: smells step 5
    if a.look_level is not None:  # BK72: last, and only when given: a look without it is the event it was
        fields["reachLevel"] = a.look_level
    err = decision.ops_event(project, "look", a.task or "-", "look", fields, note=f"spend.sh: agent={a.agent}")
    if err:
        return f"ops ledger: look event {look} NOT written ({err}); the spend row and {report} stand"
    if gate_event.no_ledger(project.root):
        return f"ops ledger: no look event (this project keeps no ops ledger); {report} saved"
    return f"ops ledger: look event {look} written; report saved as {report}"


def cmd_record(a):
    project = resolve_project(a.repo, write=True)
    # BK57: --kind is checked here, once the project is known: the shipped kinds plus its binding's roles; an
    # unknown kind is argparse's own error (exit 2), as when --kind had choices
    if a.kind is not None and a.kind not in KINDS and a.kind not in binding_kinds(project):
        known = sorted(set(KINDS) | binding_kinds(project))
        role = a.kind.rsplit(":", 1)[-1]  # BK66 (74): a role name such as change:engineer records as its last part
        hint = f"; {a.kind!r} is a role name: its spend kind is {role!r}" if ":" in a.kind and role in known else ""
        a.record_parser.error(f"argument --kind: invalid choice: {a.kind!r} (choose from "
                              + ", ".join(repr(k) for k in known) + ")" + hint)
    look_fields = check_look(project, a)  # BK69: before anything is written
    label = name_of(project)
    # the kinds a new first record may take here, for the "one of" hints: the shipped ones and the binding's roles
    # (BK57 review F3)
    bkinds = binding_kinds(project)
    offer = ", ".join(sorted((set(KINDS) | bkinds) - OLD_ROWS_ONLY))
    ev = read_events(project)
    if os.environ.get("SPEND_TS") and not a.note:
        fail("a backfilled row (SPEND_TS set) needs --note naming where the figure came from", "spend:backfill-note")
    known = waves(ev)
    if a.wave:
        if a.wave not in known:
            fail(f"no wave {a.wave} in {label}; open it first: spend.sh wave open {a.wave} --ceiling <n>",
                 "spend:wave-unknown")
    elif a.correct and (mine := [r for r in agents(ev) if r["agent"] == a.agent]) \
            and isinstance(mine[-1].get("tokens"), int) and a.tokens < mine[-1]["tokens"]:
        a.wave = mine[-1].get("wave")  # 0.18.42: a lower figure corrects the row in its own wave, not the open one (the same figure with no
        # --wave still moves to the open wave: a wrong wave put right)
    else:
        live = open_waves(ev)
        if len(live) > 1:
            fail(f"{len(live)} waves are open in {label} ({', '.join(live)}); pass --wave", "spend:wave-ambiguous")
        a.wave = live[0] if live else None
    seen = {r["agent"] for r in agents(ev)}
    if a.agent in seen and not a.correct:
        fail(f"agent {a.agent} is already recorded in {label}; pass --correct to replace its row. --agent takes "
             "the agent's unique id from its completion notification, not its role", "spend:already-recorded")
    if a.correct and a.agent not in seen:
        fail(f"--correct given but agent {a.agent} has no row in {label} to correct", "spend:correct-no-row")
    # The gate is on the record: spend.sh runs after an agent finishes, so it cannot stop the run
    # itself. It stops a second architect run on one task being recorded as if nothing happened
    # first, and the PM role makes the step-back come before the dispatch.
    if a.kind == "architect" and not a.correct and not (a.task or "").strip():
        fail("an architect run names its task: give --task (the gate on a second run for one task needs it)",
             "spend:architect-task")
    if a.kind == "architect" and a.task and not a.correct:
        earlier = [r for r in agents(ev) if r.get("kind") == "architect"
                   and (r.get("task") or "").lower() == a.task.lower()]
        if earlier and len(re.findall(r"[^\W\d_]{2,}", a.stepped_back or "")) < 3:
            fail(f"a second architect run for {a.task} ({len(earlier)} before): give --stepped-back, the"
                 " step-back done before dispatching it (owner, 2026-10-15)", "spend:stepped-back")
    no_kind = a.kind is None and not a.correct and not os.environ.get("SPEND_TS")
    if not a.correct and not os.environ.get("SPEND_TS"):
        missing = [f for f in ("why", "predicted", "predicted_tokens", "result", "outcome")
                   if not str(getattr(a, f) if getattr(a, f) is not None else "").strip()]
        if missing:  # with --kind too when it is missing, so one error names every flag (0.18.30)
            fail("a first record states the tool's result, not only its cost: give "
                 + ", ".join("--" + m.replace("_", "-") for m in missing)
                 + ("; and it names the role the agent ran as: give --kind, one of "
                    + offer if no_kind else ""),
                 "spend:first-record")
    if no_kind:
        fail("a first record names the role the agent ran as: give --kind, one of "
             + offer
             + " (runtime/agent-roles.json: its roles and spend_kinds"
             + (", and this project's binding roles" if bkinds else "") + ")", "spend:kind-required")
    earlier = [r for r in agents(ev) if r["agent"] == a.agent]
    kept = earlier[-1].get("kind") if a.correct and earlier else None
    if a.kind is None:
        # a correction keeps the kind of the row it corrects; a backfilled row with none is "agent"
        a.kind = kept or "agent"
    if a.correct and earlier and not (a.task or "").strip():
        a.task = earlier[-1].get("task")  # and its task, so a by-task count still finds the corrected total
    if a.kind in OLD_ROWS_ONLY and a.kind != kept and not os.environ.get("SPEND_TS"):
        fail(f"--kind {a.kind} names no role, so a new record may not take it (it stays on old rows, backfilled "
             "rows and corrections that keep it): give the role the agent ran as, one of "
             + offer, "spend:kind-not-a-role")
    row = {"ts": stamp(), "event": "agent", "agent": a.agent, "label": a.label, "tokens": a.tokens,
           "wave": a.wave, "kind": a.kind, "source": a.source, "task": a.task, "model": a.model,
           "note": a.note, "corrects": bool(a.correct), "backfilled": bool(os.environ.get("SPEND_TS")),
           "why": a.why, "predicted": a.predicted, "predictedTokens": a.predicted_tokens,
           "result": a.result, "outcome": a.outcome, "steppedBack": getattr(a, "stepped_back", None)}
    up = start_up_of(a.agent)
    if up is None and a.correct and earlier:
        up = earlier[-1].get("startUp")  # BK25: the file went with the first record; a correction keeps its figure
    if up is not None:
        row["startUp"] = up
    look = None
    if a.look_report is not None:  # BK69: the report is saved before the row, so one not saved writes no row
        look = look_id(project, a.look_area, row["ts"])
        report = save_look(project, a, look)
        if report is None:
            fail(f"--look-report {a.look_report}: the report was not saved (save-report's words above); nothing "
                 "is written", "spend:look-report")  # fix round 1 (F3): was argparse's error, with no gate
    was = segments(ev).get(a.agent, [])
    append(project, row)
    try:  # BK25: the row holds the figure now, so the file goes (before, it was never removed)
        start_up_file(a.agent).unlink(missing_ok=True)
    except OSError as e:
        print(f"start-up file for {a.agent} not removed ({e}); its row stands")
    ev = read_events(project)
    segs = segments(ev)[a.agent]
    here = share(segs, a.wave)
    if needs_lesson(a, here):
        print(stub_lesson(project, a, here))
    print(f"recorded {a.agent} ({a.label}): {a.tokens:,} tokens, {a.source}"
          + (f", wave {a.wave}" if a.wave else ", no wave open"))
    if up is None and not a.correct and not os.environ.get("SPEND_TS"):  # BK5's agent id: said, not silent
        print(f"no start-up file for {a.agent}: its row has no startUp (kept by the agent-roles hook at SubagentStop)")
    if here != a.tokens:
        print(f"{a.agent}: {here:,} of its {a.tokens:,} tokens are in {'this' if a.wave else 'no'} wave")
    if a.wave and known[a.wave]["closed"]:  # a late record (0.18.26): it counts in the closed wave's total
        s = wave_summary(ev, a.wave)
        print(f"note: wave {a.wave} closed at {known[a.wave]['closed']}; this row counts in its total, now "
              f"{s['spent']:,} of {s['ceiling']:,}")
    for wave in dict.fromkeys(w for w, _ in was if w != a.wave):
        lost = share(was, wave) - share(segs, wave)
        if lost:
            print(f"{a.agent}: {lost:,} of its tokens no longer count {f'in wave {wave}' if wave else 'outside any wave'}")
    if a.wave:
        s = wave_summary(ev, a.wave)
        print(f"wave {a.wave}: {bar(s['fraction'])} {s['spent']:,} / {s['ceiling']:,} ({s['fraction'] * 100:.0f}%)")
        msg = flag(s)
        if msg:
            print(msg, file=sys.stderr)
    if not a.no_ops and not a.correct and not a.repo:
        print(mirror_to_ops(project, a))
    if look:  # BK69: with --repo and --no-ops too: the look event is not the agent-run row
        print(look_event(project, a, look, report, look_fields))
        if not look_fields["table"]:  # BK72: said, not refused: a brief without a Reach: line asks for no table
            import bakehouse_look
            print(f"look {look}: its report has no findings table (a \"{bakehouse_look.HEADING}\" heading, then the "
                  f"columns {', '.join(bakehouse_look.COLUMNS)}); --look-findings {a.look_findings} is not checked "
                  "against it")


def needs_lesson(a, here):
    """here: the agent's share in this wave, which is what its estimate for the wave is compared with."""
    if a.outcome is None:
        return False
    off = a.predicted_tokens and abs(here - a.predicted_tokens) > a.predicted_tokens / 2
    return a.outcome in ("worse", "failed", "stopped") or bool(off)


def stub_lesson(project, a, here):
    path = project.tool_lessons
    if not path.exists():
        return f"TOOLS.md: {name_of(project)} has none; no lesson stub written"
    used = f"{a.tokens:,}" if here == a.tokens else f"{here:,} of its {a.tokens:,}"
    why, predicted, result = ("not given" if v is None else v for v in (a.why, a.predicted, a.result))
    size = "tokens not given" if a.predicted_tokens is None else f"{a.predicted_tokens:,} tokens"
    entry = (f"\n### {stamp()[:10]} — {a.task or '-'} — {a.label} ({a.kind}, {a.agent})\n"
             f"- **Why this tool:** {why}\n"
             f"- **Predicted:** {predicted}; {size}.\n"
             f"- **Actual:** {result}; {used} tokens ({a.source}); outcome {a.outcome}.\n"
             f"- **Lesson:** TODO — what to do differently with this tool, or the tool this shows we need.\n")
    entry = locator.scrub(entry, locator.record_roots(path, project.root))  # no absolute home paths
    with path.open("a", encoding="utf-8") as f:
        f.write(entry)
    return f"TOOLS.md: lesson stub added for {a.agent} ({a.outcome}); write the lesson before the next dispatch"


def cmd_status(a):
    project = resolve_project(a.repo)
    label = name_of(project)
    ev = read_events(project)
    names = list(waves(ev)) if a.all else open_waves(ev)
    if a.wave:
        if a.wave not in waves(ev):
            fail(f"no wave {a.wave} in {label}", "spend:wave-unknown")
        names = [a.wave]
    out = [wave_summary(ev, n) for n in names]
    if a.json:
        print(json.dumps({"stream": label, "waves": out}, indent=2, ensure_ascii=False))
        return
    if not out:
        print(f"{label}: no {'' if a.all else 'open '}waves. Open one: spend.sh wave open <name> --ceiling <tokens>")
        return
    for s in out:
        state = "open" if s["open"] else f"closed {s['closed']}"
        print(f"wave {s['wave']} ({state}) {bar(s['fraction'])} {s['spent']:,} / {s['ceiling']:,} "
              f"({s['fraction'] * 100:.0f}%), {s['ceiling'] - s['spent']:,} left")
        for r in s["agents"]:
            mark = "" if r["source"] == "harness" else f"  [{r['source']}, not measured]"
            print(f"  {r['tokens']:>10,}  {r['kind']:<15} {r['agent']}  {r['label']}{mark}")
        msg = flag(s)
        if msg:
            print("  " + msg)


def cmd_report(a):
    project = resolve_project(a.repo)
    label = name_of(project)
    ev = read_events(project)
    segs = segments(ev)
    rows = [r for r in agents(ev) if not a.since or r["ts"][:10] >= a.since]
    by = {"day": defaultdict(int), "wave": defaultdict(int), "kind": defaultdict(int), "source": defaultdict(int)}
    for r in rows:
        by["day"][r["ts"][:10]] += r["tokens"]
        for wave, n in segs[r["agent"]]:
            if n:
                by["wave"][wave or "(no wave)"] += n
        by["kind"][r["kind"]] += r["tokens"]
        by["source"][r["source"]] += r["tokens"]
    total = sum(r["tokens"] for r in rows)
    ups = start_up_medians(rows)
    if a.json:
        print(json.dumps({"stream": label, "since": a.since, "agents": len(rows), "total": total,
                          **{k: dict(sorted(v.items())) for k, v in by.items()},
                          **({"startUp": {k: {"median": m, "agents": n} for k, (m, n) in sorted(ups.items())}}
                             if ups else {})}, indent=2, ensure_ascii=False))
        return
    print(f"{label}: {total:,} tokens across {len(rows)} agents" + (f" since {a.since}" if a.since else ""))
    for k in ("day", "wave", "kind", "source"):
        print(f"by {k}:")
        for name, n in sorted(by[k].items()):
            print(f"  {n:>12,}  {name}")
    if ups:
        print("median start-up by kind (BK5):")
        for name, (m, n) in sorted(ups.items()):
            print(f"  {m:>12,}  {name} ({n} agent{'s' if n != 1 else ''})")
    # shortcut: text only; --json keeps its keys, which a released test pins (test_start_up), so add a key there when
    # a work order may move that test.
    per = spend_by_kind(rows)
    if per:
        print("spend per agent by kind (BK27: each agent's latest row, measured by the harness):")
        for name, (n, m, top) in sorted(per.items()):
            print(f"  {name}: {n} agent{'s' if n != 1 else ''}, median {m:,}, highest {top:,}")


def work_orders(events, asks):
    """One entry per work order (an agent row's or an ask's task), in the order each first appears by time: its total
    tokens (each agent's latest row, agents(), so a continued agent's total counts once), its agents by kind (count
    and tokens), its highest fix round and its asks, from the spend ledger's events and the decision ledger's ask rows
    (BK28: the figures the audit's before-and-after plan compares). An ask the PM decided itself (`autonomous`) is not
    the owner's and is not counted in `asks`, but its fix round is (BK30), for an order an agent row or an owner's
    ask makes: it never makes, dates or sorts one (BK30 fix round 1). A row the harness did not measure (its
    source is not `harness`, as spend_by_kind reads it) adds nothing to `tokens` or `kinds`; an order with any gains
    `notMeasured`: how many and their tokens (BK30). A task is matched without regard to case, as decision.sh matches it. A work
    order's first time is its earliest stamp that reads as a time (decision.stamp_time); one with none sorts last."""
    import decision
    out = {}

    def order(task, ts):
        o = out.setdefault(task.lower(), {"task": task, "first": None, "tokens": 0, "kinds": {}, "fixRound": 0,
                                          "asks": 0})
        t = decision.stamp_time(ts)
        if t is not None and (o["first"] is None or t < o["first"]):
            o["first"] = t
        return o

    for r in agents(events):
        if not r.get("task"):
            continue
        n = r["tokens"] if isinstance(r.get("tokens"), int) and not isinstance(r["tokens"], bool) else 0
        o = order(str(r["task"]), r.get("ts"))
        if r.get("source") != "harness":
            m = o.setdefault("notMeasured", {"agents": 0, "tokens": 0})
            m["agents"] += 1
            m["tokens"] += n
            continue
        k = o["kinds"].setdefault(str(r.get("kind")), {"agents": 0, "tokens": 0})
        o["tokens"] += n
        k["agents"] += 1
        k["tokens"] += n
    # the owner's asks first, so an order is known before the PM's own asks are read, whatever the ledger's order
    for d in sorted(asks, key=lambda d: bool(d.get("autonomous"))):
        if not d.get("task"):
            continue
        if d.get("autonomous"):  # raises an order's fix round only: never dates or makes one (BK30 fix round 1, F1)
            o = out.get(str(d["task"]).lower())
            if o is None:
                continue
        else:
            o = order(str(d["task"]), d.get("ts"))
            o["asks"] += 1
        fr = d.get("fixRound")
        if isinstance(fr, int) and not isinstance(fr, bool) and fr > o["fixRound"]:
            o["fixRound"] = fr
    return sorted(out.values(), key=lambda o: (o["first"] is None, o["first"].timestamp() if o["first"] else 0))


def cmd_orders(a):
    project = resolve_project(a.repo)
    label = name_of(project)
    import decision
    asks = [d["ask"] for d in decision.decisions(project)[0].values()]
    # an order with no stamp that reads as a time cannot be dated, so --since keeps it
    rows = [o for o in work_orders(read_events(project), asks)
            if not a.since or o["first"] is None or o["first"].date().isoformat() >= a.since]
    if a.json:
        print(json.dumps({"stream": label, "since": a.since,
                          "orders": [{k: v for k, v in o.items() if k != "first"} for o in rows]},
                         indent=2, ensure_ascii=False))
        return
    if not rows:
        print(f"{label}: no work order has an agent row or an ask" + (f" since {a.since}" if a.since else ""))
        return
    for o in rows:
        kinds = ", ".join(f"{k} {v['agents']} ({v['tokens']:,})" for k, v in sorted(o["kinds"].items())) or "no agents"
        nm = o.get("notMeasured")
        print(f"{o['task']}: {o['tokens']:,} tokens; {kinds}; fix round {o['fixRound']}; "
              f"{o['asks']} ask{'s' if o['asks'] != 1 else ''}"
              + (f"; {nm['agents']} not measured ({nm['tokens']:,})" if nm else ""))


def main():
    p = argparse.ArgumentParser(prog="spend.sh", description=__doc__.split("\n\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("record", help="record one finished agent's measured token count")
    r.add_argument("--agent", required=True, help="the agent id from the completion notification")
    r.add_argument("--label", required=True, help="a short name for what it did")
    r.add_argument("--tokens", required=True, type=tokens_arg, help="subagent_tokens from the notification: the agent's total so far, not one run's share;"
                   " for a continued agent, record its new total with --correct (its wave gets only what it added)")
    r.add_argument("--wave", help="default: the one open wave, if exactly one is open")
    r.add_argument("--kind", metavar="{" + ",".join(KINDS) + "}",
                   help="the role the agent ran as; required on a first record. A role key in the project's binding"
                   " `roles` is a kind there too")
    r.add_argument("--source", choices=SOURCES, default="harness",
                   help="harness = the notification's figure (default); anything else is flagged as not measured")
    r.add_argument("--task", help="tracker id the agent served")
    r.add_argument("--model")
    r.add_argument("--note")
    r.add_argument("--why", help="why this tool was chosen over the alternatives")
    r.add_argument("--predicted", help="the result predicted before the run")
    r.add_argument("--predicted-tokens", type=tokens_arg, help="the tokens predicted for the agent in this wave alone, never a running total")
    r.add_argument("--result", help="what actually happened, measured")
    r.add_argument("--outcome", choices=OUTCOMES)
    r.add_argument("--stepped-back", help="a second architect run for --task: the step-back done first")
    r.add_argument("--correct", action="store_true", help="replace this agent's earlier row (appends; never edits)")
    r.add_argument("--no-ops", action="store_true", help="do not also write the repo ops ledger's agent-run row")
    r.add_argument("--repo", help="the project's repository folder; default: the current folder")
    r.add_argument("--look-report", help="--kind architect (BK69): the look's report file, saved in the records as"
                   " looks/<look id>.md with one look event in the ops ledger; needs --look-area, --look-signs,"
                   " --look-verdict and --look-findings")
    r.add_argument("--look-area", help="the area the look covered, a slug: its look id is l<YYYYMMDD>-<area>-<n>")
    r.add_argument("--look-signs", help="the signs the look answered, comma-separated")
    r.add_argument("--look-verdict", help="the look's verdict")
    r.add_argument("--look-findings", type=count_arg, help="the look's findings count")
    r.add_argument("--look-reach", help="the paths the look reached, comma-separated (kept from the repository root)")
    r.add_argument("--look-read", help="the paths the look read, comma-separated (kept from the repository root)")
    r.add_argument("--look-level", help="the reach level the look ended at, R1 to R4 (BK72): the look event's "
                   "reachLevel")
    r.set_defaults(fn=cmd_record, record_parser=r)

    w = sub.add_parser("wave", help="open, close or raise a wave")
    w.add_argument("action", choices=("open", "close", "raise"))
    w.add_argument("name", nargs="?")
    w.add_argument("--ceiling", type=tokens_arg, help="for this wave alone, never a running total; raise: the new one")
    w.add_argument("--decision", help="raise: the owner's decision id that approves the new ceiling")
    w.add_argument("--repo", help="the project's repository folder; default: the current folder")
    w.set_defaults(fn=cmd_wave)

    s = sub.add_parser("status", help="spent vs ceiling per wave, per agent, with 80%%/100%% warnings")
    s.add_argument("--wave")
    s.add_argument("--all", action="store_true", help="closed waves too")
    s.add_argument("--json", action="store_true")
    s.add_argument("--repo", help="the project's repository folder; default: the current folder")
    s.set_defaults(fn=cmd_status)

    h = sub.add_parser("headroom", help="exit 0 when the wave's spend plus an agent's estimate fits its ceiling")
    h.add_argument("wave")
    h.add_argument("--est", required=True, type=tokens_arg, help="the next agent's estimated tokens in this wave alone, never a running total")
    h.add_argument("--repo", help="the project's repository folder; default: the current folder")
    h.set_defaults(fn=cmd_headroom)

    t = sub.add_parser("report", help="totals by day, wave, kind and source")
    t.add_argument("--since", type=date_arg, help="YYYY-MM-DD, inclusive")
    t.add_argument("--json", action="store_true")
    t.add_argument("--repo", help="the project's repository folder; default: the current folder")
    t.set_defaults(fn=cmd_report)

    o = sub.add_parser("orders", help="per work order: tokens, agents by kind, highest fix round, asks")
    o.add_argument("--since", type=date_arg, help="YYYY-MM-DD, inclusive: work orders whose earliest dated row (each agent's latest row, or an ask) is on or after it")
    o.add_argument("--json", action="store_true")
    o.add_argument("--repo", help="the project's repository folder; default: the current folder")
    o.set_defaults(fn=cmd_orders)

    a = p.parse_args()
    global _TASK
    _TASK = getattr(a, "task", None)
    a.fn(a)


if __name__ == "__main__":
    main()
