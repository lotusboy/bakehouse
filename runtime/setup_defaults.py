"""BK95: the plan, the schedule and the boards of a new project: `bakehouse setup` puts a copy of templates/setup/ into the
first commit of a new records branch (bakehouse_setup.make_records). For records that have a commit it writes nothing,
and left() gives the one line that setup says. Standard library only, Python 3.9
or later; there is no command.

What lies in the folder before that commit decides. A plan.md, a schedule.md or a boards folder, whatever is in it, is
the project's own choice: none of the set is written. The one exception is what a setup that was stopped, or whose
commit git refused, left there: files that all are the set's, as setup writes them. Then the missing ones are added. The
boards come last, so an empty boards folder with no file of the set beside it is the project's own.
"""

from __future__ import annotations

import datetime
import os
import re
from pathlib import Path

SOURCE = Path(__file__).resolve().parent.parent / "templates" / "setup"
NAMES = ("plan.md", "schedule.md", "boards")  # at the top of the records


def dated(text, day) -> str:
    """A board's text with this day on its `changed:` line."""
    return re.sub(r"(?m)^changed: .*", f"changed: {day}", text)


def as_written(path, text) -> bool:
    """Whether path is a file that holds what setup writes there, on whatever day."""
    try:
        return path.is_file() and not path.is_symlink() and dated(path.read_text("utf-8"), "-") == dated(text, "-")
    except (OSError, ValueError):
        return False


def left(records) -> str:
    """The line for records that setup gives none of the set: what they hold of it, or where to copy it from."""
    here = [n for n in NAMES if os.path.lexists(records / n)]
    if here:
        return (f"{', '.join(here)} already in {records}: setup leaves what is there as it is, and writes no plan, schedule "
                "or board")
    return (f"no plan, schedule or boards in {records}: setup gives them to a new project alone. \"What setup writes\" in "
            "bakehouse's docs/PROJECT-TEAM.md says how to copy them")


def write(records) -> tuple:
    """(the set's files, now in the records folder and to be committed; the line that says so), or ([], the line that
    says why none is written)."""
    texts = {f.relative_to(SOURCE).as_posix(): f.read_text("utf-8")
             for name in NAMES for f in sorted(SOURCE.glob(name + ("" if name.endswith(".md") else "/*.md")))}
    here = [n for n in NAMES if os.path.lexists(records / n)]
    lying = [records / n for n in here if n != "boards"]
    if "boards" in here:
        boards = records / "boards"
        lying += boards.iterdir() if boards.is_dir() and not boards.is_symlink() else [boards]
    names = {p: p.relative_to(records).as_posix() for p in lying}
    if here and not (lying and all(n in texts and as_written(p, texts[n]) for p, n in names.items())):
        return [], left(records)
    for name, text in texts.items():
        if not (records / name).exists():
            (records / name).parent.mkdir(exist_ok=True)
            (records / name).write_text(dated(text, datetime.date.today()), encoding="utf-8")
    return list(texts), (f"wrote a plan, a schedule and boards in {records}: from the next prompt, bakehouse shows the step "
                         "in hand, the queue and what waits for you. Read boards/README.md there first: what each file is, "
                         "how to change it and how to pause it")
