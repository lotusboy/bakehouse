# Changelog

Each bakehouse release has one section here, newest first, under a heading of the form `## [X.Y.Z] — <title>`.
A release is made by a pull request whose last commit, "X.Y.Z: version", sets `.claude-plugin/plugin.json`'s version;
this file must hold the section for X.Y.Z when it merges. When the owner merges it and every check on main passes,
CI's Tag Release job tags the merge commit `vX.Y.Z` (message `vX.Y.Z — <title>`) and publishes the GitHub Release
"bakehouse X.Y.Z", whose notes are the line "bakehouse X.Y.Z: <title>" and then the section. With no section for the
version, the job refuses and tags nothing. Releases before 0.18.52 have their notes on their tags and GitHub Releases.

## [0.18.86] — a large record file closes by itself, so a push stays small

One work order on one pull request: BK99 (#105), built in the owner's fast running mode. An agent that did not build it
reviewed it and re-checked its two fix rounds. The whole suite ran on Linux and on macOS. It closed, and passed close
--merged, under the running mode with no override.

Why: each decision line, spend line, seal and close commits this computer's whole ledger file and pushes it. A host that
keeps what it is sent stores a full new copy each time, so a project's repository grew faster the longer it ran.

1. Once a writer's ledger file has 256 KB and git holds every line of it, the writer's next line starts a new file:
   `<writer>0-0002.jsonl`, then `<writer>0-0003.jsonl`, and so on. Each of the five ledgers (ops, decisions, spend,
   lanes, ratify) does this on its own. A file that is already larger closes at its next line in the same way.
2. Measured on a made-up project: five decision lines on a 1.4 MB file made the remote grow by 3,720 KB, and the same
   five in a new file by 60 KB.
3. All files of one writer share one lock, so two commands at the same moment agree on the file.
4. `bakehouse sync` and `bakehouse record ops` look at every ops file of the writer, not only the latest.

Nothing to run or set: no command, no setting, no migration. The writer id stays as it is, and an older bakehouse reads
the new files in the same order. A work order may be open across the update, with seals or without.

This release adds no stop and no gate id, and changes no record format. No released test changed.

Upgrading: at a gap with no agent running, commit and push what is loose (`bakehouse record ops -m "records: before the
update"`, `bakehouse record ledgers -m "records: before the update"`, `bakehouse sync`), update, and reload every open
session. A session that still runs 0.18.85 goes on in the old file; `bakehouse sync` names a line it added there, and
`bakehouse record ops` commits it.

Named limits: each further ops file adds about 0.1 s to a close. A writer id that ends in `0-` and four digits reads as
a next file of another writer. A seal that an older session wrote to a closed file, and whose own commit failed, is
refused by name by `bakehouse record ops`, and no command of this version commits it yet; the line itself is kept.

## [0.18.85] — a continued reviewer is no longer stopped for files it did not touch

Two work orders on two pull requests: BK97 (#102) and BK98 (#103), built in the owner's fast running mode. An agent
that did not build them reviewed each one, and re-checked its one fix round. The whole suite ran on Linux and on macOS
for each pull request. Each closed, and passed close --merged, under the running mode with no override.

A reviewer that is continued for a re-check (BK98):

1. The stop check counts the files written since this round began: since the parent's first message after the last
   hand-back. Before, it counted from the agent's first start, so it sent the reviewer back once at each re-check and
   told it to put back `findings.md` and `mutations.json`, which it had not touched.
2. A reviewer that does change an earlier round's file is still sent back, in the same words.

What opened a fix round (BK98):

3. `decision.sh ask --opener` takes two more words: `suite-at-merge`, for a fault the whole suite finds at the merge,
   and `pm-before-review`, for a fault the PM finds before the review.

The plan of a new project (BK97):

4. Claude writes a first plan from the owner's own words, in the reply to the first message that says what the project
   is for. The plan is marked "draft, not yet agreed". Claude asks once whether it is right, and goes by it until the
   owner answers. Before, the plan stayed empty and the same question stood in every reply.
5. This is the row of the upkeep board that `bakehouse setup` writes. A project that is set up already keeps its own
   board as it is.

This release adds no stop and no gate id. It moves no record and changes no record format. No released test changed.

Upgrading: reload each open session at the next gap. No hold is needed.

Named limits: a message that the parent writes between a hand-back and its refusal starts a new round; it was seen in
none of 529 real hand-backs. A reviewer that is continued on another work order is checked against the first work
order's folder only.

Not seen yet: a continued reviewer's hand-back in a live session with this version.

## [0.18.84] — setup gives a new project its plan, schedule and boards

Four work orders on four pull requests: BK93 (#97), BK94 (#98), BK95 (#99) and BK96 (#100), built in the owner's fast
running mode. An agent that did not build them reviewed each one; BK93 had one fix round, BK94 and BK95 two each, and the
same reviewer re-checked every round. The whole suite ran on Linux and on macOS for each pull request.
Each closed, and passed close --merged, under the running mode with no override.

What a new project gets (BK95, BK96):

1. `bakehouse setup` writes a working `plan.md`, `schedule.md` and `boards/` in the first commit of a new project's
   records. From the first prompt the owner sees the plan's step, the queue and what waits for an answer.
2. Each file says in plain words what it is, how to change it and how to pause it for a time.
3. The board "Waiting for your answer" keeps a question in sight until it is answered.
4. Records that have a commit already stay byte for byte as they are. Setup says so in one line. docs/PROJECT-TEAM.md,
   "What setup writes", says how to copy the files by hand.

Reminders that say what is true (BK94):

5. A `compact-at` limit counts as it was set, up to the point where the session would stop anyway. Above that point the
   reminder to compact comes at 60 percent of the window, names the number and gives the reason.
6. The window follows Claude Code: from 2.1.334 on, a current model with no saved size has 400,000 tokens. With
   auto-compaction off, the model's own window counts.
7. `bakehouse team` and `bakehouse usage` say when the file with the weekly reset does not read. Before, the day then
   started at midnight UTC without a word.

A question whose yes could not do what it says (BK93):

8. `decision.sh ask` stops when `--approves` is given twice, and when `--waves` stands beside an approving option that
   says raise. Each text says what to change. Before, the owner answered and the raise was then refused.

This release adds one stop, the one in point 8, with the gate id `decision:approves` that exists already. It moves no
record and changes no record format. Six assertions of released tests changed, and the count of the refusals in one, each
on the owner's decision.

Upgrading: reload each open session at the next gap. No hold is needed.

Named limits: a new project's records reach another machine only after one first push, made by hand; the upkeep board has
Claude say so once. The command
it names expects the remote to be called `origin`. Two machines that both change one board before either syncs meet in a conflict that is merged by hand.
A model newer than the Claude Code that runs it is taken as one it knows, until Claude Code is updated.

Not seen yet: a real session that keeps the "Waiting for your answer" board true over a long job.

## [0.18.83] — every project's records are read and written one way

One work order, BK92 (#95), built in the owner's fast running mode. An architect read the design before the build. A
two-pass review by an agent followed, which re-checked the work after each of three fix rounds. The whole suite ran on
Linux and on macOS for the pull request (3,825 tests). It closed, and passed close --merged, under the running mode with
no override.

Why: bakehouse knew two layouts for a project's records, and a new project still started in the first one. There, a
decision or a spend line was not committed by its tool, nothing synced between machines, and `bakehouse reserve` refused.

What changes in a records folder with no `FORMAT` file:

1. Each ledger is read as its single file first, then each writer's own file. With a writer id, a line goes into the
   writer's own file. With none, it goes into the single file, as before.
2. Each tool commits its own line in the records.
3. The records sync at its fixed points, once the records branch is on the remote. While it is not on a remote, nothing
   is fetched, merged or pushed. A records branch that was deleted from the remote is not made again by a sync.
4. `bakehouse reserve` works with a writer id.
5. When a project gets a writer id, the single ops file's last lines, which no commit holds yet, are committed by the next
   seal, `bakehouse record ops` or sync.

What changes with a `FORMAT` file is one thing:

6. A sync that would leave a frozen file changed merges and pushes nothing, and prints the commands that put it right.
   Before, git could join the two machines with no conflict, and every records command then refused. This check needs git
   2.38 or later; with an older git the sync stops and names the version.

`bakehouse setup migrate` stays. It freezes the single files, for a project where an older bakehouse may still write. No
project has to run it.

This release adds one stop, the one in point 6. It changes no hook file and moves no record. Eleven released tests changed,
each named in the work order.

Upgrading: reload every open session of a project before its next records write. In a project with a writer id and no
`FORMAT` file, a session that still runs an older bakehouse reads and writes the single files alone, so it does not see a
line in a writer's file. Where two machines both added lines to a single file, bring them level before the update. A
project whose records branch is already on its remote starts to sync by itself, and pushes its earlier local records
commits too.

Named limits: two machines with no writer id write one shared file, until `bakehouse setup` runs on each. The full list
is in docs/PROJECT-TEAM.md, "One records file per writer".

Tried on a copy of one real project's records, with two made-up machines: eight prints were the same as 0.18.82's, each
line was committed by its tool, and no old line was lost. Not seen yet: a project in daily use on this version, and a
real git older than 2.38 (a stand-in was used).

## [0.18.82] — a day that starts at your weekly reset, compact support, and numbers the plan counts itself

Four work orders on four pull requests: BK88 (#90), BK89 (#91), BK90 (#92) and BK91 (#93), built in the owner's fast
running mode. BK88, BK89 and BK90 each had a two-pass review by an agent, which re-checked them after fix rounds 1 and 2.
BK90 had a third round, one line of a test, which no agent read. BK91 is a document: an agent checked its facts, commands
and links. The whole suite ran on Linux for each pull request, and on both systems for #91, #92 and #93; #93 holds all
four. On #90 GitHub had no Mac free, so no test ran there. All four closed, and passed close --merged, under the running
mode with no override.

Why: a working evening that crossed midnight UTC showed as two days. A person with bakehouse alone got no word that a
session had grown long and costly. The plan could hold one measure, typed by hand, and not the owner's own rule. And the
README was hard for a newcomer to read.

The day (BK88):

1. `bakehouse team` and `bakehouse usage` count a day as the 24 hours from the weekly reset's clock time, once
   `bakehouse team reading ... --resets` has given that time. The print names the day's two ends. With no reset kept, a
   day is the UTC date, as before.
2. The commands' briefs, the PM skill and the documents say to run the two lane scripts as `bakehouse run heavy-run.sh`
   and `bakehouse run lane-event.sh`, so that an old copy that another tool keeps on the computer is not the one run.
3. When `decision.sh ask` turns down a `--read-what` text, it says which text, and what the text lacks.

Compact support (BK89), in every project, with a team or without one:

4. A reminder: at a prompt, when the session's context is at or past a limit, one line says so and says what to do. The
   limit is the smaller of your setting (250,000 tokens with none) and 60 percent of the window in force. The setting is
   one line in the file `compact-at` in the machine folder; `paused until <time>` there switches the reminder off until
   then, and it comes back by itself.
5. Before each compaction, Claude Code is given instructions for the summary: what to keep, what to list apart and what
   to drop.
6. Each of the two stays silent where the user settings file already wires another tool for the same job.

The plan (BK90):

7. `plan.md` takes a `rule:` line, the owner's words, printed after the aim, and up to 5 `measure:` lines, each with its
   date, a `done:` line that says when it is done, and a `count:` line.
8. A count is a program of the project that prints a number. The binding names it under `counts`; a measure names it with
   `count: <name>`, and a board with `from: count <name>`. It runs at each print, so the number is not typed by hand. A
   count that fails prints one line that says why, and no number.

The README (BK91):

9. A new README, worded for someone who has not seen bakehouse before: what it does, who it is for, what it costs, how to
   install it. Details it held have moved to the linked documents.

This release adds no gate and no refusal, and changes no record format. `hooks/hooks.json` changes: one more command at a
prompt, and one before a compaction. Both end with exit 0 in every case. Lines in five released test files changed, each
named in its work order.

Upgrading: nothing to do beyond the update and a plugin reload in each open session. With no reset kept, no `counts` in
the binding and no new line in `plan.md`, the prints are as before. To use a count, follow "Counts" in
docs/PROJECT-TEAM.md.

Named limits: `--day` names another 24 hours on a computer with a reset kept than on one without. The reminder comes with
the next prompt, not in the middle of a long turn, and a tool wired in a project's own settings file is not seen. Each
prompt a count is due at waits for it; in one prompt the counts and the boards' commands share 8 seconds. A count's
command runs with no question asked, as a hook in a project's settings file does once its folder is trusted. A bakehouse
older than this one prints a problem line for each new line of the plan's header, and shows the tree. The full lists are
in docs/PROJECT-TEAM.md.

Not seen yet: the reminder, the summary's instructions and a counted measure in a live session (tests cover them).

## [0.18.81] — the Team table, and the team's levels held apart from the PM's

Two work orders on two pull requests: BK86 (#87) and BK87 (#88), built in the owner's fast running mode. Each had a
two-pass review by an agent and was re-checked by the reviewer after each fix round: BK86 had one fix round; BK87 had an
architect look and two. The whole suite ran as CI runs it on both systems. Both closed, and passed close --merged, under
the running mode with no override.

Why: two things an owner could not do. They could not see what each role of the team cost in one day, or what part of
their week it took. And a change of the PM's model changed every agent with it, so the owner could not talk to another
PM model without changing the cost and the strength of the whole team.

The Team table (BK86):

1. `bakehouse team` prints one row per role for one day on this computer: the PM session, each kind of agent it
   started, and the other sessions. A row gives the model, the runs, the tokens, the share of the day and, for agents,
   the recorded tokens against the told size. It writes nothing.
2. `bakehouse team reading <all> <fable> [--resets YYYY-MM-DDTHH:MM]` adds the owner's reading of the weekly bar, as the
   usage page shows it. The first one needs `--resets`, the reset time in UTC. The readings are kept in the machine
   folder, not in the records.
3. With readings far enough apart, each row also gives the percent of the owner's week it used, and a line gives both
   bars now by this measure. The percent is a fit to the readings. Until then the cells say `not measured`, and a line
   says what is missing.
4. A board may name the command `team`, so the schedule can show the table. `templates/boards/team.md` is the board to
   copy.

The team's levels (BK87), like the presets and the sliders of a graphic equalizer:

5. `bakehouse roles normal [--as <model> <effort>]` works every role out from the PM's level now, or from the level
   named, and holds it. It clears what was set on single roles, and names what it cleared.
6. `bakehouse roles set <role> [--model <value>] [--effort <value>]` gives one role a level of its own; `--clear` takes
   it away.
7. `bakehouse roles follow` lets go: the team follows the PM's session again.
8. While a level is held, a change of the PM's own model (`/model`) moves the PM alone. `bakehouse roles` and the session
   start say what is held. The levels are one file per project in the machine folder: they are this owner's choice on
   this computer, not part of the records or the binding.

This release changes no gate and no record format, and `hooks/hooks.json` has no change. With nothing held, every
dispatch gets the model and the effort it got in 0.18.80. `bakehouse usage` prints as before. One released test's line
changed, with the owner's approval: the list of the commands a board may name gains `team`.

Upgrading: nothing to do. With no reading added and no level held, a project works as before. To show the Team table on
a schedule, copy `templates/boards/team.md` to `boards/team.md` in the records, add a row `team` to `schedule.md`, and
commit both with git, by path, in the records worktree.

Named limits of the Team table: a day is a UTC day in this release; a day that starts at the weekly reset's clock time is
the next work order's. The percent is for one computer, while the weekly bar counts every computer, so with use
elsewhere the percents read high. An owner who does not use Fable gets no percent. The time grows with the session
records it reads: on one computer about 2 seconds, and about 5 with last week's rate; the boards of one beat share 8.
Found at the re-check and not fixed: the line that counts the records and lines left out says the totals are low also
when the bad line is of another day.

Named limits of the levels: a records folder that moves loses its held levels. Of two `set` runs at one moment the last
wins. A bare `normal` in the background or from a script stops with a line that names `--as`. A bare `normal` right after
one that was cut off may read the older one's level; the model it read is printed.

Not seen yet: the Team table on a live beat, and a bare `normal` just after a real change of the PM's model (tests cover
it with made-up session records).

## [0.18.80] — the beat reads one schedule: which blocks go to which reader, every how many loops

One work order (BK84) on one pull request (#85), built in the owner's fast running mode. It had an architect look, a
two-pass review by an agent and one fix round, re-checked by the reviewer. The whole suite ran as CI runs it on both
systems. It closed, and passed close --merged, under the running mode with no override.

Why: since 0.18.79 the beat prints the project's plan at every prompt, at the size that is due. What it printed and
how often were fixed in code. A project could not say "show the owner the usage table at every 10th prompt", or
"remind the agent of the wider plan at every 5th". Now one file that the project owns says it.

1. The schedule: `schedule.md` at the top of the records, one table with the columns `block`, `reader`, `every`,
   `state` and `why`. The order of the rows is the order of the print.
2. A block is the plan at a size (`step`, `road` and `plan` are sizes 1, 2 and 3) or a board in `boards/`. A board
   does not hold how often it is shown.
3. A reader is `owner` or `agent`. The hook prints up to two groups: the owner's blocks, which the PM puts into its
   reply as printed, then the agent's, which stay in the PM's context. A block that is due for both is printed once,
   in the owner's group. Of the plan's blocks due for one reader the largest is printed alone, and the agent's is
   left out when the owner's is the same size or larger.
4. `every` is `<N> loops`; one prompt is one loop. After an hour away, every row that is not paused is due once.
5. `state` is empty or `paused until <time>`. A pause ends by itself.
6. One reader and one pure function: `runtime/bakehouse_schedule.py` holds `read`, the one reader of the file, and
   `due`, which says what a loop prints and opens no file.
7. With no `schedule.md` the hook prints and writes what 0.18.79 does, byte for byte. A schedule file that gives no
   row (it cannot be read, it holds no such table, or every row has a fault) prints that too, then a `problem:` line
   for each fault: a faulty schedule does not hide the plan.
8. Bounds: a print keeps to 6,000 characters, and a block that does not fit is one short line that names the command
   that prints it. The boards' commands of one loop share 8 seconds. A row with a fault is left out, with a
   `problem:` line; a print holds at most 5 of them, then one line counts the rest. A block that raises is one line.
   The hook exits 0 in every case.
9. Two templates: `templates/schedule.md` (five default rows, each with its why) and `templates/boards/usage.md`. A
   board's command may now be `usage`, which is `bakehouse usage`.

This release changes no gate, no refusal, no record format, no command and no exit code. `hooks/hooks.json` has no
change; the session start, `bakehouse plan` and `bakehouse frame` print as before. One released test's line changed,
with the owner's approval: the list of the commands a board may name gains `usage`, so the problem sentence of a
board whose `from:` names no known command ends its list `status, usage`. With a schedule file, a line of the loop
file gains `owner` and `agent` (the names of the blocks printed whole), and its reason is `schedule` or `gap`.

Upgrading: nothing to do. A project with no `schedule.md` sees no change. To start a schedule, copy
`templates/schedule.md` to `schedule.md` at the top of the records and `templates/boards/usage.md` to
`boards/usage.md`, and commit both with git, by path, in the records worktree: `bakehouse record ledgers` does not
name `schedule.md` in this release.

Named limits: not in this release: chat mode, a setup that writes the schedule and the usage board, a column that
shows a block alone, and `bakehouse frame` naming the schedule; a row that names `step`, `road`, `plan` or `lanes`
cannot name a board; a board's own `shown: every reply` is not read by the beat; the description in
`hooks/hooks.json` still says the beat prints the plan; a command that is cut off can leave a process of its own
running until that process ends; found at the re-check and not fixed (two small ones, for the next work order): with
a schedule file that gives no row and no plan file, the `problem:` lines print with no heading line, and a schedule
table with a heading and no rows prints the plan as with no schedule file, with no line that says so; not seen yet:
a live session with a schedule file.

## [0.18.79] — the beat: a prompt hook brings the plan back at every prompt; two refusals say what to change

Two work orders (BK83, BK82) on two pull requests (#83, #82), built in the owner's fast running mode. Each had a
two-pass review by an agent and one fix round, re-checked by the reviewer. The whole suite ran as CI runs it on both
systems. Each closed, and passed close --merged, under the running mode with no override.

Why: since 0.18.77 a session start prints the project's plan, with the owner's aim as its root. Between session
starts it fades: a long session works many prompts with no plan in its context. And two refusals, seen on a real
machine, each cost a search of the code, because the text did not say what to change.

1. The beat (BK83): a new hook on `UserPromptSubmit`, `runtime/prompt-beat.py`. For the role `pm`, in a project with
   a team and a `plan.md` at the top of its records, it counts the session's prompts and prints the plan at the size
   that is due. Its first line reads `bakehouse: loop N, the plan at size S (reason)`.
2. The size that is due: size 1 at each prompt, size 2 at every 5th, size 3 at every 20th and after a gap of an hour.
   One pure function gives the size and its reason; the numbers are one tuple in the file, `(5, 20, 3600)`.
3. A print is at most 6,000 characters, cut at a line end with a line that says so. `bakehouse plan --size 3` prints
   every node at any time.
4. The count is one line per prompt in `beat/<session id>.jsonl`, in the machine folder: the time, the loop number,
   the size, its reason and the characters printed. A line that does not read is not counted.
5. In every other case the hook prints nothing and writes nothing: another role, no team, setup needed, no plan
   file, a hook input with no usable session id. It exits 0 in every case, and its command in `hooks/hooks.json` ends
   0 when the script cannot start, so a prompt goes through.
6. The always-run refusal names the `Brief:` line (BK82): when `dispatch:always-run-tests` refuses a dispatch and no
   line of the prompt starts `Brief:` with a full path, the reason ends with one more sentence that says so and says
   how a brief file is named. `commands/change.md` and the PM skill each gain a sentence naming that line.
7. A timed-out mutation control names its keys (BK82): the refusal names `mutation.timeout` and `timeout` on the
   entry of `mutation.tests` that lists the tests.

This release adds one hook, on `UserPromptSubmit`; the entries of the three older events keep their bytes. It
changes no gate, no decision of a refusal, no record format, no command and no exit code. Two refusal texts gain
words (6 and 7): a tool that compares the whole reason of `dispatch:always-run-tests` for a prompt with no `Brief:`
line, or a timed-out control's line, sees the new text. One released test's string changed for 6, with the owner's
approval. The session start and `bakehouse plan` print as before.

Upgrading: nothing to do. After a reload, a PM session in a project with a `plan.md` sees the plan at each prompt; a
project with no `plan.md` sees nothing new. The cost, measured on one project's plan: 814 characters at a plain
prompt, 1,564 at a 5th, 4,413 at a 20th, so 22,129 characters per 20 prompts; one run takes about 0.1 seconds.

Named limits: the loop files are not removed (one small file per session stays in the machine folder); nothing
reports a beat that cannot start; the beat has no switch of its own and no binding key for the numbers yet; not seen yet: a print
near 6,000 characters in a live session, and whether a prompt that an agent's hand-back or a task notification begins
counts as a loop; a loop file that can be written and not read counts as loop 1 at every prompt; four older hook
commands end with exit 2 when their script is missing, two of them gates (earlier code, logged for a later item); a
`Brief:` path stops at the first space, and the first `Brief:` line alone is read.

## [0.18.78] — `bakehouse usage` prints what a PM session itself has used, beside its agents

One work order (BK81) on one pull request (#80), built in the owner's fast running mode. It had a two-pass review by
an agent and two small fix rounds, the first re-checked by the reviewer, the second proved by a mutant run. The whole
suite ran as CI runs it on both systems. It closed, and passed close --merged, under the running mode with no
override.

Why: a PM session re-reads its whole conversation at every model call, so its cost is its steps times its context
size. The spend ledger holds agents only, so that cost was shown nowhere. Measured in one project on one day, the PM
session was 61% of its model's use at the API's price ratios; another project measured 76%.

1. `bakehouse usage [--day YYYY-MM-DD] [--transcript <path>]` prints, for one day in UTC: the PM session's model
   calls, its average context, its context now (with the model of that call), its highest context, the times of its
   first and last call, and its tokens by kind (input, cache read, cache write with its 1-hour part, output); then the
   same figures for the session's agents together, by model.
2. For each model that both the PM session and its agents used, it prints the PM session's share three ways, each
   labelled: at the API's price ratios (input 1, cache read 0.1, cache write 1.25, or 2 for its 1-hour part, output
   5), at those ratios with cache reads counted as nothing, and unweighted.
3. It reads the session's own record: one model call is one message id, and the last usage line of an id counts. It
   finds the record by the environment's `CLAUDE_CODE_SESSION_ID`, or takes `--transcript`. The agents' records are
   the ones in the session record's `subagents` folder.
4. A figure that cannot be measured prints as `not measured` with the reason, never as 0: no record found, a record
   that cannot be read, a day with no calls. A usage line whose fields do not read is skipped, and the print says how
   many were. The reader never raises.
5. The PM skill, in "Spend is measured", says to run `bakehouse usage` when pricing work or reporting what work cost,
   that the print is one UTC day of the whole session and not one work order's cost, and to write a cost nobody
   measured as "not measured; it could be the largest".
6. `docs/PROJECT-TEAM.md` has a part, "What a PM session itself has used", which says what each figure is, and that
   an agent's tokens in the spend ledger are its context at its last turn and not its cost.

This release changes no gate, no refusal, no record format, no hook and no exit code of an existing command. The
command writes nothing and no hook calls it. The command list in the usage text gains `usage`, after `roles`. No
released test file changed.

Upgrading: nothing to do. After a reload, run `bakehouse usage` in a PM session.

Named limits: the usage fields of a session record are Claude Code's and can change without notice; the price ratios
are the API's and may not match a subscription's limit; a day is cut in UTC, so a working day that crosses midnight
UTC shows as two; a session that was compacted keeps one record, so the figures run across compactions; a full read
of a 618 MB record took about 2 seconds, so a session start prints no line of this yet; a machine with another Claude
Code configuration folder needs `--transcript`; a message id in both the PM's record and an agent's would count on
both sides (0 seen in 31,187 ids); the PM skill's two instructions have no row in the rule register; there is no row
on a board and no PM line in the spend ledger yet.

## [0.18.77] — a project's plan is one tree file with the owner's aim as its root, printed at a PM session start

One work order (BK80) on one pull request (#78), built in the owner's fast running mode. It had an architect look
first, a two-pass review by an agent, one fix round, re-checked, then a blind review of the pull request and a second
fix round. The whole suite ran as CI runs it on both systems. It closed, and passed close --merged, under the running
mode with no override.

1. The plan file. A project's plan is one file, `plan.md`, at the top of its records. It opens with keyed lines:
   `aim:` (the owner's words), `said:`, `decision:`, `measure:` and `measured:`. Then `## Tree`: a list with two
   spaces a level, one `- <words>` line a node, ` <- in hand` at the end of the line of a step in hand, and an
   optional `serves:` line one level deeper under a node, which says how the node serves the one above it. The project
   writes the file by hand. The plugin's `templates/plan.md` is an example.
2. `bakehouse plan [--size 1|2|3] [--repo <folder>]` prints the plan and writes nothing. Every size prints the aim
   first, then the measure. Size 3 (the default) prints every node, size 2 the nodes of levels 1 and 2, size 1 each
   step in hand with the nodes above it. A node with no `serves:` line prints `serves: not named`. With no plan file
   it prints one line and exits 0. Exit codes: 0; 2 for bad usage; 3 with no team; 4 when setup is needed. An output
   that cannot hold the tree's branch characters gets plain ones.
3. A session start prints the plan. For the PM role, after a startup, a clear, a resume and a compaction, the plan is
   the last thing the session start prints, in at most 6,000 characters. A longer plan is cut in this order: levels 1
   and 2 with each path to a step in hand; then size 1; then size 1 cut at a line end. Each cut adds one line that
   names `bakehouse plan --size 3`.
4. A fault never stops the print. Each fault in the file is one `problem:` line and the rest still prints; a print
   shows at most 5 problem lines, then a count. The reader never raises, never opens a path that is not a regular
   file, follows no link and reads at most 65,536 bytes. No print is longer than 262,144 characters. A byte-order mark
   before the first line is not part of that line. A long unknown `## ` heading shows at most 80 characters in its
   problem line.
5. `bakehouse record ledgers` commits a changed `plan.md`, by name, with the ledgers' files.
6. The PM skill has a part, "The plan tree": keep the tree current, move the mark when the step changes, and the aim's
   words are the owner's.

This release changes no gate, no refusal, no record format, no hook and no exit code of an existing command. With no
`plan.md`, a session start prints byte for byte what it printed before: the two reviews compared it with the release
before in 28 and in 88 runs. The command list in the usage text gains `plan`. No released test file changed.

Upgrading: look at the top of the project's records before a reload. With no file named `plan.md` there, nothing
changes and there is nothing to do. A file of that name that is not in this form is read from this release on: a PM
session start prints its problem lines (at most 5, then a count), and `bakehouse record ledgers` commits it. Rename
it, or put it in this form. To start a plan, copy the plugin's `templates/plan.md` to the top of the records as
`plan.md`, put the project's own words in it, and run `bakehouse plan`.

Named limits, each logged for a later work order: the plan is printed at a session start and on the command only, and
a print on a count of the owner's messages is not built; a line is never cut in the middle, so an `aim:` line too long
for the 6,000 characters leaves a session start with the heading and the cut line only; "the owner changes the aim" is
guidance in the PM skill and not a registered rule; the registered sentence that lists what `bakehouse record ledgers`
commits does not name `plan.md` yet; setup does not copy the template; `## tree` or `##Tree` is not the tree's
heading, so such a plan prints its aim and a problem line and no node; control characters in a plan's words are
printed as they are; a records path with bytes that are not UTF-8 prints with `?`; how many characters of a hook's
output the harness keeps is not measured here.

## [0.18.76] — the released view knows a work order's own lines, a scents run scans once, and the hook log holds real errors only

Two work orders (BK78, BK79) on two pull requests (#74, #75), built in the owner's fast running mode. BK78 had a
two-pass review by an agent and one fix round, re-checked. BK79 had an architect check first, a two-pass review by an
agent, three fix rounds, each re-checked, and a blind review of the pull request. Each ran the whole suite as CI runs
it on both systems. Each closed, and passed close --merged, under the running mode with no override.

1. The released view knows a work order's own lines (BK79). Before each review the PM puts every `released lines
   changed` line of `predict-gate.sh released <id>` to the owner. A commit that changed lines an earlier commit of
   the same work order had added to a released test file read as `released lines changed`. Now, for a commit that is
   not a merge, the view takes the old-side ranges of `git diff -U0` and blames them at the commit's parent. A line
   reads `released lines changed` when at least one deleted line was not added by a commit that names the work order;
   else it reads `added lines only` and owes no forced-by trailer. No range, a failed blame, a binary file, a line a
   merge brought in and a line a commit with no tracker id added all read as released.
2. The view's answer does not depend on the user's git (BK79). Its diff and its blame are handed the same algorithm,
   the diff writes no colour and joins no hunks, and a file that is not UTF-8 does not stop the view. This holds on a
   git whose blame reads `diff.algorithm` (seen on 2.54.0 and 2.56.1) and on one whose blame does not (2.52.0).
3. A revert after the owner's refusal (BK79). A commit whose forced-by trailer starts `reverted, the owner's refusal`
   is not one of the work order's own commits: the lines it puts back stay released, so a refused edit made again is
   listed as `released lines changed`.
4. One `bakehouse scents` run scans the code roots once (BK79). `importers` in `runtime/bakehouse_door.py` takes an
   optional memo; `bakehouse scents` makes one per run. In one process each file is read and parsed once, and git's
   file list is asked for once per distinct reading. Nothing is kept at module level, on disk or between runs.
   Measured on one machine: `bakehouse scents --brief` on two files took 12.0 seconds, from 41.2; the outputs are
   byte for byte the same. The seconds that remain are door replays, which this release does not touch.
5. The role hook's log holds an error line only for a real failure (BK78). At every SubagentStop the hook tried to
   keep the agent's start-up tokens and opened the agent's transcript without checking that the file is there. Claude
   Code also fires SubagentStop for its own internal agents, which leave no transcript. On one machine the log held
   628 `ERROR start-up` lines in two weeks; 627 were this one case. Now a stop whose transcript is not on disk keeps
   nothing and writes no error. When the stop's agent is one the role tables name, the hook writes one plain line,
   `start-up: no transcript for <agent type> at <path>`. Any other failure still writes `ERROR start-up:`, and that
   line now carries the agent type and the transcript path.
6. A session that starts again after a compaction or a resume names the plugin version (BK78). For the PM role, in a
   project with a team, the session start prints one more line straight after the PM line: the version of the plugin
   whose hook runs, and the two files to read if a new call of the skill gives the earlier text. For any other start
   the output is byte for byte what it was.

This release changes no gate, no refusal, no record format and no exit code. What a PM sees: fewer lines to put to
the owner before a review, a faster scents run, a quieter hook log, and one more line at a session start after a
compaction or a resume. The view still writes nothing and refuses nothing, and close decides nothing by it. On this
repository's 49 merged work-order branches, 10 of 73 `released lines changed` lines now read `added lines only`; no
other line moved. Two released test files changed, each in a commit of its own with a forced-by trailer: one test of
the released view pinned the old reading of a work order's own line, and a shared fixture now drops
`CLAUDE_PLUGIN_ROOT` from the environment it hands to a test.

Upgrading: nothing to do. Reload a session between two dispatches; no work order has to finish first.

Named limits, each logged for a later work order: a revert after a refusal is known only by its trailer, worded
exactly, so a revert with no trailer or with other words is one of the work order's own commits and the refused edit
made again reads `added lines only` (before this release a bare revert read `released lines changed, no forced-by
line`); the work order's own commits are every commit in the branch's history whose subject names its id, also
commits the default branch already holds, so a follow-up branch under an id whose earlier commits already shipped
reads a shipped line as its own; a released line that the work order removed and put back, moved or replaced is the
work order's own afterwards; a file whose name git prints in quotes reads `released lines changed` for every removed
line, as before; in a shallow clone whose cut is a commit that names the work order, the view lists none of the files
at the cut, as before; a view started from inside a git command that was itself run with `-c diff.algorithm=...`, on
a git whose blame reads that setting, can read an own line as `released lines changed`; a stop knows a team agent
from the personal and shipped role tables only, so an agent that only a project's binding names writes no plain line
when its transcript is missing; whether a new call of a skill returns the new text after a compaction is the
harness's behaviour, and the new line tells the session how to find out; `runtime/bakehouse_scents.py` has no
mutation route yet.

## [0.18.75] — each agent's model and effort follow the session that dispatches it

One work order (BK76) on one pull request (#72), built in the owner's fast running mode. It had an architect look
first, a two-pass review by an agent, two fix rounds, each re-checked, a blind review of the pull request, and the
whole suite as CI runs it on both systems. It closed, and passed close --merged, under the running mode with no
override.

1. The formula. A role's model and effort now follow the model and the effort of the session that dispatches (the
   base), up and down. A role's entry gives `model` and `effort`, each as `pm` (the base's own), `pm-N` or `pm+N` (N
   steps below or above the base on the ladder, stopping at either end), or a ladder word (that level, fixed). The
   ladders are haiku, sonnet, opus, fable for a model and low, medium, high, xhigh, max for an effort. There is no
   floor under a role.
2. The shipped table. Engineer, reviewer, architect, design author and design reviewer get `pm` for both; the three
   checkers and `code-review` get `pm-1` for both; the expert gets `pm+1` for the model and `pm` for the effort; each
   `nested_model` ceiling is `pm-1`. For a session on opus at high, every role's model is as before.
3. The base. It is read at each dispatch, each of its two values from the first source that gives it: the hook's
   input (`model` and `effort.level`), then the last row of the session's own transcript that holds both, then the
   default, opus at high. No dispatch is refused for a base that cannot be read. `pm-base.json` in the machine folder
   keeps the last base a dispatch read.
4. A binding's `roles` entry may now hold an `effort` key beside `model`. A fixed ladder word pins that key for that
   role; a key the entry leaves out still follows the base. A text that is neither a ladder word nor a `pm` form (an
   exact model id too) is ignored for its key and named in a message on the dispatch, in preflight check 5 and in
   `bakehouse roles`.
5. What tells you what an agent got. Every dispatch the formula sets writes one `LEVELS` line to
   `logs/agent-roles.log`. A dispatch prints a message only when the session that dispatches is lowered (below opus,
   or below high) or when no source gave its model or its effort. At a session start, for the PM role, one line says
   what the team follows. The new read-only command `bakehouse roles [--pm-model M] [--pm-effort E] [--json]` prints,
   for each role, the agent a `role:` dispatch resolves to, its model and effort, and the file each value came from.
6. `[model-approved]` in a dispatch's description keeps the model and the effort typed on that one dispatch, as
   before. Without the marker, a typed model or effort is overwritten, and the log says so. The PM skill gains the
   rule, and `runtime/rules.json` lists it as pm-41, a prompt-only rule.

This release changes behaviour. Every dispatch the formula sets now carries an `effort` key. For a session on opus at
high: the three checkers and `code-review` now run at effort medium and the expert at effort high, where nothing set
theirs before; engineer, reviewer, architect and the two design roles carry effort high, the level their agent files
already set. For a session on another model or effort, each role that follows the base moves with it: on fable, the
first group runs on fable and the checkers on opus; on sonnet at medium, the first group runs on sonnet at medium and
the checkers on haiku at low. No gate, refusal, record format or exit code changes. Two fixture files of pinned
dispatch cases changed, each in a commit of its own with a forced-by trailer: 30 of 176 cases gain an effort or the
message; none changes its agent, its prompt or its model.

Upgrading: an effort set on a dispatch needs Claude Code version 2.1.292 or later, and the hook's input names the
session's model from 2.1.345; the hook does not read the version. A binding that pins a role with a ladder word keeps
that role where it is: write a `pm` form there to let it follow the session. A binding that holds an exact model id
has that value ignored: write a ladder word or a `pm` form in its place. Run `bakehouse roles` after the update to
see what each role gets. Reload a session between two dispatches; no work order has to finish first.

Named limits, each logged for a later work order: no real dispatch ran with this code before the release, so what a
real hook input gives for the base is first seen at the first dispatch (`bakehouse roles` then prints each value's
source); when the input gives no model, the first dispatch after a model change may read the old base from the
transcript; a level module that loads but lacks a name the hook reads loses the hook's output for that dispatch,
which needs a half-applied update; the view's line for a base file that is there and cannot be read says the next
dispatch writes it again, which is untrue for a link or a folder made by hand under that name; the session start
reads its input to the end whenever input is ready.

## [0.18.74] — a forced edit to a released test is listed and put to the owner, and the engineer carries on

One work order (BK75) on one pull request (#70), built in the owner's fast running mode. It had an architect look
first, a two-pass review by an agent, three fix rounds, each re-checked, and the whole suite as CI runs it. It closed,
and passed close --merged, under the running mode with no override.

1. The engineer's rule. In a change job, a released test (a file under the binding's test roots that the work order
   did not add) that fails after the change is forced only when all four hold: it passed on BASE; the engineer quotes
   the work order line that says the pinned behaviour changes; the engineer quotes the assertion that pins the old
   behaviour; and the least edit changes only the pinned value or text, keeping the test's name and every other
   assertion. The engineer then edits the test in a commit that holds only that file, with the trailer
   `Released-test-forced-by: <the line>` in the message's last paragraph, and carries on. Every other failing released
   test stays an andon, as before: one that cannot be tied to a quoted line, one that would be deleted, skipped,
   renamed or loosened, and any test in a refactor step. The rule is in `agents/engineer.md` and in the engineer brief
   of `commands/change.md`.
2. The view. `predict-gate.sh released <id>` prints one line for each commit and released file, built from git: the
   file, the commit, what the commit did (`released lines changed`, `added lines only`, `removed` or `renamed to
   <new>`), and the commit's forced-by trailer or `no forced-by line`. It reads the commits that name the work order,
   from its first commit in ancestry to HEAD. In that range it also lists a commit whose subject holds no tracker id
   (the line ends `, commit names no work order`) and a merge commit whose content of a released file differs from
   every parent's (the line ends `, merge commit`). It writes nothing and decides nothing. The first close prints the
   same lines after its notes, outside its event. In a checkout whose HEAD does not hold the tip of the work order's
   branch, the command prints one message and exits 2.
3. Step 6.7 of the change job. When the engineer reports, the PM runs the view on the job's branch. With no line, the
   reviewer is dispatched at once. Otherwise the PM puts every line to the owner in one question before the review. A
   refused line opens a fix round: its commit is reverted with the trailer `Released-test-forced-by: reverted, the
   owner's refusal <decision id>`, and such a line is not asked again. An `added lines only` line is still read for a
   loosening, which stays an andon. The reviewer's brief gains checks of its own. For each line: the quoted work order
   line says the behaviour changes; the edit changes only the pinned value or text; the test still fails when the
   change is undone; a forced-by commit holds only that file. Then the reviewer runs its own diff of the test roots
   from BASE to the head. The PM skill gains the rule, and `runtime/rules.json` lists it as pm-40, a prompt-only rule.
4. The test roots. `records.testRoots` in the binding now has two readers: a reviewer's `test-added <path>` and the
   view. With none, the shipped roots `tests/` and `test/` are read, each matched from the repository root. This
   repository's own binding now names `runtime/tests/`. No new gate id: the gate census stays 104.

This release changes behaviour in two places. The change engineer no longer stops on a released test that a work order
line forces (item 1). The change job has a new step that can put a question to the owner before the review (item 3).
The first close prints the view's lines. No gate, refusal or exit code of close changes, and no record format or hook
changes.

Upgrading: a project that keeps its tests outside `tests/` and `test/` at the repository root names its folders in
`records.testRoots`, or the view lists nothing. Reload a session between work orders, before the next engineer is
dispatched, so that no job changes rules part-way.

Named limits, each logged for one later work order: a commit with no tracker id made before the work order's first
commit is not listed (the reviewer's own diff covers it); a commit on the job's branch whose subject names another
work order first is not listed; after the default branch is merged into the job's branch, its commits with no tracker
id are listed too; a work order whose only naming commit is a merge prints no line; a conflict resolved by keeping one
side whole prints no merge line; where the job's branch is not a local branch the view prints as before with exit 0,
and after a squash merge with the branch kept it exits 2 on the default branch; a rename with changed lines prints
only `removed` or `renamed to`, and a mode-only change prints `added lines only`; the view does not check that a
forced-by commit holds only one file (the reviewer does); close refuses nothing by the view yet.

## [0.18.73] — the look's reach and report form, the scents brief block and the ground-line rule, the reply frame's files

Three work orders (BK72, BK73 and BK74) on three pull requests (#67, #66 and #68), built in the owner's fast running
mode. BK72 is step 4 of the smells work, BK74 is the next part of step 3, and BK73 is the first step of the reply
frame. Each work order had an architect look first, a two-pass review by an agent, fix rounds, and the whole suite as
CI runs it. Each closed, and passed close --merged, under the running mode with no override.

1. The look's reach and report form (BK72). `spend.sh record --kind architect --look-report` takes
   `--look-level R1|R2|R3|R4`, written as the look event's `reachLevel`; a level outside the list, or with no look
   report, is refused under the new gate id `spend:look-level`. The verdict list is six: restructure, redesign,
   refactor, method, accept, partial. `agents/architect.md` holds the reach method and the look report form, which
   apply only when the brief has a `Reach:` line. The report ends with exactly one findings table under the heading
   `Findings table`; `runtime/bakehouse_look.py` is its one parser. A `--look-findings` count that differs from the
   table is refused under `spend:look-report`. A report whose table does not read is recorded, and one line says the
   count was not checked. `bakehouse scents` prints each work order's earlier looks; `--json` has them under `looks`.
   The gate census goes from 102 to 103.
2. The reply frame's files (BK73). `runtime/reply-frame.json` is the frame's one definition: six parts in order
   (headline, body, boards, from you, lanes, question). A board is a file the project owns,
   `<records>/boards/<name>.md`; `runtime/bakehouse_board.py` is its one reader, and `templates/boards/` holds a
   README and two examples. `bakehouse board` lists the project's boards with their state, `bakehouse board <name>`
   prints one, and `bakehouse frame` prints the frame's parts and each board that is on. All three write nothing, and
   each takes `--json`. A board is on, paused until a date or a time that reads, or temporary. A pause with no readable
   date is a fault that is said, not a pause. No new gate id.
3. Scents hold each importer pair once, and print a bounded block (BK74). A block holds one importer scent per
   where/toward pair, with `from` naming the work orders it comes from; pairs under a ground folder print as one
   line. `bakehouse scents --brief [N] --task <id>` (or with paths) prints one block of at most N lines, 40 by
   default: the `Reach:` line, the `Scents:` lines, one `left out:` line that counts what was cut, and the
   `Earlier looks:` lines. The change job, the refactor job and the PM skill ask for that block pasted into a look's
   brief as it is.
4. The ground-line rule (BK74). A work order's `ground:` line is read by one rule: each path stands in double quotes
   (or backticks); a comma after a closing quote is dropped; text outside quotes is never a path. `ground_words()` is
   the one reader behind the door, `decision.py` and scents. When words were dropped, each prints one note with the
   count and the first five words, and scents' `--json` gains `groundDropped`. The door refuses a new work order whose
   line has text outside quotes, under the new gate id `door:ground-form`: exit 2, one gate-refused event, no route
   recorded. "New" means the work order has no door event on record: a work order in flight gets the note and its
   quoted paths are read. A line with no quoted path at all gives no ground, in flight too: the door prints the note,
   then stops and names the form. A replay (`--as-of`) refuses nothing and writes nothing. The gate census now reads
   `bakehouse_door.py` and goes from 103 to 104.

This release changes behaviour in two places. The door: the refusal `door:ground-form`, and a `ground:` line of bare
paths now reads as no ground (item 4). `spend.sh record`: a `--look-findings` count that differs from the report's
findings table is refused (item 1). No record format or hook changes.

Upgrading: before this release a line of bare paths (`ground: src/a.py src/b.py`) read as paths. Now it reads as no
ground, and the door stops on it until each path is in quotes. To list such lines first:
`grep -n 'ground:' <the tracker file> | grep -v '"'`.

Named limits, each logged: a look whose table does not read is said, not refused (smells step 5); setup writes no
default boards and the session start does not print the frame yet (the reply frame's next step); a ground folder
written with a trailing slash does not exclude the importers inside it (released behaviour, found during this work);
a folder ground gets no scent of its own; the door's seven other exits write no gate event and are pinned by count.

## [0.18.72] — smells step 3: bakehouse scents, the read-only scent script

Two work orders (BK70 and BK71) on two pull requests (#63 and #64), built in the owner's fast running mode. Together
they are step 3 of the smells work: a read-only script that reads a project's records and says where a look should
start. Each work order had a two-pass review by an agent, fix rounds, and the whole suite as CI runs it. Each closed,
and passed close --merged, under the running mode with no override.

1. `bakehouse scents [--json] [--task <id> | <path>...]` (BK70). It lists the scents a project's records give: rounds,
   fix-of-fix, outside-ground, layer-out, two-owners, upstream-named, pm-cause, serious-finding, importer, andon and
   look-did-not-settle, each from the record it reads, with its points and toward. It proposes a start reach from R1
   to R4 by the smells design's rule. It runs the door only as a replay (`--as-of`), and it writes nothing to the
   ledgers or the records.
2. The area and same-file (BK71). A work order's area takes in another work order's scent only when the scent sits
   on a file of its own in this ground (a finding's Site, an importer, outside-ground's files, an andon's path, a
   look's reach). Scents from asks and fix rounds, which sit on their work order's whole ground, no longer spread. A
   new smell, same-file, gives one here scent for a code file named in the ground lines of 3 or more troubled work
   orders. On this project's records, 48 work orders: area scents 8,664 to 2,609, and the proposed reach is R1 for 11
   work orders, from 1.

This release changes no gate, record format, hook or refusal. Named limits: area importer scents mostly repeat a work
order's own (logged); the rules for many-layers, saturated and named paths come in a later step, after the replay on
the other projects.

## [0.18.71] — smells step 2: write-once review records, fix-round and andon events, the look event

Three work orders (BK67, BK68 and BK69) on three pull requests (#59, #60 and #61), built in the owner's fast running
mode. Together they are step 2 of the smells work: the fix round, the andon and the architect look each leave a record
of their own. Each work order had a two-pass review by an agent, fix rounds, and the whole suite as CI runs it. Each
closed, and passed close --merged, under the running mode with no override.

1. Write-once review records (BK67, backlog 76). A review round's findings and mutations files are written once. A
   later round settles an earlier round's surviving mutant with a row in its own mutations file that carries
   `"settles": "<earlier mutations file>#<row id>"`. The check refuses a settles row that names no earlier round's
   file, no row in it, a row that did not survive, or a survivor another row also settles. The reviewer's stop check
   sends back a fix-round run that changed an earlier round's file. The register flags an earlier round's file edited
   after a later round's findings file was added, counting commits from `rounds.writeOnceFrom` (2026-12-22); a
   `git mv` into `history/` is not flagged, and local mode is not checked. This is the one change of behaviour in
   this release.
2. Fix-round and andon events (BK68). `decision.sh ask --fix-round N` also writes one `fix-round` event to the ops
   ledger (optional `--opener` and `--findings`). A new `decision.sh ask --andon <kind> --andon-path <file> --task
   <id>` writes one `andon` event, with whether the file is outside the work order's ground line. `decision.sh
   backfill-rounds` writes the events for past fix-round asks once. Five new gate ids; the gate census goes from 90 to
   95. `decision.rounds()` and its readers do not change.
3. The look event (BK69). `spend.sh record --kind architect` takes `--look-report`, `--look-area`, `--look-signs`,
   `--look-verdict` and `--look-findings`, and optionally `--look-reach` and `--look-read`. With them it keeps the
   look's report in the records as `looks/<look id>.md` and writes one `look` event; signs and verdicts come from
   closed lists. Without them it writes what it wrote before. Seven new gate ids; the gate census goes from 95 to 102.
   The door's looks() does not change.

Named limits: no check reads the fix-round, andon or look events yet; smells steps 3 and 6 will. Logged for later
(backlog 86 and 87): a looks file whose commit fails in records format 2 is not retried, and duplicate signs are kept
as given.

## [0.18.70] — always-run tests in fast mode, a reviewer's stop check of its own round, four small fixes

One work order (BK66) on one pull request (#57), from three reports by the first project that uses bakehouse, built
in the owner's fast running mode: the PM raised the door's normal to look-around, so an architect look came first.
Two engineer agents built it, then the PM; a two-pass review by an agent (P2 1, P3 2; 10 of 10 mutants killed); fix
round 1 by the PM; a blind review by the owner with one LOW; fix round 2 by the PM; the whole suite at the first fix
round; and the owner's review of fix round 2 with no findings. It closed, and passed close --merged, under the
running mode with no override.

1. Always-run tests in fast mode. A binding may list `alwaysRunTests`. When the running mode in force has
   engineer_tests touched, the change engineer's brief carries an `Always run` line, and the dispatch hook refuses a
   change engineer whose prompt or brief file has no line starting `Always run` that names every listed file as a
   whole path, written as the binding writes it (new gate `dispatch:always-run-tests`; the gate census goes from 89
   to 90). The refusal names the one form it reads, and names a brief file it could not read. Preflight checks the
   list's shape (check 2) and that each listed file exists (check 3). A binding with no list, or another running
   mode: nothing changes.
2. A reviewer's stop check reads only the findings and mutations files its own run wrote; files from earlier rounds
   are context. A first round's verdict and the register at close do not move.
3. Four small fixes: `mutate.py` refuses a `--record` that names a file; the reviewer agent picks find strings that
   occur once; change.md's agent-run line puts the work order id in the task slot; `spend.py` hints when `--kind` is
   a role name.

Named limit: the always-run check reads one form only. A list wrapped over several lines, bullets under the label,
"./" or an absolute path, and "Always-run" are refused; the refusal says how to write the line.

## [0.18.69] — the dispatch hook's checks (one test of a team dispatch, a personal review role, a slow locator)

One work order (BK64) on one pull request (#55), built in the owner's fast running mode: the door gave look-around,
so an architect look came first; it measured the slow-locator path and narrowed one fix to bound repositories. Two
engineer agents built it behind 126 pinned dispatch verdicts recorded before any edit, with no andon; a two-pass
review by an agent (P1 1, P2 2, P3 1); two fix rounds by the PM; the whole suite at merge; and a blind review by the
owner with one LOW, fixed before the merge. It closed, and passed close --merged, under the running mode with no
override.

1. The dispatch hook decides which lines a team dispatch must carry from one test, in place of three: the record
   folder refusal, the Stop line refusal, the Stop line note, the brief note and the setup-problem pass all read it.
   Every verdict, refusal and note is unchanged except item 2's case; 176 kinds of dispatch are pinned by tests.
2. A run-record role from the owner's personal role table, dispatched with no `Record folder:` line, is refused in
   any bound repository, including one whose binding demands no record, as its stop already demands its record. A
   repository with no binding is unchanged.
3. The hook asks git for top folders less often: the locator asks the records worktree's once, not twice, and the
   hook keeps its repository and installed-agents answers for one run. A reviewer with a `Record folder:` line makes
   7 `--show-toplevel` calls before its verdict, not 12 (13, not 18, with the records on their own branch). With a
   slow `--show-toplevel`, a reviewer in a project whose records are in the code tree gets its verdict inside the
   hook's 30 s run.

Named limits: with the records on their own branch, or with every git call slow, a reviewer dispatch on a slow
machine is still refused, because the locator's own lookup passes its 10 s limit. A dispatch from a repository with
no binding still gets no dispatch-line notes. Both are logged for later.

## [0.18.68] — four small fixes (the reviewer's Claim with predictions off, the door's route line last, the owner's review file from git, an extended last line)

One work order (BK63) on one pull request (#53), built in the owner's fast running mode: the door gave look-around,
so an architect look came first; it took a fifth fix (a slow locator) out of the work order because its fix is not
yet designed, and widened the ground for the others. An engineer agent built two of the four fixes and stopped on an
andon at the third (its stderr line failed a released test; the owner approved one edit to that test), and the PM
built the other two; a two-pass review by an agent (P2 3, P3 2); two fix rounds by the PM; the whole suite at merge;
and a blind review by the owner with one LOW and one NOTE, the LOW fixed before the merge. It closed, and passed
close --merged, under the running mode with no override.

1. With predictions off, the change job's reviewer brief has a running-mode line: the Claim is the work order's
   expected line (the moves it names and no others, every mustNotMove output unchanged, the evidence no longer
   showing the failure), and the scope check reads the engineer's result's first line in place of the prediction's.
   With predictions on, the brief is as before. The reviewer agent's file names the brief's Claim line, not "the
   predicted moves".
2. `bakehouse door` repeats its route as the last line, on stderr, when it printed `door: imports:` lines:
   `door: route <route>: <reasons>`. When a work order keeps a higher route, the line names the kept route with its
   note. Stdout, `--json` and the import refusal are unchanged.
3. The chain signals (the fix-of-fix, outside-ground and pm-cause triggers) read the owner's owner-blind-review.md
   from a run folder read from git, as they read the findings files, when the folder holds a findings file. The run
   folders, the round count and the close receipts are unchanged.
4. `bakehouse record ops` and `bakehouse sync` refuse an ops file whose committed last line, with no final newline,
   has been extended in place ("changed"). An ops file whose committed bytes end in a newline reads as before.

Named limits: an owner-blind-review.md in a subfolder with no findings file, or in a run folder with only that file, is
still read from the working tree only; a CRLF after a committed last line with no final newline reads as "changed".
Both are logged for later.

## [0.18.67] — five small fixes (the --waves route, the door's scan, mutate's warning, the sync line, a test helper)

One work order (BK62) on one pull request (#51), built in the owner's fast running mode: the door gave look-around,
so an architect look came first and its four edits went into the work order; an engineer agent built four of the five
fixes and stopped on an andon at the fifth (the brief's name for a test helper shadowed an inherited method), which
the PM finished; a two-pass review by an agent (P2 3, P3 2); two fix rounds by the PM; the whole suite at merge; and a
blind review by the owner with one NOTE, fixed before the merge. BK61's step-back triggers fired on both fix rounds.
It closed, and passed close --merged, under the running mode with no override.

1. `decision.sh ask --waves` prints a note on stderr when the question is asked: a decision that names waves approves
   only the over-ceiling close of each named wave, never a raise; a raise needs its own ask with `--approves <the
   option that names it>` and no `--waves`. `spend.sh wave raise`, refusing such a decision, now names the same route
   (its text up to "not a raise" is unchanged; the gate id is unchanged). The `--waves` help says it too.
2. `bakehouse door`'s import scan opens only regular files: a tracked FIFO or a link to `/dev/stdin` no longer blocks
   it. A `.py` that is not a regular file is listed as unread.
3. mutate.sh's slow-run warning names every route whose own estimate passes the limit, costliest first, and says how
   many load checks are still to come. With one route and no load checks, its text is as before.
4. `bakehouse sync` names `bakehouse record ops` only when record ops would commit the lines. When record ops would
   refuse the file (a committed line changed or removed, or a sealed line no commit holds), the line gives that
   reason instead, also when lines were only removed. The count is every line no commit holds, blank ones too; a
   committed last line with no final newline is no longer counted twice. record ops' refusal texts are unchanged.
5. A test file's helper is renamed so that a runner that ignores `load_tests` (pytest) runs it with no failures.

Named limit: a committed last line with no final newline can still be extended in place without a refusal from
record ops (as before; logged for later).

## [0.18.66] — a fix round on code an earlier round wrote, or a cause outside the code, needs a step-back first

One work order (BK61) on one pull request (#49), built in the owner's fast running mode: an architect look, an
engineer agent that stopped on an andon (the gate census read the new refusal's message as empty; no released test
was edited), the build finished by the PM, a two-pass review by an agent, three fix rounds by the PM, the whole suite
at merge, and a blind review by the owner with two LOW findings, fixed before the merge. It closed, and passed close
--merged, under the running mode with no override.

1. A fix-round ask (`decision.sh ask --task <id> --fix-round N`) gains three triggers. Each prints one line, and the
   ask is refused until `--stepped-back` is given, under the existing gate id `decision:stepped-back` (no new gate id):
   - `fix-of-fix`: a finding whose Origin is `this, round K` (K below the round asked) sits in code an earlier fix
     round of the same work order wrote;
   - `outside-ground`: the findings this work order caused (Origin `this`) name 2 or more files git tracks outside its
     `ground:` line;
   - `pm-cause`: the new flag `--pm-cause <decision id or commit>` says the finding came in with a PM decision or
     workaround; the ask event records it as `pmCause`.
2. The ask reads every findings round in the work order's run folders, at any depth (`findings.md`, each
   `findings-fix<N>.md`), and the owner's blind-review file `owner-blind-review.md` from the working tree. It works
   the same whether a round is built by an agent or by the PM by hand.
3. Unchanged: every refusal and trigger line that fired before reads word for word as before; an ask with no chain
   signal, or whose records cannot be read, behaves as before.
4. Docs: the reviewer's Origin line names the round (`this, round N`); each fix round's commits name the round; the PM
   writes the owner's blind-review findings to `owner-blind-review.md` in the reviewer's finding shape;
   PROJECT-TEAM.md's trigger table and gate row, the PM skill and TOOLS.md name the three triggers.

Named limits: the owner's blind-review file is not read from git (a run folder read only from another branch gives
none); a second engineer andon is not a signal, because no andon is recorded where a tool can count it.

## [0.18.65] — a reviewer dispatched with no Record folder line is refused

One work order (BK60) on one pull request (#47), built in the owner's fast running mode: an architect look, an
engineer agent that stopped on an andon (the owner ruled on the released tests it moved), the build finished by the
PM, a two-pass review by an agent, two fix rounds by the PM, the whole suite at merge, and a blind review by the owner
with two LOW findings, fixed before the merge. It closed, and passed close --merged, under the running mode with no
override.

1. A reviewer (a role with `run_record`) dispatched with no line labelled as a record folder is refused at dispatch,
   with the gate id `dispatch:record-folder`, where the stop would check its record: a binding the owner owns, or one
   that names a reviews folder, whose run folders resolve. The refusal names the line to add,
   `Record folder: ~/<path>/`, and where the folder goes (the reviews folder, or the records runs/ folder). Before,
   such a dispatch went ahead and its stop checked the session's own checkout, the wrong repository for a review run in
   a lane clone.
2. Unchanged: a reviewer with a one-line full-path line; any dispatch from a repository with no binding, or whose
   binding demands no record; plain agent types; change engineers (they keep their own fallback).
3. The stop and the refusal read one rule for when a record is demanded (record_demanded) and where it can be read
   (record_place); the stop's behaviour is unchanged.
4. PROJECT-TEAM.md says so, in "The record folder line" and the gate table.

Named limits: a personal-table review role with no line is still not refused outside a binding that demands a record,
though its stop checks the session's checkout; a reviewer dispatch with a line makes several project-locator calls,
so a very slow locator can run out the hook's 30 s budget.

## [0.18.64] — two messages and one warning (a lane review's record folder, ops lines no commit holds)

Two work orders (BK58, BK59) on two pull requests (#44, #45), built in the owner's fast running mode: for each, an
engineer agent, a two-pass review by an agent, a fix round by the PM, the whole suite at merge, and a blind review by
the owner with one LOW finding, fixed before the merge. Both closed, and passed close --merged, under the running mode
with no override.

1. A reviewer that stops with no run record, and whose dispatch decided no record folder, is told where to write it:
   in tree mode, the run folder in the checkout, named as a full path. It is also told why no folder was decided: the
   dispatch prompt had no one-line full-path `Record folder:` line, or it had one but the dispatch has no record of
   deciding it. A reviewer that worked in another clone (a lane clone) is told not to copy its record into this
   checkout, but to leave it in its clone and say where. In records mode, the message adds that a lane names this
   records runs/ folder on that line too. A message for a decided folder is unchanged.
2. A `Record folder:` line whose path is on the next line is refused, as before; the refusal now says the full path
   goes on the same line as the label. PROJECT-TEAM.md's "Lanes" says a lane review's dispatch prompt carries that line.
3. `bakehouse sync` names this writer's ops lines that no commit holds, after its result line (a failed one too), with
   `bakehouse record ops` as the command that commits them. A sync moves commits only, so before, those lines stayed on
   a machine with no word said. Exit codes and every other output are unchanged; records format 1 prints nothing new.
   GETTING-STARTED.md gains "Leaving a machine" (`bakehouse record ops`, then `bakehouse sync`), and its two lines that
   said sync prints no `bakehouse sync:` line now give the line it prints.

Named limits: the sync line names `bakehouse record ops` even while sealed lines are loose, which that command
refuses with its own reason; a committed ops file with no final newline counts one line more.

## [0.18.63] — four small fixes (the fallback's model, a binding's spend kinds, a slow mutation route, a CI flake's cause)

One work order (BK57) on one pull request (#42), built in the owner's fast running mode: the door's look-around route
(an architect look first), an engineer agent, a two-pass review by an agent, a fix round by the PM, the whole suite at
merge, and a blind review by the owner with no findings. It closed, and passed close --merged, under the running mode
with no override.

1. A role's fallback (a review role that falls to general-purpose, or an agent no table lists) takes the first text
   model in the owner's table, then the shipped one, the `<job>:<role>` key first in each. Before, the owner's first
   entry was taken whole, so an entry with no model, a model that is not text, or an empty entry `{}` hid the shipped
   model and the agent ran with none. A binding entry that applies still sets its own fields over it (0.18.62).
2. A role key in a project's binding `roles` is a spend kind for that project, so `spend.sh record --kind <role>`
   records a project's own agent under its role. A key with a job part (`review:reader`) gives the part after its
   last colon (`reader`). An unknown kind still exits 2 with argparse's text; `agent` stays refused for new records;
   the "one of" hints name the binding's roles too. In a folder with no team, an unknown kind is now refused by the
   project check (exit 1) first; nothing is written either way.
3. mutate.sh: a control that fails names its exit code, and one that timed out says "timed out". When the controls'
   time, counted over the probes and mutants still to run, passes 600 seconds (an agent's tool-call limit), one
   warning on stderr names the route, the estimate and the fixes (run it in the background, or set the route's entry
   `command` and `timeout` in the binding's mutation.tests); the run goes on.
4. A git command that fails in the test helper Scratch raises with git's own error, so a CI failure there names its
   cause.

Named limit: the slow-run warning names the costliest route only, and does not count the `loads` checks.

## [0.18.62] — a project's binding sets a role's model and prompt_append

One work order (BK56) on one pull request (#40), built in the owner's fast running mode: an architect look before the
build and the owner's ruling on it, an engineer agent, a two-pass review by an agent, a fix round with a recheck by
an agent, a blind review by the owner fixed in a second round, the owner's re-check, and the whole suite at merge. It
closed, and passed close --merged, under the running mode with no override.

1. A project's binding `roles` entry sets the dispatched role's model and prompt_append, as the owner's own table
   does, so a project can run a role on its own model without editing the shipped table. The entry takes the table
   form, `"architect": {"providers": ["bakehouse:architect"], "model": "fable"}`, or names only a model,
   `"architect": {"model": "fable"}`. Each field is read on its own: non-empty text in the binding wins over the
   owner's table and the shipped table; otherwise the next table's value is used. A binding prompt_append replaces
   the table's one.
2. The owner's ruling decides when a binding entry applies: only when its own provider is the agent that runs, or
   when it names no providers (no `providers`, or an empty list). An entry whose providers are all not installed sets
   nothing; a `providers` that is not a list, for example a string, sets nothing. One function applies this on a
   `role:` dispatch, on its fallback agent, and on a plain dispatch.
3. A role's fallback agent (a review role that falls to general-purpose, or an agent no table lists) starts from the
   owner's table's entry, else the shipped table's, and a binding entry that applies sets its own fields over it.
4. A plain dispatch by agent name takes a binding entry only for an agent the owner's table or the shipped table
   lists, and only the binding's entry under that same role name. Who dispatched it does not matter.
5. Unchanged: the run record, the nested model ceiling, the prediction marker, the `dispatch:role-table` refusal, the
   `[model-approved]` override, and every dispatch whose binding has no entry for the role.

A repository's binding is a file in that repository, so its prompt_append adds text to the prompt of every agent
dispatched there, in a cloned or another party's repository too.

Named limits: a plain dispatch of an agent that only the binding lists takes nothing from the binding; a binding
`change:engineer` entry does not reach a plain `bakehouse:engineer` dispatch, whose table key is `engineer`.

## [0.18.61] — the step-back fires from a work order's real rounds; the door checks the ground against the import graph

Two work orders (BK54, BK55) on one pull request (#38), built in the owner's fast running mode: an engineer agent, a
two-pass review by an agent, two fix rounds by the engineer with the owner's two rulings between them, two blind
re-checks by agents, a blind review by the owner fixed properly by the PM, and the whole suite at merge. Each closed,
and passed close --merged, under the running mode with no override.

1. One round count for a work order, read by the door and by `decision.sh ask` (BK54). It is the highest of: the
   asks' fixRound; the review folder names (`findings-fixN.md` counts N, `review-rN/` counts N-1); and engineer runs
   that come after a review of the same step. Spend rows name no step, so a work order with more than one step folder
   (a refactor) counts its rounds from its asks and folder names only; a one-step change job counts as before. So the
   re-check and step-back triggers fire even when no ask passes `--fix-round`; on a plain ask they print and are
   recorded, refuse nothing, and say no flag is needed.
2. The step-back round is a decision-config setting, `stepBackRound`, default 3; a project's own decision config can
   set it (BK54).
3. The door checks a work order's ground against the Python import graph (BK55). For each ground `.py` file it scans
   the binding's code roots with `ast` and lists the files that import it. A module is named from the repository root
   and from every folder down to its code root; a package's `__init__` gets its submodules' importers; extensionless
   scripts with a Python shebang are scanned. With `--task`, an importer outside the ground and not on the work
   order's `not touched: "<path>": <why>` line (read from the same tracker copy as the ground line) makes the door
   print it, record no route and exit 2. Without `--task`, or on a replay (`--as-of`), the importers are named and
   nothing is refused; with no importer outside the ground the output is as before.

Named limits: an unreadable file is named under `--task`, not refused; a ground file outside every code root can give
a false refusal, cleared by a `not touched:` line; with a code root of `.`, a src-layout name is not seen; spend rows
recorded late or out of order can miscount a round.

## [0.18.60] — local-mode receipt closes checked; receipts by file; every receipt part shape-checked; a no-Stop-line note

Four work orders (BK49, BK50, BK51, BK53) on one pull request (#36), built in the owner's fast running mode: an
engineer agent, a two-pass review by an agent, an architect's check of one finding, two fix rounds built by the PM, a
blind review by an agent, and the whole suite at merge. Each closed, and passed close --merged, under the running mode
with no override.

1. In runs mode "local", a hand-written close with a receipt is caught (BK49). records-check judges a close with a
   receipt by every check its files still allow: a note with no sha256 reads `hash-mismatch`; the files close hashes,
   and the step folders, come from the work order's folders still on disk, whatever the receipt lists, so a note that
   leaves one out reads `hash-mismatch`; a hashed file outside the work order's folders, or under a receipt step whose
   name does not fit the step form, reads `not-its-record`; each carried file that still exists is hashed again and
   checked by predict-gate's own check. A file that is gone is skipped, so a folder deleted after a real close is no
   mismatch. Tree and records mode are unchanged.
2. A close's receipt reaches `ops-event.sh` in a temporary file (`OPS_RECEIPT_FILE`), not one environment string, so a
   receipt larger than Linux's 131,072-byte cap is recorded (BK50). The file is removed after the write. A receipt
   that cannot be written, or that UTF-8 cannot hold, is refused with `cannot write the close receipt` and its cause.
3. Every inner part of a receipt is shape-checked: `findings`, `ground`, `drivers`, `kill` and `flags`, as their
   readers read them (BK51). A malformed part makes the close `not-its-record`, and every reader then reads the folders
   as for a close with none, never a traceback.
4. A team dispatch that carries no Stop line and is not refused now gets a note saying it has no limit (BK53).

Named limits, logged and not in this release: in local mode, a correctly named step folder that is gone, and a file
absent from a folder still there (deleted after a real close, or never made), cannot be proved; the proper fix is
checking close's own ledger commit (BACKLOG item).

## [0.18.59] — a team dispatch with no Stop line is refused; three stop-line fixes

One work order (BK52) on one pull request (#34), built in the owner's fast running mode: an architect's look first
(the door's route was look-around), an engineer agent, a two-pass review by an agent, two fix rounds built by the PM,
a blind review by the owner, and the whole suite at merge. It closed, and passed close --merged, under the running
mode with no override.

1. A team dispatch with no Stop line is refused (new gate `dispatch:stop-line`). A `role:` dispatch, or an agent a
   role table lists, from a repository with a binding, whose prompt names a brief file, a `Work order` line or a
   `Record folder` line, and has no `Stop line:` the stop-line hook can read, is denied before the agent starts. An
   unreadable line (`Stop line: 1.5k`) is denied too. The reason shows the form `Stop line: 90,000` and says a line
   only in a brief file is not read. Every other dispatch is unchanged. The brief templates in commands/change.md
   and commands/refactor.md now carry a `Stop line:` line.
2. The stop-line hook never takes a meta or tool-result record for the dispatch prompt: `prompt_at` skips a record
   with `"isMeta": true` or a `toolUseResult` key.
3. The dispatch note's start-load fallback: with no measured start-up for the role, the note uses the median over
   every measured agent in the project's spend ledger; with none, 32,600, now named as measured on 2026-12-03.
4. Stop-line marks no longer pile up: at an agent's final stop, marks older than 7 days are swept. An agent keeps its
   own fresh marks, so a resumed agent still gets one notice and one closing commit.

Named limit, logged and not in this release: a team dispatch whose brief is written into the prompt, with none of
those three lines and no Stop line, still goes ahead with no note (BACKLOG item, from the owner's blind review).

## [0.18.58] — close writes a receipt; run folders kept only on disk; receipts for older closes; the door's fix-round count in bakehouse

Three work orders on two branches and two pull requests (#31: BK46; #32: BK47 and BK48). BK47 and BK48 were built in
the owner's fast running mode by an engineer agent, from blueprint patches offered by a project that uses bakehouse,
after an architect's look; then a two-pass review by an agent, fix rounds, a blind review by the owner and a
docs-only round, and the whole suite at merge. BK46 was built by the PM, with a review by an agent and a blind review
by the owner, neither with findings. All three closed, and passed close --merged, under the running mode with no
override.

1. Close writes a receipt (BK47). `predict-gate.sh close` writes, on its `work-order-closed` event, a `receipt`: what
   later readers need from the record, read once at close (folders, steps, jobs, flags, the measured time, baselines,
   kill, findings, ground, drivers). It holds no file contents. The door and ground, health-signal and driver-signal
   judge a closed work order from its receipt in every mode. records-check does so in local mode only; in tree and
   records mode it judges each close from its folders as before, so a changed file is still `hash-mismatch`. A close
   event whose receipt is not one close writes reads `not-its-record`.
2. Run folders kept only on disk (BK47). A binding may say `"runs": "local"`: the run folders live in the checkout,
   ignored by git. Preflight check 3 fails when git does not ignore the folder or holds a file under it. Close refuses
   a record whose prediction is not sealed, and after a close the work order's folders may be deleted with no
   bakehouse check failing. `records-check --deletable` lists such folders and deletes nothing; outside local mode it
   is bad input.
3. Receipts for older closes (BK48). `records-check --backfill-receipts` lists, per work order, the receipt close
   would have written for a close made before receipts, or why it skips one (a hand-written close, a close that is
   not its record, a close judged `hash-mismatch`). With `--write` it writes each on a new `close-receipt` event. A
   second `--write` writes nothing. Close's own output is unchanged.
4. The door counts a fix round of 3, not 2, as trouble in bakehouse's own repository (BK46): a project setting in
   `.team/decision-config.json`. The default of 2 for every other project does not change. In bakehouse it cut the
   door's look-around routes from 89 of 253 files to 41.

Named limits, logged as work orders and not in this release: in local mode a hand-written close event with a
well-shaped receipt is trusted (BK49); the receipt reaches `ops-event.sh` in one environment variable, which Linux caps
at 131,072 bytes (BK50; the largest receipt measured is about 61 KB); a receipt's inner parts are not checked, so a
malformed one makes a reader fail with a traceback (BK51).

## [0.18.57] — stop lines hold on every dispatch; tools find a Python 3.10 or later; spend orders, built before the door, migration advice

Seven work orders on two branches and two pull requests (#28: BK30, BK31, BK35 and Backlog 33; #29: BK42 to BK45).
Built in the owner's fast running mode by engineer agents, each batch with a two-pass review by an agent, fix rounds,
a blind review by the owner, and the whole suite at merge. All seven closed, and passed close --merged, under the
running mode with no override.

1. Stop lines hold on every dispatch (BK42). The stop-line hook, and the agent-roles hook's prompt reader, find an
   agent's dispatch prompt even when its transcript opens with other records (the harness's forwarded queued
   messages), which made 2 of 5 dispatches on 15 December run with no stop line. A parent's later message is read
   whether it arrives as a user record or as a queued_command attachment, from the coordinator only, so a raise or
   lower of the line is applied too. An unreadable transcript still lets the call through.
2. A tool finds a Python 3.10 or later (BK43). Where the first `python3` on PATH is older (macOS's 3.9), the wrappers
   look on: `python3.14` down to `python3.10` on PATH, then `/opt/homebrew/bin/python3` and `/usr/local/bin/python3`,
   and run the first 3.10 or later; `bakehouse` re-runs itself under it. With none found, one line names every Python
   tried. Hooks, and the ledger writers they start, still run the first `python3` as found.
3. `spend.sh orders` (BK30): a fix round the PM opened itself raises its order's fix round, and never creates, dates
   or sorts an order; rows the harness did not measure are left out of the totals and shown as "not measured";
   `orders --since` and `report --since` take only a real YYYY-MM-DD date.
4. Built before the door (BK31, BK45): `bakehouse door --task <id>` names the work order's commits made before its
   first door event, leaving out tracker-only commits and commits already on the local or remote default branch. It
   refuses nothing. The change command and the PM skill say a round the PM builds itself starts with the door, is
   built by the PM only on a fast route, and, with predictions on, seals its prediction before the first code edit.
5. The records migration's advice (BK35, BK44): its refusals name `bakehouse record ops` for the ops ledger and
   `bakehouse record ledgers` for the other ledgers, so following them never commits a loose sealed line without its
   trailer; any other file gets a git line with each name, and the records path, quoted once.
6. docs/PROJECT-TEAM.md says how care dials are named: every dial has fast and normal; its top step is named for the
   care it adds, look-around for the door and full for the running mode (Backlog 33).

Not in this release: a meta user record before an agent's prompt (BACKLOG 39, never seen in 190 transcripts).

## [0.18.56] — a seal is refused in fast mode; the altitude trigger counts an architect run in fast mode

Work orders BK40 and BK41, on one branch and one pull request. Built in the owner's fast running mode by the PM: a
two-pass review by an agent, two fix rounds by the PM, two blind reviews by the owner, the whole suite at merge. Both
closed, and passed close --merged, under the running mode with no override: the first work orders to do so.

1. Under a running mode with predictions off, `predict-gate.sh seal` and `seal-code` refuse before sealing or
   committing anything (BK40). The refusal names the mode, its decision and the ways out of a work order whose
   prediction is already sealed: the owner sets a mode with predictions on, or the prediction is retired. It is
   recorded as one gate-refused event under the new gate id `predict-gate:seal-mode-off`. With predictions on, or a
   mode not in force, both are as in 0.18.55. A project's own seal hook can now be retired.
2. The altitude trigger counts an architect run recorded in fast mode (BK41). A work order opens at its first sealed
   event, or, when it has none, at its first door event. Opened at the door, a run counts only after an earlier
   altitude ask on the task, so the route's own opening architect check does not pass the first one. `ops-event.sh`
   refuses `OPS_TS` on a door event. The trigger still does not judge an option by its words.

Not in this release: `spend.sh orders` choices (BK30); the checks an engineer's dispatch runs when the PM builds a
change itself (BK31); the records migration's hand step (BK35).

## [0.18.55] — bakehouse reads the project's running mode itself

Work order BK39. Built in the owner's fast running mode: an engineer agent, a two-pass review by an agent, two fix
rounds by the PM, a blind review by the owner, the whole suite at merge.

1. `bakehouse mode set <fast|normal|full> --decision <id>` and `bakehouse mode show`. The mode lives in the records
   folder's modes/. It counts only when its decision was asked with `--approves`, its approving option names that
   mode and no other, the owner's latest answer chose it, and it was not reversed. This is checked on every read, so
   a hand-written mode file lowers nothing; a mode that cannot be read is not in force, and every gate keeps its
   level.
2. Under a mode with predictions off, `predict-gate.sh close` passes a record with no prediction without the owner's
   override. Its work-order-closed event records the skip (the mode and its decision) and hashes the record's
   top-level files, so `close --merged` passes too. Every other refusal stands. A top-level record file with a space
   in its name is refused at close, because --merged cannot read it back.
3. The engineer is given one rule: under predictions off, agent-roles adds no prediction rule to the dispatch and its
   stop check asks for none.
4. Each door event names the running mode and its decision. records-check does not flag a record closed under the
   mode, and still checks its hashes. Session start prints the mode in one line.
5. The floor is never a dial: the door, the decision ledger, spend waves, stop lines, a reviewer before merge, the
   whole suite at merge, no push. A project's own profile (.team/run-modes.json) may lower fast only, never normal or
   full below the stock profile.

Unchanged: with no mode set, or with predictions on, every close refusal, every --merged refusal and every
agent-roles check behave as in 0.18.54.

Not in this release: refusing a seal under predictions off (BK40); `spend.sh orders` choices (BK30); the checks an
engineer's dispatch runs when the PM builds a change itself (BK31); the records migration's hand step (BK35).

## [0.18.54] — the brief check counts common must-not wordings; the parallel test runner's print lock holds on Linux

Work orders BK36 and BK38, on one branch and one pull request. Built in the owner's fast running mode by the PM: a
two-pass review by an agent, two fix rounds by the PM, a blind review by the owner, the whole suite at merge.

1. The dispatch brief check counts a must-not line however it is usually worded (BK36). Besides "must not" and
   mustNotMove, a rule line that opens with No, Do not, Don't or Never and an action the agent must not take now
   counts: "No push, merge, agents or AI calls", "1. Do not commit.", "Never push to main.", "Do not change the
   tests.". After No, the action must read as a rule, so "No agent reviewed it." and "No changes needed." still get
   the warning. The check still only warns; it never refuses or changes a dispatch.
2. `tools/run-tests.sh -j` prints each test file's output whole on Linux too (BK38). Its print lock was a folder made
   by the mkdir command. On the current GitHub Linux runners, mkdir is uutils coreutils 0.10.0, which can let more
   than one caller in when several race (191 of 1,200 six-way races). The lock is now a file bash creates with
   noclobber, an exclusive create (0 of 1,200 races; the parallel-runner test 0 of 200 runs, from 35 of 200).

Not in this release: `spend.sh orders` choices (BK30); the checks an engineer's dispatch runs when the PM builds a
change itself (BK31); the records migration's hand step (BK35).

## [0.18.53] — a release-only or tracker-only change skips the test suite; a release takes its proof from CI

Work order BK37. Built in the owner's fast running mode: an architect check first; an engineer; a two-pass review;
two fix rounds by the PM; blind reviews by an agent and by the owner; the whole suite at merge; a live proof on a
tracker-only pull request.

1. `tools/ci-changed-only.sh` decides whether the test suite must run for a commit. It says "skip" only when every
   changed file is exactly docs/TRACKER.md, CHANGELOG.md or .claude-plugin/plugin.json, and for plugin.json only when
   its version is the one key that changed. A failed read, an empty list or any other path runs the suite.
2. CI's tests job runs that rule as the base commit holds it, so editing the rule alone cannot skip the suite. The job
   always runs and skips only its test step, so the required check "Tests (ubuntu-latest)" still reports a pass. A
   tracker-only pull request now passes every check in under a minute.
3. A test fails when any test file reads this repository's own copies of those three files, so a change the suite
   skips for can never break a test.
4. A release no longer runs the suite on the owner's machine. Its proof is CI's: each code pull request's run on
   Ubuntu and macOS, on a main that takes pull requests only, up to date with main, by merge commit only. The done
   lines of the work orders a release ships are commits in its release pull request.

Known in this release: `tools/run-tests.sh -j` once printed two test files' output interleaved on Linux CI (BK38).
Not in this release: `spend.sh orders` choices (BK30); the checks an engineer's dispatch runs when the PM builds a
change itself (BK31); the records migration's hand step (BK35); the brief check's must-not wording (BK36); BK38.

## [0.18.52] — the PM's remaining hand-typed records commits are commands, briefs are checked at dispatch, and the suite runs four test files at once

Work orders BK32 and BK33, and BK34 for the way this release is published. Built in the owner's fast running mode:
an architect check first for BK33 and BK34; an engineer; a two-pass review; fix rounds by the PM; the owner's blind
reviews; the whole suite at merge.

1. `bakehouse record ops` commits this writer's ops ledger file by name, under the writer lock, and fails out loud.
   It refuses (exit 1) while the file holds a sealed, revised or retired line that its last commit does not hold, or
   changes or removes a line its last commit holds. The change and refactor close steps run it.
2. `bakehouse record register` commits the health register the binding names (`registers/health.json` by default),
   and in records format 1 also `registers/records.json`; nothing to commit is exit 0. The health command's steps 7
   and 9 and the refactor command's register commits run it.
3. At a dispatch of bakehouse's own agents, the agent-roles hook adds one warning line, never a refusal, when the
   brief still holds a template placeholder, a home path or a user name, a versioned plugin path, or has no must-not
   line.
4. 19 prompt sentences whose job a tool already does now point to that tool, keeping when and why; their rule
   register entries moved with them.
5. docs/TOOLS.md names both new commands; it and the PM skill say `bakehouse record ledgers` commits the driver
   register the binding names (`registers/drivers.json` by default).
6. `tools/run-tests.sh -j N` runs N test files at once, each with its own HOME, git config, temp folder and machine
   folder, and prints each file's output whole. The suite gate runs `-j 4` under the heavy-run lock: the merge suite
   took 22 minutes, where one file at a time took 56. With no `-j` it runs one file at a time, as before.
7. bakehouse's own commits of the ops ledger no longer carry a sealed, revised or retired line without its
   Sealed-line trailer (BK33). After a failed seal anchor, the next close, seal, revise, retire or seal-code commit
   adds one Sealed-line trailer per such line, and the sealed work order's close counts the seal as committed.
   `bakehouse record ops` refuses a loose line through the same function. A commit of the ledger made by hand still
   carries none, so PREDICT-GATE.md now says never to make one; the records migration's printed hand step is BK35.
8. A release is published by the owner's merge of its release pull request (BK34): once every check on main passes,
   CI tags the merge commit and publishes the GitHub Release from this file. Nothing pushes main.

Known in this release: on macOS, `tools/run-tests.sh` makes each test file's folders under the system temp folder,
not under TMPDIR.
Not in this release: `spend.sh orders` choices (BK30); the checks an engineer's dispatch runs when the PM builds a
change itself (BK31); the records migration's hand step committing a loose sealed line (BK35).
