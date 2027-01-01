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
| the plan says `aim: not named` | ask the owner what this project is for and how they will know it works; in plan.md write their words on `aim:`, the date on `said:`, and `asked in chat` or a decision's id on `decision:`; what they will measure on `measure:`, and its date on `measured:`; then put real steps in place of the first one, each with a `serves:` line |
| you ask the owner a question | in the same turn, add it as a row to boards/waiting.md; take the row out once it is answered |
| work is added, starts or ends | change boards/queue.md, and plan.md, where ` <- in hand` ends the line of the step in hand |
| you have changed one of these files | commit it with git, by path, in the records folder, where they all are (`bakehouse status` names it), then run `bakehouse sync`: the change is sent when it says `level`. When the project has a remote (`git remote` there names it), and the sync says nothing and `git ls-remote --heads origin bakehouse-records` there prints nothing, tell the owner once, not at each change, that it is on this machine alone until the one first push, `git push -u origin bakehouse-records` there |
