# Task 3 Report: Evaluator and CSV APIs

## Changed Paths

- `backend/flow_live/app.py`
  - Added evaluator exercise and batch listing, batch creation, access/session,
    review autosave, completion, import, and export routes.
  - Added isolated UTF-8 CSV row processing through the existing generator,
    normalizer, and draft store flow.
  - Added UTF-8 BOM CSV attachment export using the stored evaluator batch rows.
- `backend/tests/test_api.py`
  - Added API coverage for isolated CSV import failures, exact CSV headers,
    batch creation/listing, normalized session resume, opinion and block
    autosave, completion gating, two-reviewer export, validation mappings,
    legacy-schema migration, and immutable snapshots after source mutation.

## Red/Green Evidence

- Red: `PYTHONPATH=backend pytest backend/tests/test_api.py -q` failed with
  `8 failed, 48 passed in 1.37s`; every new evaluator route returned `404`.
- Focused green: `PYTHONPATH=backend pytest backend/tests/test_api.py -q`
  passed with `58 passed in 1.43s`.
- Full compatibility verification:
  `PYTHONPATH=backend pytest backend/tests -q && git diff --check` passed with
  `180 passed in 1.50s` and no whitespace errors.

## Commits

- `d8120c4 feat: expose evaluator workflow APIs`

## Concerns

- Imported exercises intentionally remain drafts and must pass through the
  existing approval flow before `list_evaluator_exercises()` exposes them for
  batch selection.
- CSV generation remains synchronous and row-by-row, as required by the task.
