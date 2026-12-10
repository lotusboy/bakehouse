# Tracker

bakehouse's own work orders (dogfood trial, 2026-12). Ids are BK<n>; B1 is the only B id: old commit subjects already name B2 and B3. Each item has the fields commands/change.md names.

## B1: a Prediction-approved trailer needs a decision asked with --approves, from a cutoff date

id: B1
need: predict-gate refuses a `Prediction-approved:` trailer whose decision was asked without --approves when the ask was recorded on or after a cutoff date; an ask recorded before the cutoff keeps the agreed-true rule (the owner's D1 named limit).
evidence: runtime/predict-gate.py:802-823 `decision_refusal`: an ask with no approving option passes on an agreed answer, whatever was chosen, so an agreed "no" or "keep" approves a changed prediction. Revise and retire already refuse such an ask (predict-gate.py:2303-2306), and so do raise and over-ceiling close since 0.18.42; the trailer is the one place left. Found by the review of v0.18.34 (finding D1, predict-gate.py:809).
layer: runtime/predict-gate.py, `decision_refusal`, the plain-ask branch: it reads every ask as asked before --approves existed.
gates: unit, test-moves, suite, home-scan
expected: new tests for the cutoff, each a new key -> pass: an ask on or after the cutoff with no --approves refuses the trailer and names --approves; an ask before the cutoff with an agreed answer still approves (D1); an ask with --approves behaves as before.
mustNotMove: test_predict_gate.*, test_predict_gate_review_fixes.*, test_regression_decisions.*
decided: owner, 2026-12-05
serves: an exception to a sealed prediction is approved only by an answer that chose what approves it, for every new question, in the 2 projects that use bakehouse; 1 of 1 remaining place where a plain ask approves.
ground: "runtime/predict-gate.py" "runtime/tests/" "docs/PREDICT-GATE.md"
branch: fix/B1-trailer-cutoff
BASE: 53863b1
record folder: ~/workspaces/bakehouse.bakehouse-records/runs/2026-12-05-B1-step1-review
prediction: moves.prediction.json in the record folder, approved by the owner, 2026-12-05 (decision d20261205-b72f4a)
prediction fix1: moves.prediction.fix1.json in the record folder, approved by the owner, 2026-12-05 (decision d20261205-cf1d39)
prediction fix2: moves.prediction.fix2.json (no moves), the owner's decision d20261205-7be939
prediction fix3: moves.prediction.fix3.json, the owner's decision d20261205-a635ef
result: 1 branch of 1 function changed (decision_refusal's plain-ask branch; 1 of its 3 call sites reaches it) + 1 constant (APPROVES_FROM) + 2 doc passages; judged on 143 test keys: 8 moved as predicted, 0 unpredicted, 135 must-not-move unchanged. Live outputs moved: nothing (bakehouse's ledger holds 0 asks).
result files: moves.prediction.json, moves.baseline.json, moves.measured.json (sealed with measure-report.json), engineer-mutations.json, result.md, drivers/ in the record folder.
result gates: unit pass (4 files, 142 tests); test-moves pass (check: 8 predicted and happened, 0 missed, 0 unpredicted, 0 must-not-move moved); suite pass (110 files, 1999 tests, HOME and TMPDIR a new empty folder); home-scan pass (prints nothing). Mutation (engineer): 4 of 4 killed.
result commits: dbb0382 (code and docs, seal-code), 5756bc6 (tests), 1aa30a2 (measure-tests docstring), this tracker commit.
found-not-fixed: the binding's mutation block names only test_predict_gate.py for runtime/predict-gate.py, so test_trailer_cutoff.py guards no mutant there; the engineer batch used a scratch binding that adds it.
result fix rounds: fix1 (gate half of F1, F2, F3, F5): 2a505fb code (seal-code), ebbd36b tests, d9f3432 docs; 6 of 6 moves. fix2 (2 runtime/rules.json entries for fix1's change.md sentences): d67548d; no moves. fix3 (the latest answer decides; a backfilled latest answer never approves; F7, F8): c73059a code, 539de45 docs, 019b747 tests; 3 of 3 moves. Each: check PASS, 0 unpredicted, 0 must-not-move moved. Suite at 019b747: 110 files, 2,006 tests, 0 failed (HOME and TMPDIR a new empty folder); home-scan pass. Mutation: engineer 4 of 4 (fix1), 4 of 4 (fix3) killed.
moved to BK8: the writer half of F1 (DECISION_TS or DECISION_NOW without the flag), F10 (a backfilled answer with an unreadable stamp is dropped; present before B1), F11, F13, F14 (owner's decision d20261205-fd6aa3). Release waits for BK8.
disposition: disposition.md in the record folder.
pull request: https://github.com/lotusboy/bakehouse/pull/1
done: B1 done, 2026-12-05; closed, merged by pull request #1 (5af7a4f), close --merged passed 2026-12-05. Release waits for BK8.

## BK2: the PM turns a repeated or slipped routine into code that stops on failure

id: BK2
need: the PM skill gives the PM a habit: a routine done by hand twice, or a step that slipped once, becomes a script or hook that runs it and stops on failure, proposed to the owner with its cost and why it is safe; the same for routing events (who is told, and when).
evidence: 2026-12-05, the owner's own release routine: a history scan printed a hit and did not stop the push that followed, and a commit without its attribution line was caught only by hand before a push; both were steps retyped from the PM's memory. Turned into one script the same day, which refused all 4 planted faults. skills/pm/SKILL.md section 4 has "When findings repeat, build one mechanism" for review findings, and nothing for the PM's own routines.
layer: skills/pm/SKILL.md, section 4 ("During a session"), and its entry in runtime/rules.json.
gates: unit, test-moves, suite, home-scan
expected: new tests, each a new key -> pass: the PM skill states the habit (a routine done twice or a step that slipped once becomes code that stops on failure, proposed with its cost and safety reason, events included); the rules register holds its sentence.
mustNotMove: test_rules_register.*, test_team_roles.*
decided: owner, 2026-12-05
serves: every PM session in the 2 projects that use bakehouse, and in bakehouse itself, carries the habit, so a routine stops living in one session's memory; 1 of 1 PM skill.
ground: "skills/pm/SKILL.md" "runtime/rules.json" "runtime/tests/"
batch: built in BK25 (batch C of the backlog, the owner's decision d20261208-e5b068); this item's fields stand as written, and BK25's done line closes it

## BK3: a work-order id that older commits already name is refused

id: BK3
need: preflight for `change <id>` refuses a work-order id that commit subjects named before the id's tracker item first appeared, naming those commits; `bakehouse setup` notes a tracker id form that already matches commit subjects, so a project picks a clean prefix before its first work order.
evidence: 2026-12-05, bakehouse's own trial: the id form ^B[0-9]+$ matched old commit subjects that name B2 (6aad80d, a test class) and B3 (85d9765, a review finding); `bakehouse ground --not B1 runtime/tests/` counted "work orders B2, B3" that never existed, and a work order B2 would have adopted 6aad80d as its own. Found by hand; nothing in preflight or setup checks it. Today `team-preflight.py change` checks the id's form (check 2) and its reservation (check 7), not its history.
layer: runtime/team-preflight.py, the `change` checks (beside check 7, `reserve.preflight`); runtime/bakehouse_setup.py for the setup note.
gates: unit, test-moves, suite, home-scan
expected: new tests, each a new key -> pass: an id named by a commit subject older than its tracker item fails preflight and names the commit; an id named only by commits after its item passes; an id no commit names passes; setup notes an id form that matches commit subjects, with a count, and says nothing when none match.
mustNotMove: test_team_preflight.*, test_setup.*, test_lighter_setup.*, test_preflight_care_roots.*
decided: owner, 2026-12-05
serves: every project that uses bakehouse (the 2 projects and bakehouse itself) is stopped before a work order adopts commits that are not its own; 3 of 3 installs that run change.
ground: "runtime/team-preflight.py" "runtime/bakehouse_setup.py" "runtime/tests/" "docs/PROJECT-TEAM.md"
batch: built in BK23 (batch A of the backlog, the owner's decision d20261208-e5b068); this item's fields stand as written, and BK23's done line closes it

## BK4: a stop line raised by message reaches the stop-line hook

id: BK4
need: the stop-line hook takes a `Stop line: <tokens>` sent to a running or resumed agent in a later message from its parent (SendMessage), so the PM can raise or lower a line without starting a new agent; text the agent itself brings into its transcript (a tool result, a file it reads) never sets the line.
evidence: runtime/stop-line.py:220-224 `brief()` reads the line only from the transcript's first message, the dispatch prompt. 2026-12-04, the first project's field note: a raise sent by SendMessage did not reach the hook. 2026-12-05, bakehouse's own trial: work order B1's engineer was at 99,104 of its 120,000 line while waiting on its own suite and mutant jobs; the owner said to raise it, and no route existed but a fresh agent. 2026-12-05, the first project's updated note: the owner approved a raise for a running engineer, the PM resumed it with a higher `Stop line:` in its message, and the hook refused the first tool call on the dispatch line; the resume cost 3,683 tokens and the work needed a fresh agent (about 50,000 to start up).
layer: runtime/stop-line.py, `brief()` and the line it returns; the PM skill's "Put the stop line in the dispatch prompt" paragraph for the words.
gates: unit, test-moves, suite, home-scan
expected: new tests, each a new key -> pass: a later parent message with a Stop line replaces the dispatch line, raised or lowered; the latest such message wins; a Stop line inside a tool result or other agent-side content is ignored; an agent with no line anywhere is not held, as today.
mustNotMove: test_stop_line_hook.*, test_stop_line_room.*, test_stop_line_closing_commit.*, test_stop_line_handover.*, test_stop_line_report_tools.*
decided: owner, 2026-12-05
serves: every PM in the 2 projects and in bakehouse can change a running agent's stop line on the owner's word instead of stopping it and starting another; 1 of 1 hook that holds the line.
ground: "runtime/stop-line.py" "runtime/tests/" "skills/pm/SKILL.md" "runtime/rules.json"
batch: built in BK24 (batch B of the backlog, the owner's decision d20261208-e5b068); this item's fields stand as written, and BK24's done line closes it

## BK5: a dispatch's stop line is checked against the role's measured start-up

id: BK5
need: bakehouse measures each agent's start-up (its tokens at its first usage record) and keeps it with the agent's spend row; the role hook compares a dispatch's `Stop line:` with that role's median start-up plus the brief's predicted tokens and warns when the line is below it; `spend.sh` reports each role's median start-up.
evidence: 2026-12-05, the first project's note (design inbox): 5 engineers in 2 days stopped at their line before finishing (123,728 against 120k; 125,853 against 120k after about one-third of the work; 171,714 against 170k; 204,796 after one raise); a role:engineer spends 45k to 64k before any work. The same day, bakehouse's own work order B1: its engineer was at 72,679 at the prediction stop and 99,104 while waiting on its jobs, against 120,000. runtime/agent-roles.py:1486 holds one fixed START_LOAD, 32,600, measured on 2026-12-03, for every role; spend rows hold an agent's total only, not its start-up (runtime/spend.py:446-453).
layer: runtime/agent-roles.py, the stop-line note at dispatch (START_LOAD, STOP_ROOM); runtime/spend.py for the start-up field and its report; the start-up read from the agent's transcript as runtime/stop-line.py reads usage.
gates: unit, test-moves, suite, home-scan
expected: new tests, each a new key -> pass: a spend record keeps the agent's measured start-up; spend.sh reports each role's median start-up from its rows; a dispatch whose stop line is under that role's median start-up plus its predicted tokens gets a note naming both figures; a role with no measured start-up falls back to the fixed START_LOAD, as today.
mustNotMove: test_stop_line_room.*, test_stop_line_hook.*, test_spend_and_save_report.*, test_team_roles.*
decided: owner, 2026-12-05
serves: every PM in the 2 projects and in bakehouse sizes a stop line from its own measured start-up instead of by hand; 5 of 5 engineers stopped early in the first project's note, plus B1's.
ground: "runtime/agent-roles.py" "runtime/spend.py" "runtime/stop-line.py" "runtime/tests/" "docs/PROJECT-TEAM.md"
batch: built in BK24 (batch B of the backlog, the owner's decision d20261208-e5b068); this item's fields stand as written, and BK24's done line closes it

## BK6: an agent's candidate files live in its record folder, never in a scratch folder

id: BK6
need: the change and refactor brief templates send an engineer's candidate code and scripts to the record folder's drivers/, and name the scratch folder for throwaway output only; the stop-line hand-back lists any file the agent wrote outside the repository and its record folder.
evidence: 2026-12-05, the first project's note: a stopped engineer left its tested change in $TMPDIR, the PM session's scratch folder, which a reboot clears; its PM found it in the hand-back and copied it into the record folder by hand. commands/change.md:692 and commands/refactor.md:439 give the engineer a "Scratch dir" and say nothing about where candidate code goes; the PM skill (section 2) says "keep no unmerged work only in the session's scratch folder", for the PM, not for the agent.
layer: commands/change.md and commands/refactor.md, the engineer brief templates; runtime/stop-line.py, the hand-back reason text.
gates: unit, test-moves, suite, home-scan
expected: new tests, each a new key -> pass: both brief templates say candidate code goes in the record folder's drivers/ and the scratch folder holds throwaway output only; the stop-line hand-back text asks the agent to list files it left outside the repository and its record folder.
mustNotMove: test_stop_line_handover.*, test_stop_line_hook.*, test_rules_register.*
decided: owner, 2026-12-05
serves: a stopped agent's work survives a reboot in every project that uses bakehouse; 1 of 1 lost-candidate case reported, found by hand.
ground: "commands/change.md" "commands/refactor.md" "runtime/stop-line.py" "runtime/rules.json" "runtime/tests/"
batch: built in BK24 (batch B of the backlog, the owner's decision d20261208-e5b068); this item's fields stand as written, and BK24's done line closes it

## BK7: briefs and drivers name plugin scripts through `bakehouse run`, never a versioned path

id: BK7
need: the brief templates and the PM skill name plugin scripts as `bakehouse run <script>` (and `bakehouse` itself), not as a path into one version's plugin folder, and `bakehouse record commit` notes a committed driver that names a versioned plugin path.
evidence: 2026-12-05, the first project's note: lane 3's committed drivers/measure.sh calls .../bakehouse/0.18.37/runtime/heavy-run.sh; after the upgrade to 0.18.40 it still runs the old copy, and it breaks once that cache folder goes. The same day, bakehouse's own B1 brief names 0.18.42 paths for predict-gate.sh, mutate.sh, shadow-predict.sh and bin/bakehouse, because the templates and the PM skill expand ${CLAUDE_PLUGIN_ROOT} into a versioned path. `bakehouse run <script>` already exists for this (bin/bakehouse, "the stable way to name a plugin script, since the plugin folder changes on every update"); the templates do not use it.
layer: commands/change.md, commands/refactor.md and skills/pm/SKILL.md, where they name plugin scripts; runtime/bakehouse_record.py for the note at record commit.
gates: unit, test-moves, suite, home-scan
expected: new tests, each a new key -> pass: no brief template line names a script by a ${CLAUDE_PLUGIN_ROOT} path where `bakehouse run` serves; `bakehouse record commit` notes a driver that names a versioned plugin folder, with the file and the line, and commits it; a driver that uses `bakehouse run` gets no note.
mustNotMove: test_rules_register.*, test_team_roles.*
decided: owner, 2026-12-05
serves: committed drivers keep working across upgrades in every project that uses bakehouse; 1 of 1 pinned driver reported, and every brief bakehouse writes today.
ground: "commands/change.md" "commands/refactor.md" "skills/pm/SKILL.md" "runtime/bakehouse_record.py" "runtime/tests/"
batch: built in BK24 (batch B of the backlog, the owner's decision d20261208-e5b068); this item's fields stand as written, and BK24's done line closes it

## BK8: a decision's hand-set time stamp marks its row as backfilled

id: BK8
branch: fix/BK8-stamp-mark
BASE: 591d6f9
record folder: ~/workspaces/bakehouse.bakehouse-records/runs/2026-12-06-BK8-step1-review
prediction: moves.prediction.json (first round, 18 moves), approved by the owner, 2026-12-06 (decision d20261206-a524a8)
prediction fix1: moves.prediction.fix1.json (5 moves, by the PM), the owner's decision d20261206-734059
prediction fix2: moves.prediction.fix2.json (5 moves, by the PM), the owner's decision d20261206-775b83
prediction fix3: moves.prediction.fix3.json (2 moves, by the PM, from the owner's blind review), the owner's decision d20261206-968c35
need: decision.py marks every ask, answer and outcome row whose stamp was set by hand (DECISION_TS or DECISION_NOW) as backfilled, as spend.py already does for SPEND_TS; it refuses a DECISION_TS that does not read as a time; and an answer whose ask has an unreadable stamp no longer makes `decision.sh answer` exit 1 after writing its row.
evidence: 2026-12-05, B1's review and its altitude check (record folder runs/2026-12-05-B1-step1-review, architect.md): `stamp()` returns DECISION_TS whenever it is set, with or without DECISION_BACKFILL=1 (runtime/decision.py:91-92), and `now()` returns DECISION_NOW (:85-88), which no doc names; neither marks the row. A new plain ask stamped `DECISION_TS=2026-12-04T09:00:00+00:00` passes B1's cutoff. `DECISION_TS=2026-12-08T25:00:00+00:00` is written with a valid id. decision.sh:28 says DECISION_TS is for backfill only; nothing enforces it. spend.py:452 marks a hand-set SPEND_TS as backfilled. `age_days` (decision.py:871) raises on an unreadable ask stamp.
layer: runtime/decision.py `stamp()` and `now()`, the one writer of decision stamps (the altitude check found no other); decision.sh's header for the documented contract.
gates: unit, test-moves, suite, home-scan
expected: new tests, each a new key -> pass: an ask, an answer and an outcome written with DECISION_TS are marked backfilled; the same with DECISION_NOW; a DECISION_TS that does not read as a time is refused, with a new gate id (approved in decision d20261205-4ac00e) and its gate-table row; an answer to an ask with an unreadable stamp exits 0. The altitude check measured 0 failures in 239 existing tests with the mark (its variant C). Moved in from B1 (owner's decisions d20261205-fd6aa3 and, for F11, d20261206-ef351f: ledger order), each a new key -> pass: F10, an answer recorded before the commit whose stamp does not read as a time makes predict-gate refuse the decision; F11, a backfilled answer's place in the ledger, not its hand-set stamp, decides whether it is the latest answer, and a backfilled refusal counts whatever its stamp says (B1's driver cases: a real yes then a backfilled no stamped after the commit refuses; a real yes then a backfilled no written later but stamped before the yes refuses), while a real answer written after a backfilled one still decides; F13, two answers with the same second: the one written later in the ledger decides; F14, an answer both assumed and backfilled is refused with the assumed message. test_trailer_cutoff.* may move only where a test pins the stamp-order rule F11 replaces, each such key named in the prediction.
mustNotMove: test_decision_ledger.*, test_decision_hand_made_rows.*, test_regression_decisions.*, test_altitude_triggers.*, test_answer_options.*, test_confidence_why.*, test_outcome_prompt.*, test_status.*
decided: owner, 2026-12-05 (decision d20261205-4ac00e: the writer half of the fix for B1's review finding F1, released together with B1)
moved in from B1 (owner's decision d20261205-fd6aa3, record folder runs/2026-12-05-B1-step1-review, findings-fix3.md): F10, a backfilled answer whose stamp does not read as a time is dropped by predict-gate's `decision_refusal`, so an earlier "yes" approves although a later "no" was recorded (present before B1); the reader half: an answer before the commit whose stamp does not read as a time refuses the decision. F11, "latest" follows the hand-set stamp for a backfilled answer (the owner decides here whether ledger order or the stamp decides). F13, no test pins a same-second tie (mutant R3-1 survived). F14, no test pins that an answer both assumed and backfilled keeps the assumed message (mutant R3-3 survived). B1's release waits for this work order.
serves: only an owner's answer recorded at the real time can approve an exception, in the 2 projects that use bakehouse; 2 of 2 unmarked ways to set a decision's stamp by hand.
ground: "runtime/decision.py" "runtime/decision.sh" "runtime/predict-gate.py" "runtime/tests/" "docs/"
result: the writer (decision.py `stamp()`) marks every ask, answer and outcome row whose stamp is set by hand (DECISION_TS or DECISION_NOW) backfilled, and refuses a DECISION_TS that is not a full date and time with a numeric zone (new gate decision:stamp-not-a-time; `unattended stop` is always taken); the reader (predict-gate.py `decision_refusal`) takes the latest answer by the owner's rule (d20261206-ef351f, refined by d20261206-b1cfb4): real answers in stamp order, a hand-set answer overridden only by a real answer written later in the same writer's ledger file; an answer to an ask with an unreadable stamp exits 0. Judged on 383 test keys over 14 files: 30 moved as predicted (18 first round, 5 fix1, 5 fix2, 2 fix3), 0 unpredicted, 0 must-not-move moved. Live outputs moved: nothing (bakehouse's ledger: 47 of 47 stamps with a numeric zone, 0 backfilled, 0 unattended rows).
result files: moves.prediction.json, moves.prediction.fix1.json, moves.prediction.fix2.json, moves.baseline.json, moves.measured.json, moves.measured.fix1.json, moves.measured.fix2.json (each sealed with its measure report), engineer-mutations.json, engineer-mutations-fix2.json, mutations.json, mutations-fix1.json, result.md, findings.md, findings-fix1.md, drivers/ in the record folder.
result gates: unit pass (14 files); test-moves pass each round (fix3: 2 predicted and happened, 0 missed, 0 unpredicted, 0 must-not-move moved); suite pass at 525213b (112 files, 2034 tests, 0 failed, plain and with HOME and TMPDIR a new empty folder); home-scan pass. Mutation: engineer 8 (7 killed; BK8-M8 test-added in fix1), reviewer 13 (12 killed; RV-BK8-M8 test-added), re-check 11 (6 killed; 4 test-added in fix2, 1 accepted), the PM's fix2 re-run 5 of 5 killed, its fix3 re-run 4 of 4 killed.
result commits: ee4fcc4 (code, docs and tests, seal-code), 31e5508 (fix1, seal-code), 3e9afe9 (fix2, seal-code), 5bc8ca6 (tracker), 525213b (fix3, seal-code), this tracker commit.
result fix rounds: fix1 by the PM (F1, F2, F4 to F9 of the first review): 5 of 5 moves. fix2 by the PM (R1 to R7 of the re-check; the owner chose no reviewer, d20261206-effbe2): 5 of 5 moves, its evidence the mutant re-run. fix3 by the PM (the owner's blind review of pull request #2: F1 a test for DECISION_BACKFILL alone, F3 Z refused, F4 doc): 2 of 2 moves. Each: check PASS, 0 unpredicted, 0 must-not-move moved.
found-not-fixed: F3 (an unreadable DECISION_NOW ends in a traceback) and the blind review's F2 (DECISION_NOW with no zone) are work order BK17; spend.py's reader of the latest answer, with no backfilled check, is work order BK16; the stop hook's gate-path check reads the main checkout, not the reviewed commit (the re-check's note), to be logged as its own work order.
disposition: disposition.md in the record folder.
pull request: https://github.com/lotusboy/bakehouse/pull/2
done: BK8 done, 2026-12-06; closed, merged by pull request #2 (ed6d0b9), close --merged passed 2026-12-06 (with the owner's exception for one seal commit, decision d20261206-a9ef26). Release 0.18.43 (B1 and BK8) waits for the owner's yes.

## BK9: one owner decision closes every over-ceiling wave its question names

id: BK9
need: an owner's decision whose ask names several waves approves an over-ceiling close of each of those waves, once each; a decision used for a wave its ask did not name is still refused.
evidence: 2026-12-05, the first project's updated note: the owner answered one question that named 4 finished waves and asked to close all 4 over their ceilings ("accept"); `spend.sh wave close <wave> --decision <id>` closed the first and refused the other 3 with "each needs its own decision" (runtime/spend.py:323-325, `owner_decision_problem`: a decision already used by any wave-raise or wave-close event is refused). The owner would have to answer the same question 3 more times, or 3 finished waves stay open.
layer: runtime/spend.py `owner_decision_problem`, the one-use rule for an over-ceiling close; runtime/decision.py `ask` for the field that names the waves.
gates: unit, test-moves, suite, home-scan
expected: new tests, each a new key -> pass: an ask that names waves a, b and c (for example `--waves a,b,c`) with an approving answer closes a, b and c over their ceilings; a fourth wave it did not name is refused; a second close of the same wave is refused; a raise still needs its own decision.
mustNotMove: test_spend_close_over_ceiling.*, test_spend_wave_raise.*, test_spend_waves.*, test_decision_ledger.*
decided: owner, 2026-12-05 (decision d20261205-3e000e)
serves: an owner closing finished work answers once per question, not once per wave, in the 2 projects that use bakehouse; 3 of the 4 waves in the reported case.
ground: "runtime/spend.py" "runtime/decision.py" "runtime/tests/" "docs/"
batch: built in BK23 (batch A of the backlog, the owner's decision d20261208-e5b068); this item's fields stand as written, and BK23's done line closes it

## BK10: a tool run under a Python older than 3.10 stops with one plain line

id: BK10
need: a bakehouse tool started under a Python older than 3.10 stops at once with one line that names the Python it found and the version it needs, instead of a TypeError partway in; the hooks keep loading under Python 3.9 as today.
evidence: 2026-12-05, the first project's updated note: an engineer ran `mutate.sh --help` from the 0.18.40 runtime and it stopped with a TypeError at runtime/mutate.py:229 (`def next_round(record) -> str | None`, evaluated at import on Python 3.9). The same runtime's mutate.sh ran a full batch for a reviewer the same day, so the failure depends on which python3 the call finds. README.md:115 says the tools need Python 3.10 or later. runtime/mutate.sh:14 runs `exec python3`, the first on PATH; 13 runtime/*.sh wrappers call python3; on the PM's machine /usr/bin/python3 is 3.9.6 and /opt/homebrew/bin/python3 is newer. 10 runtime/*.py files use `X | None` annotations with no `from __future__ import annotations`.
layer: the runtime/*.sh wrappers, where the interpreter is chosen; not each .py file.
gates: unit, test-moves, suite, home-scan
expected: new tests, each a new key -> pass: a wrapper run with a python3 older than 3.10 first on PATH exits non-zero with one line naming the version found and 3.10; the same wrapper with a 3.10 or later python3 runs as today.
mustNotMove: test_mutate.*, test_no_home_paths.*
decided: owner, 2026-12-05 (decision d20261205-3e000e)
serves: every agent and PM in the 2 projects and in bakehouse gets a plain stop instead of a crash when its PATH finds an old Python; 13 of 13 wrappers.
ground: "runtime/" "README.md"
batch: built in BK25 (batch C of the backlog, the owner's decision d20261208-e5b068); this item's fields stand as written, and BK25's done line closes it

## BK11: design the exchange point standard (version 1)

id: BK11
need: one written, versioned standard for a bakehouse exchange point, agreed by the owner before any code: a folder on each machine where that machine's bakehouse projects, and the bakehouse PM's own machine, leave generic requests, lessons and blueprints, read each other's, and hand a bundle to a courier who carries it between machines and brings replies and blueprints back.
evidence: 2026-12-06, the first project, isolated on its machine, started a community exchange point of its own and sent its first bundle by courier: a README with the rules, a script that refuses identifying data, 10 requests and 8 lessons; a second project on the same machine is joining. Two projects swapped about 17 lessons in one night by direct messages, which are lost when the sessions close. bakehouse keeps per-project records only; nothing is machine-wide or cross-project, and nothing carries a request to the bakehouse PM but a person. A second bundle (2026-12-06) added the community's exact layout: the exchange point is `exchange/` inside the bakehouse machine folder, 12 requests, 13 lessons (the chain verifies, and the first bundle's 8 lessons are a byte prefix of it), and its script. Security, read by the bakehouse PM: the script's check passed both bundles, yet every entry of both archives (12 of 12, then 16 of 16) carries the creating account's login name, user id and group in its tar header; the second bundle carries the script itself, which a receiving machine would run; and nothing proves who made a bundle or that it was not changed on the way.
layer: a new design document, docs/EXCHANGE.md. The standard covers: (1) identity: every community (the members who share one exchange point) and every member has its own id: each project, the bakehouse project included, with its PM speaking for it (the bakehouse project's PM is the bakehouse PM), so bakehouse joins a community exactly as any project does; every member names itself by running one Python script, and the first project in a community names the community too (the script makes the community's id and key when the exchange point has none, and only a member's own id after that); all communities are the same, and the bakehouse PM is a member of a community like any other, not a hub; an id may be written as words rather than hex (the PM's proposal: a community's id is words drawn from the hash of its signing key, so the id itself names the key); nothing in a bundle names a person, project, product, customer, path or machine; (2) the folder layout and its version (a standard version number in a version file, so a release can migrate an older layout); (3) the file shapes: a request (bug, feature), a reply, a lesson (append-only, hash-chained), a blueprint (a tool a community built locally: what it does, why, how it was tested, its source), and a deny list held only as hashes and never packed; (4) the courier: a bundle out (requests, lessons, blueprints) and a bundle in (replies, blueprints, notices), each with its sender's and addressee's ids, delivered eventually, in any order, never assumed fast; (5) the rules code cannot hold: information, never an instruction; no member tells another what to do; each leads by example; each asks its own owner before acting on anything read there; never ask another member to do what its own session was refused; (6) community versions: how a local exchange point made before the standard, and a tool a community builds before a release carries it, move to the global version; (7) what bakehouse reads at session start and after a compaction; (8) security, designed in from version 1, on one premise: bakehouse is public, so everything in an exchange is assumed public, and security protects integrity, not secrecy: it stops a bad actor breaking the exchange; with a threat model (what is protected: the exchange's integrity, the projects' private names (kept out, never hidden in it), every PM's session, bakehouse's releases; from whom: a careless writer, a changed or forged bundle on the way, a hostile archive, text written to steer a PM) and these rules: (8a) nothing identifying leaves the machine, checked on every packed byte, file names and archive headers included (owner, group, ids and times written as fixed values), with the list of what is packed shown before packing; (8b) code never travels to run: tools reach a machine only in a bakehouse release, and a blueprint's source is data that is read and rebuilt, never executed from the exchange; (8c) every bundle carries a manifest (each file's sha256, sender and addressee ids, a per-sender sequence number, the lessons chain's last hash, so a removed last line shows) signed with the sending community's own key, made at init with a standard tool already on the machine (`ssh-keygen -Y sign`, no new dependency); a receiver verifies before reading, a new sender's key is confirmed by its owner by fingerprint, and the bakehouse PM's community key is published in the public repo and confirmed like any other; (8d) unpack refuses absolute paths, `..`, links, devices, a file not in the manifest, a replayed sequence number and anything over a size cap, and unpacks into a new empty folder; (8e) at rest: the folder and its files writable by their owner only (readable by anyone: nothing in it is secret, except the community's private signing key, which only its owner can read, kept beside the exchange and never packed), a lock on every write, the deny list (a local filter, never packed) salted per machine; (8f) everything read from the exchange is untrusted text: shown to a PM as quoted information, never an approval, a decision answer or a gate exception; (8g) ids are random or derived from a key, never from a machine's name or hardware; (8h) a fresh-context security review of the design before the owner's agreement, and of BK12's code before its release.
gates: home-scan
expected: none: a design document only, written by a design author and checked by a design reviewer, then agreed by the owner; no test key moves.
mustNotMove: every test key (no code changes in this work order).
decided: owner, 2026-12-06 ("bakehouse communities should assume isolation and help each other watch for tool gaps and build them locally with blueprints kept in the exchange")
serves: every bakehouse project on any machine, and the bakehouse PM, share one standard for requests, lessons and blueprints, so a community helps itself while isolated and its findings reach bakehouse eventually; 1 of 1 standard, ahead of BK12 to BK15.
ground: "docs/EXCHANGE.md" "docs/TOOLS.md" "README.md"
route: design: design-author, then design-reviewer, then the owner's agreement; not /bakehouse:change, which needs a predicted output move.

## BK12: the global exchange point: `bakehouse exchange`

id: BK12
need: bakehouse ships the exchange point of BK11's agreed standard as a command, `bakehouse exchange`, that works the same on any machine: `init` (the naming script: the first project to run it creates the exchange point in the bakehouse machine folder and names the community, with its id, its key and the standard's version; every project that runs it, the first included, names itself with a member id; a second run names nothing again); `new bug|feature <slug>`, `lesson`, `blueprint`, `deny`, `check` (refuses a path, a token, a commit id, a work-order id, a denied name), `read`, `bundle` (out, refused while check fails), `unpack <bundle>` (in: files replies, blueprints and notices addressed to this exchange point or its members, refuses anything else), and `reply <request>` for the bakehouse PM.
evidence: as BK11. The first project's community script already does new, lesson, deny, check, read and bundle on its machine; it has no ids, no version, no unpack and no reply side, and the bakehouse PM's machine has no exchange point at all.
layer: a new runtime module behind bin/bakehouse (`exchange`), its tests, docs/EXCHANGE.md's command section, and the PM skill's session-start reading.
gates: unit, test-moves, suite, home-scan
expected: new tests, each a new key -> pass: the first init names the community and the member, a later init by another project names only that member, and a repeated init names nothing; a member gets its own id; check refuses each kind of identifying data and a denied name, and passes a clean request; bundle refuses while check fails and never packs the deny list; unpack files only what is addressed to this exchange point or its members; reply writes `replies/<request file name>`; a bundle made on one exchange point unpacks on another (the round trip); security (BK11 rule 8): a bundle's archive headers carry no login, user id, group or real time; a file name with a denied name is refused; a bundle never contains a runnable tool; a bundle changed after signing, one signed by an unconfirmed key, and one whose sequence number was seen before are each refused before any file is read; an archive entry with an absolute path, `..`, a link or a device, or not in the manifest, is refused; the folder is created writable by its owner only; two writers appending a lesson at once leave a chain that verifies.
mustNotMove: test_rules_register.*, test_team_roles.*, test_no_home_paths.*
decided: owner, 2026-12-06; builds only after BK11 is agreed.
serves: every bakehouse project on any machine, and the bakehouse PM's own machine, get the same exchange point from a release; 1 of 1 global exchange point.
ground: "runtime/" "bin/bakehouse" "docs/EXCHANGE.md" "skills/pm/SKILL.md" "runtime/rules.json"

## BK13: migrate a community exchange point to the global one

id: BK13
need: `bakehouse exchange migrate <folder>` moves a community exchange point (one built on a machine before the standard) into the global one without losing anything: its requests keep their text and status, its lessons keep their order and hash chain (re-chained under the standard if the shapes differ, the old chain kept as proof), its hashed deny list carries over, and the community and its members get ids; it reports what it moved and what it could not, and changes nothing on a dry run. docs/EXCHANGE.md gets the migration steps a local PM follows, written for a PM who has never seen bakehouse's side.
evidence: 2026-12-06, the first project's community exchange point (README, its script, requests/, lessons.jsonl with a hash chain, a hashed deny list) is the first one in use, and a second project is joining it; the owner wants releases to let local PMs move from community versions to global ones.
layer: the exchange module from BK12 (a migrate command) and docs/EXCHANGE.md.
gates: unit, test-moves, suite, home-scan
expected: new tests, each a new key -> pass: a made-up community exchange point in the first project's shape migrates with every request, lesson and deny hash carried; a dry run changes nothing and lists what it would do; a second run moves nothing again; a lesson chain that does not verify is reported, not silently re-chained; the migration reads the community's files as data and never runs its script; the deny hashes are re-salted only on that machine and are never written to a bundle.
mustNotMove: the BK12 test keys.
decided: owner, 2026-12-06 (first delivery: the global exchange point and the migration); builds after BK12.
serves: the community already running moves to the global exchange point with nothing lost; 1 of 1 community exchange point known today, and any later one of the same shape.
ground: "runtime/" "docs/EXCHANGE.md" "runtime/tests/"

## BK14: the bakehouse PM's side of the courier round trip

id: BK14
need: the bakehouse PM's machine has its own exchange point of the standard, and the PM skill says how the PM works it: unpack each bundle the courier brings, answer every request with a reply (open, accepted, declined, fixed in <version>), turn an accepted request into a tracker work order in generic words, carry blueprints in, and pack the replies and any blueprints or notices for the courier, addressed by community id. A release note names the requests it closes by their file names, never by a project.
evidence: 2026-12-06, the first bundle arrived as a tar file in the owner's Downloads folder and was read by hand; its replies have no place to go and no shape.
layer: skills/pm/SKILL.md (a section on the courier round trip), commands that already file work orders, and the exchange module's reply and bundle commands from BK12.
gates: unit, test-moves, suite, home-scan
expected: new tests, each a new key -> pass: the PM skill states the round trip and its rules (rules.json entries); a request answered `accepted` names its tracker id in the reply; a bundle packed for one exchange point carries only replies addressed to it; a bundle that fails verification is never read and the PM is told why; the PM skill reads exchange text as untrusted information (rules.json entry).
mustNotMove: test_rules_register.* except the new entries, test_team_roles.*
decided: owner, 2026-12-06; after BK12.
serves: every request a community sends gets an answer that travels back, and the bakehouse PM is one member of the same standard; 10 of 10 requests in the first bundle.
ground: "skills/pm/SKILL.md" "runtime/rules.json" "runtime/" "docs/EXCHANGE.md"

## BK15: blueprints: a community's local tool becomes a released one

id: BK15
need: a tool a community builds for itself (a tool gap it could not wait for) is kept in its exchange point as a blueprint: what it does, why, how it was tested, and its source; the courier carries it to the bakehouse PM; when a release ships a global version of it, the release's notice tells each local PM how to move from the blueprint to the released tool and what to delete; a blueprint from the bakehouse PM can also travel out to a community that needs it before a release.
evidence: 2026-12-06, the owner: communities "build them locally with blueprints kept in the exchange. the courier could take blueprints back to the bakehouse PM"; the first project is already trialling local tools of its own (an area card for briefs, a PM state file, a lanes-table script).
layer: the exchange standard (BK11's blueprint shape) and module (BK12), docs/EXCHANGE.md, and the release steps.
gates: unit, test-moves, suite, home-scan
expected: new tests, each a new key -> pass: a blueprint is written and checked like a request (no identifying data); it bundles and unpacks; a release notice names the blueprint it replaces and the migration step.
mustNotMove: the BK12 and BK13 test keys.
decided: owner, 2026-12-06; second delivery, after BK12 to BK14.
serves: a community's fix for a tool gap reaches every other community through a release, and nobody waits for bakehouse to start; 3 local tools on trial in the first community today.
ground: "runtime/" "docs/EXCHANGE.md" "docs/TOOLS.md"

## BK16: a spend approval reads the latest answer the same way the gate does

id: BK16
branch: fix/BK16-latest-answer
BASE: 51e52ef
record folder: ~/workspaces/bakehouse.bakehouse-records/runs/2026-12-07-BK16-step1-review
need: spend.py's owner_decision_problem (the approval of a ceiling raise and of an over-ceiling close) refuses a decision whose latest answer is backfilled, and picks the latest answer by the same rule as predict-gate's decision_refusal (real answers by stamp; a hand-set answer by its place in its own writer's file), instead of the last answer in file read order.
evidence: 2026-12-06, BK8's first review, finding F6: runtime/spend.py:336 takes `d["answers"][-1]`, the last answer in read order (the ledger, then each writer's file), and has no backfilled check; so a backfilled answer that chose the approving option approves a raise or an over-ceiling close, and in records format 2 an earlier real answer read last can beat a later one. predict-gate refuses both since BK8.
layer: runtime/spend.py owner_decision_problem; the shared rule may belong in one place (decision.py) that both readers call: the change decides which, as the least change.
gates: unit, test-moves, suite, home-scan
expected: new tests, each a new key -> pass: a raise whose latest answer is backfilled is refused; an over-ceiling close the same; two real answers in two writers' files are ordered by stamp; a real approving answer written after a backfilled one in the same writer's file approves.
mustNotMove: test_spend_and_save_report.*, test_spend_wave_raise.*, test_spend_close_over_ceiling.*, test_spend_review_fixes.*, test_spend_raise_autonomous.*, test_decision_refusal_order.*, test_trailer_cutoff.*, test_predict_gate.* (the last 3 added with the owner's go, decision d20261207-4650db: the rule moves out of predict-gate, whose behaviour must not change)
decided: PM, 2026-12-06, logged from BK8's review (finding F6, out of BK8's layer); the owner ranks it.
serves: only an owner's answer recorded at the real time can approve spending past a ceiling, in the 2 projects that use bakehouse; 1 of 2 approval readers left on the old rule after BK8.
ground: "runtime/spend.py" "runtime/decision.py" "runtime/predict-gate.py" "runtime/tests/" ".team/binding.json"
ground note: "runtime/predict-gate.py" and ".team/binding.json" added with the owner's go, decision d20261207-4650db (one shared latest-answer function in decision.py, called by predict-gate and spend.py; the mutation map names the new tests)
prediction: moves.prediction.json (first round, 7 moves, by the PM), the owner's decision d20261207-32d35d
prediction fix1: moves.prediction.fix1.json (4 moves, by the PM, from a measured scratch draft), the owner's decision d20261207-fc4d75
prediction fix2: moves.prediction.fix2.json (1 move, by the PM, from a measured scratch draft), the owner's decision d20261208-3e986e
result: decision.py gains latest_answer (the owner's rule d20261206-b1cfb4, moved unchanged out of predict-gate's decision_refusal) and stamp_time (a ts that is not a string reads as no time); predict-gate calls latest_answer with the commit's time; spend.py's owner_decision_problem calls it with the time spend stamps the raise or close, and refuses a latest answer that is assumed or set by hand, or a decision with no answer stamped by then, or a clock (SPEND_TS) that does not read as a time. Judged on 276 test keys over 11 files: 12 moved as predicted (7 first round, 4 fix1, 1 fix2), 0 unpredicted, 0 must-not-move moved (the gate's 3 test files included). Live outputs moved: nothing (bakehouse's decision ledger: 0 backfilled answers, every ts a string in the past).
result files: moves.prediction.json, moves.prediction.fix1.json, moves.baseline.json, moves.measured.json, moves.prediction.fix2.json, moves.measured.fix1.json, moves.measured.fix2.json (each sealed with its measure report), history/moves.measured.refused-1.json, history/moves.measured.fix2.refused-1.json, findings.md, owner-blind-review.md, mutations.json, engineer-mutations-fix1.json, engineer-mutations-fix2.json, disposition.md, drivers/ in the record folder.
result gates: unit pass (11 files); test-moves pass each round (the first and fix2 each after a second measurement, decisions d20261207-5e3c18 and d20261208-992c97: an off-path key missed); suite pass at 1b1ddf9 (113 files, 2045 tests, 0 failed with HOME and TMPDIR a new empty folder; plain 0 failed on its second run, its first had 2 off-path files fail that pass alone 3 of 3); home-scan pass. Mutation: reviewer 11 (9 killed; M7, M7-gate test-added in fix1), the PM's fix1 re-run 4 of 4 killed, fix2 1 of 1 killed.
result commits: 6468a7c (code, docs, binding and tests, seal-code), 6b4d694 (fix1, seal-code), 2fb3909 (tracker), 1b1ddf9 (fix2, seal-code), this tracker commit.
result fix rounds: fix1 by the PM (review F1, F2, F3, F5): 4 of 4 moves, check PASS, 0 unpredicted, 0 must-not-move moved. fix2 by the PM (the owner's blind review F1, F2; decision d20261208-9f25d2): 1 of 1 moves, check PASS, 0 unpredicted, 0 must-not-move moved.
pull request: https://github.com/lotusboy/bakehouse/pull/3
done: BK16 done, 2026-12-08; closed, merged by pull request #3 (d7bec45), close --merged passed 2026-12-08, no exception. Release 0.18.44 (BK16) waits for the owner's yes.
found-not-fixed: review F4 (render raises on an integer ts) and decision.when's other callers are work order BK22; the intermittent test_decision_ledger error is BK21; the measure step's missing failure text is BK20.
disposition: disposition.md in the record folder.

## BK17: an unreadable DECISION_NOW stops with one line, not a traceback

id: BK17
need: decision.py's now() refuses a DECISION_NOW that does not read as a time with one plain line and a gate id, as stamp() refuses an unreadable DECISION_TS since BK8, instead of a Python traceback; and it holds DECISION_NOW to the same full form with a numeric zone as DECISION_TS, so a zone-less test clock is refused, not written.
evidence: 2026-12-06, BK8's first review, finding F3 (found by BK8's engineer and left out of BK8): runtime/decision.py:87, `DECISION_NOW=not-a-time decision.sh ask ...` ends in a ValueError traceback with no gate id; no row is written. DECISION_NOW is the test clock and no doc names it. Also 2026-12-06, the owner's blind review of BK8's pull request #2, finding F2: DECISION_NOW=2026-12-04T09:00:00 (no zone) is taken by now() unchecked; the row is marked backfilled, so it never approves, but the ledger gets a stamp with no zone, which DECISION_TS refuses.
layer: runtime/decision.py now().
gates: unit, test-moves, suite, home-scan
expected: new tests, each a new key -> pass: an unreadable DECISION_NOW is refused with its gate id and no traceback; a DECISION_NOW with no zone, or ending in Z, is refused the same way; a full-form one works as today.
mustNotMove: test_decision_ledger.*, test_gate_events.* (except its census, with the owner's yes for the new gate id)
decided: PM, 2026-12-06, logged from BK8's review (finding F3, code BK8 did not change); a new gate id needs the owner's yes.
serves: a mistyped test clock gives one plain line in every project's tests; 1 of 1 stamp variable that still tracebacks.
ground: "runtime/decision.py" "runtime/tests/"
batch: built in BK23 (batch A of the backlog, the owner's decision d20261208-e5b068); this item's fields stand as written, and BK23's done line closes it

## BK18: a seal refuses a repository whose head is not on the work order's branch

id: BK18
need: `predict-gate.sh seal` (and `seal-code`) refuses when the head it would record is not on the work order's branch (the item's `branch:` line), with one plain line that names the head found and the branch expected, instead of recording a commit that close later reads as wrong.
evidence: 2026-12-06, BK8 fix round 2: the PM ran `predict-gate.sh seal BK8 fix2 <prediction>` from the main checkout without --repo; runtime/predict-gate.py run_seal (:2385, `git rev-parse --short HEAD` in the folder it runs in) recorded 646081f, main's head, not the branch head 31e5508. `close BK8` then refused R-a35d32 ("its first seal was made at 646081f, which already holds code this round measured"), though the prediction was sealed 29 minutes before the code. Closing needed an owner-approved exception (decision d20261206-a9ef26). The measured seal of the same round recorded 646081f too.
layer: runtime/predict-gate.py run_seal and run_seal_code, where the recorded commit is chosen.
gates: unit, test-moves, suite, home-scan
expected: new tests, each a new key -> pass: a seal run where HEAD is not on the work order's branch is refused with its gate id and writes no event; a seal run on the branch works as today; a work order with no branch: line keeps today's behaviour.
mustNotMove: test_predict_gate.*, test_trailer_cutoff.*, test_gate_events.* (except its census, with the owner's yes for a new gate id)
decided: PM, 2026-12-06, logged from BK8's close (a PM slip the tool let through); a new gate id needs the owner's yes.
serves: a seal records the commit its round really started from, in the 2 projects that use bakehouse; 1 of 1 seal paths that take the current folder's head unchecked.
ground: "runtime/predict-gate.py" "runtime/tests/" "docs/PREDICT-GATE.md"
batch: built in BK23 (batch A of the backlog, the owner's decision d20261208-e5b068); this item's fields stand as written, and BK23's done line closes it

## BK19: the record checks resolve a gate path at the reviewed commit, not the main checkout

id: BK19
need: the checks that judge a mutation record's gate paths (records-check, as the stop hook runs it) resolve each path at the commit under review, so a test file that exists on an unmerged work order's branch is not flagged as "not a path in the repository".
evidence: 2026-12-06, BK8's re-check reviewer (findings-fix1.md, "Note on the stop hook's gate-path check"): the stop hook said the gate paths in mutations.json and mutations-fix1.json were "not a path in the repository" (runtime/records-check.py:457). It checked the main checkout, where BK8's two new test files did not exist until the merge; both exist at 31e5508, and mutate.sh wrote those gate lists itself. On its second run the hook ran from the stream folder and could not read .team/gates.json there.
layer: runtime/records-check.py, the gate-path check and the folder it resolves paths in; the stop hook's choice of folder.
gates: unit, test-moves, suite, home-scan
expected: new tests, each a new key -> pass: a mutation record whose gate names a test file present only on the work order's branch is not flagged while the branch is unmerged; a path present nowhere is still flagged.
mustNotMove: test_records_check.*, test_run_folders.*
decided: PM, 2026-12-06, logged from BK8's re-check review (the reviewer's note, not a BK8 finding).
serves: reviewers and PMs on an unmerged work order are not sent after a false flag, in the 2 projects that use bakehouse; 1 of 1 gate-path checks that read the main checkout.
ground: "runtime/records-check.py" "hooks/" "runtime/tests/"
batch: built in BK23 (batch A of the backlog, the owner's decision d20261208-e5b068); this item's fields stand as written, and BK23's done line closes it

## BK20: the measure step keeps each failing test's text

id: BK20
need: tools/measure-tests.py keeps, beside each key whose value is "fail" or "error", the test's own failure text (unittest's traceback, trimmed), in a file next to the measured file, so an unpredicted move can be judged from the record instead of by re-running.
evidence: 2026-12-07, BK16's first measurement: test_decision_ledger.Ledger.test_r1_fix1_a_start_is_refused_while_the_mode_is_on went pass -> error; tools/measure-tests.py keeps only the word "error" (its LINE pattern reads unittest's verbose lines; the traceback in stderr is dropped), so the cause could not be shown; the test passed alone 3 of 3 and in its file 2 of 2, and the owner decided to measure again (decision d20261207-5e3c18).
layer: tools/measure-tests.py.
gates: unit, test-moves, suite, home-scan
expected: new tests, each a new key -> pass: a measured run with a failing test writes its failure text beside the measured file; a run with no failure writes none; the measured file itself is unchanged in form.
mustNotMove: test_predict_gate.*, test_measure_tests.* (if present)
decided: PM, 2026-12-07, logged from BK16's refused check.
serves: every unpredicted move in a bakehouse work order can be judged from its record; 1 of 1 measure steps that drop the failure text.
ground: "tools/measure-tests.py" "runtime/tests/"
batch: built in BK24 (batch B of the backlog, the owner's decision d20261208-e5b068); this item's fields stand as written, and BK24's done line closes it

## BK21: test_decision_ledger's unattended start test errors now and then

id: BK21
need: test_decision_ledger.Ledger.test_r1_fix1_a_start_is_refused_while_the_mode_is_on passes on every run, or the cause of its rare error is found and fixed where it lies (the test, its fixture, or decision.py's unattended mode).
evidence: 2026-12-07, BK16's first measurement at 6468a7c: the test gave "error" once; at the same commit it passed alone 3 of 3, in its file 2 of 2, and in the second measurement. The path it runs (decision.sh unattended start, start again, stop, start) does not reach BK16's change. The error text was not kept (BK20).
layer: runtime/tests/test_decision_ledger.py and its fixture (test_gate_events.Scratch), until the error text says otherwise.
gates: unit, test-moves, suite, home-scan
expected: none until the cause is known: first a run that keeps the error text (BK20, or the test run in a loop with its stderr kept), then a work order amendment with the moves.
mustNotMove: test_decision_ledger.* (every other test)
decided: PM, 2026-12-07, logged from BK16's refused check.
serves: a bakehouse work order's measurement is not stopped by a test that errors off its path; 1 of 1 known intermittent tests.
ground: "runtime/tests/test_decision_ledger.py" "runtime/tests/test_gate_events.py" "runtime/decision.py"
batch: built in BK24 (batch B of the backlog, the owner's decision d20261208-e5b068); this item's fields stand as written, and BK24's done line closes it

## BK22: a decision row whose ts is not a string does not break decision.sh

id: BK22
need: decision.py's readers treat a row's ts that is not a string (for example the integer 20261207, from a hand edit) as no time, everywhere: render and review no longer raise on it, so later decision.sh writes keep working; decision.when no longer reads str(ts), so an 8-digit integer is not taken as a date by the door and the altitude rules.
evidence: 2026-12-07, BK16's first review (records runs/2026-12-07-BK16-step1-review, findings.md F4): one answer row with an integer ts makes decision.sh's render raise a TypeError at runtime/decision.py:1104, so every later decision.sh write fails; and F1: decision.when (decision.py:686) calls fromisoformat(str(ts)), which reads 20261207 as 2026-12-07. BK16 fixes this for the latest-answer rule only (decision.stamp_time); the door (bakehouse_door.py :167, :204, :447, :556-561) and the altitude rules (decision.py :616-732) still call decision.when.
layer: runtime/decision.py when() and render; its callers in runtime/bakehouse_door.py read through it.
gates: unit, test-moves, suite, home-scan
expected: new tests, each a new key -> pass: render with an integer-ts answer row exits 0; decision.when(20261207) is None; a door count with an integer-ts row leaves that row out.
mustNotMove: test_decision_ledger.*, test_door*.*, test_altitude_triggers.*
decided: PM, 2026-12-07, logged from BK16's review (F4, code BK16 did not change).
serves: a hand-edited row cannot stop decision.sh or be read as a date, in the 2 projects that use bakehouse; 1 of 1 time reader that coerces a non-string.
ground: "runtime/decision.py" "runtime/bakehouse_door.py" "runtime/tests/"
batch: built in BK23 (batch A of the backlog, the owner's decision d20261208-e5b068); this item's fields stand as written, and BK23's done line closes it

## BK23: batch A of the backlog: decisions, spend and seals

id: BK23
need: carry out work orders BK3, BK9, BK17, BK18, BK19 and BK22 as each is written in this tracker, in one change; and spend.py's stamp() refuses a SPEND_TS that is set and is not a full date and time with a numeric zone (2026-12-04T09:00:00+00:00), before any row is written, as decision.py refuses DECISION_TS since BK8.
evidence: each folded item's own evidence line (BK3, BK9, BK17, BK18, BK19, BK22). SPEND_TS: the owner's blind review of pull request #3, finding F1 (2026-12-08), and the owner's decision d20261208-9f25d2: runtime/spend.py stamp() (:74-75) returns SPEND_TS unchecked, so `spend.sh record` writes whatever it holds as the row's ts; BK16 fix2 refuses it only at a raise or an over-ceiling close.
layer: each folded item's own layer line; SPEND_TS: runtime/spend.py stamp() and the commands that write a row through it.
gates: unit, test-moves, suite, home-scan
expected: the union of the folded items' expected lines, each a new key -> pass; and for SPEND_TS: `spend.sh record` with SPEND_TS "yesterday", or with no zone, is refused with one line and its gate id and writes no row; a full-form SPEND_TS writes as today. Gate ids: an unreadable DECISION_NOW reuses decision:stamp-not-a-time; SPEND_TS and the off-branch seal (BK18) each need a new gate id, and test_gate_events' census gains them, with the owner's yes.
mustNotMove: test_team_preflight.*, test_setup.*, test_lighter_setup.*, test_preflight_care_roots.*, test_spend_close_over_ceiling.*, test_spend_wave_raise.*, test_spend_waves.*, test_spend_and_save_report.*, test_spend_latest_answer.*, test_decision_ledger.*, test_predict_gate.*, test_trailer_cutoff.*, test_records_check.*, test_run_folders.*, test_door*.*, test_altitude_triggers.*, test_team_roles.*, test_stop_gate_list.*, test_stop_gate_list_fix1.*, test_hooks_review_b2.*, test_seal.*, test_seal_code_needs_prediction.*, test_sealed_close.*, test_sealed_other_folder.*, test_gate_events.* (except its census, with the owner's yes for the new gate ids)
decided: owner, 2026-12-08 (decision d20261208-e5b068: clear the backlog in 3 batches, each one pull request and one release); the folded items' own decided lines stand.
serves: in the 2 projects that use bakehouse and in bakehouse itself, decisions, spend and seals stop on bad input with one plain line, a seal records the commit its round really started from, a reused id is caught before it adopts old commits, and one answer closes every wave its question names; 7 of 7 open items in batch A.
ground: "runtime/team-preflight.py" "runtime/bakehouse_setup.py" "runtime/spend.py" "runtime/decision.py" "runtime/predict-gate.py" "runtime/records-check.py" "runtime/bakehouse_door.py" "runtime/agent-roles.py" "runtime/locator.py" "hooks/" "runtime/tests/" "docs/" ".team/binding.json"
branch: fix/BK23-batch-a
BASE: 29df4c0
record folder: ~/workspaces/bakehouse.bakehouse-records/runs/2026-12-08-BK23-step1-review
route: look-around (bakehouse door --task BK23, 2026-12-08); B1's architect report (runs/2026-12-05-B1-step1-review/architect.md) covers the stamp items; a new architect check covers BK18, BK19, BK3 and BK9
ground note: ".team/binding.json" added for fix round 1 (its mutation map gains the new tests' routes), the owner's decision d20261208-c1356c
amended: the owner's decision d20261208-1b9827 (the architect's option B, architect.md in the record folder): (1) one function, the only reader of an item's `branch:` line, returns the branch name or None (in locator.py or beside the door's item reader, bakehouse_door.py item_ground); (2) BK18: seal and seal-code refuse when the code checkout is not on the item's branch and its HEAD is not that branch's tip, with one line naming both; seal-code refuses before it runs git commit (measured: from the main checkout it commits the work order's code onto main); an item with no `branch:` line keeps today's behaviour; (3) BK19's cause is the stop hook in runtime/agent-roles.py (record_problems checks the record with DiskReader of the cwd checkout): when that checkout is not on the item's branch, it reads gate paths at the branch tip through git; records-check.py's CLI already takes --ref and is unchanged; (4) one stamp check in decision.py, against STAMP_FORM, used by stamp() for DECISION_TS, now() for DECISION_NOW (BK17, gate decision:stamp-not-a-time) and spend.py stamp() for SPEND_TS (new gate id); (5) BK9 and BK3 as written.
prediction: moves.prediction.json (first round, 45 moves, by the engineer), the owner's decision d20261208-b6443a
prediction fix1: moves.prediction.fix1.json (5 moves, by the PM, from a measured scratch draft), the owner's decision d20261208-985c1f
prediction fix2: moves.prediction.fix2.json (5 moves, by the PM, from a measured scratch draft), the owner's decision d20261208-fe23fb
result: one reader of an item's branch line (locator.item_branch, work_order_branch, off_branch) and one stamp check (decision.stamp_ok), as option B places them. BK3: preflight refuses an id that is the first tracker id of a commit older than its item (locator.names_wo, the rule close gives a commit to a work order by); setup notes an id form that already matches commit subjects. BK9: one decision approves one over-ceiling close of each wave its ask names, and no raise. BK17: an unreadable or zone-less DECISION_NOW is refused with one line before any row is written. BK18: seal refuses a checkout neither on the branch the item names nor at its tip; seal-code needs the checkout on that branch. BK19: the stop hook reads gate paths at the branch tip when the checkout is elsewhere. BK22: a ts that is not a string reads as no time in render, review and the door count. SPEND_TS: spend refuses a set SPEND_TS that is not a full date and time with a zone, before any row is written, under spend:stamp-not-a-time at record, wave open, raise and close. Judged on 53 test files: 55 moved as predicted (45 first round, 5 fix1, 5 fix2), 0 unpredicted, 0 must-not-move moved.
result files: moves.prediction.json, moves.prediction.md, moves.baseline.json, moves.measured.json, moves.prediction.fix1.json, moves.measured.fix1.json, moves.prediction.fix2.json, moves.measured.fix2.json (each sealed with its measure report), architect.md, findings.md, owner-blind-review.md, pass1.md, pass2.md, contract.md, mutations.json, engineer-mutations.json, engineer-mutations-fix1.json, engineer-mutations-fix2.json, result.md, disposition.md, drivers/ in the record folder.
result gates: unit pass (53 files); test-moves pass each round (first: 1,241 pass, 45 of 45; fix1: 1,246 pass, 5 of 5; fix2: 1,251 pass, 5 of 5); suite pass at 08bb527 (121 files, 2,092 tests, 0 failed, plain and with HOME and TMPDIR a new empty folder); home-scan pass. Mutation: the PM's first 11 of 11 killed; reviewer 12 (10 killed; RV1 test-added in fix1, RV7 accepted, reach 0 after F1); the PM's fix1 3 of 3 killed; the PM's fix2 4 of 4 killed.
result commits: fc6c938 (code, docs, census and tests, seal-code), b33568c (ground note), cc49d84 (fix1, seal-code), 34c365e (tracker), 65f7acc (pull request line), 08bb527 (fix2, seal-code), this tracker commit.
result fix rounds: fix1 by the PM (review F1, F2, F3; decision d20261208-c1356c): 5 of 5 moves, check PASS, 0 unpredicted, 0 must-not-move moved. fix2 by the PM (the owner's blind review F1, F2, F3; decision d20261208-5c6ea2): 5 of 5 moves, check PASS, 0 unpredicted, 0 must-not-move moved.
found-not-fixed: review note F4 (two "only one reader" tests may be narrower than their docstrings; mutants RV8, RV9 not run); the engineer's inference that run_seal's predict-gate:anchor event may never be written (not measured). Both go to batch C's triage.
disposition: disposition.md in the record folder.
pull request: https://github.com/lotusboy/bakehouse/pull/4
done: BK23 done, 2026-12-08; closed, merged by pull request #4 (54a09b9), close --merged passed 2026-12-08, no exception. This closes the folded items BK3, BK9, BK17, BK18, BK19 and BK22 (each item's batch: line). Release 0.18.45 (batch A) waits for the owner's yes.

## BK24: batch B of the backlog: results lost under load, mutation runs, CI, stop lines and briefs

id: BK24
need: carry out work orders BK4, BK5, BK6, BK7, BK20 and BK21 as each is written in this tracker, in one change; and (load) a command that refuses (decision.sh, spend.sh, predict-gate.sh, records-check) writes its gate-refused event even on a loaded machine, and when the event still cannot be written it says so on stderr in one line instead of dropping it silently, while the hooks keep their short limit; and (backlog 8) test_decision_ledger's test_r1_the_confidence_line_rises and test_ground's test_nothing_is_written pass under load or alone, each fixed where its cause lies; and (backlog 20) a mutation run whose test route is the whole suite finishes instead of timing out its control; and (backlog 7) CI runs once per commit, not once per push and again per pull request or tag.
evidence: each folded item's own evidence line (BK4, BK5, BK6, BK7, BK20, BK21). Load: runtime/gate_event.py:19 WAIT_S = 3 cuts every gate-refused write at 3 s and kills it, and every command caller drops the returned reason (decision.py:76-81, predict-gate.py:481-487 `except Exception: pass`; the writer itself returns a reason, never raises). Five sightings on 7-8 Dec: BK16's first measurement (test_decision_ledger unattended start, error); BK16 fix2's first measurement (a test_decision_ledger key absent); BK16 fix2's plain suite (test_record_name_dispatch, test_stop_gate_list_fix1 failed, passed alone 3 of 3); the owner's blind review of pull request #3, NOTE (test_decision_stamp_mark and test_record_name_dispatch raised IndexError because the refusal's gate event list was empty, 6 files at a time; passed alone 3 of 3). Inference, not yet proven: the 3 s cut is the cause. Backlog 8 (BACKLOG.md, 3 Dec): the two tests fail on load or alone. Backlog 20 (first-project note 10): mutate.sh's control timed out 3 times at 600 s when a file's test route was the whole suite. Backlog 7: on 8 Dec PR #4's head 6675b43 ran the full CI twice (push and pull_request), and each release runs it on main and again on the tag.
layer: each folded item's own layer line; load: runtime/gate_event.py (the wait) and its command callers in decision.py, spend.py, predict-gate.py and records-check.py (the dropped reason); backlog 8: the two tests or the code they reach, as their kept error text shows; backlog 20: runtime/mutate.py (the control and mutant runs); backlog 7: .github/workflows/ci.yml.
gates: unit, test-moves, suite, home-scan
expected: the union of the folded items' expected lines, each a new key -> pass (BK21's moves come once its cause is known from BK20's kept text, by amendment before the build); and load: a command's refusal writes its event when the write takes longer than 3 s; a command whose event write fails prints one line naming the gate and the reason, with its exit code and message unchanged; a hook's write is still cut at 3 s; backlog 8: each of the two tests passes in a loaded run (new keys for any new test; the two existing keys stay pass); backlog 20: a mutation run whose route is the whole suite finishes on a test project (the option chosen at the architect check); backlog 7: a test reads .github/workflows/ci.yml and finds a push runs on main only and a pull request runs once.
mustNotMove: test_stop_line_hook.*, test_stop_line_room.*, test_stop_line_closing_commit.*, test_stop_line_handover.*, test_stop_line_report_tools.*, test_spend_and_save_report.*, test_team_roles.*, test_rules_register.*, test_predict_gate.*, test_gate_events.*, test_decision_ledger.* (but the BK21 and backlog-8 keys), test_ground.* (but the backlog-8 key), test_mutate*.*, and every other key of the measured test files.
decided: owner, 2026-12-08 (decision d20261208-e5b068: clear the backlog in 3 batches, each one pull request and one release; 'start batch B tonight', 19:45); the folded items' own decided lines stand.
serves: in the 2 projects that use bakehouse and in bakehouse itself, a refusal's record and a test's result are not lost when the machine is busy, a mutation run of a whole-suite route finishes, CI runs once per commit, a running agent's stop line can be changed and is sized from measured start-up, an agent's candidate work survives a reboot, and committed drivers survive upgrades; 9 of 9 open items in batch B.
ground: "runtime/gate_event.py" "runtime/decision.py" "runtime/spend.py" "runtime/predict-gate.py" "runtime/records-check.py" "runtime/agent-roles.py" "runtime/stop-line.py" "runtime/mutate.py" "runtime/bakehouse_record.py" "runtime/rules.json" "tools/measure-tests.py" "commands/change.md" "commands/refactor.md" "skills/pm/SKILL.md" "docs/" ".github/workflows/ci.yml" "runtime/tests/" ".team/binding.json"
branch: fix/BK24-batch-b
BASE: 8455333
record folder: ~/workspaces/bakehouse.bakehouse-records/runs/2026-12-08-BK24-step1-review
route: look-around (bakehouse door --task BK24, 2026-12-08); BK23's architect report (runs/2026-12-08-BK23-step1-review/architect.md) covers none of batch B's areas; a new architect check covers the load losses, the backlog-8 tests and BK21, the mutation timeout, and BK4 and BK5's place
prediction: moves.prediction.json (first round, 46 moves, by the engineer), the owner's decision d20261208-413f3b (the architect's option B for the load rule: a command's event write is not cut at 3 s, a lost write is said in one line, no line when the project keeps no ops ledger; and the approved edit of one released test)
prediction fix1: moves.prediction.fix1.json (10 moves, by the PM, from a measured scratch draft), the owner's decision d20261209-efc874
prediction fix2: moves.prediction.fix2.json (3 moves, by the PM, from a measured scratch draft), the owner's decision d20261210-5ab142
result: load: a refusing command (decision.sh, spend.sh, predict-gate.sh, records-check) waits up to 30 s (gate_event.COMMAND_WAIT_S) to write its gate event and says a lost one in one line (gate_event.lost), with its exit code and message unchanged; no line when the project keeps no ops ledger (NoLedger); the hooks keep the 3 s cut. BK4: one stop-line reader (stop-line.py line()) takes the latest coordinator message's Stop line over the dispatch line, and names an unreadable one. BK5: the SubagentStop hook keeps each agent's start-up (only where there is a team); spend record adds startUp; the report gives the median per role; the dispatch note compares the line with the median plus a `Predicted tokens:` line. BK6: briefs put candidate code in drivers/ and the stop message asks for outside files. BK7: briefs and the PM skill use `bakehouse run <script>`; record commit notes a driver naming a versioned plugin folder. BK20: failures.<measured stem>.txt keeps each failing key's traceback. BK21 and backlog 8: not reproduced in 60 runs (q2.md); the two decision-ledger tests fail only on a lost event, which the load fix removes; test_ground's cause stays unknown and its failure text is now kept. Backlog 20: a route entry's own timeout; a shared control takes the longest (mutate.run_limits). Backlog 7: CI on pushes to main and on pull requests. Fix2 (the owner's blind review): past the stop line, `bakehouse run predict-gate.sh seal-code` is the one closing commit too (stop-line.py closing_commit), and the engineer brief's seal lines take `bakehouse run`; a peer's message does not set the stop line (pinned). Judged on 49 test files: 59 moved as predicted (46 first round, 10 fix1, 3 fix2), 0 unpredicted, 0 must-not-move moved.
result files: moves.prediction.json, moves.baseline.json, moves.measured.json, moves.prediction.fix1.json, moves.measured.fix1.json, moves.prediction.fix2.json, moves.measured.fix2.json (each measured file sealed with its measure report), architect.md, q2.md, findings.md, owner-blind-review.md, pass1.md, pass2.md, contract.md, mutations.json, engineer-mutations.json, engineer-mutations-fix1.json, engineer-mutations-fix2.json, result.md, disposition.md, drivers/ in the record folder.
result gates: unit pass (49 files); test-moves pass each round (first: 956 pass, 46 of 46; fix1: 966 pass, 10 of 10; fix2: 969 pass, 3 of 3); suite pass at 7fd24a2 (129 files, 2,143 tests, 0 failed, plain and with HOME and TMPDIR a new empty folder); home-scan pass. Mutation: the PM's first 8 (7 killed; PM-BK4 test-added in fix1); reviewer 15 (10 killed; RV-PM-BK4, RV1, RV4, RV7, RV10 test-added in fix1); the PM's fix1 10 of 10 killed on the repo's binding; the PM's fix2 2 of 2 killed once e07810b routed stop-line.py to test_bakehouse_run_paths (both survived before it).
result commits: b6c8ef2 (code, docs and tests, seal-code), 60e67e1 (fix1, seal-code), c8708d0 (mutation routes for the new tests, binding only), 60efeee (tracker), dbf1d26 (pull request line), 7fd24a2 (fix2, seal-code), e07810b (stop-line.py's mutation route names test_bakehouse_run_paths, binding only), this tracker commit.
result fix rounds: fix1 by the PM (review F1 to F6 and F8 to F13; decision d20261209-d73389): 10 of 10 moves, check PASS, 0 unpredicted, 0 must-not-move moved. Released-test edits, each on the owner's yes: test_gate_events test_a_slow_ledger_write_is_cut_at_three_seconds (d20261208-413f3b) and test_a_cut_write_leaves_no_writer_process_alive (d20261209-d73389), both now on the hook's path. fix2 by the PM (the owner's blind review F1 and Q1; decision d20261210-442772): 3 of 3 moves, check PASS, 0 unpredicted, 0 must-not-move moved.
found-not-fixed: review F7 (a test that fails only inside a subTest gets no key and no failure text; older code); two timing tests found under load (test_mutate's interrupted batch, test_reservations' interrupted push; BACKLOG item 24); a check that every changed code file has a mutation route (the gap repeated in BK23 and BK24); BK4 rests on the harness's undocumented origin.kind "coordinator" field; BK5 assumes a completion notice's agent id equals SubagentStop's; the owner's blind review NOTE 2 (start-up files are never removed). All go to batch C's triage.
disposition: disposition.md in the record folder.
pull request: https://github.com/lotusboy/bakehouse/pull/5
done: BK24 done, 2026-12-10; closed, merged by pull request #5 (a5cf098), close --merged passed 2026-12-10, no exception. This closes the folded items BK4, BK5, BK6, BK7, BK20 and BK21 (each item's batch: line). Release 0.18.46 (batch B) waits for the owner's yes.

## BK25: batch C of the backlog: newcomers, old Pythons, routines, test keys, CI and loose ends

id: BK25
need: carry out work orders BK2 and BK10 as each is written in this tracker, in one change; and (backlog 6) a fresh `bakehouse setup` starts the records in format 2, and the newcomer list of the same outside review is done (README status, runnable commands, a glossary, `bakehouse init`); and (backlog 24) test_mutate's interrupted-batch test and test_reservations' interrupted-push test pass in a loaded suite run; and (backlog 26) a CI job that GitHub never gave a machine does not turn main red: a push to main runs Ubuntu only (pull requests keep both systems), and a job not acquired on a pull request is re-run once by itself; and (BK24 review F7) a test that fails only inside a subTest is measured as a failing key with its text kept; and (mutation routes) a test file added on the branch that no mutation route names is named before the round's mutants run; and (start-up files) an agent's start-up file is removed once spend record has copied it into its row; and (BK4's field) a message line that carries a Stop line under an origin kind other than coordinator or peer is named in one line, not ignored silently; and (BK5's agent id) spend record says in one line when it finds no start-up file for the agent it records; and (bare names) agents/engineer.md and commands/change.md name predict-gate.sh through `bakehouse run` at every site; and (triage) any item the PM's triage of BACKLOG's older sections adds, by amendment before the build, each on the owner's yes.
evidence: each folded item's own evidence line (BK2, BK10). Backlog 6: the outside review's F2; runtime/bakehouse_setup.py:6, records format 2 is a separate `bakehouse setup migrate` step after setup. Backlog 24 (8 Dec, the PM's BK24 Q2 runs, 2 of 2 loaded suite runs at 11 workers, both pass plain): test_mutate.py:598 waits 20 s for the interrupted batch; test_reservations.py:384 expects KeyboardInterrupt, and the push fails before the interrupt. Backlog 26 (10 Dec): over the last 60 CI runs the macOS job passed 56 and was cancelled 4 times, all since 8 Dec, each after 15 min with "The job was not acquired by Runner of type hosted even after multiple attempts" (GitHub's macOS capacity; the repo is public, so not a minutes quota); 7 of the passes since 8 Dec waited 5 or 10 min first; a pull request's run already tests the merge result on both systems. F7: runs/2026-12-08-BK24-step1-review/findings.md, tools/measure-tests.py:17, a subTest failure's heading "FAIL: ... (i=1)" does not match the line pattern, so the key is missing, not "fail". Mutation routes: in BK23 and twice in BK24 (c8708d0, e07810b) a new test file was not named by its code file's route, so its mutants survived until the route was added. Start-up files: the owner's blind review of pull request #5, NOTE 2; runtime/spend.py:182, start-up/<agent id>.json is written at SubagentStop and never removed. BK4's field: runtime/stop-line.py:239 reads origin.kind "coordinator", which the harness does not document (measured over 1,604 transcripts: peer 2,057 lines, coordinator 762, only parent to subagent). BK5's agent id: spend.start_up_of returns None silently when the completion notice's agent id is not the SubagentStop id. Bare names: agents/engineer.md:74 and :76 (`predict-gate.sh seal`, `predict-gate.sh seal-code`), commands/change.md:686 (`predict-gate.sh check`), the owner's fix2 check of pull request #5.
layer: each folded item's own layer line; backlog 6: runtime/bakehouse_setup.py and README.md, docs/; backlog 24: the two tests, or the code they reach where the cause lies there; backlog 26: .github/workflows/ (a small re-run workflow beside ci.yml); F7: tools/measure-tests.py; mutation routes: the round's gate, placed by the architect check (predict-gate.py or mutate.py); start-up files: runtime/spend.py (record); BK4's field: runtime/stop-line.py; BK5's agent id: runtime/spend.py; bare names: agents/engineer.md, commands/change.md.
gates: unit, test-moves, suite, home-scan
expected: the union of the folded items' expected lines, each a new key -> pass; and backlog 6: a test runs `bakehouse setup` in a new project and finds the records in format 2 (FORMAT written), and the newcomer docs hold the four parts; backlog 24: each of the two tests passes in a loaded run (their keys stay pass; new keys for any new test); backlog 26: a test reads the workflows and finds a push to main runs Ubuntu only, a pull request runs both systems, and a job cancelled as not acquired is re-run once; F7: a test with a failing subTest is measured as one failing key with its text in failures.<stem>.txt; mutation routes: a new test file named by no route is listed in one line; start-up files: after spend record the agent's start-up file is gone and its row holds startUp; BK4's field: a Stop line under an unknown origin kind gives one line naming it; BK5's agent id: a record with no start-up file says so in one line, its row and exit code unchanged; bare names: a test finds no bare `predict-gate.sh` command line in agents/ or commands/.
mustNotMove: test_rules_register.* (but BK2's keys), test_team_roles.*, test_no_home_paths.*, test_stop_line_hook.*, test_stop_line_room.*, test_stop_line_closing_commit.*, test_stop_line_handover.*, test_stop_line_report_tools.*, test_spend_and_save_report.*, test_predict_gate.*, test_gate_events.*, test_decision_ledger.*, test_ground.*, test_mutate*.* (but the backlog-24 key, which stays pass), test_reservations.* (but the backlog-24 key, which stays pass), and every other key of the measured test files.
decided: owner, 2026-12-08 (decision d20261208-e5b068: clear the backlog in 3 batches, each one pull request and one release; batch C named BK2, BK10, backlog 6 and the triage); the folded items' own decided lines stand; the BK24 found-not-fixed items went to batch C in BK24's tracker lines (2026-12-10); backlog 26 named for batch C on 2026-12-10; the owner's go on this work order decides backlog 26's two options.
serves: in the 2 projects that use bakehouse and in bakehouse itself, a newcomer starts in the current records format, an old Python stops with one plain line, a hand routine becomes a script, a subTest failure and a missing mutation route are seen, main's CI is red only when a test fails, and the loose ends BK24 found stop failing silently; 11 of 11 open repo items in batch C (the twelfth, a pull-request-time id check, is the PM's own release tooling and stays outside this repo, because the id pattern is private).
ground: "runtime/" "tools/measure-tests.py" "skills/pm/SKILL.md" "agents/engineer.md" "commands/change.md" "README.md" "docs/" ".github/workflows/" ".team/binding.json"
branch: fix/BK25-batch-c
mode: fast, bakehouse's profile (the owner's decision d20261210-bbda92, 2026-12-10): predictions off, so the test-moves gate is skipped and recorded as skipped, and close carries the owner's override of its no-prediction refusal; the engineer runs the tests it touches; the whole suite runs at merge; the two-pass reviewer is kept; mutants are the reviewer's pick. The floor stays: door, decision ledger, spend waves, stop lines, reviewer before merge, whole suite at merge, no push.
amendment 1 (the owner's decision d20261210-6c7805, 2026-12-10; from the PM's triage of BACKLOG's older sections): seven small items join BK25, each checked open at 0db88bf. (T1) agents/engineer.md's description names only the refactor job, but the agent also fills change:engineer: it names both. (T2) README.md's "People and machines" section moves below "Install". (T3) docs/GETTING-STARTED.md names the work order's ground: line beside serves: and branch:. (T4) test_ground's test_nothing_is_written turns off git's background maintenance in its project (maintenance.auto false, gc.auto 0), the likely cause of its rare failure. (T5) runtime/bakehouse_ground.py reads a Site line "none.py" as a path, not as "none" (line 275 splits on "."). (T6) commands/refactor.md's reviewer brief asks for Reach: and Layer: lines, as change.md's does. (T7) agents/reviewer.md's severity table has a P0 row, or the briefs stop naming P0, whichever matches the rest of the repo. Expected, added: a test each for T1, T3, T4 (the setting present), T5 (a Site "none.py" reads as a path), T6 and T7; T2 is checked by reading. mustNotMove, added: test_ground.* but the T4 and T5 keys. ground, added: "agents/reviewer.md" "commands/refactor.md".
BASE: b07084c
record folder: ~/workspaces/bakehouse.bakehouse-records/runs/2026-12-10-BK25-step1-review
route: look-around (bakehouse door --task BK25, 2026-12-10): serious findings on these paths from BK23 and BK24, BK24 reached fix round 2; an architect check covers the gate-code items (F7, mutation routes, start-up files, BK4's field, BK5's agent id, BK10's wrappers) and the place of the route check
