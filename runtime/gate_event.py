"""One gate-refused event per refusal, written through ops-event.sh. docs/PROJECT-TEAM.md, "Gate refusals",
lists every gate id and the event's fields.

Best effort by design: the tool has already refused, so a failed write never changes its exit code or
what it prints. It returns the reason instead, and never raises. (An override is different: it must be
recorded, and its writer refuses when it cannot be. That stays in predict-gate.py.)

Where the event goes: the project of the repository at `path` (runtime/locator.py, through ops-event.sh);
else the project of the working directory's repository.

A command (decision.sh, spend.sh, predict-gate.sh, records-check) passes wait=None: its write waits up to
COMMAND_WAIT_S (a ledger lock that never frees must not hang a command or a git commit), and when it still fails the command prints one stderr line (lost()). A project that keeps no ops ledger is told apart
by the type of the reason refused() returns (NoLedger), never by reading ops-event.sh's text; lost() prints
nothing for it. The agent-roles hook keeps its cut: it passes what is left of its own budget.
"""

import json
import os
import signal
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
NOTE_CHARS = 300
COMMAND_WAIT_S = 30  # a command's cap: far above a loaded write (3 s at most, BK24), below a hung lock (review F5)
WAIT_S = 3  # a hook's cap, well inside the agent-roles hook's own 30 s budget (RUN_BUDGET_S); a slow write is
# cut, never waited on


def target(path=None) -> dict:
    """The env that points ops-event.sh at the ledger: OPS_REPO; {} for the cwd."""
    if not path:
        return {}
    p = Path(path).expanduser()
    return {"OPS_REPO": str(p if p.is_dir() else p.parent)}


def refused(
    gate,
    purpose,
    note,
    task=None,
    count=None,
    path=None,
    outcome="refused",
    wait=WAIT_S,
    note_chars=NOTE_CHARS,
):
    """Write one gate-refused event. None when written, else why not: a NoLedger when the project keeps no
    ops ledger. wait: the seconds the write may take (at most WAIT_S); a caller with its own deadline (the
    agent-roles hook) passes what is left of it; None: a command, which waits up to COMMAND_WAIT_S.
    note_chars: the note is cut to this many characters; None keeps it whole (close's refusal, which lists
    every refusal with its id)."""
    wait = COMMAND_WAIT_S if wait is None else min(wait, WAIT_S)
    if wait <= 0:
        return "no time was left before the caller's deadline; not written"
    try:
        # OPS_TS and OPS_COMMIT would back-date the event or pin it to another commit: a refusal is dated now
        env = {
            k: v for k, v in os.environ.items() if k not in ("OPS_REPO", "OPS_TS", "OPS_COMMIT")
        }
        env.update(target(path))
        argv = [
            str(HERE / "ops-event.sh"),
            "gate-refused",
            task or "-",
            purpose,
            "-",
            "-",
            "-" if count is None else str(count),
            "-",
            "-",
            outcome,
            (note or "")[:note_chars],
            gate,
        ]
        # its own process group, so a write cut at WAIT_S is killed whole: a child left alive would hold
        # the pipes open, and reading them would wait for it
        p = subprocess.Popen(
            argv,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env=env,
            start_new_session=True,
        )
        try:
            _, err = p.communicate(timeout=wait)
        except subprocess.TimeoutExpired:
            os.killpg(p.pid, signal.SIGKILL)
            p.communicate()
            return f"ops-event.sh did not finish in {wait:g} s; cut"
    except Exception as e:  # noqa: BLE001 - never break the tool that refused
        return f"cannot run ops-event.sh: {e!r}"
    if p.returncode == 0:
        return None
    why = err.strip() or f"ops-event.sh exit {p.returncode}"
    return NoLedger(why) if no_ledger(path) else why


class NoLedger(str):
    """The reason refused() returns when the project keeps no ops ledger: ops-event.sh's own text, typed so a
    caller can tell "nothing to write to" from "the write failed" without reading the text."""


def no_ledger(path=None) -> bool:
    """True when the event's project keeps no ops ledger, as ops-event.sh judges it: no git repository, no team, or
    a binding that does not say "owned": true. A team whose records cannot be found is a failed write: False."""
    try:
        if str(HERE) not in sys.path:
            sys.path.insert(0, str(HERE))
        import locator

        top = locator.toplevel(target(path).get("OPS_REPO") or os.getcwd())
        if top is None:
            return True
        project = locator.find(top, env={k: v for k, v in os.environ.items() if k != "CLAUDE_PROJECT_DIR"})
    except Exception:  # noqa: BLE001 - SetupNeeded or worse: a ledger that should be there and is not written
        return False
    if project is None:
        return True
    try:
        return json.loads(project.binding.read_text()).get("owned") is not True
    except (OSError, ValueError):
        return True  # ops-event.sh reads an unreadable binding as one that does not say "owned": true


def lost(tool, gate, err):
    """A command's one stderr line when its refusal's event was not written: the gate and the reason, on one line.
    Nothing when it was written, or when the project keeps no ops ledger (NoLedger)."""
    if err and not isinstance(err, NoLedger):
        print(f"{tool}: gate event {gate} not written: {' '.join(str(err).split())}", file=sys.stderr)
