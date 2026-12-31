"""The readings file of the team's weekly bar (BK88: moved out of bakehouse_team.py as it stood): its form and its
one reader, and the one answer to "when does a day start" (day_of), below both bakehouse_team.py and
bakehouse_usage.py. It writes nothing. Standard library only, Python 3.9 or later.

The readings are team-readings.json in the machine folder: {"last_reset", "resets", "readings": [{"at", "all",
"fable"}]}, each time as YYYY-MM-DDTHH:MM in UTC.

Constraints:
  1. A time is held in the one form (TIME), so that times compare as text: when() refuses any other.
  2. This module imports neither of the two commands that read it: bakehouse_team.py imports bakehouse_usage.py, so
     the reader stands below both.
  3. A day is in UTC, as (start, end) texts in the form TIME, the start in it and the end not. A call or a spend row is
     of the day when start <= its time's first 16 characters < end.
"""

from __future__ import annotations

import json
import os
from datetime import date, datetime, time, timedelta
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
    try:
        os.lstat(path)  # not lexists: that calls a file in a folder that cannot be opened missing
    except FileNotFoundError:
        if not any(os.path.islink(p) and not os.path.exists(p) for p in path.parents):  # a link that leads nowhere
            return None, None
    except OSError:
        pass  # the read below names it
    try:
        kept = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError) as e:
        return None, f"{path} cannot be read ({e.__class__.__name__})"
    why = fault(kept)
    if why:
        return None, f"{path} {why}"
    return {**kept, "readings": sorted(kept["readings"], key=lambda r: r["at"])}, None


def day_of(resets, now, day=None) -> tuple:
    """A day as (start, end): the 24 hours from the clock time of `resets` (the kept "resets": its date does not count),
    or from midnight with no reset kept (None). `day` (YYYY-MM-DD) is the date it starts on; with none, it is the day
    that `now` (in UTC) is in. It reads no file and no clock."""
    at = when(resets).time() if resets else time()
    if day:
        start = datetime.combine(date.fromisoformat(day), at)
    else:
        now = now.replace(tzinfo=None)
        start = datetime.combine(now.date(), at)
        if start > now:
            start -= timedelta(days=1)
    end = start + min(timedelta(days=1), datetime.max - start)  # --day takes 9999-12-31, which has no next day
    return start.isoformat()[:16], end.isoformat()[:16]  # isoformat: a year below 1000 keeps its 4 digits


def span(day) -> str:
    """The two ends of a day, as a print names them."""
    return " to ".join(day).replace("T", " ") + " UTC"
