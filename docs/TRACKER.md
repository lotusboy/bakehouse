# Tracker

bakehouse's own work orders (dogfood trial, 2026-12). Each item has the fields commands/change.md names.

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
