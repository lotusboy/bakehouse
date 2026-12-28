#!/usr/bin/env python3
"""The plugin's UserPromptSubmit hook, the beat (BK83): at each prompt it counts the session's loops and prints the
project's plan at the size that is due. Standard library only, Python 3.9 or later.

size_due is the one place a size is decided. It reads and writes nothing.
"""

NUMBERS = (5, 20, 3600)  # every 5th loop, every 20th loop, a gap in seconds (the owner's, d20261227-2ecb63)


def size_due(loop, gap, numbers) -> tuple:
    """(the size of the plan that is due, the reason in one word). `loop` is 1 for a session's first prompt; `gap` is
    the seconds since the session's last loop, None for the first; `numbers` is NUMBERS."""
    fifth, twentieth, hour = numbers
    if gap is not None and gap >= hour:
        return 3, "gap"
    if loop % twentieth == 0:
        return 3, "twentieth"
    if loop % fifth == 0:
        return 2, "fifth"
    return 1, "loop"
