# Rubric Reference Validation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Persist regenerated flowchart rubrics only after the reference Python code satisfies every block through the existing browser AST matcher.

**Architecture:** Rubric regeneration becomes a candidate workflow. Flask creates and stores an expiring candidate after structural validation; Vue validates that candidate against the reference code using Pyodide, `extractAstFacts`, and `matchStructuralBlocks`; then Vue either asks Flask to revise the candidate with failed-block diagnostics or commits it. The existing student live-validation path is unchanged.

**Tech Stack:** Flask, SQLite, Python `unittest`/pytest, Vue 3, Vitest, Pyodide, existing `astFacts.js` and `structuralMatcher.js`.

## Global Constraints

- Never mark blocks complete because source text equals `referenceCode`.
- Never silently remove rubric relations to force a candidate to pass.
- Preserve `id`, `mermaidNodeId`, `label`, and `kind` for every candidate block.
- Validate candidates against the existing JavaScript AST matcher; do not reimplement it in Python in this iteration.
- Allow one initial candidate plus at most two revisions; after three failed candidates, leave stored blocks unchanged.
- Require exact `output_text.value`, full alternative `anyOf` groups, and occurrence/node-only temporal references in all rubric prompts.

---

### Task 1: Store Expiring Rubric Candidates

**Files:**
- Modify: `backend/flow_live/storage.py:13-48, 104-125`
- Test: `backend/tests/test_storage.py` (create if absent)

**Interfaces:**
- Produces `ExerciseStore.create_rubric_candidate(exercise_id, blocks, attempt) -> dict` with `token`, `exerciseId`, `blocks`, and `attempt`.
- Produces `ExerciseStore.get_rubric_candidate(exercise_id, token) -> dict | None`.
- Produces `ExerciseStore.replace_rubric_candidate(token, blocks, attempt) -> dict` and `ExerciseStore.consume_rubric_candidate(exercise_id, token) -> dict | None`.
- Consumes normalized block dictionaries from `normalize_generated_payload`.

- [ ] **Step 1: Write the failing storage tests**

```python
def test_rubric_candidate_is_scoped_to_its_exercise_and_can_be_consumed(store, draft_id):
    candidate = store.create_rubric_candidate(draft_id, valid_blocks(), attempt=1)

    assert store.get_rubric_candidate(draft_id, candidate["token"])["blocks"] == valid_blocks()
    assert store.get_rubric_candidate("another-exercise", candidate["token"]) is None
    assert store.consume_rubric_candidate(draft_id, candidate["token"])["token"] == candidate["token"]
    assert store.get_rubric_candidate(draft_id, candidate["token"]) is None
```

- [ ] **Step 2: Run the storage test to verify it fails**

Run: `PYTHONPATH=backend pytest backend/tests/test_storage.py -q`

Expected: FAIL because `create_rubric_candidate` does not exist.

- [ ] **Step 3: Add the candidate table and store methods**

```python
create table if not exists rubric_candidates (
    token text primary key,
    exercise_id text not null references exercises(id) on delete cascade,
    blocks_json text not null,
    attempt integer not null,
    expires_at text not null
);
```

Use `uuid4().hex` for `token`, serialize `blocks` with `ensure_ascii=False`, set `expires_at` to UTC now plus ten minutes, and delete a candidate in `consume_rubric_candidate` only after reading it in the same transaction.

- [ ] **Step 4: Run the storage test to verify it passes**

Run: `PYTHONPATH=backend pytest backend/tests/test_storage.py -q`

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/flow_live/storage.py backend/tests/test_storage.py
git commit -m "feat: store rubric candidates"
```

### Task 2: Generate, Revise, and Commit Candidates in Flask

**Files:**
- Modify: `backend/flow_live/app.py:45-290`
- Modify: `backend/flow_live/ai.py:70-170, 314-350`
- Test: `backend/tests/test_api.py`

**Interfaces:**
- Produces `POST /api/exercises/<id>/rubrics/candidate` returning `{"candidate": {"token", "attempt", "blocks"}}`.
- Produces `POST /api/exercises/<id>/rubrics/candidate/<token>/revise` accepting `{"failures": [{"id", "label", "reason"}]}`.
- Produces `POST /api/exercises/<id>/rubrics/candidate/<token>/commit` returning `{"exercise": ...}`.
- Produces `build_rubric_revision_messages(exercise, candidate_blocks, failures)` and `OpenAIAssistantService.revise_rubrics(...)`.
- Consumes candidate methods from Task 1 and the existing `normalize_regenerated_blocks` identity/JSON validation helper.

- [ ] **Step 1: Write failing API tests**

```python
def test_rubric_candidate_does_not_replace_blocks_until_commit(candidate_client):
    exercise_id = create_approved_exercise(candidate_client)
    before = candidate_client.get(f"/api/exercises/{exercise_id}").get_json()["exercise"]

    candidate = candidate_client.post(f"/api/exercises/{exercise_id}/rubrics/candidate")

    assert candidate.status_code == 201
    assert candidate_client.get(f"/api/exercises/{exercise_id}").get_json()["exercise"] == before


def test_rubric_candidate_revision_includes_frontend_failures(candidate_client):
    created = candidate_client.post("/api/exercises/e1/rubrics/candidate").get_json()["candidate"]
    response = candidate_client.post(
        f"/api/exercises/e1/rubrics/candidate/{created['token']}/revise",
        json={"failures": [{"id": "loop", "label": "Repetir", "reason": "no compatible fact combination"}]},
    )

    assert response.status_code == 201
    assert response.get_json()["candidate"]["attempt"] == 2
    assert fake_assistant.revision_failures[0]["id"] == "loop"


def test_rubric_commit_rejects_unknown_or_expired_candidate(candidate_client):
    response = candidate_client.post("/api/exercises/e1/rubrics/candidate/unknown/commit")
    assert response.status_code == 404
```

- [ ] **Step 2: Run the API tests to verify they fail**

Run: `PYTHONPATH=backend pytest backend/tests/test_api.py -q -k 'rubric_candidate'`

Expected: FAIL with 404 because the candidate routes do not exist.

- [ ] **Step 3: Implement candidate routes and prompt revisions**

```python
@app.post("/api/exercises/<exercise_id>/rubrics/candidate")
def create_rubric_candidate(exercise_id):
    exercise = require_exercise(exercise_id)
    blocks = normalize_regenerated_blocks(exercise, assistant.regenerate_rubrics(exercise))
    candidate = store.create_rubric_candidate(exercise_id, blocks, attempt=1)
    return jsonify({"candidate": candidate}), 201

@app.post("/api/exercises/<exercise_id>/rubrics/candidate/<token>/commit")
def commit_rubric_candidate(exercise_id, token):
    candidate = store.consume_rubric_candidate(exercise_id, token)
    if candidate is None:
        return jsonify({"error": "Rubric candidate not found or expired."}), 404
    return jsonify({"exercise": store.replace_blocks(exercise_id, candidate["blocks"])})
```

Replace the current immediate-write `rubrics/regenerate` route with this candidate flow. Keep common errors as JSON `422` responses. Reject a revision when `attempt >= 3`, a candidate is missing, or diagnostics are not a list of `{id, label, reason}` objects.

`build_rubric_revision_messages` must include the exact failed diagnostics and the following language in the system prompt: temporal `*Ref` fields can target only `bindOccurrence` or `bindNode`; each `anyOf` item is a complete alternative; and each `output_text.value` must be copied from a `print` literal in the reference code.

- [ ] **Step 4: Run API tests to verify they pass**

Run: `PYTHONPATH=backend pytest backend/tests/test_api.py -q -k 'rubric_candidate or regenerate_rubrics'`

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/flow_live/app.py backend/flow_live/ai.py backend/tests/test_api.py
git commit -m "feat: add validated rubric candidates"
```

### Task 3: Replace the Frontend API Client Contract

**Files:**
- Modify: `frontend/src/api/client.js:1-100`
- Test: `frontend/src/tests/api-client.test.js`

**Interfaces:**
- Produces `createRubricCandidate(exerciseId) -> Promise<Candidate>`.
- Produces `reviseRubricCandidate(exerciseId, token, failures) -> Promise<Candidate>`.
- Produces `commitRubricCandidate(exerciseId, token) -> Promise<Exercise>`.
- Removes the practice-view dependency on `regenerateRubrics`.

- [ ] **Step 1: Write failing API client tests**

```javascript
it('posts candidate diagnostics and commits by token', async () => {
  await client.reviseRubricCandidate('e 1', 'token-1', [{ id: 'loop', label: 'Loop', reason: 'missing' }]);
  await client.commitRubricCandidate('e 1', 'token-2');

  expect(fetch).toHaveBeenNthCalledWith(
    1,
    'http://localhost:4000/api/exercises/e%201/rubrics/candidate/token-1/revise',
    expect.objectContaining({ body: JSON.stringify({ failures: [{ id: 'loop', label: 'Loop', reason: 'missing' }] }) }),
  );
});
```

- [ ] **Step 2: Run API client tests to verify they fail**

Run: `npm test -- --run src/tests/api-client.test.js`

Expected: FAIL because the candidate client methods do not exist.

- [ ] **Step 3: Add client methods**

```javascript
async createRubricCandidate(exerciseId) {
  const payload = await this.request(`/api/exercises/${encodeURIComponent(exerciseId)}/rubrics/candidate`, { method: 'POST' });
  return payload.candidate;
}

async commitRubricCandidate(exerciseId, token) {
  const payload = await this.request(`/api/exercises/${encodeURIComponent(exerciseId)}/rubrics/candidate/${encodeURIComponent(token)}/commit`, { method: 'POST' });
  return payload.exercise;
}
```

- [ ] **Step 4: Run API client tests to verify they pass**

Run: `npm test -- --run src/tests/api-client.test.js`

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/api/client.js frontend/src/tests/api-client.test.js
git commit -m "feat: add rubric candidate API client"
```

### Task 4: Validate Candidate Blocks Against the Reference AST in Vue

**Files:**
- Modify: `frontend/src/lib/liveValidator.js`
- Modify: `frontend/src/views/PracticeView.vue:100-175`
- Test: `frontend/src/tests/liveValidator.test.js`
- Test: `frontend/src/tests/practice-view.test.js`

**Interfaces:**
- Produces `validateReferenceCandidate(blocks, parsedReference) -> { valid, failures }`.
- `failures` is an array of `{ id, label, reason }` for each unmatched block.
- Consumes `extractAstFacts(parsedReference.tree)` and `matchStructuralBlocks(blocks, facts)`.
- Consumes `api.createRubricCandidate`, `api.reviseRubricCandidate`, and `api.commitRubricCandidate` from Task 3.

- [ ] **Step 1: Write failing frontend tests**

```javascript
it('reports the unmatched reference blocks with matcher reasons', () => {
  const result = validateReferenceCandidate(blocks, {
    syntaxOk: true,
    tree: referenceTree,
  });

  expect(result).toEqual({
    valid: false,
    failures: [{ id: 'sum', label: 'Somar', reason: 'no compatible fact combination' }],
  });
});

it('revises a failed candidate and commits only the candidate that matches reference AST', async () => {
  api.createRubricCandidate.mockResolvedValueOnce(firstCandidate);
  api.reviseRubricCandidate.mockResolvedValueOnce(secondCandidate);
  worker.generateFlowTree.mockResolvedValue(referenceParse);

  await wrapper.get('[data-testid="upgrade-rubrics"]').trigger('click');

  expect(api.reviseRubricCandidate).toHaveBeenCalledWith('e1', firstCandidate.token, expectedFailures);
  expect(api.commitRubricCandidate).toHaveBeenCalledWith('e1', secondCandidate.token);
});
```

- [ ] **Step 2: Run frontend tests to verify they fail**

Run: `npm test -- --run src/tests/liveValidator.test.js src/tests/practice-view.test.js`

Expected: FAIL because `validateReferenceCandidate` and candidate API methods do not exist.

- [ ] **Step 3: Implement reference candidate validation and retry orchestration**

```javascript
export function validateReferenceCandidate(blocks, parsedReference) {
  if (!parsedReference?.syntaxOk) {
    return { valid: false, failures: [{ id: '', label: 'Gabarito', reason: parsedReference?.error || 'invalid reference syntax' }] };
  }
  const facts = extractAstFacts(parsedReference.tree).facts;
  const result = matchStructuralBlocks(blocks, facts);
  const matched = new Set(result.matchedBlockIds);
  const failures = blocks
    .filter((block) => !matched.has(block.id))
    .map((block) => ({ id: block.id, label: block.label, reason: result.failures[block.id] }));
  return { valid: failures.length === 0, failures };
}
```

In `upgradeRubrics`, parse `exercise.referenceCode` once with the current Pyodide worker. Request an initial candidate; validate it; revise at most twice using returned failures; and commit only the first candidate with `valid === true`. On exhaustion, preserve `exercise.value` and set `rubricUpgradeError` to a concise list of failed block labels.

- [ ] **Step 4: Run frontend tests to verify they pass**

Run: `npm test -- --run src/tests/liveValidator.test.js src/tests/practice-view.test.js`

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/lib/liveValidator.js frontend/src/views/PracticeView.vue frontend/src/tests/liveValidator.test.js frontend/src/tests/practice-view.test.js
git commit -m "feat: validate rubric candidates with reference AST"
```

### Task 5: Full Integration Verification

**Files:**
- No production changes.

**Interfaces:**
- Verifies the API and practice view contracts produced by Tasks 1-4.

- [ ] **Step 1: Run all verification commands**

Run:

```bash
PYTHONPATH=backend pytest backend/tests -q
cd frontend && npm test -- --run
cd frontend && npm run build
```

Expected: all backend tests, all frontend tests, and production build pass. Confirm the exhaustion copy in `PracticeView.vue` names only failed block labels and does not expose model output.

- [ ] **Step 2: Commit any final test-only integration adjustments**

```bash
git add backend/tests/test_api.py frontend/src/tests/practice-view.test.js
git commit -m "test: cover rubric candidate validation flow"
```
