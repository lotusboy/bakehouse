"""`bakehouse team` (BK86, the Team table): who cost what on one day on this computer, by role: the PM session, each
kind of agent it started, and the other sessions. Standard library only. Run through bin/bakehouse.

  bakehouse team [--repo <path>] [--day YYYY-MM-DD] [--transcript <path>] [--table-only]     the table; writes nothing

Three parts. The model is pure functions over calls, ledger rows and readings: it reads no file and no clock. The view
gives the lines. The command reads the files and the clock.

Constraints (each is why a line is where it is):
  1. Every token figure comes through bakehouse_usage.calls(), the one reader of a session record.
  2. A call id counts once. records() gives the PM's record first, then its agents', then the others', and merged()
     keeps the first that holds an id, so a call the PM's record holds is the PM's.
  3. A record last changed before the window's start is not opened: a week of records is gigabytes, and a board's
     command has seconds.
  4. A day is cut in UTC. A session record's times are UTC; a spend row's `ts` holds a zone, so it is moved to UTC.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections import Counter
from datetime import date, datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import bakehouse_usage  # noqa: E402
import locator  # noqa: E402

# How a model family's tokens weigh against another's: (what a call is given or gives, a re-read from the cache). A
# fit, not a published figure. A model of no family here weighs as opus.
WEIGHTS = {"fable": (8, 0.2), "opus": (4, 0.2), "sonnet": (2, 0.1), "haiku": (0.1, 0.01)}
PM, AGENT, OTHER = "PM", "agent", "Other sessions here"  # who a record is of; a role is (one of these, its name)
HEAD = ("| Role | Ran on today | Runs today | Used of your week, today | Tokens today | New (not re-read) | "
        "Share of today | Against told size |")


# The model

def family(model) -> str:
    return next((f for f in WEIGHTS if f in model), "opus")


def weigh(c) -> float:
    """One call's weight (expected (4))."""
    given, read = WEIGHTS[family(c["model"])]
    return given * (c["input"] + 1.25 * (c["write"] - c["hour"]) + 2 * c["hour"] + 5 * c["output"]) + read * c["read"]


def name(model) -> str:
    """`claude-fable-5-2` gives `Fable 5.2`, with or without a date at its end; an id of another form is itself."""
    m = re.fullmatch(r"claude-([a-z]+)-(\d{1,2})(?:-(\d{1,2}))?(?:-\d{8})?", model)
    return f"{m[1].capitalize()} {m[2]}" + (f".{m[3]}" if m[3] else "") if m else model


def role_name(kind) -> str:
    """An agent type, or a spend row's kind, as the table names it."""
    kind = kind.removeprefix("bakehouse:") if isinstance(kind, str) else ""
    return kind[:1].upper() + kind[1:] or "?"


def merged(records) -> list:
    """[(role, the record's number, call)], each call id once, of [(role, calls by id)] (constraint 2)."""
    held = {}
    for n, (role, by_id) in enumerate(records):
        for i, c in by_id.items():
            held.setdefault(i, (role, n, c))
    return list(held.values())


def tally(held, day) -> list:
    """[(role, its figures)] of one day in UTC: the PM first, the others by weight."""
    got = {}
    for role, n, c in held:
        if c["at"].startswith(day):
            t = got.setdefault(role, {"weight": 0, "new": 0, "read": 0, "calls": 0, "records": set(), "on": Counter()})
            t["weight"] += weigh(c)
            t["new"] += c["input"] + c["write"] + c["output"]
            t["read"] += c["read"]
            t["calls"] += 1
            t["records"].add(n)
            t["on"][name(c["model"])] += weigh(c)
    return sorted(got.items(), key=lambda kv: (kv[0][0] != PM, -kv[1]["weight"]))


def utc_day(ts):
    try:
        return datetime.fromisoformat(ts).astimezone(timezone.utc).date().isoformat()
    except (TypeError, ValueError, OverflowError):
        return None


def told_sizes(events, day) -> dict:
    """{role name: recorded tokens over told size}, from the spend ledger's rows in read order. An agent counts when
    its last row is of the day; a correction may name no told size, and then the last one told stands."""
    last = {}
    for e in events:
        if isinstance(e, dict) and e.get("event") == "agent" and type(e.get("tokens")) is int:
            told = e.get("predictedTokens") or last.get(e.get("agent"), {}).get("told")
            last[e.get("agent")] = {"kind": role_name(e.get("kind")), "day": utc_day(e.get("ts")),
                                    "tokens": e["tokens"], "told": told}
    sums = {}
    for r in last.values():
        if r["day"] == day and r["told"]:
            tokens, told = sums.get(r["kind"], (0, 0))
            sums[r["kind"]] = (tokens + r["tokens"], told + r["told"])
    return {kind: tokens / told for kind, (tokens, told) in sums.items()}


# The view

def short(n) -> str:
    return f"{n / 1e6:.1f}M" if n >= 999_500 else f"{n / 1e3:.0f}k" if n >= 1000 else str(n)


def table(rows, told) -> list:
    """The table's lines, of tally()'s rows and told_sizes()'s ratios."""
    total = sum(t["weight"] for _, t in rows)
    out = [HEAD, "|" + "---|" * 8]
    for (who, role), t in rows:
        on = ", ".join(m if len(t["on"]) == 1 else f"{m} {100 * w / (t['weight'] or 1):.0f}%"
                       for m, w in t["on"].most_common())
        runs = {PM: f"{t['calls']} steps", AGENT: len(t["records"]), OTHER: "—"}[who]
        size = f"{told[role]:.1f}×" if who == AGENT and role in told else "—"
        out.append(f"| {role} | {on} | {runs} | not measured | {short(t['new'] + t['read'])} | {short(t['new'])} | "
                   f"{100 * t['weight'] / (total or 1):.0f}% | {size} |")
    new, read = (sum(t[k] for _, t in rows) for k in ("new", "read"))
    return out + [f"| **All** | | | **not measured** | **{short(new + read)}** | **{short(new)}** | 100% | |"]


# The command

def kind_of(path):
    """The agent type in the meta file beside an agent's record, or None."""
    try:
        return json.loads(path.with_suffix(".meta.json").read_text(encoding="utf-8"))["agentType"]
    except (OSError, ValueError, KeyError, TypeError):
        return None


def records(pm, since):
    """(role, what bakehouse_usage.calls() gives) of the PM's record, then of its agents' and then of every other
    session record on this computer (constraint 2), without those last changed before `since` (constraint 3)."""
    seen = set()
    for who, paths in ((PM, [pm]), (AGENT, sorted(bakehouse_usage.folder(pm).rglob("*.jsonl"))),
                       (OTHER, sorted((Path.home() / ".claude" / "projects").rglob("*.jsonl")))):
        for p in paths:
            real = os.path.realpath(p)
            if real in seen:
                continue
            seen.add(real)
            try:
                if os.path.isfile(p) and os.stat(p).st_mtime < since:
                    continue
            except OSError:  # gone since the folder was listed: calls() says so
                pass
            yield (who, role_name(kind_of(p)) if who == AGENT else who), bakehouse_usage.calls(p)


def spend_rows(repo) -> tuple:
    """(the spend ledger's rows, None), or ([], why it was not read). No team here: no rows, and nothing to say."""
    import spend  # lazy: only this column reads the ledger
    try:
        project = locator.find(repo, {k: v for k, v in os.environ.items() if k != "CLAUDE_PROJECT_DIR"})
        return spend.read_events(project) if project else [], None
    except (locator.SetupNeeded, OSError, ValueError) as e:
        return [], str(e)


def not_measured(why) -> int:
    print(f"bakehouse team: not measured: {why}")
    return 0


def main(argv, root=None, now=None) -> int:
    now = now or datetime.now(timezone.utc)
    ap = argparse.ArgumentParser(prog="bakehouse team",
                                 description="Who cost what on one day on this computer, by role.")
    ap.add_argument("--repo", metavar="<path>", help="a folder in the project (default: the working folder)")
    ap.add_argument("--day", type=lambda s: date.fromisoformat(s).isoformat(), metavar="YYYY-MM-DD",
                    default=now.strftime("%Y-%m-%d"), help="the day, in UTC (default: today in UTC)")
    ap.add_argument("--transcript", metavar="<path>", help="the PM's session record (default: this session's)")
    ap.add_argument("--table-only", action="store_true", help="print the table alone")
    a = ap.parse_args(argv)
    path, why = (a.transcript, None) if a.transcript else \
        bakehouse_usage.find(Path.home() / ".claude" / "projects", os.environ.get("CLAUDE_CODE_SESSION_ID"))
    if why:
        return not_measured(f"{why}; name the session record with --transcript <path>")
    got = []
    for role, r in records(Path(path), datetime.fromisoformat(a.day).replace(tzinfo=timezone.utc).timestamp()):
        if role[0] == PM and r["problem"]:
            return not_measured(r["problem"])
        got.append((role, r["calls"]))
    rows = tally(merged(got), a.day)
    if not rows:
        return not_measured(f"no calls on {a.day}")
    events, problem = spend_rows(a.repo or Path.cwd())
    out = table(rows, told_sizes(events, a.day))
    if problem and not a.table_only:
        out += ["", f"problem: the spend ledger was not read, so no told size is shown: {problem}"]
    print("\n".join(out))
    return 0


if __name__ == "__main__":  # run directly, it would print nothing: name the command that runs it (as 0.18.30)
    print("bakehouse_team.py is the `bakehouse team` command: run it as bin/bakehouse team ... "
          "(in the plugin, ${CLAUDE_PLUGIN_ROOT}/bin/bakehouse team)", file=sys.stderr)
    sys.exit(2)
