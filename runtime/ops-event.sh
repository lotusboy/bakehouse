#!/usr/bin/env bash
# Append ONE team-operations event to the ops ledger of the repository you are in. The ledger is the
# owner's working file, so it lives in the project's team records, never in the repository:
#   <records>/ops/events.jsonl   (rules in .team/OPERATIONS.md); in records format 2, this writer's
#   <records>/ops/events/<writer>.jsonl (docs/PROJECT-TEAM.md, "One records file per writer")
# The project is found from the repository root through runtime/locator.py.
# THE canonical writer: a hand-typed line in a different shape is a silent gap in any report built
# from the ledger. Fields are positional; anything you do not know is left empty, never guessed.
#
# Usage (from inside the repository, or set OPS_REPO to its path):
#   ops-event.sh <kind> <task> <purpose> [model] [effort] [count] [tokens] [duration_s] [outcome] [note] [gate]
#
# The binding must say "owned": true. `commit` is the HEAD of the repository at OPS_REPO or the working
# directory.
#
# BACKFILL ONLY — two env overrides, for an event written after the fact:
#   OPS_TS=2026-09-12T23:01:14+01:00 OPS_COMMIT=5308be8 ops-event.sh ...
# Always pair with `backfilled ...` in `note`, naming where the figure came from: the ledger is
# append-only and a reader must be able to tell a measurement taken at the time from one recovered
# later.
#     kind      agent-run | fan-out | loop | handshake | gate-refused | diagnosis | decision-asked |
#               decision-answered | status-run | session-start | session-end | work-order-closed | door | note |
#               close-receipt | fix-round | andon | look
#               fix-round, andon (BK68): written only by decision.sh (ask --fix-round, ask --andon, backfill-rounds),
#               with their own fields in OPS_FIELDS (a JSON object; refused on any other kind): fix-round has round,
#               ask, opener, findings; andon has round, andonKind, path, ask, outsideGround. A back-dated one
#               (OPS_TS) needs a note starting "backfilled from decisions <id>".
#               look (BK69): written only by spend.sh record --kind architect --look-report, with its own fields in
#               OPS_FIELDS: look, area, signs, reach, read, report, verdict, tally; the look's task is the event's task.
#               door: written by `bakehouse door --task <id>` itself (change job step 4.3, and step 6.2's
#               --prediction run): task the work order, purpose door, outcome the route the work order takes
#               (fast | normal | look-around), note the reasons in one line; never lower than the work order's
#               latest door event (the door records that one again, the note starting "kept <route>: ...").
#               By hand only for the PM's raise of
#               it (the note then starting "raised from <route>: <why>"), or when the door says its write failed.
#               When a work order has more than one, its latest door event is its route
#               (sealed | revised | retired are written only by predict-gate.sh seal | revise | retire)
#     task      the tracker id of the work, or "-"
#     purpose   one short phrase
#     model     the model id, or -
#     effort    high | medium | low | -
#     count     fan-out width / loop iterations / items offered, or -
#     tokens    subagent tokens as the harness reported them, or -
#     duration_s  seconds, or -
#     outcome   done | refused | partial | stopped | pending | turn-cap | -
#               turn-cap: agent-run only; the agent stopped at its turn cap. `count` = turns used, as the
#               harness reported them (tool uses), and `note` starts "briefed <N|-> of cap <M>": the turns
#               the PM estimated for the brief and the agent type's maxTurns. Both are kept as turnsBriefed / turnCap.
#     note      free text, kept short
#     gate      gate-refused only: the refusing gate's id, <tool>:<check> (docs/PROJECT-TEAM.md, "Gate
#               refusals"). Written as the last field, and only when given: every other event keeps its shape.
# OPS_RECEIPT (env, a JSON object): work-order-closed only, written as the event's `receipt`. Only
# predict-gate.sh close sets it: the close receipt (runtime/records-check.py receipt). OPS_RECEIPT_FILE (env, the
# path of a file holding that JSON object) is the same receipt by file, read when OPS_RECEIPT is not set: predict-gate
# sends it so, since Linux caps one environment string at 131,072 bytes (BK50); the sender removes the file.
# close-receipt: written only by `records-check.py --backfill-receipts`, for a close made before receipts. It needs
# OPS_RECEIPT and OPS_RECEIPT_CLOSE (the time of the close it is the receipt of), written as `receipt` and `close`.
# Every line is appended under the ledger lock, through runtime/ops_ledger.py. Once the chain has started
# (the first sealed event), every new line carries prev, the sha256 of the line before it.
set -euo pipefail
_bakehouse_hook=1  # hooks start this writer (a refusal's gate event): it runs under 3.9 as before (blind review F1)
. "$(dirname "$0")/python-check.sh"
HERE="$(cd "$(dirname "$0")" && pwd)"
REPO="$(git -C "${OPS_REPO:-$PWD}" rev-parse --show-toplevel 2>/dev/null)" \
  || { echo "ops-event: ${OPS_REPO:-$PWD} is not inside a git repository" >&2; exit 1; }
# The locator is asked about REPO itself, so the ledger and the commit stamp come from one repository.
locate() { env -u CLAUDE_PROJECT_DIR python3 "$HERE/locator.py" "$1" "$REPO"; }
BINDING="$(locate binding)" || {
  [ $? -eq 3 ] && echo "ops-event: $REPO has no team (no .team/binding.json): this repository keeps no ledger" >&2
  exit 1; }
# Only the owner's own repositories keep a ledger: another party's commits are not the owner's to log.
python3 -c 'import json,sys; sys.exit(0 if json.load(open(sys.argv[1])).get("owned") is True else 1)' \
  "$BINDING" 2>/dev/null \
  || { echo "ops-event: $BINDING does not say \"owned\": true: this repository keeps no ledger" >&2; exit 1; }
# The file this writer appends to: the ledger itself, or in records format 2 this writer's own file (locator.py).
OUT="$(env -u CLAUDE_PROJECT_DIR python3 "${HERE}/locator.py" --write ops_ledger "${REPO}")" || exit 1
mkdir -p "$(dirname "$OUT")"
KIND="${1:?kind}"; TASK="${2:?task}"; PURPOSE="${3:?purpose}"
MODEL="${4:--}"; EFFORT="${5:--}"; COUNT="${6:--}"; TOKENS="${7:--}"; DUR="${8:--}"; OUTCOME="${9:--}"; NOTE="${10:-}"
GATE="${11:-}"
python3 - "$HERE" "$OUT" "$REPO" "$KIND" "$TASK" "$PURPOSE" "$MODEL" "$EFFORT" "$COUNT" "$TOKENS" "$DUR" "$OUTCOME" "$NOTE" "$GATE" <<'PY'
import json, re, sys, datetime, subprocess, os
from pathlib import Path
sys.path.insert(0, sys.argv.pop(1))
import ops_ledger
out, repo, kind, task, purpose, model, effort, count, tokens, dur, outcome, note, gate = sys.argv[1:]
if kind in ops_ledger.SEALED_KINDS:
    sys.exit(f"ops-event: a {kind} event is written only by predict-gate.sh seal, revise or retire")
if gate and kind != "gate-refused":
    sys.exit(f"ops-event: a gate ({gate}) is written only on a gate-refused event, not on {kind}")
if gate and not re.fullmatch(r"[a-z][a-z0-9-]*:[a-z0-9][a-z0-9-]*", gate):
    sys.exit(f"ops-event: gate {gate!r} is not <tool>:<check> in lower case")
if kind == "door":
    if os.environ.get("OPS_TS"):  # it can date a work order's opening (decision.py architect_run, BK41)
        sys.exit("ops-event: a door event is stamped now: OPS_TS cannot back-date one")
    if task == "-" or purpose != "door":
        sys.exit("ops-event: a door event names its work order as task, and its purpose is door")
    if outcome not in ("fast", "normal", "look-around"):
        sys.exit(f"ops-event: a door event's outcome is fast, normal or look-around, not {outcome!r}")
    if not note.strip() or "\n" in note:
        sys.exit("ops-event: a door event's note is the door's reasons, in one line")
# BK68: a fix-round or andon event's own fields, in this order (written by decision.sh ask and backfill-rounds)
FIELDS = {"fix-round": ["round", "ask", "opener", "findings"],
          "andon": ["round", "andonKind", "path", "ask", "outsideGround"],
          # BK69: written by spend.sh record --look-report; the look's task is the event's own task field
          "look": ["look", "area", "signs", "reach", "read", "report", "verdict", "tally"]}
OPTIONAL = {"look": ["reachLevel"]}  # BK72: written last, only by spend.sh record --look-level
fields = os.environ.get("OPS_FIELDS")
if fields and kind not in FIELDS:
    sys.exit(f"ops-event: OPS_FIELDS is written only on a {' or '.join(FIELDS)} event, not on {kind}")
if kind in FIELDS:
    try:
        fields = json.loads(fields or "")
    except ValueError:
        fields = None
    if not isinstance(fields, dict) or sorted(set(fields) - set(OPTIONAL.get(kind, []))) != sorted(FIELDS[kind]):
        sys.exit(f"ops-event: a {kind} event needs OPS_FIELDS, a JSON object with {', '.join(FIELDS[kind])}"
                 f" ({'spend' if kind == 'look' else 'decision'}.sh writes it)")
if kind in ("fix-round", "andon"):  # BK68's own checks
    if os.environ.get("OPS_TS") and not note.startswith("backfilled from decisions "):
        sys.exit(f'ops-event: a back-dated {kind} event needs a note starting "backfilled from decisions <id>"')
    # BK68 fix round 1 (F2): each value of its kind
    from decision import ANDONS, OPENERS  # the one list of each
    did = re.compile(r"d\d{8}-[0-9a-f]{6}")  # the form decision.py gives ids (as predict-gate.py DECISION_ID)
    rnd = fields["round"]
    whole = isinstance(rnd, int) and not isinstance(rnd, bool) and rnd > 0
    bad = [k for k, ok in (
        ("round", whole or (kind == "andon" and rnd is None)),
        ("ask", isinstance(fields["ask"], str) and did.fullmatch(fields["ask"])),
        ("opener", kind != "fix-round" or fields["opener"] is None or fields["opener"] in OPENERS),
        ("findings", kind != "fix-round" or fields["findings"] is None or isinstance(fields["findings"], str)),
        ("andonKind", kind != "andon" or fields["andonKind"] in ANDONS),
        ("path", kind != "andon" or (isinstance(fields["path"], str) and fields["path"] != "")),
        ("outsideGround", kind != "andon" or fields["outsideGround"] in (True, False, None))) if not ok]
    if bad:
        sys.exit(f"ops-event: a {kind} event's OPS_FIELDS has a wrong {', '.join(bad)} (decision.sh writes it)")
    if os.environ.get("OPS_TS") and note.split(" ")[3:4] != [fields["ask"]]:
        sys.exit(f"ops-event: a back-dated {kind} event's note names its ask:"
                 f' "backfilled from decisions {fields["ask"]}"')
if kind == "look":  # BK69: each value of a look event (spend.sh record --look-report writes it)
    if os.environ.get("OPS_TS"):  # fix round 1 (F5): spend.sh refuses a back-dated look (F2)
        sys.exit("ops-event: a look event is not back-dated (OPS_TS): spend.sh writes it when the look ends")
    from spend import LOOK_LEVELS, LOOK_SIGNS, LOOK_VERDICTS  # the one list of each
    lid = re.compile(r"l\d{8}-[a-z0-9]+(-[a-z0-9]+)*-\d+")
    def paths(v):  # fix round 1 (F5): from the repository root, as spend.sh stores them
        return isinstance(v, list) and all(isinstance(x, str) and x and not x.startswith(("/", "~"))
                                           and ".." not in x.split("/") for x in v)
    look, tally = fields["look"], fields["tally"]
    n = tally.get("findings") if isinstance(tally, dict) else None
    bad = [k for k, ok in (
        ("look", isinstance(look, str) and lid.fullmatch(look)),
        ("area", isinstance(look, str) and isinstance(fields["area"], str)  # fix round 1 (F1): exactly
         and re.fullmatch(rf"l\d{{8}}-{re.escape(fields['area'])}-\d+", look)),
        ("signs", paths(fields["signs"]) and fields["signs"] and set(fields["signs"]) <= set(LOOK_SIGNS)),
        ("reach", paths(fields["reach"])),
        ("read", paths(fields["read"])),
        ("report", fields["report"] == f"looks/{look}.md"),
        ("verdict", fields["verdict"] in LOOK_VERDICTS),
        ("reachLevel", "reachLevel" not in fields or fields["reachLevel"] in LOOK_LEVELS),  # BK72
        ("tally", isinstance(tally, dict) and sorted(tally) == ["disposed", "findings"] and tally["disposed"] is None
         and isinstance(n, int) and not isinstance(n, bool) and n >= 0)) if not ok]
    if bad:
        sys.exit(f"ops-event: a look event's OPS_FIELDS has a wrong {', '.join(bad)} (spend.sh writes it)")
if outcome == "turn-cap":
    if kind != "agent-run":
        sys.exit(f"ops-event: turn-cap is an agent-run outcome, not a {kind} one")
    if not count.isdigit():
        sys.exit("ops-event: turn-cap needs count = the turns the agent used, as the harness reported them")
    m = re.match(r"briefed (\d+|-) of cap (\d+)\b", note)
    if not m:
        sys.exit('ops-event: turn-cap needs a note starting "briefed <N|-> of cap <M>"')
def num(v):
    try: return int(v)
    except ValueError: return None if v in ("-", "") else v
ev = {"ts": os.environ.get("OPS_TS") or datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
      "role": "engine", "kind": kind,
      "task": None if task == "-" else task, "purpose": purpose, "model": None if model == "-" else model,
      "effort": None if effort == "-" else effort, "count": num(count), "tokens": num(tokens), "durationS": num(dur),
      "outcome": None if outcome == "-" else outcome, "note": note or None,
      "commit": os.environ.get("OPS_COMMIT")
      or (repo and subprocess.run(["git", "-C", repo, "rev-parse", "--short", "HEAD"], capture_output=True,
                                  text=True).stdout.strip())
      or None}
if outcome == "turn-cap":
    ev["turnsBriefed"], ev["turnCap"] = num(m.group(1)), int(m.group(2))
if gate:
    ev["gate"] = gate
if kind in FIELDS:
    ev.update((k, fields[k]) for k in FIELDS[kind] + [k for k in OPTIONAL.get(kind, []) if k in fields])
receipt = os.environ.get("OPS_RECEIPT")
if not receipt and os.environ.get("OPS_RECEIPT_FILE"):  # BK50: predict-gate's way, no environment-string cap
    try:
        receipt = Path(os.environ["OPS_RECEIPT_FILE"]).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        sys.exit(f"ops-event: OPS_RECEIPT_FILE cannot be read: {e}")
if kind == "close-receipt" and not (receipt and os.environ.get("OPS_RECEIPT_CLOSE")):
    sys.exit("ops-event: a close-receipt event needs OPS_RECEIPT and OPS_RECEIPT_CLOSE (the time of its close)")
if os.environ.get("OPS_RECEIPT_CLOSE") and kind != "close-receipt":
    sys.exit(f"ops-event: OPS_RECEIPT_CLOSE is written only on a close-receipt event, not on {kind}")
if receipt:
    if kind not in ("work-order-closed", "close-receipt"):
        sys.exit(f"ops-event: a receipt is written only on a work-order-closed or close-receipt event, not on {kind}")
    try:
        ev["receipt"] = json.loads(receipt)
    except ValueError as e:
        sys.exit(f"ops-event: OPS_RECEIPT is not JSON: {e}")
    if not isinstance(ev["receipt"], dict):
        sys.exit("ops-event: OPS_RECEIPT is not a JSON object")
    if kind == "close-receipt":
        ev["close"] = os.environ["OPS_RECEIPT_CLOSE"]
ev = ops_ledger.append(Path(out), lambda events: ev, roots=[repo])
print(json.dumps(ev, ensure_ascii=False))
PY
