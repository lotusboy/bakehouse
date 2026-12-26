"""The two ladders a role's model and effort are read on, and the one formula that gives them from a base (BK76).

Pure: this module reads no file and no hook field. The base (the model family and the effort of the session that
dispatches) is read by pm_base.py; the tables' entries by team_roles.py. Standard library only.

A value in a role's entry is a ladder word (a fixed name, which does not follow the base), or `pm` (the base's own
rung), or `pm-N` or `pm+N` (N rungs below or above it, N a whole number). A step past either end of a ladder stops at
that end. Anything else, an exact model id too, is not a value: it gives None, and the caller reads the next table.

The model ladder is written here once. `is_above` in agent-roles.py reads it.
"""
import re

MODELS = ("haiku", "sonnet", "opus", "fable")
EFFORTS = ("low", "medium", "high", "xhigh", "max")
PM_FORM = re.compile(r"pm(?:([+-])([0-9]+))?")
FULL = ("opus", "high")  # a base below either of these is a lowered session (lowered)


def family(text):
    """The model ladder word that text (an exact model id, such as claude-fable-5-2) holds, or None. The first word
    in the ladder's order, as `is_above` reads a model."""
    if not isinstance(text, str):
        return None
    return next((k for k in MODELS if k in text), None)


def level(value, base, ladder):
    """The word of ladder that value names for a base (a word of the same ladder), or None when value is not a
    value. A base that is not on the ladder is the caller's error (pm_base.py gives ladder words only)."""
    if base not in ladder:
        raise ValueError(f"the base {base!r} is not one of {', '.join(ladder)}")
    if not isinstance(value, str):
        return None
    if value in ladder:
        return value
    m = PM_FORM.fullmatch(value)
    if not m:
        return None
    step = int(f"{m[1]}{m[2]}") if m[1] else 0
    return ladder[max(0, min(len(ladder) - 1, ladder.index(base) + step))]


def is_value(text, ladder):
    """True when text is a value an entry may hold for ladder: one of its words, or `pm`, `pm-N` or `pm+N`."""
    return level(text, ladder[0], ladder) is not None


def lowered(base):
    """The fields ("model", "effort") in which base, a (model family, effort) pair, is below FULL."""
    return [f for f, v, full, ladder in zip(("model", "effort"), base, FULL, (MODELS, EFFORTS))
            if ladder.index(v) < ladder.index(full)]


def resolve(base, entry):
    """(model family, effort) of a role: base is the (model family, effort) of the session that dispatches, entry
    the role's table entry. Each of the two is read on its own from the entry's `model` and `effort`, and is None when
    the entry gives no value for it."""
    e = entry if isinstance(entry, dict) else {}
    return level(e.get("model"), base[0], MODELS), level(e.get("effort"), base[1], EFFORTS)


def read_chain(base, chain):
    """The model and effort that chain gives for base, each read on its own: chain is the entries a dispatch reads, in
    the order of winners, as (where, key, entry), and the first entry whose value for a field is a value gives it
    (resolve). A text that is no value is passed over for its field and listed. Gives {"model", "effort": the word or
    None; "from": {field: (where, key, value)}; "ignored": [(where, key, field, value)]}. The dispatch hook and the
    view (bakehouse_roles.py) both read a chain through this one function."""
    out = {"model": None, "effort": None, "from": {}, "ignored": []}
    for where, key, e in chain:
        for field, got in zip(("model", "effort"), resolve(base, e)):
            v = e.get(field)
            if out[field] or not isinstance(v, str) or not v:
                continue  # given already; or no value, or one that is not text: the next entry's, as before
            if got:
                out[field], out["from"][field] = got, (where, key, v)
            else:
                out["ignored"].append((where, key, field, v))
    return out
