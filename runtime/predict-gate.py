#!/usr/bin/env python3
"""The predicted-moves gate: compare a structured prediction with what a repo measured, and refuse
any move nobody predicted. A stop rule enforced by a machine, not by an agent choosing to stop.

Why (2026-10-10): an engineer committed past a stop rule. The gap register moved 9 -> 11, no move
had been predicted, the engineer judged the move fine and committed. The prediction was prose, and
nothing compared it with the measurement.

Standard library only. Usage (normally through predict-gate.sh):

  predict-gate.py check [--prediction P] [--baseline B] --measured M [--override REASON] [--task ID]
  predict-gate.py close WORK-ORDER [--repo DIR] [--binding FILE] [--merged]
  predict-gate.py released WORK-ORDER [--repo DIR] [--binding FILE]   # the released files its commits changed
  predict-gate.py seal WORK-ORDER ROUND FILE [--repo DIR] [--report R]
  predict-gate.py revise|retire WORK-ORDER ROUND FILE --decision ID [--repo DIR]
  predict-gate.py seal-code WORK-ORDER ROUND [--repo DIR] -- GIT-COMMIT-ARGS   # the round's first code commit
  predict-gate.py verify-chain [--repo DIR | --ledger FILE]
  predict-gate.py hook                     # run by the pre-commit hook, inside the repo

The three files:
  P  moves.prediction.json (or .yaml when PyYAML is installed). Written before the first edit.
       {"moves": [{"what": KEY, "from": X, "to": Y, "scope": TEXT}, ...],
        "mustNotMove": [KEY, ...], "tolerance": 0, "baseline": FILE}
     A move says how its key moves by exactly one of: "to" (with "from" optional), "delta",
     "range" [lo, hi] (inclusive, the value after), "gone": true (the key is absent after), or
     nothing ("moves, any value", for a hash).
     KEY may hold * (any text) and ? (one character). Every other character, [ and ] included, is
     literal; the fnmatch escapes [[] and []] still read as [ and ]. "scope" is a label for the
     reader; it does not change matching.
     A key a move names is judged by that move even when a mustNotMove glob also matches it, so
     "mustNotMove": ["premium:*"] beside one predicted premium move means "no OTHER premium moves".
  B  moves.baseline.json  flat {KEY: value}, measured BEFORE the change.
  M  moves.measured.json  flat {KEY: value}, measured AFTER the change.

Rounds. A fix round names its files moves.prediction<R>.json, moves.measured<R>.json and, when it
has its own, moves.baseline<R>.json, where <R> is "." or "-" and a label (".fix3", "-fix2"). The
baseline is, in order: --baseline; the prediction's "baseline" field (a file name beside it, for a
round chained on another measurement, e.g. "moves.measured.built-v5.json"); moves.baseline<R>.json;
moves.baseline.json. `check` finds P and B beside M from M's round when they are not given.

close WORK-ORDER: see docs/PREDICT-GATE.md, "Closing a work order". Reads the record folder from git
at HEAD; refuses unless every top-level prediction names a move (or declares "noMoves": true, beside a
pair that moved 0 keys) and passes against its own round's measured file, and every top-level measured
file is part of a pair. history/ is listed, never checked.
Four exceptions need the owner's decision, cited in a `Prediction-approved: <decision id>` git
trailer on the commit that made them and answered in the project's decision ledger before that
commit: a prediction changed after its measurement; a commit touching history/ that is not before
the record's first measurement (the first commit that added a top-level measured file, over the
folder's whole history); a top-level prediction or measured file removed (deleted or renamed) in or
after that commit and absent at HEAD; a named baseline not committed before its prediction. A
decision asked with an approving option (decision.sh ask --approves) approves only when its answer
chose that option and its task is this work order; one asked without it keeps the older rule, an
answer agreed true, only when the ask is stamped before APPROVES_FROM and is not backfilled; one asked
without it on or after APPROVES_FROM, backfilled, or with no ts that reads as a time refuses. The latest
answer before the commit decides, and a backfilled one never approves; a backfilled answer, or one with no ts
that reads as a time, is the latest unless a real answer comes after it in its own ledger file (BK8). With the binding's code roots (signal.codeRoots, else records.codeRoots), the code-order rules:
each code commit of the work order (the first tracker id in its subject) comes after its round's
prediction commit and no later than that round's measurement, and none comes after the latest
measured file's commit. Ordered by commit time; judged only for work orders with a round whose
prediction is first committed on or after ORDER_FROM. An uncommitted or untracked change under the code
roots refuses any close, with no cut-off. Each refusal is listed with its id (refusal_id). The owner's
override names every refusal it covers: PREDICT_GATE_CLOSE_OVERRIDE="<reason> | covers: R-xxxxxx,...",
recorded as a `gate-refused` event first, with every refusal.
Running mode (runtime/run_mode.py, BK39): under a mode in force whose predictions dial is off (the owner's answered
decision), a record folder with no top-level prediction is not refused for that. The work-order-closed event records
the skip, starting run_mode.SKIP and naming the mode and its decision, with the sha256 of each top-level file of that
folder, which --merged compares. Every other refusal stands. No mode set, predictions on, or a mode not in force (a
note says why): as before.

close WORK-ORDER --merged (step 10): checks that the files the latest work-order-closed
event of the work order hashed (an overridden close's too) hash the same at HEAD; refuses when
there is no such event. These refusals have no override. In records mode it also checks the merge of
the code: the default branch (origin/HEAD's branch; with no remote, the checkout's branch, refused when
HEAD is detached or on any binding.branches.change branch; a pattern that starts with a placeholder
is only noted) held, at some commit on its
first-parent line, every change the work order made under the code roots. Its code head is the latest
measured seal's head; unsealed, the latest code commit naming it that is not on the default branch (the
records branch excluded; none: it passes, with a note). It passes when the code head is an ancestor, or
when merging it at the merge base or at one of the first 300 first-parent commits since then that
touch the code roots changes nothing under them (git merge-tree --write-tree, git 2.38 or later). A
code head not in the repository passes when the code roots at one of the latest 500 first-parent
commits are the trees its seal recorded (headTrees). The owner's override clears these merge
refusals, and only when no record-hash refusal is among them. No code roots: it passes, with a
note. It writes a `note` event, never a
work-order-closed one.

seal, revise, retire, verify-chain: docs/PREDICT-GATE.md, "Sealing". Each writes
one event to the project's ops ledger, under the ledger lock, chained to the line before it
(runtime/ops_ledger.py). close judges a sealed work order by them (docs/PREDICT-GATE.md, "Closing a
sealed work order").

Exit: 0 pass (or failed and overridden, recorded); 1 the gate refused; 2 bad input.
"""

from __future__ import annotations

import datetime
import fnmatch
import glob
import hashlib
import importlib.util
import json
import math
import os
import posixpath
import re
import subprocess
import sys
import tempfile
from pathlib import Path

PREDICTION_NAMES = ("moves.prediction.json", "moves.prediction.yaml", "moves.prediction.yml")
BASELINE_NAME = "moves.baseline.json"
MEASURED_NAME = "moves.measured.json"
ROUND = r"((?:[.-][A-Za-z0-9][A-Za-z0-9_.-]*)?)"
PREDICTION_RE = re.compile(rf"^moves\.prediction{ROUND}\.(?:json|ya?ml)$")
MEASURED_RE = re.compile(rf"^moves\.measured{ROUND}\.json$")
LEGACY_ESCAPE = re.compile(r"\[\[\]|\[\]\]")
HISTORY = "history"
CLOSE_OVERRIDE = "PREDICT_GATE_CLOSE_OVERRIDE"
TRAILER = "Prediction-approved"
FORCED_TRAILER = "Released-test-forced-by"  # BK75: released_view
DECISION_ID = re.compile(r"d\d{8}-[0-9a-f]{6}")
# The code-order rules judge only rounds whose prediction is first committed on or after this day:
# records made before /bakehouse:change said to commit the prediction first
# keep their result. Move it to the day the install takes this change if that is later.
ORDER_FROM = "2026-11-04"
# A Prediction-approved trailer's decision asked without --approves keeps the older rule (an answer agreed true,
# owner D1) only when the ask's own ts is before this instant; an ask on or after it refuses (work order B1). An
# ask that is backfilled, or whose ts is missing or does not read as a time, counts as on or after it: its stamp
# cannot prove it came first (B1 fix1). The owner may move it before release.
APPROVES_FROM = "2026-12-07T00:00:00+00:00"
ABSENT = object()


class BadInput(Exception):
    pass


def load(path: Path, text: str | None = None):
    if text is None:
        try:
            text = path.read_text(encoding="utf-8")
        except OSError as e:
            raise BadInput(f"cannot read {path}: {e.strerror}")
    if path.suffix in (".yaml", ".yml"):
        try:
            import yaml
        except ImportError:
            try:
                return json.loads(text)
            except ValueError:
                raise BadInput(f"{path} is YAML and PyYAML is not installed: write it as JSON")
        try:
            return yaml.safe_load(text)
        except yaml.YAMLError as e:
            raise BadInput(f"{path} is not valid YAML: {e}")
    try:
        return json.loads(text)
    except ValueError as e:
        raise BadInput(f"{path} is not valid JSON: {e}")


def flat(data, path: Path) -> dict:
    if not isinstance(data, dict):
        raise BadInput(f"{path} must be one JSON object of key -> value")
    for k, v in data.items():
        if isinstance(v, (dict, list)):
            raise BadInput(f"{path}: key {k!r} holds a {type(v).__name__}; values must be flat")
        if _num(v):  # 0.18.36: NaN and Infinity never equal themselves, and a huge integer cannot meet a float
            try:
                finite = math.isfinite(float(v))
            except OverflowError:
                finite = False
            if not finite:
                raise BadInput(f"{path}: key {k!r} holds {v if isinstance(v, float) else 'an integer too large'}"
                               "; a measured value is a finite number, or write it as a string")
    return data


def prediction_names(rnd: str) -> list:
    return [f"moves.prediction{rnd}{n[len('moves.prediction'):]}" for n in PREDICTION_NAMES]


def baseline_name(rnd: str, exists) -> str:
    """The round's own baseline when it has one, else the first round's."""
    own = f"moves.baseline{rnd}.json"
    return own if rnd and exists(own) else BASELINE_NAME


def key_matcher(pat: str):
    """`*` and `?` are wildcards; every other character, `[` and `]` included, is literal. The
    fnmatch escapes `[[]` and `[]]`, which predictions used for a literal bracket before, still read
    as `[` and `]`. A pattern equal to a key always matches that key."""
    literal = LEGACY_ESCAPE.sub(lambda m: m.group()[1], pat)
    if "*" not in literal and "?" not in literal:
        return lambda k: k == pat or k == literal
    parts = re.split(r"(\[\[\]|\[\]\]|\*|\?)", pat)
    rx = re.compile("".join({"[[]": r"\[", "[]]": r"\]", "*": ".*", "?": "."}.get(t) or re.escape(t)
                            for t in parts), re.S)
    return lambda k: k == pat or rx.fullmatch(k) is not None


def check_prediction(p, path: Path) -> dict:
    if not isinstance(p, dict):
        raise BadInput(f"{path} must be one object with 'moves' and 'mustNotMove'")
    unknown = set(p) - {"moves", "mustNotMove", "tolerance", "about", "baseline", "noMoves"}
    if unknown:
        raise BadInput(f"{path}: unknown field(s) {sorted(unknown)}")
    moves, mnm = p.get("moves") or [], p.get("mustNotMove") or []
    if not isinstance(moves, list) or not isinstance(mnm, list):
        raise BadInput(f"{path}: 'moves' and 'mustNotMove' must be lists")
    no_moves = p.get("noMoves", False)
    if not isinstance(no_moves, bool):
        raise BadInput(f"{path}: 'noMoves' must be true or false")
    if no_moves and moves:
        raise BadInput(f"{path}: 'noMoves' is true and the prediction lists {len(moves)} move(s); give one or the other")
    tol = p.get("tolerance", 0)
    # true is an int to Python, and Infinity or NaN would hide every numeric move: none of them is a tolerance. An
    # int is finite however long (math.isfinite cannot take one past a float's range), so only a float is checked
    if not _num(tol) or (isinstance(tol, float) and not math.isfinite(tol)) or tol < 0:
        raise BadInput(f"{path}: 'tolerance' must be a finite number >= 0 (not true or false)")
    for i, m in enumerate(moves):
        if not isinstance(m, dict) or not isinstance(m.get("what"), str):
            raise BadInput(f"{path}: move {i + 1} needs a 'what' key")
        extra = set(m) - {"what", "from", "to", "delta", "range", "gone", "scope"}
        if extra:
            raise BadInput(f"{path}: move {m['what']!r} has unknown field(s) {sorted(extra)}")
        kinds = [k for k in ("to", "delta", "range", "gone") if k in m]
        if len(kinds) > 1:
            raise BadInput(f"{path}: move {m['what']!r} gives {kinds}; give one of to/delta/range/gone")
        if "gone" in m and m["gone"] is not True:
            raise BadInput(f"{path}: move {m['what']!r}: 'gone' must be true")
        if "from" in m and "to" not in m:
            raise BadInput(f"{path}: move {m['what']!r} gives 'from' without 'to'")
        r = m.get("range")
        if r is not None and not (isinstance(r, list) and len(r) == 2 and all(_num(x) for x in r)):
            raise BadInput(f"{path}: move {m['what']!r}: 'range' must be [low, high], numbers")
        if "delta" in m and not _num(m["delta"]):
            raise BadInput(f"{path}: move {m['what']!r}: 'delta' must be a number")
    base = p.get("baseline")
    if base is not None and not (isinstance(base, str) and base.endswith(".json") and base == Path(base).name
                                 and base != ".json"):
        raise BadInput(f"{path}: 'baseline' must be the name of a .json file beside the prediction")
    for k in mnm:
        if not isinstance(k, str):
            raise BadInput(f"{path}: every mustNotMove entry must be a key")
        if any(m["what"] == k for m in moves):
            raise BadInput(f"{path}: {k!r} is both in mustNotMove and predicted to move")
    return {"moves": moves, "mustNotMove": mnm, "tolerance": tol, "baseline": base, "noMoves": no_moves}


def no_move_refusal(named: int, no_moves: bool, moved) -> str | None:
    """Why a prediction that names no move is refused; None when it is accepted. named: the moves it names;
    moved: the keys its measured pair moved, or None when it has no readable pair. A prediction that names
    no move is accepted only when it declares "noMoves": true and its measured pair moved 0 keys. Shared by
    close, records-check and the stop check."""
    if named:
        return None
    if not no_moves:
        return ("names no move: a change predicts what it moves (a round that moves nothing declares "
                '"noMoves": true)')
    if moved is None:
        return ("declares noMoves and has no measured pair: noMoves is accepted only beside its measured pair, "
                "showing 0 moved keys")
    if moved:
        return f"declares noMoves, and {moved} key(s) moved: each one is an unpredicted move"
    return None


def missed_refusals(name: str, missed: list, text: str | None) -> list:
    """The owner's rule Q3, option C (2026-11-15): close refuses until every predicted move that did not
    happen (check's section 2) has a one-line reason, written by the engineer, in the round's
    moves.missed<R>.json beside its measured file: {"<key>": "<reason>"}. A predicted new key that never
    appears is one of them. name: that file's path in the repository; missed: compare's "missed" rows;
    text: the file's text at HEAD, or None when it is not there. Each refusal names the file and the key."""
    keys = {k: why for _, k, _, _, why in missed}
    if text is None:
        return [f"{name}: no reason for {k}, a predicted move that did not happen ({why}); the file is not in git "
                'at HEAD. Write {"<key>": "<reason>"}, one line each, and commit it' for k, why in keys.items()]
    try:
        reasons = json.loads(text)
    except ValueError as e:
        return [f"{name} is not one JSON object of key -> reason: {e}"]
    if not isinstance(reasons, dict):
        return [f"{name} is not one JSON object of key -> reason"]
    out = []
    for k, why in keys.items():
        r = reasons.get(k)
        if k not in reasons:
            out.append(f"{name}: no reason for {k}, a predicted move that did not happen ({why})")
        elif not isinstance(r, str):
            out.append(f"{name}: the reason for {k} is not text")
        elif not r.strip():
            out.append(f"{name}: the reason for {k} is empty")
        elif len(r.strip().splitlines()) > 1:
            out.append(f"{name}: the reason for {k} is not one line")
    out += [f"{name}: {k} was not missed in this round: a reason is written only for a predicted move that did "
            "not happen" for k in reasons if k not in keys]
    return out


def pair_moved(pred_name: str, pred: dict, exists, text) -> int | None:
    """The keys the prediction's measured pair moved, or None when the measured file or the baseline of its
    round is absent or does not read. exists(name) and text(name) read the files beside the prediction."""
    rnd = PREDICTION_RE.match(pred_name).group(1)
    meas_n = f"moves.measured{rnd}.json"
    base_n = pred["baseline"] or baseline_name(rnd, exists)
    if not (exists(meas_n) and exists(base_n)):
        return None
    try:
        base = flat(load(Path(base_n), text(base_n)), Path(base_n))
        meas = flat(load(Path(meas_n), text(meas_n)), Path(meas_n))
    except (BadInput, OSError, ValueError):
        return None
    return compare(pred, base, meas)["moved"]


def _num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def same(a, b, tol) -> bool:
    if _num(a) and _num(b):
        return abs(a - b) <= tol
    if isinstance(a, bool) != isinstance(b, bool):
        return False  # true == 1 to Python; a measured true and a 1 are different values
    return a == b


def show(v) -> str:
    return "(absent)" if v is ABSENT else json.dumps(v)


def expected(m: dict) -> str:
    if "to" in m:
        return (f"{json.dumps(m['from'])} -> " if "from" in m else "-> ") + json.dumps(m["to"])
    if "delta" in m:
        return f"change of {m['delta']:+}"
    if "range" in m:
        return f"after in [{m['range'][0]}, {m['range'][1]}]"
    if "gone" in m:
        return "-> (absent)"
    return "moves, any value"


def matches(m: dict, before, after, tol) -> str | None:
    """None when the move happened as predicted; else why not."""
    if "to" in m:
        if "from" in m and not same(before, m["from"], tol):
            return f"baseline was {show(before)}, the prediction said {json.dumps(m['from'])}"
        return None if same(after, m["to"], tol) else f"it reached {show(after)}"
    if "delta" in m:
        if not (_num(before) and _num(after)):
            return "a delta needs numbers before and after"
        return None if abs((after - before) - m["delta"]) <= tol else f"it changed by {after - before:+}"
    if "range" in m:
        lo, hi = m["range"]
        if not _num(after):
            return f"it reached {show(after)}, not a number"
        return None if lo - tol <= after <= hi + tol else f"it reached {show(after)}"
    if "gone" in m:
        return None if after is ABSENT else f"it reached {show(after)}"
    return None


def compare(pred: dict, base: dict, meas: dict) -> dict:
    tol = pred["tolerance"]
    keys = sorted(set(base) | set(meas))
    moved = {
        k for k in keys
        if (k in base) != (k in meas) or not same(base.get(k), meas.get(k), tol)
    }
    out = {"keys": len(keys), "moved": len(moved), "hit": [], "missed": [], "wrong": [],
           "unpredicted": [], "breach": [], "unmeasured": []}
    covered = set()
    for m in pred["moves"]:
        hit = key_matcher(m["what"])
        hits = [k for k in keys if hit(k)]
        if not hits:
            out["missed"].append((m, m["what"], ABSENT, ABSENT, "no measured key matches it"))
            continue
        for k in hits:
            covered.add(k)
            before, after = base.get(k, ABSENT), meas.get(k, ABSENT)
            if k not in moved:
                out["missed"].append((m, k, before, after, "it did not move"))
                continue
            why = matches(m, before, after, tol)
            out["wrong" if why else "hit"].append((m, k, before, after, why))
    predicted = set(covered)  # a key a move names is judged by that move, not by a mustNotMove glob
    for pat in pred["mustNotMove"]:
        hit = key_matcher(pat)
        hits = [k for k in keys if hit(k)]
        if not hits:
            out["unmeasured"].append(pat)
        for k in hits:
            if k in predicted:
                continue
            covered.add(k)
            if k in moved:
                out["breach"].append((pat, k, base.get(k, ABSENT), meas.get(k, ABSENT)))
    out["unpredicted"] = [(k, base.get(k, ABSENT), meas.get(k, ABSENT)) for k in sorted(moved - covered)]
    out["failures"] = len(out["wrong"]) + len(out["unpredicted"]) + len(out["breach"]) + len(out["unmeasured"])
    return out


def report(r: dict, files: dict) -> str:
    lines = ["Predicted-moves gate", f"  prediction: {files['prediction']}",
             f"  baseline:   {files['baseline']}", f"  measured:   {files['measured']}",
             f"Keys measured: {r['keys']}. Keys that moved: {r['moved']}.", ""]

    def section(title, rows, stops):
        lines.append(f"{title}: {len(rows)}." + (" Each one stops the commit." if stops and rows else ""))
        lines.extend(f"  - {row}" for row in rows)
        lines.append("")

    def scope(m):
        return f" [scope: {m['scope']}]" if m.get("scope") else ""

    section("1. Predicted, and it happened",
            [f"{k}: {show(b)} -> {show(a)}. Predicted: {expected(m)}.{scope(m)}"
             for m, k, b, a, _ in r["hit"]], False)
    section("2. Predicted, and it did not happen (reported; does not stop)",
            [f"{k}: {show(b)} -> {show(a)}. Predicted: {expected(m)}. Not met: {why}.{scope(m)}"
             for m, k, b, a, why in r["missed"]], False)
    if r["missed"]:  # the owner's rule Q3: close needs a reason for each one
        lines[-1:] = ["  Close needs a one-line reason for each one, written by the engineer, in the round's "
                      'moves.missed<R>.json beside the measured file: {"<key>": "<reason>"}.', ""]
    section("3. Predicted to move, and it moved to a different value",
            [f"{k}: {show(b)} -> {show(a)}. Predicted: {expected(m)}. Not met: {why}.{scope(m)}"
             for m, k, b, a, why in r["wrong"]], True)
    section("4. Moved, and nobody predicted it",
            [f"{k}: {show(b)} -> {show(a)}." for k, b, a in r["unpredicted"]], True)
    section("5. Must not move, and it moved",
            [f"{k}: {show(b)} -> {show(a)} (rule: {pat})." for pat, k, b, a in r["breach"]], True)
    section("6. Must not move, and it was not measured, so it is unproven",
            [f"{pat}: no key in the baseline or the measured file matches it." for pat in r["unmeasured"]], True)
    if r["failures"]:
        lines.append(f"Result: REFUSED. {r['failures']} line(s) in sections 3 to 6. "
                     "An unpredicted move goes to the owner. Do not edit the prediction, a test or an "
                     "output to make this pass; a new prediction needs the owner's go.")
    elif r["missed"]:  # first project, 2 Dec: a bare PASS read as done with every predicted move missed
        lines.append(f"Result: PASS. {len(r['missed'])} predicted move(s) did not happen (section 2): close refuses "
                     "until each has a one-line reason in the round's moves.missed<R>.json.")
    else:
        lines.append("Result: PASS. Every move was predicted, and nothing in mustNotMove moved.")
    return "\n".join(lines)


def project_of(folder):
    """The project of the repository at folder (runtime/locator.py), or None when it has no team. Asked
    about folder itself, as ops-event.sh asks, so the ledger close and seal read is the one ops-event.sh
    writes."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import locator
    try:
        return locator.find(folder, {k: v for k, v in os.environ.items() if k != "CLAUDE_PROJECT_DIR"})
    except locator.SetupNeeded as e:
        raise BadInput(str(e))


def ops_event(repo: Path, kind: str, task: str, purpose: str, count, note: str, gate: str | None = None,
              receipt: dict | None = None, close: str | None = None) -> str | None:
    """One line in the repository's ops ledger, outcome done. Returns an error text when it could
    not be written. receipt: a work-order-closed event's close receipt (records-check.py receipt); close: a
    close-receipt event's close time (records-check.py --backfill-receipts). The receipt goes to ops-event.sh in
    a temporary file (OPS_RECEIPT_FILE), removed after the write: one environment string is capped on Linux
    (131,072 bytes), and a receipt can be larger (BK50)."""
    env = dict(os.environ, OPS_REPO=str(repo))
    for k in ("OPS_RECEIPT", "OPS_RECEIPT_FILE", "OPS_RECEIPT_CLOSE"):
        env.pop(k, None)
    held = None
    try:
        if receipt is not None:
            try:
                fd, held = tempfile.mkstemp(prefix="ops-receipt-", suffix=".json")
                with os.fdopen(fd, "w", encoding="utf-8") as f:
                    json.dump(receipt, f, ensure_ascii=False)
            except OSError as e:  # the blind review's N1: the file, not ops-event.sh, failed
                return f"cannot write the close receipt: {e.strerror or e}"
            env["OPS_RECEIPT_FILE"] = held
        if close is not None:
            env["OPS_RECEIPT_CLOSE"] = close
        p = subprocess.run([str(Path(__file__).resolve().parent / "ops-event.sh"), kind, task or "-", purpose,
                            "-", "-", str(count), "-", "-", "done", note] + ([gate] if gate else []),
                           capture_output=True, text=True, env=env)
    except OSError as e:
        return f"cannot run ops-event.sh: {e.strerror}"
    except ValueError as e:  # a receipt text UTF-8 cannot hold (a lone surrogate): refused with its cause, no traceback
        return f"cannot write the close receipt: {e}"
    finally:
        if held:
            try:
                os.unlink(held)
            except OSError:
                pass
    return None if p.returncode == 0 else (p.stderr.strip() or f"ops-event.sh exit {p.returncode}")


def record_override(reason: str, task: str, repo: Path, r: dict, gate: str = "predict-gate:check") -> str | None:
    """Write the override to the ops ledger. Returns an error text when it could not be written."""
    note = (f"predicted-moves gate overridden: {reason} | refused lines: wrong {len(r['wrong'])}, "
            f"unpredicted {len(r['unpredicted'])}, mustNotMove moved {len(r['breach'])}, "
            f"unmeasured {len(r['unmeasured'])}; first: "
            + "; ".join(k for k, _, _ in r["unpredicted"][:3]))
    return ops_event(repo, "gate-refused", task, "predicted-moves gate overridden", r["failures"], note, gate)


def refusal_event(gate: str, purpose: str, note: str, task: str | None, count, path, whole: bool = False):
    """One gate-refused event for a refusal that stands (docs/PROJECT-TEAM.md, "Gate refusals"). Best
    effort, waiting up to gate_event.COMMAND_WAIT_S: the gate has refused already, so a failed write changes nothing it prints or returns
    but one stderr line (gate_event.lost). Never called from run_check, which records-check also runs on every
    register build."""
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import gate_event
        gate_event.lost("predict-gate", gate, gate_event.refused(
            gate, purpose, note, task=None if task in (None, "-") else task, count=count, path=str(path), wait=None,
            **({"note_chars": None} if whole else {})))
    except Exception:  # noqa: BLE001, S110 - the event reports a refusal; it never changes one
        pass


def refused_lines(r: dict) -> str:
    return (f"wrong {len(r['wrong'])}, unpredicted {len(r['unpredicted'])}, mustNotMove moved {len(r['breach'])}, "
            f"unmeasured {len(r['unmeasured'])}; first: " + "; ".join(k for k, _, _ in r["unpredicted"][:3]))


def named_baseline(pred_path: Path, text: str | None = None) -> str | None:
    """The prediction's own "baseline" field, or None."""
    return check_prediction(load(pred_path, text), pred_path)["baseline"]


def run_check(pred_path: Path, base_path: Path, meas_path: Path, override: str, task: str,
              texts: dict | None = None, repo: Path | None = None, result: dict | None = None,
              gate: str = "predict-gate:check") -> int:
    texts = texts or {}
    pred = check_prediction(load(pred_path, texts.get("prediction")), pred_path)
    base = flat(load(base_path, texts.get("baseline")), base_path)
    meas = flat(load(meas_path, texts.get("measured")), meas_path)
    r = compare(pred, base, meas)
    if result is not None:
        result.update(r, named=len(pred["moves"]), noMoves=pred["noMoves"])
    print(report(r, {"prediction": pred_path, "baseline": base_path, "measured": meas_path}))
    if not r["failures"]:
        if override:
            print("The override was not needed and was not recorded.")
        return 0
    if not override:
        return 1
    repo = repo or Path(subprocess.run(["git", "-C", str(pred_path.parent), "rev-parse", "--show-toplevel"],
                                       capture_output=True, text=True).stdout.strip() or pred_path.parent)
    err = record_override(override, task, repo, r, gate)
    if err:
        print(f"\nOVERRIDE REFUSED: it could not be recorded in the ops ledger ({err}). "
              "An override is never silent, so the gate stays refused.")
        return 1
    print(f"\nOVERRIDDEN by the owner, recorded in the ops ledger: {override}")
    return 0


def git(repo, *args, check=True, env=None) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=check, env=env)


def run_hook(repo=None, env=None, paths=(), team=None) -> int:
    """Inside a repo, at pre-commit: check every staged moves.measured<R>.json against its round's
    prediction in the index. A measured file with no prediction of its round, that no prediction
    names as its baseline, is refused: a measurement that is not part of the record goes in a
    history/ folder, which the hook skips. The one commit-time check: `bakehouse record commit` runs it too,
    on a record folder in the records worktree (repo), with its own index (env: GIT_INDEX_FILE), on the staged
    files under paths only; team: the project's folder, whose ledger an override and a refusal event go to."""
    repo = repo or Path(git(".", "rev-parse", "--show-toplevel").stdout.strip())
    team = team or repo
    staged = git(repo, "diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z",
                 *(["--", *paths] if paths else []), env=env).stdout.split("\0")
    rounds, stray = set(), []
    for f in staged:
        m = MEASURED_RE.match(Path(f).name)
        if not m:
            continue
        parts = Path(f).parent.parts
        if HISTORY not in parts:
            rounds.add((str(Path(f).parent), m.group(1)))
        elif not holds_prediction(repo, parts[:parts.index(HISTORY)], env):
            stray.append(f)  # close checks history/ only directly inside a record folder
    if not rounds and not stray:
        return 0
    override = os.environ.get("PREDICT_GATE_OVERRIDE", "").strip()  # only spaces is no override (0.18.36)
    task = os.environ.get("PREDICT_GATE_TASK", "-")
    worst = 0
    refused = []  # what stopped the commit; an override that could not be recorded is not counted here
    for f in stray:
        refused.append(f)
        print(f"\nPredicted-moves gate: REFUSED. {f} is staged in a {HISTORY}/ folder whose parent holds no "
              f"moves.prediction*: close lists only <record>/{HISTORY}/ and refuses a moves file in any other "
              "subfolder of a record.")
        worst = 1
    for folder, rnd in sorted(rounds):
        d = Path(folder)

        def staged_text(name):
            p = git(repo, "show", f":{(d / name).as_posix()}", check=False, env=env)
            return p.stdout if p.returncode == 0 else None

        pred_name = next((n for n in prediction_names(rnd) if staged_text(n) is not None), None)
        measured = f"moves.measured{rnd}.json"
        print(f"\n== {folder}" + (f" (round {rnd})" if rnd else ""))
        if rnd and pred_name is None:
            if measured in named_baselines(repo, d, staged_text, env):
                print(f"{measured}: a prediction in this folder names it as its baseline; not a round.")
                continue
            print(f"Predicted-moves gate: REFUSED. {folder}/{measured} is staged, and no "
                  f"moves.prediction{rnd}.json is in the index beside it. A measurement that is not part "
                  f"of the record goes in {folder}/{HISTORY}/ (git mv).")
            worst = 1
            refused.append(f"{folder}/{measured}")
            continue
        try:
            named = named_baseline(repo / d / pred_name, staged_text(pred_name)) if pred_name else None
        except BadInput:
            named = None  # reported by the check below
        base_name = named or baseline_name(rnd, lambda n: staged_text(n) is not None)
        missing = [n for n, t in ((f"moves.prediction{rnd}.json", pred_name),
                                  (base_name, staged_text(base_name))) if t is None]
        if missing:
            print(f"Predicted-moves gate: REFUSED. {folder}/{measured} is staged, and "
                  f"{', '.join(missing)} is not in the index beside it. A measurement with no "
                  "prediction or no baseline cannot be checked.")
            worst = 1
            refused.append(f"{folder}/{measured}")
            continue
        texts = {"prediction": staged_text(pred_name), "baseline": staged_text(base_name),
                 "measured": staged_text(measured)}
        try:
            rc = run_check(repo / d / pred_name, repo / d / base_name, repo / d / measured,
                           override, task, texts, team, gate="predict-gate:hook")
            if rc and not override:
                refused.append(f"{folder}/{measured}")
        except BadInput as e:
            print(f"Predicted-moves gate: bad input: {e}")
            rc = 1
            refused.append(f"{folder}/{measured} (bad input)")
        worst = max(worst, rc)
    if worst:
        # paths: `bakehouse record commit` ran this check, so its exception is that command again (R0.3 D4)
        again = "bakehouse record commit <record folder> -m ..." if paths else "git commit ..."
        print("\nCommit stopped by the predicted-moves gate. Owner-approved exception only: "
              f'PREDICT_GATE_OVERRIDE="<reason>" [PREDICT_GATE_TASK=<id>] {again}')
    if refused:
        refusal_event("predict-gate:hook", "predicted-moves commit refused",
                      f"predicted-moves gate stopped a commit: {len(refused)} refused; " + "; ".join(refused[:3]),
                      task, len(refused), team)
    return worst


def holds_prediction(repo: Path, parts: tuple, env=None) -> bool:
    """True when the folder made of parts has a moves.prediction* of its own in the index."""
    if not parts:
        return False
    d = Path(*parts)
    names = git(repo, "ls-files", "--cached", "-z", "--", f"{d.as_posix()}/", env=env).stdout.split("\0")
    return any(n and Path(n).parent == d and PREDICTION_RE.match(Path(n).name) for n in names)


def named_baselines(repo: Path, d: Path, staged_text, env=None) -> set:
    """The baseline names the predictions in the index at folder d give in their "baseline" field."""
    names = git(repo, "ls-files", "--cached", "-z", "--", f"{d.as_posix()}/", env=env).stdout.split("\0")
    out = set()
    for n in names:
        if n and Path(n).parent == d and PREDICTION_RE.match(Path(n).name):
            try:
                b = named_baseline(repo / n, staged_text(Path(n).name))
            except BadInput:
                continue
            if b:
                out.add(b)
    return out


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def find_binding(repo: Path, binding_arg: str | None, project) -> dict:
    if binding_arg:
        path = Path(binding_arg)
    else:
        if project is None:
            raise BadInput(f"{repo} has no team (no .team/binding.json), so there is no binding")
        path = project.binding
    try:
        b = json.loads(path.read_text())
    except OSError as e:
        raise BadInput(f"cannot read the binding {path}: {e.strerror}")
    except ValueError as e:
        raise BadInput(f"the binding {path} is not valid JSON: {e}")
    if not isinstance(b, dict):
        raise BadInput(f"the binding {path} is not a JSON object")
    return b


def runs_where(project, b: dict, repo: Path) -> tuple[Path, str, str]:
    """locator.runs_location: (the checkout that holds the record folders, their folder in it, the mode)."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import locator
    try:
        return locator.runs_location(project, b, repo)
    except locator.BadRuns as e:
        raise BadInput(str(e))


def code_roots(b: dict) -> list | None:
    """locator.code_roots: signal.codeRoots, else records.codeRoots, else None. A malformed records.codeRoots is
    bad input, so nothing is closed or sealed."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import locator
    try:
        return locator.code_roots(b)
    except locator.BadCodeRoots as e:
        raise BadInput(str(e))


def record_name(b: dict, wo: str, reviews=None) -> tuple[str, str, "re.Pattern"]:
    """(reviews, the name's glob, the name's exact pattern) of the work order's record folder: `reviews` +
    `reviewName`. {date} must be a date (YYYY-MM-DD), {n} is 1, {id} is the work order; any other placeholder
    is one path part. The one reader of the name: close finds folders by it, and the dispatch hook refuses a
    change engineer's `Record folder:` that does not match it (0.18.11). reviews None reads the binding's."""
    reviews = (b.get("reviews") if reviews is None else reviews) or "axis/runs/"
    name = b.get("reviewName") or "{date}-{id}-step{n}-review"
    if not isinstance(reviews, str) or os.path.isabs(reviews) or ".." in Path(reviews).parts:
        raise BadInput(f"binding reviews {reviews!r} is not a folder inside the repository")
    if not isinstance(name, str):
        raise BadInput(f"binding reviewName {name!r} is not a name")
    fill = {"date": "*", "id": glob.escape(wo), "n": "1"}
    pattern = re.sub(r"\{(\w+)\}", lambda m: fill.get(m.group(1), "*"), name)
    rx = {"date": r"\d{4}-\d{2}-\d{2}", "id": re.escape(wo), "n": "1"}
    exact = re.compile("".join(rx.get(t[1:-1], r"[^/]+") if re.fullmatch(r"\{\w+\}", t) else re.escape(t)
                               for t in re.split(r"(\{\w+\})", name) if t))
    return reviews, pattern, exact


def record_folders(repo: Path, b: dict, wo: str, reviews=None) -> tuple[str, list]:
    """(the glob, the matching folders) for the work order (record_name). repo and reviews: where runs_where
    says the record folders are (the records worktree and runs/ in records mode); reviews None reads the
    binding's `reviews`."""
    reviews, pattern, exact = record_name(b, wo, reviews)
    found = sorted(p for p in (repo / reviews).glob(pattern) if p.is_dir() and exact.fullmatch(p.name))
    return f"{reviews.rstrip('/')}/{pattern}", found


def ledger_paths(ledger) -> list:
    """The ops ledger's files: ledger is one file, a list of them in read order (locator.ledger_files), or None."""
    return [] if ledger is None else list(ledger) if isinstance(ledger, (list, tuple)) else [ledger]


def ledger_lines(ledger) -> list:
    """Every text line of the ledger's files, in read order; a file that cannot be read gives none."""
    lines = []
    for f in ledger_paths(ledger):
        try:
            lines += f.read_text(encoding="utf-8").splitlines()
        except OSError:
            pass
    return lines


def write_ledger(project) -> Path:
    """The ops ledger file this writer appends to (locator.writer_file): BadInput when none can be written."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import locator
    try:
        return project.write_file("ops_ledger")
    except locator.SetupNeeded as e:
        raise BadInput(str(e))


def read_ledger(project) -> list:
    """The ops ledger's files in read order (locator.ledger_files); BadInput when its format cannot be read."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import locator
    try:
        return project.read_files("ops_ledger")
    except locator.SetupNeeded as e:
        raise BadInput(str(e))


def closed_hashes(ledger, wo: str) -> dict:
    """sha256 -> work order, for every prediction and measured file an earlier close of ANOTHER work
    order recorded. ledger: one file, or the ledger's files in read order."""
    out = {}
    lines = ledger_lines(ledger)
    for line in lines:
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if isinstance(ev, dict) and ev.get("kind") == "work-order-closed" and ev.get("task") != wo:
            for h in re.findall(r"sha256:([0-9a-f]{64})", ev.get("note") or ""):
                out.setdefault(h, ev.get("task"))
    return out


def decisions(project) -> tuple[dict, Path | None]:
    """(decision id -> {ask, answers, outcomes}, the ledger file) for the project, read by decision.py."""
    if project is None:
        return {}, None
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import decision
    return decision.decisions(project)


def when(ts) -> datetime.datetime | None:
    try:
        t = datetime.datetime.fromisoformat(ts)
    except (TypeError, ValueError):
        return None
    return t if t.tzinfo else t.astimezone()


def trailer_values(repo: Path, commit: str) -> list:
    """The values of the commit's Prediction-approved trailers: git's own trailer block, never the subject."""
    out = git(repo, "log", "-1", f"--format=%(trailers:key={TRAILER},valueonly,separator=%x00)", commit).stdout
    return [v.strip() for v in out.rstrip("\n").split("\0") if v.strip()]


def approval(repo: Path, commit: str, decided: dict, wo: str) -> tuple[list, str | None]:
    """(the decision ids the commit cites, None) when every one is answered, before the commit's
    committer time, with its approving option and asked for this work order (an ask with no approving
    option: answered agreed true); else (ids, why not)."""
    ids = trailer_values(repo, commit)
    if not ids:
        return [], f"no '{TRAILER}: <decision id>' trailer"
    at = when(git(repo, "log", "-1", "--format=%cI", commit).stdout.strip())
    for i in ids:
        if not DECISION_ID.fullmatch(i):
            return ids, f"'{TRAILER}: {i}' does not name a decision id (d<yyyymmdd>-<6 hex>)"
        why = decision_refusal(decided, i, wo, at)
        if why:
            return ids, why
    return ids, None


def decision_refusal(decided: dict, i: str, wo: str, at, before: str = "the commit") -> str | None:
    """Why decision i does not approve an exception for work order wo at time at; None when it does
    (D1: answered before at, with its approving option and asked for wo; an ask with no approving option, asked
    before APPROVES_FROM: answered agreed true, and asked on or after it, backfilled, or with no readable ts: refused;
    never an assumed answer, which is the PM's, not the owner's; the latest answer decides, and a backfilled one
    never approves; which answer is the latest: the owner's rule d20261206-b1cfb4, below). Shared by close's trailers and by revise and retire. "Before" includes the same instant: every stamp is whole seconds, so an
    answer written just before the revise (or the commit) can carry its stamp."""
    d = decided.get(i)
    if not d:
        return f"decision {i} is not in the decision ledger"
    # the latest answer (the owner's rule, d20261206-b1cfb4; B1's F10, F11, F13): decision.latest_answer, shared
    # with spend.py's approvals (BK16)
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import decision
    last = decision.latest_answer(d["answers"], at)
    if last is None:
        return f"decision {i} has no answer recorded before {before}"
    ask = d["ask"]
    if last.get("assumed"):
        return f"decision {i}: an assumed yes, not the owner's"
    # a backfilled answer's stamp was set by hand, so it cannot show it came before at: the latest answer still
    # decides (a later backfilled "no" stops an earlier "yes"), and a backfilled one never approves (B1 fix3)
    if last.get("backfilled"):
        return (f"decision {i}: its latest answer before {before} is backfilled, so it cannot show it came before "
                f"{before}: ask a new decision, or record the owner's answer again from the same writer (an answer "
                f"in another writer's ledger file does not decide over it)")
    if not when(last.get("ts")):
        return (f"decision {i}: its latest answer before {before} has no ts that reads as a time, so it cannot show "
                f"it came before {before}: ask a new decision, or record the owner's answer again from the same "
                f"writer (an answer in another writer's ledger file does not decide over it)")
    if ask.get("approves") is None:
        if (asked := when(ask.get("ts"))) and asked >= datetime.datetime.fromisoformat(APPROVES_FROM):
            return (f"decision {i} was asked without --approves on or after {APPROVES_FROM}, so it cannot "
                    f"approve: ask one with --task {wo} --approves <option>")
        if ask.get("backfilled") or not asked:
            return (f"decision {i} was asked without --approves and its ask "
                    f"{'is backfilled' if ask.get('backfilled') else 'has no ts that reads as a time'}, so it cannot "
                    f"show it was asked before {APPROVES_FROM}: ask one with --task {wo} --approves <option>")
        if last.get("agreed") is not True:
            return f"decision {i}: the latest answer before {before} is not agreed true"
        return None
    if ask.get("task") != wo:
        return f"decision {i} was asked for {ask.get('task') or 'no work order'}, not {wo}"
    import decision
    if decision.norm(last.get("choice")) != decision.norm(ask["approves"]):
        return (f"decision {i}: the latest answer before {before} chose {last.get('choice')!r}, "
                f"not the approving option {ask['approves']!r}")
    return None


def rounds(repo, folder: str, ref: str = "HEAD") -> list:
    """[[first commit time of the round's top-level prediction, last commit time of its top-level
    measured file], ...] over the folder's whole history: a round later moved to history/ or removed
    counts. A round label used again reads as one round. Commit times are the committer's. Public:
    records-check reads it too."""
    out = {}
    at = None
    log = git(repo, "log", "--reverse", "--no-renames", "--format=@%cI", "--name-status", ref, "--",
              f":(glob){glob.escape(folder)}/moves.*").stdout
    for line in log.split("\n"):
        if line.startswith("@"):
            at = when(line[1:])
            continue
        status, _, path = line.partition("\t")
        if not path or status[:1] not in ("A", "M"):
            continue
        name = path.rsplit("/", 1)[-1]
        if m := PREDICTION_RE.match(name):
            r = out.setdefault(m.group(1), [None, None])
            r[0] = r[0] or at
        elif m := MEASURED_RE.match(name):
            out.setdefault(m.group(1), [None, None])[1] = at
    return list(out.values())


def code_order(repo: Path, roots: list, form, wo: str, folders: list, rec: Path | None = None) -> list:
    """Refusals of the code-order rules, by commit time, not ancestry: a lane
    branch merges after the record is committed on the run branch. Only a work order with a round whose
    prediction is first committed on or after ORDER_FROM is judged, and only its code after the earlier
    rounds' last record commit. rec: the checkout that holds the record folders (the records worktree in records
    mode), else repo."""
    rs = [r for f in folders for r in rounds(rec or repo, f) if r[0]]
    new = [r for r in rs if r[0].date().isoformat() >= ORDER_FROM]
    if not new:
        return []
    old_end = max((max(t for t in r if t) for r in rs if r[0].date().isoformat() < ORDER_FROM), default=None)
    latest = max((r[1] for r in rs if r[1]), default=None)
    # records-check's id_search: the tracker id form as a search for a whole token
    body = re.sub(r"(\$|\\Z)$", "", re.sub(r"^(\^|\\A)", "", form)) if isinstance(form, str) else re.escape(wo)
    rx = re.compile(rf"(?<![A-Za-z0-9])(?:{body})(?![A-Za-z0-9])")
    out = []
    for line in git(repo, "log", "HEAD", "--no-merges", "--format=%H%x09%cI%x09%s", "--", *roots).stdout.splitlines():
        h, at, subject = line.split("\t", 2)
        m = rx.search(subject)
        t = when(at)
        if not m or m.group() != wo or (old_end and t <= old_end):
            continue
        if latest is None or t > latest:
            out.append(f"code commit {h[:8]} ({at}) comes after the latest measured file's commit "
                       f"({latest.isoformat() if latest else 'none'}): measure it in a new round")
        elif not any(r[0] < t <= r[1] for r in new if r[1]):
            out.append(f"code commit {h[:8]} ({at}) has no round whose prediction was committed before it and "
                       "measured no later: a round commits its prediction before its first code edit")
    return out


def merged_check(repo: Path, ledger, wo: str) -> tuple[list, list, list]:
    """Step 10: (refusals, matched files, notes) for the record at HEAD against the latest
    work-order-closed event of the work order. Its sha256 values only. repo: the checkout that holds the
    record (the records worktree in records mode), as the close hashed its paths there. ledger: one file, or the
    ledger's files in read order."""
    lines = ledger_lines(ledger)
    ledger = (ledger_paths(ledger) or [None])[0]  # named by its first file, the ledger itself
    evs = []
    for line in lines:
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if isinstance(ev, dict) and ev.get("kind") == "work-order-closed" and ev.get("task") == wo:
            evs.append(ev)
    if not evs:
        return [(f"no work-order-closed event for {wo} in {ledger or '(no ledger)'}: --merged compares the "
                 f"record with step 9's close, so run `predict-gate.sh close {wo}` first")], [], []
    note = evs[-1].get("note") or ""
    pairs = re.findall(r"(\S+) sha256:([0-9a-f]{64})", note) + re.findall(r"baseline (\S+) \(sha256 ([0-9a-f]{64})\)", note)
    if not pairs:
        return [(f"the work-order-closed event at {evs[-1].get('ts')} hashes no file, so --merged has nothing to "
                 f"compare: run `predict-gate.sh close {wo}`")], [], []
    refused, matched = [], []
    for path, h in pairs:
        blob = subprocess.run(["git", "-C", str(repo), "cat-file", "blob", f"HEAD:{path}"], capture_output=True, check=False)
        got = sha256(blob.stdout) if blob.returncode == 0 else None
        if got == h:
            matched.append(f"{path} sha256:{h}")
        else:
            refused.append(f"{path}: " + ("not in git at HEAD" if got is None else
                                          f"sha256 {got} at HEAD; the close at {evs[-1].get('ts')} recorded {h}"))
    return refused, matched, [f"compared with the work-order-closed event at {evs[-1].get('ts')}"]


MERGE_WALK_CAP = 300  # first-parent commits of the default branch that --merged merges the job's code changes into
HEAD_TREES_WALK = 500  # first-parent commits of the default branch searched for a gone code head's sealed trees


class OldGit(Exception):
    """git merge-tree --write-tree is not supported (git older than 2.38)."""


class NoMerge(Exception):
    """git merge-tree --write-tree failed for another reason (its first error line)."""


def default_head(repo: Path, b: dict, wo: str) -> tuple[str | None, str, str | None, str | None]:
    """(the ref --merged reads as the default branch, its short name for the notes, a refusal or None, a note or
    None). A remote called origin: origin/HEAD's branch, refused when origin/HEAD is unset; remotes but none called
    origin: refused. No remote: the checkout's branch, refused when HEAD is detached or on a job branch
    (binding.branches.change with each placeholder read as any text, ignoring case). A pattern that starts with a
    placeholder would match any branch, so it refuses only this work order's own job branch (its {id} filled with
    the work order, every other placeholder any text), and the note says other job branches cannot be told apart.
    A pattern that starts with a placeholder and has no {id} refuses nothing, with the same note."""
    remotes = git(repo, "remote", check=False).stdout.split()
    if remotes:
        if "origin" not in remotes:
            return None, "", (f"this repository's remotes ({', '.join(remotes)}) include none called origin, so "
                              "--merged cannot tell which branch is the default one (it reads origin/HEAD)"), None
        r = git(repo, "symbolic-ref", "-q", "refs/remotes/origin/HEAD", check=False).stdout.strip()
        if not r.startswith("refs/remotes/origin/") or git(repo, "rev-parse", "-q", "--verify", r,
                                                           check=False).returncode:
            return None, "", ("origin/HEAD is not set, so --merged cannot tell which branch is the default one: set "
                              "it once with `git remote set-head origin <the branch pull requests go into>` (`git "
                              "remote set-head origin -a` asks the remote, over the network), then run it again"), None
        return r, r.removeprefix("refs/remotes/"), None, None
    branch = git(repo, "symbolic-ref", "-q", "--short", "HEAD", check=False).stdout.strip()
    if not branch:
        return None, "", ("this repository has no remote, so --merged reads the checkout's branch as the default one, "
                          "and HEAD is detached: check out the default branch, then run it again"), None
    name = f"the checkout's branch {branch}"
    change = b.get("branches").get("change") if isinstance(b.get("branches"), dict) else None
    if not isinstance(change, str):
        return "HEAD", name, None, None
    loose = change.startswith("{")
    if loose:  # read as any text, a leading placeholder matches every branch: only this work order's own is told
        job = re.sub(r"\{(\w+)\}", lambda m: wo if m.group(1) == "id" else "*", change)
    else:  # any work order's job branch, this one's or the next one's
        job = re.sub(r"\{(\w+)\}", "*", change)
    if (not loose or "{id}" in change) and fnmatch.fnmatchcase(branch.lower(), job.lower()):
        whose = "this work order's job branch" if loose else "a job's branch"
        return None, "", (f"this repository has no remote, so --merged reads the checkout's branch as the default "
                          f"one, and the checkout is on {branch}, {whose} (binding.branches.change): "
                          "check out the default branch, then run it again"), None
    if loose:
        return "HEAD", name, None, (f"binding.branches.change ({change}) starts with a placeholder, so another "
                                    "work order's job branch cannot be told from the default one: run --merged on "
                                    "the default branch")
    return "HEAD", name, None, None


def plain_roots(roots: list) -> list:
    """The code roots as repository paths: `./src/`, `/src/` and `src/` are `src`; `.` is "" (the whole tree)."""
    out = []
    for r in roots:
        n = posixpath.normpath(r).lstrip("/")
        out.append("" if n in (".", "") else n)
    return out


def job_code_commit(repo: Path, base: str, head: str, roots: list) -> str:
    """A commit holding the job's code changes and nothing else: the merge base's tree with everything under the code
    roots replaced by the code head's (a root absent at the head is left out), parent the merge base. Built from both
    trees' listings into a temporary index, never from pathspecs, so any spelling of a root, a file or symlink root,
    a gitlink and a sparse checkout all work; a fixed identity and date, so it never reads the user's config.
    NoMerge when git cannot build it."""
    tops = [n.encode() for n in plain_roots(roots)]

    def under(path: bytes) -> bool:
        return any(t == b"" or path == t or path.startswith(t + b"/") for t in tops)

    def listing(commit: str) -> list:
        out = subprocess.run(["git", "-C", str(repo), "ls-tree", "-r", "-z", "--full-tree", commit],
                             capture_output=True, check=True).stdout
        return [e for e in out.split(b"\0") if e]  # b"<mode> <type> <id>\t<path>"

    with tempfile.TemporaryDirectory() as t:
        stamp = "2000-01-01T00:00:00+00:00"
        env = dict(os.environ, GIT_INDEX_FILE=str(Path(t) / "index"), GIT_AUTHOR_NAME="bakehouse",
                   GIT_AUTHOR_EMAIL="bakehouse@localhost", GIT_COMMITTER_NAME="bakehouse",
                   GIT_COMMITTER_EMAIL="bakehouse@localhost", GIT_AUTHOR_DATE=stamp, GIT_COMMITTER_DATE=stamp)
        try:
            entries = ([e for e in listing(base) if not under(e.split(b"\t", 1)[1])]
                       + [e for e in listing(head) if under(e.split(b"\t", 1)[1])])
            # core.splitIndex=false: a split temporary index would leave a shared index file in the real .git
            subprocess.run(["git", "-C", str(repo), "-c", "core.splitIndex=false", "update-index", "-z", "--index-info"],
                           input=b"".join(e + b"\0" for e in entries), capture_output=True, check=True, env=env)
            tree = git(repo, "-c", "core.splitIndex=false", "write-tree", env=env).stdout.strip()
            return git(repo, "commit-tree", tree, "-p", base, "-m", "bakehouse --merged: the job's code changes",
                       env=env).stdout.strip()
        except subprocess.CalledProcessError as e:
            err = e.stderr.decode("utf-8", "replace") if isinstance(e.stderr, bytes) else (e.stderr or "")
            raise NoMerge(f"cannot build the commit of the job's code changes: {err.strip() or e}")


def merge_notes(repo: Path, base: str, head: str, roots: list) -> list:
    """Notes beside --merged's answer: a code root in neither the merge base nor the code head (a misspelt root
    checks nothing), and files the job changed under the code roots that a repository merge driver merges (git's
    merge, which --merged reads, follows the driver, so one that keeps one side can pass before the merge)."""
    out = []
    for r, n in zip(roots, plain_roots(roots)):
        if not n and r.strip() not in (".", "./"):
            out.append(f"the code root {r} names the whole repository, so --merged checks every file: write it . "
                       "if that is meant, else correct it in the binding")
        if n and all(git(repo, "cat-file", "-e", f"{c}:{n}", check=False).returncode for c in (base, head)):
            out.append(f"the code root {r} is in neither the merge base nor the code head: check its spelling in the "
                       "binding, since --merged checks nothing under it")
    changed = [x for x in subprocess.run(["git", "-C", str(repo), "diff", "-z", "--name-only", "--no-renames", base,
                                          head], capture_output=True, check=False)
               .stdout.decode("utf-8", "replace").split("\0") if x]
    tops = plain_roots(roots)
    changed = [f for f in changed if any(t == "" or f == t or f.startswith(t + "/") for t in tops)]
    if changed:
        got = subprocess.run(["git", "-C", str(repo), "check-attr", "-z", "--stdin", "merge"],
                             input="".join(f + "\0" for f in changed).encode(), capture_output=True, check=False)
        parts = got.stdout.decode("utf-8", "replace").split("\0")
        drivers = {}
        for i in range(0, len(parts) - 2, 3):  # path, attribute, value
            if parts[i + 2] not in ("unspecified", "set", "unset", "text", "binary", "union"):
                drivers.setdefault(parts[i + 2], []).append(parts[i])
        for d, fs in drivers.items():
            out.append(f"{len(fs)} file(s) the job changed use the merge driver {d} (.gitattributes): "
                       + ", ".join(fs[:5]) + ("; and more" if len(fs) > 5 else "") + ". git's merge, which --merged "
                       "reads, follows it, so check by hand that those changes are on the default branch")
    return out


def merged_at(repo: Path, commit: str, job: str, commit_tree: str | None = None) -> tuple[bool, list]:
    """(True, []) when git's own merge of job (job_code_commit: the job's code changes and nothing else) into commit
    writes nothing anywhere in the tree and conflicts nowhere: commit already held every change the job made under
    the code roots, wherever the default branch has since moved those files. Else (False, the files the merge would
    change or that conflict, anywhere). Renames and directory renames are on, whatever the user's config says.
    OldGit when git cannot run `merge-tree --write-tree`; NoMerge when it fails otherwise."""
    p = subprocess.run(["git", "-C", str(repo), "-c", "merge.renames=true", "-c", "merge.directoryRenames=true",
                        "-c", "merge.renameLimit=7000", "merge-tree", "--write-tree", "-z", "--name-only", commit, job],
                       capture_output=True, check=False)
    if p.returncode not in (0, 1):
        import locator
        if locator.lacks_merge_tree(p.returncode, p.stderr.decode("utf-8", "replace")):
            raise OldGit(git(repo, "--version", check=False).stdout.strip() or "this git")
        raise NoMerge((p.stderr.decode("utf-8", "replace").strip().split("\n") or [""])[0]
                      or f"exit {p.returncode}")
    # -z --name-only: the tree id, then each conflicted path, each ended by NUL, then an empty field
    first = p.stdout.split(b"\0\0", 1)[0].split(b"\0")
    tree = first[0].decode().strip()
    own = commit_tree or git(repo, "rev-parse", f"{commit}^{{tree}}").stdout.strip()
    if p.returncode == 0 and tree == own:
        return True, []
    files = [x.decode("utf-8", "replace") for x in first[1:] if x] if p.returncode == 1 else []
    files += [x for x in subprocess.run(["git", "-C", str(repo), "diff", "-z", "--name-only", "--no-renames", commit,
                                         tree], capture_output=True, check=False)
              .stdout.decode("utf-8", "replace").split("\0") if x and x not in files]
    return False, files


def gone_head(repo: Path, target: str, name: str, wo: str, head: str, trees: dict | None) -> tuple[list, list]:
    """merge_refusals for a code head not in the repository (a host squash, its branch deleted, never fetched): the
    trees its measured seal recorded (headTrees) at one of the latest HEAD_TREES_WALK first-parent commits of the
    default branch."""
    fetch = ("fetch the branch that holds it (or the host's pull-request ref, when the branch was deleted), then "
             "run --merged again")
    if not trees or all(v is None for v in trees.values()):
        return [f"the code head of {wo}, {head[:8]}, is not in this repository, and its seal holds no code trees: "
                + fetch], []
    roots = list(trees)
    line = git(repo, "rev-list", "--first-parent", f"--max-count={HEAD_TREES_WALK}", target).stdout.split()
    ask = "".join(f"{c}:{r.rstrip('/')}\n" for c in line for r in roots)
    got = subprocess.run(["git", "-C", str(repo), "cat-file", "--batch-check=%(objectname)"], input=ask,
                         capture_output=True, text=True, check=False).stdout.split("\n")
    for i, c in enumerate(line):
        at = {r: (None if x.endswith(" missing") else x) for r, x in zip(roots, got[i * len(roots):])}
        if at == trees:
            return [], [f"the code head of {wo}, {head[:8]}, is not in this repository; the code roots at {c[:8]} on "
                        f"the default branch ({name}) are the trees its measured seal recorded (headTrees)"]
    return [f"the code head of {wo}, {head[:8]}, is not in this repository, and the code roots at none of the latest "
            f"{len(line)} first-parent commits of the default branch ({name}) are the trees its measured seal "
            "recorded: " + fetch], []


def merge_refusals(repo: Path, ledger, wo: str, roots: list | None, form, b: dict) -> tuple[list, list]:
    """Records mode, step 10, the code's half: (refusals, notes) for whether the default branch's first-parent line
    once held every change the work order made under the code roots. Its code head: the head of its latest live
    measured seal; unsealed, the latest code commit naming it that is not on the default branch, on any branch but
    the records branch (none: it passes, with a note). It passes when the code head is an ancestor of the default
    branch, or when git's merge of the job's code changes (job_code_commit) writes nothing anywhere at the merge base,
    at one of the first MERGE_WALK_CAP first-parent commits since then, oldest first, or at the tip: a squash, a
    rebase, later changes to the same files, a later revert and a squash into a file the default branch moved out of
    the code roots all pass. Every refusal here is the owner's to override."""
    if not roots:
        return [], ["the binding names no code roots, so the merge of the code was not checked"]
    target, name, why, note = default_head(repo, b, wo)
    if why:
        return [why], []
    refusals, notes = merge_check(repo, ledger, wo, roots, form, target, name)
    return refusals, notes + ([note] if note else [])


def merge_check(repo: Path, ledger, wo: str, roots: list, form, target: str, name: str) -> tuple[list, list]:
    """merge_refusals once the default branch is known: target, the ref; name, its short name for the lines."""
    head = trees = None
    _, evs, _ = sealed_state(ledger, wo)
    measured = [e for e in evs if e.get("kind") in ("sealed", "revised") and e.get("fileKind") == "measured"
                and isinstance(e.get("path"), str) and not retire_of(e, evs)]
    if measured:
        m = latest_measured(measured)[0]
        head, trees, how = m.get("head"), m.get("headTrees"), "its latest measured seal's head"
    if not head:  # the records branch holds no code: its commits name the work order too
        import locator
        rb = locator.RECORDS_BRANCH
        named = [h for h, subject in (x.split("\t", 1) for x in git(
            repo, "log", f"--exclude={rb}", "--branches", f"--exclude=*/{rb}", "--remotes", f"^{target}",
            "--no-merges", "--format=%H%x09%s", "--", *roots, check=False).stdout.splitlines())
            if names_wo(subject, wo, form)]
        if not named:
            return [], [f"no code commit under the code roots that names {wo} is off the default branch ({name}): "
                        "none is left to merge"]
        head, how = named[0], f"the latest code commit naming {wo} off the default branch"
    if code_trees(repo, head, roots) is None:
        return gone_head(repo, target, name, wo, head, trees)
    if is_ancestor(repo, head, target):
        return [], [f"the code head of {wo}, {head[:8]} ({how}), is on the default branch ({name})"]
    base = git(repo, "merge-base", target, head, check=False).stdout.strip()
    notes = merge_notes(repo, base, head, roots) if base else []
    since = [target, *([f"^{base}"] if base else [])]
    literal = dict(os.environ, GIT_LITERAL_PATHSPECS="1")
    # first the first-parent commits that touch the code roots, as 0.18.5 walked them (a squash many unrelated
    # commits after the base is reached); then every other first-parent commit, since a squash into a file the
    # default branch moved out of the code roots touches none of them. Each: the commit and its tree
    near = git(repo, "rev-list", "--first-parent", "--reverse", *since, "--",
               *[n or "." for n in plain_roots(roots)], env=literal).stdout.split()
    walk = [x.split() for x in git(repo, "log", "--first-parent", "--reverse", "--format=%H %T", *since)
            .stdout.splitlines() if x.strip()]
    tip = git(repo, "rev-parse", target).stdout.strip()
    try:
        # no merge base: the code head itself, which git refuses to merge as unrelated histories (NoMerge)
        job = job_code_commit(repo, base, head, roots) if base else head
        tries = ([[base, None]] if base else []) + [[c, None] for c in near[:MERGE_WALK_CAP]]
        seen = {c for c, _ in tries}
        tries += [x for x in walk[:MERGE_WALK_CAP] if x[0] not in seen]
        if tip not in {c for c, _ in tries}:
            tries.append([tip, None])
        for c, t in tries:
            if merged_at(repo, c, job, t)[0]:
                return [], [f"the code head of {wo}, {head[:8]} ({how}), is not an ancestor of the default branch "
                            f"({name}), and {c[:8]} on its first-parent line already held every change it made under "
                            "the code roots: git's merge of those changes there writes nothing"] + notes
        files = merged_at(repo, target, job)[1]
    except OldGit as e:
        return [f"{e} cannot run `git merge-tree --write-tree`, which --merged needs when the code head {head[:8]} "
                f"of {wo} is not an ancestor of the default branch ({name}), as after a squash or a rebase: git "
                "2.38 or later is needed"], notes
    except NoMerge as e:
        return [f"git merge-tree could not compute the merge of the code head {head[:8]} of {wo} on the default branch "
                f"({name}): {e}"], notes
    if len(walk) > MERGE_WALK_CAP or len(near) > MERGE_WALK_CAP:
        return [f"the code head of {wo}, {head[:8]} ({how}), is not an ancestor of the default branch ({name}), and "
                f"the walk reached its cap of {MERGE_WALK_CAP} first-parent commits since "
                f"{base[:8] if base else 'the start of its history'} with none holding every change it made: walked {min(len(near), MERGE_WALK_CAP)} of the {len(near)} that touch "
                f"the code roots and the first {min(len(walk), MERGE_WALK_CAP)} of all {len(walk)}, and the tip"], notes
    return [f"the code of {wo} is not on the default branch ({name}): its code head {head[:8]} ({how}) is not an "
            f"ancestor of it, and neither {base[:8] if base else 'a merge base (it has none)'} nor any of the {len(walk)} first-parent "
            f"commit(s) since then held every change it made under the code roots; git's merge of those changes at "
            f"{name} would still change {len(files)} file(s): " + ", ".join(files[:10])
            + (f"; and {len(files) - 10} more" if len(files) > 10 else "")], notes



# ---------- close of a SEALED work order ----------

def ledger_refusals(ledger: Path | None, wo: str, project=None) -> list:
    """Run on EVERY close, before close decides whether the work order is sealed: the ledger
    must read whole, and the ledger file must still begin with the ledger its last commit holds. A
    ledger file that is gone reads as empty, so its committed lines refuse. The refusals name the ledger by its
    path in the project's records worktree, as records-check does, so a refusal's id does not change with the
    spelling of the ledger's path (a symbolic link); a ledger outside it, by its file name under a prefix that
    says so (locator.ledger_name), never a machine path. ledger: one file, or the ledger's files in read order, each
    judged on its own (each writer file is its own chain)."""
    import locator
    ol = ledger_module()
    out = []
    for ledger in ledger_paths(ledger):
        name = locator.ledger_name(ledger, project)
        whole, text = ol.verify(ledger) if ledger.is_file() else (True, "")
        if not whole:
            out.append(f"the ops ledger {name} is BROKEN, and close did not write it: "
                       + " ".join(x.removeprefix("Chain: ") for x in text.split("\n"))
                       + f" The owner decides its repair, through a decision (decision.sh ask --task {wo} "
                       "--approves <option>); close judges nothing on it until verify-chain is whole")
        blob = ol.committed(ledger)
        if blob is not None and not (ledger.read_bytes() if ledger.is_file() else b"").startswith(blob):
            out.append(f"the ledger {name} differs from its last commit in lines that commit holds: a committed "
                       "line was edited, moved or removed")
    return out


def sealed_scan(ledger, held_elsewhere=frozenset()) -> dict:
    """Everything sealed_state reads from one ledger, parsed once: HEAD's ledger events, every Sealed-line
    trailer whose line HEAD's ledger no longer holds (with that line, read from its commit), and the
    ledger file's lines no commit holds. A caller that judges many work orders (records-check) makes it once
    per run, so each work order only filters it. Given the ledger's files in read order, each file is scanned on
    its own (its own anchors) and the scans are joined in that order. A trailer's line is held when any of the
    files holds it at HEAD (held_elsewhere): `git log --follow` can read a new writer file as a copy of another
    and show that one's trailers in its history."""
    ol = ledger_module()
    if isinstance(ledger, (list, tuple)):
        held = {ol.line_sha(x) for f in ledger for x in ol.lines_of(ol.committed(f) or b"")}
        scans = [sealed_scan(f, held) for f in ledger]
        return {k: [x for sc in scans for x in sc[k]] for k in ("head", "removed", "loose")}
    blob = ol.committed(ledger)
    head_lines = ol.lines_of(blob or b"")
    at_head = {ol.line_sha(x): x for x in head_lines}
    removed, old = [], {}
    for commit, digest, rel in ol.sealed_trailers(ledger):
        if digest in at_head or digest in held_elsewhere:
            continue
        if (commit, rel) not in old:
            old[commit, rel] = ol.lines_of(ol.committed_at(ledger, commit, rel) or b"")
        line = next((x for x in old[commit, rel] if ol.line_sha(x) == digest), None)
        if line is not None:
            removed.append((commit, ol.parse(line)))
    held = set(head_lines)
    raw = ledger.read_bytes() if ledger.is_file() else b""  # a deleted ledger file reads as empty: it never unseals
    return {"head": [ol.parse(x) for x in head_lines], "removed": removed,
            "loose": [ol.parse(x) for x in ol.lines_of(raw) if x not in held]}


def sealed_state(ledger, wo: str, scan: dict | None = None) -> tuple[bool, list, list]:
    """(sealed, the work order's sealed events in the ledger at HEAD, refusals). One answer for close and
    records-check. Sealed is a fact in git, by any writer: the ledger at HEAD
    holds a sealed, revised or retired line of the work order, or a Sealed-line trailer in the ledger's
    history names one (read from HEAD's ledger, or, when HEAD no longer holds it, from that commit's own;
    then it refuses as removed). An event of the work order in the ledger file that no commit holds yet
    also counts, and refuses until a new seal anchors; deleting lines never unseals. ledger: one file, or the
    ledger's files in read order (sealed_scan)."""
    if not ledger_paths(ledger):
        return False, [], []
    ol = ledger_module()

    def mine(e):
        return isinstance(e, dict) and e.get("kind") in ol.SEALED_KINDS and e.get("task") == wo

    scan = scan or sealed_scan(ledger)
    kept = [e for e in scan["head"] if mine(e)]
    removed = [(c, e) for c, e in scan["removed"] if mine(e)]
    loose = [e for e in scan["loose"] if mine(e)]
    if not (kept or removed or loose):
        return False, [], []
    refused = [f"a sealed event of {wo} was removed after its commit: {c[:8]} sealed its {e.get('kind')} "
               f"{e.get('fileKind')} {e.get('path')}, and the ledger at HEAD no longer holds that line"
               for c, e in removed]
    if loose:
        refused.append(f"{len(loose)} sealed event(s) of {wo} are not in a commit of the ledger: close counts only "
                       "committed seals; seal again, so the anchor commits a new line")
    return True, kept, refused


def history_path(path: str) -> str:
    return (Path(path).parent / HISTORY / Path(path).name).as_posix()


def retire_of(e: dict, evs: list) -> dict | None:
    """The retired event that retired the seal or revise e, or None when e is live. The one answer to "is
    this seal retired?", for close, records-check and the sealer. A retire applies to the seals of its bytes
    at <folder>/history/<name> that come before it in the ledger (evs, in ledger order, holding e itself).
    A seal of the same bytes after that retire is a new, live seal. A retire of the bytes of the chain's latest
    seal or revise of that path (a revised prediction) retires every earlier seal and revise of the chain too."""
    if not isinstance(e.get("path"), str):
        return None
    i = next(n for n, x in enumerate(evs) if x is e)
    want, last = history_path(e["path"]), e
    for r in evs[i + 1:]:
        if r.get("kind") in ("sealed", "revised") and r.get("path") == e["path"]:
            last = r
        elif r.get("kind") == "retired" and r.get("path") == want \
                and r.get("sha256") in (e.get("sha256"), last.get("sha256")):
            return r
    return None


def blob_sha(repo: Path, ref_path: str) -> str | None:
    p = subprocess.run(["git", "-C", str(repo), "cat-file", "blob", ref_path], capture_output=True, check=False)
    return sha256(p.stdout) if p.returncode == 0 else None


def disk_tree(folder: Path) -> dict:
    """{path inside folder: git's mode} for the files on disk (runs "local": the record is never in git). A
    symbolic link is listed with mode 120000 and not followed."""
    out = {}
    for top, dirs, files in os.walk(folder):
        for n in dirs + files:
            p = Path(top) / n
            if p.is_symlink() or n in files:
                out[p.relative_to(folder).as_posix()] = "120000" if p.is_symlink() else "100644"
    return out


def rec_bytes(rec: Path, ref: str | None, path: str) -> bytes | None:
    """A record file's bytes at ref in rec; ref None reads the disk (runs "local"). None when it is not there."""
    if ref is None:
        p = Path(rec) / path
        return p.read_bytes() if p.is_file() and not p.is_symlink() else None
    got = subprocess.run(["git", "-C", str(rec), "cat-file", "blob", f"{ref}:{path}"], capture_output=True, check=False)
    return got.stdout if got.returncode == 0 else None


def rec_sha(rec: Path, ref: str | None, path: str) -> str | None:
    data = rec_bytes(rec, ref, path)
    return None if data is None else sha256(data)


def is_ancestor(repo: Path, a: str, b: str) -> bool:
    return git(repo, "merge-base", "--is-ancestor", a, b, check=False).returncode == 0


def names_wo(subject: str, wo: str, form) -> bool:
    """The subject's first tracker id is the work order: code_order's tie (locator.names_wo, the one rule)."""
    import locator
    return locator.names_wo(subject, wo, form)


def head_refusal(repo: Path, ref: str, head: str, sealed_trees: dict | None, roots: list, wo: str | None = None,
                 form=None) -> str | None:
    """Why the code at ref is not the code the latest measurement read; None when it is. By code-root tree:
    a head on ref's first-parent line is compared with ref itself; a head a merge brought in, with that
    merge's lane parent; a head ref cannot reach (not merged, or amended away), with ref and every merged
    lane parent."""
    have = code_trees(repo, head, roots)
    want = have or sealed_trees
    if want is None:
        return (f"the sealed head {head[:8]} is not in this repository, and its seal holds no code trees: fetch "
                "the lane branch that holds it (git fetch <lane clone> <branch>), then close again")
    merges = git(repo, "rev-list", "--first-parent", "--merges", ref).stdout.split()
    if have is not None and is_ancestor(repo, head, ref):
        full = git(repo, "rev-parse", head).stdout.strip()
        if full in git(repo, "rev-list", "--first-parent", ref).stdout.split():
            return None if code_trees(repo, ref, roots) == want else (
                f"the sealed head {head[:8]} is on {ref}'s own line, and the code at {ref} differs from the code "
                "it measured: code came after the latest measurement; measure it in a new round")
        for m in reversed(merges):
            if is_ancestor(repo, head, f"{m}^2"):
                if code_trees(repo, f"{m}^2", roots) != want:
                    return (f"the sealed head {head[:8]} was merged by {m[:8]}, and that merge's lane parent holds "
                            "other code than the latest measurement read: measure it in a new round")
                # the same work order's code committed straight on ref after the merge
                after = git(repo, "log", "--first-parent", "--no-merges", "--format=%H%x09%s", f"{m}..{ref}",
                            "--", *roots).stdout.splitlines()
                late = [h for h, s in (x.split("\t", 1) for x in after) if wo and names_wo(s, wo, form)]
                if late:
                    return (f"code commit {late[-1][:8]} names {wo}, touches the code roots and came on {ref}'s own "
                            f"line after the merge {m[:8]} of its measured lane: measure it in a new round")
                # the same work order's code a later merge brought in (0.18.36): a second merge of the same lane
                later = git(repo, "log", "--no-merges", "--format=%H%x09%s", f"{m}..{ref}", "--",
                            *roots).stdout.splitlines()
                late = [h for h, s in (x.split("\t", 1) for x in later) if wo and names_wo(s, wo, form)]
                return None if not late else (
                    f"code commit {late[-1][:8]} names {wo}, touches the code roots and came into {ref} by a later "
                    f"merge, after the merge {m[:8]} of its measured lane: measure it in a new round")
    if any(code_trees(repo, c, roots) == want for c in [ref] + [f"{m}^2" for m in merges[:100]]):
        return None
    return (f"the sealed head {head[:8]} is not merged into {ref}, or was amended: no code at {ref} or at a merged "
            "lane's parent equals the code the latest measurement read")


ROUND_NUMBER = re.compile(r"(?:fix|r)([0-9]+)")


def round_number(label) -> int | None:
    """A round label's place in the round order: "first" is 0; "fix<N>" and "r<N>" are N (the two naming
    schemes in use); any other label has no place (None)."""
    if label == "first":
        return 0
    m = ROUND_NUMBER.fullmatch(label) if isinstance(label, str) else None
    return int(m.group(1)) if m else None


def latest_measured(measured: list) -> tuple[dict | None, str | None]:
    """(the latest measurement, a note or None). measured: the live measured seals, in ledger order. When every
    label is "first", "fix<N>" or "r<N>" and their numbers differ, the latest is the last seal of the
    highest-numbered round (round_number), not the last seal in the ledger: a late seal of an earlier round is
    not the latest measurement. Otherwise (a free label such as "v2" or "built", or fix5 beside r5) the latest is
    the last seal in the ledger, as before, and the note says so. Never a refusal: free labels are allowed."""
    labels = list(dict.fromkeys(e.get("round") for e in measured))
    nums = [round_number(x) for x in labels]
    if len(labels) > 1:
        if None not in nums and len(set(nums)) == len(nums):
            top = labels[nums.index(max(nums))]
            return [e for e in measured if e.get("round") == top][-1], None
        return measured[-1], ("the round labels of the measured seals (" + ", ".join(map(str, labels))
                              + ") cannot be ordered by round number (first = 0, fixN or rN = N, each number "
                              "once), so the latest measurement is the last one sealed: "
                              + str(measured[-1].get("path")))
    return (measured[-1] if measured else None), None


def sealed_stale(repo: Path, ref: str, evs: list, roots: list | None, wo: str | None = None,
                 form=None) -> tuple[bool, str | None]:
    """records-check's stale rule for a sealed work order (point 6): (True, why) when the code at ref is not
    the code its latest measured seal read, by head_refusal; (True, None) when it is; (False, None) for a
    work order with no sealed event. It compares commits and trees, never times."""
    ol = ledger_module()
    mine = [e for e in evs if isinstance(e, dict) and e.get("kind") in ol.SEALED_KINDS]
    if not mine:
        return False, None
    measured = [e for e in mine if e.get("kind") in ("sealed", "revised") and e.get("fileKind") == "measured"
                and isinstance(e.get("path"), str) and not retire_of(e, mine)]
    if not measured or not roots:
        return True, None
    m = latest_measured(measured)[0]
    if not m.get("head"):
        return True, f"{m['path']}: the latest measured seal names no head commit"
    return True, head_refusal(repo, ref, m["head"], m.get("headTrees"), roots, wo, form)


def round_baselines(repo: Path, at_head: dict, folder: Path, ref: str | None = "HEAD") -> set:
    """The paths at HEAD that a top-level prediction of folder uses as its round's baseline: its "baseline"
    field, else baseline_name, as close pairs them. ref None: on disk (runs "local")."""
    names = {Path(p).name for p in at_head if Path(p).parent == folder}
    out = set()
    for n in sorted(names):
        if not PREDICTION_RE.match(n):
            continue
        try:
            named = named_baseline(folder / n, (rec_bytes(repo, ref, (folder / n).as_posix()) or b"").decode(
                "utf-8", "replace"))
        except BadInput:
            named = None  # close's check reports it
        out.add((folder / (named or baseline_name(PREDICTION_RE.match(n).group(1), lambda x: x in names))).as_posix())
    return out


def baseline_refusals(rec: Path, ref: str, evs: list) -> list:
    """For each measured file's latest live seal: the baseline close pairs with that file at ref (the round's
    prediction's "baseline" field, else baseline_name) holds the bytes the seal's check read
    (check.baselineSha256). One rule for close and records-check. A seal written before baselineSha256 existed
    is not judged; a round whose prediction or baseline is not at ref is left to close's own check. ref None: the
    record on disk (runs "local")."""
    latest = {}
    for e in evs:
        if e.get("kind") in ("sealed", "revised") and e.get("fileKind") == "measured" \
                and isinstance(e.get("path"), str) and not retire_of(e, evs):
            latest[e["path"]] = e
    out = []
    for path, e in sorted(latest.items()):
        want, m = (e.get("check") or {}).get("baselineSha256"), MEASURED_RE.match(Path(path).name)
        if not want or not m:
            continue
        folder = Path(path).parent

        def at(n):
            return rec_sha(rec, ref, (folder / n).as_posix())

        pred = next((n for n in prediction_names(m.group(1)) if at(n)), None)
        if pred is None:
            continue
        try:
            named = named_baseline(folder / pred, rec_bytes(rec, ref, (folder / pred).as_posix()).decode(
                "utf-8", "replace"))
        except BadInput:
            continue  # close's check reports it
        base = (folder / (named or baseline_name(m.group(1), lambda n: at(n) is not None))).as_posix()
        got = rec_sha(rec, ref, base)
        if got is not None and got != want:
            out.append(f"{base} at {ref} hashes sha256:{got[:12]}, and the latest measured seal of {path} checked "
                       f"it as sha256:{want[:12]}: the baseline changed after its measurement was sealed; a new "
                       "baseline is a new round")
    return out


def sealed_refusals(repo: Path, folders: list, evs: list, decided: dict, wo: str, roots: list | None,
                    form=None, notes: list | None = None, rec: Path | None = None, ref: str | None = "HEAD") -> list:
    """The sealed rules: the first seal of a file is its prediction or measurement, a later different
    hash needs an approved revise; every sealed file is at HEAD with its latest sealed bytes, or retired
    to history/ by an approved retire; every moves file at HEAD is sealed; every refused check is
    retired; a round's prediction is sealed before its code; the code at HEAD is the code the latest
    measurement read. Decisions are judged again here, by the rule revise and retire apply. The record is read
    in rec (the records worktree in records mode), the code in repo; ref None reads the record on disk (runs
    "local"), where HEAD means the files as they are."""
    out = []
    now = datetime.datetime.now().astimezone()
    at_head = {}
    rec = rec or repo
    # 0.18.12: the record is read in every folder that holds a seal of the work order, not only in the folders found
    # by reviewName, so a seal made elsewhere (before 0.18.11's dispatch check) is seen at HEAD, or retired in history/
    elsewhere = sorted({Path(e["path"]).parent.as_posix() for e in evs if isinstance(e.get("path"), str)} - set(folders))
    for f in [*folders, *elsewhere]:
        if ref is None:
            at_head.update((f"{f}/{n}", rec_sha(rec, None, f"{f}/{n}")) for n, m in disk_tree(rec / f).items()
                           if m != "120000")
            continue
        for e in git(rec, "ls-tree", "-r", "-z", ref, "--", f"{f}/").stdout.split("\0"):
            if e:
                at_head[e.split("\t", 1)[1]] = blob_sha(rec, e.split()[2])

    def approved(e, verb):
        did = e.get("decision")
        if did not in decided:
            return f"its decision {did} is not in the decision ledger"
        if decided[did]["ask"].get("approves") is None:
            return f"decision {did} was asked without --approves"
        return decision_refusal(decided, did, wo, when(e.get("ts")) or now, before=f"the {verb}")

    seals = [e for e in evs if e.get("kind") in ("sealed", "revised") and isinstance(e.get("path"), str)]
    pos = {id(x): n for n, x in enumerate(evs)}

    by_path = {}
    for e in seals:
        by_path.setdefault(e["path"], []).append(e)
    firsts = set()  # id of the first seal of each chain: a retire ends a chain, and a seal after it starts one
    for path, es in sorted(by_path.items()):
        if es[0]["kind"] != "sealed":
            out.append(f"{path}: its first sealed event is a {es[0]['kind']} event, not a seal")
        cur, last = es[0].get("sha256"), es[0]
        firsts.add(id(last))
        for e in es[1:]:
            r = retire_of(last, evs)
            if e["kind"] == "sealed" and r is not None and pos[id(r)] < pos[id(e)]:
                # A2: the path's latest bytes were retired, so this seal is a new first seal (a re-measure)
                if why := approved(r, "retire"):
                    out.append(f"{history_path(path)}: retired without the owner's approval: {why}")
                elif at_head.get(history_path(path)) != cur:
                    out.append(f"{history_path(path)}, the retired copy, is not at HEAD with its sealed bytes")
                cur, last = e.get("sha256"), e
                firsts.add(id(e))
                continue
            last = e
            if e.get("sha256") == cur:
                continue
            if e["kind"] != "revised":
                out.append(f"{path}: sealed again with other bytes (sha256:{str(e.get('sha256'))[:12]}) and no revise: "
                           "the first seal stands")
            elif why := approved(e, "revise"):
                out.append(f"{path}: revised to sha256:{str(e.get('sha256'))[:12]} without the owner's approval: {why}")
            cur = e.get("sha256")
        if Path(path).parent.as_posix() not in folders and not retire_of(last, evs):
            folder = Path(path).parent.as_posix()
            out.append(f"{path} is sealed in {folder}, which is not this work order's record folder (close finds it "
                       "by the binding's reviewName): move it to that folder's history/ and predict-gate.sh retire it, "
                       "with the owner's decision")
            continue
        if path in at_head:
            if at_head[path] != cur:
                out.append(f"{path} at HEAD hashes sha256:{str(at_head[path])[:12]}, and its latest seal is "
                           f"sha256:{str(cur)[:12]}: a sealed file changes only through predict-gate.sh revise")
        elif not (r := retire_of(last, evs)):
            out.append(f"{path} is sealed and is not at HEAD, and no retire of it is sealed: a sealed file leaves the "
                       "record only through predict-gate.sh retire, with the owner's decision")
        elif why := approved(r, "retire"):
            out.append(f"{history_path(path)}: retired without the owner's approval: {why}")
        elif at_head.get(history_path(path)) != cur:
            out.append(f"{history_path(path)}, the retired copy, is not at HEAD with its sealed bytes")
    # a round's baseline is covered by a live seal of its bytes (the seal's own rule): a chained round's baseline
    # may hold an earlier round's sealed measured file
    live_shas = {e.get("sha256") for e in seals if not retire_of(e, evs)} - {None}
    for path in sorted(at_head):
        if Path(path).parent.as_posix() in folders and SEAL_FILE.match(Path(path).name) and path not in by_path \
                and not (SEAL_FILE.match(Path(path).name).group(1) == "baseline" and at_head[path] in live_shas
                         and path in round_baselines(rec, at_head, Path(path).parent, ref)):
            out.append(f"{path} is at HEAD and has no committed seal: predict-gate.sh seal {wo} <round> {path}")
    for e in seals:
        if e.get("fileKind") == "measured" and (e.get("check") or {}).get("result") == "refused" \
                and not retire_of(e, evs):
            out.append(f"{e['path']}: its sealed check REFUSED (sha256:{str(e.get('sha256'))[:12]}), and it is not "
                       "retired: a refused measurement leaves the record only through predict-gate.sh retire")
    out += baseline_refusals(rec, ref, evs)
    measured =[e for e in seals if e.get("fileKind") == "measured" and not retire_of(e, evs)]
    if not roots:
        return out

    def first_prediction(rnd):
        """The live chain's first prediction seal of the round: a retired one is not the round's prediction."""
        return next((x for x in seals if x.get("kind") == "sealed" and x.get("fileKind") == "prediction"
                     and x.get("round") == rnd and id(x) in firsts and not retire_of(x, evs)), None)

    def code_base(rnd, base):
        """Where the round's code starts: for a chained round (its prediction's "baseline" names a measured file of
        its folder whose latest live measured seal comes before the prediction's seal and names a head that is
        here), that seal's head; else its report's base."""
        p = first_prediction(rnd)
        shown = rec_bytes(rec, ref, p["path"]) if p else None
        if shown is None:
            return base
        try:
            named = named_baseline(Path(p["path"]), shown.decode("utf-8", "replace"))
        except BadInput:
            return base  # close's check reports it
        if not named or not MEASURED_RE.match(named):
            return base
        want = (Path(p["path"]).parent / named).as_posix()
        c = next((x for x in reversed(measured) if x.get("path") == want), None)
        if not c or pos[id(c)] > pos[id(p)] or not c.get("head") or code_trees(repo, c["head"], roots) is None:
            return base
        return c["head"]

    for e in seals:  # a round's prediction is sealed before its code
        if e["kind"] != "sealed" or e.get("fileKind") != "prediction" or retire_of(e, evs) \
                or id(e) not in firsts:
            continue
        m = next((x for x in reversed(measured) if x.get("round") == e.get("round")), None)
        if not m or not m.get("base") or not e.get("commit"):
            continue
        s, b, h = e["commit"], code_base(e.get("round"), m["base"]), m.get("head")
        if code_trees(repo, s, roots) is None or code_trees(repo, b, roots) is None:
            out.append(f"{e['path']}: its seal's commit {s} or its measurement's base {b[:8]} is not in this "
                       "repository: fetch the lane branch that holds it, then close again")
            continue
        if is_ancestor(repo, s, b):
            continue
        span = [b, h] if h and code_trees(repo, h, roots) is not None else [b, s]
        changed = git(repo, "diff", "--name-only", *span, "--", *roots).stdout.split()
        early = [f for f in changed if git(repo, "rev-parse", "-q", "--verify", f"{s}:{f}", check=False).stdout
                 != git(repo, "rev-parse", "-q", "--verify", f"{b}:{f}", check=False).stdout]
        if early:
            out.append(f"{e['path']}: its first seal was made at {s}, which already holds code this round measured "
                       f"({', '.join(early[:3])}): a prediction is sealed before its code")
    codes = [e for e in evs if e.get("kind") == "sealed" and e.get("fileKind") == "code"]
    covers, uncovered = {}, []  # (code at base, code at head) -> the code seal of a round whose check passed
    for rnd in dict.fromkeys(x.get("round") for x in measured):  # the code seal
        m = [x for x in measured if x.get("round") == rnd][-1]
        if not m.get("base"):
            continue
        base = code_base(rnd, m["base"])
        at_base = code_trees(repo, base, roots)
        at_head = (code_trees(repo, m["head"], roots) if m.get("head") else None) or m.get("headTrees")
        if at_base is None or at_head is None or at_base == at_head:
            continue  # rule 5 or 6 names a missing commit; a round that changed no code has no code commit
        cs = next((x for x in codes if x.get("round") == rnd), None)
        if cs is None:
            uncovered.append((rnd, at_base, at_head, m.get("head")))  # a paired round: judged below, by another round's code seal
            continue
        n = len(out)
        p = first_prediction(rnd)
        if p is None or evs.index(p) > evs.index(cs):
            out.append(f"round {rnd} of {wo}: its prediction was sealed after its first code commit "
                       f"{str(cs.get('commit'))[:8]} was sealed: a prediction is sealed before its code")
        before = code_trees(repo, f"{cs.get('commit')}^", roots) if code_trees(repo, str(cs.get("commit")), roots) \
            else None
        if before is None:
            out.append(f"round {rnd} of {wo}: the sealed code commit {str(cs.get('commit'))[:8]} is not in this "
                       "repository: fetch the lane branch that holds it, then close again")
        elif before != at_base:
            out.append(f"round {rnd} of {wo}: the sealed code commit {str(cs.get('commit'))[:8]} is not the round's "
                       "first code change: the code before it differs from " + (
                           f"the measured base {m['base'][:8]}" if base == m["base"] else
                           f"{base[:8]}, the head of the sealed measurement its prediction names as its baseline"))
        if len(out) == n:
            covers.setdefault((tuple(sorted(at_base.items())), tuple(sorted(at_head.items()))), (rnd, cs))
    for rnd, at_base, at_head, head in uncovered:  # a paired round: the same code as a round whose code seal passed
        rc = covers.get((tuple(sorted(at_base.items())), tuple(sorted(at_head.items()))))
        if rc is None or not head or not is_ancestor(repo, str(rc[1].get("commit")), head):
            out.append(f"round {rnd} of {wo}: its measurement changed code under the code roots, and no code commit of "
                       f"the round is sealed: commit the round's first code through predict-gate.sh seal-code {wo} "
                       f"{rnd} -- <git commit args>")
            continue
        p = first_prediction(rnd)
        if p is None or evs.index(p) > evs.index(rc[1]):
            out.append(f"round {rnd} of {wo}: its prediction was sealed after its first code commit "
                       f"{str(rc[1].get('commit'))[:8]} (round {rc[0]}'s, which measured the same code) was sealed: "
                       "a prediction is sealed before its code")
    if measured:
        m, note = latest_measured(measured)
        if note and notes is not None:
            notes.append(note)
        if not m.get("head"):
            out.append(f"{m['path']}: the latest measured seal names no head commit: seal it with --report")
        elif why := head_refusal(repo, "HEAD", m["head"], m.get("headTrees"), roots, wo, form):
            out.append(why)
    return out


REFUSAL_ID = re.compile(r"R-[0-9a-f]{6}")
COVERS = re.compile(r"(.*)\|\s*covers:(.*)", re.S)


def refusal_id(text: str) -> str:
    """A close refusal's id: R- and the first 6 hex digits of its text's sha256. The same refusal of the same
    record gets the same id on every run, so an override names the refusals the owner read, by their text."""
    return "R-" + sha256(text.encode("utf-8"))[:6]


def parse_override(text: str) -> tuple[str, list | None]:
    """(the reason, the refusal ids it covers) from "<reason> | covers: R-xxxxxx,R-yyyyyy"; the ids are None when
    the text has no "| covers:" part."""
    m = COVERS.fullmatch(text)
    if not m:
        return text.strip(), None
    return m.group(1).strip(), [x for x in re.split(r"[\s,]+", m.group(2)) if x]


def override_refusal(text: str, ids: dict) -> str | None:
    """Why the owner's close override does not pass this close's refusals; None when it does. ids: refusal id ->
    its text. The override gives a reason and names every refusal it covers, by id."""
    reason, covers = parse_override(text)
    form = f'{CLOSE_OVERRIDE}="<reason> | covers: <the ids of the refusals you accept>"'
    if covers is None:
        return f"the override names no refusal it covers. Name each one by its id: {form}"
    if not reason:
        return f"the override gives no reason before '| covers:': {form}"
    bad = [x for x in covers if not REFUSAL_ID.fullmatch(x)]
    if bad:
        return f"{', '.join(bad)} is not a refusal id (R- and 6 hex digits, as listed above): {form}"
    left = [i for i in ids if i not in covers]
    if left:
        return ("the override does not cover " + "; ".join(f"{i} ({ids[i]})" for i in left)
                + f". It covers only the refusals it names: {form}")
    return None


def released_view(repo: Path, b: dict, wo: str, form) -> list:
    """The released files the work order's commits changed (BK75): one line per commit and file, oldest commit
    first. A released file is a file under the binding's test roots (records-check's test_roots: records.testRoots,
    else the shipped ones), fixtures included, that a commit naming the work order (names_wo, close's own tie)
    changes, removes or renames, and that no commit naming the work order added before. From the work order's first
    commit to HEAD a commit whose subject holds no tracker id (locator.first_id) is read as well: its lines end
    `, commit names no work order`, and a file it adds is neither listed nor the work order's own. Each line names
    the file,
    the commit, what the commit did to it (`released lines changed`, `added lines only`, `removed`, `renamed to`)
    and the commit's Released-test-forced-by trailer or `no forced-by line`; a file the commit only added lines to
    owes no trailer. BK79: a line is the work order's own only when a non-merge commit whose subject names the work
    order added it, and every other line is released: a commit that is not a merge reads `released lines changed`
    when it deletes a released line (released_cut), else `added lines only`.
    A view: it reads git, the binding and the shipped contracts, writes nothing, refuses nothing."""
    rc = records_check_module()
    contracts = rc.load_contracts()
    if errs := rc.binding_errors(b, contracts):
        raise BadInput("; ".join(errs))
    import locator
    # named: the non-merge commits whose subject names the work order, its first commit first: --grep bounds that
    # search to commits whose message holds the id, and names_wo then reads the subject alone. The walk runs from
    # the first one to HEAD (fix round 1): a commit in between whose subject holds no tracker id at all is read too,
    # and its lines end `, commit names no work order`
    named = [(c, t) for c, s, t in (x.split("\x01", 2) for x in git(
        repo, "log", "HEAD", "--no-merges", "--reverse", "--topo-order", "--fixed-strings", f"--grep={wo}",
        f"--format=%H%x01%s%x01%(trailers:key={FORCED_TRAILER},valueonly,unfold,separator=%x02)").stdout.splitlines())
        if names_wo(s, wo, form)]
    # --topo-order (fix round 2): parents come before children in this search, whatever their commit dates, so no
    # commit that names the work order is an ancestor of `first`, and none is cut off by `first^..HEAD`
    if not named:
        return []
    first = named[0][0]
    # fix round 1 (F2): a commit whose forced-by trailer starts `reverted, the owner's refusal` is not one of the
    # work order's own commits: the lines it puts back stay released, so the refused edit made again is listed
    mine = {c for c, t in named if not any(v.strip().startswith("reverted, the owner's refusal")
                                           for v in t.split("\x02"))}

    def released_cut(commit, path) -> bool:
        """BK79: whether a line the commit deletes from the file is a released one: a line that no commit of `mine`
        added. The deleted lines are the old-side ranges of git diff -U0 (the two blobs, so no pathspec is read; no
        external diff program). Who added each is git blame's answer for the file at the commit's parent, with the
        repository's blame.ignoreRevsFile not read: it would give a line to the commit before the one named there.
        No range (a binary file) and a blame that fails or names no commit read as released.
        shortcut: a file whose name git prints in quotes (a quote, a backslash, a character outside ASCII) is asked
        for under the quoted name, so git gives no range and its every deleted line reads as released, as before
        BK79; upgrade to a walk that reads names with -z when such a file's line is put to the owner wrongly."""
        def read(*args):
            """git's output, a byte that is not UTF-8 replaced (fix round 1, F1): a released file in another
            encoding must not stop the view. Only the `@@` headers and the commit lines are parsed, never the text."""
            # fix round 3: diff.algorithm=myers for the blame too, handed over as one more setting in git's
            # environment (the settings already there are kept): a newer git's blame reads the user's diff.algorithm
            n = int(os.environ.get("GIT_CONFIG_COUNT") or 0)
            return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, errors="replace",
                                  env={**os.environ, "GIT_CONFIG_COUNT": str(n + 1),
                                       f"GIT_CONFIG_KEY_{n}": "diff.algorithm", f"GIT_CONFIG_VALUE_{n}": "myers"})
        # fix round 1 (F3, F4): the user's git settings must not change the ranges: the algorithm is named (myers),
        # no colour is written into the `@@` headers, and no two hunks are joined. Fix round 3: the blame is given
        # the same algorithm (read, above), since git's blame reads diff.algorithm from version 2.54 at the latest
        diff = read("diff", "-U0", "--no-ext-diff", "--diff-algorithm=myers", "--no-color", "--inter-hunk-context=0",
                    f"{commit}^:{path}", f"{commit}:{path}").stdout
        spans = [f"-L{a},+{n or 1}" for a, n in re.findall(r"^@@ -(\d+)(?:,(\d+))? ", diff, re.M) if n != "0"]
        if not spans:
            return True
        blame = read("blame", "--porcelain", "--ignore-revs-file=", *spans, f"{commit}^", "--", path)
        by = set(re.findall(r"^([0-9a-f]{40,}) \d+ \d+", blame.stdout, re.M))  # a line's text starts with a tab
        return blame.returncode != 0 or not by or not by <= mine

    root = git(repo, "rev-parse", "-q", "--verify", f"{first}^", check=False).returncode != 0
    # --diff-algorithm (fix round 1, F3): numstat's deleted count is counted as released_cut's ranges are, whatever
    # the user's diff.algorithm; else a commit that deletes no line by myers could be asked for ranges it has not
    log = git(repo, "log", "HEAD" if root else f"{first}^..HEAD", "-c", "--reverse", "-M", "--raw",
              "--numstat", "--diff-algorithm=myers",
              f"--format=%x00%H%x01%s%x01%(trailers:key={FORCED_TRAILER},valueonly,unfold,separator=%x02)%x01",
              "--", *rc.test_roots(b, contracts)).stdout
    own, out = set(), []  # own: the files the work order added, under their latest name
    for chunk in log.split("\0")[1:]:
        commit, subject, forced, body = chunk.split("\x01", 3)
        named = names_wo(subject, wo, form)
        plain = locator.first_id(subject, wo, form) is None
        if not named and not plain:  # another work order's commit
            continue
        forced = "; ".join(v.strip() for v in forced.split("\x02") if v.strip())
        # fix round 3: merges are walked too. -c (git's combined diff) gives a merge a raw line, starting `::`, only
        # for a file whose content in the merge differs from its content in every parent: one status letter per
        # parent, and no rename pair (a rename made in a merge reads as the old name removed)
        merge = any(x.startswith("::") for x in body.split("\n"))
        raw = [x.lstrip(":").split("\t") for x in body.split("\n") if x.startswith(":")]
        # numstat's deleted count: with none the commit is not blamed; `-` (a binary file) counts as deleted lines
        cut = {x.split("\t", 2)[2]: x.split("\t")[1] != "0" for x in body.split("\n")
               if x and not x.startswith(":") and x.count("\t") >= 2}
        for meta, path, *new in raw:
            status = meta.split()[-1][:1]
            if merge:
                # never `added lines only`: numstat reads a merge against its first parent alone, and the line must
                # not look more harmless than the merge is
                kinds = set(meta.split()[-1])
                if path in own:  # the work order's own file prints no merge line
                    own -= {path} if kinds == {"D"} else set()
                    continue
                if kinds == {"A"}:  # a file the merge itself adds: not own, and not a released file
                    continue
                what = "removed" if kinds == {"D"} else "released lines changed"
            elif (status == "A" and named) or path in own:
                own.discard(path)
                if status != "D":
                    own.add(new[0] if new else path)
                continue
            elif status == "A":  # a file a commit with no id adds: not own, and not a released file
                continue
            else:
                what = ("removed" if status == "D" else f"renamed to {new[0]}" if status == "R" else
                        "released lines changed" if cut.get(path, True) and released_cut(commit, path) else
                        "added lines only")
            out.append(f"released file {path}: commit {commit[:8]}, {what}" + (
                f", forced by: {forced}" if forced else "" if what == "added lines only" else ", no forced-by line")
                + (", commit names no work order" if plain else "") + (", merge commit" if merge else ""))
    return out


def run_released(wo: str, repo_arg: str | None, binding_arg: str | None) -> int:
    """`released <work-order>`: print released_view's lines and nothing else. Exit 0 with or without a line."""
    top = git(repo_arg or ".", "rev-parse", "--show-toplevel", check=False)
    if top.returncode != 0:
        raise BadInput(f"{repo_arg or os.getcwd()} is not inside a git repository")
    repo = Path(top.stdout.strip())
    # a binding file given by name is read as it is: the view then needs no team in the repository
    b = find_binding(repo, binding_arg, None if binding_arg else project_of(repo))
    form = (b.get("tracker") or {}).get("id") if isinstance(b.get("tracker"), dict) else None
    if isinstance(form, str) and not re.fullmatch(form, wo):
        raise BadInput(f"{wo!r} does not match the binding's tracker id form {form!r}")
    if git(repo, "rev-parse", "--verify", "-q", "HEAD", check=False).returncode != 0:
        raise BadInput(f"{repo} has no commit: the view reads the work order's commits from git")
    # fix round 1: the view walks HEAD, so a checkout that does not hold the job's commits would print no line, as
    # a job that edited no released test does. The item's branch (locator.work_order_branch), when it exists and
    # HEAD does not hold its tip, is bad input; no branch line, a branch that is gone, a merged one: as before
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import locator
    branch = locator.work_order_branch(repo, b, wo)
    if branch and locator.branch_tip(repo, branch) and not is_ancestor(repo, f"refs/heads/{branch}", "HEAD"):
        raise BadInput(f"{repo} is on {locator.off_branch(repo, branch)}, which does not hold the tip of {wo}'s "
                       f"branch {branch}: the view reads the commits HEAD holds. Run it in the checkout on {branch}, "
                       "or pass --repo <that checkout>; no line is printed")
    for line in released_view(repo, b, wo, form):
        print(line)
    return 0


def run_close(wo: str, repo_arg: str | None, binding_arg: str | None, merged: bool = False) -> int:
    for k in ("OPS_TS", "OPS_COMMIT"):  # backfill only: a close is stamped with its own time and commit
        os.environ.pop(k, None)
    top = git(repo_arg or ".", "rev-parse", "--show-toplevel", check=False)
    if top.returncode != 0:
        raise BadInput(f"{repo_arg or os.getcwd()} is not inside a git repository")
    repo = Path(top.stdout.strip())
    project = project_of(repo)  # close reads and writes only the ledger of the project the locator finds here
    b = find_binding(repo, binding_arg, project)
    roots = code_roots(b)  # before anything is read or written: a malformed records.codeRoots closes nothing
    form = (b.get("tracker") or {}).get("id") if isinstance(b.get("tracker"), dict) else None
    if isinstance(form, str) and not re.fullmatch(form, wo):
        raise BadInput(f"{wo!r} does not match the binding's tracker id form {form!r}")
    if git(repo, "rev-parse", "--verify", "-q", "HEAD", check=False).returncode != 0:
        raise BadInput(f"{repo} has no commit: close reads the record from git")
    # read: the ledger's files in read order (locator.ledger_files); ledger: the file this close writes to
    ledgers = read_ledger(project) if project else None
    ledger = write_ledger(project) if project else None
    earlier = closed_hashes(ledgers, wo)
    decided, decision_ledger = decisions(project)
    sealed, seal_events, seal_refused = (False, [], []) if merged else sealed_state(ledgers, wo)
    # the running mode (runtime/run_mode.py): predictions off, by the owner's answered decision, lifts only the
    # no-prediction refusal below; no mode, predictions on, or a mode not in force: every refusal as before
    off, off_why = (None, None)
    if project is not None and not merged:
        import run_mode  # project_of put runtime/ on the path
        off, off_why = run_mode.predictions_off(project)
    # the record is read in rec (the records worktree in records mode, else the repo); the code always in repo
    rec, reviews, mode = runs_where(project, b, repo)
    if mode == "records" and git(rec, "rev-parse", "--verify", "-q", "HEAD", check=False).returncode != 0:
        raise BadInput(f"the records worktree {rec} has no commit: close reads the record from git")
    pattern, folders = record_folders(rec, b, wo, reviews)
    if mode == "records":
        pattern = f"{rec}/{pattern}"
    local = mode == "local"  # the record is on disk and never in git: read it there, and judge its order by seals
    refused, passed, notes = [], [], []
    merge_only = False  # --merged: every refusal is the merge check's, which the owner's override may clear
    held = []  # the files of each round read and then refused: hashed, marked overridden, when an override closes it
    skipped = []  # under predictions off: each record folder with no prediction, its top-level files hashed for --merged
    if not merged:  # every close, sealed or not: the ledger reads whole and matches its commit
        refused += ledger_refusals(ledgers, wo, project)

    def rel(p: Path) -> str:
        return p.relative_to(rec).as_posix()

    def first(path: str) -> str | None:
        c = git(rec, "log", "--reverse", "--format=%H", "HEAD", "--", path).stdout.split()
        return c[0] if c else None

    def before(a: str, b: str) -> bool:
        return a != b and git(rec, "merge-base", "--is-ancestor", a, b, check=False).returncode == 0

    def exception(what: str, commit: str, out: list) -> bool:
        """True when the commit carries the owner's approval; else a refusal naming the exception."""
        ids, why = approval(rec, commit, decided, wo)
        if why:
            refused.append(f"{what}: commit {commit[:8]}: {why}. This needs the owner's decision, cited as "
                           f"the trailer '{TRAILER}: <decision id>' on that commit.")
            return False
        out.append(f"{commit[:8]} ({', '.join(ids)})")
        return True

    if merged:
        # local mode: the record is not in git, so no merge carries it; the code's merge is checked as in records mode
        refused, passed, notes = ([], [], ["local run folders: the record was judged at close and is not compared "
                                           "again"]) if local else merged_check(rec, ledgers, wo)
        if mode in ("records", "local"):  # tree mode: the record is in the code branch, so its hashes prove the merge
            more, also = merge_refusals(repo, ledgers, wo, roots, form, b)
            merge_only = bool(more) and not refused  # a record-hash refusal is never overridden
            refused += more
            notes += also
    elif not folders:
        refused.append(f"no record folder matches {pattern} (with {{date}} as YYYY-MM-DD)")
    for folder in [] if merged else folders:
        r_folder = rel(folder)
        if folder.is_symlink():
            refused.append(f"{r_folder} is a symbolic link. A record folder is a real folder in git.")
            continue
        dirty = [] if local else [x for x in git(rec, "--no-optional-locks", "status", "--porcelain",
                                                 "--untracked-files=all", "--", f"{r_folder}/").stdout.split("\n") if x]
        if dirty:
            refused.append(f"{r_folder}: uncommitted or untracked file(s); close reads the record from git, so "
                           "commit them, or move them out: " + "; ".join(x.strip() for x in dirty))
        tree = {n: (m, None) for n, m in disk_tree(folder).items()} if local else {}  # path in the folder -> (mode, blob)
        for e in [] if local else git(rec, "ls-tree", "-r", "-z", "HEAD", "--", f"{r_folder}/").stdout.split("\0"):
            if e:
                meta, path = e.split("\t", 1)
                mode, _, blob = meta.split()
                tree[Path(path).relative_to(r_folder).as_posix()] = (mode, blob)
        links = sorted(n for n, (mode, _) in tree.items() if mode == "120000")
        if links:
            refused.append(f"{r_folder}: symbolic link(s) in the record: {', '.join(links)}")
        history = sorted(n for n in tree if n.split("/")[0] == HISTORY)
        measured_at = git(rec, "log", "--reverse", "--diff-filter=A", "--format=%H", "HEAD", "--",
                          f":(glob){glob.escape(r_folder)}/moves.measured*.json").stdout.split()
        if history:
            hist_ok = []
            if measured_at and not sealed:  # a sealed work order's history/ is judged by its retire events
                for c in git(rec, "log", "--format=%H", "HEAD", "--", f"{r_folder}/{HISTORY}/").stdout.split():
                    if not before(c, measured_at[0]):
                        exception(f"{r_folder}/{HISTORY}/ changed in or after the commit of the record's first "
                                  f"measurement ({measured_at[0][:8]})", c, hist_ok)
            notes.append(f"{r_folder}/{HISTORY}/ (listed, not checked): "
                         + ", ".join(n[len(HISTORY) + 1:] for n in history)
                         + (f"; changed after the first measurement, approved: {', '.join(hist_ok)}" if hist_ok else ""))
        if measured_at and not sealed:
            # a round removed outright (git rm, a rename) escapes as surely as one parked in history/
            hist_commits = set(git(rec, "log", "--format=%H", "HEAD", "--", f"{r_folder}/{HISTORY}/").stdout.split()) \
                if history else set()
            ever = {p.rsplit("/", 1)[-1] for p in git(rec, "log", "--format=", "--name-only", "--no-renames", "HEAD",
                                                      "--", f":(glob){glob.escape(r_folder)}/moves.*").stdout.split("\n") if p}
            gone_ok = []
            for n in sorted(n for n in ever if n not in tree and (PREDICTION_RE.match(n) or MEASURED_RE.match(n))):
                c = git(rec, "log", "-1", "--diff-filter=D", "--no-renames", "--format=%H", "HEAD", "--",
                        f"{r_folder}/{n}").stdout.strip()
                if c and c not in hist_commits and not before(c, measured_at[0]):
                    exception(f"{r_folder}/{n} was removed in or after the commit of the record's first measurement "
                              f"({measured_at[0][:8]})", c, gone_ok)
            if gone_ok:
                notes.append(f"{r_folder}: a moves file removed after the first measurement, approved: {', '.join(gone_ok)}")
        hidden = sorted(n for n in tree if "/" in n and n.split("/")[0] != HISTORY
                        and Path(n).name.startswith(("moves.measured", "moves.prediction")))
        if hidden:
            refused.append(f"{r_folder}: moves file(s) in a subfolder other than {HISTORY}/: {', '.join(hidden)}. "
                           f"A file in the record sits at the top level; anything else goes in {HISTORY}/.")
        top_names = {n for n in tree if "/" not in n and tree[n][0] != "120000"}

        def text(n):
            if local:
                return (folder / n).read_text(encoding="utf-8", errors="replace")
            return git(rec, "cat-file", "blob", tree[n][1]).stdout

        def raw(n):
            if local:
                return (folder / n).read_bytes()
            return subprocess.run(["git", "-C", str(rec), "cat-file", "blob", tree[n][1]],
                                  capture_output=True, check=True).stdout

        preds = sorted(n for n in top_names if PREDICTION_RE.match(n))
        spaced = sorted(n for n in top_names if re.search(r"\s", n))
        if not preds and off and spaced:  # --merged reads "<path> sha256:" up to the first space (BK39 review F2)
            refused += [f"{r_folder}: {n}: a space in a record file's name, which close --merged cannot read back; "
                        "rename it and close again" for n in spaced]
        elif not preds and off and top_names:
            skipped.append(f"{run_mode.SKIP} {run_mode.named(off)}: {r_folder} holds no prediction, none asked; "
                           + ", ".join(f"{rel(folder / n)} sha256:{sha256(raw(n))}" for n in sorted(top_names)))
        elif not preds:
            refused.append(f"{r_folder}: no moves.prediction*.json. A prose prediction is not checked by a machine.")
        named = {}
        for n in preds:
            try:
                named[n] = named_baseline(folder / n, text(n))
            except BadInput:
                named[n] = None  # reported by its check
        paired = {f"moves.measured{PREDICTION_RE.match(n).group(1)}.json" for n in preds} | set(named.values())
        for n in sorted(n for n in top_names if n.startswith("moves.measured") and n not in paired):
            refused.append(f"{r_folder}/{n}: a measured file with no prediction of its round. If it is not "
                           f"part of the closed record, move it into {HISTORY}/ (git mv) and commit.")
        for n in preds:
            rnd = PREDICTION_RE.match(n).group(1)
            meas_n = f"moves.measured{rnd}.json"
            base_n = named[n] or baseline_name(rnd, lambda x: x in top_names)
            pred, meas, base = folder / n, folder / meas_n, folder / base_n
            if meas_n not in top_names:
                refused.append(f"{rel(meas)} not found: the prediction {n} has no measurement (none in git at HEAD)")
                continue
            if base_n not in top_names:
                refused.append(f"{rel(base)} not found: the prediction {n} has no baseline (none in git at HEAD)")
                continue
            missed_n = f"moves.missed{rnd}.json"
            held.append(f"overridden {rel(pred)} sha256:{sha256(raw(n))}, {rel(meas)} sha256:{sha256(raw(meas_n))}, "
                        f"baseline {rel(base)} (sha256 {sha256(raw(base_n))})"
                        + (f", missed {rel(folder / missed_n)} sha256:{sha256(raw(missed_n))}"
                           if missed_n in top_names else ""))
            commits = git(rec, "log", "--format=%h", "HEAD", "--", rel(pred)).stdout.split()
            meas_at = first(rel(meas))
            late = git(rec, "log", "--format=%H", f"{meas_at}..HEAD", "--", rel(pred)).stdout.split() if meas_at else []
            approved = []
            for c in [] if sealed else late:
                exception(f"{rel(pred)} changed after {meas_n} was first committed ({meas_at[:8]})", c, approved)
            if approved:
                notes.append(f"{rel(pred)} changed after its measurement, approved: {', '.join(approved)}")
            if named[n] and not sealed and not local:  # local: no commits to order; its rounds are sealed
                base_at, pred_at = first(rel(base)), first(rel(pred))
                if not before(base_at, pred_at):
                    exception(f"{rel(base)}, the baseline {n} names, was not committed before it ({pred_at[:8]})",
                              base_at, approved)
            print(f"\n== {r_folder}: {n}")
            result = {}
            try:
                rc = run_check(pred, base, meas, "", wo, {"prediction": text(n), "baseline": text(base_n),
                                                          "measured": text(meas_n)}, result=result)
            except BadInput as e:
                print(f"Predicted-moves gate: bad input: {e}")
                rc = 2
            if rc:
                refused.append(f"{rel(pred)}: check exit {rc}")
                continue
            if why := no_move_refusal(result["named"], result["noMoves"], result["moved"]):
                refused.append(f"{rel(pred)} {why}")
                continue
            if result["moved"] == 0 and result["named"]:
                refused.append(f"{rel(pred)}: 0 keys moved, and the prediction names {result['named']} move(s). "
                               f"{meas_n} is a stale measurement (it equals the baseline).")
                continue
            if why := missed_refusals(rel(folder / missed_n), result["missed"],
                                      text(missed_n) if missed_n in top_names else None):
                refused += why
                continue
            hp, hm = sha256(raw(n)), sha256(raw(meas_n))
            # a no-move round that measured its own baseline, byte for byte, measured no other work order's code,
            # and its prediction says only that nothing moves, which two such work orders may say in the same bytes
            own = result["noMoves"] and base_n != meas_n and raw(meas_n) == raw(base_n)
            again = [] if own else [f"{x} (sha256 already recorded by the close of {earlier[h]})"
                                    for x, h in ((rel(pred), hp), (rel(meas), hm)) if h in earlier]
            if again:
                refused.append("evidence of another work order: " + "; ".join(again))
                continue
            held.pop()  # this round passed
            passed.append(f"{rel(pred)} sha256:{hp} commits {','.join(commits)}, {rel(meas)} sha256:{hm}, "
                          f"baseline {rel(base)} (sha256 {sha256(raw(base_n))})"
                          + (f", missed {rel(folder / missed_n)} sha256:{sha256(raw(missed_n))}"
                             if missed_n in top_names else "")
                          + (f", approved: {', '.join(approved)}" if approved else ""))

    if folders and not merged:
        if local and not sealed and any(PREDICTION_RE.match(n) for f in folders for n in os.listdir(f)):
            refused.append("the run folders are local (\"runs\": \"local\"): git holds no history of the record, "
                           "so its order is judged only by its seals; seal each round's prediction, baseline and "
                           f"measured file (predict-gate.sh seal {wo} <round> <file>) and its first code "
                           f"(predict-gate.sh seal-code), then close again")
        if roots:
            # code the record cannot have measured, because git does not hold it
            changed = [x.strip() for x in git(repo, "--no-optional-locks", "status", "--porcelain", "--untracked-files=all",
                                              "--", *roots).stdout.split("\n") if x.strip()]
            if changed:
                refused.append("uncommitted or untracked change(s) under the code roots, which no record measured: "
                               "commit them in a measured round, or remove them: " + "; ".join(changed[:10])
                               + (f"; and {len(changed) - 10} more" if len(changed) > 10 else ""))
            if not sealed:
                refused += code_order(repo, roots, form, wo, [rel(f) for f in folders if not f.is_symlink()],
                                      rec)
        else:
            notes.append("the binding names no signal.codeRoots, so the code-order checks were not run, because it "
                         "names no records.codeRoots either")  # nor the dirty-tree one
    if sealed:
        notes.append(f"sealed: judged by {len(seal_events)} committed sealed event(s) in the ledger, not by git order")
        refused += seal_refused + sealed_refusals(repo, [rel(f) for f in folders if not f.is_symlink()], seal_events,
                                                  decided, wo, roots, form, notes, rec, None if local else "HEAD")
        if follows := main_follows_note(project, b, seal_events, roots):
            notes.append(follows)
    receipt = None
    if folders and not merged:
        # the close receipt: what records-check and health-signal later need from this record, read now, so the
        # record is used at close and never after (local mode: its folders may then be deleted)
        try:  # any reader's error, loading one too, is the note or local mode's refusal, never a crash (BK47)
            receipt = close_receipt(records_check_module(), repo, project, b, wo, seal_events, Path(rec) / reviews,
                                    bool(skipped))
        except Exception as e:  # noqa: BLE001 - a reader's BadInput, OSError, ValueError, a load error, ...
            (refused if local else notes).append(f"no close receipt could be made ({e})" + (
                ": in local mode the record is read only at close, so a close needs its receipt" if local else
                "; records-check reads the record folders, as for a close made before receipts"))
    if off_why:
        notes.append(f"running mode not in force: {off_why}")
    print(f"\nWork order {wo}: record folder(s) {', '.join(rel(f) for f in folders) or '(none)'}. "
          f"Pairs passed: {len(passed)}. Ledger: {ledger or '(none)'}. Decisions: {decision_ledger or '(none)'}")
    for s in skipped:
        print(f"  {s}")
    for n in notes:
        print(f"  note: {n}")
    if not merged:
        # BK75: the released files this work order's commits changed, as `released <id>` prints them. Lines of
        # their own: never in `notes`, which is joined into the work-order-closed event. A view: no error of
        # its own changes what close decides
        try:
            for line in released_view(repo, b, wo, form):
                print(line)
        except Exception as e:  # noqa: BLE001 - a view's BadInput, a git error, a load error, ...
            print(f"released files: the view could not be built ({e})")
    override = os.environ.get(CLOSE_OVERRIDE, "").strip()
    if refused:
        ids = {refusal_id(r): r for r in refused}
        print(f"Refused: {len(refused)}.")
        for r in refused:
            print(f"  - {refusal_id(r)}: {r}")
        shut = merged and not merge_only
        why = None if not override or shut else override_refusal(override, ids)
        if not override or shut or why:
            if why:
                print(f"OVERRIDE REFUSED: {why}")
            print("Result: REFUSED. The work order does not close. Owner-approved exception only: "
                  f'{CLOSE_OVERRIDE}="<reason> | covers: <the ids of the refusals you accept>" predict-gate.sh '
                  f"close {wo}{' --merged' if merged and not shut else ''}; it must name every refusal id above" + (" (the full close; --merged has no override for the record's hashes)" if shut else ""))
            refusal_event("predict-gate:close", "work order close refused",
                          "work order close refused | refused: " + "; ".join(f"{refusal_id(r)} {r}" for r in refused),
                          wo, len(refused), repo, whole=True)
            return 1
        reason, covers = parse_override(override)
        extra = [i for i in covers if i not in ids]
        if extra:
            print(f"  note: the override also names {', '.join(extra)}, which this close does not refuse")
        err = ops_event(repo, "gate-refused", wo, "work order close overridden", len(refused),
                        f"work order close overridden: {reason} | covers: {', '.join(covers)} | refused: "
                        + "; ".join(f"{refusal_id(r)} {r}" for r in refused), "predict-gate:close")
        if err:
            print(f"OVERRIDE REFUSED: it could not be recorded in the ops ledger ({err}). "
                  "An override is never silent, so the close stays refused.")
            return 1
        print(f"OVERRIDDEN by the owner, recorded in the ops ledger: {reason}, covering {', '.join(covers)}")
    note = "; ".join((["OVERRIDDEN, see the gate-refused line"] if refused else []) + skipped + (passed or ["no pair passed"])
                     + (held if refused else [])
                     + [f"note: {n}" for n in notes] + [f"ledger: {ledger}"])
    kind, purpose = (("note", "work order close confirmed on the default branch (--merged)") if merged else
                     ("work-order-closed", "work order closed behind the predicted-moves gate"))
    err = ops_event(repo, kind, wo, purpose, len(passed), note, receipt=None if merged else receipt)
    if err:
        print(f"Result: REFUSED. The close could not be recorded in the ops ledger ({err}).")
        return 1
    print(f"Result: CLOSED. Recorded in {ledger} as {kind}, with each file's sha256.")
    if project is not None:  # the close commits its own line, then syncs; neither changes the result
        try:
            why = commit_close_line(project, ledger, kind, wo)
        except Exception as e:  # noqa: BLE001 - the close is recorded; its commit never changes the result
            why = repr(e)
        if why:
            print(f"bakehouse: the {kind} line is in {ledger} but not in a commit ({why}); the next seal's anchor "
                  "takes it", file=sys.stderr)
        sync_records(project)
    return 0


# ---------- the sealer: close's evidence, written when each file is written ----------

ROUND_ARG = re.compile(r"first|[A-Za-z0-9][A-Za-z0-9_.-]*")
SEAL_FILE = re.compile(rf"^moves\.(prediction|baseline|measured){ROUND}\.(json|ya?ml)$")


def ledger_module():
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import ops_ledger
    return ops_ledger


def records_check_module():
    """runtime/records-check.py, loaded when close makes its receipt (it loads this file in turn)."""
    return reader_module("records-check.py")


def close_receipt(rc_mod, repo: Path, project, b: dict, wo: str, seal_events, base: Path,
                  skipped: bool = False) -> dict | None:
    """The close receipt of a work order (records-check.py receipt, with the parts ground and driver-signal make), or
    None for a refactor. rc_mod: records_check_module(); base: the folder that holds the run folders. BadInput
    (rc_mod's) when the record cannot be read or a reader fails: any reader's error (OSError, ValueError, a load
    error, ...) is raised as rc_mod.BadInput from it, the class both callers catch (BK47 F2); KeyboardInterrupt
    and SystemExit are not caught. records-check.py --backfill-receipts makes the receipt of a close made before
    receipts with this same function, so it is the receipt close would have written. skipped: the close records a
    skip under predictions off (BK39); close makes the receipt before its event, so it is passed."""
    try:
        receipt = rc_mod.receipt(repo, project, b, wo, seal_events, skipped)
        if receipt is not None:  # what ground (the door) and driver-signal read of the same folders, by their own rules
            receipt["ground"] = reader_module("bakehouse_ground.py").receipt_part(
                base, receipt["folders"], rc_mod.id_search(b["tracker"]["id"]))
            receipt["drivers"] = reader_module("driver-signal.py").receipt_part(base, receipt["folders"], b)
            # a folder an earlier close of this work order read, and this one no longer finds, keeps what that
            # close found
            receipt = rc_mod.carry(receipt, rc_mod.receipts(project, b).get(wo))
    except rc_mod.BadInput:
        raise
    except Exception as e:  # noqa: BLE001 - a reader's error is bad input to both callers, never a traceback
        raise rc_mod.BadInput(str(e)) from e
    return receipt


def reader_module(name):
    """A runtime file that reads record folders (records-check, bakehouse_ground, driver-signal), loaded when close
    makes its receipt: each one writes its own part, by the rules it reads the folders with."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    spec = importlib.util.spec_from_file_location(Path(name).stem.replace("-", "_"),
                                                  Path(__file__).resolve().with_name(name))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def sync_records(project):
    """A fixed point of the records sync (runtime/records_sync.py): print its failure line,
    if any. It never changes the tool's own result."""
    try:
        import records_sync
        line = records_sync.quiet(project.records)
    except Exception as e:  # noqa: BLE001 - the sync never changes a seal or a close
        line = f"bakehouse sync: failed: {e!r}"
    if line:
        print(line, file=sys.stderr)


def finish_single(project) -> None:
    """BK92 (11): a seal also commits the single ops file's last lines (records_sync.finish_single), under the writer
    lock its append holds. A failure is one line; the seal's own anchor and result stay as they are."""
    import records_sync
    _, why = records_sync.finish_single(project.records)
    if why:
        print(f"bakehouse: the single ops file's last lines are not committed: {why}", file=sys.stderr)


def commit_close_line(project, ledger: Path, kind: str, wo: str) -> str | None:
    """Commit the writer file that holds the close's own line, by path, as an anchor does (trailer Closed-line). None
    when committed; else why not."""
    ol = ledger_module()
    with ol.locked(ledger):  # as the sealers' anchors: one writer of git's index at a time
        first = ol.locator.first_file(ledger)  # another command may have started the next file since the line
        ledger, line = next(((f, x) for f in reversed(read_ledger(project)) if ol.locator.first_file(f) == first
                             for x in reversed(ol.lines_of(f.read_bytes() if f.is_file() else b""))
                             if (ev := ol.parse(x) or {}).get("kind") == kind and ev.get("task") == wo), (ledger, None))
        if line is None:
            return f"no {kind} line of {wo} in {ledger}"
        why = ol.anchor(ledger, line, f"ops ledger: {kind} {wo} (predict-gate.sh close)", trailer="Closed-line")
        # another command's commit of the file may have taken the line already
        return None if why and line in ol.lines_of(ol.committed(ledger) or b"") else why


def file_round(name: str) -> tuple[str, str]:
    """(file kind, round argument) from a moves file's name; the first round is "first"."""
    m = SEAL_FILE.match(name)
    if not m or (m.group(1) != "prediction" and m.group(3) != "json"):
        raise BadInput(f"{name} is not a moves.prediction, moves.baseline or moves.measured file")
    return m.group(1), m.group(2)[1:] or "first"


def seal_target(path: Path, repo_arg: str | None, wo: str,
                folder: bool = False) -> tuple[Path, str, object, dict, Path]:
    """(repository, path in it, project, binding, code checkout) for a file to seal. The project is the one the
    locator finds for --repo, else for the file's repository; its ops ledger is the one close reads. The work
    order must match the binding's tracker id form, when it names one.
    Records mode (locator.runs_location): the file must be under runs/ in the project's records worktree, and a
    file there is that project's (locator.records_owner). Its path is read in the records worktree, as close reads
    it. The code checkout, whose HEAD the seal names, is --repo's, else the working folder's; either must be a
    checkout of the project, or the seal refuses. Tree mode, as before records mode: the code checkout is the file's
    repository, and a file in a records worktree with no --repo is in no team's repository."""
    for k in ("OPS_TS", "OPS_COMMIT"):
        if os.environ.get(k):
            os.environ.pop(k)  # so the refusal event is stamped now too
            raise BadInput(f"{k} is set: a seal is stamped with its own time and commit, never a backfilled one")
    if not (path.is_dir() if folder else path.is_file()):
        raise BadInput(f"cannot read {path}")
    top = git(path if folder else path.parent, "rev-parse", "--show-toplevel", check=False)
    if top.returncode != 0:
        raise BadInput(f"{path} is not inside a git repository")
    repo = Path(top.stdout.strip())
    rel = path.resolve().relative_to(repo.resolve()).as_posix()
    code = repo
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import locator
    try:
        owner = None if folder or repo_arg else locator.records_owner(repo, {k: v for k, v in os.environ.items()
                                                                            if k != "CLAUDE_PROJECT_DIR"})
    except locator.SetupNeeded as e:
        raise BadInput(str(e))
    if owner is not None:
        try:
            ob = json.loads(owner.binding.read_text())
            keeps = isinstance(ob, dict) and locator.runs_mode(ob) == "records"
        except (OSError, ValueError):  # locator.BadRuns is a ValueError
            keeps = False
        owner = owner if keeps else None  # a tree-mode project's records worktree holds no record to seal
    project = project_of(repo_arg) if repo_arg else owner or project_of(repo)
    if project is None:
        raise BadInput(f"{repo_arg or repo} has no team (no .team/binding.json), so it keeps no ledger: "
                       "give --repo <the project's folder>")
    try:
        b = json.loads(project.binding.read_text())
    except (OSError, ValueError):
        b = None
    if not isinstance(b, dict) or b.get("owned") is not True:
        raise BadInput(f"{project.binding} does not say \"owned\": true, so the project keeps no ledger")
    form = (b.get("tracker") or {}).get("id") if isinstance(b.get("tracker"), dict) else None
    if isinstance(form, str) and not re.fullmatch(form, wo):
        raise BadInput(f"{wo!r} does not match the binding's tracker id form {form!r}")
    if not folder:
        rec, runs, mode = runs_where(project, b, repo)
        if mode == "records":
            base = (rec / runs).resolve()
            if base not in path.resolve().parents:
                raise BadInput(f"{path} is not under {base}/: in records mode a record file is sealed in the records "
                               "worktree's runs/, where close reads it")
            try:
                here = project_of(repo_arg or os.getcwd())
            except BadInput:  # a working folder that needs setup is not a checkout of this project
                here = None
            if here is None or here.records.resolve() != project.records.resolve():
                raise BadInput(f"{repo_arg or os.getcwd()} is not a code checkout of {project.root}, and the seal "
                               "names the HEAD of the code the record is about: run seal from the code checkout, or "
                               "pass --repo <checkout>")
            code = here.root
    return repo, rel, project, b, code


def code_trees(repo: Path, commit: str, roots: list) -> dict | None:
    """{code root: its git tree id at commit, or None when the root is absent}; None when the commit is
    not in the repository."""
    if git(repo, "cat-file", "-e", f"{commit}^{{commit}}", check=False).returncode != 0:
        return None
    return {r: git(repo, "rev-parse", "-q", "--verify", f"{commit}:{r.rstrip('/')}", check=False).stdout.strip()
            or None for r in roots}


def measured_fields(path: Path, repo: Path, report_arg: str | None, code: Path | None = None) -> tuple[dict, int]:
    """The measured seal's check (against the round's prediction and baseline, as `check` finds them)
    and the base and head commits from the measure report: --report, else measure-report.json (first
    round) or measure-<label>-report.json beside the file. A seal with no report, or whose report gives no
    head.sha, is refused: close judges the code at HEAD by that head commit. repo: the checkout the file's path is
    read in; code: the one that holds the commits (repo when not given)."""
    rs = MEASURED_RE.match(path.name).group(1)
    pred, base = round_files(path)
    report = Path(report_arg).absolute() if report_arg else path.with_name(
        f"measure-{rs[1:]}-report.json" if rs else "measure-report.json")
    if not (report_arg or report.is_file()):
        raise BadInput(f"no measure report for {path.name} (looked for {report}): pass --report <the measure report>, "
                       "the JSON file holding the base and head commits the measurement read, as base.sha and "
                       "head.sha. Close judges the code at HEAD by that head commit")
    d = load(report)
    try:
        shas = {k: d[k]["sha"] for k in ("base", "head")}
    except (KeyError, TypeError):
        raise BadInput(f"{report} has no base.sha and head.sha")
    for k in ("base", "head"):
        if not (isinstance(shas[k], str) and shas[k].strip()):
            raise BadInput(f"{report} gives no {k}.sha: pass --report <a measure report holding base.sha and "
                           "head.sha, the commits the measurement read>")
        if git(code or repo, "cat-file", "-e", f"{shas[k]}^{{commit}}", check=False).returncode != 0:
            # not refused: close accepts it once the lane's commit arrives (a merge or a fetch)
            print(f"warning: {k} {shas[k][:8]} is not in this repository yet; close needs it, so fetch or merge "
                  "the lane before closing", file=sys.stderr)
    result = {}
    rc = run_check(pred, base, path, "", "-", result=result)

    def rel(p: Path) -> str:
        return os.path.relpath(p.resolve(), repo.resolve())

    return {"check": {"result": "pass" if rc == 0 else "refused", "failures": result["failures"],
                      "prediction": rel(pred), "predictionSha256": sha256(pred.read_bytes()),
                      "baseline": rel(base), "baselineSha256": sha256(base.read_bytes())},
            **shas, "report": rel(report) if report.is_file() else None}, rc


def round_files(path: Path) -> tuple[Path, Path]:
    """(the prediction, the baseline) the measured file's check uses, as `check` finds them beside it. BadInput
    when the round has no prediction beside it."""
    rs = MEASURED_RE.match(path.name).group(1)
    pred = next((path.with_name(n) for n in prediction_names(rs) if path.with_name(n).is_file()), None)
    if pred is None:
        raise BadInput(f"no moves.prediction{rs}.json beside {path}: a measured file is sealed with its check")
    return pred, path.with_name(named_baseline(pred) or baseline_name(rs, lambda n: path.with_name(n).is_file()))


def seal_refusal(path: Path, rel: str, wo: str, rnd: str, fkind: str, digest: str,
                 events: list) -> tuple[str, bool] | None:
    """(why `predict-gate.sh seal` refuses this file now, whether that refusal is final), from the files beside
    it and the ledger's events (any work order's; only wo's count); None when it would seal it. Final: no
    action clears it (a prediction or baseline whose round already has a sealed measured file). The one set of
    seal rules, for run_seal and the stop hook (agent-roles.py unsealed_moves): the hook hides only a final
    refusal, and shows any other with this text. The measure report is the seal command's argument, not the
    record's state, so run_seal checks it alone."""
    mine = [e for e in events if isinstance(e, dict) and e.get("kind") in ledger_module().SEALED_KINDS
            and e.get("task") == wo]
    live = [e for e in mine if e.get("kind") != "retired" and not retire_of(e, mine)]
    if fkind in ("prediction", "baseline"):
        same = [e for e in live if e.get("round") == rnd and e.get("fileKind") == fkind]
        if same and same[-1].get("sha256") != digest:
            return f"{rel} changed since its seal: " + (
                "a changed prediction is sealed by predict-gate.sh revise, with the owner's decision"
                if fkind == "prediction" else "a changed baseline is a new round, not a new seal"), False
        if not same and any(e.get("round") == rnd and e.get("fileKind") == "measured" for e in live):
            return (f"round {rnd} of {wo} has a sealed measured file and no sealed {fkind}: a {fkind} first "
                    "sealed after its measurement is not evidence of a prediction made before it"), True
        return None
    if fkind == "measured":
        same = [e for e in live if e.get("round") == rnd and e.get("fileKind") == "measured"]
        if same and same[-1].get("sha256") != digest:
            return f"{rel} changed since its seal: a new measurement is a new round, not a new seal", False
        try:
            base = round_files(path)[1]
        except BadInput as e:
            return str(e), False
        if not base.is_file():
            return f"cannot read {base}: the round's check needs its baseline", False
        try:
            bkind, brnd = file_round(base.name)
        except BadInput:
            return None  # a baseline that is not a moves file (a prediction's "baseline": "snapshot.json") is never sealed
        base_rel = (Path(rel).parent / base.name).as_posix()
        if sha256(base.read_bytes()) in {e.get("sha256") for e in live} - {None}:
            return None
        how = {"baseline": f"seal it first: predict-gate.sh seal {wo} {brnd} {base_rel}",
               "measured": f"seal that measured file first: predict-gate.sh seal {wo} {brnd} {base_rel} --report "
                           "<its measure report>"}.get(bkind, f"seal it first: predict-gate.sh seal {wo} {brnd} {base_rel}")
        return (f"{base_rel} is the baseline round {rnd}'s check uses, and no live seal of {wo} holds its bytes "
                f"(a sealed baseline, or a sealed file with the same sha256, such as an earlier round's measured "
                f"file): {how}. A measured seal needs its baseline sealed before it"), False
    return None


def main_follows_refusal(project, b: dict, code: Path) -> str | None:
    """Why a work order's first baseline may not be sealed with the code checkout code, or None: the binding's
    mainFollows names a branch (locator.main_follows), and the main clone's tip of it (locator.main_tip, never the
    checkout's own copy) is not in code's HEAD, so engine changes merged there would go unmeasured."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import locator
    try:
        branch = locator.main_follows(b)
    except locator.BadMainFollows as e:
        raise BadInput(str(e))
    if branch is None:
        return None
    main = locator.main_clone(project)
    tip = locator.main_tip(project, branch)
    if tip is None:
        return (f"the binding's mainFollows names the branch {branch}, and the main clone {main} has no branch "
                f"{branch}: name a branch the main clone has")
    if git(code, "merge-base", "--is-ancestor", tip, "HEAD", check=False).returncode == 0:
        return None
    return (f"the main clone's {branch} ({tip[:8]}) is not merged into this checkout's HEAD ({code}), so this work "
            f"order would not measure the engine changes merged into {branch}: merge {branch} into this branch (in "
            f"a lane clone: git pull {main} {branch}), then measure and seal the baseline again")


def main_follows_note(project, b: dict, seal_events: list, roots) -> str | None:
    """Close's note when the main clone's mainFollows branch has engine commits (touching the code roots) that were
    not in the commit the work order's first baseline seal records: another work order closed meanwhile. None when
    the switch is off, or there are none, or git cannot count them."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import locator
    try:
        branch = locator.main_follows(b)
    except locator.BadMainFollows:
        return None  # close never refuses on it: the seal and preflight name the form
    firsts = [e for e in seal_events if e.get("kind") == "sealed" and e.get("fileKind") == "baseline"
              and e.get("round") == "first"]
    commit = firsts[-1].get("commit") if firsts else None
    tip = locator.main_tip(project, branch) if branch and project is not None else None
    if not (commit and tip):
        return None
    n = locator.missing_engine_commits(project, tip, commit, roots)
    if not n:
        return None
    return (f"the main clone's {branch} has {n} engine commit(s) that were not in {commit} when this work order's "
            "first baseline was sealed (another work order closed meanwhile): this change and those are first "
            f"measured together at the next work order's baseline, once {branch} is merged into this branch")


def in_read_order(project, ledger: Path, make):
    """make for ops_ledger.append to the writer's file ledger, given every ops ledger event in read order: each
    other file's events as they are now, and the writer's own file's as append reads them under its lock. With
    no writer id the one file is the writer's, so make gets exactly what append read, as before."""
    ol = ledger_module()
    return lambda own: make([ol.parse(x) for f in read_ledger(project) or [ledger]
                             for x in ol.lines_of(f.read_bytes() if f.is_file() else b"")])


def mode_refusal(project) -> str | None:
    """Why a seal is refused under the running mode (BK40): a mode in force turns predictions off, so there is nothing
    to seal (runtime/run_mode.py; a mode not in force lowers nothing). None otherwise. Read before any seal is written;
    the refusal is recorded as one gate-refused event, predict-gate:seal-mode-off."""
    if project is None:
        return None
    import run_mode  # project_of put runtime/ on the path
    off, _ = run_mode.predictions_off(project)
    if not off:
        return None
    return (f"predictions are off by the running mode {run_mode.named(off)}: write no prediction and seal nothing; "
            "close records the skip for a record folder with no prediction. A work order whose prediction is already "
            "sealed finishes either with the owner setting a mode with predictions on (`bakehouse mode set`), or with "
            "its prediction moved to history/ and retired (`predict-gate.sh retire`)")


def run_seal(cmd: str, wo: str, rnd: str, file: str, repo_arg: str | None, report: str | None = None,
             decision_id: str | None = None) -> int:
    """seal: one sealed event for a prediction, baseline or measured file. revise: a prediction changed
    after its seal. retire: a sealed round's file moved to history/. Each writes one chained event under
    the ledger lock; the checks that read the ledger run under the lock too."""
    path = Path(file).absolute()
    repo, rel, project, binding, code = seal_target(path, repo_arg, wo)
    if cmd == "seal" and (why := mode_refusal(project)):
        print(f"predict-gate: refused: {why}", file=sys.stderr)
        refusal_event("predict-gate:seal-mode-off", f"predict-gate {cmd}: predictions off by the running mode", why,
                      wo, None, code)
        return 1
    if cmd == "seal" and (why := off_branch_refusal(binding, code, wo)):
        print(f"predict-gate: {why}", file=sys.stderr)
        refusal_event("predict-gate:seal-off-branch", f"predict-gate {cmd}: off the work order's branch", why, wo,
                      None, code)
        return 1
    ledger = write_ledger(project)
    data = path.read_bytes()
    digest = sha256(data)
    if cmd == "retire":
        if HISTORY not in Path(rel).parts[:-1]:
            raise BadInput(f"{rel} is not under a {HISTORY}/ folder: retire follows a round moved to {HISTORY}/")
        fkind = None
    else:
        fkind, frnd = file_round(path.name)
        if frnd != rnd:
            raise BadInput(f"{path.name} is a round {frnd!r} file, not round {rnd!r}")
        if cmd == "revise" and fkind != "prediction":
            hist = (Path(rel).parent / HISTORY / path.name).as_posix()  # the route that replaces it (0.18.28)
            raise BadInput(f"{rel} is a {fkind} file: revise follows a prediction changed after its first seal. "
                           f"To replace a sealed {fkind} file: move it to {hist}, retire it there "
                           f"(predict-gate.sh retire {wo} {rnd} {hist} --decision <id>), then write the new "
                           f"{path.name}, commit it, and seal it (predict-gate.sh seal {wo} {rnd} {rel})")
        if fkind == "prediction":
            # the field check `check` runs, so a prediction `check` would refuse is refused before any code is
            # written, not after its measurement
            try:
                text = data.decode("utf-8")
            except UnicodeDecodeError:
                raise BadInput(f"{rel} is not UTF-8 text")
            try:
                check_prediction(load(path, text), path)
            except BadInput as e:
                raise BadInput(f"{e}; fix the prediction and {cmd} it again")
    extra, rc = {}, 0
    if cmd in ("revise", "retire"):
        if not DECISION_ID.fullmatch(decision_id):
            raise BadInput(f"--decision {decision_id} is not a decision id (d<yyyymmdd>-<6 hex>)")
        decided, _ = decisions(project)
        if decision_id in decided and decided[decision_id]["ask"].get("approves") is None:
            raise BadInput(f"decision {decision_id} was asked without --approves, so it cannot approve a {cmd}: "
                           f"ask one with --task {wo} --approves <option>")
        now = datetime.datetime.now().astimezone()
        why = decision_refusal(decided, decision_id, wo, now, before="now")
        if why:
            raise BadInput(why)
        extra["decision"] = decision_id
    if fkind == "measured":
        fields, rc = measured_fields(path, repo, report, code)
        extra.update(fields)
        roots = code_roots(binding)
        # the code the measurement read, by tree: close compares it when the head commit itself is gone
        extra["headTrees"] = code_trees(code, fields["head"], roots) if fields["head"] and roots else None

    def make(events):
        mine = [e for e in events if isinstance(e, dict) and e.get("kind") in ledger_module().SEALED_KINDS
                and e.get("task") == wo]
        kind, fk = {"seal": "sealed", "revise": "revised", "retire": "retired"}[cmd], fkind
        live = [e for e in mine if e.get("kind") != "retired" and not retire_of(e, mine)]
        if cmd == "seal" and (why := seal_refusal(path, rel, wo, rnd, fk, digest, events)):
            raise BadInput(why[0])
        # reads git, not the record: not in seal_refusal. A seal again of a first baseline's same bytes is not
        # checked again: the first seal was, and a merge now would change the baseline, which is never sealed
        if cmd == "seal" and fk == "baseline" and rnd == "first" and not any(
                e.get("fileKind") == "baseline" and e.get("round") == "first" and e.get("sha256") == digest
                for e in live) and (why := main_follows_refusal(project, binding, code)):
            raise BadInput(why)
        if cmd == "revise":
            same_round = [e for e in mine if e.get("round") == rnd and e.get("fileKind") == "prediction"]
            if not same_round:
                raise BadInput(f"no sealed prediction of {wo} round {rnd}: seal it before revising it")
            if same_round[-1].get("sha256") == digest:
                raise BadInput(f"{rel} is unchanged since its last seal or revise: there is nothing to revise")
        if cmd == "retire":
            hit = [e for e in live if e.get("sha256") == digest and isinstance(e.get("path"), str)
                   and history_path(e["path"]) == rel]
            if not hit:
                raise BadInput(f"no sealed file of {wo} moved to {rel}: retire takes <the sealed file's folder>/"
                               f"{HISTORY}/<its name>, holding the bytes it was sealed with")
            if hit[-1].get("round") != rnd:
                raise BadInput(f"{rel} was sealed as round {hit[-1].get('round')!r}, not round {rnd!r}")
            if (repo / hit[-1]["path"]).exists():
                raise BadInput(f"{hit[-1]['path']} is still there: retire follows its move to {HISTORY}/")
            fk = hit[-1].get("fileKind")
        commit = git(code, "rev-parse", "--short", "HEAD", check=False).stdout.strip() or None
        return {"ts": datetime.datetime.now().astimezone().isoformat(timespec="seconds"), "role": "engine",
                "kind": kind, "task": wo, "purpose": f"{kind} {fk} file", "round": rnd, "fileKind": fk,
                "path": rel, "sha256": digest, "commit": commit, "outcome": "done", **extra}

    unanchored = []

    def anchor(line: bytes):  # under the ledger lock: sealers never race each other for git's index
        ev = json.loads(line)
        nonlocal ledger
        ledger = ledger_module().locator.latest_file(ledger)  # the file append wrote to, under its lock
        finish_single(project)
        unanchored.append(ledger_module().anchor(
            ledger, line, f"ops ledger: {ev['kind']} {wo} round {rnd} {ev['fileKind']} (predict-gate.sh {cmd})"))

    ev = ledger_module().append(ledger, in_read_order(project, ledger, make), start=True, then=anchor)
    print(f"{ev['kind'].capitalize()}: {wo} round {rnd}, {ev['fileKind']} {rel}, sha256:{digest[:12]}, "
          f"in {ledger}.")
    if unanchored[0]:
        print(f"ANCHOR REFUSED: the {ev['kind']} line is written to the ledger but is not in a commit "
              f"({unanchored[0]}). Close counts only committed seals: seal again once the cause is gone.",
              file=sys.stderr)
        refusal_event("predict-gate:anchor", f"predict-gate {cmd}: line not anchored",
                      f"the {ev['kind']} line of {rel} is written to the ledger but is not in a commit | {unanchored[0]}",
                      wo, None, path)
        return 1
    sync_records(project)  # after the anchor commit
    if rc:
        print("The sealed check REFUSED: the seal records it, and close needs an approved retire for it.")
    return rc


def no_prediction_refusal(project, wo: str, rnd: str) -> str | None:
    """Why seal-code refuses round rnd of wo before it commits: no live (not retired) sealed or revised prediction
    of that round in the ops ledger. The line names the rounds that have one. None when the round has one."""
    ol = ledger_module()
    evs = [e for f in read_ledger(project) for x in ol.lines_of(f.read_bytes() if f.is_file() else b"")
           if isinstance(e := ol.parse(x), dict)]
    rounds = sorted({str(e.get("round")) for e in evs
                     if e.get("kind") in ("sealed", "revised") and e.get("fileKind") == "prediction"
                     and e.get("task") == wo and not retire_of(e, evs)})
    if rnd in rounds:
        return None
    have = f"rounds with one: {', '.join(rounds)}" if rounds else f"no round of {wo} has a sealed prediction yet"
    return (f"no sealed prediction of {wo} round {rnd} ({have}): seal the round's prediction first, or name the "
            "round it was sealed as; nothing is committed. A prediction sealed in another clone counts here once "
            "this clone's records have synced")


def off_branch_refusal(binding: dict, code: Path, wo: str, commits: bool = False) -> str | None:
    """Why seal or seal-code refuses the code checkout (BK18), or None: the work order's item names a branch
    (locator.work_order_branch, its `branch:` line) and the checkout is neither on that branch nor at its tip
    (locator.off_branch), so the HEAD it would record, or commit onto, is not the round's. commits (seal-code): the
    checkout must be on the branch itself, as `git commit` moves the branch checked out (the owner's blind review
    F2). An item with no `branch:` line keeps the behaviour before BK18."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import locator
    branch = locator.work_order_branch(code, binding, wo)
    found = locator.off_branch(code, branch, tip=not commits) if branch else None
    if found is None:
        return None
    if commits:
        return (f"the code checkout {code} is on {found}, not on {wo}'s branch {branch}: seal-code commits onto the "
                f"branch checked out. Run it from the checkout on {branch}, or pass --repo <that checkout>; nothing "
                "is sealed or committed")
    return (f"the code checkout {code} is on {found}, not on {wo}'s branch {branch} or at its tip: a seal records "
            f"the HEAD the round started from. Run it from the checkout on {branch}, or pass --repo <that checkout>; "
            "nothing is sealed or committed")


def run_seal_code(wo: str, rnd: str, repo_arg: str | None, commit_args: list) -> int:
    """Commit the round's first code and seal that commit: `git commit <commit_args>` in
    the working folder's repository, then one sealed event, fileKind code, with the commit, its parent and
    its code-root trees, anchored as every seal is. Close compares it with the round's prediction seal."""
    if not ROUND_ARG.fullmatch(rnd):
        raise BadInput(f"round {rnd!r} is not 'first' or a round label")
    if any(a == "--all" or (re.fullmatch(r"-[A-Za-z]+", a) and "a" in a[1:]) for a in commit_args):
        raise BadInput("stage the round's code with git add first: seal-code does not read -a")
    top = git(".", "rev-parse", "--show-toplevel", check=False)
    if top.returncode != 0:
        raise BadInput(f"{os.getcwd()} is not inside a git repository")
    repo, _, project, binding, _ = seal_target(Path(top.stdout.strip()), repo_arg, wo, folder=True)
    if why := mode_refusal(project):
        print(f"predict-gate: refused: {why}; nothing is committed", file=sys.stderr)
        refusal_event("predict-gate:seal-mode-off", "predict-gate seal-code: predictions off by the running mode", why,
                      wo, None, repo)
        return 1
    ledger = write_ledger(project)
    roots = code_roots(binding)
    if not roots:
        raise BadInput(f"{project.binding} names no signal.codeRoots or records.codeRoots, so no code commit can be "
                       "told apart")
    if not git(repo, "diff", "--cached", "--name-only", "--", *roots).stdout.strip():
        raise BadInput(f"nothing under the code roots ({', '.join(roots)}) is staged: seal-code commits the round's "
                       "first code. A commit that changes nothing under them (tests only) needs no seal: make it a "
                       "plain git commit, before or after the round's sealed code commit")
    if why := no_prediction_refusal(project, wo, rnd):
        raise BadInput(why)
    if why := off_branch_refusal(binding, repo, wo, commits=True):  # before git commit: it would commit onto the wrong branch
        print(f"predict-gate: {why}", file=sys.stderr)
        refusal_event("predict-gate:seal-off-branch", "predict-gate seal-code: off the work order's branch", why, wo,
                      None, repo)
        return 1
    p = subprocess.run(["git", "-C", str(repo), "commit", *commit_args], check=False)
    if p.returncode != 0:
        raise BadInput(f"git commit exited {p.returncode}: nothing is sealed")
    commit = git(repo, "rev-parse", "HEAD").stdout.strip()
    parent = git(repo, "rev-parse", "-q", "--verify", "HEAD^", check=False).stdout.strip() or None
    trees = code_trees(repo, commit, roots)

    def make(events):
        mine = [e for e in events if isinstance(e, dict) and e.get("kind") == "sealed" and e.get("task") == wo
                and e.get("fileKind") == "code" and e.get("round") == rnd]
        if mine:
            raise BadInput(f"round {rnd} of {wo} already has a sealed first code commit ({mine[0].get('commit', '')[:8]})"
                           f"; commit {commit[:8]} stays, unsealed")
        return {"ts": datetime.datetime.now().astimezone().isoformat(timespec="seconds"), "role": "engine",
                "kind": "sealed", "task": wo, "purpose": "sealed code commit", "round": rnd, "fileKind": "code",
                "path": None, "sha256": None, "commit": commit, "parent": parent, "codeTrees": trees,
                "outcome": "done"}

    unanchored = []

    def anchor(line: bytes):
        nonlocal ledger
        ledger = ledger_module().locator.latest_file(ledger)  # the file append wrote to, under its lock
        finish_single(project)
        unanchored.append(ledger_module().anchor(
            ledger, line, f"ops ledger: sealed {wo} round {rnd} code commit {commit[:8]} (predict-gate.sh seal-code)"))

    ledger_module().append(ledger, in_read_order(project, ledger, make), start=True, then=anchor)
    print(f"Sealed: {wo} round {rnd}, code commit {commit[:8]}, in {ledger}.")
    if unanchored[0]:
        print(f"ANCHOR REFUSED: the code seal is written to the ledger but is not in a commit ({unanchored[0]}). "
              "Close counts only committed seals: seal again once the cause is gone.", file=sys.stderr)
        refusal_event("predict-gate:anchor", "predict-gate seal-code: line not anchored",
                      f"the code seal of {commit[:8]} is written to the ledger but is not in a commit | {unanchored[0]}",
                      wo, None, repo)
        return 1
    sync_records(project)  # after the anchor commit
    return 0


def run_verify_chain(repo_arg: str | None, ledger_arg: str | None) -> int:
    """Report the ledger's chain: not started, whole, or the first broken link (exit 1)."""
    if ledger_arg:
        ledger = Path(ledger_arg)
    else:
        project = project_of(repo_arg or ".")
        if project is None:
            raise BadInput(f"{repo_arg or os.getcwd()} has no team (no .team/binding.json): give --repo or --ledger")
        files = read_ledger(project)
        import locator
        have = [f for f in files if f.is_file()]  # each writer file is its own chain
        if not have:
            raise BadInput(f"no ledger at {files[0]}")
        results = [(locator.ledger_name(f, project), *ledger_module().verify(f)) for f in have]
        for name, _, text in results:
            print("\n".join(f"{name}: {x}" for x in text.split("\n")))
        return 0 if all(ok for _, ok, _ in results) else 1
    if not ledger.is_file():
        raise BadInput(f"no ledger at {ledger}")
    ok, text = ledger_module().verify(ledger)
    print(text)
    return 0 if ok else 1


def main(argv) -> int:
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0 if argv else 2
    cmd, rest = argv[0], argv[1:]
    where = {}  # for the bad-input event: what the call was about
    try:
        if cmd == "check":
            import argparse
            ap = argparse.ArgumentParser(prog="predict-gate.sh check")
            ap.add_argument("--prediction", type=Path,
                            help="default: the measured file's round's moves.prediction<R>.json beside it")
            ap.add_argument("--measured", required=True, type=Path)
            ap.add_argument("--baseline", type=Path,
                            help=f"default: the round's own moves.baseline<R>.json beside the measured "
                                 f"file, else {BASELINE_NAME}")
            ap.add_argument("--override", default="", help="owner-approved reason; recorded in the ops ledger")
            ap.add_argument("--task", default="-", help="tracker id for the ops ledger line")
            a = ap.parse_args(rest)
            where.update(task=a.task, path=a.measured)
            if "--override" in rest and not a.override.strip():
                raise BadInput("--override needs a reason")
            m = MEASURED_RE.match(a.measured.name)
            rnd = m.group(1) if m else ""
            pred = a.prediction or next((a.measured.with_name(n) for n in prediction_names(rnd)
                                         if a.measured.with_name(n).is_file()), None)
            if pred is None:
                raise BadInput(f"no moves.prediction{rnd}.json beside {a.measured}: give --prediction")
            base = a.baseline or a.measured.with_name(
                named_baseline(pred) or baseline_name(rnd, lambda n: a.measured.with_name(n).is_file()))
            result = {}
            rc = run_check(pred, base, a.measured, a.override.strip(), a.task, result=result)
            if rc == 1:
                # with an override, rc 1 means the override could not be recorded (it keeps its own route, D2);
                # the refusal still stands, and its event routes to the record's project
                unrecorded = " | the owner's override could not be recorded" if a.override.strip() else ""
                refusal_event("predict-gate:check", "predicted-moves gate refused",
                              f"predicted-moves gate refused: {a.measured}{unrecorded} | refused lines: "
                              + refused_lines(result), a.task, result["failures"], a.measured)
            return rc
        if cmd == "close":
            import argparse
            ap = argparse.ArgumentParser(prog="predict-gate.sh close")
            ap.add_argument("work_order")
            ap.add_argument("--repo", help="default: the working directory's repository")
            ap.add_argument("--binding", help="default: the project's .team/binding.json")
            ap.add_argument("--merged", action="store_true",
                            help="step 10: check the record's files against the last close's sha256 values, and in records "
                                 "mode that the code merged into the default branch")
            a = ap.parse_args(rest)
            # close writes only to the project the locator finds for the repository (run_close), so its bad input does too
            where.update(task=a.work_order, path=a.repo or os.getcwd())
            return run_close(a.work_order, a.repo, a.binding, a.merged)
        if cmd == "released":
            import argparse
            ap = argparse.ArgumentParser(prog="predict-gate.sh released")
            ap.add_argument("work_order")
            ap.add_argument("--repo", help="default: the working directory's repository")
            ap.add_argument("--binding", help="default: the project's .team/binding.json")
            a = ap.parse_args(rest)
            return run_released(a.work_order, a.repo, a.binding)  # a view: its bad input writes no event either
        if cmd == "seal-code":
            import argparse
            cut = rest.index("--") if "--" in rest else len(rest)
            head, commit_args = rest[:cut], rest[cut + 1:]
            ap = argparse.ArgumentParser(prog="predict-gate.sh seal-code")
            ap.add_argument("work_order")
            ap.add_argument("round", help='"first" for the first round, else the round label ("fix1")')
            ap.add_argument("--repo", help="the project whose ledger it writes; default: this repository")
            a = ap.parse_args(head)
            where.update(task=a.work_order, path=Path.cwd())
            return run_seal_code(a.work_order, a.round, a.repo, commit_args)
        if cmd in ("seal", "revise", "retire"):
            import argparse
            ap = argparse.ArgumentParser(prog=f"predict-gate.sh {cmd}")
            ap.add_argument("work_order")
            ap.add_argument("round", help='"first" for the first round\'s files, else the round label ("fix1")')
            ap.add_argument("file")
            ap.add_argument("--repo", help="the project whose ledger it writes; default: the file's repository")
            if cmd == "seal":
                ap.add_argument("--report", help="the measure report holding base.sha and head.sha (measured only)")
            else:
                ap.add_argument("--decision", required=True, help="the owner's decision id that approves it")
            a = ap.parse_args(rest)
            where.update(task=a.work_order, path=Path(a.file).absolute())
            return run_seal(cmd, a.work_order, a.round, a.file, a.repo, getattr(a, "report", None),
                            getattr(a, "decision", None))
        if cmd == "verify-chain":
            import argparse
            ap = argparse.ArgumentParser(prog="predict-gate.sh verify-chain")
            ap.add_argument("--repo", help="default: the working directory's repository")
            ap.add_argument("--ledger", help="a ledger file, e.g. a scratch copy")
            a = ap.parse_args(rest)
            return run_verify_chain(a.repo, a.ledger)
        if cmd == "hook":
            return run_hook()
    except BadInput as e:
        print(f"predict-gate: bad input: {e}", file=sys.stderr)
        if where:
            refusal_event("predict-gate:input", f"predict-gate {cmd} refused its input",
                          f"predict-gate: bad input: {e}", where["task"], None, where["path"])
        return 2
    print("usage: predict-gate.sh check [--prediction P] --measured M [--baseline B] [--override R] [--task ID]\n"
          "       predict-gate.sh close <work-order> [--repo DIR] [--binding FILE] [--merged]\n"
          "       predict-gate.sh released <work-order> [--repo DIR] [--binding FILE]\n"
          "       predict-gate.sh seal <work-order> <round> <file> [--repo DIR] [--report R]\n"
          "       predict-gate.sh revise|retire <work-order> <round> <file> --decision <id> [--repo DIR]\n"
          "       predict-gate.sh seal-code <work-order> <round> [--repo DIR] -- <git commit args>\n"
          "       predict-gate.sh verify-chain [--repo DIR | --ledger FILE]\n"
          "       predict-gate.sh hook", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
