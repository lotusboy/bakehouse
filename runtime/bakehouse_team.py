"""`bakehouse team` (BK86, the Team table): who cost what on one day on this computer, by role: the PM session, each
kind of agent it started, and the other sessions. Standard library only. Run through bin/bakehouse.

  bakehouse team [--repo <path>] [--day YYYY-MM-DD] [--transcript <path>] [--table-only]     the table; writes nothing
  bakehouse team reading <all> <fable> [--resets YYYY-MM-DDTHH:MM]     adds the owner's reading of the weekly bar (whole
                                  percents: all models, Fable) at the clock's time; --resets: the reset time (UTC) that
                                  the usage page shows, needed at the first reading

The readings are team-readings.json in the machine folder: {"last_reset", "resets", "readings": [{"at", "all",
"fable"}]}, each time as YYYY-MM-DDTHH:MM in UTC, so that times compare as text. They are not in the records: they are
one owner's, on one computer.

Three parts. The model is pure functions over calls, ledger rows and readings: it reads no file and no clock. The view
gives the lines. The command reads the files and the clock.

Constraints (each is why a line is where it is):
  1. Every token figure comes through bakehouse_usage.calls(), the one reader of a session record.
  2. A call id counts once. records() gives the PM's record first, then its agents', then the others', and merged()
     keeps the first that holds an id, so a call the PM's record holds is the PM's.
  3. A record last changed before the window's start is not opened: a week of records is gigabytes, and a board's
     command has seconds.
  4. `bakehouse team` writes nothing, so when the week kept has reset it moves the week on for its own print alone
     (moved_on), as the next `reading` will in the file: the bar starts again from 0.
  5. A day is cut in UTC. A session record's times are UTC; a spend row's `ts` holds a zone, so it is moved to UTC.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import re
import sys
from collections import Counter
from datetime import date, datetime, timedelta, timezone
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
TIME = "%Y-%m-%dT%H:%M"  # a time in the readings file, in UTC
WEEK = timedelta(days=7)
BARS = ("all", "fable")  # the two weekly bars a reading holds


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
    its last row is of the day; a correction may name no told size, and then the last one told stands. The ledger may
    be written by hand: a told size that is no whole number above 0 is none, and a row whose agent id is no text is
    left out."""
    last = {}
    for e in events:
        if isinstance(e, dict) and e.get("event") == "agent" and type(e.get("tokens")) is int \
                and isinstance(e.get("agent"), str):
            told = e.get("predictedTokens")
            if type(told) is not int or told <= 0:
                told = last.get(e["agent"], {}).get("told")
            last[e["agent"]] = {"kind": role_name(e.get("kind")), "day": utc_day(e.get("ts")),
                                "tokens": e["tokens"], "told": told}
    sums = {}
    for r in last.values():
        if r["day"] == day and r["told"]:
            tokens, told = sums.get(r["kind"], (0, 0))
            sums[r["kind"]] = (tokens + r["tokens"], told + r["told"])
    return {kind: tokens / told for kind, (tokens, told) in sums.items()}


def when(text) -> datetime:
    """A readings file's time. ValueError: it is not in the one form, whose times compare as text."""
    t = datetime.strptime(text, TIME)
    if t.strftime(TIME) != text:
        raise ValueError(text)
    return t


def fault(kept):
    """Why the data of a readings file does not hold its form, or None."""
    try:
        for t in (kept["last_reset"], kept["resets"], *(r["at"] for r in kept["readings"])):
            when(t)
        if all(type(r[b]) is int and 0 <= r[b] <= 100 for r in kept["readings"] for b in BARS):
            return None
    except (KeyError, TypeError, ValueError):
        pass
    return ("does not hold last_reset, resets and readings, each reading with at, all and fable (times as "
            "YYYY-MM-DDTHH:MM, percents whole and 0 to 100)")


def week_to(kept, resets) -> dict:
    """The readings data with its week set to the one that ends at `resets`; its start is kept as a reading of 0 and
    0."""
    start = (resets - WEEK).strftime(TIME)
    zero = {"at": start, **dict.fromkeys(BARS, 0)}
    rs = kept["readings"] if zero in kept["readings"] else [*kept["readings"], zero]
    return {**kept, "last_reset": start, "resets": resets.strftime(TIME), "readings": sorted(rs, key=lambda r: r["at"])}


def coming(resets, now) -> datetime:
    """The first reset after `now`, whole weeks from `resets`."""
    return resets + WEEK * ((now - resets) // WEEK + 1)


def moved_on(kept, now) -> dict:
    """The readings data at `now`: as it is, or, when its reset has passed, in the week that `now` is in."""
    resets = when(kept["resets"])
    return week_to(kept, coming(resets, now)) if resets <= now else kept


def this_week(kept) -> list:
    return [r for r in kept["readings"] if r["at"] >= kept["last_reset"]]


def points(rs) -> tuple:
    """How far each bar moved between the first and the last of these readings."""
    return tuple(rs[-1][b] - rs[0][b] for b in BARS) if rs else (0, 0)


def fit(kept):
    """(the first reading, the last one, True when they are this week's) that the rate rests on, or None: this week's
    when both bars moved 5 points or more, else last week's when both moved."""
    now = this_week(kept)
    if min(points(now)) >= 5:
        return now[0], now[-1], True
    before = (when(kept["last_reset"]) - WEEK).strftime(TIME)
    last = [r for r in kept["readings"] if before <= r["at"] < kept["last_reset"]]
    return (last[0], last[-1], False) if min(points(last)) > 0 else None


def measure(held, kept, fitted):
    """{"rate": the weight of one point of the all-models bar, "bars": both bars now, "this": the rate is this
    week's}, or None when this computer has no calls (or none of Fable) between the two readings of `fitted`."""
    def weight(bar, start, end="9"):  # every time is under "9"
        return sum(weigh(c) for _, _, c in held
                   if start <= c["at"][:16] < end and (bar == "all" or family(c["model"]) == bar))

    first, last, this = fitted
    rate = {b: weight(b, first["at"], last["at"]) / (last[b] - first[b]) for b in BARS}
    if not all(rate.values()):
        return None
    latest = kept["readings"][-1]
    return {"rate": rate["all"], "bars": [latest[b] + weight(b, latest["at"]) / rate[b] for b in BARS], "this": this}


# The view

def short(n) -> str:
    return f"{n / 1e6:.1f}M" if n >= 999_500 else f"{n / 1e3:.0f}k" if n >= 1000 else str(n)


def counted(n, what) -> str:
    return f"{n} {what}" if n == 1 else f"{n} {what}s"


def clock(text) -> str:
    return text.replace("T", " ") + " UTC"


def table(rows, told, got=None) -> list:
    """The table's lines, of tally()'s rows, told_sizes()'s ratios and what measure() gives."""
    def percent(weight):
        return f"{weight / got['rate']:.1f}%" if got else "not measured"

    total = sum(t["weight"] for _, t in rows)
    out = [HEAD, "|" + "---|" * 8]
    for (who, role), t in rows:
        on = ", ".join(m if len(t["on"]) == 1 else f"{m} {100 * w / (t['weight'] or 1):.0f}%"
                       for m, w in t["on"].most_common())
        runs = {PM: counted(t["calls"], "step"), AGENT: len(t["records"]), OTHER: "—"}[who]
        size = f"{told[role]:.1f}×" if who == AGENT and role in told else "—"
        out.append(f"| {role} | {on} | {runs} | {percent(t['weight'])} | {short(t['new'] + t['read'])} | "
                   f"{short(t['new'])} | {100 * t['weight'] / (total or 1):.0f}% | {size} |")
    new, read = (sum(t[k] for _, t in rows) for k in ("new", "read"))
    return out + [f"| **All** | | | **{percent(total)}** | **{short(new + read)}** | **{short(new)}** | 100% | |"]


def after(kept, fitted, got) -> list:
    """The lines after the table: the bars now, or why no percent is measured."""
    none, add = "The percent of your week is not measured: ", "with `bakehouse team reading <all> <fable>`."
    if kept is None:
        return [f"{none}two readings of the weekly bar are needed, added {add}"]
    if not fitted:
        moved = " and ".join(map(str, points(this_week(kept))))
        return [f"{none}no two readings of this week lie 5 points apart on both bars (so far {moved}), and last week's "
                f"give no rate; add a later one {add}"]
    if not got:
        return [f"{none}this computer has no calls, or none of Fable, between the two readings the rate would rest on; "
                f"add a later one {add}"]
    last, (every, fable) = kept["readings"][-1], got["bars"]
    read = f"your last reading, {clock(last['at'])}: {last['all']}% and {last['fable']}%"
    if last["at"] == kept["last_reset"] and not last["all"] and not last["fable"]:  # week_to's own 0, not the owner's
        read = f"the bar went back to 0 at the reset, {clock(last['at'])}, and there is no reading since"
    return [f"Your weekly bar now, by this measure: all models about {every:.0f}%, Fable about {fable:.0f}% ({read}; "
            f"resets {clock(kept['resets'])}).",
            *([] if got["this"] else
              ["The rate is last week's: this week's readings have not yet moved 5 points on both bars."])]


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


def readings_file() -> Path:
    return locator.machine_dir() / "team-readings.json"


def read_readings(path) -> tuple:
    """(the readings data in time order, None), (None, None) with no such file, or (None, why it is not read)."""
    if not os.path.lexists(path):
        return None, None
    try:
        kept = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError) as e:
        return None, f"{path} cannot be read ({e.__class__.__name__})"
    why = fault(kept)
    if why:
        return None, f"{path} {why}"
    return {**kept, "readings": sorted(kept["readings"], key=lambda r: r["at"])}, None


def reading(argv, now) -> int:
    """`bakehouse team reading`: one reading added, or one line that says why not and nothing written."""
    ap = argparse.ArgumentParser(prog="bakehouse team reading", description="Add one reading of the weekly bar.")
    ap.add_argument("all", type=int, help="the all-models bar, in whole percent")
    ap.add_argument("fable", type=int, help="the Fable bar, in whole percent")
    ap.add_argument("--resets", type=when, metavar="YYYY-MM-DDTHH:MM",
                    help="the reset time the usage page shows, in UTC (the first reading needs it)")
    a = ap.parse_args(argv)

    def refuse(why):
        print(f"bakehouse team reading: {why}; nothing is written", file=sys.stderr)
        return 1

    now = now.replace(second=0, microsecond=0, tzinfo=None)
    path = readings_file()
    old, problem = read_readings(path)
    if problem:
        return refuse(problem)
    if not all(0 <= n <= 100 for n in (a.all, a.fable)):
        return refuse(f"{a.all} and {a.fable} are not both percents, 0 to 100")
    if a.resets:
        kept = week_to(old or {"readings": []}, coming(a.resets, now))
    elif old:
        kept = moved_on(old, now)
    else:
        return refuse("the first reading needs --resets YYYY-MM-DDTHH:MM, the reset time the usage page shows, in UTC")
    last = this_week(kept)[-1:]
    if last and (a.all < last[0]["all"] or a.fable < last[0]["fable"]):
        return refuse(f"{a.all}% and {a.fable}% are below this week's last reading ({last[0]['all']}% and "
                      f"{last[0]['fable']}%, at {clock(last[0]['at'])})")
    kept = {**kept, "readings": [*kept["readings"], {"at": now.strftime(TIME), "all": a.all, "fable": a.fable}]}
    # A replace goes over a read-only file, so that one is asked about first. A link is replaced as before.
    if os.path.isfile(path) and not os.path.islink(path) and not os.access(path, os.W_OK):
        return refuse(f"{path} cannot be written (it is read-only)")
    tmp = path.with_name(f".{path.name}.{os.getpid()}")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_text(json.dumps(kept, indent=1) + "\n", encoding="utf-8")
        os.replace(tmp, path)
    except OSError as e:
        with contextlib.suppress(OSError):  # no temporary file was made, or it cannot be taken away
            tmp.unlink()
        return refuse(f"{path} cannot be written ({e.__class__.__name__})")
    if old and kept["resets"] != old["resets"]:
        print(f"the week moved on: the last reset is now {clock(kept['last_reset'])}, kept as a reading of 0% and 0%, "
              f"and the next is {clock(kept['resets'])}")
    print(f"{path}: {counted(len(kept['readings']), 'reading')}")
    return 0


def not_measured(why) -> int:
    print(f"bakehouse team: not measured: {why}")
    return 0


def main(argv, root=None, now=None) -> int:
    now = now or datetime.now(timezone.utc)
    if argv[:1] == ["reading"]:
        return reading(argv[1:], now)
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
    kept, broken = read_readings(readings_file())
    kept = kept and moved_on(kept, now.replace(tzinfo=None))
    fitted = kept and fit(kept)
    since = datetime.fromisoformat(min(a.day, fitted[0]["at"]) if fitted else a.day).replace(tzinfo=timezone.utc)
    by_role, unread, skipped = [], 0, 0
    for role, r in records(Path(path), since.timestamp()):
        if role[0] == PM and r["problem"]:
            return not_measured(r["problem"])
        by_role.append((role, r["calls"]))
        unread += bool(r["problem"])
        skipped += r["skipped"]
    held = merged(by_role)
    rows = tally(held, a.day)
    if not rows:
        return not_measured(f"no calls on {a.day}")
    events, problem = spend_rows(a.repo or Path.cwd())
    got = measure(held, kept, fitted) if fitted else None
    out = table(rows, told_sizes(events, a.day), got)
    if not a.table_only:
        out += ["", *([f"problem: {broken}"] if broken else after(kept, fitted, got))]
        if problem:
            out.append(f"problem: the spend ledger was not read, so no told size is shown: {problem}")
        if unread or skipped:
            out.append(f"not counted: {unread:,} session record(s) and {skipped:,} line(s) that do not read, so the "
                       "totals are low")
    print("\n".join(out))
    return 0


if __name__ == "__main__":  # run directly, it would print nothing: name the command that runs it (as 0.18.30)
    print("bakehouse_team.py is the `bakehouse team` command: run it as bin/bakehouse team ... "
          "(in the plugin, ${CLAUDE_PLUGIN_ROOT}/bin/bakehouse team)", file=sys.stderr)
    sys.exit(2)
