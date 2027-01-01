# The project team (experimental)

> **Status: experimental.** Built and used on one repository so far. The file
> shapes below may change in a later release; a change that affects an existing file will carry a
> **Migration notes** section in `CHANGELOG.md`.
>
> **Claude Code only.** bakehouse is a Claude Code plugin. It works with or without Permanence
> installed, and it never reads or writes Permanence's files.
>
> **Opt-in by file.** A repository takes part only when it holds `.team/binding.json` (a repository
> another party owns: its sidecar folder holds the binding). With no binding, the team commands stop
> and say so.
>
> Script paths on this page, `runtime/<script>`, are in the plugin's folder (`${CLAUDE_PLUGIN_ROOT}`
> in a command or agent body).
>
> **Python.** The tools need Python 3.10 or later; a tool or `bakehouse` started under an older `python3` runs
> under the first 3.10 or later that runtime/python-check.sh finds (`python3.14` down to `python3.10` on PATH, then
> `/opt/homebrew/bin/python3` and `/usr/local/bin/python3`), and stops with one line naming each Python tried when
> there is none. The plugin's hooks run the first
> `python3` on the hook's PATH and load under Python 3.9 too (macOS's `/usr/bin/python3`), so the dispatch gate
> and the session start keep working there. So do the ledger writers the hooks start (`ops-event.sh`, `ops-gap.sh`,
> and `predict-gate.sh` when the git hook starts it): they run the first `python3` as found, even when a tool started them.

## What it is

The PM role (`skills/pm/SKILL.md`) holds the thread for one owner. The project team is what the PM
hands work to: named roles, filled by agents, running two jobs behind gates, plus a health watch
that says where to look. The `dev-team` skill is the playbook for running it: whether to do a piece of
work yourself or hand it to one agent or several, which model, and which checker to pass before a
finding or a change ships.

| Command | What it does |
|---|---|
| `/bakehouse:health` | Rewrites the repo's health register and lists the parts that are ready for a refactor. Also lists the `shortcut:` markers it finds in the code. It never starts work. |
| `/bakehouse:refactor <part>` | Restructures one part. Every step must leave outputs byte-identical, except a meaning change the owner named in advance. |
| `/bakehouse:change <work-order id>` | Makes the tool do something new, or fixes a defect. The engineer writes every expected output move before its first edit; any move not predicted stops the job. |

Each command runs a preflight first and stops before any work if the binding is wrong.

## Where the team's files live

One module, `runtime/locator.py`, finds every file. It takes the project folder from the working
folder (or the folder it is given), and asks `git rev-parse --show-toplevel` for the repository. It uses
`CLAUDE_PROJECT_DIR` only when that folder is in no git repository: the harness sets the variable for
plugin hooks, not for Bash tool commands or git hooks, so the repository git runs in comes first.
The session-start hooks (`runtime/session-start.py`, `agent-roles.py --check-new`) give the locator
`CLAUDE_PROJECT_DIR` itself, else their hook input's `cwd`, else the process cwd: after a compaction a
hook's process cwd is wherever the shell last was, not the project. The dispatch hook (`runtime/agent-roles.py`) first asks about the working folder its hook input
names. When that folder's repository has no team, it asks about `CLAUDE_PROJECT_DIR` (the folder the session
was started in), so the stricter of the two holds. The running plugin's own agents (`agents/` in the plugin
folder, named `<plugin>:<agent>`) always count as installed, because a hook that runs proves its plugin is
switched on. For other plugins it reads the switch-on (`.claude/settings*.json`) and an install for the
working folder's repository root: a local-scope install, then a project-scope one (each names that root as
its `projectPath`, compared resolved), then a user-scope one. There is no registry. The files live in three places:

1. **Project facts**, committed with the project: `.team/` in the repository. A repository another
   party owns keeps them in a sidecar folder instead, named by its git config `bakehouse.sidecar`.
2. **Team records**: the records folder, a git worktree of an orphan branch of the project repository,
   in a sibling folder. Its git config `bakehouse.records` names it; `bakehouse setup` makes it. The
   locator accepts it only when it is outside the project tree and checked out on the branch
   `bakehouse-records`; a relative pointer is read from the repository root. It refuses a records folder
   that is a separate clone, or a worktree of a repository that is neither the project's own nor, for a lane
   clone, its main clone (judged as `bakehouse setup --pointer` judges it): records committed there would
   never reach the project. `bakehouse record commit` and a seal without `--repo` name a folder in a
   separate clone as that.
3. **Machine state**: the machine folder, `$XDG_STATE_HOME/bakehouse`, else
   `~/.local/state/bakehouse` (`BAKEHOUSE_MACHINE_DIR` replaces it). It holds the logs, the locks, the
   seen-agents file, the personal role table, the role choice and the beat's loop files (`beat/`, one per session).
   It is never in git.

| File | Where | Holds | Written by |
|---|---|---|---|
| `binding.json` | `.team/` | the repo's facts for the team | the owner, with the PM |
| `OPERATIONS.md` | `.team/` | the ops ledger's rules | the owner, with the PM |
| `approvals.json` | beside the binding | approvals for work in a repo another party owns | the owner, with the PM |
| the register (`registers/<binding.register>`) | records | each part's health signal, state and decision | the signal command; decisions by the owner |
| the driver register (`registers/<drivers.register>`, default `drivers.json`) | records | each driver family seen in 2 or more run folders, its coherence, state and decision | `runtime/driver-signal.py`; decisions by the owner |
| `ops/events.jsonl` (and `ops/events/<writer>.jsonl`) | records | the ops ledger | `runtime/ops-event.sh` only |
| `FORMAT` | records | written when the old single files are frozen: the number 2 and each frozen ledger's sha256 ([One records file per writer](#one-records-file-per-writer)) | `bakehouse setup migrate` |
| the run folders (`runs/<record folder>/`), in records mode | records | each job's record: prediction, baseline, measured files, findings | the agents; committed with `bakehouse record commit` |

### Where the run folders live

A run folder (a record folder) holds one job's prediction, baseline, measured files and findings. The
binding's `runs` field says where the run folders live. `runtime/locator.py` `runs_location` gives the one
answer, and every reader of a record folder asks it: close, seal, records-check, the two signals and the
role hook.

1. **Records mode** (`"runs": "records"`, or a binding with no `runs` and no `reviews`). The run folders
   are `runs/<record folder>/` in the records worktree, on the `bakehouse-records` branch. They are never
   on a code branch, so they never ship in a project's release.
2. **Tree mode** (`"runs": "tree"`, or a binding with `reviews` and no `runs`). The run folders are
   `<reviews>/<record folder>/` in the code tree, as before this field existed. Preflight notes a
   binding that is in tree mode only because it names `reviews`: add `"runs": "tree"` to say so.
3. **Local mode** (`"runs": "local"`). The run folders are `<reviews>/<record folder>/` in the checkout,
   as in tree mode, and never committed: the project's `.gitignore` names the folder. Preflight check 3
   fails when git does not ignore it, or holds a file under it. Every reader reads the folders from disk.
   Git holds no history of the record, so close judges its order only by its seals: close refuses a
   record with a prediction that is not sealed (`predict-gate.sh seal`, `seal-code`). After its close a
   work order's folders may be deleted, and no bakehouse check fails (below, "The close receipt").
   `bakehouse record commit` has nothing to commit in this mode.
4. `"runs": "records"` beside a `reviews` field fails preflight. So does any other `runs` value. Close
   and the other readers refuse such a binding too.
5. In records mode, bakehouse's pre-commit check does not run in the records worktree. So a record file is
   committed with `bakehouse record commit <record folder> -m <message>`. It runs the pre-commit
   hook's own check on that folder, then commits that folder only (docs/TOOLS.md). A plain `git commit` in
   the records worktree is not checked at commit time: bakehouse's hook launcher skips the records branch.
   Close still checks the record.
6. Do not change the mode while a work order is open. Close reads the record only where the mode says.
   After a switch, close finds no record folder for that work order and refuses. A work order that
   is already closed stays closed: `bakehouse status` reads the ledger, not the record folder.
7. Nothing moves an existing record. The records of work orders closed in tree mode stay in the code
   tree.

**The close receipt.** A record is used when it is made and at its close, and never after.
`predict-gate.sh close` writes, on its `work-order-closed` event, a `receipt`: what later readers need
from the record, read once at close (`runtime/records-check.py` `receipt`). It holds no file contents.

| Field | What it holds | Who reads it |
|---|---|---|
| `folders`, `steps` | the work order's record folders, and its step folders | records-check, health-signal |
| `jobs` | the jobs its folders mark | records-check |
| `flags` | records-check's rule (b) and (c) flags, as found at close | records-check |
| `measuredAt` | the latest measured file's commit time, when the code-order rules judge the record | records-check, rule (a) |
| `baselines` | for a sealed work order: why a measured seal's baseline is not the one in the record, or null (an override never clears it) | records-check, rule (a) |
| `kill` | per mutations file: `{gate: [killed, survived]}` | records-check's kill rate |
| `findings` | per folder: one list of path-like tokens per paragraph that matches `reviewFinding` | health-signal, mapped to parts when it runs |
| `ground` | per run folder ground reads: its `findings*.md` files (`[folder in it, name]`, so the door sees a `findings-fixN.md`) and its serious findings (`[id, severity, site, origin]`, the lines as written) | `bakehouse ground` and the door (look-findings, fast-findings, fix rounds, troubled work orders) |
| `drivers` | per run folder with a driver: each driver's path, name, lines, whether Python's tokenizer refused it, and its tokens (zlib, base64); and what was skipped | driver-signal |

Each part is made by the reader that uses it, by the rules it reads the folders with (`bakehouse_ground.py`
and `driver-signal.py` `receipt_part`). A close whose event carries a receipt is judged from it:
health-signal, ground (so the door) and driver-signal, in every mode, and records-check in local mode
only, never read the folders it lists again, so in local mode `records-check --deletable` lists them and
deleting them changes no count and no route. In tree and records mode records-check never reads a receipt:
it judges each close from its folders as before (a file the close hashed that is changed or gone afterwards
makes the close `hash-mismatch`), so a close with a receipt (its own or backfilled) reads
what it would read with none (an overridden close with no sha256 reads as an override; any other close
with no sha256 reads `hash-mismatch`), except that a close event whose receipt is not one close writes
(another purpose, a missing or wrong-typed key, or a malformed inner part: BK51) reads `not-its-record` in every mode.
A hand-written event with close's purpose and a
well-shaped receipt passes that check. In local mode records-check then judges the close by every check its
files still allow (BK49): a note with no sha256, not overridden, reads `hash-mismatch`; a hashed file outside
the work order's folders reads `not-its-record`; each hashed file that still exists is hashed again and its pair
goes through predict-gate's own check; a file that is gone is skipped, so a deleted folder is no mismatch.
The files close hashes and the step folders are taken from the work order's folders still on disk, whatever the
receipt lists, so a note that leaves out a file that still exists reads `hash-mismatch`; a receipt step whose
name does not fit the work order's step form is no step of it. A local folder is never in git, so two things
cannot be proved: a correctly named step folder that is gone, and a file absent from a folder still there (deleted
after a real close, or never made, as a measured file of a record never measured). Both are a named limit, and
checking close's own ledger commit is the proper fix (BACKLOG 43). That the other readers trust a well-shaped receipt in every mode is a
named limit. The
receipt is final: a file written, after the close, into a folder the receipt lists is
read by no reader, so a re-check after a close goes in its own folder. A folder of the work order the receipt
does not list (written after the close) is read and judged as before. A folder whose name holds several work
orders is read from receipts only once every one of them has a receipt that lists it, and then from the latest
of those closes; until then it is read as before, so the open work order's later files in it count
(`records-check.py` `kept`, the same rule `--deletable` uses). A later close of the same work order keeps
every part its previous receipt holds of a folder it no longer finds, such as a local folder deleted after
the first close (`records-check.py` `carry`). An open work order is read from its folders, as before. A close made before receipts is
judged from its folders, as before, until it is given a receipt (below, "Receipts for closes made before
receipts"). A close that cannot make its receipt still closes, with a note, in
tree and records mode; in local mode it is refused.

A receipt counts only on close's own event (its purpose, "work order closed behind the predicted-moves
gate") with every field above of its type, and its `findings`, `ground`, `drivers`, `kill` and `flags` parts of
the shape their readers read (BK51); any other receipt makes the close `not-its-record`, and every reader then reads its folders
as for a close with none. `ops-event.sh` writes a receipt (`OPS_RECEIPT`, or `OPS_RECEIPT_FILE`, a file holding
it) on no event but `work-order-closed` and `close-receipt` (below). Close and the backfill send it by a
temporary file, removed after the write, because Linux caps one environment string at 131,072 bytes (BK50). `--deletable` lists a folder
only when every work order its name holds is closed with a receipt that lists it, and the register judges
none of those closes open. In local mode a
`test-added` disposition's order (the test changed after its findings) is not judged, because a file on
disk has no time a rewrite cannot move; the register warns with each such row. The `drivers` part's size
is about that of the drivers compressed: a median of 8 KB and at most 65 KB per run folder, measured over 403 run folders with drivers.

**Receipts for closes made before receipts.** `records-check.py --backfill-receipts` gives such a close its
receipt once, so its folders can then be deleted with nothing lost to any reader. It takes the latest close
of each work order at or after the window's start (`--since`, else `records.since`, else `windowDays` before
`--as-of`) that has no receipt. It makes the receipt with close's own function (`predict-gate.py`
`close_receipt`), from the record folders as they are now. It writes it on a `close-receipt` event of its own,
purpose "close receipt for a close made before receipts", whose `close` field is the time of the close it
belongs to. It never writes a second `work-order-closed` event, because `bakehouse status` would count it as a
close and rule (a) would judge it by its new time; and it never edits an existing event. A `close-receipt`
event counts only when it follows the latest close and names that close's time (`records-check.py`
`receipt_of`); a later close is judged by its own receipt. It writes nothing for a close that rule (a) judges
`hash-mismatch` or `not-its-record` today (a receipt would hide that: it clears the checks of what close
hashes, and in local mode nothing is hashed again), for a
refactor, or for a work order with no record folder. Without `--write` it lists what it would write and
writes nothing; a second run finds each receipt and writes nothing. Run it in the runs mode the readers will
use afterwards, before any folder is deleted: a file written into a folder after its close is in the
receipt, because the receipt is made now.

### One records file per writer

**The problem.** Each ledger on the records branch was one file. Two people on two machines appended to
the same file. The second push was refused, because it was not a fast forward. A merge then conflicted,
or, with a line-union merge, reordered lines and broke the ops ledger's hash chain.

**The fix (bakehouse 0.8.0).** Each machine appends only to its own files. Two
machines then never write the same file, so a plain `git pull` merges their records with no conflict.

1. **The writer id.** Each records worktree has one writer id, in its repository's own git config
   `bakehouse.writer` (`git config --local`; a global or system value is never used).
   - `bakehouse setup` in the main clone sets it when it is unset.
   - `bakehouse setup --writer <name>` sets `<name>`: 1 to 32 letters, digits or hyphens. Without
     `--writer`, setup sets `w` followed by 8 random hex characters.
   - Setup never changes an id that is set. A `--writer` that differs from it is refused.
   - A lane clone's records worktree is its main clone's records worktree. So every lane on one machine
     shares the main clone's writer id.
2. **The layout.** Each of the five ledgers has its single file and a folder of writer files.
   The folder is the single file's path without `.jsonl`.

   | Ledger | Single file | Writer files |
   |---|---|---|
   | ops ledger | `ops/events.jsonl` | `ops/events/<writer>.jsonl` |
   | lane ledger | `ops/lanes.jsonl` | `ops/lanes/<writer>.jsonl` |
   | decision ledger | `decisions/ledger.jsonl` | `decisions/ledger/<writer>.jsonl` |
   | spend ledger | `spend/ledger.jsonl` | `spend/ledger/<writer>.jsonl` |
   | ratification ledger | `ratifications/ledger.jsonl` | `ratifications/ledger/<writer>.jsonl` |

   - A tool appends to its own writer's file (`runtime/locator.py` `writer_file`). A records folder with no
     writer id is written in the single file.
   - With a writer id, `bakehouse record ops`, each seal, revise, retire and seal-code, and a sync commit
     the last lines of `ops/events.jsonl`, each sealed line with its `Sealed-line` trailer.
   - The hash chain is unchanged. Each ops writer file is its own chain. A seal's anchor commits that
     writer file, by path. `predict-gate.sh verify-chain` reports each file on its own line.
   - **A large file closes by itself.** Once a writer's file has 256 KB and the records worktree's HEAD holds
     every line of it, the writer's next line starts the next file (`runtime/locator.py` `line_file`). A push
     then carries a small file, so the host's copy of the records grows slowly. A project has nothing to run
     or set, and the writer id stays as it is. Each of the five ledgers changes file on its own.
   - The next files are `<writer>0-0002.jsonl`, `<writer>0-0003.jsonl` and so on. Each name sorts after the
     one before it, so the files read in the order they were written, on an older bakehouse too. A writer id
     over 26 characters is shortened in these names and gets a hash.
   - While a line of the file is in no commit (a door row, or a seal whose anchor failed), the writer goes on
     in that file. All files of one writer share one lock, so two commands at the same moment agree on the file.
   - Limits. A session that still runs bakehouse 0.18.85 or older goes on in the old file: reload every open
     session after the update. `bakehouse sync` names a line such a session added to a closed file, and
     `bakehouse record ops` commits it. A writer id that ends in `0-` and four digits reads as a next file of
     the writer named before that ending, so two writers with such names would share files. An older bakehouse
     also reads a backfilled answer in the old file as later than a real one in the next file. A records folder
     with no writer id keeps its single file, however large.
3. **The read order.** Every reader reads the single file first, then every writer file, sorted by
   name (`runtime/locator.py` `ledger_files`, the one helper every reader uses).
   - A writer file is read from disk, and also from the records worktree's HEAD. So a deleted writer
     file is still read as git holds it.
   - Order rules (for example "the prediction was sealed before the code") are judged within one
     writer's files, in the order they are read. They are never judged across writers by timestamp.
   - A work order whose events began in the single file and go on in a writer file reads in that
     order. So its seal and close order holds across the two.
4. **Freezing the old single files.** `bakehouse setup migrate [--writer <name>]` freezes them, for a
   project where an older bakehouse may still write. It runs once per project, in the main clone or a
   lane clone. A project needs no such step to write one file per writer.
   - It writes `FORMAT` at the records root. `FORMAT` holds the format number (2), the bakehouse
     version that reads it (0.8.0), and the sha256 of each of the five single files. A single file that does not exist is recorded as `absent`.
   - It commits `FORMAT` in the records worktree only, by path. After that commit, it sets the writer
     id when it is unset. A refused migration changes nothing, the writer id included.
   - From then on the five single files are frozen: no tool appends to them again.
   - It is refused when the records worktree has uncommitted changes to tracked files. The ops ledger
     is often one of them, because only the seal anchors and closes commit it.
   - The refusal names how to commit each file. The ops ledger goes through `bakehouse record ops`.
     The other single ledger files go through `bakehouse record ledgers`. Any other file gets a git line,
     and that line never lists the ops ledger.
   - A sealed, revised or retired line that no commit holds goes into git only through a seal's
     anchor, with its Sealed-line trailer. So `bakehouse record ops` refuses such a line: seal again,
     then run the migration again.
   - It is also refused when a single file exists but git does not hold it (untracked). Such a file
     would be frozen on this machine only, and every other clone would then refuse. Commit it first,
     as the refusal names.
   - A second run changes nothing and says so.
   - Order: every machine moves to bakehouse 0.8.0 first (limit 2, below). Then one person migrates
     and pushes the records branch. Each other machine pulls it and runs `bakehouse setup` in its main
     clone, which sets that machine's writer id.
   - Without it, a session that still runs an older bakehouse reads and writes the single files alone,
     so it does not see a seal, ask or wave in a writer's file. Reload every open session before its
     next records write, or run this command before the update.
   - Without it, bring two machines that both added lines to a single file level before the update: a
     hand merge of two chained ends breaks the chain.
   - A backfilled answer in a single file is not overruled by a later answer in a writer's file: ask a new
     decision.
   - A sync that would leave a frozen file changed merges and pushes nothing, and its line names the file.
     Save the lines the freeze did not see, then: when `FORMAT` came from the remote, `git -C <records>
     checkout <remote>/bakehouse-records -- <file>` and commit that file; when `FORMAT` is on this machine,
     `git -C <records> merge --no-ff --no-commit <remote>/bakehouse-records`, `git -C <records> checkout HEAD --
     <file>` and `git -C <records> commit --no-edit`. Then `bakehouse sync`, and record the saved lines again.
     For a file `FORMAT` lists as absent, `git rm -f` takes the place of `git checkout` (`git clean -f` when
     git does not hold the file). The sync's line prints the
     commands for the case at hand.
   - Two machines with no writer id write one shared file, until `bakehouse setup` runs on each.
   - A project whose records branch is already on its remote starts to sync by itself with this
     version, and pushes its earlier local records commits too.
5. **The refusals.**
   - A `FORMAT` this bakehouse does not know: every tool refuses, naming the bakehouse version that
     `FORMAT` says it needs.
   - A frozen file whose sha256 is not the one `FORMAT` records (or an absent one that now
     exists): every tool refuses, naming the file. This is how an older bakehouse, still writing the
     old path, is caught.
   - `FORMAT` missing on disk while the records branch's HEAD holds it: every tool refuses, naming
     `git -C <records> checkout -- FORMAT`. Without this, the tools would append to the frozen files.
   - With a `FORMAT` file, a records worktree with no writer id: every write refuses, naming
     `bakehouse setup`. Reads still work.
   
6. **The limits.**
   1. Until a later release splits the registers, only one person runs the health and driver passes.
      Each pass rewrites one register file (`registers/*.json`), so two people running them conflict.
   2. An older bakehouse on another machine still writes the old paths. The frozen-file check catches
      it at the next read. It cannot stop the write. So every machine moves to 0.8.0 before migrating.
   3. The writer id names a records worktree, not a person. Two people sharing one main clone share
      one id; one person with two main clones has two.
   - `TOOLS.md` is still one file.
   - The ops files (`ops/events.jsonl` and `ops/events/`) are committed by the seal anchors and the
     close's own commit. At any other time, `bakehouse record ops` commits this writer's ops file. It
     refuses while the file holds a sealed, revised or retired line that no commit holds (see
     [TOOLS.md](TOOLS.md)). `bakehouse sync` moves commits only, and it says how many of this writer's
     ops lines no commit holds, and why record ops cannot commit the file yet when it cannot.
   - Work-order ids are reserved across machines only when the binding has `tracker.reserve`
     ([Work-order ids reserved before use](#work-order-ids-reserved-before-use)). Without it, two
     machines can still pick the same work order id. Decision ids are not reserved.
   - Moving the records between machines: [Records sync](#records-sync).

### Records sync

**The problem.** One file per writer lets two machines write without touching each other's files. But
nothing moved the records between them. So each machine saw only its own work orders, decisions and
spend, until someone pushed and pulled `bakehouse-records` by hand.

**The fix (bakehouse 0.9.0).** bakehouse syncs the records branch at fixed
points. One function does it for every caller: `runtime/records_sync.py` `sync`. Where the records branch is not on a remote
and `setup migrate` has not run, nothing fetches, merges or pushes, and the sync makes no commit.

1. **The fixed points.**
   - After each seal, revise, retire and seal-code, once the anchor commit is made.
   - After each close. The close first commits its own line, by path, as an anchor does (the commit
     carries a `Closed-line: <sha256 of the line>` trailer, and a `Sealed-line: <sha256>` trailer for each sealed,
     revised or retired line of the file that `HEAD`'s file does not hold: a seal whose anchor failed). Then it syncs.
   - After each line `decision.sh` writes (an ask, an answer, an outcome, an unattended start or stop,
     a backfilled line) and each line `spend.sh` writes (a record, a wave open, close or raise), from bakehouse
     0.12.0. The tool first commits this writer's file, alone and by path: `decisions/ledger/<writer>.jsonl`
     or `spend/ledger/<writer>.jsonl`, with a plain subject such as `decisions: ask d20261121-f1d97f
     (decision.sh)`. It holds this writer's ops ledger lock around the commit, as every seal anchor and close
     commit does, so the commit never lands in the middle of a merge or another lane's anchor. Then it syncs,
     outside the lock. The commit is never signed, as the sync's own local steps are not. A commit that
     finds its line already committed by another call's commit (two asks at once, say) is not a failure: it
     says nothing and syncs. A commit that fails is one line on stderr, naming why; the line stays in the file, the
     next commit of that file carries it; the file is unstaged again, so it never goes into another
     commit (a merge's, say); and that time there is no sync. A sync that fails is its one
     `bakehouse sync:` line on stderr. Neither changes the tool's exit code or its stdout. So each line
     waits for a sync: normally under a second, at most the 20-second bound. A sync skipped because another
     sync holds the sync lock leaves the line local until the next fixed point; `bakehouse status` shows it in
     `sync.waiting`. A backfill makes one commit and one sync per line. A refused ask
     writes no ask line, so it commits nothing (its `gate-refused` line is in the ops files, left to the
     anchors). `DECISIONS.md` is never committed: setup's `.gitignore` names it.
   - At session start (`runtime/session-start.py`). The session always starts, whatever the sync does.
   - After `bakehouse record ledgers` commits (the PM skill's records commit, `skills/pm/SKILL.md`): it commits
     the ledgers' files, `modes/`, `TOOLS.md`, `registers/drivers.json` and `plan.md` by name, then syncs.
   - After `bakehouse record register` or `bakehouse record ops` commits: each commits its own files by name (the
     health register, with `registers/records.json` while the records branch's `.gitignore` does not name it; this writer's ops ledger file), then syncs.
   - `bakehouse sync [--repo <folder>]`, run by hand. It moves commits only: anything else in the records
     worktree is committed first, a run folder with `bakehouse record commit` and the rest with
     `bakehouse record ledgers`.
2. **The steps.** In the records worktree, the sync:
   1. takes the sync lock, the file `bakehouse-sync.lock` in the records worktree's git folder. When
      another sync holds it, this sync skips. Only `bakehouse sync` says so. Lanes on one machine share
      the records worktree, so they share the lock.
   2. stops committing the derived register, once (point 4 below).
   - Steps 2 and 4's merge (with its abort) hold this writer's ops ledger lock, the lock every seal
     anchor and close commit holds. So a seal or close in another lane waits for them, and never
     commits in the middle of a merge. The network steps do not hold it.
   3. finds the upstream (point 3 below). With no upstream and no remote, it does nothing and says nothing.
   4. fetches the upstream branch, merges it, and pushes. It always merges and never rebases: writer
      files never overlap, so a merge is clean.
   5. A push refused because the remote moved: it fetches, merges and pushes once more.
   6. A merge with a conflict: it aborts the merge, keeps the local commits, and names the files.
3. **How the upstream is found.**
   - First, the records branch's own upstream: git config `branch.bakehouse-records.remote` and
     `branch.bakehouse-records.merge`. Setup sets it when it makes the records worktree from
     `origin/bakehouse-records` (`git worktree add --track`).
   - Else, when `origin` already holds the records branch (this clone has
     `refs/remotes/origin/bakehouse-records`): `origin`, and that branch. This covers a records worktree
     made from a local branch with no upstream set. The sync does not set the upstream; it finds it
     again each time.
   - Else nothing: the sync does nothing and says nothing. So a sync never publishes a records branch
     that origin does not have yet (a new orphan branch, made with `--no-remote-check`, for example).
     The first publish is the owner's, by hand, once:
     `git -C <records> push -u origin bakehouse-records`. From then on the sync finds that upstream.
   - The fetch names the branch (`+refs/heads/<branch>:refs/remotes/<remote>/<branch>`), so a
     single-branch clone works too.
4. **The derived register is not committed.** `registers/records.json` is rewritten by records-check
   from a code ref on each machine. Two machines on different branches write different ones, so a
   pull would conflict on it. The sync has it ignored (a line in the records branch's `.gitignore`)
   and removed from git, in one commit.
   - A new migration does this, in its own commit just before the `FORMAT` commit. A migration that is
     refused takes that commit back too.
   - A project migrated under 0.8.0 has it done by its first sync.
   - records-check still writes the register to disk. Nothing reads it from git history.
5. **It never blocks and never prompts.**
   - Every network command runs with `GIT_TERMINAL_PROMPT=0`, an empty `GIT_ASKPASS` (so no askpass
     program runs: not `GIT_ASKPASS`, `core.askPass` or `SSH_ASKPASS`) and `GCM_INTERACTIVE=never`.
   - For SSH it adds `BatchMode=yes` and `ConnectTimeout=10`, through `GIT_SSH_COMMAND`. When the
     owner set `GIT_SSH_COMMAND`, `GIT_SSH` or `core.sshCommand`, that is left as it is, and the
     bound below still holds.
   - The network steps of one sync share one bound of 20 seconds. A step still running then is stopped,
     with every process it started in its process group.
   - The local steps (the register's commit and the merge) run with `commit.gpgsign=false` and
     `merge.autoStash=false`, so they never ask for a passphrase and never stash writer lines away.
     They have no time bound of their own. A git hook the owner added to the records worktree can
     still wait or ask.
6. **A failure.** The commits stay local, and the next fixed point tries again. The tool's own result
   and exit code do not change: the seal, the close or the session start still succeeds. The caller
   prints one line, which starts `bakehouse sync:` and then names why:

   | Reason | When |
   |---|---|
   | `offline` | the remote cannot be reached, or gave no answer within the bound |
   | `no credential` | the remote asks for a login git cannot give without asking; or the token file has no value for its key |
   | `refused` | the push was refused, and still refused after the one retry |
   | `conflict` | the merge conflicts, or staged changes in the records worktree block it; the line names the files. Merge by hand (or commit or unstage them) in the records worktree |
   | `failed` | anything else, with git's own line |

   The last failure line and its time are kept in the records worktree's git folder
   (`bakehouse-sync-failure.json`), never in a tracked file. A sync that ends level clears them.
   `bakehouse sync` exits 1 on a failure, and 0 otherwise.
7. **A token the user provides.** `bakehouse setup --token-file <path> --token-key <NAME>
   --token-user <name>` (main clone; all three together).
   - Setup stores only the three values in the records worktree's local git config (`git config
     --local`): `bakehouse.tokenFile` (the file's absolute path), `bakehouse.tokenKey` and
     `bakehouse.tokenUser`. These are a path and two names. The token itself is never stored.
   - The file is the user's own `KEY=VALUE` file. A line may start with `export `. A line starting with
     `#` is a comment.
   - Setup refuses a token file inside the records worktree: a commit there of more than one file by
     path (a `git add -A`, say) would commit it.
   - At each sync, bakehouse reads the token from the file. It gives the token to git for each network
     command only, through an inline credential helper set with `git -c credential.helper=...`. The
     token travels in that command's environment, never in its arguments, which other users can see.
     An empty `credential.helper` comes first, so no helper git is already configured with (a
     keychain, for example) is asked, and none stores the token.
   - The token is never written to git config, a remote URL, the keychain, a log, `bakehouse status` or
     any output. A failure line names the file and the key, never the value.
   - A missing file, a missing key or an empty value: one `no credential` failure line ("token file
     <path> has no <KEY>"). The sync goes on without the token.
   - With the three unset, the sync uses whatever login git already uses.
8. **`bakehouse status`** shows it: the `sync` field ([Reading team state](#reading-team-state)). The
   plain output prints one line when local records commits are waiting to be pushed.
9. **The limits.**
   1. A push needs git to reach the remote without asking: give setup a token file, or use a login git
      already has. Without one, the sync reports `no credential` and carries on.
   2. An offline machine sees the other machines' records only at its next successful sync.
   3. `bakehouse status` is only as current as the last pull. It reads local refs, and never asks the
      remote.
   4. A file two machines both write conflicts, and stops every sync until it is merged by hand. Writer
      files never do. The health and driver registers (`registers/health.json`, `registers/drivers.json`)
      can (limit 1 of [One records file per writer](#one-records-file-per-writer)).
   5. The token is in the environment of what git starts for that fetch or push (a pre-push hook, ssh),
      and the helper gives it for any host that asks.
10. **A second machine.** On each other machine, once, by hand:
    `git -C <records> pull --no-rebase`, then `bakehouse setup` in its main clone (which sets its
    writer id). From then on the sync moves its records.

### Work-order ids reserved before use

**The problem.** Two people on two machines both take the next work-order id from the tracker. Both
open the same id, say A1254. Their records then mix under one id: seals, closes and decisions for two
different pieces of work.

**The cause.** Before 0.10.0, bakehouse did not hand out ids. Each machine found the next id by
reading its own branches. A second machine's branches are not there until they are pushed. So two
machines can pick the same number.

**The fix (bakehouse 0.10.0).** An id is reserved on the records branch, through the remote, before
the tracker row is written. It is on only when the binding has `tracker.reserve`. Without it, nothing changes. An id is
reserved by a writer, so the records worktree needs a writer id.

1. **The binding field.** `tracker.reserve` is `{"prefix": "<prefix>"}`, for example
   `{"prefix": "A"}`.
   - An id is the prefix and a number: `A1262`.
   - A tracker id with one letter after the number counts as its number: `A1063b` counts as 1063.
   - The prefix is 1 to 16 letters, hyphens or underscores, and starts with a letter. Preflight check 2
     fails any other shape, for every job.
   - The prefix and a number must match `tracker.id`: check 2 fails when `<prefix>1` does not.
2. **The floor: `bakehouse reserve --start [--repo <folder>]`.** Run it once per project.
   1. It syncs the records branch (as `reserve` does, point 3 step 1).
   2. It fetches each remote of the main clone, one at a time, each within its own bound of 20 seconds.
      The records token goes only to the remote whose URL is the records upstream's; the others use the
      user's own login, with no prompts. A remote it cannot fetch stops it, named: fetch that remote by
      hand, or remove it.
   3. It reads the tracker file (`tracker.file`) on every local and remote-tracking branch of the main
      clone, and takes the highest id number there.
   4. It writes that number to `reservations/FLOOR` (JSON: `floor`, `writer`, `time`, `branches`),
      commits that file alone, by path, and pushes it.
   - Every id at or under the floor counts as taken. One file covers every id used before
     reservations.
   - It reads only the branches of this clone: its local branches, and the remote-tracking branches
     its fetch brings. Nothing needs pushing for the floor.
   - A branch that is only in a lane clone is read once the lane clone is a remote of the main clone:
     `git -C <main clone> remote add <lane> <lane clone path>`. `--start` then fetches it from disk.
     `--start` refuses when any remote of the main clone cannot be fetched, so remove the remote of a
     lane clone that is deleted.
   - A branch that is only on another machine is read when that machine runs `--start`. Each run raises
     the shared floor from its own branches.
   - A later `--start` raises the floor, and never lowers it. When this clone's branches hold an id
     above the recorded floor, it commits the new `reservations/FLOOR` and pushes it, the same way a
     reservation is pushed (point 3, step 4). Otherwise it changes nothing and says so.
3. **A new id: `bakehouse reserve [--repo <folder>]`.** It prints the next free id on stdout, and
   records it.
   1. It syncs the records branch. If the sync cannot reach the remote, it refuses and says why: an id
      needs the remote.
   2. It takes the highest number among the reservations and the floor, and adds one.
   3. It writes `reservations/<id>` (JSON: `id`, `writer`, `time`) and commits that file alone, by path.
   4. It pushes. If the push is refused because the remote moved (a race), it fetches. It takes its own
      reservation commit back (below). Then it merges the remote.
      - The remote now holds `reservations/<id>`, or a floor at or above the id: it goes back to step 2.
      - Otherwise: it commits the same id again, on top of the merge, and pushes again.
   5. At most 5 pushes. Then it refuses and says so.
   - **Taking a commit back.** The commit must have one parent and hold only its one file. At the tip
     of the records branch, the branch moves back to its parent. Under a later commit (a seal in another
     lane, for example), a new commit puts the file back as the parent had it (for a reservation:
     deleted), by path, under the writer lock. Any other shape stops reserve, which names the repair:
     `git -C <records> revert --no-edit <commit>`.
   - A push declined by a server hook or a protected branch is not a race: reserve refuses, says so, and
     does not retry.
   - A push with no answer within the bound: reserve refuses, and says the id may be on the remote all
     the same. Such an id is burned: it is never handed out twice.
   - Any refusal takes the unpushed reservation commit back, so the id is not committed locally.
   - Interrupted between its commit and its push (killed, for example), reserve leaves the commit.
     The next `reserve` or `--start` takes back this writer's reservation commits that the upstream does
     not hold, before its sync, so the sync never pushes them.
   - Token settings that are wrong (`bakehouse setup --token-file ...`) refuse, naming them.
   - `reserve` refuses until `--start` has run, naming it.
4. **The lock.** `reserve` and `--start` hold the sync lock (`bakehouse-sync.lock`, in the records
   worktree's git folder) from their sync to their last push. They wait up to 25 seconds for a sync
   that holds it.
   - Why the sync lock: every sync takes it. So no sync at a fixed point merges or pushes between the
     reservation commit and its push, or while a losing commit is taken back. Two reserves on one
     machine share the records worktree, so they share the lock and run one after the other.
   - The writer lock (this writer's ops ledger lock) is held only for each local step that moves the
     records branch: the commit, the take-back and the merge. A seal or close in another lane then waits
     for those steps only. It never waits on the network.
   - The network steps run as the sync's do: no prompts, the same token, and one bound of 20 seconds
     for `reserve`'s own steps, after the sync's.
5. **Preflight `change <id>`** (check 7). When reservations are on:
   - an id with a reservation passes;
   - an id at or under the floor passes;
   - any other id fails, naming `bakehouse reserve`;
   - no floor yet fails, naming `bakehouse reserve --start`;
   - an id that is not the prefix and a number fails;
   - a reservation by another writer is a note, not a failure: one person may move between their own
     two machines.
   - Preflight reads the records branch as this machine has it. A reservation made on another machine
     is seen after the next sync (session start runs one).
   - Check 8 (BK3), with or without reservations: an id that is the first tracker id of a commit subject
     older than its tracker item fails, naming those commits. It is the rule close gives a commit to a work order
     by (locator.py `names_wo`), so a subject that names the id only after another id (`B1: what moved to BK8`)
     is not counted. The item's first commit is the oldest commit of the
     tracker file whose copy holds the item's `id:` line; commits from it on are the work order's own.
     `bakehouse setup` notes a tracker id form that already matches commit subjects, with the count, so a
     project can pick a clean prefix before its first work order.
6. **The order on a project.** Run `bakehouse setup` first, which sets the writer id. Then add `tracker.reserve` to the
   binding: `--start` reads the prefix from it. Then run `bakehouse reserve --start`. Between the last
   two, `/bakehouse:change` fails preflight check 7 ("no floor"). From then on, the PM runs `bakehouse
   reserve` before it writes each new tracker row, and writes the id it prints.
7. **The limits.**
   1. An id needs the remote. Offline, no new work order can start.
   2. An id handed out by `reserve` and never used stays taken.
   3. The tracker row and the reservation can still disagree, if someone writes a row by hand.
      Preflight catches it at `/bakehouse:change`.
   - `reserve` does not write the tracker row. The PM writes it, on the product branch, as before.
   - Ids already used are not rewritten, and get no reservation file: the floor covers them.
   - Decision ids are not reserved.
   - The floor is only as good as the branches `--start` could read. A branch only in a lane clone
     counts once that lane clone is a remote of the main clone. A branch only on another machine counts
     when `--start` runs on that machine.
   - Without `fcntl` (native Windows) there is no sync lock and no writer lock, as for the sync: two
     reserves on one machine at once can then pick the same id, and the push race decides.

## Lanes

A lane is one line of work running beside others in the same project, on the same machine: usually its
own clone, its own branch and its own session. Lanes let one person run two or three work orders at once.
A second person, or a second machine, has its own main clone ([Getting started, section 10](GETTING-STARTED.md#10-a-second-machine-or-a-second-developer)).

**The PM decides the lanes.** How many lanes run, which work orders may run side by side, and when a lane
merges are the project PM's judgement. No tool decides them. Two work orders that change the same files
should not share a time slot. The ledger has an event to record that judgement (`footprint-judged`).
The binding can name runs that must never run in parallel: `gates.oneAtATime` ([The binding](#the-binding)).

**How many lanes.** As many as the owner asks for, within two limits:

- **Safe.** Lanes side by side change different files.
- **Efficient.** Each extra lane must make the whole faster. When the machine is the bottleneck, open
  no further lane, and say why. The lane ledger shows it: heavy jobs waiting longer (`resource-waited`)
  or running longer (`resource-started` to `resource-ended`) than before the lane opened.

**The lane habits.** They are the PM's, and a project's own instructions win over them:

- Whichever lane merges second re-measures before it closes (`remeasure`).
- A lane that cannot run yet does preparation that changes no code.
- Refresh a lane from the default branch before its first prediction is sealed.
- Check each lane against something live (its branch, its last commit, its session) before reporting
  on it.
- Say at once when a lane is not moving the owner's outputs.
- At close, audit the lane's folder: nothing unmerged and nothing untracked. Check that nothing is using
  it (no session, no running job). Then delete it.

**What bakehouse gives a lane:**

1. **One set of records.** A lane's clone writes to the main clone's records, so there is one history.
   Before any team tool in a lane clone, run `bakehouse setup --pointer <main clone>`. Without it, every
   team tool there refuses. Plain `bakehouse setup` in a clone that looks like a lane refuses too, and
   names `--pointer`.
2. **Its labels.** Each lane's commands carry `BAKEHOUSE_LANE=<lane>` and `BAKEHOUSE_WO=<work order id>`.
   The change and refactor briefs say so, with the PM filling in the lane.
3. **A lock per lane.** `bakehouse run heavy-run.sh <resource> <command>` runs one heavy job, such as the
   full test suite, under the lock `<resource>.lane<BAKEHOUSE_LANE>` in the machine folder's `locks/`
   (`main` when the variable is unset). Heavy jobs in one lane take turns. A lane never waits for
   another lane. Both lane scripts, this one and the one in 4, are run through `bakehouse run`: another
   tool on the computer can hold an old copy of the script.
4. **A lane ledger.** `bakehouse run lane-event.sh <kind> [key=value ...]` appends one event to
   `ops/lanes.jsonl` in the records: `lane-opened`, `lane-closed`, `footprint-judged`,
   `resource-waited`, `resource-started`, `resource-ended`, `merge`, `remeasure`, `question-asked`,
   `question-answered`. `heavy-run.sh` writes its resource events itself. No tool reads the ledger yet; it is
   kept so waits and holds can become statistics later.
5. **Close across lanes.** Close orders a lane's code against its records by commit time, not ancestry,
   and judges code a merge brought in by that merge's lane parent. Close does not fetch: a measured
   seal whose commit is still only in a lane clone needs `git fetch <lane clone> <branch>`, or the
   merge, before the work order closes ([`PREDICT-GATE.md`](PREDICT-GATE.md), "Closing a work order").

**A lane, start to end:**

1. The PM judges the footprint: which files the work order changes, and whether another open lane
   changes them too.
2. Make the lane's clone, and in it run `bakehouse setup --pointer <main clone>`.
3. Run the job there, with `BAKEHOUSE_LANE` and `BAKEHOUSE_WO` on its commands, and heavy jobs through
   `bakehouse run heavy-run.sh <resource> <command>`.
4. Close it as the job says: `predict-gate.sh close <id>` before the pull request, then, after the merge
   into the default branch, `predict-gate.sh close <id> --merged` (`/bakehouse:change` steps 9 and 10).

**A lane review's record folder.** A review run in a lane names its record folder in the dispatch prompt itself,
not only in a brief file, on one `Record folder:` line with the full path on that same line. In tree mode that is
the lane clone's folder; in records mode it is the records worktree's runs/ folder. The lane clone has run
`bakehouse setup --pointer <main clone>` (step 2 above).

### Two product branches that follow one branch (`mainFollows`)

Some projects keep two product branches and one shared branch, usually `main`. The rule is:

- Engine changes merge into `main` when each work order closes.
- `main` merges into a product branch only between work orders, before the next work order's first baseline.
- `main` never merges into a product branch between a seal and its close. That merge changes `HEAD` after the
  measured seal, and close refuses it.

Why it matters: a work order whose first baseline is measured on a branch that missed `main` never measures
the other product's engine changes. The binding field `"mainFollows": {"branch": "main"}` turns on three
checks. Without the field, nothing below happens.

1. **The first baseline's seal refuses.** `predict-gate.sh seal <id> first <...>/moves.baseline.json` refuses
   when the tip of `main` is not an ancestor of the code checkout's `HEAD`. The refusal names the fix: merge
   `main` into this branch, then measure and seal the baseline again. In a lane clone it names
   `git pull <main clone> main`. A fix round's baseline, a prediction and a measured file are not checked.
   A seal again of a first baseline's same bytes (as "ANCHOR REFUSED" asks) is not checked again: its first
   seal was, and a merge then would change the baseline, which is never sealed.
2. **The session notice.** At session start, when `main` has N > 0 commits that touch the code roots and that
   this checkout's `HEAD` does not have, one line says so: "`main` has N engine commits this branch does not
   have: merge it in before the next work order's baseline". There is no line when N is 0.
3. **The note at close.** When `main` gained commits that touch the code roots after the work order's first
   baseline was sealed (another product's work order closed meanwhile), close still passes. It prints one
   note: this change and those commits are first measured together at the next work order's baseline. The
   commit compared is the one the first baseline's seal event records.

Which `main` is read: always the main clone's own branch, read in the main clone with no fetch. The main clone
is the repository of the records worktree. In a lane clone, the lane's own `main` and its `origin/main` are
never read, because they can be stale. A main clone with no such branch makes the seal refuse, naming it.

## Roles

A role names a job. An agent fills a role. A job dispatches `role:<job>:<role>`, for example
`role:refactor:engineer`.

| Role | Does | Shipped agent |
|---|---|---|
| `architect` | lays out a restructure-or-accept decision for one part | `bakehouse:architect` |
| `engineer` | makes one step of a refactor or a change behind that job's gate: byte-identical outputs for `refactor`, predicted moves for `change` | `bakehouse:engineer` |
| `reviewer` | reviews an engineer's diff in either job, `refactor` or `change`, and runs the risky case | `bakehouse:reviewer` |
| `absence-check`, `count-check`, `blast-radius` | check a claim of absence, a count, the reach of a change | `bakehouse:` and the role's name |
| `design-author`, `design-reviewer` | write and review a design | `bakehouse:` and the role's name |
| `expert` | an independent reading of one question about what a source means, standing in for a human expert in the project's field; it reads blind and advises, never rules; two of them, on two different models, are the readers of the `blind-readers` skill | `bakehouse:human-expert` |
| `code-review` | single-pass code review | none shipped; falls back to the built-in `general-purpose` agent |

Before R0.1 the agents `bakehouse:engineer` and `bakehouse:reviewer` were named `refactor-engineer` and `refactor-reviewer`; an older record that names those agents means these two. A dispatch by an old name in bakehouse's own namespaces (`role:refactor-engineer`, `bakehouse:refactor-engineer`, and the same for the reviewer) is refused, and the reason gives the new name. A bare `refactor-engineer`, or another plugin's (`acme:refactor-engineer`), is left alone: it may be the user's own agent.

Resolution checks these levels in order. At each level the key `<job>:<role>` is tried before
`<role>`. A level that names only agents that are not installed is skipped, and the skip is logged.

1. The repo binding's `roles`.
2. `agent-roles.json` in the machine folder — the owner's own table. Put an employer's or a private
   plugin's agent here. The machine folder is outside the plugin, so an update never overwrites it.
3. The shipped table, `runtime/agent-roles.json`.

The binding level also sets the model, the effort and the `prompt_append`, as the owner's table does, so a project
can run a role on its own model or effort without editing the shipped table. Its entry takes the table form, for example
`"architect": {"providers": ["bakehouse:architect"], "model": "fable"}`, or names only a model,
`"architect": {"model": "fable"}`. Each of the three fields is read on its own: when the binding's entry gives it as
text that is not empty, that text is used, before the owner's table and the shipped table; otherwise the next table's
value is used. What a `model` or an `effort` may hold, and what happens to a text that is not one of those values, is
under "A role's model and effort" below.
A binding `prompt_append` replaces the table's one; it is not added to it. The binding's entry
applies only when the agent that runs is one of its own providers, or when the entry names no providers (it has no
`providers`, or an empty list). A `providers` that is not a list, for example a string, names no agent, so its entry
sets nothing. An entry whose providers are all not installed sets nothing for the agent that runs instead (the
owner's ruling, 2026-12-18). The fallback case follows the same rule: a review role that falls to `general-purpose`,
or an agent no table lists, reads the model from the owner's table and the shipped table field by field: it takes the
first model that is text that is not empty, in the owner's table first, then the shipped one (the `<job>:<role>` key
first in each). An entry with no model, or a model that is not text, leaves the next entry's model (BK57). The
effort is read in the same way, on its own (BK76). The binding
entry that applies then sets its own fields over it, one by one. A plain dispatch by agent
name, in a repository with a binding, takes a binding entry only for an agent the owner's table or the shipped table
lists, and then only the binding's entry under that same role name, by the same rule. A parent the tables list does
not change that. The run record and the nested model ceiling still come from the owner's table and the shipped table.
The binding is a file in the repository, so its `prompt_append` adds text to the prompt of every agent dispatched
there, in a cloned or another party's repository too.

**A role's model and effort (BK76).** They follow the session that dispatches, up and down, by one formula. The base
is the model and the effort of the session that dispatches. A role's entry gives `model` and `effort`, each as one of
these values:

| Value | What the role gets |
|---|---|
| `pm` | the base's own model, or its own effort |
| `pm-N`, `pm+N` | N steps below or above the base on the ladder (N is a whole number); a step past either end stops at that end |
| a ladder word | that level, fixed: it does not follow the base |

The ladders are haiku, sonnet, opus, fable for a model, and low, medium, high, xhigh, max for an effort. The shipped
table gives `pm` for both to the engineer, the reviewer, the architect, the design author and the design reviewer;
`pm-1` for both to the three checkers and `code-review`; and `pm+1` for the model and `pm` for the effort to the
expert. A `nested_model` ceiling takes the same values, and the shipped ones are `pm-1`. So when the session that
dispatches is on opus at high, the first group runs on opus at high, the checkers on sonnet at medium, and the expert
on fable at high.

- To lower the whole team, lower the model or the effort of the session that dispatches. To raise it, raise them.
  While a base is held, that moves the PM alone, and `bakehouse roles normal --as <model> <effort>` lowers or raises
  the team.
  There is no floor under a role.
- To pin one role, write a fixed name for it in the binding's `roles`, for example `"reviewer": {"model": "opus"}`.
  A key the entry leaves out still follows the base, from the next table.
- `[model-approved]` in a dispatch's description keeps the model and the effort typed on that one dispatch. The base
  is then not read for that dispatch's own model and effort, and no base message prints for them. A dispatch made by
  an agent whose role has a `nested_model` ceiling is still capped with the marker: the ceiling is resolved against
  the base with the marker too, so the base is read for it and the base message may print. Without the marker, a
  typed model or effort is overwritten, and the log says so.

The base is read at each dispatch, each of its two values from the first source that gives it: the hook's input (its
`model` and its `effort.level`), then the last row of the session's own transcript that holds both, then the default,
opus at high. In a dispatch made by an agent, the input's model is that agent's, so the transcript is read first. No
dispatch is refused for a base that cannot be read. Named limit: when the input gives no model, the first dispatch
after a model change may read the old base from the transcript.

**Holding the team's level (BK87).** The owner can hold the team's level apart from the PM's, with three moves:

- `bakehouse roles normal [--as <model> <effort>]` holds a base, from which each role is worked out by the formula
  above: the level named, or with no `--as` the level of the PM's call that runs the command. It clears the settings
  of single roles, and names the ones it cleared.
- `bakehouse roles set <role> [--model <value>] [--effort <value>]` gives one role a ladder word or a `pm` form of its
  own, where `pm` is the held base (or the session's, with none held). `set <role> --clear` takes it away,
  also from a role that has left every table.
- `bakehouse roles follow` lets the base go and clears the settings: the team follows the session again.

While a base is held, a change of the session's level does not move the team. A change of the PM's own model is
`/model`, which the owner types.

| the held base | the role's setting | what the role gets |
|---|---|---|
| none | none | its table entry, worked out from the session that dispatches |
| none | a value for a field | that field from the setting; the other from its table entry and the session |
| a base | none | its table entry, worked out from the held base |
| a base | a value for a field | that field from the setting; the other from its table entry and the held base |
| the file does not read, or the records folder is not found | - | as with nothing held, and a message that names the file or the reason |
| any | a table's fixed name, no setting | the fixed name; the view lists it as fixed when something is held |

The levels are one file for each project, `team-levels/<records folder's name>-<12 characters of its path's
sha256>.json` in the machine folder. They are this owner's choice on this computer, not part of the records or the
binding. `bakehouse roles` and the session start say what is held. Named limits: a records folder that moves loses its
held file; of two `set` runs at one moment the last wins; a `normal` run straight after an interrupted one may read the
older run's row, and the printed model id shows it; a `normal` run in the background, or from a script whose name
alone is in the command, stops with a line that names `--as`.

Where `team-levels` is a file, or a folder with something in it stands at the held file's path, no move clears it:
the messages name the path to move away by hand.

A text that is neither a ladder word nor a `pm` form (an exact model id too) is ignored for its key. On a `role:`
dispatch and in the fallback case, the next table's value then applies. On a plain dispatch by agent name, the owner's
table entry stays the only table read, and a key it lacks, or whose value is ignored, is left as dispatched. A message
on that dispatch names the file, the key and the value; preflight check 5 and `bakehouse roles` name each one. No
dispatch is refused for it. An entry with no `model` and no `effort` leaves the dispatch as it was.

What tells you what an agent got:

- Every dispatch the formula sets writes one `LEVELS` line to `logs/agent-roles.log`: the role, its model and effort,
  the table and the key each came from, and the base with each value's source.
- A dispatch prints a message only when the session that dispatches is lowered (its model below opus or its effort
  below high), or when no source gave its model or its effort. It names which. With levels held, it prints also when
  the held base is lowered and when the held file does not read.
- At a session start, for the PM role, one line says what the team follows, and that the session is lowered when it
  is. While a base is held, that line names the held base instead.
- `bakehouse roles [--pm-model M] [--pm-effort E] [--json]` prints, for each role, the agent a `role:` dispatch
  resolves to, the model and the effort it gets, and the file each value came from. Its base is the last one a
  dispatch on this machine read (`pm-base.json` in the machine folder), printed with its age, its cwd and its
  sources; with no such file it is opus at high, said as the default. A base held for the project's team goes before it. The two options give another base. It prints
  one line when `CLAUDE_CODE_EFFORT_LEVEL` or `CLAUDE_CODE_SUBAGENT_MODEL` is set, because Claude Code then uses that
  variable. It writes nothing.

An effort set on a dispatch needs Claude Code version 2.1.292 or later. The agent files keep their `model:` and
`effort:` lines: they apply when no hook runs.

A review role never falls to the session that did the work: with no match it goes to
`general-purpose`. `runtime/team_roles.py` is the one implementation of these rules;
`runtime/agent-roles.py` enforces them as hooks and logs every change to
`logs/agent-roles.log` in the machine folder. The hook fails open, with two exceptions. First, a dispatch whose decision needs a
binding that cannot be read (binding.json does not parse, is not an object, cannot be read or is a
dangling symlink, or its `reviews` field is not a safe path, for a dispatch whose record folder line names a
folder in that repo; the project needs setup, with the locator's message, for a team dispatch only; the project locator cannot be
run or does not answer in time) is refused, and the reason names that
cause and the file or command to fix (`dispatch:binding-unreadable`). A team dispatch is a `role:` dispatch, a
dispatch of or by an agent a role table lists, or one whose brief has a `Work order <id>:` line or a record
folder line; in a clone that needs setup, any other dispatch passes unchanged. When the run's deadline was used up
by earlier calls, the reason says so. Second, a role table that cannot be used never changes a dispatch silently.
While the personal table or the binding's `roles` cannot be used (the table cannot be read, does not parse, is not
a JSON object, or its `roles` is not an object), a `role:` dispatch is refused, and the reason names the file and
the error (`dispatch:role-table`). Any other dispatch skips that table, keeps the shipped table's rules (its model,
the prediction marker), and the user is told in a message that names the file. A shipped table that cannot be used
is a bug in the plugin: every dispatch passes unchanged, and the user is told. A stop still fails open. The whole
hook run has one deadline of 30 seconds, counted from hook start, and one locator call may take 10 seconds of it;
each path's binding is read once per run. hooks.json gives the hook 60 seconds, so it always answers before Claude
Code would cancel it. On an idle machine a dispatch takes a fraction of a second; under heavy load it waits
instead of being refused.

A session keeps the hooks it started with: after `claude plugin update`, the old version's hooks run until the
session restarts, stop line included. At an agent dispatch the hook compares its own version with the install for
the project (`~/.claude/plugins/installed_plugins.json`: the local or project install for this folder, else the
user one) and, when its own is older, tells the user once per session to restart. It never refuses or changes the
dispatch for this, and says nothing when either version cannot be read.

Outside a repository with a binding, the shipped table acts only on a `role:` dispatch. It does not
change a dispatch made by plain agent name, and it never sends an agent back for a run record. The
owner's own table in the machine folder is the owner's explicit choice and applies everywhere.

The shipped agents are the plugin's (`agents/`), so the harness names them `bakehouse:<agent>`, and
the shipped table names them so. The hooks accept a plugin agent reported with or without its
`bakehouse:` prefix. A bare name (for example `reviewer`) counts as the plugin's agent only when no
user agent (`~/.claude/agents`) and no project agent (`.claude/agents`) has that name. When one does,
the bare name is that agent: the hooks force no model on it, never send it back at its stop, and do not
count it as a team dispatch. To fill a role with an agent of the owner's own, name it in the owner's table.

## The binding

`.team/binding.json` in the repository (a repository another party owns: `binding.json` in its
sidecar folder). JSON, read with the standard library only. An `_about` key carries comments. Paths
are relative to the repo root, except `register`, which is relative to the records folder's
`registers/`.

Every gate and command is either a command, or a pointer to the repo file that holds it:
`file#key`, or `file#key.id` for the list item under `key` whose `id` is `id`. Prose is not allowed
in the binding, because preflight cannot check it.

| Field | Holds | Required |
|---|---|---|
| `owned` | `true` when the owner owns the repo | always |
| `approver` | who approves work when `owned` is false — a role, never a name | when `owned` is false |
| `register` | the register's path | for `health` and `refactor` |
| `signal` | what rewrites the register: a command, a pointer, or rules for the shipped script (see "The signal") | for `health` and `refactor` |
| `tracker` | `file`: where a job opens or reads its item; `id`: the id form, as a regular expression; `reserve`: `{"prefix": "<prefix>"}`, which turns on work-order ids reserved before use, ("Work-order ids reserved before use") | when owned; `reserve` no |
| `measure` | `commands`: what the architect runs; `layerRules`: where the layer rules are (optional) | `commands` when owned |
| `gates.byteIdentical` | the gate list for `refactor` | when owned |
| `gates.predictedMoves` | `gates`: the gate list for `change`; `prediction`: the prediction file's name, `moves.prediction.json` (preflight refuses a prose file; one may sit beside it) | when owned |
| `gates.oneAtATime` | runs that must not run in parallel | no |
| `branches` | the branch form per job: `refactor`, `change` | when owned |
| `roles` | role → agent overrides for this repo | no |
| `runs` | where the run (record) folders live: `"records"`, under `runs/` in the records worktree; `"tree"`, under `reviews` in the code tree. Without it: tree mode when the binding names `reviews`, else records mode ("Where the run folders live") | no |
| `reviews` | tree mode: the folder of review records in the code tree; default `axis/runs/`. A binding that names it and no `runs` is in tree mode | no |
| `reviewName` | one step's record folder name; default `{date}-{id}-step{n}-review` | no |
| `leaveAlone` | files no step may edit | no |
| `records` | `since`: the date the record contracts apply from (`YYYY-MM-DD`); `jobs`: artefacts added to a job's record contract (see "Records against the process"). It may add, never remove. `codeRoots`: the folders whose commits are code, in any binding. It is used when `signal` names no `codeRoots`: a binding with no `signal`, or a `signal` that is a command or a pointer. A rules `signal` that names its own `codeRoots` wins | no; `change` and `refactor` need code roots here or in `signal.codeRoots` |
| `mainFollows` | `{"branch": "<branch>"}`: the branch engine changes merge into as each work order closes, read in the main clone. With it, a work order's first baseline seals only when that branch is merged into the code checkout's `HEAD`; session start and close say when it has engine commits the branch lacks ("Two product branches that follow one branch") | no |
| `careLimits` | hard limits, never fast: `{"paths": [<glob>...], "predictionKeys": [<glob>...]}`, globs repository-relative, `**` any depth; a folder is written `folder/**`. `paths`: a door path that matches, or that holds a tracked file that matches, fails `fast-limit`. `predictionKeys`: keys of the prediction file that mark a change only a measure shows; a match, or a predicted key that is itself a pattern (holds `*` or `?`), raises fast to normal at the prediction ("The door"). A hard limit is never fast; the route rises to normal at the prediction when a predicted key matches. Two examples: `{"paths": ["src/billing/**", "schema/*.sql"]}` (priced code and the database schema); `{"predictionKeys": ["*.price", "*.requestHash"]}` (a priced output, a request hash). A careLimits that is not an object, has a key other than these two, or a list that is not a list of strings, is exit 2, naming the key. Preflight notes a `paths` glob that can match nothing under a code root ("Preflight", check 2) | no |
| `alwaysRunTests` | a list of repository-relative test files a change engineer always runs, beside the tests it touches, whenever the running mode in force has engineer_tests touched (predictions on or off): the engineer brief names them, and the role hook refuses a change engineer's dispatch whose prompt and brief file have no always-run line naming every one, each as a whole path (`dispatch:always-run-tests`). Preflight checks it is a list of such paths (check 2) and that each is a file in the checkout (check 3). Without it, or under a mode whose engineer_tests is not touched, nothing changes (BK66) | no |
| `mutation` | what the mutation runner runs for a mutated file: `command`, `env`, `timeout`, `tests` (a list of `{"files": <glob>, "tests": [<path>, ...]}`, each with an optional `command` and `timeout` of its own), `loads` (a command that prints where the tests' environment loads a file from), and `links` (paths in the copy that get a snapshot of a linked git repository; see "The mutation runner") | no |
| `counts` | the project's own programs that give a number: `{"<name>": {"command": [<program>, <argument>, ...]}}` (["Counts"](#counts-a-projects-own-number-counted-at-each-print)) | no |

Placeholders are `{…}` only, from this closed list: `{root}`, `{register}`, `{id}`, `{n}`, `{date}`,
`{part}`, `{name}`. Anything else fails preflight.

No field may hold a person's name or any private context: a field's text reaches agent briefs, and
briefs reach committed review records.

### An example

A small repo the owner owns, with tests as its gate and a markdown tracker. (A pointer, `file#key`,
must name a JSON or YAML file; a Makefile target is written as the command that runs it.)

```json
{
  "_about": "Repository facts for the project team.",
  "owned": true,
  "register": "health.json",
  "signal": "python3 tools/health.py --register {register}",
  "tracker": {"file": "docs/TRACKER.md", "id": "^T[0-9]+$"},
  "measure": {
    "commands": ["git log --no-merges --numstat -- src/{part}"]
  },
  "gates": {
    "byteIdentical": "make check",
    "predictedMoves": {"gates": "make check", "prediction": "moves.prediction.json"}
  },
  "branches": {"refactor": "refactor/{id}-step{n}-{name}", "change": "fix/{id}-{name}"},
  "records": {"codeRoots": ["src/"]}
}
```

## The signal

`/bakehouse:health` and `/bakehouse:refactor` need something that writes the register: each part's fix
pressure and state. `/bakehouse:change` does not need the register to run. The binding's `signal` takes
one of three forms:

- **a command** the repo already has, such as `python3 tools/health.py --register {register}`;
- **a pointer** to the repo file that holds that command (`file#key.id`);
- **rules for the shipped script**, `runtime/health-signal.py`. Use this when the
  repo has no signal command of its own, or belongs to another party so that none can be added.

The shipped script uses the Python standard library only. It reads the repository with read-only
git commands at one ref and writes one file, a JSON register in the records folder.

```json
"register": "health.json",
"signal": {
  "script": "health-signal",
  "ref": "HEAD",
  "fix": "(?i)^fix\\b",
  "codeRoots": ["src/", "scripts/"],
  "part": "^src/([^/]+)/"
}
```

| Rule | Holds | Required |
|---|---|---|
| `script` | `health-signal` | yes |
| `ref` | the commit or ref that is measured. For a repo another party owns, name a remote ref such as `origin/main`, so no branch is ever switched | yes |
| `codeRoots` | the folders whose lines count as code. A fix's lines in tests, docs or data are left out, so they do not hide where the code was fixed | yes |
| `part` | one pattern; group 1 is the part id of a file | `part` or `parts` |
| `parts` | a list of `{"kind", "match", "id"}`; the first `match` that fits a file decides. `id` is optional and builds the part id from the groups, for example `"config/{1}"` | `part` or `parts` |
| `fix` | a commit whose subject matches is a fix. Default: starts with `fix`. A bakehouse fix round's commit is a fix as well, whatever this says: the work-order id, then `fix` with a number or `fix round` (`A12 fix1: ...`, `BD1: fix 2 - ...`) | no |
| `extensions` | only files ending in one of these belong to a part | no |
| `reviewFinding` | what marks a review finding worth counting. Default: `\bP1\b` | no |

The script measures three things per part:

1. **Fix pressure.** Each fix commit's changed code lines are shared out over the parts they fall
   in. A part's `signal` is the sum of its shares over the window. This is the only input that
   decides `state`.
2. **Size.** Files, lines and the longest file, at the ref. Reported only.
3. **Review findings.** In each review folder (the binding's `reviews`; in records mode, `runs/` in the
   records worktree) whose name starts with a
   date inside the window, each paragraph that matches `reviewFinding` and names one of the part's
   files adds one. A file is named by its full path, or by its bare file name when no other part
   has a file of that name. Reported only. It is a text match, so read it as a pointer to go and
   look: a review that describes a fault without naming the file is not counted, and a count of 0
   does not mean no review found anything.

A part at or over the threshold with no decision is `ready`. A person writes a part's `decision`
(`restructure`, `redesign` or `accept`); the script never overwrites it, and raises the part again
(`ready-again`) only when its signal reaches `signalAtDecision` times `regrowth`; a part decided at
signal 0 is raised again when it reaches the threshold (0.18.37). An empty decision (`{}`) is refused. The
window, threshold and regrowth live in the register's own `settings` block, which the script also never
overwrites. Defaults: 30 days, 8.0, 1.5.

A fix counts only when it changes a line under a code root, so a work order's record commits (its
prediction, its baseline) are not fixes. The ids in a part's `topIds` and in the register's `ids` are
found by the register's `settings.idPattern` when a person set one, otherwise by the binding's
`tracker.id` form, otherwise by any capital letters and digits (`T7`, `PRJ-12`). The two-digit pattern
every register was given before 0.18.21 counts as not set, so an id like `BD1` is found.

Run it by hand to try rules before trusting them; `--no-write` prints the block and leaves the
register as it is:

```bash
python3 runtime/health-signal.py --repo <repo> --no-write
# --binding and --register default to the project's binding and register
```

## The driver signal

**The problem.** Agents write small scripts ("drivers") inside a run's record folder to measure,
compare or attack a change. When the same job comes up in run after run, the team writes the same
script again each time, under the same name or a new one, instead of keeping one tool. Nothing
counted that.

**What it does.** `runtime/driver-signal.py` reads the driver scripts in the binding's `reviews`
folder (in records mode, `runs/` in the records worktree, which need not exist yet) and finds two kinds
of family. A family seen in enough run folders inside the window is raised
as a build candidate. It uses the Python standard library only, reads files only, and writes one file:
the driver register, in the records folder beside the health register. It uses no AI and runs in seconds.

**Which files it reads.** A driver is a `*.py` or `*.sh` file under a folder whose name starts with
`drivers`, directly inside a run folder: `<reviews>/<run>/drivers*/`. With `nested: true` it also
reads `drivers*` folders deeper inside a run, such as a review's or a fix round's own
`review/drivers/`. A run folder's date is the `YYYY-MM-DD` its name starts with.

**What it skips, and reports.** It never follows a symbolic link: a linked run folder, a linked
`drivers*` folder, a linked folder met while searching deeper (`nested: true`) and any link inside a
drivers folder are skipped. A file over `maxBytes` is skipped. A file or folder it cannot read is
skipped. None of these stops the run. Each is counted in `computed.skipped` and listed by path in the
register's `skipped`, and the printed block names the counts.

**The two signals.**

1. **Content clusters.** Each file is cut to its identifier, number and operator tokens; comments
   and string contents are dropped. A `.py` file is read with Python's own tokenizer. A `.sh` file,
   and a `.py` file the tokenizer refuses, is read with a regular expression; each refusal is counted
   in `computed.tokenizeFailed`. The tokens form 6-token shingles. Two files in different run folders
   are near-duplicates when the Jaccard of their shingle sets is at or over `threshold` (default
   0.5). A cluster is a connected group of such pairs. A file under 30 shingles is too small to
   compare.
   - **Boilerplate.** A shingle found in more than `boilerplate` (default 0.75) of the run folders,
     and in more than 10 run folders, is boilerplate. It is left out of the shared count. The share
     grows with the repository. The floor of 10 keeps a small repository's real copies: in 3 run
     folders, a tool copied into all 3 is a copy, not boilerplate.
   - **A copied tool is not boilerplate.** Two files that share 30 or more boilerplate shingles count
     every shingle they share. Boilerplate is a short header in many unrelated files. A shared block of
     30 shingles is the size of the smallest file the signal compares, so it is a copied tool. Without
     this, a tool copied into more run folders than the cut (11 of 12, 16 of 20) shares nothing and
     vanishes. A cap on the cut was rejected: it only moves that blind spot to a higher count.
2. **Name families** (`kind: name`). Each driver file has a name key: the first declared family whose
   glob matches its file name, or else its name rule. The name rule drops round markers: the stem
   is lowercased and split on `_`, `-` and `.`; each piece loses its trailing digits (and one letter
   after them); pieces left empty, one letter long, or a round word (`fix`, `fx`, `fr`, `new`,
   `old`, `tmp`, `final`) are dropped. So `make_prediction_fix2.py`, `d8_mutants.py` and `cut3.py`
   have the keys `make_prediction`, `mutants` and `cut`. A key in 2 or more run folders is a name
   family.

**One list: the fold.** A content cluster folds into the name family that holds the most of its
files, when that family holds at least half of them. On a tie, the first key wins. The family takes
the cluster's files as its own, and lists the cluster's id under `clusters`. A cluster that no name
family covers is listed on its own, as `kind: content`. So a file appears in one listed family, and
in a second only when its cluster folded into a family under another name.

**Coherence.** Each family has a `coherence` figure from 0 to 1: for each of its files, the best
Jaccard (all shingles) with a file of the family in another run folder; the family's figure is the
upper median of these. A coherent family is one tool written again. A family with a low figure shares
a name and not a job: generic names such as `measure.py` or `run.sh` gather different scripts. A
name that is generic is not always incoherent, so the figure is measured, never assumed from the name.

**The rules**, all optional, in the binding's `drivers` object:

```json
"drivers": {
  "threshold": 0.5,
  "boilerplate": 0.75,
  "windowDays": 30,
  "minRuns": 3,
  "minRunsNameOnly": 5,
  "coherent": 0.5,
  "maxBytes": 1000000,
  "nested": false,
  "register": "drivers.json",
  "owner": "pm",
  "families": [
    {"id": "mutation-harness", "names": ["mut*", "*mutant*"]}
  ]
}
```

| Rule | Holds | Default |
|---|---|---|
| `threshold` | the Jaccard at or over which two files are near-duplicates, above 0 and at most 1 | `0.5` |
| `boilerplate` | a shingle in more than this share of the run folders (and in more than 10) is boilerplate, above 0 and at most 1 | `0.75` |
| `windowDays` | the window in days, ending on `--as-of` (today by default); both ends count; 1 to 3650 | `30` |
| `minRuns` | a coherent family in this many run folders inside the window is raised | `3` |
| `minRunsNameOnly` | a family below `coherent` is raised at this many; not under `minRuns` (refused) | `5` |
| `coherent` | the coherence at or over which a family is coherent, 0 to 1 | `0.5` |
| `maxBytes` | a driver file larger than this is skipped and reported | `1000000` |
| `nested` | also read `drivers*` folders deeper inside a run | `false` |
| `register` | the register file; a relative path is taken in the records `registers/` folder, beside the health register | `drivers.json` |
| `owner` | who a raised family goes to: the PM by default, until a role that judges tools exists | `pm` |
| `families` | names the team knows are one tool: `id` and a list of `names` globs (`*` and `?`, case ignored); the first match wins | none |

`drivers`, when present, must be an object. An unknown key, or a value of the wrong type or out of its
range (`true` is not a number), stops the script before it reads anything, with a message naming the
rule. `--threshold`, `--window-days` and `--min-runs` override the binding for one run.

**The state of a family.** A family's count is `minRuns` when its coherence is `coherent` or more, and
`minRunsNameOnly` when it is less.

| State | When |
|---|---|
| `watch` | in 2 or more run folders, but fewer than its count inside the window; no decision |
| `build-candidate` | in its count or more run folders dated inside the window; no decision |
| `decided` | a person has written a decision |
| `build-candidate-again` | decided, and since then its count or more run folders dated after the decision day, inside the window, hold it again |

A key in only one run folder is not listed. A run folder whose name has no date counts in
`runCount`, never in the window.

**A decision** is written by a person under the family's `decision` key: `{"decision": "build" |
"adopt" | "accept" | "team", "date": "YYYY-MM-DD"}`, with any other fields the person wants, such as a
note or the tracker id of the build. The script never overwrites it. `build` lands one shared tool in
the project. `team` sends the family to bakehouse's own backlog instead, because the signal cannot tell
a tool of the project from a tool of the team. A `team` decision must carry `item`: a non-empty string
naming the bakehouse backlog item it became. Without it the script stops, naming the family. A `team`
decision counts as decided like the other three, so the family is raised again
(`build-candidate-again`) when copies keep appearing after it.

**Point, don't carry.** A recorded decision never moves to another family by itself. A family's id
can change: a content cluster's id is its first file, so an older copy joining it, or `nested: true`
adding a deeper copy that sorts first, gives it a new id; and a cluster decided on its own can later
fold into a name family. The rule when a decided id is no longer listed:

- The decided id stays listed as a stub: `"present": false`, `"state": "decided"`, its decision and
  the files the register recorded for it.
- Every listed family that holds any of those files carries a `priorDecision` note, one per such id:
  `{"id": <the old id>, "decision": ..., "date": ..., "holds": <files of the old id it holds>,
  "of": <files the old id recorded>}`.
- That family keeps its own state. A family the owner never decided is raised by its own count, like
  any other; its flag's `next` then says it is not new and that an earlier decision covers some of
  its files. The printed summary shows the note in the family's row. Its first line counts the raised
  families as new and not new. The generic next step is printed for new families only. A last line
  counts and names every raised family that is not new, including one beyond `--top`. The register's
  `computed` block carries the same split: `buildCandidatesNew` and `buildCandidatesNoted`.
- The owner confirms with one answer: a decision written on the family's own id. Until then the
  signal decides nothing for the owner.
- A family with its own decision keeps it, and is noted as well, so the other decision stays visible.
- A decided id whose files are in no listed family stays listed with `"present": false` and its files.

Why (2026-10-20, owner's ruling after a step-back): a decision carried to the family holding most of
its files silenced raised families the owner had never decided, once a few of the decided files
folded into them.

**Who acts.** Each raised family carries a `flag`: `{"owner": <drivers.owner>, "next": "propose to the
owner: build one shared tool, adopt an existing one, accept the copies, or make it a team tool (an item
in bakehouse's own backlog)"}`. A raised family that
carries a `priorDecision` note is not new: its `next` instead says that an earlier decision covers some
of its files, and asks the owner to confirm it by writing a decision on the family's own id, or to
decide afresh. The owner of the repository decides. The `owner` rule names the role that carries the proposal.

**The register** (`drivers.json`):

```json
{
  "_about": "...",
  "computed": {
    "asOf": "2026-06-30", "windowDays": 30, "threshold": 0.5, "boilerplate": 0.75, "minRuns": 3,
    "minRunsNameOnly": 5, "coherent": 0.5, "maxBytes": 1000000, "nested": false, "reviews": "runs/",
    "runFolders": 4, "driverFiles": 4, "drivers": 4, "tokenizeFailed": 0,
    "skipped": {"symlinks": 0, "tooLarge": 0, "unreadable": 0},
    "pairs": 6, "clusters": 1, "filesInClusters": 4, "linesInClusters": 48, "nameFamilies": 1,
    "buildCandidates": 1, "buildCandidatesNew": 1, "buildCandidatesNoted": 0
  },
  "skipped": {"symlinks": [], "tooLarge": [], "unreadable": []},
  "families": {
    "name:tool": {
      "kind": "name",
      "names": ["renamed.py", "tool.py"],
      "runCount": 4, "runsInWindow": 4, "fileCount": 4, "lines": 48, "coherence": 1.0,
      "firstSeen": "2026-06-20", "lastSeen": "2026-06-25",
      "state": "build-candidate",
      "decision": null,
      "flag": {"owner": "pm", "next": "propose to the owner: build one shared tool, ..."},
      "clusters": ["content:2026-06-20-r0/drivers/tool.py"],
      "runs": ["2026-06-20-r0", "2026-06-21-r1", "2026-06-22-r2", "2026-06-25-r3"],
      "files": ["2026-06-20-r0/drivers/tool.py", "..."]
    }
  }
}
```

- `computed.driverFiles` counts every driver file read; `computed.drivers` counts those big enough to
  compare. `pairs`, `clusters`, `filesInClusters` and `linesInClusters` are the content totals, folded
  clusters included.
- A family's id is `name:<key>` (`name:<id>` for a declared family) or, for a cluster no name family
  covers, `content:<its first file>` (paths sort by run folder, so by date). A content id changes
  when an older or a newly read copy sorts first; the old id's decision stays on its stub, as above.
- `priorDecision` appears on a family holding files of a decided id no longer listed; `clusters` on a
  name family.
- `lines` counts newline characters. `firstSeen` and `lastSeen` are run-folder dates.
- Families are listed raised first, then by runs inside the window.

**Run it.**

```bash
runtime/driver-signal.sh --repo <repo> [--no-write]
```

`--no-write` prints the block and leaves the register as it is, which is the way to try a threshold
or a declared family before trusting it. `--top N` (default 15) limits the printed rows; the register
holds them all.

**The limit.** A rewrite from scratch under a new name is invisible to both signals: its content does
not match any copy, and its name does not either.

## Records against the process

A rule kept only in a prompt lapses. `runtime/records-check.py` checks each work order's record
against what its job type must leave behind, by content. A closed work order whose close carries a
receipt ("Where the run folders live", "The close receipt") is judged, in local mode only, from the
receipt (in tree and records mode it is judged from its folders, as a close without one): rule (a) takes
the close as close checked it, and judges staleness from the code and `measuredAt`; rules (b) and (c) are
the flags close found; the kill rate counts the receipt's tallies. Its folders are not read. `/bakehouse:health` runs it (step 9). It is
deterministic, uses the standard library only, reads the repository with read-only git commands at
one ref, and writes one file, `registers/records.json` in the records folder.

**The record contracts.** `runtime/record-contracts.json` holds the shipped defaults. Per job type:

| Job | A record folder is this job's record when it holds | It must hold | Flags go to | Closes through `predict-gate.sh close` |
|---|---|---|---|---|
| `change` | a prediction: `moves.prediction*.json` (or `.yaml`), or a prose `prediction*.md`; outside a refactor, also a `result*.md`, or a step folder name | per prediction round: the prediction, its baseline and its measured file; and a `result*.md` | the PM | yes |
| `refactor` | `byte-identical*` in a folder with no prediction; in a refactor, also a step folder name with no prediction | that file, not empty | the PM | never: a step without its proof, or code committed after the latest step proof, is flagged `refactor.byte-identical` |
| `reviewer` | `findings*.md`, in a record folder or in any folder below it (`"nested": true`: a reviewer writes in a subfolder of the step folder it reviews) | for each findings file, its paired mutations file (`findings.md` owes `mutations.json`, `findings-fix1.md` owes `mutations-fix1.json`) in the mutation-record format (below; `"per": "findings*.md"`); each findings file not empty; each round's files under their declared names (`rounds`, below) | the reviewer | — |

An artefact with `"active": false` is listed in the output and never flagged. Switching it on is one
field in the shipped file.

**What a binding may change.** `records.since` sets the start of the window. `records.codeRoots` names the
code roots when `signal` names none (no `signal`, or a command or a pointer). `records.jobs.<job>.require`
adds artefacts, each `{"id", "glob"}`, checked as present and not empty. A binding never removes or
replaces a default: any other key, an id a default already has, a `check` or an `active` field, or an
unknown job is refused. The check exits 2, and preflight check 2 fails.

```json
"records": {"since": "2026-01-01", "jobs": {"change": {"require": [{"id": "gates", "glob": "gates*.md"}]}}}
```

**The test roots, and the released files a work order changed (BK75).** `records.testRoots` names the folders
that hold the project's tests, as `"records": {"testRoots": ["runtime/tests/"]}`. With none, the shipped roots
`tests/` and `test/` are read. Each root is matched from the repository root, so a project that keeps its tests
elsewhere names its folder here, or the view below lists nothing. The roots have two readers: a reviewer's
`test-added <path>` (below), and the view `bakehouse run predict-gate.sh released <id>`. A released file is a
file under the test roots, fixtures included, that a commit naming the work order changes, removes or renames,
and that the work order did not add before. "Before" is commit order: a released file the work order removes
and adds again stays listed as removed. The view prints one line per commit and file, oldest commit first: the
file, the commit, what the commit did (`released lines changed`, `added lines only`, `removed`, or
`renamed to <new>`, one line under the old name), and the commit's `Released-test-forced-by:` trailer or
`no forced-by line`. The trailer is how a change engineer marks a released test that a work order line forces:
the test is edited in a commit that holds only that file, and the trailer, in the message's last paragraph,
names the line by number or quotes it (agents/engineer.md). A file with added lines only owes no trailer. The
PM puts the lines to the owner once per round, before that round's review (`/bakehouse:change`, step 6.7), and
the first close prints the same lines. The view writes nothing and decides nothing. docs/PREDICT-GATE.md, "The
released files a work order changed", has the line's form and the limits. A commit made since the work order's
first commit whose subject holds no tracker id is listed too, its line ending `, commit names no work order`. One
made before that first commit is not listed: the reviewer's own diff of the test roots covers it. In a checkout
whose HEAD does not hold the tip of the item's branch, while that branch exists, the command prints one message
and exits 2. Where that branch is not a local branch of the repository the view runs in (a clone that never had
it, or a branch that is gone), the view cannot tell a missing job from a merged one and prints as before, with
exit 0. A merge commit whose content of a released file differs from every parent's is listed too, its line
ending `, merge commit`. Two more limits: a commit on the job's branch whose subject names another work order
first is not listed; and after the default branch is merged into the job's branch, its commits with no tracker
id are listed with `, commit names no work order`.

**The record folder line.** A brief names its record folder; the dispatch hook and the stop check
read that line:
- **The record folder is decided at dispatch.** A brief names its record folder on one line, as a
  full path: `Record folder: ~/<path>/` (the bound repo's root + `reviews` + the record's name). For a change job and for a role with `run_record` (the reviewer), the
  dispatch hook reads every line labelled as a record folder and refuses the dispatch, naming the line
  and where it resolves from the dispatching working directory, when a line is not in the reader's form
  (`Record folder:`, optionally bold, indented or a `-`/`*` list item, the path optionally in
  backticks or quotes), when the line holds anything after its path (the line holds the path only: a
  path with a space goes in backticks or quotes, trailing whitespace is fine, and notes go on the next
  line; the refusal shows the line as written; a stop with no dispatch decision reports such a line and
  never reads it, its note naming the path up to the first space and why the line was refused, not the
  line itself), when the path holds a quote, a backtick, `*`, a format character such as a zero-width
  space, or whitespace other than a space inside its quotes (refused, never stripped), when the path is not
  full (it does not start with `/` or `~`), when it is
  not under the `reviews` folder of the bound repo the path itself is in, or when two lines name
  different folders. Whether a dispatch is in the hook's care is
  decided once, for every labelled line, before it is read: through the first path after the label, in any
  form the label takes. A relative line is refused because the PM's
  working directory can move, so the same line names a different folder on each dispatch. A
  plain-name reviewer dispatch is decided only where the working directory has a binding, or a line's
  path is under a bound repo's `reviews` (the opt-in rule); a refactor job is not decided (its stop is
  not checked). A role with `run_record` dispatched where the working directory's binding demands its record (the
  owner owns it, or it names a reviews folder) or, for a role from the owner's personal table, wherever the working
  directory has a binding (BK64), and its run folders resolve, with no line labelled as a record folder,
  is refused too, naming the line to add (BK60): with no decided folder its stop
  would fall back to the session's own checkout, the wrong repository for a review run in a lane clone.
- The decided folder is logged with the dispatch (`logs/prediction-dispatch.jsonl` in the machine
  folder, keyed by the prompt's hash). The stop check uses that folder, whatever its own working
  directory, and never reads the line again: the folder is checked alone, with the binding of the
  repo it is in, so another work order's record under the same `reviews` neither satisfies nor blocks
  the stop. A decided folder counts as written when a file under it, at any depth, is
  newer than the agent's start and matches one of the role's job marks in record-contracts.json
  (`findings*.md` for the reviewer), so a record kept in a subfolder of it (`review/`, a round's
  folder) counts, and a stray driver output, a contract or a report alone does not. One with no such
  file is sent back, naming the folder and the mark. A role that is no job there counts any new file.
- With no dispatch decision (a plain-name dispatch the rule above does not cover, or a dispatch made
  before it), the stop reads the line from its own working directory (`~`, `..` and symlinks resolved;
  a relative path from the repository root). A line it cannot place there is reported to the user,
  never refused: the stop runs as if the brief had no line. A repo line read there is checked across
  that repo's whole `reviews` folder, not only the folder it names.
- A `role:` dispatch of the change engineer is logged with or without a binding, so a refactor job
  is not asked for a machine prediction.
- **In records mode** the line names `{records}/runs/<record folder>/`. A path in a records worktree is
  mapped back to its project: git's common dir names the main clone, and that clone's
  `bakehouse.records` pointer must name this worktree (the locator's `--owner`). The path is then judged
  by the rules above, with `runs/` in the records worktree in place of `reviews`. A path in the records
  worktree but outside `runs/` is refused, as a path outside `reviews` is in tree mode. A path in a
  worktree no pointer names is refused. In a role's `prompt_append`, `{reviews}` becomes the full path
  of `runs/` in the records worktree.

**The work orders.** A work order is a tracker id (the binding's `tracker.id`) with at least one code
commit in the window. A commit belongs to the first tracker id in its subject. A code commit touches
one of the binding's code roots: `signal.codeRoots` when `signal` names them, else `records.codeRoots`
(`--code-roots` replaces either). A binding that names both must list the same folders in both (order, a
trailing `/` and a leading `./` do not count); since 0.18.24, every tool refuses one whose two lists differ. The window runs from `records.since` to today; with no
`records.since`, it is the last 30 days. A work order's record folders are the folders directly
under `reviews` whose name holds its id as a whole token, case ignored. A **step folder** is one
whose name matches the binding's `reviewName`, with `{n}` any step number. A work order is a
**refactor** when one of its folders holds `byte-identical*` and no prediction (a folder holding
both is a change record that kept a gate result); in a refactor, a step folder with no prediction is
a refactor step. The record is read from git at the ref: a file that is not committed
is not part of it. A `records.since` in the future is refused; a window that starts after `--as-of`
is reported as a warning.

**The two rules.** Content, not presence. An empty file always fails.

1. **`close`.** A work order with code commits has a `work-order-closed` event in the ops ledger.
   The latest such event counts only when all five hold:
   - every file it hashes sits at the top level of one of this work order's step folders;
   - it carries the sha256 of every file `predict-gate.sh close` hashes in this record: each
     prediction, its round's measured file and its baseline, in the step folders close reads
     (`{n}` = 1, the id's exact case);
   - every sha256 it carries matches that file at the ref;
   - predict-gate's own check (`run_check`, imported, not re-implemented) passes on each
     prediction it carries, paired with its round's measured file and baseline as `predict-gate.sh
     close` pairs them, all three read at the ref. A failing pair makes the close
     `not-its-record`, with the reason;
   - no code commit of the work order is later than the record's latest measured file's commit, by
     commit time. This holds for a record with a round whose prediction is first committed
     on or after predict-gate's `ORDER_FROM` (2026-11-04). An older record keeps the older rule: the
     close's time is not before the last code commit. A close with no time is stale either way. So
     running close again, with nothing measured, does not clear a stale record.

   So a close made before a later prediction round, one carrying a path outside this work order's
   step folders, and one whose pairs predict-gate's check refuses do not count; a close written by
   hand counts only where predict-gate's check passes on every pair it carries. An event with no sha256 does not count. A close that
   records the owner's override (`OVERRIDDEN`) need not carry every file and is not checked by
   predict-gate. It counts only when the work order's ledger event immediately before it (any
   kind, same task) is the `gate-refused` event `predict-gate.sh close` writes, with its own
   purpose `work order close overridden`. A refusal from another gate, one with an event between
   it and the close, or one for another work order does not back it. A refactor never closes. A
   refactor step without a non-empty `byte-identical*`, or a code commit of the work order that
   comes after the latest step proof (a `byte-identical*`, or a meaning-change step's measured file), is flagged
   `refactor.byte-identical`, with the step's gates to re-run as its next step, never a close. A
   repository another party owns keeps no ops ledger, so this rule does not apply there.
2. **`<job>.<artefact>`.** Each record folder that marks a job holds every active artefact the job
   requires. A prediction must parse under predict-gate's own checker and name a move. Each
   prediction round's baseline and measured file must be flat JSON. (When there is no machine
   prediction, the first round's files, `moves.baseline.json` and `moves.measured.json`, are owed.)

There is one flag per work order and rule; it lists every folder it was found in. Each flag names
its **owner** (the PM, for its own runs) and its **next step**: produce the artefact honestly, by
measuring it, or bring the owner's override. A prediction cannot be written after the change, so a
missing one needs the override: `PREDICT_GATE_CLOSE_OVERRIDE="<reason> | covers: R-xxxxxx,..." predict-gate.sh close <id>`,
naming every refusal id the close lists (`docs/PREDICT-GATE.md`, "The owner's exception").
A work order closed by that override shows its record flags as `overridden`, not `open`. A work
order closed cleanly shows the flags found only in folders that are not step folders (a design or
planning folder) as `superseded`: the closed step record replaces them. A step folder's flag is
never superseded.

**The reviewer's mutation record (`mutations.json`).** Every mutation a reviewer performs is one
row of a JSON list, written beside its `findings.md`. The reviewer's prompt sets coverage, not a count:
each check the change adds or claims, and each changed condition, comparison or constant an output
depends on, attacked at least once; the checks do not count the rows, so `[]` still passes. Each
findings file owes its own record, so a re-check that writes `findings-fix1.md` into the same folder
writes `mutations-fix1.json` and leaves the earlier rows as they were. A `mutations*.json` that no
findings file owes is not read. **History is read as it is:** a findings file whose adding commit is
before `rounds.from` (the round names' date, below; one date for both rules) owes no mutation file,
because older reviews recorded their mutations as prose. A mutation file that exists is checked
whatever its date.

**Where a finding is, and where it came from.** Each finding in a findings file is headed `## <id>
(<severity>): <what>` and holds a `Site:` line (a path from the repository root and a line, or `none`) and an
`Origin:` line (`this`, `earlier` or `elsewhere`). `bakehouse ground` reads them; no check asks for them.

**The round names (`rounds`, declared once in record-contracts.json).** The first review writes
`findings.md` and `mutations.json`. The re-check of fix round N writes `findings-fix<N>.md` and
`mutations-fix<N>.json`, beside the first review's files. The mutation runner's batch log for a round
is declared beside them (`log`: `mutations.log.jsonl`, `mutations-fix<N>.log.jsonl`). These are the only names. A labelled
prediction round that is not a fix round (predict-gate's `.<label>` files, such as `moves.measured.golive.json`) is
reviewed under the record folder's next free round names (the next `fix<N>`, or the first review's when none is
taken), and its findings file says which labelled round it reviews. The brief
templates (`/bakehouse:change`, `/bakehouse:refactor`) and the reviewer's prompt state them literally, and a
runtime test fails if any of them names another. A findings-like file is a `.md` whose name holds
`findings`, `recheck`, `re-check` or `review-` (case ignored) and that no other job's marks claim (so
`prediction-review-fix.md` is the change job's). One under an undeclared name is refused by the stop
check, which names the pair to write instead (the name's own `fix<N>`, else the folder's next free
round), and flagged by records-check as `reviewer.rounds`. **History is read as it is:** a file
whose adding commit is before `rounds.from` is never flagged. The bound is the commit date, not
`records.since`, because a binding's `since` may already hold records written under the old names.

| Field | Holds |
|---|---|
| `id` | text, unique in the file |
| `mutation`, `site` | what was changed, and where; text, not empty |
| `gate` | a gate id from the binding's gate list (every `gates.*` pointer, resolved in the repository), or a path in the repository (`path::test` allowed; the path is checked). In records mode a path may also name a file in the records worktree, written from its root as the record folder's own path shows it: a driver is `runs/<run>/drivers/<file>`. Only the gate reads there; a `test-added` path is in the code. A list when several ran together; the kill rate counts the list as one gate, joined with ` + ` |
| `verdict` | `killed` (the gate failed on the mutation) or `survived` (it passed); any case |
| `disposition` | a survivor only, one of three. `open: <finding id>`: written at review time, before anyone has decided; the id must occur in the findings file beside it. The row stays as written: a later round settles it with a row in its own mutations file that carries `settles` (below). `test-added <path>`: a test file, under the test roots (`testRoots` in record-contracts.json, `tests/` and `test/`; a binding's `records.testRoots` replaces them), or `path::name` where the file defines each part (the last a `def test…` or a `class`, the parts before it classes). records-check also requires a non-merge commit that changed that test file, that the record's own commit reaches, and that has the commit which first added the paired findings file as an ancestor (or is it): a test-added test is written after the review that found the survivor, on a line that holds it (a test committed on a side branch before the review and merged after it does not count) (the stop check cannot see commits and checks the name only). `accepted: <reason>`: the reason states its reach as a count (`reach 0`, `reach: 3 of 35`). Absent or null on a killed row |
| `settles` | a later round's row only: `"<earlier mutations file>#<row id>"`, an earlier round's mutations file in the same folder and a survivor in it. The row is itself killed, `test-added` or `accepted:`; it settles that survivor, which no other row settles. The earlier row stays as written, and its own disposition is no longer judged, except that an `open:` id must still name a finding beside it |

Other fields (evidence such as the failing test) are allowed. A row the mutation runner wrote carries
`batch`, its batch id, and is reconciled with the round's batch log beside the file (below): every row
the log holds must be in the file with the same `id`, `batch`, `mutation`, `site`, `gate`, `verdict` and
`data` (the `disposition` may change), and a row's `batch` must be one the log holds for that id; a
missing log, or a line that is not a log line, is flagged too. A row without `batch` is the reviewer's
own (a two-edit mutant done by hand) and is not reconciled. The flag is `reviewer.mutations`; its
owner is the reviewer. It is raised for a findings file with no paired mutations file, an
empty one, one that is not this format, for **a survivor with no disposition** (`<id> survived and
has no disposition`), and for **an open survivor** (`<id> survived and is open (<finding>)`) until
a later round settles it with a row in its own mutations file that carries `settles` (the old row stays
as written); a clean
close does not supersede it, whatever folder it sits in. A record's
gate paths, `test-added` paths and gate ids are checked at the commit that last changed that file,
so a test deleted later does not reopen a closed record. The stop hook checks a records-mode record before it
is committed, in the code checkout on disk; when that checkout is not on the work order's branch (the item's
`branch:` line), it reads the record's code paths at that branch's tip through git, so a test file present only
on an unmerged work order's branch is not "not a path in the repository" (BK19). The next step is to write the file from the
review's own mutation table.

**Kill rate per gate.** Every row read in the window is counted per gate (killed, survived, the
mutation files it came from as `records`, and the work orders), in `records.json` (`mutations`) and
in the report. A file is counted once, though a folder named by several work orders belongs to each
of them; count runs from `records`, not from `workOrders`. It is reported, never a target: a target
invites easy mutants.

**The mutation runner (`runtime/mutate.sh`).** A reviewer, or an engineer, writes the mutants as a
JSON list of `{id, file, find, replace, note}` and runs them through the runner instead of writing a
harness:

```bash
runtime/mutate.sh --mutants <list.json> --record <review folder> --round first \
    [--repo <repo>] [--commit <rev>] [--binding <binding.json>] [--by reviewer|engineer]
```

An engineer passes `--by engineer`: its rows go to `engineer-mutations.json` (a fix round:
`engineer-mutations-fix<N>.json`) and its batch log to `engineer-mutations.log.jsonl`
(`engineer-mutations-fix<N>.log.jsonl`), so an engineer's batch never takes the reviewer's
`mutations.json` in the same folder. No check reads the engineer's file as a reviewer's record.

It refuses the whole batch, before anything runs, when `find` does not occur exactly once in the file
at the commit, when no `mutation.tests` entry names tests for the file, or when an id is already a row
of the round's file. Then, for each mutated file, it prints one line naming the test files added on the
branch (since its merge-base with the base branch: the one `mainFollows` names, else `main`, else `master`)
that the file's own route does not name, a line and not a refusal (BK25); a test file is an added file in a
folder that some route's tests are in. It makes a `git archive` copy of the commit (never the working tree), runs the
named tests on it unmutated first (a failing control refuses the batch), then plants each mutant in a
fresh copy, runs the tests with the block's `env` and `timeout`, and removes the copy. Before any test
runs, every mutant is planted once in an archived copy: a file that is a symlink or resolves outside
the copy, a `find` that does not occur exactly once there (overlapping matches counted; `git archive`
applies `.gitattributes`), or a replace that changes no bytes refuses the batch. After the control, the
probe runs for every mutated file: it empties the file in a copy and refuses when the named tests still
pass (a test that reads the file as text passes it, so alone it is the weaker check, and says so). When
the block's `loads` names the file (`{"files": <glob>, "command": [argv]}`), a load check runs as well,
before the probe: the command plus the file runs in an unmutated copy with the block's `env` and must
print that file in the copy. It proves where that command loads the file, not where the tests' own
runner does (a console script orders the module path differently), so it adds to the probe and never
replaces it. The block's `env` wins
over the caller's environment. Each verdict is first written to the round's batch log
(`mutations.log.jsonl`, `mutations-fix<N>.log.jsonl`, declared in record-contracts.json `rounds`), one
JSON line `{batch, commit, data, row}`, in one append, fsynced, and its verdict printed; only then is
the row appended to the record, under an exclusive lock on the record's folder, after re-reading the
file, so rows and dispositions written during a batch are kept. A row the batch wrote that an editor's
older copy dropped is written again and named; one whose runner fields (all but the disposition) were
changed is named and left as it is; either ends the batch with exit 3. A record that is not JSON at the
re-read stops the batch with exit 3, and the verdict is already printed and in the log. An edit made
after the batch's last append, or after it exits, is not seen by the runner: records-check reconciles
the file with the log and flags it, whenever the edit was made. An id already in the file stops the
batch (exit 3); an id already in the file or in the log at the start refuses it (a measured verdict is
copied back from the log, not measured again). The plan also refuses a relative test program that is
not a file with the exec bit at the commit, and a `--work` whose nearest existing folder is not a
writable folder. Exit 2 means refused with nothing written; exit 3
means stopped after a mutant ran, so rows may be written. SIGTERM, SIGHUP and Ctrl-C stop the tests and remove the work folder. Each result is
appended to the round's declared file (`--round first`: `mutations.json`; `--round fix<N>`:
`mutations-fix<N>.json`) as a row in the format above: `site` is `<file>:<line>`, `gate` the test path
that ran, `disposition` null, and `batch` the batch id. A survivor's disposition is the reviewer's to write; until then
records-check flags it. A run that times out writes no row and the runner exits 1. The reviewer still
chooses the mutants; a mutant that needs two edits is done by hand and recorded the same way.

The binding's `mutation` block names the tests per file glob; the first entry that matches decides
(`*` also crosses `/`). `{root}` in a command or an env value is the repository checkout, for what a
clean copy does not carry, such as an environment folder:

```json
"mutation": {
  "command": ["{root}/.venv/bin/python", "-m", "pytest", "-q", "-x"],
  "env": {"PYTHONPATH": "src", "PYTHONDONTWRITEBYTECODE": "1"},
  "timeout": 600,
  "tests": [{"files": "src/pkg/reader/*", "tests": ["tests/reader"]},
            {"files": "*", "tests": ["tests"]}]
}
```

An entry's `command` replaces the block's, and its `timeout` (whole seconds above 0) replaces the block's for
the control, the probe and the mutants of the files it matches; a control or probe that entries share gets the
longest. A whole-suite entry (one whose `tests` are the whole test folder) takes far longer than one file's
tests, and its control timed out at the block's 600 s three times (backlog 20): give that entry the suite's
parallel runner as its `command` (in bakehouse, `["bash", "tools/run-tests.sh"]`; in a pytest project, its
parallel plugin) and a `timeout` of its own, so the block's figure stays right for every other entry.

`links` (optional), `{"<path in the copy>": "<path in the checkout>"}`, is for a git repository the
checkout only points at, such as a data folder held in its own repository. Per batch, the runner takes one
`git archive` of that repository's committed HEAD into the work folder and links the path in every copy
to the snapshot, which is read-only, so a test that writes there fails instead of changing what the next
run reads; the live repository is only read. The HEAD is printed with the batch and written in each
row as `data`, so a verdict names the data it ran on. The snapshot is removed with the copies.

Preflight checks the block's shape (check 2) and that each test path and link target exists (check 3). A
test that reads a file neither the commit nor a linked repository's HEAD holds fails the control, and
the runner refuses every mutant judged by it. The copy has no `.git` either, so a test that needs one fails
the control too.

**The stop check.** The reviewer role has `run_record`. Its stop check also reads the reviewer
contract: each folder under the run folders' place (`runs/` in the records worktree in records mode; the
binding's `reviews` in tree mode), at any depth, in which the reviewer wrote a `findings*.md`
during its round must hold the paired mutations files and pass the same check (read from the working
tree, before it is committed). Each findings file written during the round needs its mutations file
written during the run too. A findings-like file written during the round under an undeclared name is
refused, naming the pair to write. Each findings file written during the round must not be empty, and
a contract (a `.md` whose name holds `contract`: `contract.md`, or a round's own such as
`contract-fix1.md`) sits beside it or in a folder above it inside the folder checked. An `open:`
survivor lets it stop. It is sent back once, with what is wrong. The round is the whole run, or, for a
reviewer its parent continued, the part since the parent's first message after its last delivered
hand-back (BK98). An earlier round's findings or mutations file changed in this round is sent back. Three
things count from the agent's own start, over the whole run: whether it wrote a record at all, which round
is its latest, and whether a findings file's mutations file is its own.

**Escalation.** A rule flagged on 2 or more work orders (overridden ones included) is written with
`promoteToCode: true` and `for: "owner"`: a candidate to be enforced in code rather than in a prompt.

**The register.** `records.json` holds no date and no head, so it changes only when the findings
do. It lists each code commit that names no tracker id (`uncreditedCommits`).

**Limits.** The check reads commit subjects, so a code commit whose subject names no tracker id
belongs to no work order; the output counts and lists those commits. A fix round's commit subject
starts with its work-order id. In a refactor, a folder that is neither a step folder nor marked by
a job is not read; code committed after the latest step proof is still flagged, whatever folder
records it. A record folder named without the id is
not found. It runs predict-gate's own check only on the pairs a clean close carries; a record with
no clean close is checked for its artefacts, not for whether its moves were predicted. Refactor
timing reads the latest commit that touches a proof, so a later commit that only edits a proof file
(a typo fix, no re-run) counts as a new proof and hides code committed before it. A squash puts code,
proof and any later code change in one commit, so code after the proof cannot be seen.
Only predict-gate's `check` is shared, not the rest of `close`'s verdict, so three cases that
`predict-gate.sh close` refuses still read as closed here, each needing a hand-written ledger line:
another work order's passing files copied into this work order's step folder; an unpaired measured
file left in the step folder; and a close-purpose refusal followed by nothing, which backs a later
hand-written override. One predict-gate function for the whole per-pair verdict, used by both,
removes all three.

**The ops-currency flag (`stream.currency`).** One flag for the project, not for a work order
(its work order reads `(stream)`; the id and that label are kept from the earlier release, so
registers compare equal), owner the PM, next step "bring the ops ledger up to date with the
repository's commits". It is checked only for an owned repository, and it is raised when the
post-commit hook's own drift check, `runtime/ops-gap.sh` at its default threshold (the 5 the hook
passes), warns that the ops ledger is behind the repository. Why: the hook's "commits behind"
warning once went unread for days. The flag is not counted toward promote-to-code.

```bash
python3 runtime/records-check.py --repo <repo> [--binding <binding.json>] \
    [--since YYYY-MM-DD] [--as-of YYYY-MM-DD] [--ref REF] [--code-roots DIR ...] [--no-write]
```

## The rule register

`runtime/rules.json` lists every rule sentence in the 13 process prompts (`skills/pm/SKILL.md`, the
`/bakehouse:change`, `/bakehouse:health` and `/bakehouse:refactor` commands, and every file in `agents/`)
and says who enforces each one:

| `enforcer` | Means | `proof` |
|---|---|---|
| `code` | a tool or hook refuses | the runtime test that shows the refusal, `<module>.<Class>.<test>` |
| `reviewer` | a review role's brief checks it | `<review brief path>: <the line that checks it>`; the brief is `agents/design-reviewer.md` or `agents/reviewer.md` |
| `prompt` | neither | who or what checks it; `code exists, no proof test: <path> …` when a tool refuses and no test shows it |

A rule sentence is a piece of a prompt between sentence ends, list-line starts and fence marker
lines, holding `must`, `never`, `always`, `refuse(s)`, `may not`, `do not` or `don't`, of any
length. Fenced text is read: a brief template is what an agent receives. The key is the file plus
the sentence with its whitespace collapsed, so a re-wrap moves nothing and a reworded rule is a new
key. A piece that holds a rule word but no rule is listed under `notRules` with the reason.

A file may hold the same sentence more than once, for example a rule in the prose and again in a
brief template. `copies` lists each such sentence with the heading above each copy (the nearest
markdown heading outside fenced blocks, or `(top)`). Every other sentence must appear once.

`runtime/tests/test_rules_register.py` fails when a prompt gains, loses or rewords a rule sentence
the register does not list; when a copy is deleted, added, or moved under another heading; when a
new agent or role file is missing from `files`; when a `code` proof names no test case; or when a
`reviewer` proof names a file that is not a review brief, or a line that is not in it. Edit the
prompt and the register together.

The register checks bakehouse's own prompts, so the test runs only where `BAKEHOUSE_RULES_REGISTER=1`
is set: bakehouse's own CI sets it. In your own install the prompts are yours to edit, and the
test skips.

The register is the input for promotion: a lapse of a `prompt` rule makes it a candidate for code,
and a `code exists, no proof test` entry needs only its test.

Limits:

- The test checks that a proof exists, not that it proves the rule. A `code` proof may name any
  test that loads; a rule may be relabelled, or moved to `notRules`. Only a reader of the
  rules.json diff catches that.
- A new command file, or an agent file in a subfolder of `agents/`, is not read. The three
  commands are the owner's scope; a fourth needs the owner to add it.
- A rule word split by emphasis (`Do **not**`), a curly apostrophe (`don’t`), and a following
  sentence with no rule word that weakens a rule (`Unless asked.`) are not read. Neither is any
  other rule written without a rule word.
- Ids follow census order within each file. A new entry takes the next number, so no id moves when
  the register is edited; a census rebuilt from scratch can renumber them.
- A re-wrap that starts a line with `-`, `*` or a digit inside a sentence splits it, and the test
  fails until the entry is updated.
- A rule repeated in another file is its own entry; only its note names the other.
- A binding cannot yet add the repo's own rule files.

## Ownership

- **`owned: true`** — jobs run, the ops ledger records them, and `bakehouse setup` writes a
  post-commit hook into the repo's local hooks folder, which git never commits. A hook without the
  team's marker is never overwritten.
- **`owned: false`** — the repo belongs to another party. The health watch drafts a proposal for
  the `approver`; it offers no job. A job runs only inside a recorded approval of that exact scope
  in `approvals.json`, and its only output is a pull request. The ops ledger refuses the repo.

`approvals.json` is a list. Each record has a `scope` — `{"part": "<part>"}` or
`{"workOrder": "<id>"}` — and a `consumed` field the job fills in. A consumed approval never starts
a job again.

## Preflight

`runtime/team-preflight.py <refactor <part> | change <id> | health | startup>`. It reads files and
runs read-only git commands; it writes nothing. One line per failure; exit 1 on any failure.

1. The binding exists.
2. It parses, has the fields its `owned` value requires, only adds to the record contracts
   (`records`), and uses only the closed placeholder list. `refactor` and `health` also need `register`
   and `signal`. `change` and `startup` do not; when the binding has them, checks 2 and 4 check them as
   for any job. `change` and `refactor` need code roots, as their code commits are told apart by them:
   `signal.codeRoots`, else `records.codeRoots`. With neither, preflight fails: "name the code folders in
   records.codeRoots (or signal.codeRoots)". A binding whose `signal.codeRoots` and `records.codeRoots`
   name different folders fails, for every job, with one line naming both. A field of the wrong type fails, for every job: a `register`
   that is not a string, or a `signal` that is neither a string (a command or a pointer) nor an object
   (rules for the shipped script). An empty `register` or `signal` counts as missing. A `mainFollows`
   that is not an object with a non-empty string `branch` fails. A `careLimits.paths` glob that can match
   nothing under a code root is a note, not a failure: a work order that changes only files it matches
   commits no code under the code roots, so `seal-code` finds nothing to seal. If those files are code, add
   their folder to the code roots. A `counts` entry that does not read is a note too ("Counts").
3. Every path field exists in the checkout. Each `records.codeRoots` entry is one, for every job; an entry
   that starts with `:` or holds `*`, `?` or `[` is a git pathspec or a glob, and fails. `reviews` is one
   folder, read by the role hook's own rule: `null`, a list, a full path (one inside the repository too)
   and a path with a `..` part fail, as they do at dispatch. A `mainFollows` branch the main clone does not
   have fails, naming it.
4. Every pointer finds its key. A gate the repo wrote as prose is listed, not failed. A rules `signal`
   whose `codeRoots` is not a list of one or more folder names fails in one line. An entry of nothing but
   slashes, such as `/`, is not a folder name: check 4 uses the rule close uses for code roots.
5. Every role the job dispatches resolves. A role table (the personal one or the shipped one) that cannot
   be read, does not parse, is not a JSON object or has a `roles` that is not an object fails, named. So
   does a binding whose `roles` is not an object. A `model` or an `effort` in a role table that is neither a
   ladder word nor a `pm` form is named in a note, and is not a failure ("Roles").
6. For a job when `owned` is false: an unconsumed approval of this exact scope exists.
7. For `change <id>`, when reservations are on (`tracker.reserve`; with no `FORMAT` file in the records folder, once the records branch holds a floor): the id has a
   reservation on the records branch, or is at or under the floor. A reservation by another writer is a
   note. Check 2 checks `tracker.reserve`'s shape, for every job ("Work-order ids reserved before use").

`startup` mode runs checks 1 to 4, for a session start that knows the repo folder: it exits 0, and the
session carries any failure into its hand-back without stopping.

## The ledgers

All are append-only JSON lines in the project's records folder. A wrong row is never edited; a
correcting row follows it. `docs/TOOLS.md` lists the tools, and each tool's header comment is its full
reference.

| Ledger | Written by | What it is for |
|---|---|---|
| `ops/events.jsonl` | `ops-event.sh` | how the work was run: agent runs, fan-outs, loops, gates refused, decisions asked. `ops-gap.sh` reports how many commits it has fallen behind. |
| `decisions/ledger.jsonl` | `decision.sh` | every question put to the owner, the recommendation, the answer, and later the outcome. `DECISIONS.md`, at the top of the records folder, is the generated view. Scores agreement per category. Also the switch for unattended mode, and the PM's assumed answers ("Unattended mode", below). |
| `spend/ledger.jsonl` | `spend.sh` | measured tokens per agent, grouped into waves with a ceiling. |
| `ratifications/ledger.jsonl` | `ratify.sh` | which entries of a closed vocabulary two blind readers agreed are right. |

Each ledger above is its single file plus one file per writer, read in that
order ([One records file per writer](#one-records-file-per-writer)).

No record holds an absolute home path (0.18.1). Every line bakehouse writes to a ledger, the lanes ledger
and `DECISIONS.md` passes through one function (`locator.scrub`) first: a path under the project's
repository or its records worktree becomes relative to that root (the longest one), and any other path
under a home folder (`/Users/<name>/`, `/home/<name>/` or `$HOME`) becomes `~/...`. A chained ops line's
`prev` hashes the scrubbed bytes, so the chain stays whole. Older lines are never rewritten: `bakehouse
status` prints one line counting the record lines that still hold an absolute home path, in each of the
five ledgers' files, with the first line's number, and refuses nothing. The count looks wider than the
rewrite does (any `/Users/<name>` or `/home/<name>` not on a URL's host), so a line it names may be a
false alarm, such as a web path `/home/index.html`. Both match the folder name in any case (`/users/bob/`,
the same folder on macOS, 0.18.38). Known limits: a web path such as `/home/index.html` is rewritten too
(`~`), since leaving a home path is the worse error; and a user name with a space (`/Users/john doe/`) keeps
its second word.

A relative path in a record does not say which root it is relative to: the project's repository and its
records worktree both write `ops/a` for their own `ops/a`. No bakehouse tool reads such a path back. A
path under neither a root nor a home folder (for example `/tmp/...` or `/srv/...`) is left as it is.
A home path glued to an option is scrubbed too (`-I/Users/Bob/inc` becomes `-I~/inc`, and from 0.18.18
`--flag-x/Users/Bob/a` becomes `--flag-x~/a`), and so is one with extra leading slashes (`//Users/Bob/a`
becomes `~/a`, 0.18.18). A home-like path after a plain word (`a-b/Users/Bob/a`) is left alone: it may be a
relative path. A user name with a space still keeps the part after the space (below).
Two forms read oddly but leak nothing: a root that ends a sentence becomes `.` before the full stop
(`see ..`), and a user name holding a space keeps the part after the space (`~ last/a`).

`predict-gate.sh` and `save-report.sh` keep no ledger: the first compares a written prediction with
measured outputs and refuses any move nobody predicted; the second saves an agent's report
byte-for-byte.

### What a PM session itself has used

The spend ledger has rows for agents and none for the PM session. An agent's tokens there are its context at its last
turn, not its cost: every model call reads its whole context again, so a run's cost grows with its calls too.

`bakehouse usage [--day YYYY-MM-DD] [--transcript <path>]` (BK81, `runtime/bakehouse_usage.py`) reads the usage lines
of the PM session's own record and of its agents' records, for one day (default today). It writes nothing.

**What a day is.** A day is the UTC date. With a weekly reset kept (the readings of `bakehouse team reading`, below, hold
its time), a day is the 24 hours from the reset's clock time, in UTC; the reset's date does not count. With no `--day`,
it is the day that now is in; `--day D` is the 24 hours from D at that time. The first line then names the day's two ends
in place of the date, and a line that says there are no calls names them too. A readings file that does not read leaves
the UTC date, and one `problem:` line names the file and says why.

| Figure | What it is |
|---|---|
| calls | the model calls: one message id is one call |
| average context | the mean over those calls of a call's context: its input, cache read and cache write tokens |
| tokens | the sum over those calls by kind: input, cache read, cache write (with its 1-hour part), output |
| context now, highest context | the PM session's context at its last call of the day, and its highest that day; both are of any model, and the print names the model of the last call |
| first call, last call | the times, in UTC, of the PM session's first and last call of the day; with a reset kept, each names its date before the time |
| share | the PM session's part of what it and its agents used of one model, three ways: at the API's price ratios (input 1, cache read 0.1, cache write 1.25, or 2 for its 1-hour part, output 5), at those ratios with cache reads counted as nothing, and unweighted |

A figure that cannot be measured prints `not measured` with the reason, never 0.

Named limits:

- The usage fields are Claude Code's and can change without notice. A usage line that does not read is left out, and
  the print says how many were.
- The price ratios are the API's. They may not match how a subscription's limit counts.
- A day starts at one clock time: midnight UTC with no reset kept, so a working day that crosses it shows as two.
- The reset's time is the one last given with `--resets`, in UTC: when the usage page shows another clock time, the owner
  gives it again.
- `--day D` names another 24 hours on a computer with a reset kept than on one without.
- The first day after a change of the reset's time can overlap the day before it.
- A session that was compacted keeps one record, so the figures run across compactions.
- The time of a full read grows with the record (2.3 seconds for 618 MB).
- The record is looked for under `~/.claude/projects/`, so another Claude Code configuration folder needs
  `--transcript`.
- Two sessions cannot share one id, so more than one file for one id is a fault of the folder, and the command then
  names `--transcript`.
- A message id that stood in both the PM session's record and an agent's would count on both sides, and one that stood
  in two agents' records counts once (neither was seen among the 31,187 ids of one session).

### The Team table: who cost what today, by role

`bakehouse team [--repo <path>] [--day YYYY-MM-DD] [--transcript <path>] [--table-only]` (BK86,
`runtime/bakehouse_team.py`) prints one row per role with calls on one day (default today): the PM session, each
kind of agent it started, and the other sessions on this computer. It writes nothing. `templates/boards/team.md` is a
board of it.

**The day** is the one `bakehouse usage` counts ([above](#what-a-pm-session-itself-has-used)): the UTC date, or with a
weekly reset kept the 24 hours from its clock time. The calls and the spend rows of the table are those of that day. With
a reset kept, one more line stands at the end of the print, after a blank line: the day's two ends, and that a day starts
at the weekly reset's time.

| Column | What it is |
|---|---|
| Ran on today | the models, by name; with several, each one's share of the role's weight |
| Runs today | the PM's model calls (steps), or how many agents ran |
| Used of your week, today | the role's weight as a percent of the owner's week, by the readings below |
| Tokens today, New | every token, and those that are no re-read from the cache |
| Share of today | the role's weight over the day's |
| Against told size | the recorded tokens over the told sizes (`predictedTokens`) of that kind's agents whose last spend row is of the day; a correction that names no told size keeps the last one |

A weight counts a model's tokens by kind and by model family; the four pairs of weights stand in
`runtime/bakehouse_team.py`.

**The readings.** The percent needs the owner's readings of the weekly bar. `bakehouse team reading <all> <fable>
[--resets YYYY-MM-DDTHH:MM]` adds one, in whole percent, at the clock's time. The first one needs `--resets`: the reset
time the usage page shows, in UTC. They are kept in `team-readings.json` in the machine folder, not in the records. When
the reset has passed, the next reading moves the week on. The rate comes from this week's readings once both bars have
moved 5 points; until then last week's rate stands, and a line says so. With no rate the cells print `not measured`, and
the line after the table says what is missing.

**The lines after the table.** With a rate, the first line gives both bars now, by this measure, and the owner's last
reading. Between a reset and the next reading it says that the bar went back to 0 at the reset, and names no reading of
the owner's. When session records or lines do not read, one more line counts them and says that the totals are low. A
print of the table alone has none of these lines, and no line that names the day.

Named limits:

- The reset's time is the one last given with `--resets`, in UTC: when the usage page shows another clock time, the owner
  gives it again. `--day D` names another 24 hours on a computer with a reset kept than on one without. The first day
  after a change of the reset's time can overlap the day before it.
- The percent is a fit for this computer. The weekly bar counts every computer, so with use elsewhere since the reset
  the percents read high.
- A reading is a whole percent, and the weights are a fit, not a published figure.
- `Other sessions here` sums the usage lines of every other session record on the computer, of any project, and prints
  no name.
- A week whose rate is changed for a time (a promotion) does not give the next week's rate.
- `Against told size` joins a spend row's `kind` to the role of the same name. An agent recorded under a kind that no
  row is named after counts nowhere, so a `—` can mean that, as well as no told size.
- The time grows with the records changed since the day began, or since the first reading the rate rests on. A board's
  command has 30 seconds, and the beat's boards share 8. On one computer the table took about 2 seconds with no
  readings on file, when it reads the day's records, and about 5 seconds with last week's rate, which reads up to two
  weeks of records.

### Turn caps

An agent that stops at its turn cap is recorded as an `agent-run` with outcome `turn-cap`: `count` is
the turns it used, as the harness reported them, and the note starts `briefed <N|-> of cap <M>`, the turns
the PM estimated for the brief (`-` for none) and its agent type's `maxTurns` (`agents/<name>.md`). ops-event.sh
keeps both as `turnsBriefed` and `turnCap`, and refuses a turn-cap event without them. A cap hit means the brief
asked for more work than fits the agent type, so before each dispatch the PM states a turn estimate against
the cap beside the token estimate, to the owner, and splits or cuts a brief that does not fit. The brief itself
shows the agent no turn or token budget other than the stop line, which is a backstop: the harness enforces the
cap, and the stop-line hook the stop line.

Agent types with no `maxTurns`: `absence-check`, `blast-radius`, `count-check`, `human-expert`.
Bakehouse sets no turn cap for these checkers, so a turn-cap event, which needs `of cap <M>`, does not
apply to them. The PM states their turn estimate with no cap beside it. If one of them stops before its
answer, it is recorded as an `agent-run` with outcome `stopped`, and the note says why.

Fix rounds and andons each have an event of their own (BK68), written by `decision.sh`, and so does an architect
look (BK69), written by `spend.sh`; never by hand:

| kind | written by | its own fields |
|---|---|---|
| `fix-round` | `decision.sh ask --fix-round N` (after the ask row; a refused ask writes none), and `decision.sh backfill-rounds` | `round`, `ask` (the ask's id), `opener` (review, owner-blind-review, andon, recheck-of-round, suite-at-merge, pm-before-review, or null), `findings` (the findings file relative to the root that holds the project's run folders: the records worktree in records mode, the repository in tree or local mode; or null) |
| `andon` | `decision.sh ask --task <id> --andon <kind> --andon-path <file>` | `round` (the task's latest fix round, or null), `andonKind` (one of the six in commands/change.md step 6, item 4), `path` (from the repository root, with `~`, `..` and links resolved; a path outside the repository is refused), `ask`, `outsideGround` (the path under none of the work order's `ground:` paths; null with no ground line) |
| `look` | `spend.sh record --kind architect --look-report <file> --look-area <slug> --look-signs <list> --look-verdict <v> --look-findings <n> [--look-reach <paths>] [--look-read <paths>] [--look-level R1\|R2\|R3\|R4]` (after the spend row, with `--repo` and `--no-ops` too; a refused record writes no row, no event and no file) | `look` (the look id, `l<YYYYMMDD>-<area>-<n>`, n counting up for that area and date), `area` (a slug), `signs` (look-visits, look-findings, look-fix-round, look-altitude, asked), `reach` and `read` (paths from the repository root; a path outside it is refused), `report` (`looks/<look id>.md` in the records, saved by save-report and committed by path), `verdict` (restructure, redesign, refactor, method, accept, partial; BK72: six), `tally` (`{"findings": n, "disposed": null}`; BK72: when the report holds a findings table, a `Findings table` heading and then the columns id, finding, origin, where, disposition, n is its row count, or the record is refused; fix round 1: the heading's words may differ in case, follow a number or end with a colon, the column names may differ in case, and lines may stand between the heading and the columns; a row with every cell empty is not counted; a table that does not read is said on stdout, not refused), and, last and only when `--look-level` is given, `reachLevel` (R1 to R4, the reach level the look ended at; BK72: a look event without it stays valid and reads as R1); the look's task is the event's own `task` |

`decision.sh backfill-rounds` writes one `fix-round` event for each fix-round ask that has none, stamped with the
ask's time and the note `backfilled from decisions <id>`, with `opener` and `findings` null; its `commit` is the
HEAD at the backfill, not at the ask. It is refused when no event is missing, so a second run writes nothing.

### Stop lines

An agent cannot see its own token use, so a stop line written only in its brief is a guess on its side.
`runtime/stop-line.py` (0.18.16), a PreToolUse hook on every tool, holds it. For a tool call made inside a
subagent, it reads the agent's transcript: the first record is the dispatch prompt, and the last usage
record's input, cache creation, cache read and output tokens add up to the figure the harness reports when
the agent finishes. When the dispatch prompt has a line `Stop line: <tokens>` (`90,000`, `90000` or `90k`,
then a space or the line's end) and that total is at or past it, the tool call is denied. Other forms
(`1.5k`, `120.000`, `90 000`, `**Stop line:** 90,000`) are not read as a number, and the agent-roles hook
says so at the dispatch (0.18.36), or refuses it when it is a team dispatch with a brief (BK52).
The reason gives both figures and tells the agent
to send its findings so far, and to say what is left undone. It also says the agent's parent can continue it
with a higher stop line, and asks the agent to name in its report what is left undone and what it would do next
(BK27).

- Before the line, from 80% of it, the hook tells the agent once how much is left (BK27): one line of text
  through PreToolUse `hookSpecificOutput.additionalContext`, with no `permissionDecision` key, so the call goes
  on as it would have (an `allow` would skip the user's permission prompt). The notice gives the tokens used,
  the line and what is left, and asks the agent to finish the check in hand, write its record and send its
  report before the line (at the line, only the report and one closing commit of work already staged go
  through). It comes once per stop line given: one marker per agent, line and count of the parent's messages
  that set a line, in the machine folder (`stop-line-notice/<agent id>-<line>-<count>`), created once and never
  rewritten, so two tool calls at once give one notice, and a raised or lowered line, even back to a value
  noticed before, gives a new one. A marker that cannot be written gives no notice. At an agent's final stop, any marker older than 7 days is swept; an agent's fresh markers stay, so a resumed agent keeps its one notice and one closing commit. The report tools get none. That a dispatched agent receives the text
  is read from the harness's PreToolUse schema (Claude Code 2.1.330), not yet seen live.

- The tools that send a report, SubagentHandback and SendMessage, are let through past the stop line
  (0.18.17). 0.18.16 denied them too, and a stopped background agent's report was lost.
- One closing commit of work already staged is let through past the line, once per agent (0.18.33): a plain
  `git [-C <dir>] commit` with a message (`-m`) and only `--trailer`, `-q` or `-s` besides, or bakehouse's own
  `predict-gate.sh seal-code <work order> <round> [--repo <dir>] -- -m ...`, by its full path or as
  `bakehouse run predict-gate.sh seal-code ...` (BK24). Anything with `-a`, `--all`, a
  pathspec, `--amend`, `-F`, `--no-verify` or no message is denied, as is a second commit.
- The command is judged as the shell will run it (0.18.35): a shell operator, or `{ } * ? [ ] ~ \ #`, outside
  quotes is denied, and so is `$`, a backquote or `\` inside double quotes. A message in quotes may hold any
  other text: brackets, `&`, `<`, `>` and more lines. The deny reason names this shape.
  `${CLAUDE_PLUGIN_ROOT}` counts as bakehouse's folder only where the shell expands it, outside single quotes.
- The once is kept by a marker in the machine folder, under `stop-line-commit/<agent id>`, with the
  repository's HEAD at the time: `git -C <dir>`'s, else the working folder's. seal-code commits in the
  working folder's repository whatever `--repo` names (`--repo` picks the project), so its once watches that
  one (0.18.36). A commit that failed leaves HEAD where it was, also in a repository with no commit yet, so
  its retry is let through; once HEAD has moved, the once is used.
- At SubagentStop, an agent at or past its stop line is let stop, not sent back to write its records or its
  prediction, because the stop-line hook would deny that work; the user is told what it left undone
  (0.18.36).

- The line goes in the dispatch prompt itself. A stop line only in a brief file the prompt points to is not
  read, and a team dispatch with a brief and no line the hook reads is refused (`dispatch:stop-line`, BK52).
  A team dispatch with no line and no brief (its prompt names no brief file, `Work order <id>:` line or
  `Record folder:` line, so that refusal does not reach it) goes ahead with one note saying it runs with no
  limit and naming the form `Stop line: 90,000` (BK53).
  A later message from the agent's parent (SendMessage) with a `Stop line:` line of its own replaces it,
  raised or lowered, and the latest one wins (BK4). The hook knows a parent's message by the transcript line's
  type `user`, string content and `origin.kind` `coordinator`, a harness field it does not document; a tool
  result, a task notification or a file the agent reads never sets the line. A parent's line that does not read as
  a number of tokens leaves the line as it was, and the stop message names it. So does a later message naming a
  stop line under an origin kind other than `coordinator`, `peer` or `task-notification`, or with none: the stop
  message names its kind, in case the harness renamed the field (BK25). agent-roles.py's stop check reads
  the line with the same function (stop-line.py `line()`).
- The check uses the last finished turn: the turn that crosses the line finishes, and the next tool call is
  the first one denied.
- An agent with no `Stop line:` line in its dispatch prompt or in a parent's message, and the main session, are
  never stopped.
- It fails open: an input or transcript it cannot read lets the call through.
- The total includes the agent's start load, about 32,600 tokens (its instructions and tools, measured
  2026-12-03). At the dispatch, the agent-roles hook notes a stop line that leaves less than 30,000 tokens
  above it, a line under 62,600, and lets the dispatch go ahead (0.18.27).
- Measured start-up (BK5). At SubagentStop the agent-roles hook reads the agent's first usage record (its
  tokens before any work of its own) and keeps it in the machine folder, `start-up/<agent id>.json`;
  `spend.sh record --agent <id>` puts it on the row as `startUp` and removes the file (a `--correct` row
  keeps the earlier row's figure), and `spend.sh report` gives each kind's median start-up. A first record
  that finds no file says so in one line, `no start-up file for <id>`, and its row and exit code are as
  before (a `SPEND_TS` backfill does not print it). At a dispatch, when the role has a measured median, or
  the prompt has a line of its own `Predicted tokens: <tokens>`, the note compares the stop line with that
  median (else the median over every measured agent, else 32,600) plus the predicted tokens (else 30,000) and names both figures. With neither, the note
  is the one above. The PM's prompts carry no `Predicted tokens:` line: an agent reads a figure in its
  prompt as a budget, so the PM states its prediction to the owner instead.

### Why the confidence, and whether it is the proper fix

A confidence alone does not say what the doubt is about. A score of 0.7 can mean doubt about the fix,
or doubt about a bumpy step, a flaky suite or a cost that may run over. So `decision.sh ask` takes two
more arguments (0.18.0):

- `--confidence-why <text>`: one line, what is known and what keeps the score from being higher. The
  ask event keeps it as `confidenceWhy`.
- `--proper-fix <text>`: `yes`, or `no: <the proper fix>`. A stopgap says so and names the fix it stands
  in for. The ask event keeps it as `properFix`: `{"verdict": "yes"}` or `{"verdict": "no", "fix":
  "<text>"}`. Any other form is refused with gate `decision:proper-fix`, and so is `no:` with nothing
  after it.

Both are required when the confidence is below the project's line, and optional at or above it. The
line is the key `"whyBelow"` in `runtime/decision-config.json`, 0.8 by default; a project's
`.team/decision-config.json` overrides it, as it does the other keys. `"whyBelow": 0` turns the
requirement off. A value that is not a number from 0 to 1 is refused with gate
`decision:why-below-config`, by every `ask` but a backfill. A missing argument is refused with gate
`decision:confidence-why` or `decision:proper-fix`; the message names the argument and the line, and
names both when both are missing. An autonomous decision follows the same rule. A backfilled ask
(`DECISION_BACKFILL=1`) is not checked: a `--proper-fix` of another form is not stored, and `whyBelow` is
not read. Both values are stored on one line (line breaks become spaces).

`decision.sh review` shows the two fields in a `why conf` and a `proper fix` column, and `DECISIONS.md`
under the recommendation; `bakehouse status` shows them on an assumed answer to confirm. Each shows them
only when the ask has them, so an older ledger reads as before.

### Unattended mode

When the owner is away, a question can wait for hours on a decision the PM could make well.
Unattended mode lets the PM record its own recommendation as an assumed yes, marked as one, for the
owner to confirm or reverse on return.

**The project turns it on.** It is off by default, because it changes who decides. The project's
`.team/decision-config.json` turns it on; its keys merge over the defaults in
`runtime/decision-config.json`:

```json
"unattended": {
  "enabled": true,
  "afterMinutes": 30,
  "bands": [{"maxTokens": 100000, "above": 0.75}, {"maxTokens": 500000, "above": 0.85}],
  "neverCategories": []
}
```

- `bands`: the confidence an assumed yes needs rises with the step's estimated tokens. A step up to
  100,000 tokens needs a confidence strictly above 0.75. A step up to 500,000 needs one strictly above
  0.85. A step above the top band is never assumed; it waits for the owner. An estimate of 0 is a step
  with no AI. A project's `bands` replaces the default list whole.
- `neverCategories`: the categories that always wait for the owner. The category is compared without
  regard to case or spacing.
- `enabled`: only the JSON value `true` turns the mode on. Any other value, the text `"true"` included,
  leaves it off.
- A block of another shape is refused with gate `decision:unattended-config`, by every command that
  reads it, with a message naming `.team/decision-config.json`. Another shape is: not an object; `bands`
  not a list of `{"maxTokens": <whole number>, "above": <number>}`; `neverCategories` not a list of
  text. `bakehouse status` names the file too, and exits 1.
- `afterMinutes`: how long a question waits with no answer before the PM may start the mode. The PM
  reads it; no tool does, because a session acts only when it is woken.

**The switch.** `decision.sh unattended start --why "<text>" [--wave <spend wave>]` and
`decision.sh unattended stop` each append one event to the decision ledger:
`{"kind": "unattended", "action": "start" | "stop", "ts", "stream", "why", "wave"}` (`why` and `wave`
on a start only). A start is refused while the project has not turned the mode on. A stop is always
taken, because it is the safe direction. A start is also
refused while the mode is on (gate `decision:unattended-on`): stop it first. `--wave` is not checked
against the spend ledger. The mode is on when the project turns it on and the latest switch event is a
start.

**An assumed yes.** `decision.sh answer <id> --assumed --est-tokens <n> [--notes ...]` records the
ask's recommendation as an answer with `"agreed": true`, `"assumed": true` and `"estTokens": <n>`.
`--choice` may be left out; given, it must be the recommendation. It is refused, each with its own gate
id (table below), when the mode is not on, `--agreed` is given, the owner has already answered it, the
ask has no recommendation or no confidence, the ask names `--approves`, the ask was asked `--blind`, its
category is on the never-list, its category is not in the project's categories (`ask` still takes any
category, with a note; a project lists its own in `.team/decision-config.json`, and that list replaces the
default one; a `categories` that is not a non-empty list of text is refused, by `ask` too, with gate
`decision:categories-config`), the estimate is above the top band, or the confidence is not above its
band's line. A blind ask measures the owner's own answer, so it always waits for the owner. The owner confirms or reverses it on return with the normal
`decision.sh answer`; the latest answer counts, as always.

**An assumed yes is never the owner's voice.**
- The scores leave out a decision whose latest answer is assumed: it counts in neither agreement,
  calibration nor autonomy until the owner answers it.
- `predict-gate.sh close` refuses a cited decision whose latest answer before the commit is assumed,
  with the reason "an assumed yes, not the owner's" (gate `predict-gate:close`); `revise` and `retire`
  refuse one the same way (gate `predict-gate:input`).
- `bakehouse status` shows whether the mode is on, and lists each assumed answer to confirm
  ("Reading team state").
- `DECISIONS.md` and `decision.sh review` label an assumed answer as the PM's, to confirm.

A ledger with no switch events and no `assumed` field reads and scores exactly as before.

**Spend headroom.** `spend.sh headroom <wave> --est <tokens>` exits 0 when the wave's spend plus the
estimate fits its ceiling, and prints what is left after it. Otherwise it exits 1 with gate
`spend:headroom` and prints what is left now (0 when the wave is already over). A closed wave is
refused with gate `spend:wave-closed`. It writes nothing. Headroom counts recorded spend only, and an
agent still running has recorded none. So `--est` is the next agent's estimate plus the estimates of
every agent still running. The PM runs it before every dispatch while the mode is on, so a run stops
before its ceiling when the estimates hold.

**A wave's spend.** `record --tokens` is the agent's total so far. A wave's figure is the tokens its agents
added while in it, worked out from each agent's rows in ledger order:
- A row in the same wave as the agent's last one corrects what it added there.
- A row in another wave with more tokens adds the difference to that wave.
- A row in another wave with the same tokens or fewer corrects the last wave: what was added there moves.
- A `--correct` with fewer tokens and no `--wave` goes in the wave of the row it corrects, not the open wave
  (0.18.42; before, it moved the agent's whole spend into the open wave). The same total with no `--wave` still
  moves to the open wave (a wrong wave put right). A higher total with no `--wave` is a continued agent: what it
  added goes in the open wave.
- A wave's amount is never below zero: what is missing is taken from the agent's wave before.

The waves, and no wave, always sum to the agents' totals. Only what the agent added last can be corrected, and
`record` prints a line when a wave loses tokens by it. So a ceiling, an estimate and a `--predicted-tokens`
(all the agent's rounds in the wave) are always for this wave alone, never a running total, also when shown to
the owner.

A ceiling raise the owner approves keeps the wave: `spend.sh wave raise <wave> --ceiling <tokens> --decision <id>`
writes one `wave-raise` line (the new ceiling, the one it replaces, the decision), so one chain's spend stays in one
wave (0.18.6). The wave must be open and the new ceiling above the old one. The decision is the owner's, in this
project's decision ledger: its latest answer is not an assumed one and was not set by hand, and it chose the ask's
approving option. Which answer is the latest follows the same rule as `predict-gate.sh` (`decision.latest_answer`,
[PREDICT-GATE.md](./PREDICT-GATE.md)): real answers in stamp order; a backfilled answer, or one whose `ts` does not
read as a time, is overridden only by a real answer written after it in the same writer's ledger file (BK16). Only an
answer stamped at or before the time spend stamps the raise counts, and a `SPEND_TS` that does not read as a time
is refused. An ask
with no approving option (no `--approves`) approves no raise, whatever its answer (0.18.42; before, an agreed
answer approved one, so agreeing to "keep" raised the wave). A decision approves one raise: a decision an earlier raise
names is refused. Each refusal is gate `spend:wave-raise` and writes nothing.

**Closing a wave over its ceiling** (0.18.40). `spend.sh wave close <wave>` on a wave whose spend is over its
ceiling, with no raise covering it, is refused unless `--decision <id>` names the owner's decision accepting the
overrun, checked as a raise's is (answered by the owner, not assumed, not set by hand, not autonomous, approving). The decision is
recorded on the wave-close event. A decision approves one raise or one over-ceiling close; one whose ask names
waves (`decision.sh ask --waves a,b,c`, BK9) approves one over-ceiling close of each named wave and of no other wave,
and a raise still needs its own decision. Each refusal is gate
`spend:over-ceiling` and writes nothing. A wave at or under its ceiling closes as before. Before 0.18.40 a wave
closed at any spend and only printed the percent.
An ask with `--waves` whose approving option says raise, raises, raised or raising is refused when it is asked (BK93,
gate `decision:approves`): a raise takes its own ask.
Before 0.18.6 a raise was a new wave (close the wave, open one with the new ceiling); those waves stay as they are.

### Decision triggers

`decision.sh ask` has seven triggers (four since 0.11.0, three more since BK61). Each prints one line on stderr whenever its rule
applies, whether the ask passes or is refused:

```
decision: <name> trigger: <why>
```

| trigger | applies when | the way through |
|---|---|---|
| `upstream` | a fix round (`--fix-round N`) | `--upstream` |
| `re-check` | fix round 2 or later | `--rechecked` |
| `step-back` | fix round `stepBackRound` or later (3 by default), or a third round asked | `--stepped-back` |
| `altitude` | a change with `--layer out`, or `--owners` 2 or more | `--architect-option`, or a recorded architect run |
| `fix-of-fix` | a fix round, and a finding in the work order's findings files (`findings.md`, each `findings-fix<N>.md`, and `owner-blind-review.md` from the working tree, at any depth in the run folder) has `Origin: this, round K` with K below the round asked: it sits in code an earlier fix round wrote | `--stepped-back` |
| `outside-ground` | a fix round, and the Site lines of the findings this work order caused (Origin `this`) name 2 or more files git tracks outside the work order's `ground:` line | `--stepped-back` |
| `pm-cause` | a fix round given `--pm-cause`: the finding came in with a PM decision or workaround | `--stepped-back` |

**The round count (BK54).** The re-check and step-back triggers read the work order's round count, so they
fire when no ask passes `--fix-round`. The count is the highest of: the `--fix-round` of its asks in the
decision ledger; the N of a `findings-fixN.md` file, or N-1 of a `review-rN/` folder, in its run folders
(`review-r2/` and `findings-fix1.md` both name the second review, the one after fix round 1); and its
engineer runs that come after a review. For that last one, its spend ledger rows of kind engineer (a
`--correct` row fixes a figure and is no run) and its reviews are taken oldest first, and an engineer row
that comes after a review opens a round when no engineer row has followed that review yet. A review is a
reviewer row in the spend ledger, or a `findings*.md` file in its run folders on disk, at the time the file
was last written. A run is placed by its record time, so an engineer recorded after its reviewer, or a
findings file edited after the fix engineer, is placed wrong (a known limit). So the resumes of one
engineer with no review between them are one run. A round pairs an engineer run with a review of the same
step (the owner's ruling, 18 Dec): a spend row names no step, so for a work order whose run folders name more
than one step (`{n}` of the binding's `reviewName`, a refactor) the spend rows count no round, and its rounds
come from its asks and its folder names; a change job (one step) counts as above. And two engineers
after one review are one round. On an ask with `--fix-round N` the round is N, or the count from the run
folders and the spend ledger when that is higher, and the triggers refuse as the table says. On an ask with
`--task` and no `--fix-round`, the triggers print and are recorded in `triggers`, and they refuse nothing; a
`--recheck` ask fires neither. The door's troubled count reads the same count (decision.py's `rounds`).
`stepBackRound` is in the decision config (`runtime/decision-config.json`, 3); a project sets its own in
`.team/decision-config.json`, as it sets `whyBelow`. A value that is not a whole number of 1 or more is not
read: one note names it and 3 is used.

The ask event records `triggers`: the names that fired, in that order (`altitude-cluster` after
`altitude` at a cluster), or an empty list. An older ask event without the field reads as before. A
refused ask writes no ask event; its gate-refused event is written as before.

**The outcome line.** At fix round 2 or later, an ask that is recorded also prints one line on stderr,
`decision: outcome: ...`. It names the decision the round follows (the task's latest ask at a lower
round, or else its latest ask) and the command that records how it turned out. No line when that
decision has an outcome. It is not a trigger: it refuses nothing and records nothing.

**A declared change.** `--change` says the question proposes a code change on `--task` (a fix or a
design change). `--fix-round` implies it. The asker declares it; the tool does not detect it from
words, because a word trigger fires on the wrong questions and is met by rewording (0.6.2). The word
"fix" prints the note it printed before; the word "change" in a question with `--task` and no
`--change` prints one note naming `--change`. With `--change`, three flags are required, and the ask
event records them with `change`:

- `--layer in|out`: the change's layer against the work order's owning layer.
- `--owners N`: how many places own the rule the change touches; 1 or more.
- `--area <name>`: the module or data shape whose rule the change touches.

One more flag goes with `--change`: `--architect-option <text>`, the `--option` that is the architect
check. It must equal one `--option` exactly; the ask event records it as `architectOption`.

**The altitude trigger.** With `--layer out`, or `--owners` 2 or more, the line is
`decision: altitude trigger: layer out`, `... N places own the rule`, or
`... both (layer out, N places own the rule)`. The ask is refused (gate `decision:altitude`) unless one
of these holds:

1. `--architect-option` is given. The asker declares which option is the architect check; the tool
   does not judge an option from its words.
2. An architect run is recorded for the task in the spend ledger (`spend.sh record --kind architect
   --task <id>`, with `--look-report` and its flags when it is a look: the ops event table)
   at or after the work order opened. The work order opened at its first `sealed` event
   in the ops ledger, or, when it has none (fast mode writes no seal: BK41), at its first `door` event, which
   ops-event.sh and `bakehouse door` will not back-date (a line added to the ledger file by hand can carry any
   time). Opened at the door, a run counts only after an earlier altitude ask on the task, so the route's own
   opening architect check does not pass the first one. A work order with neither has no recorded run that counts. One run lets one
   altitude ask through: the run counts only when it is recorded after the task's latest earlier ask
   whose `triggers` holds `altitude`. A second defect on the task needs a new run, or the option.

A recorded run is the second way through, not a free-text flag, because a free-text field can be
filled without the check being done.

**A cluster.** When the altitude trigger fires, the tool counts the earlier ask events, over every
task and every writer's file, with the same area and the same kind: layer out, or two or more owners.
Two areas are the same when they match with case ignored and runs of spaces collapsed to one, and
nothing else: "rowshape" is not "row shape", and punctuation makes another area. An ask that fired
both kinds counts for each. The count is of asks, not tasks: the same task asked twice counts twice.
The asks are ordered by their time, not by the text of their `ts`. At the third or later of one kind
on one area, the line is `decision: altitude trigger: cluster: <kind> on <area>, <n> times (<task
ids>)`, `triggers` holds `altitude-cluster`, and the ask is refused (gate `decision:altitude-cluster`)
unless `--architect-option` is given: the option that is one architect check of the area. A recorded
architect run does not let a cluster through: a run for one task is not a check of the area. The PM leads with
that one area check and holds the items it covers (the PM skill, "Name the trigger that fired").

One ask can print two altitude lines: a cluster line for one kind and the single line for the other.

**No decision around the check.** When the altitude trigger fires on an `--autonomous` ask, the ask is
refused unless `--recommendation` is the `--architect-option`. An assumed answer (`answer --assumed`,
unattended mode) on an ask whose `triggers` hold `altitude` is refused unless the ask's recorded
recommendation is its `architectOption`.

**A cluster clears.** When an ask that recorded `altitude-cluster` is answered with a choice equal to
its recorded `architectOption`, the count on that area starts again after that ask: only the
same-kind asks after it count. An answer choosing another option clears nothing.

**Names reused.** When the area has no earlier ask, the altitude line adds `area '<name>' is new
(areas already recorded, most recent first: ...)`, at most 10, so the asker can reuse one.

**Limits.**

- `--layer`, `--owners` and `--area` are the asker's judgement. The tool checks they are given and
  acts on them; it cannot check they are true.
- The asker declares which option is the architect check; the tool cannot check that its text names one.
- The area is free text, so two names for one area split the count. The list of recorded areas
  reduces this; it does not remove it.
- Across machines, the count sees another writer's asks once they are synced.
- Only recorded asks count toward a cluster. A refused ask is not recorded.
- `DECISION_BACKFILL=1` skips every check of `decision.sh ask`, these too: a backfilled ask prints no
  trigger line and records `triggers: []`, and it still counts toward a cluster by its recorded
  layer, owners and area.
- Every trigger line prints before the first refusal for `--upstream`, `--rechecked`,
  `--stepped-back` or the altitude trigger, so one try shows every trigger that applies. A refusal
  before those (no `--task`, a round below 1, the grounding checks) comes before any trigger line.

### Gate refusals

Each refusal by a team gate writes one `gate-refused` event to the ops ledger, so runs and
refusals can be counted per tool and per check. The event is ops-event.sh's, with one more field,
`gate`, written last and only on this kind:

```
{"ts": ..., "role": "engine", "kind": "gate-refused", "task": <work order id or null>,
 "purpose": "<tool> refused", "model": null, "effort": null, "count": <items refused or null>,
 "tokens": null, "durationS": null, "outcome": "refused", "note": <the refusal as printed>,
 "commit": <HEAD of the repository the tool ran in, or null>, "gate": "<tool>:<check>"}
```

- **One writer.** `runtime/gate_event.py` calls `ops-event.sh <kind> ... <note> <gate>`. It cuts the note to
  300 characters, except for `predict-gate:close`, whose note lists every refusal with its id. `ops-event.sh`
  refuses a gate on any other kind, and a gate not of the form `<tool>:<check>` in lower case. An event
  without a gate keeps its old shape.
- **Where it goes.** The project of the record's repository, when the tool knows the record's path;
  else the project of the working directory's repository (`runtime/locator.py`, through `OPS_REPO`).
  A repository with no team, or whose binding does not say `"owned": true`, keeps no ledger, and the
  event is not written.
- **Best effort.** The tool has refused already. A failed write changes neither its exit code nor its
  message. A command (decision.sh, spend.sh, predict-gate.sh, records-check) adds one stderr line before or
  after it, `<tool>: gate event <gate> not written: <reason>` (BK24), so a lost event is seen; a project that
  keeps no ledger gets no such line (gate_event.py tells it apart by the type of the reason, NoLedger, not by
  its text). The hooks log a failed write to `logs/agent-roles.log` in the machine folder.
- **Overrides keep their events.** The owner's override of `predict-gate.sh check` or `close` writes
  its existing event, purpose and outcome `done` unchanged, now with the gate. records-check still
  matches an overridden close by that purpose. An override that cannot be recorded is refused, as
  before. Its own event is not written, but the refusal's event is, routed like any refusal.
- **What is not a gate refusal**, so writes no event: argparse's own usage errors (a missing or unknown
  flag, a value outside its choices); a refusal before any project is found; the failure of the ledger
  write itself; a hook's second stop, which lets the agent go; the installers and wrappers. A
  records-check flag is a row in a register, not a refusal. Only its bad input (exit 2) is a refusal.
- **Spend kinds.** `spend.sh record --kind` takes one closed list: the roles of
  `runtime/agent-roles.json` plus its `spend_kinds` (`agent`, `answering-agent`, `no-role`: an agent that
  ran in no role, such as an Explore search, an ad-hoc general-purpose agent or a fork). A first record must
  name one; a correction keeps the kind of the row it corrects, and, with no `--task`, its task (0.17.1), so a
  count by work order still finds the corrected total. `agent` names no role, so its entry says
  `"newRecords": false`: a new first record may not take it, while old rows, backfilled rows and
  corrections that keep it still carry it. A role key in the project's binding `roles` is a kind for that
  project's records too, new first records included (BK57); a key with a job part, such as `review:reader`, gives
  the part after its last colon, `reader`. A binding that cannot be read adds no kinds, and a binding role named
  `agent` does not lift the refusal of `agent`.

| gate | tool | refuses when |
|---|---|---|
| `decision:category` | decision.sh | `--category` is empty |
| `decision:question` | decision.sh | `--question` is empty |
| `decision:blind-autonomous` | decision.sh | `--blind` with `--autonomous` |
| `decision:options` | decision.sh | fewer than two `--option` |
| `decision:recommendation` | decision.sh | no `--recommendation`, or it is not one of the options |
| `decision:approves` | decision.sh | `--approves` is not one of the options; it is given more than once; or it says raise and `--waves` is given (BK93) |
| `decision:confidence` | decision.sh | `--confidence` missing or outside 0 to 1 |
| `decision:evidence-kind` | decision.sh | `--evidence-kind` missing or unknown |
| `decision:evidence` | decision.sh | `--evidence` missing |
| `decision:id-exists` | decision.sh | the id is already in the ledger |
| `decision:stamp-not-a-time` | decision.sh | `DECISION_TS` is not a full date and time with a zone (`2026-12-04T09:00:00+00:00`); `unattended stop` is taken whatever `DECISION_TS` holds. `DECISION_NOW`, the test clock, is held to the same form under the same gate, for every command that reads the time, `unattended stop` included (BK17) |
| `decision:read-required` | decision.sh | no `--read` for a category that needs one |
| `decision:read-file` | decision.sh | a `--read` path is not a file |
| `decision:read-report` | decision.sh | a `--read` file is an agent's record, not the source |
| `decision:read-what` | decision.sh | no `--read-what`, or one with no word in it |
| `decision:inference` | decision.sh | the question uses an inference word without `guess:` |
| `decision:recheck` | decision.sh | `--recheck` misused, or no fix round to review |
| `decision:upstream` | decision.sh | a fix round with no `--upstream` |
| `decision:fix-round` | decision.sh | `--fix-round` with no `--task`. A question that says "fix round" with no `--fix-round` is not refused (0.17.2): it is recorded inside the work order's current round, with one note that `--fix-round N` is given only on the ask that opens round N |
| `decision:fix-round-number` | decision.sh | a round below 1, or a round number already used (the message adds that a question inside a round needs no `--fix-round`) |
| `decision:rechecked` | decision.sh | fix round 2 or later with no `--rechecked` |
| `decision:stepped-back` | decision.sh | fix round 3 or later (or a third round asked), or a fix round where the fix-of-fix, outside-ground or pm-cause trigger fired, with no `--stepped-back` |
| `decision:opener` | decision.sh | `--opener` without `--fix-round`, or `--opener` not one of the six (`review`, `owner-blind-review`, `andon`, `recheck-of-round`, `suite-at-merge`, `pm-before-review`) |
| `decision:findings` | decision.sh | `--findings` without `--fix-round`, or `--findings` names no file, or a file outside the root that holds the run folders (the records worktree in records mode, the repository in tree or local mode) |
| `decision:andon-kind` | decision.sh | `--andon` not one of the six (`unpredicted-move`, `mustnotmove-moved`, `gate-cannot-pass`, `wrong-layer`, `brief-contradicts`, `need-not-shown`) |
| `decision:andon` | decision.sh | `--andon` without `--task` and `--andon-path`, `--andon-path` without `--andon`, an empty `--andon-path`, or an `--andon-path` outside the repository |
| `decision:backfill-rounds` | decision.sh | `backfill-rounds` in a project with no ops ledger, with nothing to backfill (every fix-round ask has its event), or when an event is not written |
| `decision:change` | decision.sh | `--change` (or `--fix-round`) without `--task`, `--layer`, `--owners` or `--area`; `--owners` below 1; `--architect-option` that is not one of the options; or `--layer`, `--owners`, `--area` or `--architect-option` without `--change` ("Decision triggers") |
| `decision:altitude` | decision.sh | the altitude trigger fired, with no `--architect-option` and no architect run recorded for the task since its work order opened and its last altitude ask; or an `--autonomous` ask whose recommendation is not the architect option; or `answer --assumed` on an altitude ask whose recommendation is not its architect option |
| `decision:altitude-cluster` | decision.sh | a cluster of altitude triggers on one area, with no `--architect-option` |
| `decision:unknown-id` | decision.sh | `answer` or `outcome` names no decision in the ledger |
| `decision:autonomous-answer` | decision.sh | `answer` on a decision taken autonomously |
| `decision:choice` | decision.sh | `--choice` is empty |
| `decision:agreed` | decision.sh | the choice differs from the recommendation and `--agreed` is not given |
| `decision:not-an-option` | decision.sh | `answer` on an ask that names its approving option (`--approves`), with a choice that is not one of its options |
| `decision:by` | decision.sh | `--by` is empty |
| `decision:unattended-disabled` | decision.sh | `unattended start` while the project has not turned unattended mode on |
| `decision:unattended-on` | decision.sh | `unattended start` while unattended mode is already on |
| `decision:unattended-config` | decision.sh | the project's `"unattended"` block in `.team/decision-config.json` has a shape the tools cannot use ("Unattended mode") |
| `decision:unattended-why` | decision.sh | `unattended start` with an empty `--why` |
| `decision:assumed-off` | decision.sh | `answer --assumed` while unattended mode is not on |
| `decision:assumed-estimate` | decision.sh | `--assumed` without `--est-tokens`, or `--est-tokens` and `--choice` without `--assumed` (`--est-tokens` alone, with no `--choice`, is a usage error, exit 2, with no gate event) |
| `decision:assumed-agreed` | decision.sh | `answer --assumed` with `--agreed`: only the owner agrees or not |
| `decision:assumed-answered` | decision.sh | `answer --assumed` on a decision that already has an answer from the owner |
| `decision:assumed-recommendation` | decision.sh | `answer --assumed` on an ask with no recommendation or no confidence |
| `decision:assumed-choice` | decision.sh | `answer --assumed` with a `--choice` that is not the recommendation |
| `decision:assumed-approves` | decision.sh | `answer --assumed` on an ask that names `--approves` (an approval is always the owner's) |
| `decision:assumed-blind` | decision.sh | `answer --assumed` on an ask asked `--blind` |
| `decision:assumed-never` | decision.sh | `answer --assumed` on an ask whose category is on the project's never-list |
| `decision:categories-config` | decision.sh | `ask`, or `answer --assumed`, while `categories` in the project's `.team/decision-config.json` is not a non-empty list of text |
| `decision:assumed-category` | decision.sh | `answer --assumed` on an ask whose category is not in the project's categories (`categories` in `.team/decision-config.json`, which replaces the default list; case and spaces ignored) |
| `decision:assumed-cost` | decision.sh | `answer --assumed` with an estimate above the top cost band |
| `decision:assumed-confidence` | decision.sh | `answer --assumed` with a confidence not above the line of the estimate's band |
| `decision:confidence-why` | decision.sh | `ask` with a confidence below the project's line (`whyBelow`) and no `--confidence-why` |
| `decision:proper-fix` | decision.sh | `--proper-fix` that is not `yes` or `no: <the proper fix>`, or `ask` with a confidence below the project's line (`whyBelow`) and no `--proper-fix` |
| `decision:why-below-config` | decision.sh | `ask` while `whyBelow` in the project's `.team/decision-config.json` is not a number from 0 to 1 |
| `spend:wave-args` | spend.sh | `wave open` with no name or no `--ceiling` |
| `spend:wave-exists` | spend.sh | the wave name is already used |
| `spend:wave-ambiguous` | spend.sh | no wave named, and not exactly one open |
| `spend:wave-unknown` | spend.sh | the named wave does not exist |
| `spend:wave-closed` | spend.sh | the wave is already closed (`wave close`, `headroom`) |
| `spend:wave-raise` | spend.sh | `wave raise` with no open wave of that name, no `--ceiling` above the wave's, or no `--decision` the owner answered approving |
| `spend:over-ceiling` | spend.sh | `wave close` on a wave over its ceiling with no `--decision`, or one that is not the owner's approving answer (0.18.40) |
| `spend:backfill-note` | spend.sh | a backfilled row (SPEND_TS) with no `--note` |
| `spend:stamp-not-a-time` | spend.sh | `SPEND_TS` is not a full date and time with a zone (`2026-12-04T09:00:00+00:00`), in a command that writes a row (`record`, `wave open`, `raise`, `close`); no row is written (BK23). The same check as decision.sh's (decision.py `stamp_ok`) |
| `spend:already-recorded` | spend.sh | the agent already has a row and `--correct` is not given |
| `spend:correct-no-row` | spend.sh | `--correct` for an agent with no row |
| `spend:architect-task` | spend.sh | an architect run with no `--task` |
| `spend:stepped-back` | spend.sh | a second architect run on one task with no `--stepped-back` |
| `spend:look-kind` | spend.sh | `--look-report` on a kind other than architect, with `--correct`, or back-dated with `SPEND_TS` (BK69) |
| `spend:look-flags` | spend.sh | `--look-report` without `--look-area`, `--look-signs`, `--look-verdict` or `--look-findings`, or a `--look-*` flag without `--look-report` (BK69) |
| `spend:look-report` | spend.sh | the `--look-report` file does not exist or is empty, or the report cannot be saved (BK69); the report holds a findings table and `--look-findings` differs from its row count (BK72) |
| `spend:look-area` | spend.sh | the `--look-area` is not a slug (BK69) |
| `spend:look-signs` | spend.sh | a `--look-signs` sign not in the list, or none (BK69) |
| `spend:look-verdict` | spend.sh | the `--look-verdict` is not restructure, redesign, refactor, method, accept or partial (BK69; BK72: six verdicts) |
| `spend:look-level` | spend.sh | the `--look-level` is not R1, R2, R3 or R4 (BK72) |
| `spend:look-path` | spend.sh | a `--look-reach` or `--look-read` path outside the repository (BK69) |
| `spend:first-record` | spend.sh | a first record without `--why`, `--predicted`, `--predicted-tokens`, `--result` or `--outcome` |
| `spend:kind-required` | spend.sh | a first record without `--kind` |
| `spend:headroom` | spend.sh headroom | the wave's spend plus the estimate is over its ceiling; it prints what is left |
| `spend:kind-not-a-role` | spend.sh | a new first record, or a correction that changes the kind, gives a kind that names no role (`agent`) |
| `predict-gate:check` | predict-gate.sh check | a move nobody predicted, a wrong move, or a mustNotMove key that moved (also the owner's override, which keeps its own purpose) |
| `predict-gate:hook` | predict-gate.sh hook (pre-commit) | a staged measurement the gate refuses: one event per stopped commit (an override writes its own, per folder) |
| `predict-gate:close` | predict-gate.sh close | the work order does not close (also the owner's override, purpose "work order close overridden") |
| `predict-gate:input` | predict-gate.sh check, close | bad input, exit 2: a prediction that does not parse, a missing file, a work order id of the wrong form |
| `predict-gate:seal-mode-off` | predict-gate.sh seal, seal-code | the running mode in force turns predictions off (runtime/run_mode.py), so there is nothing to seal; exit 1, nothing is sealed, and seal-code runs no `git commit` (BK40). The refusal names the mode, its decision and the ways out of a work order already sealed |
| `predict-gate:seal-off-branch` | predict-gate.sh seal, seal-code | the work order's tracker item names a branch (`branch:`) and the code checkout is not on it (seal also takes a checkout at its tip; seal-code does not, as `git commit` moves the branch checked out); exit 1, nothing is sealed, and seal-code runs no `git commit` (BK18). An item with no `branch:` line is sealed as before |
| `predict-gate:anchor` | predict-gate.sh seal, revise, retire | the line is written to the ledger, and its commit (the anchor) failed: git's index lock still held after 5 tries, or no git repository. Exit 1; close refuses the work order until a new seal anchors: seal again once the cause is gone. The ledger file's index entry is put back as it was before the anchor (unstaged, or a merge's or a hand-staged entry), so no commit of other files carries the line; the next anchor of that file does |
| `records-check:binding-records` | records-check.py | the binding's `records` object removes or replaces a contract artefact |
| `records-check:input` | records-check.py | any other bad input, exit 2 |
| `dispatch:role-unresolved` | agent-roles.py (PreToolUse) | a `role:` dispatch that no level resolves; also a dispatch of an agent's name from before R0.1 in bakehouse's own namespaces (`role:refactor-engineer`, `bakehouse:refactor-engineer`, and the same for the reviewer), and its reason gives the new name |
| `dispatch:role-table` | agent-roles.py (PreToolUse) | a `role:` dispatch while a role table it reads cannot be used: the personal `agent-roles.json` cannot be read, does not parse, is not a JSON object or has a `roles` that is not an object, or the binding's `roles` is not an object. The reason names the file and the error |
| `dispatch:binding-unreadable` | agent-roles.py (PreToolUse) | a dispatch whose decision needs a binding that cannot be read: binding.json does not parse, is not an object, cannot be read or is a dangling symlink, or its `reviews` field is not a safe path or its `runs` field is bad, when the dispatch's `Record folder:` line or its prompt needs that field (a `{reviews}` in a role's `prompt_append`, or the change engineer's prediction marker; the reason names that field and the binding file); the project needs setup (the locator's message; a team dispatch only, as in "Roles"); the project locator cannot be run or does not answer in time, for the binding or for the records worktree a `Record folder:` line is in (since 0.18.9; before, a records lookup cut by the deadline was refused as a bad `Record folder:` line). The reason names the cause and what to fix. Its event is kept in `logs/agent-roles.log` in the machine folder (`GATE-EVENT ... kept in this log`) with its cause, because the working folder's ledger is found through the input that failed |
| `dispatch:record-folder` | agent-roles.py (PreToolUse) | a `Record folder:` line that cannot be decided, or a role with `run_record` dispatched with no such line where the binding demands its record (owned, or naming a reviews folder) or, for a role from the owner's personal table, wherever the working directory has a binding (BK64) |
| `dispatch:findings-name` | agent-roles.py (PreToolUse) | a reviewer's brief names a file starting `findings` that no review round declares (record-contracts.json, rounds), such as `findings.fix1.md`; the reason names the declared pair |
| `dispatch:record-name` | agent-roles.py (PreToolUse) | a change engineer's brief names a `Record folder:` that does not match the binding's reviewName for its `Work order <id>:` (with `{n}` as 1), the only name close finds a record by (predict-gate.py record_name); the reason names the folder close looks for (0.18.11) |
| `dispatch:door` | agent-roles.py (PreToolUse) | a change engineer's dispatch (`role:change:engineer`, or the change engineer by its plain name) with a `Work order <id>:` line while the project's ops ledger holds no `door` event for that id (commands/change.md step 4.3: `bakehouse door --task <id>` records it), in a project whose ledger holds a door event for any work order (one that has never run the door is not gated). The ledger files are read once, with no git (finding the records worktree may use git). A ledger file that cannot be read, or no records found, lets the dispatch pass with one message. A line that is not JSON is skipped: with no door event for the id among the other lines the dispatch is refused, the reason naming that line's file; with one it passes. An architect, a reviewer, a dispatch with no `Work order` line and a later engineer on a work order that has a door event (a fix round) are not gated |
| `dispatch:stop-line` | agent-roles.py (PreToolUse) | a dispatch the brief check reads (a `role:` dispatch, or an agent a role table lists, from a repo with a binding, whose prompt names a brief file, a `Work order <id>:` line or a `Record folder:` line) whose prompt has no `Stop line:` the stop-line hook reads, or one it cannot read as tokens; the reason names the form `Stop line: 90,000` and says a line only in a brief file is not read (BK52) |
| `dispatch:always-run-tests` | agent-roles.py (PreToolUse) | a change engineer's dispatch (`role:change:engineer`, or the change engineer by its plain name with a `Work order <id>:` line) from a repo whose binding lists `alwaysRunTests`, while the running mode in force has engineer_tests touched (predictions on or off), whose prompt and brief file (`Brief: <path>`, read as the brief check reads it) have no always-run line (a line starting `Always run`) naming every listed file as a whole path; the reason names the mode, the missing files, the one form it reads (one line starting `Always run`, each path as the binding writes it), and a brief file that cannot be read. No list, a mode not in force, or one whose engineer_tests is not touched: no refusal (BK66) |
| `stop:prediction` | agent-roles.py (SubagentStop) | a change job stops with no machine prediction |
| `stop:seal` | agent-roles.py (SubagentStop) | a change job stops with a moves file whose bytes no seal in its project's ops ledger names (sent back once) |
| `stop:run-record` | agent-roles.py (SubagentStop) | a role with `run_record` stops without writing its record |
| `stop:record-artefacts` | agent-roles.py (SubagentStop) | a record folder lacks its job's artefacts |
| `door:ground-form` | bakehouse door | `bakehouse door --task <id>` with no `--as-of`, with or without given paths, for a work order with no door event on record, whose `ground:` line has words outside quotes (BK74): write it as `ground: "<path>" "<path>"`; no route is recorded. A work order that has a door event gets a note instead, and its quoted paths are read; when its line has no quoted path at all (a line of bare paths), the door stops and names the form, with no gate event |

**Limits.**
- `ops-gap.sh` reads the newest `ts` in the ledger, and an automated refusal event moves it. So a lapse
  in hand-written events can be hidden by refusals.
- The runtime tools outside these five (mutate.sh, driver-signal.sh and the rest) write no event.
- A misspelt `--kind` is argparse's own error (exit 2), so it writes no event; only a missing kind or
  `agent` is counted.
- spend.sh reads `runtime/agent-roles.json` when it starts, so that file not parsing stops every
  spend.sh command, not only `record`.
- A command's event write waits up to 30 seconds (`gate_event.COMMAND_WAIT_S`; BK24: on a loaded machine the
  old 3-second cut lost events, and a ledger lock that never frees must not hang a command or a git commit); a
  write cut there prints its line. The
  agent-roles hook's write waits at most 3 seconds (`gate_event.WAIT_S`), and at most what is left of its
  30-second run. A write cut there is lost and logged, and the hook's output is unchanged.
- The runtime's guard test (test_gate_events.py, `refusal_forms`) sees a refusal only when it is spelt
  `sys.exit(...)`, `raise SystemExit`, a literal `return 1` or `return 2`, a hook block or deny, or a
  `fail()` without a gate, and it judges "next to an event write" by position: it does not catch
  `os._exit`, a bare `exit()`, an aliased `sys`, a return placed after a covered branch, or an exit code
  passed through a variable.

## Compact support: a reminder, and instructions for the summary

Two hooks of the plugin help with long sessions, in every project, with a team or without one
(`runtime/compact_support.py`).

- **The reminder.** At a prompt, when the context of the session's last turn is at or past the limit, one line goes into
  the session: the size, the limit, and what to do (write down what is not yet in a file at the next natural break, then
  ask you to type `/compact`). After a compaction it waits for the next turn.
- **The summary.** Before every compaction, typed or automatic, Claude Code is given a fixed text of instructions for the
  summary: what to keep, what to list apart, and what to drop.

**The limit** is your setting, as you wrote it. With no setting it is 250,000 tokens or 60 percent of the window in force,
the smaller of the two. Claude Code compacts about 33,000 tokens before the window is full; with auto-compaction off, it
takes no further prompt from about that point, and no size you have set counts. A setting above that point
cannot work: the reminder then comes at 60 percent of the window, names your number and gives the reason.

**The window in force** is the auto-compaction size you have set, at most the model's own window. The first of these that
gives a size counts:

1. `CLAUDE_CODE_AUTO_COMPACT_WINDOW`: a whole number, alone or with `k` or `M`; one under 100,000 counts as 100,000;
2. `.claude/settings.local.json` at the top of the repository (from a linked worktree, that of the main checkout), then the
   one in the folder where the session started;
3. `.claude/settings.json` in the folder where the session started;
4. your user settings file.

In one file, the size saved for the model comes before `autoCompactWindow`. A project file that is missing, does not read,
or gives a size under 100,000 is passed over, as Claude Code does. With no size set, or with `auto` saved for the model,
the window is the model's own: 200,000 or 1,000,000. `claude-opus-4-6` and `claude-sonnet-4-6` have 1,000,000 when the
model you set (`ANTHROPIC_MODEL`, else `model` in the same files) is that one with `[1m]`, and 200,000 otherwise.
`CLAUDE_CODE_DISABLE_1M_CONTEXT` makes the model's own window 200,000. So the limit with no setting of any kind is
120,000 or 250,000. From Claude Code 2.1.334, the window of a current 1M model with no size saved is 400,000, so there
the limit with no setting is 240,000, and a setting above 367,000 cannot work. The session record gives the version.

**The setting** is one line in the file `compact-at` in the machine folder (`~/.local/state/bakehouse/` by default): a
whole number of tokens with no separators, such as `200000`, or `paused until <time>`. A line that reads as neither
counts as no setting, and the reminder says so.

**It stays silent** where another tool already does the job, judged for each of the two at each run. The user settings
file (`$CLAUDE_CONFIG_DIR/settings.json`, else `~/.claude/settings.json`) wires that tool: a `UserPromptSubmit` command
that runs a file ending in `/runtime/context-meter.sh` silences the reminder, and a `PreCompact` command that runs a file
ending in `/runtime/pre-compact.sh` silences the summary's instructions. A command whose file is not on the disk does not
count. Neither file is opened.

**To switch the reminder off for a time**, write `paused until 2027-01-15` (a date, or a time as
`2027-01-15T09:00Z`, in UTC) in `compact-at`. It comes back by itself. The summary's instructions stay on.

Named limits: a session started with `--autocompact`, or under managed settings that set a size,
may compact before the reminder; with a window of 100,000 a session that opens with many tools may be past
60,000 from its first turn; the reminder comes with your next prompt, not in the middle of a long turn; a counterpart
wired in a project's settings file is not seen; with the other tool's reminder switched off but still wired in, this one
stays silent too; the session record names `claude-opus-4-6` and `claude-sonnet-4-6` without `[1m]`, so a window
chosen by `--model` alone is not seen: with `[1m]` in the flag alone the reminder is early, and with `[1m]` saved and
left out of the flag, or saved by another session while this one runs on, it is late; `opus[1m]` on a provider where that
is Opus 4.6 is early. A settings file with a byte order mark is passed over, one with a wrong value in another field is
read, and a size under 100,000 in your user settings counts, where Claude Code does the opposite in all three.
A model newer than the Claude Code that runs it is taken as one it knows, so a setting above 367,000 is replaced there by
the reminder at 240,000 until Claude Code is updated. Also: `CLAUDE_AUTOCOMPACT_PCT_OVERRIDE` is not read; a size saved under an alias or a
provider's name for the model is not seen; a counterpart reached through `cd`, `bash -c`, a variable other than `HOME`
or a path with a `#` is not seen; the matcher of a `PreCompact` entry is not read.

## Reading team state

`bakehouse status --json [--since <ISO time>] [--repo <folder>]` is the one way anything outside the
tool reads team state. It reads the ops ledger and the decision ledger of the project the locator
finds for the folder (default: the current one). It writes nothing. Without `--json` it prints the same
content as short plain lines.

The JSON object:

| Field | Holds |
|---|---|
| `format` | `1`. A later release adds fields; it does not change these. |
| `team` | `true` |
| `project`, `records` | the repository root, and its records folder |
| `workOrders` | each open work order: one with a `sealed` event in the ops ledger and no `work-order-closed` event after it (a work order with no seal is not open): `workOrder`, `events` (how many), `latestRound` (the `round` of its latest event that has one, else `null`), `latestKind` and `latestAt` (the kind and `ts` of its latest event) |
| `waitingDecisions` | each decision asked, not decided autonomously, and not answered: `id`, `category`, `question`, `askedAt` |
| `unattended` | whether unattended mode is on ("Unattended mode"): `on`, and `since`, `why` and `wave` from its start event (`null` when off) |
| `assumedToConfirm` | each decision whose latest answer is an assumed one, for the owner to confirm or reverse: `id`, `question`, `confidence`, `estTokens`, and `confidenceWhy` and `properFix` when the ask has them |
| `closedSince` | each `work-order-closed` event at or after `--since` (all of them without it): `workOrder`, `closedAt`, `commit` (the commit the close event names), `overridden` (`true` when the close was the owner's override) |
| `sync` | ([Records sync](#records-sync)): `upstream` (`"<remote>/<branch>"`, or `null` when there is none to sync with), `waiting` (the local records commits not on the upstream, from local refs, so only as current as the last sync), `lastFailure` (`at` and `line` of the last sync failure; `null` after a sync that ends level) |

`predict-gate.sh close` writes a `work-order-closed` event only when the close passes, or when it
fails and the owner's override is recorded first.

Exit codes match the locator's. 0: the state was printed. 3: no team here; `--json` prints
`{"format": 1, "team": false}`. 4: setup is needed; the locator's message is on stderr. 1: a ledger is
broken (the ops ledger as `verify-chain` judges it, or a decision ledger line that is not a JSON
object), or holds a line whose shape status cannot use; stderr names it. 1 also: the project's
`"unattended"` settings have a shape the tools cannot use; stderr names `.team/decision-config.json`,
not a ledger. 2: bad usage, or a `--repo`
that is not a folder inside a git repository.

## Who has been there lately

`bakehouse ground <path>...` shows which work orders changed a file or folder, from git: commits in the code
roots, each owned by the first tracker id in its subject, over the whole history. `/bakehouse:change` shows it
to the owner with the work order. It judges nothing: its 14 days (`--days`) are how far back it shows, by the
day a commit was written, which a rebase keeps. A path outside the code roots has no work orders counted, and it
says so. It also shows the serious review findings (ANDON, P0, P1) whose `Site:` is in a path, inside the code roots
or not, from every findings file in the run folders, over all time (in tree mode, those in the working tree and those at the tips of the branches it reads commits from, each findings file once: the working tree's copy first, else the newest tip's, so a fix round only a branch holds is read too), and how many in the window have no `Site:` line
it can read. They are findings made, not faults open now: a fixed one still counts. A finding is read only under a
heading that starts with its id and holds its severity; in records mode, only from the records worktree. Named limits: a renamed file's history starts at the rename; a lane's commits and run folders
show once its branch is in this clone, or on a remote this clone has fetched; merge commits are not counted; a shallow clone's oldest commit seems to
change every file; a revert counts for the work order it names.

## The door

**The running mode** (BK39, `bakehouse mode`, runtime/run_mode.py) is per project, not per work order: the owner sets
it with a decision (`bakehouse mode set <fast|normal|full> --decision <id>`, refused unless the decision was asked
with `--approves`, its approving option names the mode and no other, and the owner's latest answer chose it, not reversed;
checked again on every read), and it lives in the records worktree's `modes/`. A gate is lowered only through it, by the owner, recorded;
lowering one by editing gate code stays forbidden. Under a mode with predictions off, close passes a record with no
prediction and records the skip in its work-order-closed event, close --merged compares the files that event hashed,
agent-roles gives the engineer no prediction rule, and records-check does not flag that record. No mode lowers the
floor: the door, the decision ledger, spend waves, stop lines, a reviewer before merge, the whole suite at merge, no push; a profile that makes one a dial is refused. The stock profile is runtime/run-modes.json; a
project's own, merged over it, is .team/run-modes.json; it may lower fast, never normal or full below the stock. Each door event's note ends with the mode and its decision.
The door's route (below) and the running mode are separate: a fast route is one work order's care level.

**How the care dials are named.** The door's route and the running mode are both care dials. Every care dial
has the steps `fast` and `normal`. Its top step is named for the extra care that dial adds. The door's top step
is `look-around`, because an architect looks at the area first. The running mode's top step is `full`, because
every check is on: each of its dials is at its highest level. runtime/run-modes.json names the three modes
`fast`, `normal` and `full`.

At step 4.3 of the change job the PM runs `bakehouse door --task <id>`, which reads the paths from the work order's own `ground:` line
(and stops, naming the line, when there is none, so the line is written first). The line is read by one rule (BK74):
each path stands in double quotes (or backticks) with a space between, `ground: "<path>" "<path>"`; a comma after a
closing quote is dropped; a word outside quotes is not read as a path. For a line with such words the door prints one
note on stderr (the count, the first five words, the form), `decision.sh` prints the same note where it reads the
ground, and a line that names no quoted path gives no ground: the door stops on it and names the form, for a work
order already in flight too (a line of bare paths, which read as paths before BK74, is put right by putting each path
in quotes). A new work order, one with no door event on record,
is refused instead under the gate id `door:ground-form` (exit 2, no route recorded), until its line has the form;
that holds also when the paths are given beside `--task`. It gives one of
three routes, and the route is the work order's care level: how much care it gets.

`bakehouse scents --task <id>` (BK70) prints the scents the records give for a work order and its ground (other work
orders' scents on the same paths, each naming its task) and the reach a look should start at (R1 to R4, with its
rule); it writes nothing and runs the door only as a replay (`--as-of`). It holds each importer where/toward pair
once in a block, with `from`, the work orders it comes from (BK74). `bakehouse scents --brief [N] --task <id>` (or
with paths) prints one block of at most 40 lines for an architect look's brief: the `Reach:` line, the `Scents:`
lines and the `Earlier looks:` lines, with a `left out:` line when scent lines were cut and a `ground:` note line
when the ground line has words outside quotes.

A work order "here" changed the paths in the window. A **troubled** work order is one here that, in the
window, reached a fix round of 2 or more (its round count, "Decision triggers": asks, run folder names, and
engineer runs after a review, from spend rows recorded in the window) or has a run folder with a serious
review finding (ANDON, P0 or P1).
Only troubled work orders count.

- **look-around**: the area has been troubled lately (`lookVisits` or more troubled work orders, serious
  findings on the paths in the window from `lookFindingOrders` or more work orders, a fix round of
  `lookFixRound` in the window, or an altitude trigger there), so the PM gives a helicopter view and a
  Seesaw read and runs one architect check before the owner's go; one look per area: when a work order
  there already had an architect run in the window, the door says so (`look-covered`) and the PM reads
  that report first.
- **fast**: a small change in a quiet area: `fastMaxFiles` or fewer files, `fastMaxVisits` or fewer
  troubled work orders here, no serious finding on the paths in the window by any work order, here or
  not (`fast-findings`), every path in the code roots, and no hard-limit path (`fast-limit`, the
  binding's `careLimits`, [The binding](#the-binding)). A hard limit is never fast. When the prediction
  names a key that matches `careLimits.predictionKeys`, the route rises to normal there
  (`bakehouse door --task <id> --prediction <moves file>`, reason `raised-prediction`), and a serious
  finding on a fast work order raises it to normal from that point. The door compares its binding with
  main's (as committed in the main clone), names each setting that differs in a `door: warning:` line, and
  different hard limits are never fast (`fast-binding`).
- **normal**: everything else.

**An architect look resets the count.** An architect look is an architect run in the spend ledger
(`spend.sh record --kind architect --task <id>`), recorded in the window (its own row; a `--correct` row
fixes its figure and is not a new look, 0.18.42), by a work order here or by the
one at the door. With `--look-report` the same record also keeps the look's report as `looks/<look id>.md`
and writes a `look` event (BK69, the ops event table); the door still reads the spend row, not the event.
When there is one, the door counts trouble only from the latest look, at time T. Asks
count when they were recorded at or after T: fix rounds and the altitude rule read them. Run folders count
when they are dated on or after T's day: fix rounds from `findings-fixN.md`, troubled work orders and the
serious findings read them. Everything else is read as without a look: the work orders here, the files,
the hard limits, the binding check and `--prediction`. The look-around rules and the fast rules both read
the reset count. So a look-around after a look comes from trouble since that look, and `look-covered` says
`trouble counted from <T>` (JSON: `since`). With a look, the visits reasons say `since <T>` where they
say `in 14 days` without one. When the reset changed the route (without it the route would be higher:
look-around, or normal where it is now fast), the reasons gain `reset`: printed, never failing, naming
the look's work order and T. JSON's `countedFrom` is T, or null when there is no look.

What each level does:

| Step | fast | normal | look-around |
|---|---|---|---|
| Owner asks | 2: the work order (covers spend and prediction), the merge | 3: the work order (covers spend), the prediction, the merge | as normal, plus the architect's options |
| Phase 1 | the narrower phase 1 | the narrower phase 1 | full phase 1 |
| Prediction and its seal | kept | kept | kept |
| Review | one reviewer, scoped to the diff, a smaller ceiling | as today | as today |
| Mutants | on the changed lines only | as today | as today |
| Architect | none | none | one look per area, or read the covering look |
| Close checks | all kept | all kept | all kept |

Phase 1 is the project's own recipe: the engineer brief carries `Route: {route}`, and bakehouse defines
neither phase 1. No route drops the review, the prediction and its seal, or the close checks; only the running
mode (above) turns predictions off, by the owner's decision, and the review and the close checks stay. The six
thresholds are under `door` in `runtime/decision-config.json`
(`days`, `lookVisits`, `lookFindingOrders`, `lookFixRound`, `fastMaxFiles`, `fastMaxVisits`); a project
overrides any of them in `.team/decision-config.json`, and the door's text names the setting beside each
reason. The route is recorded as an ops `door` event, and the work order's latest door event is its route.
`bakehouse door --task <id>` records its own route each time it runs (with `--prediction` too); a replay
(`--as-of`), a run on paths alone and a repository whose binding is not `"owned": true` record nothing. A
work order keeps the route it started with: when the door gives a route lower than the work order's latest
door event (fast < normal < look-around), it records that latest route again, with the note
`kept <route>: the door now gives <lower>; a work order keeps the route it started with`, and prints the
same after its first line (JSON: `kept`). So a PM's raise and a look-around stay when step 4.3 is run
again, and the architect look that a look-around asked for does not lower that work order's route. A
higher route (a rise at the prediction, new trouble) is recorded as it is. A write that fails changes
neither the route nor the exit code: the door prints the `ops-event.sh` line that records it by hand. The PM records by hand only a
raise (`raised from <route>: <why>`). A change engineer's dispatch with a `Work order <id>:` line is refused
while the ops ledger holds no door event for that id (`dispatch:door`, [Gate refusals](#gate-refusals)), once the
project has run the door for any work order.

**The ground's importers (BK55).** Before it gives a route, the door scans the binding's code roots for Python
modules that import a ground `.py` file (a ground folder counts every `.py` file in it). The scan is stdlib `ast`:
`import X` gives X, `from X import a` gives X and X.a, each with every package above it (`import a.b` runs
`a/__init__.py`, so it imports `a` too), and a relative import is resolved against the file's own package. A module's name is its dotted path from the repository root, and from every folder between the root
and its code root (the owner's ruling, 18 Dec: `runtime/x.py` under the code root `runtime/` is both `runtime.x`
and `x`; the door errs towards naming too many, as a false refusal is cleared with a `not touched:` line and a
missed importer is silent); a package's `__init__.py` is the package. An extensionless file in a code root
whose first line is a Python shebang is scanned as an importer (it has no module name). A warning Python gives
while parsing a file is not printed. It reads the files git tracks and the new ones it does not ignore. Each importer outside the ground is
printed after the route's lines, `door: imports: <importer> imports <ground file>, and is not in the ground`, then
one line saying what is not checked: non-code consumers (schemas, fixtures) and modules loaded by file path (and
how many files did not parse). With `--task`, a file in the code roots that does not parse is named in that line
even when no importer is found, as it could be one; it is named, not refused, and the route is given as before (a
named limit). With `--json` these lines go to stderr. A ground with no importer outside it prints as before (with
`--task`, when no file fails to parse). With `--task`, an importer is accepted when the work order's item names it on a
`not touched: "<path>": <why>` line (one or more pairs on a line, and any number of lines, read from the copy the
`ground:` line is read from; a path with no why is not accepted; an entry that is `.`, absolute or out
by `..` is printed as not a path inside the repository and covers nothing; an empty entry is skipped), and its line ends
`: not touched (<why>)`. Any
other importer is a refusal: the door prints the lines, records no route and exits 2, so the engineer's dispatch
stays refused (`dispatch:door`) until each importer is in the ground or on the `not touched:` line. Without
`--task` (paths given) the door prints the importers and changes nothing else. Its limits: no `importlib` or
attribute use is seen, and a re-export through an `__init__.py` makes the package the importer.

## The reply frame and its boards

**The reply frame** (BK73) is the shape of a PM's reply to the owner. It is built into bakehouse: its one definition
is `runtime/reply-frame.json`, the same in every project, and no copy of it goes into a project's records. A
project's own are its boards and its extra lanes columns. In this release nothing prints the frame by itself and
nothing checks a reply against it: the session start and the reply check are later work orders.

The frame's six parts, in order:

| Part | In a reply | Shown |
|---|---|---|
| headline | the first line: the result, or where things stand | always |
| body | the PM's own answer, after the headline; it ends where the first board starts | always |
| boards | each board's title on a line of its own, `**<title>**`, then its table; the boards in name order | each board that is on and shown in every reply |
| from you | `**From you:**`, then two lines: `- Here, now:` and `- Waiting on you elsewhere:` | always |
| lanes | the lanes table, `\| Lane \| Item \| State \| ETA \|`; its first row is main, what the PM session holds | always |
| question | the last paragraph, alone: the one question for the owner | when asking |

**A board** is one file, `boards/<name>.md` in the records (`<name>`: 1 to 32 lower-case letters, digits or
hyphens). It is the project's: the owner adds, pauses and removes a board, and bakehouse only reads it. The file is
a title line, `# <title>`; then the header lines below, in any order (the order is not checked); then `## Rules`, plain lines that say how a row is written;
then `## Rows`, a table with the columns.

| Header line | Holds |
|---|---|
| `board:` | the file's name |
| `source:` | `records`, `command` or `tracker` |
| `from:` | `records`: `this file`, or a file inside the records, whose first table gives the rows. `command`: one of `spend status`, `spend report`, `spend orders`, `status`, `usage`, `team`; or `count <name>`, a count of the binding ("Counts"). `tracker`: the tracker, in words; the PM writes the rows in the file, and no tracker is fetched yet |
| `shown:` | `every reply` or `on demand` |
| `state:` | `on`, `paused` (not shown) or `until` (shown, and temporary). `paused` and `until` need an `until:` line |
| `until:` | a date (`YYYY-MM-DD`) or a time (`YYYY-MM-DDTHH:MMZ`, UTC). A date alone means the start of that day, UTC. A pause needs one of these two; a temporary board (`until`) may name a condition in words instead. `-`, or no line, while the state is `on` |
| `changed:` | the date of the last change, `YYYY-MM-DD` |
| `words:` | the owner's words that made or last changed the board |
| `decision:` | the decision id, or `-` |
| `columns:` | the table's columns, written as a table row: `\| col \| col \|` |

How a board is read:

- **A fault never hides a board.** A header that does not read, or a `paused` or `until` state with no `until:`,
  or a pause whose `until:` is not a date or a time that reads, reads as on, with one line saying why. Each other problem is one sentence, printed with the board. A board whose file cannot be read is one line that
  says so. Only a regular file is read: a board file or a `from:` that is a FIFO, a device or a folder is not
  opened, and one line says it is not a file.
- **A pause ends by itself.** A pause with a date or a time ends at that time, and the board is on again. A
  condition in words does not pause a board: the board stays on, with one line naming the value and the two forms.
- **A temporary board stays shown.** When its `until:` time has passed it is still shown, with a line saying so.
  Only the owner removes a board, by deleting its file.
- **A board holds no command line.** A `command` board names one of the six commands above. bakehouse runs it
  with no shell, on the project, for at most 30 seconds. Any other value runs nothing and is a problem. `usage`
  gives the lines `bakehouse usage` prints for the session it runs in.
- **A board that names a count** says `from: count <name>` and shows what the count prints. The board holds the name,
  and the binding holds the command. A name the binding does not hold is a problem line, and nothing runs.
- **A `records` board reads nothing outside the records.** A `from:` file larger than 1 MB is not read: the board
  says so in one line.
- `boards/lanes.md` is reserved and is not a board: its `columns:` line holds the project's extra columns of the
  lanes table, which follow ETA. `boards/README.md` is not a board either.

The two commands. Both write nothing. Exit codes: 0; 3, no team here; 4, setup is needed; 2, bad usage.

- `bakehouse board [--json] [--repo <folder>]` lists every board, in name order, with its state in force. With no
  `boards/` folder it says so and exits 0. `--json` gives `present`, `lanesColumns` and `boards`.
- `bakehouse board <name> [--json] [--repo <folder>]` prints one board: its state, rules and rows. A `command`
  board prints what its command prints. `--json` gives the same as data, in `board`. Exit 1: no board of that
  name; stderr names the boards there. `lanes` and `README` are reserved names: stderr says the name is not a
  board, not that a file is missing.
- `bakehouse frame [--json] [--repo <folder>]` prints the six parts, then the names of the boards on demand and
  of the boards paused, then each board that is on and shown in every reply. In the frame a `command` board runs
  nothing: its line names `bakehouse board <name>`, which prints its rows. `--json` gives `parts`, `present`,
  `boards`, `onDemand` and `paused`. A frame reads each board file once and, for each board, its `from:` file
  once: two boards that name one file read it twice, and a paused or an on-demand board's `from:` file is read
  though no row of it is shown.

`bakehouse_frame.session_text(project, session=None, now=None)` returns the frame's text for a session start, or
`None` when the records have no `boards/` folder. It is never longer than 6,000 characters: a longer text is cut at a line
end, and its last line then says so and names `bakehouse frame`. Nothing calls it in this release.

The plugin's `templates/boards/` holds a README for the owner and four example boards: `queue.md` and `temporary.md`
with made-up rows, and `team.md` and `usage.md`, whose rows a command of bakehouse prints. `bakehouse setup`
gives a new project a set of its own ([What setup writes](#what-setup-writes)).

### The plan: one tree file with the owner's aim as its root

A project's plan is one file, `plan.md`, at the top of the records worktree. It is not a board and it is not in
`boards/`. `bakehouse setup` gives a new project one with no aim yet, and the project fills it in
([What setup writes](#what-setup-writes)). The plugin's `templates/plan.md` is an example with made-up words.

The file has a header and a tree:

```text
# The plan
aim: <the owner's words>
said: <YYYY-MM-DD, the date of those words>
decision: <the decision id>
rule: <optional: the owner's standing rule, in the owner's words>
measure: <one line: the number, and what last moved it>
measured: <YYYY-MM-DD>
done: <optional: when this measure is done>
count: <optional: the name of a count that gives the number>

## Tree
- <a node of level 1>
  serves: <a few words>
  - <a node of level 2> <- in hand
```

- Each level is two spaces deeper than the one above it.
- ` <- in hand` at the end of a node's line marks a step in hand. More than one node may carry it.
- A `serves:` line is optional. It sits under its node, one level deeper.
- The file holds no branch characters. The print draws them.
- The aim's words are the owner's. Only the owner changes them, with a decision, and the print shows its id.

`bakehouse plan [--size 1|2|3] [--repo <folder>]` prints the plan (`runtime/bakehouse_plan.py`). It writes nothing.
Every size prints the aim first, then the rule as written, then each measure, then its nodes:

| Size | Nodes printed |
|---|---|
| 3 (the default) | every node |
| 2 | every node of level 1 or 2 |
| 1 | each step in hand with the nodes above it |

Exit codes: 0; 2 for bad usage; 3 with no team; 4 when setup is needed. With no plan file it prints one line and
exits 0. An output whose encoding cannot hold the tree's branch characters gets plain ones (`|- `, `` `- `` and
`|  `), and `?` for any other character it cannot hold.

A session start prints the plan as its last lines, for the role `pm`, after a startup, a clear, a resume and a
compaction. The print is at most 6,000 characters. A longer plan is cut in this order: levels 1 and 2 with each path
to a step in hand; then size 1; then size 1 cut at a line end. Each cut adds one line naming
`bakehouse plan --size 3`. With no `plan.md`, a session start prints what it printed before. A line is never cut in
the middle: a line that does not fit in the room left is left out with every line after it. So keep the `aim:` and
`measure:` lines short: an `aim:` line too long for the 6,000 characters, with the heading and the cut line, leaves
a session start with those two lines only, and a `measure:` line that long leaves the heading, the aim and the cut
line.

Between session starts, the beat prints the plan at each prompt when the project has no schedule file (with one, see
"The schedule", below), for the role `pm` (`runtime/prompt-beat.py`, the
plugin's `UserPromptSubmit` hook). One prompt of a session is one loop. The first row that fits gives the size:

| Moment | Size | Reason in the heading |
|---|---|---|
| an hour or more since the session's last loop | 3 | `gap` |
| every 20th loop | 3 | `twentieth` |
| every 5th loop | 2 | `fifth` |
| any other loop | 1 | `loop` |

The print is one heading line, with the loop, the size and the reason, then the plan's lines at that size. It is at most
6,000 characters: a longer one is cut at a line end, and its last line says so.

The loop file is `beat/<session id>.jsonl` in the machine folder (`~/.local/state/bakehouse/` by default). It gets one
line per loop: the time, the loop's number, the size, the reason and the count of characters printed. The count belongs
to the session id, so it goes on across a compaction and a resume. Nothing removes old loop files.

The beat is silent, and adds no line to the loop file, with no team, when setup is needed, for the role `none`, with
neither a `plan.md` nor a schedule file, and when the hook input names no session id made of letters, digits and hyphens. When it fails, it prints
nothing into the session, and the prompt goes on as typed.

A fault never hides the tree. Each of these is one `problem:` line, and the rest still prints:

- a line whose level does not read (an odd indent, a tab, a jump of two levels): it is kept one level under the
  nearest line above it whose level read;
- a line under `## Tree` that is neither a node nor `serves:`: it is kept as a node;
- an unknown `## ` part: its lines are not read;
- a file over 65,536 bytes: the rest is not read;
- a `plan.md` that is not a regular file (a link too): it is not opened;
- a `plan.md` that cannot be read: nothing of it is printed;
- a header line that is none of the eight, or a second line of one header name (for `measured:`, `done:` and
  `count:`, a second one under the same measure): the first line of a name counts;
- a sixth `measure:` line: it and the lines under it are not read;
- a `count:` or a `done:` with words whose measure has no words: the measure prints as not named;
- a second `serves:` line for one node (the first counts), or a `serves:` line that is not indented one level deeper
  than its node (it is read as that node's);
- no `## Tree` heading: the plan has no node.

A print shows at most 5 problem lines, then the count of the rest. No print is longer than 262,144 characters.

`bakehouse record ledgers` commits a changed `plan.md`, by name, with the ledgers' files. The name is `plan.md`, in
lower case, and the file is a regular file: the commit goes by the name alone, so it takes a link of that name, which
the reader never opens, and it leaves out a `Plan.md`, which a file system that ignores case still reads.

A plan takes one `rule:` line and up to 5 `measure:` lines, printed in file order. `measured:`, `done:` and `count:`
belong to the nearest `measure:` line above, or to the first measure when none is above. A measure prints by the first
row that fits. W is the words of `measure:`; with a `done:` line, `; done when <its words>` follows.

| What is known | The print |
|---|---|
| `count:` names a count, and it gives a number | `measure: W: <the first line it prints, at most 200 characters> (counted now)` |
| `count:` names a count, and it fails, runs out of time or is not in the binding | `measure: W: not counted (<why>)` |
| `count:` names a count, at a session start | `measure: W: not counted at a session start (the next prompt counts it)` |
| no `count:`, a `measured:` date | `measure: W (<the date>)` |
| no `count:`, no date | `measure: W (date not named)` |

### Counts: a project's own number, counted at each print

A count is a program of the project that prints a number. The binding (`.team/binding.json`) names each one, in the
optional `counts`:

```json
"counts": {"ovens": {"command": ["python3", "tools/count-ovens.py"]}}
```

The name has a board's form, and the command is a list, as `mutation.command` is. A board names a count with
`from: count <name>`, and a measure of the plan with `count: <name>` (`runtime/bakehouse_counts.py`).

- A count runs with no shell, in the project's root, with nothing on its input.
- It has at most 30 seconds. At the limit it ends, with the programs it started.
- It prints at most 1,000,000 bytes on each of its two outputs. Past that it ends as at the time limit, and the line
  says `it printed more than 1,000,000 bytes`.
- A count starts no count. One that runs `bakehouse plan` or `bakehouse board <name>` gets `a count starts no count`
  in the place of each number. Its environment carries the mark `BAKEHOUSE_COUNT`.
- When a prompt is stopped while a count runs, the count ends by itself a few seconds after its limit, unless it ignores the alarm signal, as a program written in Go does.
- It gives the lines it prints. A count that fails gives one line that says why, and no number.
- In one print a name runs once, however many blocks use it.
- `bakehouse plan`, `bakehouse board <name>` and the beat run counts. In the beat, the counts and the boards' commands
  of one loop share 8 seconds. A session start and `bakehouse frame` run none.
- Preflight prints a note for a `counts` entry that does not read, and the job goes on.

Known limits of a count:

- Each prompt a count is due at waits for it, so a slow count belongs on a longer rhythm.
- It reads the checkout as it stands, edits not committed included.
- A count that is cut off gives no number, and no earlier number stands in for it.
- A program that starts a session of its own is not ended at the limit. The print stops waiting for it.
- A program the count started may outlive a stopped prompt.
- Preflight fails a `<...>` or an unknown `{...}` in a count's command, as in every text of the binding.
- A bakehouse older than counts prints a problem line for each of `rule:`, `done:`, `count:` and a second `measure:`,
  and shows the tree.
- The binding's command runs at a prompt with no question asked, as a hook in a project's own settings file does once
  its folder is trusted in Claude Code.

### The schedule: which blocks the beat prints, for whom and how often

A project may say in one file, `schedule.md` at the top of the records, what the beat prints at each prompt. A block
is the plan at a size, or a board. A board does not hold how often the beat prints it: the schedule does. A project
with no schedule file gets the plan alone: size 1 at each loop, size 2 at every 5th and size 3 at every 20th and after
an hour away.

A new project gets a schedule from `bakehouse setup` ([What setup writes](#what-setup-writes)).
`templates/schedule.md` and `templates/boards/usage.md` are more examples, to copy by hand. The ledgers commit does not name `schedule.md` in this release: commit it with git, by path, in the records worktree.

The schedule is the first table in the file whose heading names `block`, `reader` and `every`. The columns are in any
order, and text around the table is not read.

| Column | What it holds |
|---|---|
| `block` | `step`, `road` or `plan`: the plan at size 1, 2 or 3. Any other name is a board's name |
| `reader` | `owner` or `agent` |
| `every` | `1 loop`, or `<N> loops` with N from 1 to 999: the block is due at each loop that N divides |
| `state` | optional. Empty or `on`, or `paused until <time>`: a date (`YYYY-MM-DD`) or a time (`YYYY-MM-DDTHH:MMZ`, UTC). The pause ends by itself at that time |
| `why` | optional, for people |

- **Two readers, two groups.** The owner's group comes first, under a heading that says it is for the reply. The PM
  puts it into its reply as printed. The agent's group stays in the PM's context, as a reminder.
- **After a walk-away.** When an hour or more has passed since the session's last loop, every row that is not paused
  is due, whatever its N.
- **A block prints once.** A block due for both readers goes to the owner. Of the plan's sizes due for one reader, the
  largest prints. The agent gets the plan when its size is larger than the owner's.
- **A paused block is not printed**: a row paused here, or a board paused in its own header.
- **Room.** The print is at most 6,000 characters. A block that does not fit whole is one short line naming the
  command that prints it. When the short lines do not fit either, the print ends there.
- **Time.** The commands of one loop's boards and its counts share 8 seconds. A command or a count that is cut off or
  not started is one line.
- **A fault is one line.** A row with a fault is left out, with a `problem:` line at the end of the agent's group. A
  due row whose board has no file, or that names `lanes` (a reserved name), is such a line too. A print holds at most 5
  of these lines, then one line that counts the rest. A block that raises is one line.
- **A faulty schedule does not hide the plan.** When the file gives no row at all (it cannot be read, it holds no such
  table, or every row has a fault), the loop prints and counts as with no schedule file, then prints the `problem:`
  lines.
- **The loop line** holds the time, the loop, the largest plan size printed (or `null`), the reason (`schedule`, or
  `gap` after a walk-away), the count of characters, and `owner` and `agent`: the names of the blocks printed whole.

### What setup writes

`bakehouse setup` gives a new project a working plan, schedule and boards: a copy of the plugin's `templates/setup/` at the
top of the records, in the records branch's first commit. Another machine gets them with the branch, once the branch is
on the remote: the first push is made once, by hand, with `git -C <records> push -u origin bakehouse-records`.

| File | What it is |
|---|---|
| `plan.md` | a plan with no aim yet; its one step is that Claude asks the owner for the aim. Once the owner has said what the project is for, Claude drafts the plan in the owner's words, marks it `draft, not yet agreed` and asks about it once |
| `schedule.md` | what the beat prints, for whom and how often |
| `boards/README.md` | for the owner: the files, the reply frame with an example, how to change a thing and how to pause it for a time |
| `boards/waiting.md`, `boards/queue.md` | the questions that wait for the owner, and the work; both empty |
| `boards/upkeep.md`, `boards/frame.md` | two reminders for the agent: keep these files true, and the parts of a reply |

- **A new project is one whose records branch has no commit yet.** Setup leaves records that have a commit as they are, so
  a file taken away later stays away. In the main clone it says so in one line, with the names of what is there.
- **What lies in the records folder before that commit decides.** With a `plan.md`, a `schedule.md` or a `boards` folder
  there, in any state, setup writes none of the set and says so in a line. When an earlier setup was stopped before the
  commit, or git turned the commit down, the next setup goes on with the files it left.
- **A project that was set up earlier** gets them by hand. Run `bakehouse sync` first, as another machine may have added
  them already. Then copy `plan.md`, `schedule.md` and the folder `boards/` from the
  plugin's `templates/setup/` to the top of the records, each one that is missing there. Set `changed:` in each
  board to the date, and commit the files with git, by path, in the records worktree.
- **A row reaches another machine** when the records branch is on the remote (the one first push, above), the row's file
  is committed, by path, and `bakehouse sync` has run on both. Before that push `bakehouse sync` sends nothing and says
  nothing, and `git -C <records> ls-remote --heads origin bakehouse-records` prints nothing. The `upkeep` board reminds
  the agent of it. What is left: when two machines both change one board before either syncs, the
  second sync stops at a conflict and names the file. Merge it by hand: run `git pull --no-rebase` in the records worktree,
  keep the rows of both, commit, then run `bakehouse sync`.

## How bakehouse's tools are designed

For whoever adds a tool or changes one.

- **Catch honest mistakes, not deliberate cheats.** The team's agents are trying to do the work right.
  A tool catches the mistakes they make honestly (a missing flag, a stale file, a move nobody
  predicted) and fails safe when it does. A guard against a cheat nobody has seen is written down as a
  named limit in "Known limits", not built.
- **Fail fast, at the first measured breach.** A limit trips the moment a measurement crosses it, and
  stops the next step. A rule that is only written down fails silently, so a rule that matters becomes a
  check. A tool never meets a limit by skipping a check.

## Known limits in this release

- One records file per writer has three named limits: one person runs the health and
  driver passes; an older bakehouse still writing frozen files is caught at the next read, not stopped;
  the writer id names a records worktree, not a person ([One records file per writer](#one-records-file-per-writer)).
- The records sync has named limits: a push needs git to reach the remote without asking; an
  offline machine sees other machines' records only at its next successful sync; status is only as current
  as the last pull; a file two machines both write stops the sync until merged by hand; the first publish of
  the records branch is by hand ([Records sync](#records-sync)).
- Work-order ids reserved before use have named limits: an id needs the remote, so offline no new work
  order can start; an id handed out and never used stays taken; a tracker row written by hand can
  disagree with the reservations, and preflight catches it at `/bakehouse:change`
  ([Work-order ids reserved before use](#work-order-ids-reserved-before-use)).
- Only one repository has run the jobs. The binding's field list is complete for that repo and a
  hypothesis for any other.
- A job in a repo another party owns stops before it writes any plan or step state: where that
  state is kept is not yet decided.
- `bakehouse setup` refuses a repo another party owns (a sidecar team): R0 does not set up records for
  such a repo, and changes nothing in it (design 05 §4.8 is not yet met).
- `records-check.py --binding <file>` reads the ledger of the project the locator finds, not a ledger
  beside that file.
- A records pointer set by hand (`git config bakehouse.records`) to the records worktree of another clone
  that shares this project's root commit (a fork, for example) is accepted; the ledgers are then written
  there. One to an unrelated project's records worktree is refused. `bakehouse setup` never writes such a
  pointer: `--pointer` refuses a main clone of another project.
- A fresh main clone whose remote `origin` cannot be reached cannot be set up: setup must first ask origin
  for the records branch, so that it never makes a second one. It says so and changes nothing.
- `bakehouse status` refuses a decision ledger line that is not a JSON object (exit 1), where
  `decision.sh` skips such a line with a warning.
- In records mode, records-check judges a work order by the record under `runs/`. A work order closed
  in tree mode before a switch to records mode, with code commits still inside the window, reads as
  `not-its-record` there: its close hashed files in the code tree. `bakehouse status` still counts it closed.
- `mainFollows` reads the main clone's branch as it is on this machine. On a second machine, the main clone's
  branch is only as current as its last pull, so a work order closed elsewhere and not yet pulled is not seen.
- The locator's git calls have no timeout of their own: a records folder on a stalled mount makes session
  start wait until the harness's hook timeout.
- Each clone has its own git-hook launcher, `bakehouse/git-hook` in its common git folder: a linked worktree and
  the records worktree share their main clone's; a lane clone has its own. `bakehouse setup` writes it with its
  own plugin root. A session start works on its own project's launcher only. It moves the target only when the
  target is gone, or is an older version folder beside the session's own plugin root (versions compared as
  numbers). It leaves an equal or newer version, a local copy chosen with `bakehouse setup`, and a version it
  cannot read; `bakehouse setup` moves those. A session start also moves over hooks bakehouse wrote that exec
  another path (the machine folder's launcher, or a moved or copied clone's old one); it keeps an existing
  launcher's target. Under `core.hooksPath` nothing is moved over: that folder may be shared by other
  repositories. A session start there names, in one line, a hook that still runs the machine folder's `git-hook`;
  the owner runs `bakehouse setup` (with `--pre-commit` when the hook is pre-commit, since setup prints a
  pre-commit line only then) and puts the line it prints in that hook's place. Two things still reach the
  machine folder's `git-hook`, which bakehouse no longer writes or deletes: an older copy's `bakehouse setup` run
  again, until the next session start moves the hooks back; and a hook without bakehouse's marker line.
- The binding has no default-branch field and no pull-request tool field. Jobs read the default
  branch from `origin/HEAD` and open a pull request with the repo host's own tool, or hand the owner
  the branch name and the pull request text.
- The decision ledger scores calibration only for asks recorded with `--confidence`.
- The shipped signal script reports file length but not the longest function, and it does not
  count layer-rule breaks: both need a per-language rule the binding does not have yet.
- The shipped signal script has been checked against one repository's own signal script, where it
  gave the same result for every part. Its part rules for other kinds of repository are untested.
- The shipped signal script reads and writes a JSON register. A register in another format has to
  be converted once, keeping `settings` and every `decision`.
