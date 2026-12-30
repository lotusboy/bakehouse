"""The readings file of the team's weekly bar (BK88: moved out of bakehouse_team.py as it stood): its form and its
one reader, below both bakehouse_team.py and bakehouse_usage.py. It writes nothing. Standard library only, Python 3.9
or later.

The readings are team-readings.json in the machine folder: {"last_reset", "resets", "readings": [{"at", "all",
"fable"}]}, each time as YYYY-MM-DDTHH:MM in UTC.

Constraints:
  1. A time is held in the one form (TIME), so that times compare as text: when() refuses any other.
  2. This module imports neither of the two commands that read it: bakehouse_team.py imports bakehouse_usage.py, so
     the reader stands below both.
"""

from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path

import locator

TIME = "%Y-%m-%dT%H:%M"  # a time in the readings file, in UTC
BARS = ("all", "fable")  # the two weekly bars a reading holds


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
