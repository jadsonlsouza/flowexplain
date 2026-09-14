# Student Flow Comparison Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add explicit AST and AI buttons that generate student-code flowcharts, preserve them in a collapsible tab panel, and compare each flow with the always-visible abstract reference flowchart.

**Architecture:** Pyodide serializes a focused Python AST only when requested; pure frontend modules convert that tree into a flow model/Mermaid and compare it with the exercise blocks. A new Flask endpoint asks OpenAI for an abstract student flow and validates a strict shared contract before returning it. A focused Vue panel owns generated results, stale state, tabs, loading, errors, and race protection while `PracticeView` keeps the reference flow unchanged on the left.

**Tech Stack:** Vue 3, Vite, Vitest, Pyodide/Python `ast`, Mermaid, Flask, pytest, OpenAI JSON responses.

## Global Constraints

- The abstract reference flowchart remains visible in the left column and keeps its existing live green-node behavior.
- AST and AI generation occur only after an explicit button click.
- Switching tabs and collapsing or reopening the panel never regenerates a flow.
- The backend must not include `referenceCode` in the abstract-flow prompt.
- Generated student flows live only in frontend session state and are not written to SQLite.
- Editing code after generation preserves the result and marks it `Desatualizado`.
- Preserve all pre-existing uncommitted changes; stage only files named by the active task.
- Before each task, record which listed files are already dirty. If a task's new hunks cannot be staged separately without including pre-existing changes, skip that task's commit step and leave the combined file uncommitted for explicit user review.
- Follow test-driven development: verify each new test fails for the expected missing behavior before production edits.

---

### Task 1: Explicit Pyodide AST flow protocol

**Files:**
- Modify: `frontend/src/workers/pyodideWorker.js`
- Modify: `frontend/src/lib/pyodideWorkerClient.js`
- Modify: `frontend/src/tests/practice-view.test.js`

**Interfaces:**
- Consumes: existing worker request envelope `{ requestId, type, payload }`.
- Produces: `workerClient.generateFlowTree(code): Promise<{ syntaxOk: boolean, tree?: AstNode, error?: string }>`.
- `AstNode` shape: `{ type: string, lineno?: number, endLineno?: number, fields: Record<string, unknown> }` with nested nodes and arrays.

- [ ] **Step 1: Write the failing worker-client test**

Extend the fake worker so it records messages, then add:

```js
it('requests a flow tree only through the explicit flow action', async () => {
  const worker = new FakeWorker();
  const client = createWorkerClient(worker);

  await client.generateFlowTree('print(10)');

  expect(worker.lastMessage).toMatchObject({
    type: 'flow',
    payload: { code: 'print(10)' },
  });
});
```

- [ ] **Step 2: Run the focused test and verify RED**

Run: `cd frontend && npm test -- --run src/tests/practice-view.test.js -t "explicit flow action"`

Expected: FAIL because `generateFlowTree` does not exist.

- [ ] **Step 3: Add the client method and worker action**

Add to the client:

```js
generateFlowTree(code) {
  return request('flow', { code }, pyodideReady ? 5000 : 30000).then((result) => {
    pyodideReady = true;
    return result;
  });
},
```

In the worker, route `type === 'flow'` to `parseFlowTree(pyodide, code)`. The Python block must call `ast.parse`, recursively serialize only AST fields through `ast.iter_fields`, include `lineno`/`end_lineno`, and return a controlled syntax error using the same Portuguese format as live analysis.

```python
def serialize_node(value):
    if isinstance(value, ast.AST):
        return {
            "type": type(value).__name__,
            "lineno": getattr(value, "lineno", None),
            "endLineno": getattr(value, "end_lineno", None),
            "fields": {name: serialize_node(child) for name, child in ast.iter_fields(value)},
        }
    if isinstance(value, list):
        return [serialize_node(item) for item in value]
    return value if isinstance(value, (str, int, float, bool)) or value is None else str(value)
```

- [ ] **Step 4: Run focused and existing worker-client tests**

Run: `cd frontend && npm test -- --run src/tests/practice-view.test.js -t "pyodide worker client"`

Expected: PASS.

- [ ] **Step 5: Commit only Task 1 files**

```bash
git add frontend/src/workers/pyodideWorker.js frontend/src/lib/pyodideWorkerClient.js frontend/src/tests/practice-view.test.js
git commit -m "feat: expose explicit student ast flow action"
```

### Task 2: Pure AST-to-flow model and Mermaid conversion

**Files:**
- Create: `frontend/src/lib/studentFlow.js`
- Create: `frontend/src/tests/student-flow.test.js`

**Interfaces:**
- Consumes: serialized `AstNode` from Task 1.
- Produces: `buildStudentFlow(tree): { mermaid, nodes, edges, comparison }`.
- Node shape: `{ id, label, kind, lines, evidence }`.
- Edge shape: `{ from, to, label }`.

- [ ] **Step 1: Write failing tests for sequence and shapes**

Use a small fixture builder and assert real output:

```js
it('builds input, process, and output nodes with traceable lines', () => {
  const flow = buildStudentFlow(moduleNode([
    assignNode('nota', callNode('input', 1), 1),
    assignNode('dobro', binOpNode('nota', 'Mult', 2), 2),
    exprNode(callNode('print', 3), 3),
  ]));

  expect(flow.nodes.map(({ kind }) => kind)).toEqual(['start', 'input', 'process', 'output', 'end']);
  expect(flow.nodes[1].lines).toEqual([1]);
  expect(flow.mermaid).toContain('[/"Ler entrada em nota"/]');
  expect(flow.mermaid).toContain('[/"Exibir saída"/]');
});
```

- [ ] **Step 2: Run and verify RED**

Run: `cd frontend && npm test -- --run src/tests/student-flow.test.js`

Expected: FAIL because `studentFlow.js` does not exist.

- [ ] **Step 3: Implement the focused flow builder**

Implement stable `S1`, `S2`, ... IDs, Mermaid label escaping, and shape mapping:

```js
const shapeFor = {
  start: (id, label) => `${id}(["${label}"])`,
  end: (id, label) => `${id}(["${label}"])`,
  input: (id, label) => `${id}[/"${label}"/]`,
  output: (id, label) => `${id}[/"${label}"/]`,
  decision: (id, label) => `${id}{"${label}"}`,
  process: (id, label) => `${id}["${label}"]`,
};
```

Recognize `Assign`/`AnnAssign`/`AugAssign`, `input`, `print`, `append`, and generic calls. Attach evidence compatible with existing rubrics, such as `{ type: 'call', name: 'input' }`, `{ type: 'assignment' }`, and `{ type: 'accumulation' }`.

- [ ] **Step 4: Add failing tests for branches and loops**

```js
it('connects if branches and loop backs with named edges', () => {
  const flow = buildStudentFlow(moduleNode([
    ifNode(compareNode('nota', 'GtE', 7), [printNode('Aprovado')], [printNode('Reprovado')], 1),
    forNode('item', callNode('range', 4), [appendNode('valores', 'item', 5)], 4),
  ]));

  expect(flow.edges).toEqual(expect.arrayContaining([
    expect.objectContaining({ label: 'Sim' }),
    expect.objectContaining({ label: 'Não' }),
    expect.objectContaining({ label: 'Repetir' }),
  ]));
});
```

Run the focused file and confirm the new test fails because branches/loop backs are missing.

- [ ] **Step 5: Implement `If`, `For`, `While`, `FunctionDef`, and `Return`**

Use a recursive block builder returning entry and exit node IDs. Join `if` branches at the next shared node, connect loop body exits back to the loop decision, and connect the `Não` path to the next statement. Keep function definitions as a process node followed by their body for the introductory visualization.

- [ ] **Step 6: Run the complete student-flow tests**

Run: `cd frontend && npm test -- --run src/tests/student-flow.test.js`

Expected: PASS.

- [ ] **Step 7: Commit Task 2 files**

```bash
git add frontend/src/lib/studentFlow.js frontend/src/tests/student-flow.test.js
git commit -m "feat: convert python ast into mermaid flow"
```

### Task 3: Deterministic local comparison

**Files:**
- Create: `frontend/src/lib/flowComparison.js`
- Create: `frontend/src/tests/flow-comparison.test.js`

**Interfaces:**
- Consumes: `compareStudentFlow(studentFlow, referenceBlocks)`.
- Produces: `{ matches, missingReferenceNodeIds, extraStudentNodeIds, pathDifferences, summary }`.

- [ ] **Step 1: Write failing match/missing/extra tests**

```js
it('matches each student evidence once and reports missing and extra nodes', () => {
  const comparison = compareStudentFlow(studentFlow, referenceBlocks);

  expect(comparison.matches).toEqual([
    expect.objectContaining({ studentNodeId: 'S2', referenceNodeId: 'B' }),
  ]);
  expect(comparison.missingReferenceNodeIds).toContain('C');
  expect(comparison.extraStudentNodeIds).toContain('S3');
});
```

Fixtures must include one input reference block, one output reference block, one student input, and one unrelated process.

- [ ] **Step 2: Run and verify RED**

Run: `cd frontend && npm test -- --run src/tests/flow-comparison.test.js`

Expected: FAIL because the comparison module does not exist.

- [ ] **Step 3: Implement evidence and kind matching**

Match each nonterminal student node at most once. Score candidates by exact evidence match, compatible kind, and normalized label tokens; choose the highest score and preserve reference block order. Reuse the existing rubric vocabulary without importing stateful evidence-budget logic.

- [ ] **Step 4: Add a failing order/path test**

```js
it('reports an inverted matched order as a path difference', () => {
  const comparison = compareStudentFlow(reversedStudentFlow, referenceBlocks);
  expect(comparison.pathDifferences).toContainEqual(expect.objectContaining({ type: 'order' }));
});
```

- [ ] **Step 5: Implement inversion and decision-path checks**

Compare the matched student-node sequence with reference block order. Report inversions and decision nodes without expected `Sim`/`Não` coverage. Do not classify extra nodes as errors.

- [ ] **Step 6: Run comparison and student-flow tests**

Run: `cd frontend && npm test -- --run src/tests/flow-comparison.test.js src/tests/student-flow.test.js`

Expected: PASS.

- [ ] **Step 7: Commit Task 3 files**

```bash
git add frontend/src/lib/flowComparison.js frontend/src/tests/flow-comparison.test.js
git commit -m "feat: compare student and reference flows locally"
```

### Task 4: Abstract-flow prompt, service, and strict validation

**Files:**
- Modify: `backend/flow_live/ai.py`
- Create: `backend/flow_live/student_flow_validation.py`
- Modify: `backend/tests/test_ai.py`
- Create: `backend/tests/test_student_flow_validation.py`

**Interfaces:**
- Produces: `build_student_flow_messages(exercise, student_code)`.
- Produces: `OpenAIAssistantService.generate_student_flow(exercise, student_code)`.
- Produces: `normalize_student_flow_payload(data, reference_node_ids)`.

- [ ] **Step 1: Write a failing prompt privacy test**

```python
def test_student_flow_prompt_uses_reference_flow_but_not_reference_code():
    messages = build_student_flow_messages(exercise_fixture(), "print('aluno')")
    combined = "\n".join(message["content"] for message in messages)

    assert exercise_fixture()["mermaid"] in combined
    assert "print('segredo do gabarito')" not in combined
    assert "studentCode" in combined
```

- [ ] **Step 2: Run and verify RED**

Run: `PYTHONPATH=backend python -m pytest backend/tests/test_ai.py -k student_flow_prompt -q`

Expected: FAIL because the message builder does not exist.

- [ ] **Step 3: Implement the prompt and service method**

Use `response_format={"type": "json_object"}`, temperature `0.2`, and the existing Mermaid rules. Require `mermaid`, `nodes`, `edges`, and `comparison`. Explicitly prohibit source code in node labels and state that extra steps are informational.

- [ ] **Step 4: Write failing normalization tests**

Cover a valid result and rejection of: non-`flowchart` Mermaid, duplicate node IDs, edges with unknown IDs, match IDs absent from student/reference nodes, and non-list comparison fields.

```python
with pytest.raises(StudentFlowPayloadError, match="unknown student node"):
    normalize_student_flow_payload(payload_with_orphan_match(), {"B", "C"})
```

- [ ] **Step 5: Implement strict normalization**

Validate allowed kinds `{start, end, input, output, process, decision, loop, function}`; normalize `lines` to positive integers; sanitize labels with `clean_mermaid_label`; validate all edge and comparison references; return a new normalized object without unknown fields.

- [ ] **Step 6: Run AI and normalization tests**

Run: `PYTHONPATH=backend python -m pytest backend/tests/test_ai.py backend/tests/test_student_flow_validation.py -q`

Expected: PASS.

- [ ] **Step 7: Commit Task 4 files**

```bash
git add backend/flow_live/ai.py backend/flow_live/student_flow_validation.py backend/tests/test_ai.py backend/tests/test_student_flow_validation.py
git commit -m "feat: generate validated abstract student flows"
```

### Task 5: Flask endpoint and frontend API client

**Files:**
- Modify: `backend/flow_live/app.py`
- Modify: `backend/tests/test_api.py`
- Modify: `frontend/src/api/client.js`
- Modify: `frontend/src/tests/api-client.test.js`

**Interfaces:**
- Endpoint: `POST /api/exercises/<exercise_id>/student-flow` with `{ studentCode }`.
- Response: `{ flow: StudentFlow }`.
- Client: `api.generateStudentFlow(exerciseId, { studentCode })`.

- [ ] **Step 1: Write failing endpoint tests**

Add `FakeAssistant.generate_student_flow` and test success, missing exercise `404`, blank code `400`, syntax error `422`, missing AI configuration `503`, and invalid generated payload `422`.

```python
response = assistant_client.post(
    f"/api/exercises/{exercise_id}/student-flow",
    json={"studentCode": "nota = input()"},
)
assert response.status_code == 200
assert response.get_json()["flow"]["nodes"][0]["id"] == "S1"
```

- [ ] **Step 2: Run and verify RED**

Run: `PYTHONPATH=backend python -m pytest backend/tests/test_api.py -k student_flow -q`

Expected: FAIL with `404` because the route does not exist.

- [ ] **Step 3: Implement the endpoint**

Validate nonblank code, call `ast.parse` without executing it, call the assistant, normalize against `extract_mermaid_node_ids(exercise["mermaid"])`, and map errors to the status codes above.

- [ ] **Step 4: Write the failing client test**

```js
it('requests an abstract student flow for the current code', async () => {
  const client = new ApiClient('http://localhost:4000');
  await client.generateStudentFlow('e 1', { studentCode: 'print(1)' });
  expect(fetch).toHaveBeenCalledWith(
    'http://localhost:4000/api/exercises/e%201/student-flow',
    expect.objectContaining({ method: 'POST', body: JSON.stringify({ studentCode: 'print(1)' }) }),
  );
});
```

- [ ] **Step 5: Implement `generateStudentFlow` and run focused suites**

Run:

```bash
PYTHONPATH=backend python -m pytest backend/tests/test_api.py -k student_flow -q
cd frontend && npm test -- --run src/tests/api-client.test.js
```

Expected: PASS.

- [ ] **Step 6: Commit Task 5 files**

```bash
git add backend/flow_live/app.py backend/tests/test_api.py frontend/src/api/client.js frontend/src/tests/api-client.test.js
git commit -m "feat: expose abstract student flow endpoint"
```

### Task 6: Collapsible student analysis panel

**Files:**
- Create: `frontend/src/components/StudentFlowPanel.vue`
- Create: `frontend/src/tests/student-flow-panel.test.js`
- Modify: `frontend/src/style.css`

**Interfaces:**
- Props: `api`, `exercise`, `studentCode`, `workerClient`.
- Uses: `buildStudentFlow`, `compareStudentFlow`, `api.generateStudentFlow`, `workerClient.generateFlowTree`.
- Owns: generated flows, captured code versions, tab, comparison mode, open state, per-generator loading/error, and request IDs.

- [ ] **Step 1: Write failing click-only generation tests**

Mount the component with stubs and assert that mounting, tab changes, and collapse toggles do not call either generator. Then click each button and assert exactly one call.

```js
expect(workerClient.generateFlowTree).not.toHaveBeenCalled();
await wrapper.get('[data-testid="generate-ast"]').trigger('click');
expect(workerClient.generateFlowTree).toHaveBeenCalledTimes(1);
```

- [ ] **Step 2: Run and verify RED**

Run: `cd frontend && npm test -- --run src/tests/student-flow-panel.test.js`

Expected: FAIL because the component does not exist.

- [ ] **Step 3: Implement the panel shell and generation states**

Use icon buttons with `ChevronUp`/`ChevronDown` for collapse, text commands for the two clear generation actions, and accessible tab buttons. Render `MermaidChart` only when a flow exists. Show empty, loading, error, and generated states independently.

- [ ] **Step 4: Add failing preservation and stale-state tests**

Verify generated content survives tab changes and collapse/reopen; button text becomes `Gerar novamente`; changing the `studentCode` prop displays `Desatualizado` without a new request.

- [ ] **Step 5: Implement captured-code and race protection**

Store `sourceCode` with each result. Use a monotonically increasing request ID for AST and another for AI; ignore completion when its ID is no longer current. Keep the last successful result when a later generation fails.

- [ ] **Step 6: Add failing comparison-tab tests**

Generate both flows, select `AST` and `Abstrato` through a segmented control, and assert the four sections render: correspondentes, ausentes, extras, and diferenças de caminho.

- [ ] **Step 7: Implement the comparison presentation and responsive styling**

Use a compact legend and unframed lists. Green denotes matched, yellow denotes partial/path difference, gray denotes missing, and blue-gray denotes extra/informational. Do not present extras as automatic errors.

- [ ] **Step 8: Run the component suite**

Run: `cd frontend && npm test -- --run src/tests/student-flow-panel.test.js`

Expected: PASS.

- [ ] **Step 9: Commit Task 6 files**

```bash
git add frontend/src/components/StudentFlowPanel.vue frontend/src/tests/student-flow-panel.test.js frontend/src/style.css
git commit -m "feat: add collapsible student flow analysis panel"
```

### Task 7: Practice integration and end-to-end verification

**Files:**
- Modify: `frontend/src/views/PracticeView.vue`
- Modify: `frontend/src/tests/practice-view.test.js`
- Modify: `README.md`

**Interfaces:**
- `PracticeView` passes its existing `api`, loaded `exercise`, `studentCode`, and shared `workerClient` into `StudentFlowPanel`.
- The existing left-side `MermaidChart` and live validation remain unchanged.

- [ ] **Step 1: Write the failing integration test**

Do not stub the left Mermaid chart by the same name as the new panel. Assert the reference chart still receives `exercise.mermaid`, and the panel receives current code.

```js
expect(wrapper.find('[data-testid="reference-flow"]').exists()).toBe(true);
expect(wrapper.findComponent(StudentFlowPanel).props('studentCode')).toBe('print(10)');
```

- [ ] **Step 2: Run and verify RED**

Run: `cd frontend && npm test -- --run src/tests/practice-view.test.js -t "student flow panel"`

Expected: FAIL because `StudentFlowPanel` is not integrated.

- [ ] **Step 3: Integrate without moving the reference flow**

Add `data-testid="reference-flow"` to the left chart wrapper and place `StudentFlowPanel` below `PythonEditor` in the right column. Pass the already-created worker client so only one worker exists and `PracticeView` remains its lifecycle owner.

- [ ] **Step 4: Document the two explicit generators**

Update the README usage flow to mention the fixed reference flow, `Gerar fluxo AST`, `Gerar fluxo abstrato`, stale results, and comparison meanings.

- [ ] **Step 5: Run all frontend and backend tests**

Run:

```bash
PYTHONPATH=backend python -m pytest backend/tests -q
cd frontend && npm test -- --run
```

Expected: all tests pass with zero failures.

- [ ] **Step 6: Run the production build**

Run: `cd frontend && npm run build`

Expected: exit code `0` and generated `dist/` assets.

- [ ] **Step 7: Start both local servers and perform browser verification**

Start backend on `http://127.0.0.1:4000` and frontend on an available Vite port. Verify desktop and mobile widths:

- reference flow remains visible on the left at desktop width;
- AST generation happens only by click;
- AI generation happens only by click;
- generated diagrams remain after switching tabs and collapsing;
- editing code shows `Desatualizado`;
- `Gerar novamente` replaces the initial command after success;
- comparison switches between AST and abstract results;
- no controls overlap and Mermaid text remains legible.

- [ ] **Step 8: Commit Task 7 files**

```bash
git add frontend/src/views/PracticeView.vue frontend/src/tests/practice-view.test.js README.md
git commit -m "feat: integrate student flow comparison in practice"
```

- [ ] **Step 9: Review final diff and verification evidence**

Run:

```bash
git diff --check
git status --short
git log --oneline -8
```

Confirm only intended files were committed and report any unrelated pre-existing modifications separately.
