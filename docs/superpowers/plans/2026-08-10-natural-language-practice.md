# Natural Language Practice Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a natural-language answer mode with AI scoring, learner flowcharts, and reference-flow disclosure only above 80%.

**Architecture:** Flask receives an explanation and returns a validated AI evaluation. Vue keeps distinct drafts for code and prose, displays the learner Mermaid on every evaluation, and displays the reference Mermaid only when backend-derived `isCorrect` is true.

**Tech Stack:** Flask, SQLite-free evaluation endpoint, OpenAI Chat Completions JSON mode, Vue 3, Mermaid, pytest, Vitest.

## Global Constraints

- Keep the existing code editor and AST live-validation behavior unchanged.
- Score logical ideas and sequence, not wording, syntax, or variable names.
- Compute `isCorrect` only with `score > 80`.
- Never include reference Mermaid in an evaluation payload at score 80 or below.
- Feedback is concise Portuguese and does not supply the missing algorithm.

---

### Task 1: Evaluation Payload Validator

**Files:** Create `backend/flow_live/natural_language_validation.py`; test `backend/tests/test_natural_language_validation.py`.

**Interfaces:** `normalize_natural_language_evaluation(data, exercise) -> {score, isCorrect, feedback, studentMermaid, nodes, comparison}`. `NaturalLanguageEvaluationError` reports invalid AI fields.

- [ ] **Step 1: Write failing tests**

```python
def test_score_uses_strictly_greater_than_eighty(exercise):
    assert normalize_natural_language_evaluation(valid_payload(80), exercise)["isCorrect"] is False
    assert normalize_natural_language_evaluation(valid_payload(81), exercise)["isCorrect"] is True

def test_rejects_unknown_reference_node(exercise):
    payload = valid_payload(50)
    payload["comparison"]["coveredReferenceNodeIds"] = ["unknown"]
    with pytest.raises(NaturalLanguageEvaluationError):
        normalize_natural_language_evaluation(payload, exercise)
```

- [ ] **Step 2: Verify RED**

Run `PYTHONPATH=backend pytest backend/tests/test_natural_language_validation.py -q`; expect import failure.

- [ ] **Step 3: Implement and verify GREEN**

```python
score = data.get("score")
if not isinstance(score, int) or not 0 <= score <= 100:
    raise NaturalLanguageEvaluationError("score must be an integer from 0 to 100.")
if not str(data.get("studentMermaid") or "").startswith("flowchart TD"):
    raise NaturalLanguageEvaluationError("studentMermaid must start with flowchart TD.")
return {**normalized, "isCorrect": score > 80}
```

Validate all comparison IDs against non-terminal `mermaidNodeId`s from the exercise. Run the same pytest command; expect PASS. Commit `feat: validate natural language evaluations`.

### Task 2: AI Service and Flask Endpoint

**Files:** Modify `backend/flow_live/ai.py` and `backend/flow_live/app.py`; test `backend/tests/test_ai.py` and `backend/tests/test_api.py`.

**Interfaces:** `build_natural_language_evaluation_messages(exercise, answer)`, `OpenAIAssistantService.evaluate_natural_language(exercise, answer)`, and `POST /api/exercises/<id>/natural-language-evaluations` accepting `{answer}` and returning `{evaluation}`.

- [ ] **Step 1: Write failing tests and verify RED**

```python
def test_endpoint_hides_reference_mermaid(client):
    response = client.post("/api/exercises/e1/natural-language-evaluations", json={"answer": "Repito enquanto houver valor."})
    assert response.status_code == 200
    assert "referenceMermaid" not in response.get_json()["evaluation"]

def test_prompt_requires_semantic_scoring():
    prompt = build_natural_language_evaluation_messages(exercise_fixture(), "Minha lógica")[0]["content"]
    assert "não pelas mesmas palavras" in prompt
```

Run `PYTHONPATH=backend pytest backend/tests/test_api.py backend/tests/test_ai.py -q -k natural_language`; expect failure.

- [ ] **Step 2: Implement and verify GREEN**

```python
answer = clean((request.get_json(silent=True) or {}).get("answer"))
if not answer:
    return jsonify({"error": "answer is required."}), 400
generated = assistant.evaluate_natural_language(exercise, answer)
return jsonify({"evaluation": normalize_natural_language_evaluation(generated, exercise)})
```

Prompt must require exact JSON, `flowchart TD`, semantic logic/sequence scoring, short Portuguese feedback, and no reference-flow disclosure. Re-run pytest; commit `feat: evaluate natural language solutions`.

### Task 3: Client and Practice View

**Files:** Modify `frontend/src/api/client.js` and `frontend/src/views/PracticeView.vue`; test `frontend/src/tests/api-client.test.js` and `frontend/src/tests/practice-view.test.js`.

**Interfaces:** `evaluateNaturalLanguage(exerciseId, answer)`, state `answerMode`, `naturalLanguageAnswer`, `naturalLanguageEvaluation`, `naturalLanguageLoading`, `naturalLanguageError`.

- [ ] **Step 1: Write failing tests and verify RED**

```javascript
it('preserves each draft while switching modes', async () => {
  await wrapper.get('[data-testid="answer-mode-natural"]').trigger('click');
  await wrapper.get('[data-testid="natural-language-answer"]').setValue('Ler e repetir');
  await wrapper.get('[data-testid="answer-mode-code"]').trigger('click');
  await wrapper.get('[data-testid="answer-mode-natural"]').trigger('click');
  expect(wrapper.get('[data-testid="natural-language-answer"]').element.value).toBe('Ler e repetir');
});

it('shows the reference flow only for score 81', async () => {
  api.evaluateNaturalLanguage.mockResolvedValue({ score: 81, isCorrect: true, studentMermaid, feedback: 'Boa lógica.', nodes: [], comparison: {} });
  await wrapper.get('[data-testid="evaluate-natural-language"]').trigger('click');
  expect(wrapper.find('[data-testid="natural-reference-flow"]').exists()).toBe(true);
});
```

Run `npm test -- --run src/tests/api-client.test.js src/tests/practice-view.test.js`; expect failure.

- [ ] **Step 2: Implement and verify GREEN**

```javascript
async function evaluateNaturalLanguage() {
  naturalLanguageLoading.value = true;
  try { naturalLanguageEvaluation.value = await props.api.evaluateNaturalLanguage(exercise.value.id, naturalLanguageAnswer.value); }
  catch (error) { naturalLanguageError.value = error.message; }
  finally { naturalLanguageLoading.value = false; }
}
```

Use a segmented selector. Clear result/error when prose changes. Always render learner Mermaid after a result; render reference Mermaid with `v-if="naturalLanguageEvaluation.isCorrect"`, in a two-column layout above 900px and stacked below. Re-run Vitest; commit `feat: add natural language practice mode`.

### Task 4: Full Verification

- [ ] Run `PYTHONPATH=backend pytest backend/tests -q`, then `cd frontend && npm test -- --run`, then `npm run build`.
- [ ] Confirm all suites and build pass; commit any test-only integration adjustment with `test: cover natural language practice flow`.
