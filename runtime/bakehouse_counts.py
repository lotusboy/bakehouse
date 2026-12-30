"""The counts (BK90): the one adapter to a project's own programs. The binding (`.team/binding.json`) takes an optional
`counts`, `{"<name>": {"command": [<program>, <argument>, ...]}}`: the name in a board's form, the command a list of
text as `mutation.command` is. A board (runtime/bakehouse_board.py) and a measure of the plan
(runtime/bakehouse_plan.py) name a count; neither holds a command line. Standard library only, Python 3.9 or later.

entries() is the one reading of `counts` (preflight uses it for its note), command() finds one by its name, and
counter() makes the function a view is handed: the name in, the lines or the reason out.

Constraints (each is why a line is where it is):
  1. Nothing here raises: a binding that does not read, or a program that cannot run, is one reason in words.
  2. A count runs with no shell, in the project's root, with nothing on its input.
  3. It runs in a session of its own, and at its limit the whole group is ended: subprocess.run would end the one
     program it started and then wait for the output a second program still holds open, past the beat's limit.
  4. Both outputs are read as they come, at most MOST bytes of each: past that the group is ended. communicate() keeps
     all a count prints, which takes memory and time with no bound.
  5. A count's environment holds MARK, and where it does no count starts: a count that runs `bakehouse plan` would
     start itself again, each in a session of its own.
  6. A stop of the caller does not reach that session, so the child sets an alarm before it starts the program (it
     survives exec), later than the limit. A program the count started may outlive it. The child is started by
     preexec_fn, which is safe while no caller runs a thread.
"""

from __future__ import annotations

import json
import locale
import math
import os
import re
import selectors
import signal
import subprocess
import time

NAME = re.compile(r"[a-z0-9-]{1,32}")  # a board's form (bakehouse_board.NAME)
TIMEOUT = 30  # seconds one count may take
MOST = 1000000  # bytes a count may print on either output
MARK = "BAKEHOUSE_COUNT"  # in a count's environment (constraint 5)
SAID = 100  # characters of a failed count's first error line that its reason holds


def entries(binding) -> tuple:
    """(each count of the binding that reads, its name and command; one sentence for each thing that does not)."""
    block = binding.get("counts", {}) if isinstance(binding, dict) else {}
    if not isinstance(block, dict):
        return {}, ['\'counts\' must be an object of <name> -> {"command": [argv...]}']
    good, bad = {}, []
    for name, entry in block.items():
        argv = entry.get("command") if isinstance(entry, dict) else None
        if not NAME.fullmatch(name):
            bad.append(f"'counts.{name}': the name is not 1 to 32 lower-case letters, digits or hyphens")
        elif not (isinstance(argv, list) and argv and all(isinstance(x, str) and x.strip() for x in argv)):
            bad.append(f"'counts.{name}.command' must be a list of text, the program first")
        else:
            good[name] = argv
    return good, bad


def command(project, name) -> tuple:
    """(the command of the count of this name, None), or (None, why there is none)."""
    try:
        if not os.path.isfile(project.binding):  # a FIFO's read would wait for a writer
            return None, "the binding cannot be read (not a file)"
        with open(project.binding, encoding="utf-8") as f:
            good = entries(json.load(f))[0]
    except (OSError, ValueError, RecursionError) as e:
        return None, f"the binding cannot be read ({e.__class__.__name__})"
    return (good[name], None) if name in good else (None, f"the binding holds no count `{name}` that reads")


def end(p):
    """End a count with every program it started (constraint 3). A program in a session of its own is not reached."""
    try:
        os.killpg(p.pid, signal.SIGKILL)
    except OSError:  # nothing of the group is left
        pass
    # shortcut: such a program is only no longer waited for; end it by its process tree when a real count is seen to
    # start one
    p.stdout.close()
    p.stderr.close()
    p.wait()


def read(p, limit) -> tuple:
    """((what the count wrote on its output, on its error output), None), or (None, why it was not all read)."""
    until = time.monotonic() + limit
    got = {p.stdout: bytearray(), p.stderr: bytearray()}
    with selectors.DefaultSelector() as s:
        for f in got:
            s.register(f, selectors.EVENT_READ)
        while s.get_map():
            ready = s.select(max(until - time.monotonic(), 0))
            if time.monotonic() >= until:
                return None, "it ran out of time"
            for key, _ in ready:
                chunk = os.read(key.fd, 65536)
                if not chunk:
                    s.unregister(key.fileobj)
                got[key.fileobj] += chunk
                if len(got[key.fileobj]) > MOST:
                    return None, f"it printed more than {MOST:,} bytes"
    try:
        p.wait(max(until - time.monotonic(), 0))
    except subprocess.TimeoutExpired:  # its outputs are closed and it still runs
        return None, "it ran out of time"
    return tuple(got.values()), None


def run(argv, root, limit) -> tuple:
    """(the lines the command prints, None), or (None, why there are none) after at most `limit` seconds."""
    later = math.ceil(limit) + 2  # seconds: after the limit, so end() stays the normal way (constraint 6)
    try:
        p = subprocess.Popen(argv, cwd=root, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             env={**os.environ, MARK: "1"}, start_new_session=True,
                             preexec_fn=lambda: signal.alarm(later))
    except (OSError, ValueError, subprocess.SubprocessError) as e:
        return None, f"it could not be started ({e.__class__.__name__})"
    try:
        raw, why = read(p, limit)
        if why:
            return None, why
        out, err = (x.decode(locale.getpreferredencoding(False)) for x in raw)
    except (OSError, ValueError) as e:  # ValueError: output that is not text
        return None, f"what it printed does not read ({e.__class__.__name__})"
    finally:
        if p.returncode is None:  # out of time, past MOST, or a Ctrl-C
            end(p)
        else:
            p.stdout.close()
            p.stderr.close()
    if p.returncode:
        said = (err.strip().splitlines() or [""])[0][:SAID]
        return None, f"it ended with exit {p.returncode}" + (f": {said}" if said else "")
    return out.splitlines(), None


def counter(project, left=None):
    """The function a view is handed for one print: count(name) gives (lines, None) or (None, why), and a name runs
    once however many times it is asked. `left()` gives the seconds left of what the print's counts share (None: each
    has TIMEOUT); no count has more than TIMEOUT."""
    got = {}

    def count(name):
        if name not in got:
            argv, why = command(project, name)
            if not why and os.environ.get(MARK):
                why = "a count starts no count"
            if why:
                got[name] = None, why
            else:
                limit = TIMEOUT if left is None else min(TIMEOUT, left())
                got[name] = run(argv, project.root, limit) if limit > 0 else (None, "no time was left for it")
        return got[name]
    return count
