---
description: "Make the current repo's tool do something new, or fix a defect, from one work order — preflight, the work order as the decision, then one engineer step behind the binding's predicted-moves gates, a reviewer the PM dispatches, a fix round and one pull request. The engineer writes every expected output move before its first edit; any move not predicted stops the job. Every repo fact comes from the repo's binding and the work order. Usage: /bakehouse:change <work-order id> [--dry-run [--from <file>]], where the id is the tracker item that holds the work order. Trigger phrases: \"make the change in <id>\", \"run work order <id>\", the owner approving a work order."
harness: claude-code
---

# bakehouse — Change

The `change` job for *this* repo, on one work order. You are the PM. Agents do the reviewing. An engineer agent
builds, except on a work order the door routes fast with a small change and no new mechanism, where the PM may
build it itself (step 6); the result line says who built it. The owner takes every decision.

A change makes the tool do something new, or fixes a defect. Its behaviour changes on purpose. So its
gate is **predicted moves**: the engineer writes every expected output move before its first edit,
and any move it did not predict stops the job. A restructure that changes no output is not a change;
it is `/bakehouse:refactor`.

**The work order is the decision.** It lives in the repo's tracker item. Someone wrote it before this
job starts: the owner, or a repo procedure that found the tool must change. Its eight fields are
below. This job never invents a field. If a field is missing, stop and name it.

**Facts come from the binding and the work order.** Every repo path, command, gate, branch form,
tracker, record folder and owner rule comes from the repo's binding, `.team/binding.json`,
from the repo files its pointers name, or from the tracker item. Never use a path, command, gate or
figure from anywhere else. A copied fact would bind every repo to the one it came from. If a step
needs a fact that none of these gives, stop and name the missing field.

**Dispatch and the owner's go.** Inside an approved work order and within its wave's ceiling, the PM
dispatches the agents the route calls for, stating each cost in one line. The owner's go is needed for more
than one agent at once, for a dispatch that could pass the ceiling, and for agents outside an approved work
order beyond one bounded task. A work order is approved by the owner's go on it at step 4.3, on every route.
In unattended mode, the PM skill's "When the owner is away" section governs, with a headroom check before each
dispatch.

## The work order

Eight fields, each written in the tracker item as its name followed by a colon (`need:` and so on).

| Field | Holds | Used in |
|---|---|---|
| `id` | the tracker id; it must equal this job's argument | everything |
| `need` | one sentence: what the tool must do that it does not do now | the engineer brief, the pull request |
| `evidence` | where the failure shows: document, page, table, run, output, count | the engineer brief; the reviewer re-runs it |
| `layer` | the owning layer the requester's root-cause check found | the engineer brief: the fix goes there |
| `gates` | gate ids from the repo's gate list that prove the change; never a copied command | the engineer and reviewer briefs, resolved through the binding |
| `expected` | the moves the requester expects; the prediction must cover each one | the prediction check (step 6) |
| `mustNotMove` | outputs that must stay byte-identical | the prediction check, the gates |
| `decided` | who decided the tool must change, as a role, and the date | the engineer brief, the pull request |

Beside the eight fields, the item carries a **`branch:` line**: the branch the change is made on.
Whoever writes the work order may write it; a repo procedure that writes a work order during its own
work names its own working branch there. If the item has no `branch:` line, the job writes one when
it opens its own branch (step 5). The job works only on the branch that line names. It never opens a
second branch for the same item, and it never copies a work order from one branch to another.

The item carries a **`ground:` line**: the files or folders the change is expected to touch, written
before any edit, as quoted paths from the repository root with spaces between. If it has none, the PM
writes it in step 4, before the door (step 4.3), which stops without one. It stays as written: where the change really went is in git.

Beside them, too, the item carries a **`serves:` line**: the outcome this change moves for the
owner, in the owner's own terms, with a count of the in-scope items it reaches. "In scope" is what
the owner needs now; where the repo's gate list has a scope gate, that gate says how to count. A
slice or a sample the work was framed on is counted the same way. Whoever writes the work order
writes this line; the job never fills it.

**A new work order's id comes from `bakehouse reserve`** when the binding has `tracker.reserve` and the
records are in format 2 (bakehouse `docs/PROJECT-TEAM.md`, "Work-order ids reserved before
use"). Whoever writes the work order runs it before writing the tracker row, and writes the id it
prints. The id must be reserved first: preflight (step 1) fails an id above the floor with no
reservation, naming `bakehouse reserve`.

The job writes back to the same item, on that branch: `BASE`, the record folder, the prediction file,
the owner's go on the prediction, each gate's result, the commits and the pull request. The item is
the job's re-entry state.

## Words used below

- **`{root}`**: the repo root, `git rev-parse --show-toplevel`. Stay in it. Run every git command
  in the records folder as `git -C {records} …`; never `cd` away from the repo.
- **`{records}`**: the project's records folder, where the ops ledger and the other team records
  live: `bakehouse run locator.py records`.
- **The binding**: `{root}/.team/binding.json`, or, for a repo another party owns, the one in its
  sidecar folder: `bakehouse run locator.py binding` prints its path.
- **The default branch**: run `git fetch` first. Then `git rev-parse --abbrev-ref origin/HEAD` gives
  `origin/<default>`. Every "merged" and every "on the default branch" below means on
  `origin/<default>`, never a local branch, as `bakehouse run predict-gate.sh close --merged` reads it from `origin/HEAD`. If `origin/HEAD` is not set, ask the owner which branch
  pull requests go into. In a repository with no remote there is no `origin/<default>`: the default
  branch is the local one the owner names (for example `main`), and `bakehouse run predict-gate.sh close --merged`
  reads only `HEAD`, so it runs on that branch after the local merge.
- **The tracker item**: the lines in `<binding.tracker.file>` that carry `{id}`, where `{id}` matches
  `binding.tracker.id`. An item may span a register row and a section under its own heading; read
  every place that carries `{id}` and a field label. Until its branch merges, the item may exist
  only on that branch. To find it on any ref: `git for-each-ref --format='%(refname)' refs/heads
  refs/remotes`, then `git grep -n -E '<{id} as a whole word>' <ref> -- <binding.tracker.file>` per
  ref.
- **The job's branch**: the branch the item's `branch:` line names.
- **One step.** A change is one work step on one branch, so `{n}` is `1`. Work that needs more than
  one step is more than one work order.
- **`{route}`**: the care level the work order takes: the route recorded at step 4.3 (fast, normal or
  look-around), or normal once it rose from fast (step 6.2, step 8).
- **`BASE`**: the commit the change starts from. On a branch the job opens, it is the head of
  `origin/<default>` when the branch is opened. On a branch the job did not open, it is that
  branch's head when step 5 runs. Record it in the item; never recompute it.
- **A pointer** (`file#key` or `file#key.id`): open `file` in the repo root. `file#key` means the
  whole list under the top-level `key`. `file#key.id` means the one item under `key` whose `id` is
  `id`. Each gate item gives its `id`, `command`, `pass` and, if present, `when` and `per`. A gate
  whose `command` is prose, not a command, is a **prose gate**; preflight lists them (check 4).
- **The job's gate list**: `binding.gates.predictedMoves.gates`, resolved. Every gate in it passes,
  each under its own `when`. The work order's `gates` names the ones that prove the need; each must
  be in this list.
- **Placeholders.** `{root}`; `{id}`; `{n}` (`1`); `{date}` (fixed once, when step 5 runs,
  as `YYYY-MM-DD`; never refilled on a later day); `{name}` (a short name the PM chooses when it
  opens the branch). Leave every `<…>` in a repo-held command for the agent that runs it; the
  reviewer checks it was filled.
- **The record folder**: `<binding.reviews>` + `<binding.reviewName>`, filled with the fixed
  `{date}`, in tree mode; `runs/` + `<binding.reviewName>` in `{records}`, in records mode.
  The binding's `runs` names the mode: `"records"` keeps the run folders on the records branch, `"tree"`
  in the code tree; with no `runs`, a binding that names `reviews` is in tree mode, any other in records
  mode.
  Defaults when the binding omits them: `reviewName` is `{date}-{id}-step{n}-review`; `reviews`, in
  tree mode, is `axis/runs/`. The folder sits directly under `reviews`: the role hook sends a
  reviewer back once if no new file appears in a folder there. To find an existing folder, match
  `reviewName` with `*` for `{date}`.
  A brief names it on its `Record folder:` line as a full path, `{root}/` + the folder, in `~/`
  form: the role hook decides the folder at dispatch and refuses a relative line.
  In records mode that full path is `{records}/runs/` + the folder's name.
  In a change job `{n}` is 1: close finds a work order's record folder by that name alone, so one
  tracker id has one record folder, and a second piece of work that needs its own record gets its own
  id. The role hook refuses a change engineer's dispatch whose `Record folder:` does not match it.
  The line holds the path only (backticks or quotes may wrap it, and a path with a space needs them);
  notes go on the next line: the hook refuses any text after the path.
  A dispatch prompt that points at a brief file names it on a line of its own, `Brief: <full path>`
  (the path starts `~` or `/`): the role hook reads a brief file from that line, and a path inside a
  sentence is not read.
- **The prediction file**: `binding.gates.predictedMoves.prediction`, inside the record folder. It
  is the machine file the predicted-moves gate reads, `moves.prediction.json`; preflight refuses a
  binding that names anything else. A prose prediction may sit beside it, and nothing checks it.
- **A round**: a fix round that moves an output writes its own files beside the first round's:
  `moves.prediction.<round>.json`, `moves.measured.<round>.json` and, when it is measured against
  its own baseline, `moves.baseline.<round>.json` (for example `.fix1`), and, when a predicted move
  did not happen, `moves.missed.<round>.json`. A round with no baseline of
  its own is measured against `moves.baseline.json`. A round chained on an earlier measurement names
  it in its prediction: `"baseline": "moves.measured.built-v5.json"`; nothing guesses it.
- **`history/`**: a superseded or revised prediction, a prototype measurement and an older
  measurement are not part of the closed record. Each goes in `<record>/history/`, moved with
  `git mv` and committed. Close lists `history/` and checks none of it. A commit that touches
  `history/` in or after the commit of the record's first measurement needs the owner's decision,
  cited on that commit as `Prediction-approved: <decision id>` (see step 6.2). Any other top-level
  `moves.measured*` file with no prediction of its round makes close refuse (bakehouse
  `docs/PREDICT-GATE.md`, "Closing a work order").
- **Record commits.** In records mode a record file (a prediction, a measured file, `history/`,
  `disposition.md`) is committed with `bakehouse record commit <record folder> -m <message>`, one `-m`
  per paragraph. git reads trailers from the last paragraph only, so the trailers (a `Prediction-approved:`
  line and the `Co-Authored-By` line) go together in the last `-m`, each on its own line; `git mv` into `history/` runs in `{records}`. In tree mode a
  record file is committed with git, by path, as this file says.
- **Commit trailer.** Every commit this job makes or asks for ends with the session's own
  `Co-Authored-By` line, taken from its attribution instructions. Never hardcode a model.

## Dry run

`/bakehouse:change <id> --dry-run` runs steps 1 to 4 as reads only, then fills the
[engineer brief](#engineer-brief) and the [reviewer brief](#reviewer-brief) as far as they can be
filled before any work exists. It writes the briefs into a scratch folder outside the repo and shows
them. It opens no branch, commits nothing, writes nothing to the repo or the records, records no ops
event and dispatches nothing. It reports what step 3 finds and carries on to step 4 whatever that
is, so a finished work order can be dry-run. A field that only exists after the engineer runs (its report, the
diff) is left as `[after the engineer]`. Every other `{…}` and `[…]` must be filled; any left is a
defect of the work order or the binding, and the dry run names it.

`--from <file>` reads the work order from that file instead of the tracker item, for a past change
written up as a work order after the fact. It is allowed only with `--dry-run`.

## The steps

Each step says who does it. "PM" is this session.

### 1. Preflight (PM)

From the repo root, run:

```
bakehouse run team-preflight.py change <id> --repo "$(git rev-parse --show-toplevel)"
```

- It exits non-zero: show its output and stop. Change nothing. A missing binding means the team does
  not apply to this repo. Say that plainly. Never guess a repo's commands.
- It exits 0: carry on. A `note` line is not a failure. Keep two kinds of note:
  - the prose gates (`check 4`), by id;
  - the role lines (`check 5`): which agent fills `change:engineer` and `change:reviewer`. "The
    session does it" means you do that role's work yourself, behind the same gates, and say so in
    the report. The reviewer role never falls to the session.

Then, when the binding has a `tracker`, check the argument: `<id>` must match `binding.tracker.id`.
If it does not, stop and show the form. When the binding has no `tracker`, skip this check.

### 2. Ownership (PM)

Read `binding.owned`.

- **`true`**: carry on.
- **`false`**: stop after this step. Say this to the owner:
  - preflight check 6 has confirmed an unconsumed approval in `approvals.json` beside the binding whose
    scope is exactly `{"workOrder": "<id>"}`. Without one, preflight failed: offer to draft a
    proposal for `binding.approver`, as `/bakehouse:health` step 6 does, naming the approver by role,
    never by a person's name;
  - the blocker is design question Q8: where a job in another party's repo keeps its work order and
    step state is not yet decided. This job reads and writes the work order in the repo's tracker,
    and in another party's repo it may write only a pull request. So it runs no further than this
    step until Q8 is decided and the binding says where the work order lives;
  - when it does run, the approval covers this work order only, the only output is a pull request,
    and the repo's tracker, hooks and other branches are never written. The ops ledger's writer
    (`ops-event.sh`) refuses this repo; do not work around it.

### 3. Re-entry (PM)

Find where this work order stands before doing anything else. Run `git fetch` first.

1. **Find the item.** Read it on `origin/<default>`. If it is not there, find it on any ref (see
   "The tracker item"). If no ref holds it, stop: there is no work order to run.
2. **Find the job's branch.** Read the item's `branch:` line. If there is none, look for a branch
   matching `binding.branches.change`, ignoring case (fill `{id}`, use `*` for `{name}`, and run
   `git branch -a -i --list '<pattern>' '*/<pattern>'`; the second pattern finds the remote).
3. **Done**: the item on `origin/<default>` carries the done-mark, or the job's branch is merged into
   `origin/<default>`. The done-mark covers a squash merge, which leaves the branch unmerged. Say it
   is done, with its pull request, and stop.
4. **In flight**: not done, and the job's branch exists. Work on that branch, at the first output
   missing, in this order. Never open another branch; never start the job again.
   1. No `BASE` and record folder in the item on the branch → step 5, on that branch.
   2. No prediction file in the record folder (the folder named in the item on the branch; else
      match the folder with `*` for the date) → step 6.1.
   3. A prediction file, and no owner's go on it in the item on the branch → step 6.2.
   4. The owner's go, and no engineer's result entry in the item on the branch → step 6.3.
   5. No `findings.md` in the record folder → step 7. A folder without `findings.md` is a review that
      did not finish.
   6. Findings with no `disposition.md` beside them → step 8.
   7. No pull request that carries the branch → step 9.
   8. A pull request open, not merged → wait for the merge. Say so and stop.
5. **Fulfilled outside the job**: the item's branch has no `BASE` or record-folder line, but the item
   already holds a prediction, or the branch holds commits that name this id. The session that wrote
   the work order did the work itself. This is in flight, not "not started". Never dispatch the
   engineer. Say what was found, and go to step 7 (review) on that branch, with `BASE` set to the
   branch's merge base with `origin/<default>`.
6. **Not started**: no job's branch yet, or a `branch:` line whose branch has no job lines, no
   prediction in the item and no commits that name this id. Go to step 4.

### 4. The work order (PM → owner)

1. **Read it.** Read the item where step 3 found it: on `origin/<default>`, or on the ref that holds
   it. With `--from`, read the file.
2. **Check it.** Each check that fails stops the job and names the field:
   - all eight fields are present and not empty;
   - `id` equals the argument;
   - every id in `gates` is a gate in the job's gate list;
   - `expected` lists at least one move, or says `none` with a reason;
   - `mustNotMove` names outputs, or says `none` with a reason;
   - `decided` names who decided, as a role, and a date;
   - the item carries a `serves:` line with a count. A change whose count of in-scope items is zero,
     or is the smaller share, stops here and goes to the owner as one decision before any spend:
     passing every gate does not make a change worth making;
   - when the part being changed has an architecture decision on record (a restructure or redesign
     decision in the health register, or an architect's report the work order or binding names), the
     work order names the design step or stage the change belongs to. A change that fits no stage, or
     does a stage's job in a different place, stops here and goes to the architect before the owner.
     This applies to fix rounds that add a new mechanism, too.

   Never fill `expected`, `mustNotMove` or `decided` yourself. They belong to whoever wrote the work
   order. Offer to write the missing field with them.
3. **Put it to the owner** as one message, in this order: the `need`; the `evidence`; the `layer`;
   the gates that prove it and the rest of the job's list; the `expected` moves and the `mustNotMove`
   outputs; the `serves` line and its count; the `ground:` line and what
   `bakehouse ground --not {id} <its paths>` prints; the branch the job will work on (the `branch:` line, or the one it will open); the size in hours and tokens, with
   the spend for the engineer and for the reviewer, each with its ceiling (on fast, the reviewer at about half of
   normal); one question: go or not. A
   work order from a repo procedure was already decided there; the go here is the go on the spend
   and the branch.

   **The door.** Beside the `ground` lines, the message gives the route and its reasons that
   `bakehouse door --task {id}` prints (it reads the item's own `ground:` line, and stops when there is none): fast, normal or look-around (bakehouse
   `docs/PROJECT-TEAM.md`, "The door"). The PM may raise the route (fast to normal, normal to
   look-around), saying why in one line; it never lowers it, and the door keeps a work order's latest route
   (a `door: kept` line). A change to a contract, a ruling file or
   a pinned output is at least normal. The door records its own route: `bakehouse door --task {id}`
   appends one door event (the route and its reasons) to the ops ledger. It never records a route lower
   than the work order's latest door event: a second run (a resume that redoes this step) that gives a
   lower route prints `door: kept <route>: the door now gives <lower>; a work order keeps the route it
   started with` and records the kept route again, so a raise and a look-around stay. In a repository
   whose binding is not `"owned": true` nothing is recorded (it keeps no ledger). When it prints `the route was not
   recorded`, run the `ops-event.sh` line it gives. The PM records by hand only a raise (here, or at step
   8): `ops-event.sh door {id} door - - - - - <route> "raised from <the door's route>: <why>"`. The
   work order's latest door event is its route. The engineer's dispatch (step 6.1) is refused while the
   work order has no door event. A `door: warning:` line (the binding here differs from main's) goes
   into the owner's message as it is.
   - **look-around**: before the owner's go, give the `step-back` skill's helicopter view of the area
     in a few lines, and a Seesaw read: which layer owns the cause (the area, what feeds it, what reads
     it). Then dispatch one architect check of the area (RESTRUCTURE or REDESIGN, the mode named; its
     size: the highest figure in the architect row of `spend.sh report`, spend per agent by kind;
     `spend.sh record --kind architect --task {id} --look-report <its report>` and the `--look-*` flags,
     which keep the report in the records and write one look event). With its report, the owner gets three
     options: go as written; go with a minimal change marked `shortcut:` because a redesign is decided;
     or redesign first (a refactor work order, and this one is held or becomes one of its stages). The
     step 4.2 check on an architecture decision then applies. When the reasons include `look-covered`,
     the area already had an architect look in the window: read that report and put its options to
     the owner; dispatch a new check only when the report does not cover this change, saying why. The
     door counts trouble only from the latest architect look (`trouble counted from <time>`): this
     look-around comes from trouble since that look (the visits reasons say `since <time>`). A `reset`
     reason says the look's reset changed the route: without it the route would be higher. The owner's go
     here, given with the architect's report, covers the engineer's and the reviewer's spend (steps 6.1 and
     7); the prediction is its own ask (step 6.2).
     The architect's brief carries its reach. Before the dispatch, run
     `bakehouse scents --brief --task {id}` (with no work order yet, `bakehouse scents --brief <paths>`)
     and paste its block into the brief as it is: the `Reach:` line, the `Scents:` lines and the
     `Earlier looks:` lines. The block is at most 40 lines. When it leaves lines out, its own
     `left out:` line says how many and names the command that prints them all. The
     architect then starts at that reach and its report ends with a findings table
     (agents/architect.md, section 5). Record the look with `--look-level <the reach level its report
     says it ended at>` beside the other `--look-*` flags, and give `--look-findings` the table's row
     count. `spend.sh record` refuses a count that differs from the table (`spend:look-report`).
   - **fast**: the owner's go here covers the engineer's and the reviewer's spend (steps 6.1 and 7) and
     the prediction (step 6.2). The review is the fast form (the [reviewer brief](#reviewer-brief)).
   - **normal**: the owner's go here covers the engineer's and the reviewer's spend (steps 6.1 and 7).
     The prediction is its own ask (step 6.2).
   - On every route, the merge (step 9) stays an ask. The review and the close checks run on every route; the
     prediction and its seal run on every route unless the running mode turns predictions off (`bakehouse
     mode show`). A gate is lowered only through that mode, which the owner sets with a decision and
     bakehouse records; no mode lowers the floor (the door, the decision ledger, spend waves, stop lines, a reviewer before merge, the whole suite at merge, no push).
4. **A dry run stops here** and fills the briefs.

### 5. The branch (PM)

Owned repos only. Run `git fetch`. Fix `{date}`.

- **The item has a `branch:` line**: check that branch out and work on it. Do not open a branch.
  `BASE` is its head now.
- **It has none**: choose `{name}`. `BASE` is the head of `origin/<default>`. Open the branch from
  `BASE`: `binding.branches.change`, filled. The item must be on `origin/<default>` for this; if it
  exists only on another branch without a `branch:` line, stop and ask the owner which branch the
  change belongs on. Never copy the work order.

Then commit the job lines into the item on the branch: the `branch:` line (when the job opened the
branch), `BASE` and the record folder. Commit by path, with the trailer. Fill the
[engineer brief](#engineer-brief) from the work order and the binding. Go to step 6.

### 6. Engineer (PM, then `role:change:engineer`, or the PM itself on a fast, small change)

An engineer agent builds the change. On a work order the door routes fast, with a small change and no new
mechanism, the PM may build it itself instead of dispatching: it follows the [engineer brief](#engineer-brief)
as the engineer would, in place of item 1's dispatch. The reviewer (step 7) is always dispatched. The work
order's result line says who built it (`built by: the PM` or `built by: an engineer agent`), so the next 3
PM-built work orders can be compared with engineer-built ones before this becomes the rule.

The role hook checks only an agent's dispatch, so on a round the PM builds itself its checks are the PM's job.
The PM's first action on its own round is always `bakehouse door --task {id}`, before any code edit. It records
the door event that item 1's dispatch needs. A `door: built before the door:` line names commits of `{id}` made
before the work order's first door event; the result line reports them. The PM never builds a round whose route
is normal or look-around (the work order's latest door event, a `door: kept` line included): an engineer builds
it. With predictions on (`bakehouse mode show`), the PM always commits the prediction and seals it before its
first code edit, as the [engineer brief](#engineer-brief)'s Gate line writes; each moves file it commits later is
sealed at that commit too ("Seals", below).

1. **Dispatch.** Check that no `{…}` and no `[…]` field is left in the brief. Save the filled brief in
   the record folder it names, as `brief.engineer.first.md`; it is committed with the round's other
   records (the PM skill, "The records the PM keeps"). State its cost in
   one line. The owner's go at step 4.3 covers it on every route: dispatch without a second wait, unless it
   could pass the wave's ceiling. Dispatch it with `subagent_type: "role:change:engineer"`,
   on the branch. The engineer writes the prediction file and commits it by its path before its
   first code edit, then stops and reports. Close refuses a code commit of the work order that no
   round's prediction commit comes before (by commit time; bakehouse `docs/PREDICT-GATE.md`). The role hook sends it back once if the record folder its brief names holds no
   prediction file that parses and either names a move or declares `"noMoves": true`. A `noMoves`
   prediction passes this stop while its round has no measured file yet, and beside its measured pair
   only when that pair shows 0 moved keys. A dispatch by the agent's plain name is checked
   only when the brief keeps its `Work order {id}:` line; otherwise the hook warns. Either way,
   step 9's close is the hard gate. A change engineer's dispatch with a `Work order {id}:` line is
   refused while the ops ledger holds no door event for `{id}` (gate `dispatch:door`), once the ledger
   holds a door event for any work order (a project that has never run the door is not gated): run
   `bakehouse door --task {id}` (step 4.3), then dispatch again. A fix round's engineer finds the event
   already there.

   **Seals.** The seal mechanics are written once, in the [engineer brief](#engineer-brief)'s Gate line;
   the rules behind them are in bakehouse `docs/PREDICT-GATE.md`, "Sealing". Whoever commits a prediction or
   a baseline seals it at that commit, the PM too, with the commands that brief writes. With the binding's
   `mainFollows` set, the order in which the shared branch merges into the product branches is in bakehouse
   `docs/PROJECT-TEAM.md`, "Two product branches that follow one branch".
2. **The prediction check (PM → owner).** Compare the prediction with the work order:
   - every move in `expected` appears in the prediction;
   - every move in the prediction appears in `expected`;
   - no output in `mustNotMove` is predicted to move.

   On a work order whose recorded route is fast (step 4.3), first run
   `bakehouse door --task {id} --prediction <the prediction file>`. When its reasons include `raised-prediction`
   (it names the key and the pattern) or `fast-binding` (the hard limits here are not main's), the route rose at
   the prediction. This run records itself, like step 4.3's: its route is the work order's route from then on,
   and the PM records nothing by hand. It never records lower than the work order's latest door event
   (a `door: kept` line, step 4.3). The work order goes on
   as normal from there, so the prediction is asked as below, and that ask also states the normal
   reviewer's estimate and ceiling: the go there covers it. Any other result (normal or look-around for
   another reason, from history that changed since step 4.3) is recorded too, and is the route from then on: say
   so to the owner. When the route stays fast and every check
   passes exactly, report the match and continue without a second ask; any difference is asked as below.

   Bring the prediction to the owner as one decision, before any site is switched, with each failed
   check named. A predicted move that `expected` does not name is a new decision, never a detail. On
   the owner's go, commit one line into the item on the branch: the prediction file and "approved by
   the owner, {date}". In unattended mode, a go the PM takes itself on a routine seal (the PM skill,
   "When the owner is away") is an assumed yes, and the line reads "assumed by the PM, decision <id>, to
   confirm", never "approved by the owner". Then tell the engineer to continue (SendMessage). A prediction changed after
   its measured file was committed needs that go recorded as a decision (`decision.sh ask`, then the
   owner's `decision.sh answer`) and cited in git: the commit that changes it ends with the trailer
   `Prediction-approved: <decision id>`, in the last paragraph of the message, never the subject.
   The `Co-Authored-By` line shares that last paragraph: a paragraph after the trailer hides it from
   git, and `bakehouse record commit` refuses a `Prediction-approved:` line git would not read.
   Ask it with `--task <id>` and `--approves <option>`, the one option that approves. Close accepts
   the decision only when its answer, recorded before the commit, chose that option and its task is
   this work order. A decision asked without `--approves` approves (answered `agreed: true`) only when
   it was asked before 2026-12-07 (`APPROVES_FROM` in `runtime/predict-gate.py`) and is not backfilled;
   one asked on or after that day, backfilled, or with no readable `ts` refuses: ask with `--approves`.
   The latest answer before the commit decides, and a backfilled answer never approves.
   An assumed yes, recorded by the PM while the owner is away, never approves: close refuses a decision
   whose latest answer is one. Without it, close refuses. The same trailer approves a commit into `history/` after the first
   measurement, a top-level prediction or measured file removed after it, and a named baseline
   committed with or after its prediction.

   A prediction changed after its first seal is also sealed again, by the PM, at the commit that
   changes it: `bakehouse run predict-gate.sh revise {id} <round> <file> --decision <decision id>`, citing the
   same decision, asked with `--approves` and `--task {id}`. It refuses a decision that does not approve
   this work order's revise. It refuses a prediction that has not changed.
3. **Continue.** If the engineer is no longer running, dispatch a fresh `role:change:engineer` with
   the same brief, the approved prediction and "switch now". Save that brief first, as step 6.1 does, as
   `brief.engineer.first-continue.md` (in fix round N: `brief.engineer.fix<N>-continue.md`).
4. **An andon** from the engineer — an unpredicted move, a gate that cannot pass, a `mustNotMove`
   output that moved, a need the evidence does not show, an expected line, amendment or step that, built
   as worded, would break the need line or another expected line — goes to the owner as one decision. The job
   waits. That decision is asked with `--andon <kind> --andon-path <the file it is about, from the repository
   root>` and `--task {id}`, which also writes the andon's own event to the ops ledger; the kind is one of
   unpredicted-move, mustnotmove-moved, gate-cannot-pass, wrong-layer, brief-contradicts, need-not-shown.
   An andon that proposes a code change is that decision, asked with `decision.sh ask --task {id}
   --change --layer in|out --owners N --area <name> --architect-option <the architect-check option>`,
   so the altitude trigger fires there too (the PM
   skill, "Name the trigger that fired").
5. The engineer cannot start agents. Never ask it to start the reviewer: agents/engineer.md gives it
   no Agent tool.
6. Record each run (owned repos only), with `{id}` as the task:
   `bakehouse run ops-event.sh agent-run {id} "engineer: <id>" <model> - - <tokens> <seconds> <outcome>`.
7. **Released tests the change edited (PM → owner).** When the engineer reports, run `bakehouse run predict-gate.sh
   released {id}` yourself, in the checkout on the job's branch: the view is built from git, not from the engineer's
   list, and it reads the commits HEAD holds. In a checkout whose HEAD lacks the tip of the item's branch it prints
   one message and exits 2: run it on that branch, or pass `--repo <that checkout>`. It prints one line for each
   released file a commit of this work order changed: the file, the commit, what the commit did to it, and the
   commit's `Released-test-forced-by:` line or `no forced-by line`. A released file is a file under the binding's test
   roots (`records.testRoots`, else `tests/` and `test/`) that this work order did not add. A line that ends `, commit
   names no work order` is a commit made since the work order's first commit whose subject holds no tracker id: it
   goes into the question, said as such. With no line, dispatch the reviewer at once. Otherwise put every line to the
   owner in one question before the reviewer is dispatched (`decision.sh ask --task {id}`): for each line the file,
   the pinned value before and after, and the work order line the engineer quotes; a `no forced-by line` is said as
   such, and so is a commit that holds more than that one file (`git show --stat <commit>`). A refused line opens a
   fix round (step 8) before the review: in it that line's commit is reverted and the code is changed until that test
   passes as released. The revert is itself a commit that changes a released file: its subject starts with the
   work-order id, and its message carries the trailer `Released-test-forced-by: reverted, the owner's refusal
   <decision id>`, typed in (a bare `git revert --no-edit` gives neither), so the view prints that in place of `no
   forced-by line`. A line whose trailer starts `reverted, the owner's refusal` is the owner's own decision carried
   out: it is not put to the owner again. If the work order line cannot then be met, that is item 4's andon. In a fix
   round, ask once more before that round's re-check, for the lines no earlier answer for this work order names.
   A line that ends `, merge commit` is a merge whose content of that file differs from every parent's: it goes
   into the question as a line with no forced-by line. An `added lines only` line is still read for a loosening
   (a skip, an expected failure, an early return, a weaker assertion), which stays an andon.
   Under the running mode's `engineer_tests touched`, a forced test outside the touched set first fails at the
   PM's suite gate in step 9: it is handled as a fix round's forced edit, with its own commit, its trailer and
   the owner's answer before that round's re-check.

### 7. Review (PM, then `role:change:reviewer`)

Dispatch the reviewer from this session as soon as the engineer reports and step 6.7 is done: at once when
the view prints no line, else after the owner's answer. A reviewer started inside
another agent dies when that agent hands back. Fill the [reviewer brief](#reviewer-brief). Save it
in the record folder it names, as `brief.reviewer.first.md`, as step 6.1 does. On fast, fill its fast
form. State its cost in one line. The owner's go at step 4.3 covers it on every route: dispatch without a
second wait, unless it could pass the wave's ceiling. Dispatch it with
`subagent_type: "role:change:reviewer"`. Record the run (owned repos only).

Before you treat any agent's work as lost, check its record folder for `findings.md`, its branch and
the ops ledger. An empty folder alone is not proof.

### 8. Fix round (PM, then an engineer, or the PM itself as in step 6)

A fix round is built as step 6 says: by an engineer agent, or by the PM itself while the work order is routed
fast and the fix is small with no new mechanism. The result line says who built each round.

Send the findings to the same engineer with SendMessage, if it is still running. Otherwise dispatch a
fresh `role:change:engineer` with the findings, the branch and the brief. Each fresh dispatch of fix
round N saves its filled brief first, as step 6.1 does, as `brief.engineer.fix<N>.md` or
`brief.reviewer.fix<N>.md`.

- A serious finding (ANDON, P0 or P1) on a fast work order raises it to normal from that point: record
  `ops-event.sh door {id} door - - - - - normal "raised from fast: <finding id>"`. Its re-check review is
  the normal form.
- Fix every ANDON, P0 and P1 finding before the pull request.
- Fix real P2 and P3 findings too. Skip only the cosmetic.
- Before the round, check its altitude (`skills/pm/SKILL.md`, "Check the altitude before a fix round"):
  a finding outside the owning layer gets a short architect check first, and a P2 or P3 finding with
  reach 0 in code the work order did not change goes into a new work order, not this round.
  The round is asked with `--layer`, `--owners` and `--area` from the findings (`--fix-round`
  implies `--change`), and `--architect-option` naming the architect-check option when one is offered.
  Only the ask that opens the round gives `--fix-round N`; a question inside the round gives none.
  It also gives `--opener review|owner-blind-review|andon|recheck-of-round` and `--findings <the findings
  file the round answers>`: the round's own ops event records both (BK68).
  When the tool prints a trigger line, the PM names the trigger to the owner, with the architect check
  among the options for the altitude trigger.
- Each fix round's commits name the round in their subject: `{id} fix round N: ...`. A build the PM
  makes after an andon is the round its fix-round ask numbers. The reviewer's `Origin: this, round N`
  is read from these subjects.
- The owner's own blind review of the pull request has a findings file too. Before asking its fix
  round, the PM writes its findings to `owner-blind-review.md` in the record folder, in the
  reviewer's finding shape: a `## <id> (<severity>): <what>` heading, a `Site:` line and an `Origin:`
  line. The owner's severity words (HIGH, MEDIUM, LOW, NOTE) stay as the owner wrote them.
  Its name is not a `findings*.md` name, because the records contract owes a mutations file for each
  of those. The tool reads it from the working tree only, so the PM writes it in the checkout it asks
  the fix round from.
- Three triggers on the fix-round ask read the findings files (`findings.md`, each `findings-fix<N>.md` and
  `owner-blind-review.md`) and refuse the ask until `--stepped-back` is given:
  - `fix-of-fix`: a finding whose Origin is `this, round K`, in code an earlier fix round wrote;
  - each of these files is read wherever it sits in the run folder, in a subfolder too;
  - `outside-ground`: findings this work order caused (Origin `this`) in 2 or more files git tracks,
    outside the work order's `ground:` line;
  - `pm-cause`: the ask gives `--pm-cause <decision id or commit>`, because the finding came in with a
    PM decision or workaround. The PM gives it whenever that is so.
- A fix that moves an output the approved prediction did not name is a new prediction, and goes to
  the owner first (step 6.2). It is written as its own round (see "A round").
- Each fix round commits its prediction file before its first code edit, as step 6.1 does.
- A prediction or measurement the round supersedes goes to `history/` with `git mv`, in its own
  commit that cites the owner's decision (see "`history/`" and step 6.2). Never edit or delete it.
  The PM retires each moved file that was sealed, at that commit:
  `bakehouse run predict-gate.sh retire {id} <round> <history file> --decision <decision id>`.
- The fix round's prediction and baseline are sealed when they are committed, and each measured file
  when it is written, as in step 6.1.
- A fix round's prediction names the round before's measured file as its `"baseline"`
  (`"baseline": "moves.measured.json"` in fix1, `"baseline": "moves.measured.fix1.json"` in fix2), and that
  measured file is sealed before this round's prediction is sealed. Close then takes this round's code base
  from that measurement's `head`, not from the measure report's `base`, which can hold the earlier rounds'
  code (bakehouse `docs/PREDICT-GATE.md`, "A chained round"). That measured file is a live one, not one retired
  to `history/`. A fix round with its own `moves.baseline<R>.json` leaves the `"baseline"` field out of its
  prediction. It is then measured against that file, and close takes its code base from the measure report's
  `base`.
- The engineer re-runs every command gate after the fixes.
- Each prose gate in the job's gate list is re-run on the fix commits by a reviewer: SendMessage to
  the same reviewer if it is still running, otherwise a fresh `role:change:reviewer` given only the
  fix diff. Its result goes into the first review's
  folder as findings-fix<N>.md and mutations-fix<N>.json for fix round N, the names
  runtime/record-contracts.json declares (fill the reviewer brief's Round line with them).
- The engineer updates its result entry in the item with the fix commits and the re-run gate
  results.
- Write `disposition.md` in the record folder: each finding, what was done, and the commit.
- The PM commits the record folder — the reviewer's files and `disposition.md` — on the branch, by
  path, with the trailer. The reviewer writes them; it never commits.

### 9. Gates and pull request (PM)

1. Every gate in the job's list has passed after the last commit. Each gate's own `when` applies.
   Each prose gate has a recorded result. Every `mustNotMove` output is byte-identical. The
   engineer's result entry in the item gives each gate's result and the commits.
   Then run, from the repo root:

   ```
   bakehouse run predict-gate.sh close <id>
   ```

   Commit the whole record folder first: close reads it from git at `HEAD`, and an untracked or
   uncommitted file refuses. It finds the record folder through the binding and checks every
   top-level prediction file against its own round's measured file. It exits 0 only when every
   check passes and every top-level measured file belongs to a pair, and then writes one
   `work-order-closed` line to the ops ledger with each file's sha256 and each prediction's commits.
   A non-zero exit stops the job here: no pull request. Every refusal reason is listed in bakehouse
   `docs/PREDICT-GATE.md`, "Closing a work order". The pass is the command's exit 0, never a
   reading: close writes its `work-order-closed` line only on exit 0.
   After its notes, this close prints the lines of `bakehouse run predict-gate.sh released {id}` as lines of
   its own; they are not in the event and change no result. A line there that has no owner's decision yet goes
   to the owner (step 6.7) before the pull request.
   The owner's exception only:
   `PREDICT_GATE_CLOSE_OVERRIDE="<reason> | covers: R-xxxxxx,..." bakehouse run predict-gate.sh close <id>`,
   naming every refusal id the close lists (each refusal is listed as `R-xxxxxx: <text>`), which is
   recorded in the ops ledger. Close needs an owned repository: the ops ledger exists only there. In
   another party's repository close cannot record a pass, so a change job there stops at this step
   until the owner decides how such a job closes.
2. **A branch the job opened**: push it and open a pull request into `origin/<default>`, with the
   repo host's own tool. Its text opens with the `need` and `decided`, then the measured moves
   against the prediction, then the lines of `bakehouse run predict-gate.sh released {id}`, each with the
   owner's decision id, or "released tests edited: none". Then commit the pull request's link into the item,
   by path, with the trailer, and push the branch again. If no tool is available, give the owner the branch
   name and the pull request text.
3. **A branch the job did not open** (the `branch:` line named it): open no pull request. The
   branch's own pull request carries the change. Tell the owner the change is done on that branch,
   with its commits and gate results.
4. The owner merges. In another party's repo, that party merges, and may ask for changes first.
5. Tell the owner the result as a win: what the tool now does, measured.

### 10. Close (PM)

After the pull request that carries the job's branch **has merged**:

- **Another party's repo**: write the merged pull request's link into the approval's `consumed`
  field in `approvals.json`, and commit that one file by its path. A consumed approval never starts
  a job again.
- **The owner's repo**: the order is step 9's `close <id>`, then, after the merge, `close <id> --merged`.
  The engineer's result entry marks the item done. Check that it is there on
  `origin/<default>`. Run `git fetch`, then `bakehouse run predict-gate.sh close <id> --merged` on the merged
  default branch. It checks that the record's files at `HEAD` (in records mode, the records
  worktree's `HEAD`) hash to the sha256 values in step 9's `work-order-closed` line (after an
  overridden close, the files of the rounds it overrode too). It does not re-run the history, trailer
  or named-baseline checks, so a squash merge closes too. With no step-9 line, it says so and refuses.
  In records mode it also checks that the code is merged: at some commit on the default branch's
  first-parent line (`origin/HEAD`'s branch; with no remote, the checkout's branch), git's merge of
  every change the work order made under the code roots writes nothing, wherever the default branch has
  since moved those files. A merge, a fast-forward, a squash, a rebase, a later change to the same lines
  and a later revert all pass. A squash or rebase whose conflict was resolved by
  hand, other than as the job had it, can stop it; the owner's override clears that stop. Before the merge, and after a squash that left a
  file out, it refuses and names the files. Its other stops name their fix: `origin/HEAD` not set
  (`git remote set-head origin <branch>`); no remote, and the checkout detached or on a job branch
  (check out the default branch); a code head not in this clone whose branch was deleted
  (fetch the host's pull-request ref); git older than 2.38. The owner's override clears a stop on the
  code's merge; a changed record has none. With no remote, and no `branches.change` in the binding
  or one that starts with a placeholder, it cannot tell another work order's job branch from the default
  one, so run it on the default branch (with `{id}` in that pattern, this work order's own job branch still
  stops it). With no code
  roots in the binding it passes, and says the merge of the code was not checked. It writes a `note` line, not a second close. The work
  order is not done until it exits 0.
- Commit the ops ledger with `bakehouse record ops -m "<id>: ops ledger"`. No other tool commits its door,
  agent-run and gate-refused rows, and close commits its own line only in records format 2. It commits this
  writer's ops ledger file by its path, and says so when nothing changed. It stops, naming the line, when the
  file holds a sealed line no commit holds yet: only an anchor commits such a line, with its trailer (a seal,
  revise, retire or seal-code of that file, or a close in records format 2), so seal that file again first.

## The predicted-moves gate

Before any change, run BASE against BASE and prove it identical. A gate that differs from itself is
not a gate.

1. Write the prediction before the first edit, using both methods:
   - a **shadow run**: the old rule and the new rule side by side over the repo's real inputs, the old
     result returned, every disagreement recorded, the calls per site counted, and every site no
     input reaches listed;
   - a **static scan** of every stated value in the latest outputs and their data files, rows
     included, for the cases no input reaches.
   A shadow measured as a flat before/after pair can go through
   `bakehouse run shadow-predict.sh`, which writes the prediction file from it and an
   expect file written first (bakehouse `docs/PREDICT-GATE.md`, "Writing the prediction from a shadow").
   The tool is optional: an engineer who derives the values by reasoning keeps doing so.
2. Each predicted move names the output, the case, the value before and the value after. Each
   `mustNotMove` output is listed as unchanged. A bounded count (a test count, for example) is
   written in the prediction file as a `range`, never as words under `to`: the check compares `to`
   for equality.
3. The prediction goes to the owner before any site is switched (step 6.2).
4. Then measure into `moves.measured.json` (the binding's measurement, flat key → value), with
   `moves.baseline.json` measured on BASE, and run `bakehouse run predict-gate.sh check
   --measured <record>/moves.measured.json`; the prediction and baseline beside it are found from its
   round. A non-zero exit is an andon. The pass is the gate's exit 0, not the engineer's reading. The
   prediction file is `moves.prediction.json` (format: bakehouse `docs/PREDICT-GATE.md`); each
   `expected` and `mustNotMove` entry of the work order appears in it by key. A prose prediction may
   sit beside it; it is not the prediction.
5. An unpredicted move stops the job. It goes to the owner, not into a test fix. Never edit a test or
   an output to make a gate pass. A forced released test (agents/engineer.md) is not a test fix to pass a
   gate: it is listed and decided (step 6.7).

A round that moves nothing says so: its prediction declares `"noMoves": true` and lists no move. It is
accepted only beside its measured pair, and only when that pair shows 0 moved keys; a key that moves in
it is an unpredicted move. A predicted move that did not happen (`check` reports it in section 2 and
does not stop) needs a reason: one line per key in `moves.missed<R>.json` beside the round's measured
file (`moves.missed.json`, `moves.missed.fix1.json`), as `{"<key>": "<reason>"}`. Close refuses a
work order with a predicted move that did not happen and has no reason (bakehouse
`docs/PREDICT-GATE.md`, "A predicted move that did not happen").

Where a gate's `pass` text allows a "predicted", "intended" or "named" move, it means a move in the
approved prediction file, and nothing else.

## Rhythm with the owner

- One decision at a time, each with a concrete example: one real input, the output today, the output
  after.
- State each dispatch's cost in tokens, in one line. The owner's go is needed for more than one agent at once,
  for a dispatch that could pass the ceiling, and for agents outside an approved work order beyond one bounded
  task. If the owner tracks usage, ask for a reading at each stop point. A usage reading never goes into the
  repo: not into a branch,
  a commit, a review record or the tracker.
- Recommend the proper fix. Never offer a stopgap as an equal option.
- Open every report to the owner with two lines: what the change reaches, in scope against out of
  scope, as counts; and what has moved in the owner's live outputs since this chain of work began.
  "Nothing has moved" is a warning, not a reassurance.
- Step back before the next dispatch — use the `step-back` skill, whose helicopter view is the page
  for the owner (the goal, the scope count, what has moved in the live outputs, the spend) — when
  either happens: a second review finds a P1 whose
  cause lies outside the diff under review; or a second architect run is asked for in the same
  chain. The cause is then upstream of the step being built: look at what feeds it first.
- Say the result as a win: what now holds, measured, not what changed.

## Lessons

- The reviewer must **run** the risky case, not only read it. A widened rule can pass every test and
  still move an output that only a run shows.
- The reviewer re-runs the work order's `evidence` on the new code. A change that passes its gates
  and leaves the evidence unchanged has not met the need.
- The reviewer writes its record early and as it goes. A reviewer that hits its cap or its stop line
  keeps only what is already on disk.
- Dispatch the reviewer from this session. A reviewer started inside the engineer dies when the
  engineer hands back.
- If the Write tool is refused, write the file with a shell heredoc.
- Never declare an agent's work lost without checking its output and the ops ledger.
- A latent change that no real input reaches is still a change. Name it, run it on a constructed case,
  and pin it with a test.
- A defect found mid-job that the work order does not name gets its own tracker item. It is not fixed
  inside this job.

## Brief templates

Fill every field. A `{…}` field is a placeholder from the list above. A `[…]` field names its source:
`work order: <field>`, `binding.<field>`, `tracker`, `git`, `preflight`, the engineer's report, or
`PM` (your own estimate or choice, stated to the owner first). Leave every `<…>` that sits inside a
repo-held command for the agent. A filled brief has no `{…}` and no `[…]` left.

Keep each brief short: the agent's own definition already holds the method. Briefs reach committed
review records, so a brief never carries a person's name, a usage reading or a working-style note.

### Engineer brief

```text
Repo: the working directory's repository; every path below is relative to its root.
Branch: [tracker: the item's branch: line] from BASE [tracker: BASE]. Work on it. Do not push or
open a pull request.
Work order {id}: [work order: need]
Route: {route}. On fast and normal, run the project's narrower phase 1 if its recipe has one; on
look-around, the full one.
Decided: [work order: decided].
Evidence: [work order: evidence]. Reproduce it on BASE first.
Owning layer: [work order: layer]. Fix it there; a fix in another layer is an andon.
Least change that is still complete: in that layer, stop at the first of these that fully meets the
  need — the need is already met (build nothing, report it); code this repo already has there; the
  standard library or the platform; a dependency already installed; one plain line; otherwise the
  least code that works. Never leave out a check at a trust boundary, error handling that keeps data
  from being lost, anything security depends on, or anything the work order asks for. Finish what
  the change reaches: callers, tests, fixtures.
A shortcut taken on purpose (right for today's inputs, with a known limit) gets a comment at its
  line: shortcut: <the limit>, <when to upgrade>. Never without the upgrade condition.
Expected moves: [work order: expected].
The need line above is the goal: an expected move, an amendment or a step in this brief that, built
  as worded, would break it or another expected move is an andon: stop the job and report, quoting both.
Must not move: [work order: mustNotMove].
Ground (expected, not a limit): [tracker: the item's ground: line].
Serves: [tracker: the item's serves: line]. The FIRST line of your prediction and of your result is
a count of what the change touches or is judged on, in scope against out of scope; the result also
says what moved in a live output, as a number ("nothing" is said plainly).
Record folder: [tree mode: {root}/ + binding.reviews + binding.reviewName; records mode: {records}/runs/ + binding.reviewName; filled: a full path, in ~/ form; this line holds the path only, in backticks if it has a space; notes go on the next line]
Stop line: [PM: tokens, a backstop above the role's start-up plus its work, as `Stop line: 90,000`; a team dispatch whose prompt has a brief and no readable Stop line is refused]
Record commits: [tree mode: "commit record files with git, by path"; records mode: "commit record files with `bakehouse record commit <the record folder> -m <message>`, the trailers (Prediction-approved, Co-Authored-By) together in the last -m, each on its own line"]
[running mode: when `bakehouse mode show` says engineer_tests touched and the binding lists alwaysRunTests, put
this line here, with predictions on or off: "Always run, beside the tests you touch: [binding.alwaysRunTests, each
file's path as the binding writes it]." Otherwise drop this line. The role hook refuses a change engineer's dispatch
under engineer_tests touched whose prompt or brief file has no always-run line naming every listed file
(dispatch:always-run-tests)]
Gate (predicted moves): every gate in [binding.gates.predictedMoves.gates, resolved: each gate's id,
command, pass and when]. The gates that prove the need: [work order: gates].
  [running mode: when `bakehouse mode show` says predictions off, put this line in place of the rest of this
  Gate block: "Predictions are off by the running mode <mode> (decision <id>): write no prediction and seal
  nothing; run the tests you touch; close records the skip." Otherwise drop this line and keep the block].
  [running mode, predictions off: under that line keep two parts of the block all the same: its sentences from
  "A released test" to "stays an andon.", and its sentence "Every commit subject, a fix round's included,
  starts with the work-order id: a commit that names no id belongs to no work order."].
  Before your first edit, write the prediction (shadow run with calls per site and the unreached
  sites; static scan of every stated value, data rows included) to the record folder as
  [the file name in binding.gates.predictedMoves.prediction]: every expected move with its case and its value before
  and after, and every must-not-move output as unchanged (close refuses a code commit that no prediction
  commit comes before).
  A shadow measured as a flat before/after pair can go through `bakehouse run shadow-predict.sh`,
  which writes the prediction from it and an expect file you write first. The tool is optional: values
  you derive by reasoning stay hand-written. A round that moves nothing writes
  "noMoves": true and lists no move; it passes only when its measured pair shows 0 moved keys. Commit it by its path, its subject starting
  with the work-order id, before your first code edit; a fix round's prediction too, before that
  round's first code edit. A fix round's prediction names the round before's measured file as its `"baseline"`
  (`"baseline": "moves.measured.json"` in fix1, `"baseline": "moves.measured.fix1.json"` in fix2), and that
  measured file is sealed before this round's prediction is sealed. That measured file is a live one, not one
  retired to `history/`. A fix round with its own `moves.baseline<R>.json` leaves the `"baseline"` field out of
  its prediction; it is then measured against that file, and close takes its code base from the measure report's
  `base`. Seal the prediction at the commit that adds it, and the baseline at the
  commit that adds it: `bakehouse run predict-gate.sh seal {id} <round> <file>`,
  `<round>` being `first` or the round label. Then STOP and report it. Switch no site
  until the PM says go. With the binding's `mainFollows` set, the first round's baseline seals only when
  the main clone's `<branch>` is merged into this branch; if the seal refuses for that reason, stop and
  report it to the PM. In a clone, run `bakehouse setup --pointer` first, as this brief's clone line says;
  without it, give each seal `--repo <the main clone>`. If it still refuses with `--repo`, stop and report it to
  the PM. Never set `OPS_TS` or `OPS_COMMIT` for a seal. Commit the round's first code through `bakehouse run predict-gate.sh seal-code {id} <round> --
  <git commit args>`, which commits the staged code and seals that commit; close compares that seal with the
  round's prediction seal. That commit is not amended or rebased afterwards; a later change goes in a new
  commit. A commit that changes nothing under the code roots (tests only) is a plain git commit, before or
  after the sealed one. Seal each measured file as you write it, after its baseline is sealed:
  `bakehouse run predict-gate.sh seal {id} <round> <measured file> --report <measure report>` (the report
  holds `base.sha` and `head.sha`). The role hook sends you back once for a moves file whose bytes no seal
  names. Afterwards read it back exactly; stop on any unpredicted move. Never edit a
  test or an output to make a gate pass.
  A released test (a file under the binding's test roots that this work order did not add) that fails after
  your change is forced only when all four hold: it passed on BASE; you quote the work order line (the need, an
  expected line by number, or an amendment) that says the pinned behaviour changes; you quote the assertion
  that pins the old behaviour; and the least edit changes only the pinned value or text and keeps the test's
  name and every other assertion. Then edit it in a commit that holds only that file, with the trailer
  `Released-test-forced-by: <the line, by number or quoted>` in the message's last paragraph (together with your
  attribution line, with no blank line between them), make every such edit before a sealed measurement, and
  carry on; your report lists each such commit with the two quotes.
  Every other failing released test, one you would have to delete, skip, rename or loosen, and any test in a
  refactor step, stays an andon.
  The record folder holds, before close: the prediction, moves.baseline.json, moves.measured.json
  (one of each per round) and result.md. For each predicted move that did not happen (section 2 of
  `bakehouse run predict-gate.sh check`), write one line of reason in moves.missed.json beside the measured file
  (moves.missed.fix<N>.json for fix round N), as {"<key>": "<reason>"}: close refuses a missed move
  with no reason. /bakehouse:health flags the record folder when it lacks one or
  holds one empty: the folder named above, and any other folder of the work order that holds a
  prediction or a result.md (a design folder's flags clear when the work order closes cleanly).
  Every commit subject, a fix round's included, starts with the work-order id: a commit that names
  no id belongs to no work order.
  Mutation testing: run `bakehouse run mutate.sh` with `--by engineer`; it writes
  engineer-mutations.json (engineer-mutations-fix<N>.json for fix round N) in the record folder.
Run BASE against BASE first. Scratch dir: [PM: a folder under the system temp directory, outside
the repo, named by the work order id, never by the user's name].
  Drivers (the scripts you write to measure, compare or check the change): in drivers/, directly
  inside the record folder above. The driver signal (runtime/driver-signal.py) reads driver scripts
  only from a drivers* folder directly inside a run's record folder, so it can count the same script
  written again in run after run.
  Candidate code (a change you try out before it goes in the repository) goes in that drivers/ folder
  too, so it survives a reboot; the scratch dir holds throwaway output only, which a reboot can clear.
  Runs that must not run in parallel: [binding.gates.oneAtATime, or "none named"].
  A clone of this repository (a lane clone, or a clone made for a run): before any bakehouse tool in
  it, run `bakehouse setup --pointer [PM: the main clone's full path]`. Without it every team tool
  there refuses, and heavy-run's lane events are lost.
  A lane's commands carry `BAKEHOUSE_LANE=[PM: the lane]` and `BAKEHOUSE_WO={id}`: heavy-run.sh takes that
  lane's lock and lane-event.sh labels its events with them. The older lane variable names are not read.
  Run them as `bakehouse run heavy-run.sh <resource> <command>` and
  `bakehouse run lane-event.sh <kind> [key=value ...]`, which run the running plugin's copy: another tool on the
  computer can hold an old copy of the script.
Leave alone: [binding.leaveAlone, or "none named"].
Tracker (only when the binding says owned is true): in your last commit, write your result entry in
the item {id} in [binding.tracker.file]: who built it (`built by: the PM` or `built by: an engineer agent`),
the record folder, the prediction file, each gate's result,
the moves measured against the prediction, the commits, found-not-fixed, and the done-mark.
Commits: one job each; end each with this trailer: [PM: the session's own Co-Authored-By line].
Report: result line, what moved against the prediction, each gate's result, tests, commits,
found-not-fixed. Andon: stop and report. Write your record as you go, so a stop leaves a usable record.
```

### Reviewer brief

```text
Repo: the working directory's repository; every path below is relative to its root.
Diff: [tracker: BASE]..[git: the branch head] on [tracker: the item's branch: line]. Do not edit
code. Do not commit.
Work order {id}: [work order: need]. Evidence: [work order: evidence]. Owning layer: [work order:
layer]. Expected moves: [work order: expected]. Must not move: [work order: mustNotMove].
Engineer's report: [the engineer's report, pasted, or tracker: the engineer's result entry].
Claim: exactly the moves in the approved prediction, [the Record folder below, filled,
+ binding.gates.predictedMoves.prediction]; every
must-not-move output byte-identical; the evidence no longer shows the failure.
  [running mode: when `bakehouse mode show` says predictions off, put this line in place of the Claim above, and
  in the Serves line below, judge the engineer's result's first line (its count of what the change touches, in
  scope against out of scope) in place of the prediction's first line: "Predictions are off by the running
  mode <mode> (decision <id>): the claim is that the change makes the moves the work order's expected line names,
  and no others; every mustNotMove output byte-identical; the evidence no longer shows the failure." Otherwise drop
  this line and keep the Claim].
Gate commands: [as given to the engineer, resolved from the binding].
Prose gates to run and record: [preflight: check 4 ids, read from the binding's gate list, or "none"].
Known suspects: [the engineer's report: its found-not-fixed list].
Released tests this change edited: [PM: the lines of `bakehouse run predict-gate.sh released {id}`, pasted, each with
the owner's decision id; or "none"]. For each line, check four things and write a finding when one fails: the quoted
work order line does say this behaviour changes; the edit changes only the pinned value or text; the test still fails
when the change is undone (run it on BASE with the edit applied); the commit of a forced-by line holds only that file
(`git show --stat <commit>`). A line whose trailer starts `reverted, the owner's refusal` is the owner's decision
carried out: for it check only that the file is back to its content on BASE. A changed released file with no forced-by
line is a finding. Then run your own diff of the test roots from BASE to the head, `git diff --name-status
--diff-filter=MDR <BASE> <head> -- <the test roots>`: a changed released file with no line above is a finding.
A line that ends `, merge commit` is checked as a line with no forced-by line: say what the merge changed in the
file, and why. An `added lines only` line is still read for a loosening (a skip, an expected failure, an early
return, a weaker assertion): one is a finding.
Serves: [tracker: the item's serves: line]. Open findings.md with your own count of what the change
touches, in scope against out of scope, and say whether the prediction's first line is true.
Always map each acceptance criterion (the expected moves, the must-not-move outputs, the evidence no longer
failing, any the work order lists) to the evidence that proves it: a gate id, a test, a mutant id, or a by-hand
check written in the findings. A criterion with no evidence is a finding.
Give each finding its "Reach:", "Layer:", "Site:" and "Origin:" lines, the layer judged against the
owning layer above.
RUN the risky case and the work order's evidence on real inputs in a scratch dir (a constructed case
is fine); say "read, not run" where you could not run it.
Drivers (the scripts you write to run it, measure or attack the change): in drivers/, directly inside
the record folder below, not in a subfolder of it. The driver signal (runtime/driver-signal.py) reads
driver scripts only from a drivers* folder directly inside a run's record folder, so it can count the
same script written again in run after run. A driver takes its output paths as full paths: a relative one
resolves against the folder the driver runs in.
Record folder: [tree mode: {root}/ + binding.reviews + binding.reviewName; records mode: {records}/runs/ + binding.reviewName; filled: a full path, in ~/ form; this line holds the path only, in backticks if it has a space; notes go on the next line]
Stop line: [PM: tokens, a backstop above the role's start-up plus its work, as `Stop line: 90,000`; a team dispatch whose prompt has a brief and no readable Stop line is refused]
Write contract.md first, then each pass file as you finish it, then findings.md, into
that record folder. Round: [PM: "the first review: findings.md and
mutations.json" | "the re-check of fix round <N>: findings-fix<N>.md and mutations-fix<N>.json,
beside the first review's files", N filled]. These are the only names a findings file may have
(runtime/record-contracts.json, rounds); the stop hook refuses any other. Record every mutation you
perform in the round's mutations file: {id, mutation, site,
gate, verdict, disposition}, a survivor's disposition `open: <finding id>` until a later round settles
it with a settles row, `test-added <test file>` or `accepted: <reason>` with its reach as a count. If Write
is refused, use a shell heredoc.
Write findings.md as you go, so a stop leaves a usable record.
```

**The fast form** (a work order whose route is fast). One reviewer. Add these lines after the `Diff:`
line:

```text
Scope: the diff ([tracker: BASE]..[git: the branch head]) and the lines it touches, not the whole area.
Mutants: your mutant list (mutate.sh --mutants) covers only lines the diff changed.
Every other part of the review is unchanged: severity, Site:, Origin:, the findings file.
```

## Guardrails

- **The owner decides.** The job never starts without the owner's go on the work order, never
  switches a site before the owner's go on the prediction (the one exception: in unattended mode, the
  PM's own go on a routine seal, recorded as an assumed yes, as the PM skill's "When the owner is away"
  section allows), and never runs a move the work order and the approved prediction do not name
  (`bakehouse run predict-gate.sh check` refuses a move the prediction does not name).
- **One work order, one branch.** The branch is the item's `branch:` line; the job never opens a
  second one and never copies a work order between branches.
- **Behaviour changes only as predicted.** Any output move not predicted stops the job.
- **The reviewer did not do the work.** The PM dispatches it (the agent-roles hook never lets the
  reviewer role fall to the session); the engineer never does (it has no Agent tool); the session
  that built the change never reviews it.
- **Commit by path.** In the records folder, commit the run folder with `bakehouse record commit <the run
  folder>`, then the ledgers with `bakehouse record ledgers`, as the PM skill's records rule says: each commits its
  own files by name and leaves every other change. Never `git add -A`: other sessions may have writes in flight.
- **Plain report.** Counts, not adjectives. Say what holds, what is next, and why.

If this repo has no team (no binding), or the locator says setup is needed, say so plainly rather than
inventing content.
