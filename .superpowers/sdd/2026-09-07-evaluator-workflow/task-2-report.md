# Task 2 Report: Persist Explanations and Evaluation Batches

## Changed Files

- `backend/flow_live/storage.py`
  - Added additive migrations for `exercises.terminal_explanation_json` and
    `flow_blocks.explanation_json` after the base schema script runs.
  - Persisted and returned canonical block explanations and terminal
    explanations while leaving legacy exercises without those fields valid.
  - Added evaluator batch, snapshot, session, general-review and block-review
    tables.
  - Enabled foreign keys, WAL journal mode and a five-second busy timeout for
    every SQLite connection.
  - Added public batch selection, creation, listing, session, progress,
    autosave, completion and export methods. Batch snapshots preserve the
    exercise payload and block order at creation time.
- `backend/tests/test_storage.py`
  - Added coverage for explanation round trips, ordered two-exercise snapshots,
    reviewer-session resumption, idempotent block autosave and completion
    gating, plus exports containing two reviewers and unanswered blocks.

## Red/Green Evidence

- Red: `PYTHONPATH=backend pytest backend/tests/test_storage.py -q` produced
  five expected failures: canonical explanations were absent from
  `get_exercise`, and the evaluator selection, batch and session interfaces
  were missing.
- Green: the same focused command passed with `17 passed in 0.17s`.
- Compatibility verification: `PYTHONPATH=backend pytest backend/tests -q`
  passed with `170 passed in 1.35s`; `git diff --check` was clean.

## Commits

- `25185ee feat: store evaluator batches and reviews`

## Concerns

- The storage layer is complete, but HTTP routes and evaluator UI integration
  remain intentionally deferred to Tasks 3 through 5.
- Export rows retain `None` for absent explanations and unanswered review data
  so the CSV layer can render those states explicitly.
