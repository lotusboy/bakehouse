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
"""

from __future__ import annotations

import json
import os
import re
import signal
import subprocess

NAME = re.compile(r"[a-z0-9-]{1,32}")  # a board's form (bakehouse_board.NAME)
TIMEOUT = 30  # seconds one count may take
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
    """End a count with every program it started (constraint 3)."""
    try:
        os.killpg(p.pid, signal.SIGKILL)
    except OSError:  # nothing of the group is left
        pass
    try:
        p.communicate(timeout=1)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        # shortcut: a program that takes a session of its own is not ended, only no longer waited for; end it by its
        # process tree when a real count is seen to start one
        p.stdout.close()
        p.stderr.close()
        p.wait()


def run(argv, root, limit) -> tuple:
    """(the lines the command prints, None), or (None, why there are none) after at most `limit` seconds."""
    try:
        p = subprocess.Popen(argv, cwd=root, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             text=True, start_new_session=True)
    except (OSError, ValueError) as e:
        return None, f"it could not be started ({e.__class__.__name__})"
    try:
        out, err = p.communicate(timeout=limit)
    except subprocess.TimeoutExpired:
        return None, "it ran out of time"
    except (OSError, ValueError) as e:  # ValueError: output that is not text
        return None, f"what it printed does not read ({e.__class__.__name__})"
    finally:
        if p.returncode is None:  # out of time, or stopped from outside
            end(p)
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
            if why:
                got[name] = None, why
            else:
                limit = TIMEOUT if left is None else min(TIMEOUT, left())
                got[name] = run(argv, project.root, limit) if limit > 0 else (None, "no time was left for it")
        return got[name]
    return count
