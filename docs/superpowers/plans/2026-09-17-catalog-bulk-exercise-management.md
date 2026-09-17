# Catalog Bulk Exercise Management Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use `superpowers:subagent-driven-development` or `superpowers:executing-plans` task by task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace catalog cards with a pageable selectable list and allow confirmed deletion of selected questions plus their evaluator data.

**Architecture:** Add shared SQLite/PostgreSQL storage methods for catalog pages and transactional deletion. Expose them through Flask, then rebuild `CatalogView.vue` around a subject filter, current-page selection, row actions, and pagination.

**Tech Stack:** Flask, SQLite/PostgreSQL, Vue 3, Vitest, pytest.

**Spec:** `docs/superpowers/specs/2026-09-17-catalog-bulk-exercise-management-design.md`

## Global Constraints

- Default page size is 20; the API allows at most 100.
- Include drafts and approved questions.
- Deleting questions removes linked evaluator reviews, block reviews, associations, and empty batches.
- Use browser confirmation before every destructive request.
- Do not change practice, generation, evaluator access, or import behavior.
- Do not add LLM calls or migrations.

---

### Task 1: Paginated catalog API and SQLite storage

**Files:**

- Modify: `backend/flow_live/store_factory.py`
- Modify: `backend/flow_live/storage.py`
- Modify: `backend/flow_live/app.py`
- Test: `backend/tests/test_api.py`

**Interfaces:**

- Produce `list_catalog_exercises(page, per_page, subject_id=None)` returning `{exercises, page, perPage, total, totalPages}`.
- Produce `GET /api/catalog/exercises?page=&perPage=&subjectId=`.

- [ ] **Step 1: Write a failing API test for page metadata and subject filtering**

```python
def test_catalog_lists_all_exercises_in_pages_and_filters_by_subject(client):
    entry = create_approved_exercise(client, subject="Entrada")
    for index in range(20):
        create_approved_exercise(client, subject="Repetição", title=f"Questão {index:02d}")

    first = client.get("/api/catalog/exercises?page=1&perPage=20")
    second = client.get("/api/catalog/exercises?page=2&perPage=20")
    filtered = client.get(f"/api/catalog/exercises?subjectId={entry['subject']['id']}")

    assert first.get_json()["total"] == 21
    assert first.get_json()["totalPages"] == 2
    assert len(first.get_json()["exercises"]) == 20
    assert len(second.get_json()["exercises"]) == 1
    assert [item["id"] for item in filtered.get_json()["exercises"]] == [entry["id"]]
```

- [ ] **Step 2: Verify the test is red**

Run `PYTHONPATH=backend pytest -q backend/tests/test_api.py -k catalog_lists_all_exercises`.

Expected: FAIL because the route does not exist.

- [ ] **Step 3: Implement the storage query and Flask endpoint**

Use `updated_at desc, lower(title), id` ordering. Query total separately, apply an optional subject filter, and select id, title, subject name, status, and updated time. Parse positive integers in Flask; reject `page <= 0`, invalid numbers, and `perPage > 100` with `400`.

- [ ] **Step 4: Verify green and commit**

Run `PYTHONPATH=backend pytest -q backend/tests/test_api.py -k catalog_lists_all_exercises`.

Expected: PASS.

```bash
git add backend/flow_live/store_factory.py backend/flow_live/storage.py backend/flow_live/app.py backend/tests/test_api.py
git commit -m "feat: add paginated catalog exercises"
```

### Task 2: Transactional bulk deletion

**Files:**

- Modify: `backend/flow_live/store_factory.py`
- Modify: `backend/flow_live/storage.py`
- Modify: `backend/flow_live/postgres_storage.py`
- Modify: `backend/flow_live/app.py`
- Test: `backend/tests/test_api.py`
- Test: `backend/tests/test_postgres_storage.py`

**Interfaces:**

- Produce `delete_exercises(exercise_ids)` returning `{deletedExerciseIds, deletedReviewCount, deletedBatchCount}`.
- Produce `DELETE /api/exercises` accepting `{ "exerciseIds": ["id"] }`.

- [ ] **Step 1: Write a failing deletion-integrity test**

```python
def test_bulk_delete_exercises_removes_evaluator_reviews_and_empty_batches(client):
    exercise_ids, batch, session = create_batch_with_completed_review(client, exercise_count=2)

    response = client.delete("/api/exercises", json={"exerciseIds": exercise_ids})

    assert response.status_code == 200
    assert response.get_json()["deletedExerciseIds"] == exercise_ids
    assert client.get(f"/api/exercises/{exercise_ids[0]}").status_code == 404
    assert client.get(f"/api/evaluator/batches/{batch['id']}").status_code == 404
    assert_evaluator_review_rows_are_empty(client.application, session["id"])
```

Also cover empty selection (`400`), unknown IDs (ignored), and preserving a batch containing an unselected question.

- [ ] **Step 2: Verify the test is red**

Run `PYTHONPATH=backend pytest -q backend/tests/test_api.py -k bulk_delete_exercises`.

Expected: FAIL because the endpoint and storage method do not exist.

- [ ] **Step 3: Implement the deletion transaction in SQLite and PostgreSQL**

Validate IDs into an ordered unique list. In one transaction: find existing IDs; count general/block review records for them; delete block reviews; delete general reviews; delete batch associations; identify and delete empty batches so their sessions cascade; then delete exercises. Return zero counts immediately when no requested ID exists. Use SQLite placeholders in `storage.py` and PostgreSQL `= any(%s)` list parameters in `postgres_storage.py`.

- [ ] **Step 4: Add the Flask endpoint**

```python
@app.delete("/api/exercises")
def delete_exercises():
    payload = request.get_json(silent=True) or {}
    try:
        return jsonify(store.delete_exercises(payload.get("exerciseIds")))
    except ValueError as error:
        return jsonify({"error": str(error)}), 400
```

- [ ] **Step 5: Verify both stores and commit**

Run `PYTHONPATH=backend pytest -q backend/tests/test_api.py -k bulk_delete_exercises`.

Expected: PASS.

Run `POSTGRES_TEST_DATABASE_URL=postgresql://fluxograma:fluxograma@localhost:5432/fluxograma_test PYTHONPATH=backend pytest -q backend/tests/test_postgres_storage.py -k delete_exercises`.

Expected: PASS when PostgreSQL is available locally; CI verifies it otherwise.

```bash
git add backend/flow_live/store_factory.py backend/flow_live/storage.py backend/flow_live/postgres_storage.py backend/flow_live/app.py backend/tests/test_api.py backend/tests/test_postgres_storage.py
git commit -m "feat: delete selected exercises and evaluator data"
```

### Task 3: Client methods and responsive catalog list

**Files:**

- Modify: `frontend/src/api/client.js`
- Modify: `frontend/src/views/CatalogView.vue`
- Modify: `frontend/src/style.css`
- Test: `frontend/src/tests/api-client.test.js`
- Test: `frontend/src/tests/practice-view.test.js`

**Interfaces:**

- Consume `api.listCatalogExercises({ page, perPage, subjectId })` and `api.deleteExercises(exerciseIds)`.
- Preserve `open-exercise` and `edit-exercise` events.

- [ ] **Step 1: Write failing API client tests**

```javascript
it('loads a filtered catalog page', async () => {
  await client.listCatalogExercises({ page: 2, perPage: 20, subjectId: 'subject 1' });
  expect(fetch).toHaveBeenCalledWith(
    'http://localhost:4000/api/catalog/exercises?page=2&perPage=20&subjectId=subject%201',
    expect.any(Object),
  );
});

it('deletes selected exercises', async () => {
  await client.deleteExercises(['one', 'two']);
  expect(fetch).toHaveBeenCalledWith(
    'http://localhost:4000/api/exercises',
    expect.objectContaining({ method: 'DELETE', body: JSON.stringify({ exerciseIds: ['one', 'two'] }) }),
  );
});
```

- [ ] **Step 2: Verify the client tests are red, then implement methods**

Run `npm test -- --run src/tests/api-client.test.js`.

Expected: FAIL before methods exist, then PASS after adding URLSearchParams-based page loading and JSON DELETE request methods.

- [ ] **Step 3: Write failing CatalogView interaction tests**

```javascript
it('selects current-page rows, confirms bulk deletion, and reloads', async () => {
  const api = catalogApiFixture({ total: 21, page: 1, exercises: twoExercises });
  vi.spyOn(window, 'confirm').mockReturnValue(true);
  const wrapper = mount(CatalogView, { props: { api } });
  await flushPromises();

  await wrapper.get('[data-testid="select-all-exercises"]').setValue(true);
  await wrapper.get('[data-testid="delete-selected-exercises"]').trigger('click');

  expect(window.confirm).toHaveBeenCalledWith(expect.stringContaining('2 questões'));
  expect(api.deleteExercises).toHaveBeenCalledWith(['exercise-1', 'exercise-2']);
  expect(api.listCatalogExercises).toHaveBeenCalledTimes(2);
});
```

Also test canceled confirmation, subject change resetting to page one, next/previous buttons, opening/editing rows, and fallback to the prior page when the current last page is emptied.

- [ ] **Step 4: Verify the CatalogView tests are red**

Run `npm test -- --run src/tests/practice-view.test.js`.

Expected: FAIL because cards remain and controls do not exist.

- [ ] **Step 5: Implement the list and styles**

Use an unframed toolbar with native subject select, selection count, and trash action. Render fixed-width checkbox/action columns plus title, subject, and status. The header checkbox selects only current page rows. Use `Pencil`, `Play`, and `Trash2` icon buttons. Confirm deletion using text that says evaluations and evaluator batches will be removed. Reload after success; if the page is empty and page is above one, fetch the prior page. Keep selections as a `Set` reset on every successful load. Add responsive overflow styles within CatalogView CSS selectors only.

- [ ] **Step 6: Verify frontend and commit**

Run `npm test -- --run` and `npm run build`.

Expected: both commands succeed.

```bash
git add frontend/src/api/client.js frontend/src/views/CatalogView.vue frontend/src/style.css frontend/src/tests/api-client.test.js frontend/src/tests/practice-view.test.js
git commit -m "feat: manage catalog exercises in a pageable list"
```

### Task 4: End-to-end verification

**Files:**

- Modify: none unless verification finds a defect.

- [ ] **Step 1: Run complete backend tests**

Run `PYTHONPATH=backend pytest -q backend/tests`.

Expected: PASS with only existing known skips.

- [ ] **Step 2: Run PostgreSQL compatibility tests**

Run `POSTGRES_TEST_DATABASE_URL=postgresql://fluxograma:fluxograma@localhost:5432/fluxograma_test PYTHONPATH=backend pytest -q backend/tests/test_postgres_storage.py backend/tests/test_sqlite_postgres_migration.py`.

Expected: PASS locally when PostgreSQL exists; otherwise CI remains the PostgreSQL verification environment.

- [ ] **Step 3: Verify final state**

Run `git diff --check` and `git status --short --branch`.

Expected: no whitespace errors and only intentional files changed.

