# Upkeep: what Claude does so that these files stay true
board: upkeep
source: records
from: this file
shown: on demand
state: on
until: -
changed: 2026-12-31
words: none yet, bakehouse setup wrote this board
decision: -
columns: | When | Claude does this |

## Rules
- What it is: a reminder that Claude reads at each prompt. It stays out of the replies to you.
- Change it: tell Claude, or edit the rows below.
- Pause it for a time: write `paused until <date>` in its row of `schedule.md`. It comes back by itself.

## Rows
| When | Claude does this |
|---|---|
| the plan says `aim: not named`, or its aim is a draft | **Not named:** in the reply to the first message that says anything of what this project is for, write plan.md yourself: `aim:` in the owner's own words, their date on `said:`, `draft, not yet agreed` on `decision:`, and real steps in place of the first one, each with a `serves:` line, one in hand. Show it and ask once, in that reply and not in boards/waiting.md, whether it is right and how they will know the project works. If no message says what it is for, ask once, on no board, then go on with the job, and draft the plan when a message says it; an aim is never made up. **A draft:** go by it and do not ask again. When they answer, write in their words, `asked in chat` or a decision's id on `decision:`, and what they will measure on `measure:` with its date on `measured:` |
| you ask the owner a question | in the same turn, add it as a row to boards/waiting.md; take the row out once it is answered |
| work is added, starts or ends | change boards/queue.md, and plan.md, where ` <- in hand` ends the line of the step in hand |
| you have changed one of these files | commit it with git, by path, in the records folder, where they all are (`bakehouse status` names it), then run `bakehouse sync`: the change is sent when it says `level`. When the project has a remote (`git remote` there names it), and the sync says nothing and `git ls-remote --heads origin bakehouse-records` there prints nothing, tell the owner once, not at each change, that it is on this machine alone until the one first push, `git push -u origin bakehouse-records` there |
