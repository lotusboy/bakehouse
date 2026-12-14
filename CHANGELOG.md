# Changelog

Each bakehouse release has one section here, newest first, under a heading of the form `## [X.Y.Z] — <title>`.
A release is made by a pull request whose last commit, "X.Y.Z: version", sets `.claude-plugin/plugin.json`'s version;
this file must hold the section for X.Y.Z when it merges. When the owner merges it and every check on main passes,
CI's Tag Release job tags the merge commit `vX.Y.Z` (message `vX.Y.Z — <title>`) and publishes the GitHub Release
"bakehouse X.Y.Z", whose notes are the line "bakehouse X.Y.Z: <title>" and then the section. With no section for the
version, the job refuses and tags nothing. Releases before 0.18.52 have their notes on their tags and GitHub Releases.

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
