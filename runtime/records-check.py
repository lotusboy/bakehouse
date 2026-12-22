#!/usr/bin/env python3
"""Records against the process: each work order's record must hold what its job type declares, and a
work order that changed code must be closed. Deterministic, no AI, standard library only.

    python3 runtime/records-check.py [--repo .] [--binding FILE]
        [--ref REF] [--as-of YYYY-MM-DD] [--since YYYY-MM-DD] [--code-roots DIR ...]
        [--ledger FILE] [--register FILE] [--no-write] [--deletable] [--backfill-receipts [--write]]

The project is the repository at --repo (runtime/locator.py): its binding, its ops ledger and its
records folder. --binding and --ledger replace the project's own. It reads the repository with
read-only git commands at one ref and writes one file: the register, `registers/records.json` in the
records folder unless --register names another. docs/PROJECT-TEAM.md, "Records
against the process", is the full reference. --backfill-receipts writes no register: it lists the receipt
close would write for each close in the window made before receipts, and with --write writes each on a
close-receipt event in the ops ledger (backfill; docs/PROJECT-TEAM.md, "The close receipt").

THE CONTRACTS. runtime/record-contracts.json declares, per job type, the files that mark a record
folder as that job's record, who owns its flags, whether it closes through `predict-gate.sh close`,
and the artefacts it must hold. The binding's optional `records` object may set `since` and ADD
artefacts to a job; it can never remove or replace one (exit 2, and preflight check 2 fails).

THE WORK ORDERS. A work order is a tracker id (the binding's `tracker.id`) with at least one code
commit in the window. A commit belongs to the FIRST tracker id in its subject; a code commit touches
one of the code roots (`signal.codeRoots` when the signal names them, else the binding's `records.codeRoots`:
locator.code_roots; --code-roots replaces either). The window runs from --since, else the
binding's `records.since`, else `windowDays` before --as-of, to the end of --as-of. A work order's
record folders are the folders directly under the binding's `reviews` whose name holds its id as a
whole token, case ignored. A step folder is one whose name matches the binding's `reviewName`, with
{n} any step number. A work order is a refactor when one of its folders holds the refactor proof
(`byte-identical*`) and no prediction; in a refactor, a step folder with no prediction is a refactor
step and owes its proof. Outside a refactor, a step folder or a folder holding `result*.md` is a
change record.

THE TWO RULES. Content, not presence: an empty file always fails.
  (a) `close`: a work order that owes a close has a `work-order-closed` event in the ops ledger. The
      latest one counts when every file it hashes sits at the top level of one of this work order's
      step folders; it carries the sha256 of every file `predict-gate.sh close` hashes in this
      record (each prediction, its measured file and its baseline, in the step folders that close
      reads: {n} = 1); every sha256 it carries matches that file at the ref; and no code commit is
      later than the record's latest measured file's commit (for a record with a round whose
      prediction is first committed on or after predict-gate's ORDER_FROM, by commit time; an older
      record keeps the older rule: the close's time is not before the last code commit). For a SEALED
      work order (one with sealed events) that time rule is replaced: it is stale when the code at the
      ref is not the code its latest measured seal read (predict-gate's sealed_stale, by commits and
      trees). And, unless OVERRIDDEN, predict-gate's own check
      passes on each prediction it carries, paired and read at the ref as close pairs it. An
      OVERRIDDEN close need not carry every file, and counts only when a `gate-refused` event
      `predict-gate.sh close` writes (purpose "work order close overridden") of this work order comes
      after its previous close and before this one; other events of the work order may sit between. A refactor never closes: a step without its proof, or a code commit that comes after
      the latest step proof (a `byte-identical*`, or a meaning-change step's measured file), is
      flagged `refactor.byte-identical`.
  (b) `<job>.<artefact>`: every record folder that marks a job holds each active artefact the job
      requires: a prediction that predict-gate's own checker accepts and that names a move (or declares
      "noMoves": true beside a measured pair that moved 0 keys); each
      prediction round's baseline and measured file, as flat JSON; a reviewer's mutation record in
      the mutation-record format (check_mutations), one beside each findings file (the artefact's
      `per`: findings.md owes mutations.json, findings-fix1.md owes mutations-fix1.json); each findings
      file not empty; any other artefact not empty. A findings file whose adding commit is before the job's `rounds.from` (the
      date (c) uses) owes no mutation file: it is history; a mutation file that exists is checked. A job whose contract
      says `nested` is also read in every folder below a record folder: a reviewer writes in a
      subfolder of the step folder it reviews. A survivor with no disposition is flagged. A row that
      carries a `batch` (the mutation runner's) is reconciled with the round's batch log beside it
      (rounds.first.log, rounds.fix.log): every logged row must be in the file with the same id,
      batch, mutation, site, gate, verdict and data (the disposition may change), and a file row's
      batch must be in the log; so a row an edit dropped or changed is caught whenever the edit was
      made. A row with no `batch` is the reviewer's own and is not reconciled. A mutation
      record's paths and gate ids are checked at the commit that last changed it. A `test-added` test
      was changed by a non-merge commit that descends from the one that first added its findings file.
  (c) `<job>.rounds`: a job that declares `rounds` (the reviewer) names each review round's files
      one way: findings.md and mutations.json, then findings-fix<N>.md and mutations-fix<N>.json for
      the re-check of fix round N. A findings-like file under any other name is flagged when the
      commit that added it is on or after `rounds.from`; an older one is history and is read as it is.
One flag per work order and rule. Each names its owner and its next step. A close made by the
owner's override (PREDICT_GATE_CLOSE_OVERRIDE) marks that work order's record flags `overridden`. A
clean close marks `superseded` the flags found only in folders that are not step folders (a design
or planning folder): the closed step record replaces them. A flag that holds an open survivor stays
open whatever the folder: its row stays as written, and only a later round's row that carries `settles` clears it.
A rule flagged on `promoteAt` work orders or more is a promote-to-code candidate for the owner.

THE KILL RATE. Every mutation row read in the window is counted per gate: killed and survived, the
mutation files (records) and the work orders it came from. A file is counted once, though a folder
named by several work orders is read for each. It is reported, never a target: a target invites easy
mutants.

THE LEDGER'S CURRENCY. For an owned repository, one `stream.currency` flag (work order `(stream)`, owner
pm) when the post-commit hook's ops-gap.sh warns that the ops ledger is behind. Never a promote-to-code
count.

THE CLOSE RECEIPT. Read only in local mode. In tree and records mode each close is judged from its folders
as above, so a close with a receipt (its own or backfilled) reads what it would read with none: an overridden
close with no sha256 reads as an override, any other close with no sha256 reads hash-mismatch. One exception, in
every mode: a close event whose receipt is not one close writes (another purpose, or a key missing or of the wrong
type: receipt_problem) reads not-its-record. receipt_problem cannot tell a hand-written event with close's purpose
and a well-shaped receipt from close's own, so in local mode rule (a) judges it by every check its files still
allow (BK49): no sha256 is hash-mismatch, the foreign check runs, and each hashed file that still exists is
hashed again and its pair checked; a gone one is skipped.
The door, health-signal and driver-signal read receipts in every mode (a named limit). In local mode, a work
order whose
latest close carries a receipt (`predict-gate.sh close` writes it; receipt() below) is judged from it, never
from its folders: rule (a) takes what close checked (its own
files, each pair's check, the sealed baselines) and judges only the override's event and staleness, by the
code and the receipt's measuredAt; rules (b) and (c) are the receipt's flags; the kill rate counts its
tallies. So its folders may be gone: a later close keeps what an earlier close's receipt holds of a folder it
no longer finds (carry). An open work order, and a close made before receipts, are read from the folders as
above. In local mode ("runs": "local") the folders are read from disk, and a file's time is its modification
time. --deletable lists, in local mode, the folders of the window's closed work orders whose close carries a
receipt, a folder several work orders name only once every one of them is closed with it (kept); it deletes
nothing, and writes no register.

Exit: 0 when the check completed, whatever it flagged; 2 bad input.
"""

from __future__ import annotations

import argparse
import base64
import contextlib
import copy
import fnmatch
import hashlib
import importlib.util
import io
import json
import os
import posixpath
import re
import subprocess
import sys
import zlib
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
CONTRACTS = HERE / "record-contracts.json"
CHECKS = ("prediction", "baseline", "measured", "nonempty", "mutations")
VERDICTS = ("killed", "survived")
MUTATION_FIELDS = ("id", "mutation", "site", "gate", "verdict")
NO_DISPOSITION = "survived and has no disposition"
OPEN_SURVIVOR = "survived and is open"
SETTLES_FORM = '"settles": "<earlier mutations file>#<row id>"'
REACH = re.compile(r"\breach\b\s*(?:[:=]|is)?\s*\d", re.IGNORECASE)
CLOSE_RULE = "close"
CLOSED_KIND = "work-order-closed"
REFUSED_KIND = "gate-refused"
OVERRIDDEN = "OVERRIDDEN"
CLOSE_REFUSED = "work order close overridden"  # the purpose predict-gate.py's run_close gives its gate-refused event
CLOSE_PURPOSE = "work order closed behind the predicted-moves gate"  # and its work-order-closed event
# a close made before receipts gets its receipt on a later event of its own (--backfill-receipts), never on a second close
BACKFILL_KIND = "close-receipt"
BACKFILL_PURPOSE = "close receipt for a close made before receipts"
# a close receipt's keys and their types: a receipt with any missing or of another type is not close's
RECEIPT_KEYS = {"folders": list, "steps": list, "jobs": list, "flags": list, "measuredAt": (str, type(None)),
                "baselines": (str, type(None)), "kill": dict, "findings": dict, "ground": dict, "drivers": dict}
STREAM = "(stream)"
CURRENCY_RULE = "stream.currency"
CURRENCY_NEXT = "bring the ops ledger up to date with the repository's commits"
PAIR = re.compile(r"(\S+) sha256:([0-9a-f]{64})")
BASE_PAIR = re.compile(r"baseline (\S+) \(sha256 ([0-9a-f]{64})\)")
DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")

sys.path.insert(0, str(HERE))
import run_mode  # noqa: E402 - SKIP, the close's record of a skip under predictions off (BK39)

_spec = importlib.util.spec_from_file_location("predict_gate", HERE / "predict-gate.py")
pg = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(pg)
sys.path.insert(0, str(HERE))
import locator  # noqa: E402 - the plugin's own module, beside this file

OVERRIDE = ('PREDICT_GATE_CLOSE_OVERRIDE="<reason> | covers: R-xxxxxx,..." predict-gate.sh close {wo}, naming '
            "every refusal id the close lists")
NEXT = {
    "close": "Run `predict-gate.sh close {wo}` from the repository. It passes only on a complete change "
             "record: produce each missing artefact by measuring it, never by writing it after the fact. "
             "A record that cannot be completed honestly closes only with the owner's override: " + OVERRIDE,
    "foreign": "The close does not hash this work order's own record. Run `predict-gate.sh close {wo}` on "
               "this work order's record; a close written by hand, or one that carries another work order's "
               "files, does not count.",
    "stale": "Code changed after the close. Record the later change (a new prediction round before its first "
             "edit), then run `predict-gate.sh close {wo}` again; or bring the owner's override: " + OVERRIDE,
    "proof": "A refactor step proves itself byte-identical. Re-run the step's byte-identical gates (BASE against "
             "BASE, then the step against BASE) and commit the result as byte-identical.txt in the step's "
             "record folder. A step whose output changed is not a refactor step: stop, and take it to the "
             "owner as a meaning change.",
    "mismatch": "The record changed after its close. Run `predict-gate.sh close {wo}` again on the record as "
                "it is (it writes a new event), or restore the closed file.",
    "prediction": "A prediction is written before the first edit, so it cannot be produced now. Bring the "
                  "owner's override: " + OVERRIDE + ". A prediction that does not parse is corrected only "
                  "with the owner's decision, cited as a `Prediction-approved:` trailer.",
    "baseline": "Measure it with the repository's own measurement, at the commit before the work order's "
                "first change, and commit it beside its prediction; or bring the owner's override: " + OVERRIDE,
    "measured": "Measure it with the repository's own measurement and commit it beside its prediction; or "
                "bring the owner's override: " + OVERRIDE,
    "nonempty": "Write it from what the run measured and commit it in the record folder; or bring the "
                "owner's override: " + OVERRIDE,
    "rounds": ("A review round's files have one name each (record-contracts.json, rounds): findings.md and "
               "mutations.json for the first review, findings-fix<N>.md and mutations-fix<N>.json for the "
               "re-check of fix round N. Rename the file to the name the flag gives with `git mv`, and commit "
               "its mutation record beside it; or bring the owner's override: ") + OVERRIDE,
    "mutations": ("The reviewer writes mutations.json beside findings.md (a re-check's findings-fix1.md: "
                  "mutations-fix1.json): one row per mutation performed, "
                  "{{id, mutation, site, gate, verdict, disposition}}, transcribed from the review's own "
                  "mutation table. A survivor's disposition is `test-added <test file or path::name>`, "
                  "`accepted: <reason>` stating its reach as a count, or `open: <finding id>`; an open "
                  "survivor stays flagged until a later round settles it with a row in its own mutations "
                  "file that carries \"settles\": \"<earlier mutations file>#<row id>\"; the old row stays as "
                  "written. Commit it in the review folder; or bring the owner's override: ") + OVERRIDE,
}


class BadInput(Exception):
    def __init__(self, msg, gate="records-check:input"):
        super().__init__(msg)
        self.gate = gate  # the gate id of the refusal event main writes (docs/PROJECT-TEAM.md, "Gate refusals")


def refusal_event(e: BadInput, path=None):
    """One gate-refused event for a refused input, waiting up to gate_event.COMMAND_WAIT_S. Best effort: a failed write changes nothing
    but one stderr line (gate_event.lost)."""
    try:
        sys.path.insert(0, str(HERE))
        import gate_event
        gate_event.lost("records-check", e.gate, gate_event.refused(
            e.gate, "records-check refused its input", f"records-check: bad input: {e}",
            path=None if path is None else str(path), wait=None))
    except Exception:  # noqa: BLE001, S110 - the event reports a refusal; it never changes one
        pass


def git(repo, *args, binary=False):
    p = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=not binary)
    if p.returncode:
        err = p.stderr if not binary else p.stderr.decode("utf-8", "replace")
        raise BadInput(f"git {' '.join(args[:3])} failed in {repo}: {err.strip()}")
    return p.stdout


# ---------- the contracts ----------

def load_contracts(path=CONTRACTS) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def binding_errors(binding: dict, contracts: dict | None = None) -> list:
    """Why the binding's `records` object is refused; [] when it is absent or only adds."""
    rec = binding.get("records")
    if rec is None:
        return []
    jobs = (contracts or load_contracts())["jobs"]
    if not isinstance(rec, dict):
        return ["'records' must be an object"]
    errs = [f"'records.{k}' is not a records field (since, jobs, testRoots, codeRoots)" for k in rec
            if k not in ("_about", "since", "jobs", "testRoots", "codeRoots")]
    roots = rec.get("testRoots")
    if roots is not None and not (isinstance(roots, list) and roots and all(
            isinstance(r, str) and r.strip("/") and not r.startswith("/") and ".." not in r.split("/") for r in roots)):
        errs.append(f"'records.testRoots' = {json.dumps(roots)} is not a list of repository folders, "
                    "for example [\"tests/\"]")
    code = rec.get("codeRoots")
    if code is not None and not (isinstance(code, list) and code and all(
            isinstance(r, str) and r.strip("/") and not r.startswith("/") and ".." not in r.split("/") for r in code)):
        errs.append(f"'records.codeRoots' = {json.dumps(code)} is not a list of repository folders, "
                    "for example [\"src/\"]")
    since = rec.get("since")
    if since is not None and not (isinstance(since, str) and DAY.match(since) and _date(since)):
        errs.append(f"'records.since' = {json.dumps(since)} is not a date, YYYY-MM-DD")
    elif since is not None and _date(since) > date.today():
        errs.append(f"'records.since' = {json.dumps(since)} is in the future: the window would hold nothing")
    added = rec.get("jobs", {})
    if not isinstance(added, dict):
        return errs + ["'records.jobs' must be an object of job -> {\"require\": [...]}"]
    for job, spec in added.items():
        where = f"records.jobs.{job}"
        if job not in jobs:
            errs.append(f"'{where}': no such job ({', '.join(jobs)}); a binding adds artefacts to a shipped job")
            continue
        if not isinstance(spec, dict):
            errs.append(f"'{where}' must be an object with 'require'")
            continue
        for k in spec:
            if k not in ("_about", "require"):
                errs.append(f"'{where}.{k}': a binding may add artefacts to a job (require), never change or "
                            "remove its defaults")
        req = spec.get("require", [])
        if not isinstance(req, list):
            errs.append(f"'{where}.require' must be a list")
            continue
        own = {r["id"] for r in jobs[job]["require"]}
        seen = set()
        for i, r in enumerate(req):
            at = f"{where}.require[{i}]"
            if not isinstance(r, dict) or set(r) - {"id", "glob"} or not all(
                    isinstance(r.get(k), str) and r.get(k).strip() for k in ("id", "glob")):
                errs.append(f"'{at}' must be exactly {{\"id\", \"glob\"}}, both text: an added artefact is "
                            "checked as present and not empty")
                continue
            if r["id"] in own:
                errs.append(f"'{at}' replaces the default artefact '{r['id']}': a binding may add, never remove "
                            "or replace")
            elif r["id"] in seen:
                errs.append(f"'{at}' repeats the id '{r['id']}'")
            if "/" in r["glob"]:
                errs.append(f"'{at}.glob' = {json.dumps(r['glob'])}: an artefact sits at the folder's top level")
            seen.add(r["id"])
    return errs


def _date(s):
    try:
        return date.fromisoformat(s)
    except ValueError:
        return None


def test_roots(binding: dict, contracts: dict) -> list:
    """The folders a `test-added <path>` may name: the binding's records.testRoots, else the shipped ones."""
    return [r.rstrip("/") + "/" for r in (binding.get("records") or {}).get("testRoots") or contracts["testRoots"]]


def merged_jobs(binding: dict, contracts: dict) -> dict:
    errs = binding_errors(binding, contracts)
    if errs:
        raise BadInput("the binding's records field: " + "; ".join(errs), "records-check:binding-records")
    jobs = copy.deepcopy(contracts["jobs"])
    for job, spec in ((binding.get("records") or {}).get("jobs") or {}).items():
        for r in spec.get("require", []):
            jobs[job]["require"].append({"id": r["id"], "check": "nonempty", "glob": r["glob"], "from": "binding"})
    return jobs


# ---------- the repository ----------

def id_search(form: str) -> re.Pattern:
    """The binding's tracker id form (a whole-id pattern) as a search for a whole token."""
    body = re.sub(r"^(\^|\\A)", "", form)
    body = re.sub(r"(\$|\\Z)$", "", body)
    try:
        return re.compile(rf"(?<![A-Za-z0-9])(?:{body})(?![A-Za-z0-9])")
    except re.error as e:
        raise BadInput(f"the binding's tracker.id does not compile: {e}")


def step_name(form: str, wo: str, n: str = r"[0-9]+", flags=re.I) -> re.Pattern:
    """The binding's reviewName for this work order: {date} a date, {id} the work order, {n} any step
    number, any other placeholder one path part. Case ignored, as the folder match is. With n="1" and
    flags=0 it is the name `predict-gate.sh close` reads (record_folders)."""
    return re.compile("".join({"date": r"\d{4}-\d{2}-\d{2}", "id": re.escape(wo), "n": n}.get(t[1:-1], r"[^/]+")
                              if re.fullmatch(r"\{\w+\}", t) else re.escape(t)
                              for t in re.split(r"(\{\w+\})", form) if t), flags)


def code_commits(repo, ref, since, until, roots, rx, after=None):
    """({work order: commits}, {work order: last committer time}, ["hash subject" naming no tracker id]). after: a
    time; only commits later than it count (records mode, where a record commit is no ancestor of the code)."""
    out = git(repo, "log", ref, "--no-merges", f"--since={since.isoformat()}T00:00:00",
              f"--until={until.isoformat()}T23:59:59", "--format=%h%x09%cI%x09%s", "--", *roots)
    by_id, last, uncredited = defaultdict(int), {}, []
    for line in out.splitlines():
        if line.count("\t") < 2:
            continue
        h, at, subject = line.split("\t", 2)
        if after is not None and datetime.fromisoformat(at) <= after:
            continue
        m = rx.search(subject)
        if m:
            by_id[m.group()] += 1
            t = datetime.fromisoformat(at)
            last[m.group()] = max(last.get(m.group(), t), t)
        else:
            uncredited.append(f"{h} {subject}")
    return dict(by_id), last, uncredited


def record_tree(repo, ref, reviews) -> tuple[dict, dict]:
    """({folder name: {top-level file name: blob}}, {folder name: {subfolder path: {file name: blob}}})
    under `reviews` at the ref. A symbolic link is not a file of the record."""
    tree, below = {}, {}
    for e in git(repo, "ls-tree", "-r", "-z", ref, "--", reviews + "/").split("\0"):
        if not e:
            continue
        meta, path = e.split("\t", 1)
        mode, kind, blob = meta.split()
        parts = path[len(reviews) + 1:].split("/")
        files = tree.setdefault(parts[0], {})
        if kind != "blob" or mode == "120000":
            continue
        if len(parts) == 2:
            files[parts[1]] = blob
        elif len(parts) > 2:
            below.setdefault(parts[0], {}).setdefault("/".join(parts[1:-1]), {})[parts[-1]] = blob
    return tree, below


class Reader:
    def __init__(self, repo, ref):
        self.repo, self.ref, self.cache = repo, ref, {}

    def blob(self, blob) -> bytes:
        if blob not in self.cache:
            self.cache[blob] = git(self.repo, "cat-file", "blob", blob, binary=True)
        return self.cache[blob]

    def text(self, blob) -> str:
        return self.blob(blob).decode("utf-8", "replace")

    def at_ref(self, path) -> bytes | None:
        p = subprocess.run(["git", "-C", str(self.repo), "cat-file", "blob", f"{self.ref}:{path}"],
                           capture_output=True)
        return p.stdout if p.returncode == 0 else None

    def exists(self, path) -> bool:
        """A file or a folder at the ref."""
        if path not in self.cache:
            self.cache[path] = subprocess.run(["git", "-C", str(self.repo), "cat-file", "-e", f"{self.ref}:{path}"],
                                              capture_output=True, check=False).returncode == 0
        return self.cache[path]

    def file_text(self, path) -> str | None:
        """A file's text at the ref; None for a folder or a missing path."""
        data = self.at_ref(path)
        return data.decode("utf-8", "replace") if data is not None else None

    def sha_at_ref(self, path) -> str | None:
        data = self.at_ref(path)
        return hashlib.sha256(data).hexdigest() if data is not None else None


# ---------- the reviewer's mutation record ----------

def gate_ids(binding: dict, text_at) -> set:
    """Every gate id the binding's `gates` pointers (`file#key`, `file#key.id`) name. text_at(path)
    returns a repository file's text, or None. Read with preflight's own pointer reader."""
    tp = None
    out = set()
    stack = [binding.get("gates")]
    while stack:
        node = stack.pop()
        if isinstance(node, dict):
            stack += list(node.values())
            continue
        if not isinstance(node, str) or not re.fullmatch(r"[^\s#]+#[^\s#]+", node):
            continue
        fname, ref = node.split("#")
        key, _, item = ref.partition(".")
        text = text_at(fname)
        if text is None:
            continue
        if fname.endswith(".json"):
            try:
                rows = json.loads(text).get(key)
            except (ValueError, AttributeError):
                continue
            ids = {r["id"] for r in rows if isinstance(r, dict) and isinstance(r.get("id"), str)} \
                if isinstance(rows, list) else set()
        elif fname.endswith((".yaml", ".yml")):
            if tp is None:  # lazy: team-preflight loads this module when it is imported
                spec = importlib.util.spec_from_file_location("team_preflight", HERE / "team-preflight.py")
                tp = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(tp)
            block = tp.yaml_block(text.split("\n"), key)
            ids = set(tp.yaml_items(block)) if block is not None else set()
        else:
            continue
        out |= ({item} & ids) if item else ids
    return out


def _gate_ok(g, gates: set, exists) -> bool:
    if not isinstance(g, str) or not g.strip() or g != g.strip():
        return False
    if g in gates:
        return True
    path = g.split("::", 1)[0]
    return not (path.startswith("/") or ".." in path.split("/") or " " in path) and exists(path.rstrip("/"))


def gate_label(g) -> str:
    return " + ".join(g) if isinstance(g, list) else g


def defines(text: str, name: str, last: bool) -> bool:
    """The file defines `name` as a class, or, for the last part of a path::name, as a `def test…`."""
    n = re.escape(name)
    return bool(re.search(rf"^[ \t]*class[ \t]+{n}(?=[\s(:])", text, re.MULTILINE) or last and name.startswith("test")
                and re.search(rf"^[ \t]*(?:async[ \t]+)?def[ \t]+{n}[ \t]*\(", text, re.MULTILINE))


def test_added_problem(target: str, exists, text_of, roots, changed=None) -> str | None:
    """Why `test-added <target>` names no test, or None. The path is a file, and either it lies under a
    test root or the target is `path::name` (pytest form) and the file defines each part: the last a
    `def test…` or a class, the parts before it classes. changed(path), when given, says whether a
    commit changed the file after the review that found the survivor (records-check only)."""
    path, _, name = target.partition("::")
    if not _gate_ok(path, set(), exists):
        return f"names {json.dumps(path)}, which is not a path in the repository"
    text = text_of(path) if text_of else None
    if text is None:
        return f"names {json.dumps(path)}, which is a folder, not a test file"
    if name:
        parts = [re.sub(r"\[.*\]$", "", x) for x in name.split("::")]
        if not all(x and defines(text, x, i == len(parts) - 1) for i, x in enumerate(parts)):
            return f"names {json.dumps(name)}, which {path} does not hold"
    elif not any(path.startswith(r) for r in roots):
        return (f"names {json.dumps(path)}, which is not a test file: it is not under the test roots "
                f"({', '.join(roots) or 'none'}) and names no test (path::name)")
    if changed is not None and not changed(path):
        return (f"names {json.dumps(path)}, which no commit changed after its findings file was first committed: "
                "a test-added test is written after the review that found the survivor")
    return None


def check_mutations(text: str, gates: set, exists, *, text_of=None, findings: str | None = None,
                    test_roots=(), open_ok: bool = False, changed=None, also=None, settles=None, settled=frozenset(),
                    changed_for=None, name: str = "<this file>", flagged=None) -> tuple[list, list]:
    """(rows that pass their own checks, [what is wrong]) for one mutations file. exists(path) says
    whether a repository path exists; text_of(path) is a file's text, or None. A row's disposition is
    checked only when it survived; a survivor with none is reported as "<id> survived and has no
    disposition". `open: <finding id>` must name a finding in `findings` (the findings file beside it);
    it is reported as still open unless open_ok (the stop check: a reviewer writes it before anyone
    has decided). changed: test_added_problem's commit-order check, when given. also(path): a second place a
    gate path may name, for the gate check alone: the records worktree, where the record folder and its drivers
    are, in records mode. BK67 (R1): settles {row id: what is wrong with its `settles`} (settles_of); a row that
    carries `settles` and is not in it settles nothing wrong; with settles None every `settles` names no earlier
    round's file. settled: the ids of this file's survivors a later round's row settles; such an `open:` row is not
    reported as still open. changed_for(settled file name): the commit-order check of a settles row's `test-added`,
    against the settled row's findings file. name: this file's name, for the open flag's settles row. flagged: a set
    this call fills with the id of every row that raises a flag here (BK67 fix round 1, F2: settles_of counts a
    settles row only when it raises none)."""
    gate_exists = (lambda p: exists(p) or also(p)) if also else exists
    try:
        data = json.loads(text)
    except ValueError as e:
        return [], [f"is not JSON: {e}"]
    if not isinstance(data, list):
        return [], ["is not a JSON list of mutation rows"]
    rows, bad, ids, marks = [], [], set(), []
    for i, r in enumerate(data):
        marks.append(len(bad))
        at = f"row {i + 1}"
        if not isinstance(r, dict):
            bad.append(f"{at} is not an object")
            continue
        if isinstance(r.get("id"), str) and r["id"].strip():
            at = r["id"]
        missing = [k for k in MUTATION_FIELDS if not (isinstance(r.get(k), str) and r[k].strip()
                                                      or k == "gate" and isinstance(r.get(k), list) and r[k])]
        if missing:
            bad.append(f"{at} has no {', '.join(missing)}")
            continue
        if at in ids:
            bad.append(f"{at} repeats an id")
            continue
        ids.add(at)
        g = r["gate"]
        if not (all(_gate_ok(x, gates, gate_exists) for x in g) if isinstance(g, list)
                else _gate_ok(g, gates, gate_exists)):
            bad.append(f"{at}'s gate {json.dumps(g)} is neither a gate id from the binding's gate list nor a path "
                       "in the repository")
            continue
        verdict = r["verdict"].strip().lower() if isinstance(r["verdict"], str) else None
        if verdict not in VERDICTS:
            bad.append(f"{at}'s verdict {json.dumps(r['verdict'])} is not killed or survived")
            continue
        rows.append(dict(r, verdict=verdict))
        if "settles" in r:
            why = (settles or {}).get(at) if settles is not None else (
                f"names no earlier round's mutations file in this folder ({SETTLES_FORM})")
            if why:
                bad.append(f"{at}'s settles {json.dumps(r['settles'])} {why}")
        d = r.get("disposition")
        if verdict == "survived" and at in settled and not (isinstance(d, str) and d.startswith("open:")):
            continue  # fix round 2 (owner's review F1): a settled survivor's own form is not judged; no edit can fix it
        if verdict == "killed":
            if d is not None:
                bad.append(f"{at} is killed and carries a disposition: a disposition is for a survivor")
        elif d is None or (isinstance(d, str) and not d.strip()):
            bad.append(f"{at} {NO_DISPOSITION}")
        elif not isinstance(d, str):
            bad.append(f"{at}'s disposition is not text")
        elif d.startswith("test-added "):
            own = changed_for(r["settles"].partition("#")[0]) if changed_for and isinstance(
                r.get("settles"), str) and at not in (settles or {}) else changed
            why = test_added_problem(d[len("test-added "):].strip(), exists, text_of, test_roots, own)
            if why:
                bad.append(f"{at}'s disposition {why}")
        elif d.startswith("accepted:"):
            if not REACH.search(d):
                bad.append(f"{at}'s accepted disposition does not state its reach as a count "
                           '("reach <n>"; 0 when it reaches nothing)')
        elif d.startswith("open:"):
            fid = (d[len("open:"):].split() or [""])[0].rstrip(".,;:)")
            if not (fid and findings and re.search(rf"(?<![\w-]){re.escape(fid)}(?![\w-])", findings)):
                bad.append(f"{at}'s disposition names finding {json.dumps(fid)}, which the findings file "
                           "beside it does not name")
            elif not open_ok and at not in settled:
                bad.append(f"{at} {OPEN_SURVIVOR} ({fid}): a later round settles it with a row in its own "
                           f'mutations file that carries "settles": "{name}#{at}" (killed, `test-added` or '
                           "`accepted:`); no round rewrites this row")
        else:
            bad.append(f"{at}'s disposition is neither `test-added <path>` nor `accepted: <reason>`, nor "
                       "`open: <finding id>` at review time")
    if flagged is not None:
        for r, a, b in zip(data, marks, marks[1:] + [len(bad)]):
            if b > a and isinstance(r, dict) and isinstance(r.get("id"), str):
                flagged.add(r["id"])
    return rows, bad


# ---------- rule (b): the record folder ----------

def marked(files, job) -> bool:
    return any(fnmatch.fnmatchcase(n, g) for n in files for g in job["marks"])


def owed_name(req, name) -> str:
    """The artefact a file matching req's `per` glob owes: what per's * matched, put into req's glob."""
    head, _, tail = req["per"].partition("*")
    return req["glob"].replace("*", name[len(head):len(name) - len(tail)], 1)


def round_name(job, n: int, kind: str) -> str:
    """The declared name of round n's file of this kind (findings or mutations); round 0 is the first review."""
    r = job["rounds"]
    return r["first"][kind] if n == 0 else r["fix"][kind].replace("{n}", str(n))


def declared(name: str, job) -> int | None:
    """The round a declared findings name belongs to, or None."""
    r = job.get("rounds")
    if not r:
        return None
    if name == r["first"]["findings"]:
        return 0
    head, _, tail = r["fix"]["findings"].partition("{n}")
    m = re.fullmatch(re.escape(head) + "([1-9][0-9]*)" + re.escape(tail), name)
    return int(m.group(1)) if m else None


def claimed(jobs: dict, name: str) -> list:
    """The file globs every other job's marks claim: such a file is that job's, never a findings file."""
    return [g for n, j in jobs.items() if n != name for g in j["marks"] + j.get("marksOutsideRefactor", [])]


def lookalike(name: str, job, claimed_globs=()) -> bool:
    """A findings-like file: a .md whose name holds one of the job's rounds.like words, case ignored, and
    that no other job claims."""
    low = name.lower()
    return bool(job.get("rounds")) and low.endswith(".md") and any(w in low for w in job["rounds"]["like"]) \
        and not any(fnmatch.fnmatchcase(name, g) for g in claimed_globs)


def misnamed(names, job, claimed_globs=()) -> list:
    """[(name, the declared findings name it should have, its mutations name)] for each findings-like name
    in one folder that is not a declared round name. The round is the name's own fix<N>, else the
    folder's next free round."""
    taken = {r for n in names if (r := declared(n, job)) is not None}
    out = []
    for n in sorted(names):
        if declared(n, job) is not None or not lookalike(n, job, claimed_globs):
            continue
        m = re.search(r"fix-?([1-9][0-9]*)", n, re.IGNORECASE)
        k = int(m.group(1)) if m else (max(taken) + 1 if taken else 0)
        taken.add(k)
        out.append((n, round_name(job, k, "findings"), round_name(job, k, "mutations")))
    return out


def log_name(job, name: str) -> str | None:
    """The batch log the job's rounds declare beside mutations file `name` (mutations.json ->
    rounds.first.log), or None when the job declares none or `name` is no round's mutations file."""
    r = job.get("rounds") if job else None
    if not r or "log" not in r["first"]:
        return None
    if name == r["first"]["mutations"]:
        return r["first"]["log"]
    head, _, tail = r["fix"]["mutations"].partition("{n}")
    m = re.fullmatch(re.escape(head) + "([1-9][0-9]*)" + re.escape(tail), name)
    return r["fix"]["log"].replace("{n}", m.group(1)) if m else None


def mutations_round(job, name: str) -> int | None:
    """The round a declared mutations name belongs to (mutations.json 0, mutations-fix<N>.json N), or None."""
    r = job.get("rounds") if job else None
    if not r:
        return None
    if name == r["first"]["mutations"]:
        return 0
    head, _, tail = r["fix"]["mutations"].partition("{n}")
    m = re.fullmatch(re.escape(head) + "([1-9][0-9]*)" + re.escape(tail), name)
    return int(m.group(1)) if m else None


def settles_of(files, job, read, refused=None) -> tuple[dict, dict]:
    """BK67 (R1): every round's mutations file in one folder, read for its settles rows. (why, settled): why[file]
    is {row id: what is wrong with its `settles`}; settled[file] the ids of its survivors that exactly one later
    round's row settles. A settles names an earlier round's mutations file in this folder and a survivor in it,
    and no other row settles that survivor. A settles value splits at its first "#": file names hold none (F3).
    Fix round 1 (F1, F2): a settles row counts only when its mutations file is one check_folder checks (its round's
    findings file is beside it) and, when refused is given, the row raises no flag there: refused(file, why[file])
    is the set of ids of that file's rows that raise a flag, its own open-survivor flag aside (that flag moves to
    it, (2)). A row that does not count leaves the earlier survivor flagged."""
    rnd = {n: k for n in files if (k := mutations_round(job, n)) is not None}
    checked = {n for n in rnd if round_name(job, rnd[n], "findings") in files}
    rows = {}
    for n in rnd:
        try:
            data = json.loads(read.text(files[n]))
        except ValueError:
            data = None
        rows[n] = [r for r in data if isinstance(r, dict) and isinstance(r.get("id"), str)] \
            if isinstance(data, list) else []
    why, claims = defaultdict(dict), defaultdict(list)
    for n in sorted(rnd, key=lambda x: (rnd[x], x)):
        for r in rows[n]:
            if "settles" not in r:
                continue
            f, _, rid = r["settles"].partition("#") if isinstance(r["settles"], str) else ("", "", "")
            old = next((x for x in rows.get(f, []) if x["id"] == rid), None)
            if f not in rnd or rnd[f] >= rnd[n]:
                why[n][r["id"]] = f"names no earlier round's mutations file in this folder ({SETTLES_FORM})"
            elif old is None:
                why[n][r["id"]] = f"names no row {json.dumps(rid)} in {f}"
            elif not (isinstance(old.get("verdict"), str) and old["verdict"].strip().lower() == "survived"):
                why[n][r["id"]] = f"names {rid} in {f}, which did not survive: only a survivor is settled"
            else:
                claims[(f, rid)].append((n, r["id"]))
    for (f, rid), by in claims.items():
        if len(by) > 1:
            for n, i in by:
                why[n][i] = (f"names {rid} in {f}, which {' and '.join(f'{m}#{j}' for m, j in by)} each settle: a "
                             "survivor is settled by one row")
    flags = {}
    settled = defaultdict(set)
    for (f, rid), by in claims.items():
        if len(by) != 1:
            continue
        n, i = by[0]
        if n not in checked:
            continue  # F1: an unpaired mutations file is never checked, so it settles nothing
        if refused is not None:
            if n not in flags:
                flags[n] = refused(n, why.get(n, {}))
            if i in flags[n]:
                continue  # F2: a refused row settles nothing
        settled[f].add(rid)
    return why, settled


def reconcile(text: str, log_text: str | None, name: str, log: str) -> list:
    """[what is wrong] between a mutations file and its batch log. The runner writes each row to the log
    first, so the log is what the batch measured: every logged row is in the file with the same runner
    fields (all but the disposition), and every file row that carries a batch is in the log."""
    try:
        data = json.loads(text)
    except ValueError:
        return []  # check_mutations reports it
    if not isinstance(data, list):
        return []
    batched = [r for r in data if isinstance(r, dict) and "batch" in r]
    if log_text is None:
        return [f"{r.get('id')} carries batch {json.dumps(r['batch'])}, and there is no {log} beside {name}: "
                "a runner row is checked against its batch log" for r in batched]
    bad, logged = [], []
    for i, line in enumerate(log_text.split("\n")):
        if not line.strip():
            continue
        try:
            e = json.loads(line)
            row = e["row"]
            if not (isinstance(row, dict) and isinstance(row.get("id"), str) and e.get("batch") == row.get("batch")):
                raise ValueError("no row with an id and the line's batch")
        except (ValueError, KeyError, TypeError) as x:
            bad.append(f"{log} line {i + 1} is not a batch log line ({x})")
            continue
        logged.append(row)
    have = {}
    for r in data:
        if isinstance(r, dict):
            have.setdefault(r.get("id"), r)
    for row in logged:
        r = have.get(row["id"])
        if r is None:
            bad.append(f"{row['id']} ({row.get('verdict')}) is in {log} (batch {row['batch']}) but not in {name}: "
                       f"an edit dropped it; copy the row back from {log}")
            continue
        for k in row:
            if k != "disposition" and r.get(k) != row[k]:
                bad.append(f"{row['id']}'s {k} in {name} is {json.dumps(r.get(k))}; {log} has {json.dumps(row[k])} "
                           f"(batch {row['batch']}): an edit changed what the runner measured")
    held = {(row["id"], row["batch"]) for row in logged}
    bad += [f"{r.get('id')} carries batch {json.dumps(r['batch'])}, which {log} does not hold for it: a runner row "
            "is checked against its batch log" for r in batched if (r.get("id"), r["batch"]) not in held]
    return bad


def mutations_file(n, files, rid, kind, read, gates, rows, record_at, roots, open_ok, findings=None,
                   changed=None, job=None, also=None, settle=None, flagged=None) -> list:
    """settle: settles_of's (why, settled) for the folder (BK67). flagged: check_mutations' set of flagged row ids."""
    text = read.text(files[n])
    if not text.strip():
        return [(rid, kind, f"{n} is empty")]
    at, at_gates = record_at(n) if record_at else (read, gates)
    why, settled = settle or ({}, {})
    k = mutations_round(job, n)
    got, bad = check_mutations(text, at_gates, at.exists, text_of=at.file_text,
                               findings=read.text(files[findings]) if findings else None,
                               test_roots=roots, open_ok=open_ok,
                               changed=changed(findings, n) if changed and findings else None,
                               also=also(n) if also else None, settles=why.get(n, {}) if k is not None else None,
                               settled=settled.get(n, frozenset()), name=n,
                               changed_for=(lambda f: changed(round_name(job, mutations_round(job, f), "findings"), n))
                               if changed and k is not None else None, flagged=flagged)
    if rows is not None:
        rows[n] = got
    log = log_name(job, n)
    if log:
        bad += reconcile(text, read.text(files[log]) if log in files else None, n, log)
    return [(rid, kind, f"{n}: {b}") for b in bad]


def check_folder(files, job, read: Reader, gates: set = frozenset(), rows: dict | None = None,
                 record_at=None, roots=(), open_ok: bool = False, changed=None, added=None, also=None,
                 skipped: bool = False, mine=None) -> list:
    """[(artefact id, check kind, what is wrong)] for one record folder against one job's contract.
    A mutations check puts the rows it read into `rows`, by file name (an unreadable file holds []).
    record_at(file name) -> (Reader, gate ids) at the commit that last changed that file: a mutation
    record's paths are checked where it was written, not where the register reads it. Without it,
    `read` and `gates` are used. roots: the test roots; open_ok: an `open:` survivor is not reported.
    changed(findings name, mutations name) -> changed(path) or None: test-added's commit-order check.
    added(file name) -> the day its adding commit was made: a `per` file added before the job's
    rounds.from owes nothing. Without it, every one owes its file (the stop check). also(file name) -> exists(path)
    in the records worktree (records mode): a mutation row's gate path may name a file there too (a driver in the
    record folder); every other path is read in the code alone. mine: the file names the stop check holds this run to
    (BK66, the owner's ruling A2): a `per` pair neither of whose files is in it was an earlier round's, and is read as
    context only, never checked. None checks every pair (the register)."""
    out = []
    settle = None  # BK67 (R1): settles_of, read once per folder when a mutations artefact is checked

    def refused(n, why_n):
        """The ids of n's rows that raise a flag in check_mutations, its open-survivor flag aside (fix round 1, F2)."""
        flagged = set()
        mutations_file(n, files, "", "mutations", read, gates, None, record_at, roots, True,
                       round_name(job, mutations_round(job, n), "findings"), changed, job, also, ({n: why_n}, {}),
                       flagged)
        return flagged
    preds = sorted(n for n in files if pg.PREDICTION_RE.match(n))
    rounds = []
    for n in preds:
        named = None
        try:
            named = pg.check_prediction(pg.load(Path(n), read.text(files[n])), Path(n))["baseline"]
        except pg.BadInput:
            pass
        rounds.append((pg.PREDICTION_RE.match(n).group(1), named))
    rounds = rounds or [("", None)]
    for req in job["require"]:
        if req.get("active") is False:
            continue
        kind, rid = req["check"], req["id"]
        if skipped and not preds and kind in ("prediction", "baseline", "measured"):
            continue  # closed under predictions off (BK39): the close recorded that no prediction was asked
        if kind == "prediction":
            if not preds:
                out.append((rid, kind, "no moves.prediction*.json: a prose prediction is not checked by a machine"))
            for n in preds:
                text = read.text(files[n])
                if not text.strip():
                    out.append((rid, kind, f"{n} is empty"))
                    continue
                try:
                    pred = pg.check_prediction(pg.load(Path(n), text), Path(n))
                    moved = None if pred["moves"] else pg.pair_moved(
                        n, pred, lambda x: x in files, lambda x: read.text(files[x]))
                    if why := pg.no_move_refusal(len(pred["moves"]), pred["noMoves"], moved):
                        out.append((rid, kind, f"{n} {why}"))
                except pg.BadInput as e:
                    out.append((rid, kind, f"{n} does not parse under predict-gate's checker: {e}"))
        elif kind in ("baseline", "measured"):
            for rnd, named in rounds:
                name = (named or pg.baseline_name(rnd, lambda x: x in files)) if kind == "baseline" \
                    else f"moves.measured{rnd}.json"
                if name not in files:
                    out.append((rid, kind, f"{name} is missing"))
                    continue
                text = read.text(files[name])
                if not text.strip():
                    out.append((rid, kind, f"{name} is empty"))
                    continue
                try:
                    pg.flat(pg.load(Path(name), text), Path(name))
                except pg.BadInput as e:
                    out.append((rid, kind, f"{name} is not flat JSON: {e}"))
        elif req.get("per"):
            owed = {}
            for m in sorted(files):
                if fnmatch.fnmatchcase(m, req["per"]):
                    owed.setdefault(owed_name(req, m), m)
            for n, m in owed.items():
                if mine is not None and n not in mine and m not in mine:
                    continue  # an earlier round's pair: context only (BK66, A2)
                if n not in files:
                    if not (added and job.get("rounds") and added(m) < job["rounds"]["from"]):
                        out.append((rid, kind, f"no file matches {n}"))
                elif kind == "mutations":
                    if rows is not None:
                        rows.setdefault(n, [])
                    settle = settle or settles_of(files, job, read, refused)
                    out += mutations_file(n, files, rid, kind, read, gates, rows, record_at, roots, open_ok, m, changed,
                                          job, also, settle)
                elif not read.text(files[n]).strip():
                    out.append((rid, kind, f"{n} is empty"))
        else:
            hits = sorted(n for n in files if fnmatch.fnmatchcase(n, req["glob"]))
            if kind == "mutations" and rows is not None:
                for n in hits:
                    rows.setdefault(n, [])
            if not hits:
                out.append((rid, kind, f"no file matches {req['glob']}"))
            elif not any(read.text(files[n]).strip() for n in hits):
                out.append((rid, kind, f"{', '.join(hits)} is empty"))
            elif kind == "mutations":
                settle = settle or settles_of(files, job, read, refused)
                for n in hits:
                    out += mutations_file(n, files, rid, kind, read, gates, rows, record_at, roots, open_ok,
                                          job=job, also=also, settle=settle)
    return out


# ---------- rule (a): the close ----------

def closes(ledger) -> dict:
    """{task: [every event of that task, in ledger order]}. ledger: one file, or the ledger's files in read order
    (locator.ledger_files)."""
    out = defaultdict(list)
    for line in pg.ledger_lines(ledger):
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if isinstance(ev, dict) and ev.get("task"):
            out[ev["task"]].append(ev)
    return out


def gate_fails(pairs, read: Reader, gone_ok: bool = False) -> list:
    """Each carried prediction that predict-gate's own check refuses, paired as `predict-gate.sh close`
    pairs it, every file read at the ref. gone_ok: a pair whose prediction, measured or baseline file is gone is
    skipped, not refused (a local-mode close with a receipt, whose folder may be deleted: BK49)."""
    out = []
    for p, _ in pairs:
        folder, name = posixpath.split(p)
        m = pg.PREDICTION_RE.match(name)
        if not m:
            continue
        rnd, texts = m.group(1), {"prediction": read.at_ref(p)}
        try:
            named = pg.named_baseline(Path(p), (texts["prediction"] or b"").decode("utf-8", "replace"))
        except pg.BadInput:
            named = None
        files = {"prediction": p, "measured": f"{folder}/moves.measured{rnd}.json",
                 "baseline": f"{folder}/" + (named or pg.baseline_name(
                     rnd, lambda x: read.at_ref(f"{folder}/{x}") is not None))}
        texts.update((k, read.at_ref(files[k])) for k in ("measured", "baseline"))
        absent = [files[k] for k in files if texts[k] is None]
        if absent:
            if not gone_ok:
                out.append(f"{p} (not at the ref: {', '.join(absent)})")
            continue
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                rc = pg.run_check(Path(p), Path(files["baseline"]), Path(files["measured"]), "", "",
                                  {k: v.decode("utf-8", "replace") for k, v in texts.items()})
        except pg.BadInput as e:
            out.append(f"{p} (bad input: {e})")
            continue
        if rc:
            out.append(f"{p} (check exit {rc} against {files['measured']}, baseline {files['baseline']})")
    return out


def skipped_close(events) -> bool:
    """True when the latest work-order-closed event of these events records a skip under predictions off: a part of
    its note starts with run_mode.SKIP (BK39)."""
    at = [e for e in events or [] if e.get("kind") == CLOSED_KIND]
    return bool(at) and any(p.startswith(run_mode.SKIP) for p in (at[-1].get("note") or "").split("; "))


def close_state(events, read: Reader, own: list, need: set, last: datetime | None,
                measured_at: datetime | None = None, sealed: tuple = (False, None),
                receipt: bool = False, local: bool = False) -> tuple[str, str | None]:
    """(closed | overridden | not-closed | hash-mismatch | not-its-record | stale, what is wrong). The
    latest close counts. events: every event of this work order, in ledger order. own: its step
    folders, as paths in the repository. need: the files `predict-gate.sh close` hashes in them.
    measured_at: the latest measured file's commit time, for a record the code-order rules judge.
    sealed: (whether the work order has sealed events, why its code is stale or None[, why a measured seal's
    baseline is not the one at the ref, or None]), from predict-gate's sealed_stale and baseline_refusals: a
    sealed work order is stale by commits and trees, never by times. receipt: records-check read the latest
    close's receipt, which build() does only in local mode (BK47 fix1), so what close judged (the files it needs,
    each pair's check, the sealed baselines) is not judged again; local: runs "local", where a closed folder may be
    deleted, so a file the note carries is judged only while it exists (BK49). The branch for a receipt outside local mode (the owner's ruling B,
    d20261216-4cb6ff: the note's sha256 still compared at the ref) is kept, and no caller reaches it now. In every
    mode, a close event whose receipt is not one close writes (another purpose, or a key missing or of the wrong
    type: receipt_problem) is not-its-record; a hand-written event with close's purpose and a well-shaped receipt
    passes that check, and in local mode this branch judges it by every check its files still allow (BK49): a note
    with no sha256, not overridden, is hash-mismatch; the foreign check runs on its pairs; each carried file that
    exists is hashed again and its pair goes through gate_fails; a file that is gone is skipped; and need, which
    build() takes from the step folders still on disk, found by name, whatever the receipt lists, must be carried
    (BK49 fix round 1: a note that leaves out a file close hashes in a folder still there, while that file still
    exists, is hash-mismatch)."""
    at = [i for i, e in enumerate(events or []) if e.get("kind") == CLOSED_KIND]
    if not at:
        return "not-closed", None
    ev = events[at[-1]]
    if "receipt" in ev and (forged := receipt_problem(ev)):
        return "not-its-record", forged
    note = ev.get("note") or ""
    pairs = PAIR.findall(note) + BASE_PAIR.findall(note)
    overridden = note.startswith(OVERRIDDEN)
    since = at[-2] + 1 if len(at) > 1 else 0  # any event of this work order may sit between the two
    if overridden and not any((e.get("kind"), e.get("purpose")) == (REFUSED_KIND, CLOSE_REFUSED)
                              for e in events[since:at[-1]]):
        return "not-its-record", ("the latest work-order-closed event says OVERRIDDEN, and no gate-refused event "
                                  f"from `predict-gate.sh close` (purpose \"{CLOSE_REFUSED}\") of this work order "
                                  "comes after its previous close and before it")
    if receipt and not local:
        need = []
    if not pairs and not overridden and (local or not receipt):
        return "hash-mismatch", "the latest work-order-closed event carries no sha256"
    foreign = [p for p, _ in pairs if not any(p.startswith(d + "/") and "/" not in p[len(d) + 1:] for d in own)]
    if foreign:
        return "not-its-record", ("the latest work-order-closed event hashes file(s) outside this work order's "
                                  f"record folders: {', '.join(foreign)} (a close hashes only files in its step folders)")
    if receipt and local:  # BK49: each carried file that still exists is judged; one that is gone is skipped
        pairs = [(p, h) for p, h in pairs if read.at_ref(p) is not None]
        need = {p for p in need if read.at_ref(p) is not None}  # fix round 1: a needed file that is gone, too
    bad = [p for p, h in pairs if read.sha_at_ref(p) != h]
    if bad:
        return "hash-mismatch", f"the latest work-order-closed event's sha256 does not match {', '.join(bad)}"
    missing = sorted(set(need) - {p for p, _ in pairs})
    if not overridden and not need and not receipt and not skipped_close(events):
        return "not-its-record", ("the record holds no prediction in a step folder `predict-gate.sh close` reads, "
                                  "so a close of it cannot be clean")
    if not overridden and not receipt and need and len(missing) == len(need):
        return "not-its-record", ("the latest work-order-closed event carries none of the files `predict-gate.sh "
                                  f"close` hashes in this record: {', '.join(missing)}")
    if not overridden and missing:
        return "hash-mismatch", f"the latest work-order-closed event does not carry the sha256 of {', '.join(missing)}"
    failed = [] if overridden or (receipt and not local) else gate_fails(pairs, read, gone_ok=receipt)
    if failed:
        return "not-its-record", ("predict-gate's own check refuses a pair the latest work-order-closed event "
                                  f"carries: {'; '.join(failed)}")
    if sealed[0] and len(sealed) > 2 and sealed[2]:
        return "hash-mismatch", sealed[2]
    if sealed[0]:
        return ("stale", sealed[1]) if sealed[1] else (("overridden" if overridden else "closed"), None)
    try:
        at = datetime.fromisoformat(ev.get("ts") or "")
        at = at if at.tzinfo else at.astimezone()
    except (TypeError, ValueError):
        at = None
    if at is None or (last and at < last and measured_at is None):
        return "stale", ("the latest work-order-closed event has no time" if at is None else
                         f"the latest work-order-closed event ({ev['ts']}) is older than the work order's last "
                         f"code commit ({last.isoformat()})")
    if last and measured_at is not None and last > measured_at:
        return "stale", (f"the work order's last code commit ({last.isoformat()}) is later than its latest measured "
                         f"file's commit ({measured_at.isoformat()}); a close run again measures nothing")
    return ("overridden" if overridden else "closed"), None


# ---------- the check ----------

def stream_currency(repo: Path) -> list:
    """Why the ops ledger is behind the repository, or [] when it is not."""
    why = []
    try:
        p = subprocess.run([str(HERE / "ops-gap.sh")], capture_output=True, text=True,
                           env=dict(os.environ, OPS_REPO=str(repo)))
    except OSError:
        return why
    if p.returncode == 0 and p.stdout.startswith("⚠"):
        why.append(p.stdout.splitlines()[0].lstrip("⚠ ") + " (the post-commit hook's warning)")
    return why


def history(repo, ref, binding: dict, base: str, code=None, local: bool = False, unjudged: list | None = None):
    """The record's history at the ref, for check_folder: record_at(path) -> (Reader, gate ids) at the commit
    that last changed path; added(path) -> the day its adding commit was made; changed_at(folder) ->
    check_folder's `changed`, for a folder under base. code: (the code repository, its ref) when the record is
    in the records worktree (records mode): there the code is read at the last code commit made no later than
    the record's commit, and a test "changed after the findings" is a code commit made after the findings' commit,
    by commit time, since a record commit is no ancestor of the code. local: the record is on disk and never in git
    (runs "local"): a file's time is its modification time, and the code is read at ref; a test-added test's order
    against its findings is not judged there (a rewrite moves a file's time), and each such test is added to
    unjudged, so the register says so."""
    at_commit = {}

    def mtime(path):
        return datetime.fromtimestamp(os.path.getmtime(Path(repo) / path)).astimezone()

    def record_at(path):
        commit = git(repo, "log", "-1", "--format=%H", ref, "--", path).strip() or ref
        if code:
            t = git(repo, "log", "-1", "--format=%cI", commit).strip()
            commit = git(code[0], "log", "-1", "--format=%H", f"--until={t}", code[1]).strip() or code[1]
        if commit not in at_commit:
            r = Reader(code[0] if code else repo, commit)
            at_commit[commit] = (r, gate_ids(binding, lambda x: None if (d := r.at_ref(x)) is None
                                             else d.decode("utf-8", "replace")))
        return at_commit[commit]

    # --follow: a file renamed with `git mv` (as the rounds flag advises) keeps the commit that first added it
    # (0.18.39: the rename was read as its add)
    def added(path):
        if local:
            return mtime(path).date().isoformat()
        return git(repo, "log", "-1", "--follow", "--diff-filter=A", "--format=%cs", ref, "--", path).strip()

    def changed_at(w):
        def at(m, n):
            if local:  # no time a rewrite cannot move: the order is not judged, and the register says so
                return lambda p: unjudged.append(f"{w}/{n}: {p}") is None
            first = git(repo, "log", "-1", "--follow", "--diff-filter=A", "--format=%H", ref, "--",
                        f"{base}/{w}/{m}").strip()
            if not first:
                return None
            own = record_at(f"{base}/{w}/{n}")[0].ref
            if code:
                t = git(repo, "log", "-1", "--format=%cI", first).strip()
                return lambda p: bool(git(code[0], "rev-list", "--no-merges", "--full-history", f"--since={t}", own,
                                          "--", p).split())
            parents = git(repo, "rev-list", "--parents", "-n", "1", first).split()[1:]

            def changed(p):
                # a non-merge commit that changed p and descends from the findings commit: one on a side
                # branch made before the review is reachable from the record without being after it (F2-C)
                return any(subprocess.run(["git", "-C", str(repo), "merge-base", "--is-ancestor", first, c],
                                          capture_output=True, check=False).returncode == 0
                           for c in git(repo, "rev-list", "--no-merges", "--full-history", own,
                                        *(f"^{x}" for x in parents), "--", p).split())
            return changed
        return at

    return record_at, added, changed_at


def edits_after(repo, ref, path, later, since: str) -> list:
    """BK67 (R3): [the short id of each non-merge commit that edited path, made on or after the day since, that is the
    commit that added later or descends from it]. An edit is --diff-filter=M: an add or a delete (a `git mv` into
    history/) is none. Read from git only: a record on disk (runs "local") has no such history."""
    first = git(repo, "log", "-1", "--follow", "--diff-filter=A", "--format=%H", ref, "--", later).strip()
    if not first:
        return []
    out = []
    for line in git(repo, "log", "--no-merges", "--diff-filter=M", "--format=%H %cs", ref, "--", path).splitlines():
        c, day = line.split()
        if day >= since and subprocess.run(["git", "-C", str(repo), "merge-base", "--is-ancestor", first, c],
                                           capture_output=True, check=False).returncode == 0:
            out.append(c[:7])
    return out


class DiskReader(Reader):
    """The record on disk (runs "local": record folders are never in git). A file's handle (disk_record_tree) is
    its path in the checkout; a path is read from disk too. The code is never read here: record_at reads it."""

    def blob(self, blob) -> bytes:
        return (Path(self.repo) / blob).read_bytes()

    def at_ref(self, path) -> bytes | None:
        return pg.rec_bytes(self.repo, None, path)


def disk_record_tree(rec, reviews) -> tuple[dict, dict]:
    """record_tree, read from disk (runs "local"): each file's handle is its path in rec, for DiskReader."""
    tree, below = {}, {}
    root = Path(rec) / reviews
    for d in sorted(root.iterdir()) if root.is_dir() else []:
        if not d.is_dir() or d.is_symlink():
            continue
        files = tree.setdefault(d.name, {})
        for rel, mode in pg.disk_tree(d).items():
            if mode == "120000":
                continue
            parts = rel.split("/")
            if len(parts) == 1:
                files[rel] = f"{reviews}/{d.name}/{rel}"
            else:
                below.setdefault(d.name, {}).setdefault("/".join(parts[:-1]), {})[parts[-1]] = f"{reviews}/{d.name}/{rel}"
    return tree, below


def scope(binding: dict, repo: Path, project, ref: str, jobs: dict, rx, contracts: dict):
    """Where and how a work order's record folders are read: the one setup for build and for close's receipt. The
    record in rec (locator.runs_location) at rec_ref, on disk in local mode; the code always in repo at ref."""
    try:
        rec, reviews, mode = locator.runs_location(project, binding, repo)
    except locator.BadRuns as e:
        raise BadInput(str(e))
    reviews = posixpath.normpath(reviews or "axis/runs/")
    rec_ref = ref if mode in ("tree", "local") else "HEAD"
    if mode == "records" and subprocess.run(["git", "-C", str(rec), "rev-parse", "--verify", "--quiet", "HEAD^{commit}"],
                                            capture_output=True).returncode:
        raise BadInput(f"the records worktree {rec} has no commit: the record folders are read from git")
    code = (repo, ref) if mode == "records" else None
    local = mode == "local"
    tree, below = disk_record_tree(rec, reviews) if local else record_tree(rec, rec_ref, reviews)
    unjudged = []
    record_at, added, changed_at = history(rec, rec_ref, binding, reviews, code, local, unjudged)

    def in_records(path):
        """exists(path) in the records worktree at the commit that last changed path (records mode): a gate path
        that names a driver in the record folder, as runs/<run>/drivers/<file>."""
        return Reader(rec, git(rec, "log", "-1", "--format=%H", rec_ref, "--", path).strip() or rec_ref).exists

    closer_id = next((n for n, j in jobs.items() if j.get("close") is True), None)
    return SimpleNamespace(
        rec=rec, reviews=reviews, mode=mode, local=local, rec_ref=rec_ref, code=code, tree=tree, below=below,
        record_at=record_at, added=added, changed_at=changed_at, unjudged=unjudged, in_records=in_records, jobs=jobs,
        rx=rx,
        form=binding.get("reviewName") or "{date}-{id}-step{n}-review", test_dirs=test_roots(binding, contracts),
        folder_ids={f: {m.group().casefold() for m in re.finditer(rx.pattern, f, re.I)} for f in tree},
        read=(DiskReader if local else Reader)(rec, rec_ref), closer_id=closer_id, closer=jobs.get(closer_id, {}),
        prover_id=next((n for n, j in jobs.items() if j.get("close") is False), None))


def tally(got) -> dict:
    """{gate label: [killed, survived]} for one mutations file's rows: what the kill rate counts of it."""
    out = {}
    for r in got:
        out.setdefault(gate_label(r["gate"]), [0, 0])[r["verdict"] == "survived"] += 1
    return out


def judge(ctx, wo, skip=(), skipped: bool = False) -> dict:
    """Rules (b) and (c) for one work order's record folders: {folders, steps, refactor, found: {rule: flag},
    marks: the jobs its folders mark, rows: [(file, tally)] of every mutations file read}. skip: folders not read
    (those a close receipt already judged)."""
    jobs, tree, below, reviews = ctx.jobs, ctx.tree, ctx.below, ctx.reviews
    closer_id, prover_id, closer = ctx.closer_id, ctx.prover_id, ctx.closer
    folders = sorted(f for f, ids in ctx.folder_ids.items() if wo.casefold() in ids and f not in skip)
    step = step_name(ctx.form, wo)
    steps = {f for f in folders if step.fullmatch(f)}
    refactor = prover_id is not None and any(
        marked(tree[f], jobs[prover_id]) and not marked(tree[f], closer) for f in folders)
    found = defaultdict(lambda: {"folders": [], "what": [], "kind": None, "owner": None})
    marks, out_rows = set(), []
    for f in folders:
        own = {n for n, j in jobs.items() if marked(tree[f], j)}
        if closer_id and not refactor and (f in steps or any(
                fnmatch.fnmatchcase(n, g) for n in tree[f] for g in closer.get("marksOutsideRefactor", []))):
            own.add(closer_id)
        if refactor and f in steps and closer_id not in own:
            own.add(prover_id)
        held = [(f, tree[f], name) for name in sorted(own)]
        held += [(f"{f}/{sub}", files, name) for sub, files in sorted(below.get(f, {}).items())
                 for name, j in sorted(jobs.items()) if j.get("nested") and marked(files, j)]
        for where, files, name in held:
            job = jobs[name]
            marks.add(name)
            rows = {}
            for rid, kind, what in check_folder(files, job, ctx.read, rows=rows, roots=ctx.test_dirs,
                                                skipped=skipped,
                                                record_at=lambda n, w=where: ctx.record_at(f"{reviews}/{w}/{n}"),
                                                changed=ctx.changed_at(where),
                                                added=lambda n, w=where: ctx.added(f"{reviews}/{w}/{n}"),
                                                also=(lambda n, w=where: ctx.in_records(f"{reviews}/{w}/{n}"))
                                                if ctx.code else None):
                hit = found[f"{name}.{rid}"]
                hit.update(kind="proof" if name == prover_id else kind, owner=job["owner"])
                if where not in hit["folders"]:
                    hit["folders"].append(where)
                hit["what"].append(f"{where}: {what}")
            out_rows += [(f"{where}/{n}", tally(got)) for n, got in sorted(rows.items())]
        for name, job in sorted(jobs.items()):
            if not job.get("rounds"):
                continue
            places = [(f, tree[f])] + ([(f"{f}/{sub}", files) for sub, files in sorted(below.get(f, {}).items())]
                                       if job.get("nested") else [])
            for where, files in places:
                for n, exp, mut in misnamed(files, job, claimed(jobs, name)):
                    if ctx.added(f"{reviews}/{where}/{n}") < job["rounds"]["from"]:
                        continue
                    hit = found[f"{name}.rounds"]
                    hit.update(kind="rounds", owner=job["owner"])
                    if where not in hit["folders"]:
                        hit["folders"].append(where)
                    hit["what"].append(f"{where}: {n} is not a declared findings name; write it as {exp} and its "
                                       f"rows as {mut} (record-contracts.json, rounds)")
                if ctx.local:  # BK67 (R3): no git history on disk, so no edit is judged there
                    continue
                rnd = {n: k for n in files if (k := declared(n, job) if n.endswith(".md") else
                                               mutations_round(job, n)) is not None}
                for n in sorted(rnd):
                    for k in sorted({k for k in rnd.values() if k > rnd[n]}, reverse=True):
                        later = round_name(job, k, "findings")
                        if later not in rnd:
                            continue
                        hits = edits_after(ctx.rec, ctx.rec_ref, f"{reviews}/{where}/{n}",
                                           f"{reviews}/{where}/{later}", job["rounds"]["writeOnceFrom"])
                        if not hits:
                            continue
                        hit = found[f"{name}.mutations"]
                        hit.update(kind="mutations", owner=job["owner"])
                        if where not in hit["folders"]:
                            hit["folders"].append(where)
                        hit["what"].append(
                            f"{where}: {n} is an earlier round's file, and commit {', '.join(hits)} edited it after "
                            f"{later} was added: no round edits an earlier round's file; settle its survivor with a "
                            f"row in {round_name(job, k, 'mutations')} that carries \"settles\": "
                            f"\"{round_name(job, rnd[n], 'mutations')}#<row id>\" (record-contracts.json, "
                            "rounds.writeOnceFrom)")
                        break
    return {"folders": folders, "steps": steps, "refactor": refactor, "found": found, "marks": marks,
            "rows": out_rows}


def close_need(ctx, wo, folders) -> tuple[set, datetime | None]:
    """(the files `predict-gate.sh close` hashes in this work order's record, the latest measured file's commit time
    when the code-order rules judge the record, else None)."""
    closable = step_name(ctx.form, wo, "1", 0)
    need = set()
    for f in folders:
        if not closable.fullmatch(f):
            continue
        for n in (n for n in ctx.tree[f] if pg.PREDICTION_RE.match(n)):
            rnd = pg.PREDICTION_RE.match(n).group(1)
            try:
                named = pg.named_baseline(Path(n), ctx.read.text(ctx.tree[f][n]))
            except pg.BadInput:
                named = None
            need |= {f"{ctx.reviews}/{f}/{x}" for x in
                     (n, f"moves.measured{rnd}.json", named or pg.baseline_name(rnd, lambda x: x in ctx.tree[f]))}
    rs = [r for f in folders if closable.fullmatch(f) for r in pg.rounds(ctx.rec, f"{ctx.reviews}/{f}", ctx.rec_ref)]
    judged = any(r[0] and r[0].date().isoformat() >= pg.ORDER_FROM for r in rs)
    return need, (max((r[1] for r in rs if r[1]), default=None) if judged else None)


# ---------- the close receipt ----------

DEFAULT_FINDING = r"\bP1\b"  # health-signal's default `reviewFinding`
CITED = re.compile(r"[\w./-]+")  # a path-like token: a file is cited by its path or bare name


def cite(text: str, finding) -> list:
    """[[each path-like token, sorted]] per paragraph of text that matches finding: what health-signal's review
    findings count, kept without the text. A token holds a "." or a "/". shortcut: a cited path with a character
    outside [A-Za-z0-9_./-] (a space) is cut at it, and a file named with neither "." nor "/" is not kept; upgrade
    when a code root holds such a file."""
    return [sorted({t for x in CITED.findall(para) if "." in (t := x.rstrip(".")) or "/" in t})
            for para in re.split(r"\n\s*\n", text) if finding.search(para)]


def cite_folder(folder: Path, finding) -> list:
    """cite over every .md under a review folder on disk, as health-signal reads it (a saved brief is skipped)."""
    out = []
    for md in sorted(folder.rglob("*.md")):
        if locator.BRIEF.fullmatch(md.name):
            continue
        try:
            out += cite(md.read_text(encoding="utf-8", errors="replace"), finding)
        except OSError:
            continue
    return out


def receipt_problem(ev: dict) -> str | None:
    """Why the receipt a work-order-closed event carries is not one `predict-gate.sh close` wrote, or None: close
    writes it only on its own event (its purpose), with every key of RECEIPT_KEYS, each of its type."""
    if ev.get("purpose") != CLOSE_PURPOSE:
        return (f"the latest {CLOSED_KIND} event carries a receipt, and its purpose is not close's "
                f"(\"{CLOSE_PURPOSE}\"): only `predict-gate.sh close` writes a receipt")
    return shape_problem(ev)


def _strs(x, n=None) -> bool:
    """x is a list of strings (of n of them, when n is given)."""
    return isinstance(x, list) and all(isinstance(s, str) for s in x) and (n is None or len(x) == n)


def _tokens_ok(digest) -> bool:
    """A driver's tokens as driver-signal's receipt_part keeps them: zlib-compressed UTF-8, in base64."""
    try:
        zlib.decompress(base64.b64decode(digest, validate=True)).decode("utf-8")
    except (ValueError, zlib.error):  # binascii.Error and UnicodeDecodeError are ValueErrors
        return False
    return True


# BK51: a receipt's inner parts, each as its reader reads it, so a malformed part is refused here (receipt_of then
# reads no receipt, and each reader reads its folders as for a close with none), never a reader's traceback.
# findings: health-signal; ground: bakehouse_ground run_folders and serious_findings; drivers: driver-signal;
# kill: records-check build and close's carry, {mutations file: {gate label: [killed, survived]}}
RECEIPT_PARTS = {
    "kill": lambda v: isinstance(v, dict) and all(
        isinstance(g, str) and isinstance(n, list) and len(n) == 2 and all(type(c) is int for c in n)
        for g, n in v.items()),
    "findings": lambda v: isinstance(v, list) and all(_strs(t) for t in v),
    "ground": lambda v: isinstance(v, dict) and isinstance(v.get("files"), list)
    and all(_strs(x, 2) for x in v["files"]) and isinstance(v.get("serious"), list)
    and all(_strs(x, 4) for x in v["serious"]),
    "drivers": lambda v: isinstance(v, dict) and isinstance(v.get("files"), list) and all(
        isinstance(f, dict) and isinstance(f.get("path"), str) and isinstance(f.get("name"), str)
        and isinstance(f.get("lines"), int) and isinstance(f.get("refused"), int) and isinstance(f.get("tokens"), str)
        and _tokens_ok(f["tokens"]) for f in v["files"])
    and isinstance(v.get("skipped"), dict) and all(_strs(p) for p in v["skipped"].values()),
}


def _flag_ok(f) -> bool:
    """A receipt flag as records-check build and close's carry read it: every key the receipt writes, a rule, folders
    and what lines or None, a kind NEXT names (build reads NEXT[kind]) and an owner or None (BK51 fix round 2)."""
    return (isinstance(f, dict) and {"rule", "folders", "what", "kind", "owner"} <= f.keys()
            and isinstance(f["rule"], str) and all(f[k] is None or _strs(f[k]) for k in ("folders", "what"))
            and isinstance(f["kind"], str) and f["kind"] in NEXT and (f["owner"] is None or isinstance(f["owner"], str)))


def shape_problem(ev: dict) -> str | None:
    """Why an event's receipt lacks a key of RECEIPT_KEYS or has one of another type, or one of RECEIPT_PARTS whose
    inner shape is not the one its reader reads (BK51), or None."""
    r = ev.get("receipt")
    if not isinstance(r, dict):
        return f"the latest {ev.get('kind')} event's receipt is not a JSON object"
    bad = [k for k, t in RECEIPT_KEYS.items() if k not in r or not isinstance(r[k], t)
           or t is list and not all(_flag_ok(x) if k == "flags" else isinstance(x, str) for x in r[k])
           or k in RECEIPT_PARTS and not all(isinstance(f, str) and RECEIPT_PARTS[k](v) for f, v in r[k].items())]
    if bad:
        return f"the latest {ev.get('kind')} event's receipt lacks, or has the wrong type of: {', '.join(bad)}"
    return None


def backfill_problem(ev: dict, close: dict) -> str | None:
    """Why a close-receipt event is not the one --backfill-receipts writes for the close it follows, or None: its
    purpose, the close's time in `close`, a close of close's own purpose, and a receipt of close's shape."""
    if ev.get("purpose") != BACKFILL_PURPOSE:
        return f"its purpose is not \"{BACKFILL_PURPOSE}\""
    if close.get("purpose") != CLOSE_PURPOSE:
        return f"the close it follows is not close's (\"{CLOSE_PURPOSE}\")"
    if not ev.get("close") or ev.get("close") != close.get("ts"):
        return f"it names the close at {ev.get('close')}, and the latest close is at {close.get('ts')}"
    return shape_problem(ev)


def receipt_of(events) -> dict | None:
    """The receipt the latest work-order-closed event of a work order carries, or None (no close, a close made
    before receipts: judged from its folders, as before, or a receipt close did not write: receipt_problem). A close
    made before receipts has the receipt of the latest close-receipt event after it that
    backfill_problem passes; a later close-receipt event it refuses does not hide that one. A later
    close is judged by its own."""
    at = [i for i, e in enumerate(events or []) if e.get("kind") == CLOSED_KIND]
    if not at:
        return None
    close = events[at[-1]]
    if "receipt" in close:
        return None if receipt_problem(close) else close["receipt"]
    late = [e for e in events[at[-1] + 1:]
            if e.get("kind") == BACKFILL_KIND and not backfill_problem(e, close)]
    if not late:
        return None
    return late[-1]["receipt"]


def receipts(project, binding: dict) -> dict:
    """{work order: its latest close's receipt} from the project's ops ledger (receipts_in): the one way a reader of
    record folders finds the closed ones (health-signal, ground and the door, driver-signal; kept says which folders
    it reads from them). {} with no project, a binding that is not "owned": true (no ledger), or a project that needs
    setup."""
    if project is None or binding.get("owned") is not True:
        return {}
    try:
        ledger = project.read_files("ops_ledger")
    except locator.SetupNeeded:
        return {}
    return receipts_in(ledger)


def receipts_in(ledger) -> dict:
    """{work order: its latest close's receipt}, in the order of those closes in the ledger (kept lets the latest
    win)."""
    got = {wo: r for wo, evs in closes(ledger).items() if (r := receipt_of(evs)) is not None}
    at = {}
    for n, line in enumerate(pg.ledger_lines(ledger)):
        if CLOSED_KIND in line:
            with contextlib.suppress(ValueError):
                ev = json.loads(line)
                if isinstance(ev, dict) and ev.get("kind") == CLOSED_KIND:
                    at[ev.get("task")] = n
    return dict(sorted(got.items(), key=lambda kv: at.get(kv[0], -1)))


def kept(rcpts: dict, rx) -> dict:
    """{a record folder's name: the work order whose close receipt it is read from}: the one rule for reading a folder
    from close receipts instead of the disk or git (health-signal, ground and the door, driver-signal, and
    --deletable). A folder is kept when every work-order id in its name has a receipt that lists it; a folder another
    work order in its name still has open is read as before, so that work order's later files in it count. rcpts:
    receipts() (in close order, so of several receipts the latest close's is read); rx: id_search of the tracker id."""
    ids = {wo.casefold(): wo for wo in rcpts}
    out = {}
    for wo, r in rcpts.items():
        for f in r["folders"]:
            if all(f in rcpts.get(ids.get(m.group().casefold()), {}).get("folders", ())
                   for m in re.finditer(rx.pattern, f, re.I)):
                out[f] = wo
    return out


def carry(receipt: dict, earlier: dict | None) -> dict:
    """receipt, with every part a work order's earlier close receipt holds of a folder this one does not list (a local
    folder deleted after that close): a folder is judged at the close that read it, never after, so a later close
    keeps what the earlier one found, and its flags, kill rows, findings, ground and drivers reach every reader. Of a
    folder both list, this close's parts stand; measuredAt and baselines are this close's. shortcut: a receipt keeps
    its jobs for the whole record, not per folder, so all the earlier jobs are kept when any folder is carried;
    upgrade when a reader judges a closed work order by its jobs."""
    gone = [f for f in (earlier or {}).get("folders", []) if f not in receipt["folders"]]
    if not gone:
        return receipt

    def top(where):  # a flag's folder (a folder, or folder/sub) and a kill row's key (folder/path) start with it
        return where.split(": ", 1)[0].split("/", 1)[0]

    out = dict(receipt, folders=sorted(receipt["folders"] + gone),
               jobs=sorted(set(receipt["jobs"]) | set(earlier["jobs"])),
               steps=sorted(set(receipt["steps"]) | {s for s in earlier["steps"] if s in gone}),
               kill={**{k: v for k, v in earlier["kill"].items() if top(k) in gone}, **receipt["kill"]})
    for k in ("findings", "ground", "drivers"):
        out[k] = {**{f: v for f, v in earlier[k].items() if f in gone}, **receipt[k]}
    flags = {f["rule"]: dict(f, folders=list(f["folders"] or []), what=list(f["what"] or [])) for f in receipt["flags"]}
    for f in earlier["flags"]:
        folders = [x for x in f["folders"] or [] if top(x) in gone]
        if folders:  # each what line is "<its folder>: ..."
            hit = flags.setdefault(f["rule"], dict(f, folders=[], what=[]))
            hit["folders"] += folders
            hit["what"] += [w for w in f["what"] or [] if top(w) in gone]
    out["flags"] = [flags[r] for r in sorted(flags)]
    return out


def _time(s) -> datetime | None:
    try:
        return datetime.fromisoformat(s) if s else None
    except (TypeError, ValueError):
        return None


def receipt(repo: Path, project, binding: dict, wo: str, seal_events=(), skipped: bool = False) -> dict | None:
    """What every later reader needs from a work order's record, made by `predict-gate.sh close` as it closes, so the
    record is used at close and never after: its folders and step folders, the jobs they mark, the rule (b) and (c)
    flags (as records-check names them), the latest measured file's commit time (rule (a)'s code-order time), the
    kill rate's tally per mutations file, and health-signal's finding citations per folder (path-like tokens, never
    the text); with seal_events (the work order's sealed events, as close reads them), why a measured seal's
    baseline is not the one in the record (predict-gate's baseline_refusals), which an override never clears.
    skipped: the close records a skip under predictions off (BK39), as judge reads it.
    None for a refactor, which never closes. BadInput when the record cannot be read. Close adds two parts, each
    made by the reader that uses it, by its own rules: "ground" (bakehouse_ground.receipt_part: the serious findings
    and findings files ground and the door count) and "drivers" (driver-signal's receipt_part: its driver digest)."""
    contracts = load_contracts()
    jobs = merged_jobs(binding, contracts)
    tracker = binding.get("tracker") if isinstance(binding.get("tracker"), dict) else {}
    if not isinstance(tracker.get("id"), str):
        raise BadInput("the binding has no tracker.id: a work order is a tracker id")
    ctx = scope(binding, repo, project, "HEAD", jobs, id_search(tracker["id"]), contracts)
    j = judge(ctx, wo, skipped=skipped)
    if j["refactor"]:
        return None
    _, measured_at = close_need(ctx, wo, j["folders"])
    sig = binding.get("signal") if isinstance(binding.get("signal"), dict) else {}
    try:
        finding = re.compile(sig.get("reviewFinding") or DEFAULT_FINDING)
    except (re.error, TypeError) as e:
        raise BadInput(f"signal.reviewFinding does not compile: {e}")
    return {
        "folders": j["folders"], "steps": sorted(j["steps"]), "jobs": sorted(j["marks"]),
        "flags": [dict(rule=r, **{k: v[k] for k in ("folders", "what", "kind", "owner")})
                  for r, v in sorted(j["found"].items())],
        "measuredAt": measured_at.isoformat() if measured_at else None,
        "baselines": "; ".join(pg.baseline_refusals(ctx.rec, None if ctx.local else ctx.rec_ref, list(seal_events)))
                     or None,
        "kill": dict(j["rows"]),
        "findings": {f: c for f in j["folders"] if (c := cite_folder(Path(ctx.rec) / ctx.reviews / f, finding))},
    }


def build(binding: dict, ledger: Path | None, repo: Path, a, contracts: dict, project=None) -> dict:
    jobs = merged_jobs(binding, contracts)
    tracker = binding.get("tracker") if isinstance(binding.get("tracker"), dict) else {}
    if not isinstance(tracker.get("id"), str):
        raise BadInput("the binding has no tracker.id: a work order is a tracker id")
    rx = id_search(tracker["id"])
    sig = binding.get("signal") if isinstance(binding.get("signal"), dict) else {}
    # signal.codeRoots, else records.codeRoots (a command or pointer signal, or none, names no code roots)
    try:
        roots = a.code_roots or locator.code_roots(binding)
    except locator.BadCodeRoots as e:  # a signal.codeRoots of the wrong shape: one line, never a traceback
        raise BadInput(str(e))
    if not roots:
        raise BadInput("no code roots: the binding's signal.codeRoots (a rules signal), records.codeRoots "
                       "(a command or pointer signal), or --code-roots; a binding with no signal names them in "
                       "records.codeRoots")
    ref = a.ref or sig.get("ref") or "HEAD"
    git(repo, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}")
    as_of = a.as_of
    since = a.since or _date((binding.get("records") or {}).get("since") or "") \
        or as_of - timedelta(days=contracts["windowDays"])
    warnings = []
    if since > as_of:
        warnings.append(f"the window starts ({since.isoformat()}) after --as-of ({as_of.isoformat()}): it holds nothing")
    ctx = scope(binding, repo, project, ref, jobs, rx, contracts)
    owned = binding.get("owned") is True
    if owned and ledger is None:
        raise BadInput(f"{repo} has no team, so no ops ledger: pass --ledger")

    commits, last, uncredited = code_commits(repo, ref, since, as_of, roots, rx)
    rec, reviews, rec_ref, code, read = ctx.rec, ctx.reviews, ctx.rec_ref, ctx.code, ctx.read
    per_gate, read_files, read_rows, counted = {}, 0, 0, set()
    closed = closes(ledger) if owned else {}
    seal_scan = None
    prover_id, closer = ctx.prover_id, ctx.closer

    wos, flags = {}, []
    for wo in sorted(commits):
        # a close receipt: the record was judged at close (rules (b) and (c), the kill rate, measuredAt), so its
        # folders are not read again, and may be gone
        # shortcut: outside local mode records-check never reads a receipt, and the door, health-signal and
        # driver-signal trust a well-shaped receipt in every mode; upgrade: the readers trust a receipt only when
        # close_state passes its close
        rcpt = receipt_of(closed.get(wo)) if owned and ctx.local else None
        skipped = owned and skipped_close(closed.get(wo))  # BK39: closed under the release's predictions off
        if rcpt is not None:
            # a folder of the work order the receipt does not list (written after the close) is judged as before
            late = judge(ctx, wo, skip=set(rcpt["folders"]), skipped=skipped)
            folders, steps = sorted(rcpt["folders"] + late["folders"]), set(rcpt["steps"]) | late["steps"]
            refactor = False
            marks = set(rcpt["jobs"]) | late["marks"]
            found = late["found"]
            for f in rcpt["flags"]:
                hit = found[f["rule"]]
                kept = {k: f.get(k) for k in ("folders", "what", "kind", "owner")}
                hit.update(kept, folders=(kept["folders"] or []) + hit["folders"],
                           what=(kept["what"] or []) + hit["what"])
            rows = list(rcpt["kill"].items()) + late["rows"]
        else:
            j = judge(ctx, wo, skipped=skipped)
            folders, steps, refactor, found, marks, rows = (j[k] for k in ("folders", "steps", "refactor", "found",
                                                                           "marks", "rows"))
        for key, tally in rows:
            # a folder named by several work orders is read once per work order: count the file once
            first = key not in counted
            counted.add(key)
            read_files += first
            read_rows += sum(k + s for k, s in tally.values()) if first else 0
            for label in sorted(tally):
                g = per_gate.setdefault(label, {"killed": 0, "survived": 0, "records": 0, "workOrders": []})
                g["records"] += first
                if wo not in g["workOrders"]:
                    g["workOrders"].append(wo)
                if first:
                    g["killed"] += tally[label][0]
                    g["survived"] += tally[label][1]
        tree = ctx.tree
        proof = f"{prover_id}.{jobs[prover_id]['require'][0]['id']}" if refactor else None
        if refactor and proof not in found:
            proofs = [f"{reviews}/{f}/{n}" for f in sorted(steps) for n in tree[f]
                      if (fnmatch.fnmatchcase(n, "moves.measured*.json") if marked(tree[f], closer)
                          else marked([n], jobs[prover_id]))]
            if ctx.local:  # never in git: a proof's time is its file's
                t = max((os.path.getmtime(Path(rec) / p) for p in proofs), default=None)
                at = "on disk" if proofs else ""
                after = code_commits(repo, ref, since, as_of, roots, rx, after=datetime.fromtimestamp(t).astimezone()
                                     if t else None)[0].get(wo, 0)
            else:
                at = git(rec, "log", "-1", "--format=%H", rec_ref, "--", *proofs).strip() if proofs else ""
                if code:  # a record commit is no ancestor of the code: later code is later by commit time
                    after = code_commits(repo, ref, since, as_of, roots, rx, after=datetime.fromisoformat(
                        git(rec, "log", "-1", "--format=%cI", at).strip()) if at else None)[0].get(wo, 0)
                else:
                    after = code_commits(repo, f"{at}..{ref}" if at else ref, since, as_of, roots, rx)[0].get(wo, 0)
            if after:
                found[proof].update(kind="proof", owner=jobs[prover_id]["owner"], folders=sorted(steps),
                                    what=[f"{after} code commit(s) come after the latest step proof"
                                          + (f" ({at[:8]})" if at else ": no step folder holds one")])
        owes = owned and not refactor
        if owes:
            # the events close judges, from the same function: sealed is a fact in git
            if owned and seal_scan is None:  # once per run, not once per work order
                seal_scan = pg.sealed_scan(ledger)
            sealed_wo, sealed_evs, _ = pg.sealed_state(ledger, wo, seal_scan) if owned else (False, [], [])
            stale_code = pg.sealed_stale(repo, ref, sealed_evs, roots, wo, tracker["id"])[1] if sealed_wo else None
            if rcpt is not None:
                # judged at close: their checks and the sealed baselines; time and code from here. The files close
                # hashes and the step folders come from the folders still on disk, found by name, never from the
                # receipt alone, which a hand-written close chooses (BK49 fix round 1); a folder that is gone is
                # known only from the receipt. A receipt step whose name does not fit the work order's step form is
                # no step of it (F2); a correctly formed step that is gone cannot be proved here (a named limit)
                present = sorted(f for f, ids in ctx.folder_ids.items() if wo.casefold() in ids)
                need, measured_at = close_need(ctx, wo, present)[0], _time(rcpt.get("measuredAt"))
                form = step_name(ctx.form, wo)
                steps = {f for f in steps if form.fullmatch(f)} | {f for f in present if form.fullmatch(f)}
                sealed_close = (True, stale_code, rcpt.get("baselines")) if sealed_wo else (False, None)
            else:
                need, measured_at = close_need(ctx, wo, folders)
                sealed_close = ((True, stale_code, "; ".join(pg.baseline_refusals(
                    rec, None if ctx.local else rec_ref, sealed_evs)) or None) if sealed_wo else (False, None))
            state, why = close_state(closed.get(wo), read, [f"{reviews}/{f}" for f in sorted(steps)], need,
                                     last.get(wo), measured_at, sealed_close, receipt=rcpt is not None,
                                     local=ctx.local)
        elif refactor:
            state, why = ("refactor-unproven" if proof in found else "not-owed"), None
        else:
            state, why = "not-applicable", None
        if owes and state in ("not-closed", "hash-mismatch", "not-its-record", "stale"):
            if state == "not-closed":
                why = f"code commits and no {CLOSED_KIND} event in the ops ledger"
                if not folders:
                    why += "; no record folder names it"
                elif not marks & (work := {n for n, j in jobs.items() if j.get("close") is not None}):
                    why += f"; its record folder(s) ({', '.join(folders)}) mark none of: {', '.join(sorted(work))}"
            found[CLOSE_RULE] = {"folders": folders, "what": [why], "owner": closer.get("owner", "pm"),
                                 "kind": {"not-closed": "close", "not-its-record": "foreign",
                                          "stale": "stale"}.get(state, "mismatch")}
        for rule in sorted(found):
            hit = found[rule]
            flags.append({"workOrder": wo, "rule": rule, "folders": hit["folders"], "what": hit["what"],
                          "owner": hit["owner"],
                          "state": "overridden" if state == "overridden" else
                                   "superseded" if state == "closed" and not steps & {x.split("/")[0] for x in
                                                                                      hit["folders"]}
                                   and not any(OPEN_SURVIVOR in w for w in hit["what"]) else "open",
                          "next": NEXT[hit["kind"]].format(wo=wo)})
        wos[wo] = {"codeCommits": commits[wo], "folders": folders, "jobs": sorted(marks), "close": state}

    if ctx.unjudged:
        warnings.append(f"{len(ctx.unjudged)} test-added row(s) in local run folders are not judged for order (a "
                        "test changed after its findings): a file on disk has no time a rewrite cannot move ("
                        + "; ".join(ctx.unjudged) + ")")
    rules = {}
    for f in flags:
        r = rules.setdefault(f["rule"], {"workOrders": [], "codeCommits": 0})
        r["workOrders"].append(f["workOrder"])
        r["codeCommits"] += commits[f["workOrder"]]
    for r in rules.values():
        r["promoteToCode"] = len(r["workOrders"]) >= contracts["promoteAt"]
        r["for"] = "owner" if r["promoteToCode"] else None
    if owned:
        stale = stream_currency(repo)
        if stale:
            flags.append({"workOrder": STREAM, "rule": CURRENCY_RULE, "folders": [], "what": stale, "owner": "pm",
                          "state": "open", "next": CURRENCY_NEXT})
    return {
        "_about": "Generated by bakehouse runtime/records-check.py from runtime/record-contracts.json and the "
                  "binding's 'records'. Rewritten on every run; it holds no decision.",
        "computed": {
            "since": since.isoformat(), "ref": ref, "codeRoots": list(roots),
            "reviews": reviews + "/", "ledger": shown_ledger(pg.ledger_paths(ledger)[0], project) if owned else None,
            "owned": owned,
            "uncredited": len(uncredited), "workOrders": len(wos), "warnings": warnings,
            "openFlags": sum(1 for f in flags if f["state"] == "open"),
            "promoteAt": contracts["promoteAt"],
        },
        "contracts": {n: {"marks": j["marks"], "owner": j["owner"], "close": j.get("close"),
                          "require": [r["id"] for r in j["require"] if r.get("active") is not False],
                          "inactive": [r["id"] for r in j["require"] if r.get("active") is False]}
                      for n, j in jobs.items()},
        "workOrders": wos,
        "uncreditedCommits": uncredited,
        "flags": flags,
        "rules": dict(sorted(rules.items())),
        "mutations": {"records": read_files, "rows": read_rows, "gates": dict(sorted(per_gate.items()))},
    }


def shown_ledger(ledger: Path, project) -> str:
    """The ops ledger as the register names it: in the project's records worktree, by its path there (as
    computed.reviews names the run folders), never a machine path; a ledger given elsewhere, by its file name
    under a prefix that says so (locator.ledger_name, as close's refusals name it)."""
    return locator.ledger_name(ledger, project)


def render(reg: dict, as_of: str, head: str) -> str:
    c = reg["computed"]
    commits = sum(w["codeCommits"] for w in reg["workOrders"].values())
    lines = [f"Records against the process, {c['since']} to {as_of} at `{head}` (code roots: "
             f"{', '.join(c['codeRoots'])}): {c['workOrders']} work order(s) with {commits} code commit(s); "
             f"{c['uncredited']} code commit(s) name no tracker id; {c['openFlags']} open flag(s).", ""]
    lines += [f"WARNING: {w}." for w in c["warnings"]] + ([""] if c["warnings"] else [])
    if not c["owned"]:
        lines += ["The repository is not owned: it keeps no ops ledger, so rule (a) does not apply.", ""]
    inactive = [f"{n}.{i}" for n, j in reg["contracts"].items() for i in j["inactive"]]
    if inactive:
        lines += [f"Listed, not checked (format not defined yet): {', '.join(inactive)}.", ""]
    lines += ["| work order | code commits | close | open flags |", "|---|---|---|---|"]
    for wo, w in reg["workOrders"].items():
        mine = [f["rule"] for f in reg["flags"] if f["workOrder"] == wo and f["state"] == "open"]
        lines.append(f"| {wo} | {w['codeCommits']} | {w['close']} | {', '.join(mine) or '-'} |")
    if reg["uncreditedCommits"]:
        lines += ["", "Code commits that name no tracker id (they belong to no work order; a fix round's subject "
                      "starts with its work-order id):"] + [f"- {x}" for x in reg["uncreditedCommits"]]
    by_rule = defaultdict(list)
    for f in reg["flags"]:
        by_rule[f["rule"]].append(f)
    for rule, fs in sorted(by_rule.items()):
        lines += ["", f"Rule `{rule}` (owner: {fs[0]['owner']}):"]
        for f in fs:
            lines.append(f"- {f['workOrder']}{STATE_NOTE.get(f['state'], '')}: "
                         + "; ".join(f["what"]))
        lines.append("  Next: " + fs[0]["next"].replace(fs[0]["workOrder"], "<work order>"))
    m = reg.get("mutations") or {}
    lines += ["", (f"Kill rate per gate (reported, never a target): {m.get('rows', 0)} mutation row(s) in "
                   f"{m.get('records', 0)} reviewer mutations.json file(s).")]
    if m.get("gates"):
        lines += ["", "| gate | killed | survived | work orders |", "|---|---|---|---|"]
        lines += [f"| {g} | {v['killed']} | {v['survived']} | {', '.join(v['workOrders'])} |"
                  for g, v in m["gates"].items()]
    cand = [(r, v) for r, v in reg["rules"].items() if v["promoteToCode"]]
    if cand:
        lines += ["", f"Promote-to-code candidates for the owner (a rule flagged on {c['promoteAt']} or more "
                      "work orders): " + "; ".join(f"`{r}` {len(v['workOrders'])} work orders, {v['codeCommits']} "
                                                  f"code commits ({', '.join(v['workOrders'])})" for r, v in cand)]
    return "\n".join(lines)


STATE_NOTE = {"overridden": " (overridden by the owner)",
              "superseded": " (superseded: a design or planning folder; the work order closed cleanly)"}


def write_whole(path: Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def project_of(repo: Path):
    """The project of the repository (runtime/locator.py), or None when it has no team."""
    sys.path.insert(0, str(HERE))
    import locator
    try:
        return locator.find(repo, {k: v for k, v in os.environ.items() if k != "CLAUDE_PROJECT_DIR"})
    except locator.SetupNeeded as e:
        raise BadInput(str(e))


def deletable(reg: dict, binding: dict, repo: Path, ledger) -> int:
    """Print the record folders on disk that a closed work order's receipt covers, one per line; it deletes nothing.
    Every reader of a closed folder (records-check, health-signal, ground and the door, driver-signal) reads its
    receipt instead, so deleting a listed folder changes none of them. Local mode only (main refuses it in tree and
    records mode, where a folder is in git). shortcut: only the window's work orders (those with code commits in it)
    are listed; upgrade when an older closed work order's folders need listing too."""
    rcpts = receipts_in(ledger) if ledger else {}
    by_id = {k.casefold(): r for k, r in rcpts.items()}
    state = {k.casefold(): w["close"] for k, w in reg["workOrders"].items()}
    rx = id_search(binding["tracker"]["id"])
    keep = kept(rcpts, rx)
    base, shown = repo / reg["computed"]["reviews"], set()
    for wo in reg["workOrders"]:
        for f in (by_id.get(wo.casefold()) or {}).get("folders", []):
            # a folder several work orders name is listed only when every one of them is closed with it (kept), and
            # the register judges none of those closes open (a work order with no code commits in the window is not
            # in it)
            if f not in shown and f in keep and (base / f).is_dir() and all(
                    state.get(m.group().casefold(), "closed") in ("closed", "overridden")
                    for m in re.finditer(rx.pattern, f, re.I)):
                shown.add(f)
                print(f"{wo}\t{reg['computed']['reviews']}{f}")
    return 0


def backfill(reg: dict, binding: dict, repo: Path, project, ledger, write: bool) -> int:
    """Give each close made before receipts its receipt, made now by close's own function (predict-gate.py
    close_receipt) from the record folders as they are now, so they may then be deleted with nothing lost to any
    reader. Only the latest close of a work order, at or after the window's start (the register's since), that
    carries no receipt; never one rule (a) judges hash-mismatch or not-its-record today (a receipt would hide that:
    close_state clears the checks of what close hashes, and in local mode compares no sha256 again), a refactor, or
    a work order with no record folder (close writes none for either).
    The receipt goes on a close-receipt event of its own, which receipt_of reads for the close it names: never a
    second close (`bakehouse status` would count it, rule (a) would judge it by its new time), and never an edit of
    an existing event. Without write it lists what it would write; a second run finds each receipt and writes
    nothing."""
    since = date.fromisoformat(reg["computed"]["since"])
    state = {wo: w["close"] for wo, w in reg["workOrders"].items()}
    rec, reviews, _ = pg.runs_where(project, binding, repo)
    try:  # a reader that cannot be loaded skips every close below with its reason, never a traceback (BK47 F2)
        rcm, load_error = pg.records_check_module(), None
    except Exception as e:  # noqa: BLE001 - an import, syntax or OS error while loading records-check.py
        rcm, load_error = None, e
    scan = pg.sealed_scan(ledger)
    todo, has, skipped = [], 0, []
    for wo, evs in closes(ledger).items():
        at = [e for e in evs if e.get("kind") == CLOSED_KIND]
        t = _time(at[-1].get("ts")) if at else None
        if t is None or t.date() < since:
            continue
        close = at[-1]
        why = ("it has a receipt" if receipt_of(evs) is not None else
               "its close carries a receipt close did not write" if "receipt" in close else
               "its close is not close's own event" if close.get("purpose") != CLOSE_PURPOSE else
               f"rule (a) judges its close {state[wo]} today" if state.get(wo) in ("hash-mismatch", "not-its-record")
               else None)
        if why is None and rcm is None:
            why = f"no receipt could be made (records-check.py cannot be loaded: {load_error})"
        elif why is None:
            try:
                r = pg.close_receipt(rcm, repo, project, binding, wo, pg.sealed_state(ledger, wo, scan)[1],
                                     Path(rec) / reviews, skipped_close(evs))
                why = ("a refactor: close writes no receipt" if r is None else
                       "no record folder: close writes no receipt" if not r["folders"] else None)
            except (rcm.BadInput, BadInput, OSError) as e:
                why = f"no receipt could be made ({e})"
        if why == "it has a receipt":
            has += 1
        elif why:
            skipped.append((wo, why))
        else:
            todo.append((wo, close["ts"], r, len(json.dumps(r, ensure_ascii=False).encode("utf-8"))))
    for wo, ts, r, size in todo:
        print(f"{wo}\twrite\tclose {ts}\t{len(r['folders'])} folder(s)\t{size} bytes")
    for wo, why in skipped:
        print(f"{wo}\tskip\t{why}")
    sizes = sorted(x[3] for x in todo)
    print(f"Closes at or after {since.isoformat()}: {len(todo) + has + len(skipped)}; with a receipt: {has}; "
          f"to write: {len(todo)}" + (f" ({sum(sizes)} bytes; median {sizes[len(sizes) // 2]}, largest {sizes[-1]})"
                                      if sizes else "") + f"; not written: {len(skipped)}.")
    if not write:
        print("Dry run: nothing written. --write writes them.")
        return 0
    for k in ("OPS_TS", "OPS_COMMIT"):  # backfill only: a close-receipt event is stamped with its own time and commit
        os.environ.pop(k, None)
    err, written = None, len(todo)
    for n, (wo, ts, r, _) in enumerate(todo):
        err = pg.ops_event(repo, BACKFILL_KIND, wo, BACKFILL_PURPOSE, len(r["folders"]),
                           f"the receipt of the close at {ts}, made {date.today().isoformat()} from its record "
                           "folder(s) as they are now (records-check --backfill-receipts)", receipt=r, close=ts)
        if err:
            print(f"records-check: the close-receipt event of {wo} could not be written ({err}); {n} written",
                  file=sys.stderr)
            written = n
            break
    else:
        print(f"Written: {len(todo)} close-receipt event(s).")
    if written and project is not None and (
            locator.records_format(project.records) == locator.FORMAT):
        # records format 2: commit the writer file that holds them, by path, as close commits its
        # own line; a run that failed part-way commits the lines it did write before it returns 1
        out = pg.write_ledger(project)
        ol = pg.ledger_module()
        with ol.locked(out):
            why = ol.anchor(out, None, f"ops ledger: {written} close-receipt event(s) "
                                       "(records-check --backfill-receipts)", trailer=None)
        if why:
            print(f"records-check: the close-receipt lines are in {out} but not in a commit ({why})", file=sys.stderr)
        pg.sync_records(project)
    if err:
        return 1
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--binding", help="default: the project's .team/binding.json")
    ap.add_argument("--repo", default=".")
    ap.add_argument("--ref", help="default: the binding's signal.ref, else HEAD")
    ap.add_argument("--as-of", type=date.fromisoformat, default=date.today())
    ap.add_argument("--since", type=date.fromisoformat, help="default: records.since, else windowDays before --as-of")
    ap.add_argument("--code-roots", nargs="+",
                    help="default: the binding's signal.codeRoots when its signal names them, else records.codeRoots "
                         "(no signal, or a command or pointer signal)")
    ap.add_argument("--ledger", help="default: the project's ops ledger")
    ap.add_argument("--register", help="default registers/records.json in the project's records folder. A "
                                       "relative path is taken in that registers/ folder")
    ap.add_argument("--no-write", action="store_true", help="print the block; write no register")
    ap.add_argument("--deletable", action="store_true",
                    help="local mode: list the record folders of closed work orders that a close receipt covers")
    ap.add_argument("--backfill-receipts", action="store_true",
                    help="list each close at or after the window's start made before receipts, and the receipt close "
                         "would write for it; writes nothing without --write")
    ap.add_argument("--write", action="store_true", help="with --backfill-receipts: write the close-receipt events")
    a = ap.parse_args(argv)
    try:
        repo = Path(git(a.repo, "rev-parse", "--show-toplevel").strip())
        project = project_of(repo)
        if not a.binding and project is None:
            raise BadInput(f"{repo} has no team (no .team/binding.json): run it in a project's repository, or "
                           "pass --binding")
        bpath = Path(a.binding) if a.binding else project.binding
        try:
            binding = json.loads(bpath.read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            raise BadInput(f"cannot read the binding {bpath}: {e}")
        if not isinstance(binding, dict):
            raise BadInput(f"the binding {bpath} is not a JSON object")
        if a.write and not a.backfill_receipts:
            raise BadInput("--write is for --backfill-receipts")
        if a.backfill_receipts and (a.deletable or project is None):
            raise BadInput("--backfill-receipts is not --deletable, and needs a project (its ops ledger)")
        if a.write and (a.ledger or a.binding):
            raise BadInput("--write writes the project's own ops ledger, so it reads that ledger with the project's "
                           "own binding: no --ledger or --binding")
        register = None if a.no_write or a.deletable or a.backfill_receipts else Path(a.register or "records.json")
        if register is not None and not register.is_absolute():
            if project is None:
                raise BadInput(f"{repo} has no team, so no records folder: pass --register with a full path")
            register = project.records / "registers" / register
        # the ledger's files in read order (locator.ledger_files): the ledger itself, then each writer's file
        ledger = Path(a.ledger) if a.ledger else pg.read_ledger(project) if project else None
        reg = build(binding, ledger, repo, a, load_contracts(), project)
        if a.deletable and locator.runs_mode(binding) != "local":
            raise BadInput('--deletable lists local run folders ("runs": "local"); in this mode they are in git')
    except BadInput as e:
        print(f"records-check: bad input: {e}", file=sys.stderr)
        refusal_event(e, path=Path(a.repo).resolve())
        return 2
    if a.deletable:
        return deletable(reg, binding, repo, ledger)
    if a.backfill_receipts:
        return backfill(reg, binding, repo, project, ledger, a.write)
    if register is not None:
        write_whole(register, json.dumps(reg, indent=2, ensure_ascii=False) + "\n")
    print(render(reg, a.as_of.isoformat(), git(repo, "rev-parse", "--short", reg["computed"]["ref"]).strip()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
