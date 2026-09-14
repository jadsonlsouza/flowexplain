# Evaluator Workflow Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a separate evaluator workflow that generates canonical block explanations, imports question batches, collects per-block reviews through access codes, and exports consolidated CSV results.

**Architecture:** Extend the generated exercise contract with verified explanation data, persist it in SQLite, and create immutable evaluator-batch snapshots. Flask exposes import, batch, access, autosave and export endpoints; Vue adds independent administrative and evaluator views that reuse `MermaidChart` without changing the student practice flow.

**Tech Stack:** Python 3, Flask, SQLite, pytest, Vue 3, Vite, Vitest, Mermaid.

**Spec:** `docs/superpowers/specs/2026-09-07-evaluator-workflow-design.md`

## Global Constraints

- Preserve the existing student practice experience and APIs.
- CSV imports require UTF-8 columns named `enunciado` and `codigo`.
- A reviewer identifies with one non-empty name per access code.
- Store snapshots when a question is added to a batch; do not rewrite completed-review content.
- Validate that every generated explanation snippet is literal source text from the reference Python code.

---

### Task 1: Canonical Explanation Contract

**Files:**
- Modify: `backend/flow_live/ai.py`
- Modify: `backend/flow_live/validation.py`
- Modify: `backend/tests/test_ai.py`
- Modify: `backend/tests/test_validation.py`

**Interfaces:**
- Produces: normalized block field `explanation` and payload field `terminalExplanation`.
- Consumes: `referenceCode`, blocks and Mermaid terminal IDs.

- [ ] **Step 1: Write failing validation tests**

```python
def test_normalize_payload_rejects_explanation_snippet_not_in_reference_code():
    payload = valid_payload()
    payload["blocks"][0]["explanation"] = {
        "summary": "Le valor.", "pythonSnippet": "inventado = 1",
        "sourceLines": [1], "steps": ["Le o valor.", "Guarda o valor."]
    }
    with pytest.raises(GeneratedPayloadError, match="pythonSnippet"):
        normalize_generated_payload(payload, fallback_prompt="x", fallback_code=payload["referenceCode"])
```

- [ ] **Step 2: Run the focused backend tests and verify failure**

Run: `PYTHONPATH=backend pytest backend/tests/test_validation.py backend/tests/test_ai.py -q`

- [ ] **Step 3: Implement explanation prompt and normalizer**

```python
def normalize_explanation(value, reference_code):
    # Require summary, literal snippet, 1-indexed source lines and ordered steps.
    ...
```

Extend `build_exercise_generation_messages` with the exact JSON contract and literal-source rules from the spec. Extend `normalize_generated_payload` to normalize block explanations and terminal explanation.

- [ ] **Step 4: Run the focused tests and verify pass**

Run: `PYTHONPATH=backend pytest backend/tests/test_validation.py backend/tests/test_ai.py -q`

- [ ] **Step 5: Commit**

```bash
git add backend/flow_live/ai.py backend/flow_live/validation.py backend/tests/test_ai.py backend/tests/test_validation.py
git commit -m "feat: generate canonical block explanations"
```

### Task 2: Persist Explanations and Evaluation Batches

**Files:**
- Modify: `backend/flow_live/storage.py`
- Modify: `backend/tests/test_storage.py`

**Interfaces:**
- Produces: `ExerciseStore.create_evaluator_batch`, `open_evaluator_session`, `save_evaluator_review`, `export_evaluator_batch`.
- Consumes: normalized exercise explanations, selected exercise IDs, reviewer name, block review payloads.

- [ ] **Step 1: Write failing storage tests**

```python
def test_batch_snapshot_and_block_review_are_persisted(tmp_path):
    store = ExerciseStore(tmp_path / "db.sqlite")
    exercise_id = create_approved_exercise(store)
    batch = store.create_evaluator_batch("Teste", [exercise_id])
    session = store.open_evaluator_session(batch["accessCode"], "Ana")
    store.save_evaluator_block_review(session["id"], exercise_id, "read_value", True, "Trecho fiel")
    assert store.get_evaluator_progress(session["id"])["questions"][0]["blockReviews"][0]["isCorrect"] is True
```

- [ ] **Step 2: Run the focused test and verify failure**

Run: `PYTHONPATH=backend pytest backend/tests/test_storage.py -q`

- [ ] **Step 3: Implement schema migrations and store methods**

```python
create table if not exists evaluator_batches (...);
create table if not exists evaluator_batch_exercises (... snapshot_json text not null ...);
create table if not exists evaluator_sessions (...);
create table if not exists evaluator_reviews (...);
create table if not exists evaluator_block_reviews (...);
```

Use additive SQLite migrations for explanation columns. Enable foreign keys, WAL and a busy timeout. Build CSV rows from stored snapshots and reviews.

- [ ] **Step 4: Run the focused test and verify pass**

Run: `PYTHONPATH=backend pytest backend/tests/test_storage.py -q`

- [ ] **Step 5: Commit**

```bash
git add backend/flow_live/storage.py backend/tests/test_storage.py
git commit -m "feat: store evaluator batches and reviews"
```

### Task 3: Evaluator and CSV APIs

**Files:**
- Modify: `backend/flow_live/app.py`
- Modify: `backend/tests/test_api.py`

**Interfaces:**
- Produces: import, batch creation, session access, review autosave and CSV download routes.
- Consumes: multipart CSV upload, JSON batch payloads, access code/name, idempotent review JSON.

- [ ] **Step 1: Write failing API tests**

```python
def test_open_session_and_save_block_review(client, approved_exercise):
    batch = client.post("/api/evaluator/batches", json={"name": "Lote", "exerciseIds": [approved_exercise]}).get_json()["batch"]
    session = client.post("/api/evaluator/access", json={"accessCode": batch["accessCode"], "reviewerName": "Ana"}).get_json()["session"]
    response = client.put(f"/api/evaluator/sessions/{session['id']}/reviews/{approved_exercise}/blocks/read_value", json={"isCorrect": True, "observation": "OK"})
    assert response.status_code == 200
```

- [ ] **Step 2: Run the focused API test and verify failure**

Run: `PYTHONPATH=backend pytest backend/tests/test_api.py -q`

- [ ] **Step 3: Implement routes**

Implement `POST /api/evaluator/imports`, `GET/POST /api/evaluator/batches`, `POST /api/evaluator/access`, session progress and review `PUT` endpoints, and `GET /api/evaluator/batches/:id/export.csv` with `text/csv` attachment headers.

- [ ] **Step 4: Run the focused API test and verify pass**

Run: `PYTHONPATH=backend pytest backend/tests/test_api.py -q`

- [ ] **Step 5: Commit**

```bash
git add backend/flow_live/app.py backend/tests/test_api.py
git commit -m "feat: expose evaluator workflow APIs"
```

### Task 4: Administrative Vue Experience

**Files:**
- Create: `frontend/src/views/CsvImportView.vue`
- Create: `frontend/src/views/EvaluatorCampaignView.vue`
- Modify: `frontend/src/api/client.js`
- Modify: `frontend/src/App.vue`
- Modify: `frontend/src/style.css`
- Create: `frontend/src/tests/evaluator-admin.test.js`

**Interfaces:**
- Consumes: `ApiClient.importEvaluatorCsv`, `listEvaluatorBatches`, `createEvaluatorBatch`, `downloadEvaluatorBatchCsv`.
- Produces: navigation events `open-evaluator-access` and administrative batch selection.

- [ ] **Step 1: Write failing frontend tests**

```js
it('creates a batch from selected generated exercises', async () => {
  const wrapper = mount(EvaluatorCampaignView, { props: { api: fakeApi } });
  await flushPromises();
  await wrapper.get('[data-testid="exercise-select-one"]').setValue(true);
  await wrapper.get('[data-testid="create-evaluator-batch"]').trigger('click');
  expect(fakeApi.createEvaluatorBatch).toHaveBeenCalledWith(expect.objectContaining({ exerciseIds: ['one'] }));
});
```

- [ ] **Step 2: Run the focused frontend test and verify failure**

Run: `npm test -- --run src/tests/evaluator-admin.test.js`

- [ ] **Step 3: Implement API client and views**

Create accessible file input, column-status reporting, multiple question selection, batch code display, CSV download link, and routes in `App.vue` without Vue Router.

- [ ] **Step 4: Run the focused frontend test and verify pass**

Run: `npm test -- --run src/tests/evaluator-admin.test.js`

- [ ] **Step 5: Commit**

```bash
git add frontend/src/views/CsvImportView.vue frontend/src/views/EvaluatorCampaignView.vue frontend/src/api/client.js frontend/src/App.vue frontend/src/style.css frontend/src/tests/evaluator-admin.test.js
git commit -m "feat: add evaluator administration views"
```

### Task 5: Evaluator Access and Review Experience

**Files:**
- Create: `frontend/src/components/BlockExplanationNavigator.vue`
- Create: `frontend/src/views/EvaluatorAccessView.vue`
- Create: `frontend/src/views/EvaluatorReviewView.vue`
- Modify: `frontend/src/App.vue`
- Modify: `frontend/src/style.css`
- Create: `frontend/src/tests/evaluator-review.test.js`

**Interfaces:**
- Consumes: `openEvaluatorSession`, `getEvaluatorSessionProgress`, `saveEvaluatorGeneralReview`, `saveEvaluatorBlockReview`.
- Produces: persistent reviewer decisions and a completed-session state.

- [ ] **Step 1: Write failing component tests**

```js
it('autosaves a block decision and advances to the next block', async () => {
  const wrapper = mount(EvaluatorReviewView, { props: { api: fakeApi, sessionId: 'session-1' } });
  await flushPromises();
  await wrapper.get('[data-testid="block-correct"]').trigger('click');
  await flushPromises();
  expect(fakeApi.saveEvaluatorBlockReview).toHaveBeenCalledWith('session-1', 'exercise-1', 'read_value', expect.objectContaining({ isCorrect: true }));
  await wrapper.get('[data-testid="next-block"]').trigger('click');
  expect(wrapper.text()).toContain('Valor e diferente de zero?');
});
```

- [ ] **Step 2: Run the focused frontend test and verify failure**

Run: `npm test -- --run src/tests/evaluator-review.test.js`

- [ ] **Step 3: Implement the evaluator workflow**

Reuse `MermaidChart`. Display reference code and general opinion in the left column, show the selected explanation under the chart, support click-to-select, `Anterior`/`Proximo`, correct/needs-correction controls, observation text, autosave status, next question and final completion.

- [ ] **Step 4: Run the focused frontend test and verify pass**

Run: `npm test -- --run src/tests/evaluator-review.test.js`

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/BlockExplanationNavigator.vue frontend/src/views/EvaluatorAccessView.vue frontend/src/views/EvaluatorReviewView.vue frontend/src/App.vue frontend/src/style.css frontend/src/tests/evaluator-review.test.js
git commit -m "feat: add evaluator review workflow"
```

### Task 6: End-to-End Verification and Legacy Safety

**Files:**
- Modify: `backend/tests/test_api.py`
- Modify: `frontend/src/tests/practice-view.test.js`

**Interfaces:**
- Consumes: all evaluator APIs and current student practice API.
- Produces: regression coverage for batch export and no regressions in Python mode.

- [ ] **Step 1: Write failing regression tests**

```python
def test_export_contains_reviews_from_two_named_evaluators(client, approved_exercise):
    # Create a batch, save one review from Ana and one from Bruno, then assert both names in CSV.
    ...
```

```js
it('keeps the Python practice editor available after evaluator views are registered', async () => {
  // Existing practice view still exposes its Python editor.
});
```

- [ ] **Step 2: Run focused tests and verify failure where coverage is new**

Run: `PYTHONPATH=backend pytest backend/tests/test_api.py -q && npm test -- --run src/tests/practice-view.test.js`

- [ ] **Step 3: Implement minimal compatibility fixes**

Keep legacy exercises renderable with an explicit unavailable-explanation state and ensure the new app navigation does not change practice mode state.

- [ ] **Step 4: Run complete verification**

Run: `PYTHONPATH=backend pytest backend/tests -q && npm test -- --run && npm run build`

- [ ] **Step 5: Commit**

```bash
git add backend/tests/test_api.py frontend/src/tests/practice-view.test.js
git commit -m "test: cover evaluator workflow regressions"
```

## Self-Review

- Spec coverage: Tasks 1-2 cover generated explanations and persistence; Task 3 covers CSV import, access, autosave and export; Tasks 4-5 cover all requested interfaces; Task 6 covers complete workflow and student-mode regression.
- Placeholder scan: no implementation decision is deferred; each task identifies concrete interfaces, tests and commands.
- Type consistency: batch creation returns `batch.accessCode`; session access returns `session.id`; frontend API names correspond to the routes introduced by Task 3.

## Execution Handoff

Plan complete and saved to `docs/superpowers/plans/2026-09-07-evaluator-workflow.md`. The preferred execution path is subagent-driven development: a fresh agent per task with review gates between tasks.
