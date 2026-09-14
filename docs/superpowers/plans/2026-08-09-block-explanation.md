# Block Explanation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let students request a short, contextual AI explanation for the selected reference-flow block without exposing the solution.

**Architecture:** `MermaidChart` continues to emit selection events only. `PracticeView` derives the selected stored block and its live state, then calls a dedicated API-client method on an explicit button click. Flask validates the exercise, block, state, and bounded student code before delegating to `OpenAIAssistantService`, which uses a non-solution pedagogical prompt.

**Tech Stack:** Vue 3, Vitest, Flask, pytest, OpenAI Chat Completions.

## Global Constraints

- The AI is called only by `Explicar bloco`, never by a Mermaid click or live editor update.
- The explanation is Brazilian Portuguese with at most two short sentences.
- It may cite structures or names actually present in student code.
- It must not provide Python, pseudocode, the expected expression, operator, constant, variable, exact output, or solution steps.
- The response is rendered below the reference flow, not in a modal, tooltip, or floating overlay.
- Green/orange live validation behavior and its progress counter remain unchanged.
- Server accepts only `pending`, `partial`, or `completed` as `blockState`, and caps `studentCode` at 12,000 characters.

---

### Task 1: Create the bounded AI explanation contract

**Files:**
- Modify: `backend/flow_live/ai.py`
- Test: `backend/tests/test_ai.py`

**Interfaces:**
- Consumes: exercise dict, stored block dict, `student_code: str`, `block_state: str`.
- Produces: `build_block_explanation_messages(...) -> list[dict]`, `BlockExplanationServiceError`, and `OpenAIAssistantService.create_block_explanation(...) -> str`.

- [ ] **Step 1: Write the failing prompt-contract test**

Add `test_block_explanation_prompt_uses_selected_block_and_prohibits_solution_details` to `backend/tests/test_ai.py`:

Extend the existing `from flow_live.ai import (...)` import with `build_block_explanation_messages`.

```python
def test_block_explanation_prompt_uses_selected_block_and_prohibits_solution_details():
    block = exercise_fixture()["blocks"][0]
    messages = build_block_explanation_messages(
        exercise_fixture(), block, "nota = int(input())", "partial"
    )

    system_prompt = messages[0]["content"]
    user_payload = json.loads(messages[1]["content"])

    assert "no máximo duas frases curtas" in system_prompt
    assert "Não escreva código Python ou pseudocódigo" in system_prompt
    assert "operador, constante, variável esperada" in system_prompt
    assert user_payload["block"] == {
        "id": "read_note", "label": "Ler nota", "kind": "input",
        "hint": "Leia a nota.", "rubric": {"allOf": [{"type": "call", "name": "input"}], "anyOf": []},
    }
    assert user_payload["blockState"] == "partial"
    assert user_payload["studentCode"] == "nota = int(input())"
    assert "segredo do gabarito" not in "\n".join(message["content"] for message in messages)
```

Add `test_openai_service_requests_short_block_explanation` using `FakeClient`:

```python
def test_openai_service_requests_short_block_explanation():
    service = OpenAIAssistantService(api_key="test", model="gpt-4o", client=FakeClient("Revise a leitura."))

    explanation = service.create_block_explanation(
        exercise_fixture(), exercise_fixture()["blocks"][0], "nota = input()", "pending"
    )

    assert explanation == "Revise a leitura."
    request = service.client.chat.completions.calls[0]
    assert request["temperature"] == 0.2
    assert request["max_tokens"] == 90

def test_openai_service_wraps_provider_errors_for_block_explanations():
    service = OpenAIAssistantService(api_key="test", model="gpt-4o", client=FailingClient())

    with pytest.raises(BlockExplanationServiceError):
        service.create_block_explanation(
            exercise_fixture(), exercise_fixture()["blocks"][0], "", "pending"
        )
```

- [ ] **Step 2: Run the new AI tests to verify failure**

Run: `PYTHONPATH=backend pytest backend/tests/test_ai.py -k "block_explanation" -q`

Expected: FAIL because the message builder and service method do not exist.

- [ ] **Step 3: Implement the message builder and service method**

Add this builder beside `build_hint_messages`:

```python
def build_block_explanation_messages(exercise, block, student_code, block_state):
    system = """
Você é um tutor de Python. Explique somente o bloco selecionado em português do Brasil,
com no máximo duas frases curtas. Você pode citar estruturas ou nomes que apareçam no
código do aluno. Se não houver evidência relacionada, explique a finalidade geral do bloco.
Não escreva código Python ou pseudocódigo. Não forneça a expressão, operador, constante,
variável esperada, saída exata, solução completa ou passos para chegar à solução.
Para estado parcial, indique apenas a categoria a revisar, sem nomear a substituição correta.
""".strip()
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": json.dumps({
            "prompt": exercise["prompt"],
            "block": {
                "id": block["id"], "label": block["label"], "kind": block["kind"],
                "hint": block["hint"], "rubric": block["rubric"],
            },
            "blockState": block_state,
            "studentCode": student_code,
        }, ensure_ascii=False)},
    ]
```

Define `BlockExplanationServiceError(RuntimeError)` beside `MissingAIConfiguration`. Add `create_block_explanation` to `OpenAIAssistantService`; use Chat Completions with `temperature=0.2`, `max_tokens=90`, and return stripped content. Follow the existing `create_hint` configuration check exactly, but wrap only the provider `chat.completions.create(...)` exception as `BlockExplanationServiceError("A IA não pôde explicar este bloco agora.")`.

- [ ] **Step 4: Run the focused tests to verify success**

Run: `PYTHONPATH=backend pytest backend/tests/test_ai.py -k "block_explanation" -q`

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/flow_live/ai.py backend/tests/test_ai.py
git commit -m "feat: add contextual block explanation prompt"
```

### Task 2: Expose the validated explanation endpoint

**Files:**
- Modify: `backend/flow_live/app.py`
- Modify: `backend/tests/test_api.py`

**Interfaces:**
- Consumes: `POST /api/exercises/<exercise_id>/blocks/<block_id>/explanation` JSON `{ "studentCode": string, "blockState": "pending" | "partial" | "completed" }`.
- Produces: `200 { "explanation": string }`, `400` for invalid payload or code size, `404` for unknown exercise/block, `503` for unavailable AI, and `502` for an unavailable AI provider.

- [ ] **Step 1: Write failing endpoint tests and fake assistant method**

Extend `FakeAssistant` in `backend/tests/test_api.py`:

```python
def create_block_explanation(self, exercise, block, student_code, block_state):
    return f"{block['label']} está em {block_state}."
```

Add these tests:

```python
def test_block_explanation_endpoint_returns_selected_context(assistant_client):
    exercise_id = create_approved_exercise(assistant_client)
    response = assistant_client.post(
        f"/api/exercises/{exercise_id}/blocks/read/explanation",
        json={"studentCode": "n = input()", "blockState": "partial"},
    )
    assert response.status_code == 200
    assert response.get_json()["explanation"] == "Ler número está em partial."

def test_block_explanation_endpoint_rejects_unknown_block(assistant_client):
    exercise_id = create_approved_exercise(assistant_client)
    response = assistant_client.post(
        f"/api/exercises/{exercise_id}/blocks/missing/explanation",
        json={"studentCode": "", "blockState": "pending"},
    )
    assert response.status_code == 404

def test_block_explanation_endpoint_rejects_invalid_state_and_oversized_code(assistant_client):
    exercise_id = create_approved_exercise(assistant_client)
    invalid_state = assistant_client.post(
        f"/api/exercises/{exercise_id}/blocks/read/explanation",
        json={"studentCode": "", "blockState": "unknown"},
    )
    oversized = assistant_client.post(
        f"/api/exercises/{exercise_id}/blocks/read/explanation",
        json={"studentCode": "x" * 12001, "blockState": "pending"},
    )
    assert invalid_state.status_code == 400
    assert oversized.status_code == 400

def test_block_explanation_endpoint_maps_missing_ai_to_503(tmp_path):
    class MissingAIBlockExplanationAssistant(FakeAssistant):
        def create_block_explanation(self, exercise, block, student_code, block_state):
            raise MissingAIConfiguration("OPENAI_API_KEY is not configured.")

    app = create_app({
        "TESTING": True,
        "DATABASE_PATH": str(tmp_path / "db.sqlite"),
        "GENERATOR": FakeGenerator(),
        "ASSISTANT": MissingAIBlockExplanationAssistant(),
    })
    client = app.test_client()
    exercise_id = create_approved_exercise(client)

    response = client.post(
        f"/api/exercises/{exercise_id}/blocks/read/explanation",
        json={"studentCode": "", "blockState": "pending"},
    )
    assert response.status_code == 503

def test_block_explanation_endpoint_maps_provider_failure_to_502(tmp_path):
    class FailedBlockExplanationAssistant(FakeAssistant):
        def create_block_explanation(self, exercise, block, student_code, block_state):
            raise BlockExplanationServiceError("A IA não pôde explicar este bloco agora.")

    app = create_app({
        "TESTING": True,
        "DATABASE_PATH": str(tmp_path / "db.sqlite"),
        "GENERATOR": FakeGenerator(),
        "ASSISTANT": FailedBlockExplanationAssistant(),
    })
    client = app.test_client()
    exercise_id = create_approved_exercise(client)

    response = client.post(
        f"/api/exercises/{exercise_id}/blocks/read/explanation",
        json={"studentCode": "", "blockState": "pending"},
    )
    assert response.status_code == 502
```

- [ ] **Step 2: Run endpoint tests to verify failure**

Run: `PYTHONPATH=backend pytest backend/tests/test_api.py -k "block_explanation" -q`

Expected: FAIL with 404 because the route does not exist.

- [ ] **Step 3: Implement the route before `/hint`**

Add a module constant near `clean`:

```python
MAX_BLOCK_EXPLANATION_CODE_LENGTH = 12000
BLOCK_EXPLANATION_STATES = {"pending", "partial", "completed"}
```

Implement the route:

```python
@app.post("/api/exercises/<exercise_id>/blocks/<block_id>/explanation")
def create_block_explanation(exercise_id, block_id):
    exercise = store.get_exercise(exercise_id)
    if exercise is None:
        return jsonify({"error": "Exercise not found."}), 404
    block = next((item for item in exercise["blocks"] if item["id"] == block_id), None)
    if block is None:
        return jsonify({"error": "Block not found."}), 404
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict) or not isinstance(payload.get("studentCode", ""), str):
        return jsonify({"error": "studentCode must be a string."}), 400
    student_code = payload.get("studentCode", "")
    block_state = payload.get("blockState")
    if block_state not in BLOCK_EXPLANATION_STATES:
        return jsonify({"error": "blockState is invalid."}), 400
    if len(student_code) > MAX_BLOCK_EXPLANATION_CODE_LENGTH:
        return jsonify({"error": "studentCode is too long."}), 400
    try:
        explanation = assistant.create_block_explanation(exercise, block, student_code, block_state)
    except MissingAIConfiguration as exc:
        return jsonify({"error": str(exc)}), 503
    except BlockExplanationServiceError as exc:
        return jsonify({"error": str(exc)}), 502
    return jsonify({"explanation": explanation})
```

- [ ] **Step 4: Run focused backend tests to verify success**

Run: `PYTHONPATH=backend pytest backend/tests/test_api.py -k "block_explanation" -q`

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/flow_live/app.py backend/tests/test_api.py
git commit -m "feat: expose block explanation endpoint"
```

### Task 3: Add the frontend API client request

**Files:**
- Modify: `frontend/src/api/client.js`
- Modify: `frontend/src/tests/api-client.test.js`

**Interfaces:**
- Consumes: `ApiClient.requestBlockExplanation(exerciseId, blockId, payload)`.
- Produces: the backend object `{ explanation: string }` unchanged for the view.

- [ ] **Step 1: Write the failing API client test**

Add to `frontend/src/tests/api-client.test.js`:

```js
it('requests a contextual explanation for the selected block', async () => {
  global.fetch = vi.fn(async () => ({
    ok: true,
    json: async () => ({ explanation: 'Revise a leitura da entrada.' }),
  }));
  const client = new ApiClient('http://localhost:4000');

  const response = await client.requestBlockExplanation('e 1', 'read/input', {
    studentCode: 'nota = input()',
    blockState: 'partial',
  });

  expect(response).toEqual({ explanation: 'Revise a leitura da entrada.' });
  expect(fetch).toHaveBeenCalledWith(
    'http://localhost:4000/api/exercises/e%201/blocks/read%2Finput/explanation',
    expect.objectContaining({
      method: 'POST',
      body: JSON.stringify({ studentCode: 'nota = input()', blockState: 'partial' }),
    }),
  );
});
```

- [ ] **Step 2: Run the client test to verify failure**

Run: `cd frontend && npm test -- --run src/tests/api-client.test.js`

Expected: FAIL because `requestBlockExplanation` does not exist.

- [ ] **Step 3: Implement the API client method**

Add beside `requestHint`:

```js
async requestBlockExplanation(exerciseId, blockId, payload) {
  return this.request(
    `/api/exercises/${encodeURIComponent(exerciseId)}/blocks/${encodeURIComponent(blockId)}/explanation`,
    { method: 'POST', body: JSON.stringify(payload) },
  );
}
```

- [ ] **Step 4: Run the focused API client test to verify success**

Run: `cd frontend && npm test -- --run src/tests/api-client.test.js`

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/api/client.js frontend/src/tests/api-client.test.js
git commit -m "feat: add block explanation client request"
```

### Task 4: Render selected-block explanations below the reference flow

**Files:**
- Modify: `frontend/src/views/PracticeView.vue`
- Modify: `frontend/src/tests/practice-view.test.js`

**Interfaces:**
- Consumes: Mermaid `node-click` event, `validation.completedNodeIds`, `validation.partialNodeIds`, and `api.requestBlockExplanation`.
- Produces: selected block button, contextual explanation, loading state, and retryable inline error below `data-testid="reference-flow"`.

- [ ] **Step 1: Write the failing practice-view test**

Add a helper under `partialNodeIds`:

```js
function selectedBlockPayload(blockState = 'partial') {
  return {
    studentCode: 'valor = int(input())\nif valor != 0:\n    print(valor)',
    blockState,
  };
}
```

Add an integration test with a valid structural exercise and `MermaidChart: false` or the real component stub that emits `node-click`:

```js
it('requests and renders a short explanation for the selected reference block', async () => {
  const api = {
    getExercise: vi.fn(async () => preciseSalesExercise),
    requestBlockExplanation: vi.fn(async () => ({ explanation: 'Você já criou uma condição; revise como ela controla o fluxo.' })),
    requestHint: vi.fn(), requestFinalReview: vi.fn(),
  };
  const workerClient = {
    generateFlowTree: vi.fn(async () => ({
      syntaxOk: true,
      tree: astModule([
        astInputAssignment('valor', 1),
        astControl('If', astComparison('valor', 'NotEq', 0, 2), [astPrint('valor', 3)], 2),
      ]),
    })),
    runCode: vi.fn(),
    terminate: vi.fn(),
  };
  const wrapper = mount(PracticeView, {
    props: { api, exerciseId: 'sales-1', workerClient },
    global: { stubs: { MermaidChart: true } },
  });
  await flushPromises();
  await wrapper.get('textarea[aria-label="Código Python do aluno"]').setValue(selectedBlockPayload().studentCode);
  await flushLiveAnalysis();

  await wrapper.findComponent(MermaidChart).vm.$emit('node-click', { nodeId: 'C', label: 'Loop' });
  await wrapper.get('[data-testid="explain-block-button"]').trigger('click');
  await flushPromises();

  expect(api.requestBlockExplanation).toHaveBeenCalledWith('sales-1', 'loop-sales', selectedBlockPayload());
  expect(wrapper.get('[data-testid="block-explanation"]').text()).toContain('Você já criou uma condição');
});
```

Add a second test where the API rejects; assert the loading label is used during the deferred request and `[data-testid="block-explanation-error"]` contains the error after rejection. Add a terminal-node click assertion that no explain button is rendered when the selected node has no corresponding block.

- [ ] **Step 2: Run the practice-view test to verify failure**

Run: `cd frontend && npm test -- --run src/tests/practice-view.test.js`

Expected: FAIL because no `Explicar bloco` control or selected-block request exists.

- [ ] **Step 3: Implement selected block, state, request, and rendering**

In the script, add refs:

```js
const blockExplanation = ref('');
const blockExplanationError = ref('');
const blockExplanationLoading = ref(false);
const explainedBlockId = ref('');
```

Add computed values:

```js
const selectedBlock = computed(() => exercise.value?.blocks?.find(
  (block) => block.mermaidNodeId === activeNode.value?.nodeId,
) || null);
const selectedBlockState = computed(() => {
  if (!selectedBlock.value) return 'pending';
  if (validation.value.completedBlockIds.includes(selectedBlock.value.id)) return 'completed';
  if (validation.value.partialBlockIds.includes(selectedBlock.value.id)) return 'partial';
  return 'pending';
});
```

Replace the inline node-click assignment with `selectReferenceNode(event)`, which stores `activeNode`, clears error, and clears `blockExplanation`/`explainedBlockId` when the selected block changes. Add `requestBlockExplanation()` that returns early without an exercise or selected stored block, sends `{ studentCode: studentCode.value, blockState: selectedBlockState.value }`, stores the response and selected ID, and exposes a concise `Não foi possível explicar este bloco. Tente novamente.` error on rejection. Always clear `blockExplanationLoading` in `finally`.

Below `data-testid="reference-flow"`, add a compact unframed section shown when `selectedBlock` exists. It includes selected label, a button with `data-testid="explain-block-button"`, loading copy `Explicando...`, and a response paragraph only when `explainedBlockId === selectedBlock.id`. Use `data-testid="block-explanation"` and `data-testid="block-explanation-error"` for stable tests. Keep `MermaidChart` API-free and use `@node-click="selectReferenceNode"`.

Add local scoped CSS that follows existing panel typography, has no floating positioning, and keeps the explanation readable below the diagram.

- [ ] **Step 4: Run the focused view tests to verify success**

Run: `cd frontend && npm test -- --run src/tests/practice-view.test.js`

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/views/PracticeView.vue frontend/src/tests/practice-view.test.js
git commit -m "feat: explain selected flow blocks"
```

### Task 5: Verify the complete feature

**Files:**
- No source changes expected.

- [ ] **Step 1: Run the backend test suite**

Run: `PYTHONPATH=backend pytest backend/tests -q`

Expected: PASS.

- [ ] **Step 2: Run all frontend tests**

Run: `cd frontend && npm test -- --run`

Expected: PASS.

- [ ] **Step 3: Build the frontend**

Run: `cd frontend && npm run build`

Expected: exit code 0.

- [ ] **Step 4: Test the live UI manually**

1. Start the backend and frontend.
2. Open an exercise with structural rubrics and click a non-terminal gabarito block.
3. Confirm the button appears below the flow without an API call yet.
4. Enter partial Python, click `Explicar bloco`, and confirm the returned text is under the flow, short, contextual, and contains no code.
5. Click a terminal block and confirm no explain control appears.
6. Simulate or observe an API error and confirm retry remains possible.

- [ ] **Step 5: Verify the working tree**

Run: `git status --short`

Expected: no unexpected files after the task commits.
