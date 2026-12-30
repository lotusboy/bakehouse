# The reply frame and this project's boards

The reply frame is the shape of every reply the PM sends you. It is built into bakehouse. It is the same in every
project, and no copy of it is kept here. `bakehouse frame` prints it.

## Its parts, in order

1. headline: one line, the result or where things stand.
2. body: the PM's own answer. It ends where the first board starts.
3. boards: this project's boards, the files in this folder.
4. from you: two lines, "Here, now" and "Waiting on you elsewhere".
5. lanes: the lanes table.
6. question: the last paragraph, alone, when the PM asks you something.

Parts 1, 2, 4, 5 and 6 are bakehouse's. The boards are yours. A file `lanes.md` here with one line,
`columns: | <name> |`, adds your own columns to the lanes table.

## A board

A board is one file here, `<name>.md`: a header, `## Rules`, then `## Rows` as a table. `queue.md` and `temporary.md`
are examples with made-up rows; change or delete them. `bakehouse board` lists every board with its state, and
`bakehouse board <name>` prints one.

- Add a board: copy `queue.md` to a new name, and set `board:` to that name.
- Show it in every reply or only when asked: `shown: every reply` or `shown: on demand`.
- Have it printed at a rhythm: name it in `schedule.md`, at the top of the records. That file is one table with the
  columns `block`, `reader` (`owner` or `agent`), `every` (`<N> loops`; one prompt is one loop), `state` and `why`.
  The PM puts the owner's group into its reply as printed; the agent's group stays with the PM. After an hour away
  every row that is not paused is due. A row is paused with `paused until <time>` in `state`, and the pause ends by itself.
- Start a schedule: copy bakehouse's `templates/schedule.md` to `schedule.md`, and `usage.md` into this folder. With no
  `schedule.md` you get the plan alone, at every 1, 5 and 20 loops. Chat mode and a setup that writes them are not in
  this release.
- Pause a board: set `state: paused` and `until:` to a date (`2026-12-31`) or a time (`2026-12-31T14:30Z`, UTC). A
  date alone means the start of that day, UTC. A pause needs one of these two: words do not pause a board.
- A temporary board: `state: until`, with `until:` saying when it ends: a date, a time or a condition in words.
- Remove a board: delete its file.
- Show a number of your project's own: `source: command` and `from: count <name>`. The command is in the binding,
  `.team/binding.json`, under `counts`: `{"<name>": {"command": [<program>, <argument>, ...]}}`. The board holds the
  name. A name the binding does not hold is a problem line, and nothing runs.
- Each change: set `changed:` to the date, `words:` to your own words, and `decision:` to the decision id, or `-`.

## Your rule and your numbers in the plan

`plan.md`, at the top of the records, takes one `rule:` line, your words, printed after the aim. It takes up to 5
`measure:` lines. Under each, `measured:` gives its date, `done:` says when it is done, and `count: <name>` names a
count that gives its number. These lines belong to the measure above them, or to the first when none is above. A sixth
measure is a problem line, and so is a `count:` or a `done:` whose measure has no words.

A counted measure prints as `<words>: <number> (counted now)`, or `not counted` with the reason. A session start runs
no count and says that the next prompt counts it.

## What a count does, and its limits

- It runs with no shell, in the project's folder, with nothing on its input, at most 30 seconds. In the beat, counts
  and the boards' commands share 8 seconds. In one print a name runs once.
- It prints at most 1,000,000 bytes on each of its two outputs. Past that it ends, with one line that says so.
- A count starts no count: one that runs `bakehouse plan` or a board of its own gets `a count starts no count`.
- When a prompt is stopped while a count runs, the count ends by itself a few seconds after its limit, unless it ignores the alarm signal, as a program written in Go does.
  A program it started may outlive it.
- Each prompt a count is due at waits for it, so put a slow count on a longer rhythm.
- It reads the checkout as it stands, edits not committed included.
- A count that is cut off gives no number, and no earlier number stands in for it.
- A program that starts a session of its own is not ended at the limit. The print stops waiting for it.
- Preflight notes a `counts` entry that does not read. It fails a `<...>` or an unknown `{...}` in a count's command,
  as in every text of the binding.
- A bakehouse older than counts prints a problem line for each new line of the plan's header, and shows the tree.
- The binding's command runs at a prompt with no question asked, as a hook in a project's own settings file does once
  its folder is trusted in Claude Code.

## Turning the boards off

Every off switch is timed. A pause with a date or a time ends by itself: at that time the board is in every reply
again, and you do not have to remember to turn it back on. A pause with no `until:`, or with an `until:` that is not a
date or a time in one of the two forms above, does not count: the board stays on, and bakehouse says why. To have a
chat without the boards, pause each one until a time a little ahead. This release has no single switch for all the
boards at once.

A line in a board that bakehouse cannot read never hides the board. It is shown, with one line saying what is wrong.
