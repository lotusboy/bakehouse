"""BK72 (smells step 4): the one parser of a look report's findings table. Standard library only. It reads a
report's text and writes nothing.

A look report written to a brief with a `Reach:` line ends with one table under the heading HEADING, with the
columns COLUMNS and the disposition cells empty. `spend.sh record --look-report` (spend.check_look) counts its rows
against --look-findings; smells step 5 reads the disposition cells."""

import re

import bakehouse_ground as ground  # its FENCE and HEADING: a fence and a heading, read as the findings reader reads

HEADING = "Findings table"
COLUMNS = ["id", "finding", "origin", "where", "disposition"]


def cells(line) -> list:
    """The cells of one table line; `\\|` inside a cell is not a divider."""
    return [c.strip() for c in re.split(r"(?<!\\)\|", line.strip().strip("|"))]


def findings(text):
    """The rows of the report's last findings table, each {column: cell}, a missing cell as ""; None when the
    report has no HEADING heading followed by a table with COLUMNS. A line inside a fence is not read."""
    rows, fence, state = None, None, None  # state: "head" after the heading, "rule" after the columns, then "rows"
    for line in text.splitlines():
        mark, head = ground.FENCE.match(line), ground.HEADING.match(line)
        if fence:
            if mark and mark.group(1).startswith(fence) and not mark.group(2).strip():
                fence = None
        elif mark:
            fence, state = mark.group(1), None
        elif head:
            state = "head" if head.group(2).strip().rstrip("#").strip() == HEADING else None
        elif state == "head" and line.strip():
            state = "rule" if line.lstrip().startswith("|") and cells(line) == COLUMNS else None
        elif state == "rule":
            state = "rows" if re.fullmatch(r"[|:\- ]+", line.strip()) and "-" in line else None
            rows = [] if state else rows
        elif state == "rows":
            if line.lstrip().startswith("|"):
                rows.append(dict(zip(COLUMNS, cells(line)[:len(COLUMNS)] + [""] * len(COLUMNS))))
            else:
                state = None
    return rows
