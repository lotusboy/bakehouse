"""BK72 (smells step 4): the one parser of a look report's findings table. Standard library only. It reads a
report's text and writes nothing.

A look report written to a brief with a `Reach:` line ends with one table under the heading HEADING, with the
columns COLUMNS and the disposition cells empty. `spend.sh record --look-report` (spend.check_look) counts its rows
against --look-findings; smells step 5 reads the disposition cells.

Fix round 1 (F1, d20261224-79b3ff): a table that is nearly in form is read too, because a table that does not read
is only said, never refused, and its count is then not checked. Read as the heading (TITLE): HEADING's words in any
case, after an optional number ("11.", "11", "11)", "5.2") and before an optional colon; nothing else in the
heading. Read as the columns: a line that starts with `|` and holds COLUMNS in any case, exactly these five in this
order. Lines that are not the columns
may stand between the heading and the columns, up to the next heading. Not read: a sixth or a missing column,
another order, a table inside a fence, the words inside a longer heading. A row with every cell empty is not
counted (F6), nor is a rule row among the rows (G2: cells of dashes and colons only); neither ends the table. Any
other row is counted. A fence that opens after the heading ends
the search under it, and an unclosed fence hides the rest of the report (bakehouse_ground's fence rule, unchanged).

Fix round 2 (G1, d20261224-a70fa0): under one TITLE heading the last table in form counts, as across headings: the
report ends with the look's own table, and a table quoted before it (an earlier look's) is passed over. A table
that is not in form (no rule row, other columns) is passed over too, wherever it stands. Only a `#` heading ends the
search: under a bold or a setext title the parser cannot tell an earlier look's table from this look's."""

import re

import bakehouse_ground as ground  # its FENCE and HEADING: a fence and a heading, read as the findings reader reads

HEADING = "Findings table"
COLUMNS = ["id", "finding", "origin", "where", "disposition"]
TITLE = re.compile(r"(?:\d+(?:\.\d+)*[.)]?\s+)?" + r"\s+".join(HEADING.split()) + r"\s*:?", re.IGNORECASE)


def cells(line) -> list:
    """The cells of one table line; `\\|` inside a cell is not a divider."""
    return [c.strip() for c in re.split(r"(?<!\\)\|", line.strip().strip("|"))]


def rule(line) -> bool:
    """A table's rule row: dashes, colons, dividers and spaces only, with a dash."""
    return bool(re.fullmatch(r"[|:\- ]+", line.strip())) and "-" in line


def findings(text):
    """The rows of the report's last findings table, each {column: cell}, a missing cell as ""; None when the
    report has no TITLE heading followed, before the next heading, by a table with COLUMNS. Under one heading too,
    the last table in form counts (G1). A line inside a fence is not read."""
    rows, fence, state = None, None, None  # state: "head" after the heading, "rule" after the columns, then "rows"
    for line in text.splitlines():
        mark, head = ground.FENCE.match(line), ground.HEADING.match(line)
        if fence:
            if mark and mark.group(1).startswith(fence) and not mark.group(2).strip():
                fence = None
        elif mark:
            fence, state = mark.group(1), None
        elif head:
            state = "head" if TITLE.fullmatch(head.group(2).strip().rstrip("#").strip()) else None
        elif state == "head":  # any other line under the heading is passed over, until the columns
            state = "rule" if line.lstrip().startswith("|") and [c.lower() for c in cells(line)] == COLUMNS else "head"
        elif state == "rule":
            state = "rows" if rule(line) else "head"
            rows = [] if state == "rows" else rows
        elif state == "rows":
            if line.lstrip().startswith("|"):
                # fix round 1 (F6): a row with every cell empty is not a finding; fix round 2 (G2): nor is a rule row
                if any(cells(line)) and not rule(line):
                    rows.append(dict(zip(COLUMNS, cells(line)[:len(COLUMNS)] + [""] * len(COLUMNS))))
            else:
                state = "head"  # fix round 2 (G1): a later table under the same heading replaces this one
    return rows
