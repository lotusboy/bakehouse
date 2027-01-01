# What bakehouse shows at each prompt

A prompt is one message from you to Claude. Each row of the table below is one thing that bakehouse shows then.

- **Change it:** tell Claude, or edit a row. `step` is the step in hand and `plan` is the whole plan (`plan.md`). Any
  other `block` is the file of that name in `boards/`. A row for `owner` goes into Claude's reply to you, and a row for
  `agent` stays with Claude. `1 loop` is every prompt, and `10 loops` is every tenth.
- **Pause a row for a time:** tell Claude, or write `paused until <date>` in its `state`, with the date as YYYY-MM-DD.
  The row comes back by itself when that day starts (UTC). For an hour or two, write the time: YYYY-MM-DDTHH:MMZ.
- **Take a row away for good:** delete it.

After an hour away, each row that is not paused is shown once, so you both see where things stand.

| block | reader | every | state | why |
|---|---|---|---|---|
| step | owner | 1 loop | | you see the step in hand |
| waiting | owner | 1 loop | | a question to you stays in sight until you answer it |
| queue | owner | 1 loop | | you see what is being done and what comes next |
| plan | owner | 10 loops | | you see the whole plan now and then |
| plan | agent | 10 loops | | while you pause the row above, Claude still reads the plan |
| upkeep | agent | 1 loop | | Claude is reminded to keep these files true |
| frame | agent | 1 loop | | Claude is reminded of the shape of a reply |
