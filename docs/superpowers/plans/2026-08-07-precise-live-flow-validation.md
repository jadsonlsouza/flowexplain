# Precise Live Flow Validation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make a Mermaid block turn green only when the student's Python AST satisfies the exact required structure, operator, constant, scope, and variable relationships while allowing arbitrary variable names.

**Architecture:** The AI generates strict structural rubrics when an exercise is created or upgraded. The browser parses student code locally, converts the serialized Python AST into contextual facts, and matches all required facts with shared variable and node bindings. No AI request runs while the student types.

**Tech Stack:** Flask, SQLite, OpenAI JSON responses, Vue 3, Vitest, Pyodide Python AST, Mermaid.

## Global Constraints

- The live validation remains local and deterministic.
- `While`, `For`, and `If` are exact and never interchangeable unless an explicit `anyOf` alternative says so.
- `==` and `!=` are never equivalent; symbol aliases such as `NotEq` and `!=` are only canonical spellings of the same operator.
- Variable names are free, but bindings between input, condition, accumulation, and repeated input must remain consistent.
- A malformed, empty, or legacy-only rubric fails closed and leaves the block pending.
- Existing syntax-error behavior preserves the last valid progress and displays the parser error.
- Do not add a new runtime dependency.

---

## File Structure

- `backend/flow_live/validation.py`: normalize and strictly validate the structural rubric contract.
- `backend/flow_live/ai.py`: instruct the exercise generator and rubric upgrader to produce exact structural requirements.
- `backend/flow_live/app.py`: expose an explicit rubric-upgrade endpoint.
- `backend/flow_live/storage.py`: replace exercise blocks without changing approved prompt, code, Mermaid, or examples.
- `frontend/src/lib/astFacts.js`: convert a serialized Python AST into contextual facts.
- `frontend/src/lib/structuralMatcher.js`: match `allOf` and `anyOf` requirement groups with shared bindings.
- `frontend/src/lib/liveValidator.js`: orchestrate block completion and preserve the existing return shape.
- `frontend/src/workers/pyodideWorker.js`: continue parsing Python and returning the serialized tree; no semantic matching lives in the worker.
- `frontend/src/views/PracticeView.vue`: parse on edit, extract facts, evaluate blocks, and offer a one-time upgrade for legacy exercises.
- `frontend/src/api/client.js`: call the rubric-upgrade endpoint.

### Structural Rubric Contract

A rubric has required base requirements and optional complete alternatives:

```json
{
  "allOf": [
    {"type": "ast_node", "node": "While", "bindNode": "sales_loop"},
    {
      "type": "comparison",
      "name": "!=",
      "constant": 0,
      "variableBind": "sale",
      "ownerRef": "sales_loop"
    }
  ],
  "anyOf": [
    {"allOf": [{"type": "operator", "name": "+="}]},
    {"allOf": [{"type": "accumulation", "form": "self_add"}]}
  ]
}
```

The rubric is satisfied when every item in `allOf` matches and, when `anyOf` is non-empty, every item in at least one alternative group's `allOf` matches. Bindings use symbolic role names generated from the reference solution, never literal variable names that the student must copy.

The design's `same_variable` relationship is implemented by reusing the same symbolic name across `targetBind`, `variableRef`, `sourceRef`, and related fields. This makes the relationship explicit without adding a separate fact that could be matched outside its structural context.

Allowed requirement fields:

- `ast_node`: `node`, optional `bindNode`, `insideRef`, `role`.
- `comparison`: `name`, optional `constant`, `variableBind`, `variableRef`, `ownerRef`, `insideRef`.
- `call`: `name`, optional `targetBind`, `targetRef`, `insideRef`, `role`.
- `assignment`: optional `targetBind`, `targetRef`, `constant`, `insideRef`.
- `accumulation`: optional `targetBind`, `targetRef`, `sourceBind`, `sourceRef`, `insideRef`, `form`.
- `operator`: `name`, optional `insideRef`.
- `output_text`: `value`.

---

### Task 1: Enforce the Structural Rubric Contract

**Files:**
- Modify: `backend/flow_live/validation.py:202`
- Modify: `backend/tests/test_validation.py:165`
- Modify: `backend/flow_live/ai.py:14`
- Modify: `backend/tests/test_ai.py`

**Interfaces:**
- Produces: `normalize_rubric(rubric: object) -> {allOf: list, anyOf: list}` for valid rubrics or `{allOf: [], anyOf: [], legacy: true}` for stored legacy data.
- Produces: `GeneratedPayloadError` for malformed structural requirements in generated exercises.
- Produces: an exercise-generation prompt that emits only the structural contract.
- Consumed by: exercise creation, draft update, approval, and Task 5 rubric upgrades.

- [ ] **Step 1: Replace the permissive normalization tests with failing structural-contract tests**

```python
def test_normalize_keeps_valid_structural_rubric():
    payload = valid_payload()
    payload["blocks"][0]["rubric"] = {
        "allOf": [
            {"type": "call", "name": "input", "targetBind": "number"},
            {"type": "assignment", "targetRef": "number"},
        ],
        "anyOf": [],
    }

    normalized = normalize_generated_payload(payload, "Prompt", "n = int(input())")

    assert normalized["blocks"][0]["rubric"] == payload["blocks"][0]["rubric"]


def test_normalize_rejects_accepted_evidence_in_generated_payloads():
    payload = valid_payload()
    payload["blocks"][0]["rubric"] = {
        "acceptedEvidence": [{"type": "call", "name": "input"}]
    }

    with pytest.raises(GeneratedPayloadError, match="legacy rubric requires regeneration"):
        normalize_generated_payload(payload, "Prompt", "n = int(input())")


def test_normalize_rejects_unknown_requirement_fields():
    payload = valid_payload()
    payload["blocks"][0]["rubric"] = {
        "allOf": [{"type": "comparison", "name": "!=", "approximate": True}],
        "anyOf": [],
    }

    with pytest.raises(GeneratedPayloadError, match="unknown rubric field: approximate"):
        normalize_generated_payload(payload, "Prompt", "while n != 0: pass")
```

- [ ] **Step 2: Run the focused backend tests and verify RED**

Run: `PYTHONPATH=backend pytest backend/tests/test_validation.py -q`

Expected: FAIL because `normalize_rubric` still emits `acceptedEvidence` and accepts unknown fields.

- [ ] **Step 3: Implement strict normalization**

Add explicit allowed-field maps and normalize alternative groups:

```python
REQUIREMENT_FIELDS = {
    "ast_node": {"type", "node", "bindNode", "insideRef", "role"},
    "comparison": {"type", "name", "constant", "variableBind", "variableRef", "ownerRef", "insideRef"},
    "call": {"type", "name", "targetBind", "targetRef", "insideRef", "role"},
    "assignment": {"type", "targetBind", "targetRef", "constant", "insideRef"},
    "accumulation": {"type", "targetBind", "targetRef", "sourceBind", "sourceRef", "insideRef", "form"},
    "operator": {"type", "name", "insideRef"},
    "output_text": {"type", "value"},
}


def normalize_rubric(rubric):
    if not isinstance(rubric, dict):
        return {"allOf": [], "anyOf": [], "legacy": True}
    if "acceptedEvidence" in rubric and "allOf" not in rubric:
        return {"allOf": [], "anyOf": [], "legacy": True}
    all_of = normalize_requirements(rubric.get("allOf", []), "rubric.allOf")
    any_of = [
        {"allOf": normalize_requirements(group.get("allOf", []), f"rubric.anyOf[{index}].allOf")}
        for index, group in enumerate(require_list(rubric.get("anyOf", []), "rubric.anyOf"))
        if isinstance(group, dict)
    ]
    if not all_of and not any_of:
        raise GeneratedPayloadError("rubric must contain structural requirements.")
    return {"allOf": all_of, "anyOf": any_of}
```

`normalize_requirements` must reject unknown requirement types, unknown keys, missing `node` for `ast_node`, missing `name` for `comparison`, `call`, and `operator`, and missing `value` for `output_text`.

After `normalize_rubric`, `normalize_generated_payload` must reject `legacy: True`. Existing approved rows remain readable because storage returns their saved JSON directly; newly generated or edited payloads cannot reintroduce the old contract.

- [ ] **Step 4: Replace the exercise-generation prompt contract**

Add prompt tests asserting these exact rules:

```python
assert 'allOf contém requisitos simultaneamente obrigatórios' in system_prompt
assert 'anyOf contém grupos completos de alternativas' in system_prompt
assert 'While, For e If nunca são equivalentes' in system_prompt
assert '== e != nunca são equivalentes' in system_prompt
assert 'nomes das variáveis podem mudar' in system_prompt
assert 'ownerRef' in system_prompt
assert 'insideRef' in system_prompt
```

Replace the `acceptedEvidence` instructions with the structural contract and include the complete sales-loop example from this plan. Require every non-terminal Mermaid block to contain at least one valid requirement.

- [ ] **Step 5: Run focused and complete backend tests**

Run: `PYTHONPATH=backend pytest backend/tests/test_validation.py -q`

Expected: PASS.

Run: `PYTHONPATH=backend pytest backend/tests -q`

Expected: existing fixtures fail only where they still use `acceptedEvidence`. For a single former evidence item, replace it with `{"allOf": [item], "anyOf": []}`. For former alternatives, use `{"allOf": [], "anyOf": [{"allOf": [first]}, {"allOf": [second]}]}`. Add target, owner, constant, and scope fields wherever the fixture contains that reference-code detail, then rerun to PASS without weakening assertions.

- [ ] **Step 6: Commit Task 1**

```bash
git add backend/flow_live/validation.py backend/flow_live/ai.py backend/tests
git commit -m "feat: validate structural exercise rubrics"
```

---

### Task 2: Extract Contextual Facts from the Student AST

**Files:**
- Create: `frontend/src/lib/astFacts.js`
- Create: `frontend/src/tests/ast-facts.test.js`
- Reuse: `frontend/src/workers/pyodideWorker.js:163`

**Interfaces:**
- Consumes: the serialized tree returned by `worker.generateFlowTree(code)`.
- Produces: `extractAstFacts(tree) -> {facts: AstFact[], unresolvedNames: string[]}`.
- `AstFact`: `{id, type, node, line, endLine, role, ownerId, ancestors, target, sources, operator, constant, callName, outputText, form}` with absent properties omitted.

- [ ] **Step 1: Write failing extraction tests with serialized AST fixtures**

```javascript
import { describe, expect, it } from 'vitest';
import { extractAstFacts } from '../lib/astFacts.js';

it('keeps while comparison, constant, variable, and body ancestry together', () => {
  const tree = moduleNode([
    assignInput('valor', 1),
    whileNode(compareNameConstant('valor', 'NotEq', 0, 2), [
      augAssign('total', 'Add', 'valor', 3),
      assignInput('valor', 4),
    ], 2, 4),
  ]);

  const { facts } = extractAstFacts(tree);
  const loop = facts.find((fact) => fact.type === 'ast_node' && fact.node === 'While');
  const comparison = facts.find((fact) => fact.type === 'comparison');
  const accumulation = facts.find((fact) => fact.type === 'accumulation');

  expect(comparison).toMatchObject({ operator: '!=', target: 'valor', constant: 0, ownerId: loop.id, role: 'condition' });
  expect(accumulation).toMatchObject({ target: 'total', sources: ['valor'], operator: '+=', form: 'augmented' });
  expect(accumulation.ancestors).toContain(loop.id);
});

it('distinguishes an if comparison from a while comparison', () => {
  const { facts } = extractAstFacts(moduleNode([
    ifNode(compareNameConstant('nota', 'NotEq', 0, 2), [], 2),
  ]));

  expect(facts).toContainEqual(expect.objectContaining({ type: 'ast_node', node: 'If' }));
  expect(facts).not.toContainEqual(expect.objectContaining({ type: 'ast_node', node: 'While' }));
  expect(facts.find((fact) => fact.type === 'comparison')).toMatchObject({ operator: '!=', target: 'nota' });
});
```

Define compact fixture builders at the top of the test file; each builder must emit the existing `{type, lineno, endLineno, fields}` worker shape.

- [ ] **Step 2: Run the extraction tests and verify RED**

Run: `npm test -- --run src/tests/ast-facts.test.js`

Working directory: `frontend`

Expected: FAIL because `astFacts.js` does not exist.

- [ ] **Step 3: Implement the AST fact walker**

Use a recursive visitor that passes `{ancestors, ownerId, role}` into children. Canonicalize operators with one-way aliases only:

```javascript
const operators = {
  Eq: '==', NotEq: '!=', Lt: '<', LtE: '<=', Gt: '>', GtE: '>=',
  Add: '+', Sub: '-', Mult: '*', Div: '/', Mod: '%',
};

export function extractAstFacts(tree) {
  const state = { nextId: 1, facts: [], assigned: new Set(), loaded: new Set() };
  visit(tree, { ancestors: [], ownerId: '', role: 'module' }, state);
  return {
    facts: state.facts,
    unresolvedNames: [...state.loaded].filter((name) => !state.assigned.has(name)).sort(),
  };
}
```

The visitor must emit:

- one `ast_node` fact for `If`, `While`, `For`, `FunctionDef`, `Return`, assignments, and expression statements;
- a `comparison` fact owned by the exact control node, including canonical operator, compared variable, constant, and `condition` role;
- a `call` fact for `input`, `print`, `append`, and generic calls;
- an `assignment` fact with target and constant when present;
- an `accumulation` fact for both `total += valor` and `total = total + valor`, preserving `form`;
- ancestry for statements in loop bodies and branch bodies;
- `outputText` for literal portions of `print` calls.

- [ ] **Step 4: Run extraction tests and the existing student-flow tests**

Run: `npm test -- --run src/tests/ast-facts.test.js src/tests/student-flow.test.js`

Working directory: `frontend`

Expected: PASS.

- [ ] **Step 5: Commit Task 2**

```bash
git add frontend/src/lib/astFacts.js frontend/src/tests/ast-facts.test.js
git commit -m "feat: extract contextual Python AST facts"
```

---

### Task 3: Match Exact Requirements with Shared Bindings

**Files:**
- Create: `frontend/src/lib/structuralMatcher.js`
- Create: `frontend/src/tests/structural-matcher.test.js`
- Modify: `frontend/src/lib/liveValidator.js`
- Modify: `frontend/src/tests/liveValidator.test.js`

**Interfaces:**
- Consumes: structural rubrics from Task 1 and AST facts from Task 2.
- Produces: `matchStructuralBlocks(blocks, facts) -> {matchedBlockIds, bindings, usedFactIds, failures}`.
- Keeps: `evaluateBlocks(blocks, analysis)` returning `{completedBlockIds, completedNodeIds, pendingBlockIds, error}`.

- [ ] **Step 1: Write the exact false-positive regression tests**

```javascript
const salesBlocks = [
  block('read', 'B', {
    allOf: [{ type: 'call', name: 'input', targetBind: 'sale' }], anyOf: [],
  }),
  block('loop', 'C', {
    allOf: [
      { type: 'ast_node', node: 'While', bindNode: 'salesLoop' },
      { type: 'comparison', name: '!=', constant: 0, variableRef: 'sale', ownerRef: 'salesLoop' },
    ],
    anyOf: [],
  }),
];

it('rejects if in place of while even with the same comparison', () => {
  const result = matchStructuralBlocks(salesBlocks, factsFor('if nota != 0'));
  expect(result.matchedBlockIds).toEqual(['read']);
});

it('rejects equality in place of exact inequality', () => {
  const result = matchStructuralBlocks(salesBlocks, factsFor('while valor == 0'));
  expect(result.matchedBlockIds).toEqual(['read']);
});

it('rejects the wrong constant and a disconnected variable', () => {
  expect(matchStructuralBlocks(salesBlocks, factsFor('while valor != 1')).matchedBlockIds).toEqual(['read']);
  expect(matchStructuralBlocks(salesBlocks, factsFor('while outro != 0')).matchedBlockIds).toEqual(['read']);
});

it('accepts arbitrary names when input and loop bindings agree', () => {
  const result = matchStructuralBlocks(salesBlocks, factsFor('while x != 0', { inputTarget: 'x' }));
  expect(result.matchedBlockIds).toEqual(['read', 'loop']);
  expect(result.bindings.sale).toBe('x');
});
```

Add separate tests proving that an accumulation must be inside the bound loop and that `+=` and self-add match only through an explicit `anyOf` group.

- [ ] **Step 2: Run matcher tests and verify RED**

Run: `npm test -- --run src/tests/structural-matcher.test.js`

Working directory: `frontend`

Expected: FAIL because `structuralMatcher.js` does not exist.

- [ ] **Step 3: Implement deterministic backtracking matching**

```javascript
export function matchStructuralBlocks(blocks = [], facts = []) {
  let state = { bindings: {}, nodeBindings: {}, usedFactIds: new Set(), matchedBlockIds: [] };
  const failures = {};

  for (const block of blocks) {
    const matched = matchRubric(block.rubric, facts, state);
    if (matched) {
      state = { ...matched, matchedBlockIds: [...state.matchedBlockIds, block.id] };
    } else {
      failures[block.id] = failureReason(block.rubric, facts, state);
    }
  }

  return { ...state, usedFactIds: [...state.usedFactIds], failures };
}
```

`matchRubric` must clone state before trying a block. `matchAll` recursively tries candidate facts and commits only when every requirement succeeds. `matchAny` tries each complete alternative group with isolated state. Requirements compare canonical values exactly and enforce:

- `targetBind`/`sourceBind`: create a binding if absent, otherwise require equality;
- `targetRef`/`sourceRef`/`variableRef`: require an existing equal binding;
- `bindNode`: bind the matched AST node ID;
- `ownerRef`: require `fact.ownerId` to equal the bound node ID;
- `insideRef`: require the bound node ID in `fact.ancestors`;
- used fact IDs: prevent one call or comparison from satisfying distinct blocks, while allowing an `ast_node` and its owned comparison to be separate facts;
- `constant`: compare type and value exactly;
- operator aliases: canonicalize `NotEq` to `!=`, never to `==`.

- [ ] **Step 4: Replace permissive live validation behavior**

Change `evaluateBlocks` to call `matchStructuralBlocks(blocks, analysis.facts)`. Remove `comparisonEquivalents`, `comparisonKeys`, the global evidence budget, and `acceptedEvidence` matching. Keep syntax-error and return-object behavior unchanged.

Update `liveValidator.test.js` so every fixture uses structural rubrics. Preserve tests for repeated inputs and outputs, but assert they are matched by distinct fact IDs rather than count maps.

- [ ] **Step 5: Run matcher and live-validator tests**

Run: `npm test -- --run src/tests/structural-matcher.test.js src/tests/liveValidator.test.js`

Working directory: `frontend`

Expected: PASS, including all four false-positive regressions.

- [ ] **Step 6: Commit Task 3**

```bash
git add frontend/src/lib/structuralMatcher.js frontend/src/lib/liveValidator.js frontend/src/tests/structural-matcher.test.js frontend/src/tests/liveValidator.test.js
git commit -m "feat: match exact structural flow requirements"
```

---

### Task 4: Integrate Structural Validation into Live Typing

**Files:**
- Modify: `frontend/src/views/PracticeView.vue:49`
- Modify: `frontend/src/tests/practice-view.test.js`

**Interfaces:**
- Consumes: `worker.generateFlowTree(code)` and `extractAstFacts(result.tree)`.
- Produces: the existing reactive `validation` object used by `MermaidChart`.

- [ ] **Step 1: Write a failing PracticeView regression test**

```javascript
it('keeps the while block pending for an if with an unrelated variable', async () => {
  const workerClient = {
    generateFlowTree: vi.fn().mockResolvedValue({ syntaxOk: true, tree: wrongIfTree }),
    runCode: vi.fn(),
    terminate: vi.fn(),
  };
  const wrapper = mountPractice({ exercise: preciseSalesExercise, workerClient });

  await wrapper.get('[data-testid="python-editor"]').setValue(
    'valor = int(input())\nif nota != 0:\n    print("ok")'
  );
  await flushPromises();

  expect(wrapper.text()).toContain('1 de 4 blocos');
  expect(completedNodeIds(wrapper)).toEqual(['B']);
});
```

Also add a test where a valid `while x != 0` advances the exact loop block and a syntax error preserves the preceding completed IDs.

- [ ] **Step 2: Run the PracticeView tests and verify RED**

Run: `npm test -- --run src/tests/practice-view.test.js`

Working directory: `frontend`

Expected: FAIL because the view still calls `analyzeCode` and receives global feature counts.

- [ ] **Step 3: Switch the watcher to the serialized AST path**

```javascript
import { extractAstFacts } from '../lib/astFacts.js';

const parsed = await worker.generateFlowTree(code);
if (!parsed?.syntaxOk) {
  keepProgressWithError(parsed?.error);
  return;
}
const analysis = { syntaxOk: true, ...extractAstFacts(parsed.tree) };
validation.value = evaluateBlocks(exercise.value.blocks || [], analysis);
```

Keep the request-ID race protection already present. For an empty editor, parse an empty module and return every block as pending.

- [ ] **Step 4: Run PracticeView and complete frontend tests**

Run: `npm test -- --run src/tests/practice-view.test.js`

Expected: PASS.

Run: `npm test -- --run`

Expected: PASS.

Working directory for both commands: `frontend`.

- [ ] **Step 5: Commit Task 4**

```bash
git add frontend/src/views/PracticeView.vue frontend/src/tests/practice-view.test.js
git commit -m "feat: validate flow blocks from live AST facts"
```

---

### Task 5: Generate and Upgrade Precise Rubrics with AI

**Files:**
- Modify: `backend/flow_live/ai.py:115`
- Modify: `backend/flow_live/app.py:135`
- Modify: `backend/flow_live/storage.py:180`
- Modify: `backend/tests/test_ai.py`
- Modify: `backend/tests/test_api.py`
- Modify: `backend/tests/test_storage.py`
- Modify: `frontend/src/api/client.js`
- Modify: `frontend/src/views/PracticeView.vue`
- Modify: `frontend/src/tests/practice-view.test.js`

**Interfaces:**
- Produces: `build_rubric_upgrade_messages(exercise)` with the same strict rubric contract as exercise generation.
- Produces: `OpenAIAssistantService.regenerate_rubrics(exercise) -> {blocks: list}`.
- Produces: `ExerciseStore.replace_blocks(exercise_id, blocks) -> exercise`.
- Produces: `POST /api/exercises/<exercise_id>/rubrics/regenerate`.
- Produces: `ApiClient.regenerateRubrics(exerciseId) -> exercise`.

- [ ] **Step 1: Write failing rubric-upgrade prompt tests**

Assert that the rubric-upgrade system prompt contains the same exact structural rules already enforced for exercise generation:

```python
assert 'allOf contém requisitos simultaneamente obrigatórios' in system_prompt
assert 'anyOf contém grupos completos de alternativas' in system_prompt
assert 'While, For e If nunca são equivalentes' in system_prompt
assert '== e != nunca são equivalentes' in system_prompt
assert 'nomes das variáveis podem mudar' in system_prompt
assert 'ownerRef' in system_prompt
assert 'insideRef' in system_prompt
```

The user payload for rubric upgrade must contain `referenceCode`, existing `mermaid`, and blocks limited to `id`, `mermaidNodeId`, `label`, and `kind`.

- [ ] **Step 2: Run AI tests and verify RED**

Run: `PYTHONPATH=backend pytest backend/tests/test_ai.py -q`

Expected: FAIL because the dedicated rubric-upgrade prompt does not exist.

- [ ] **Step 3: Add the upgrade prompt and assistant method**

Include one complete sales-loop example in the prompt:

```json
{
  "allOf": [
    {"type":"ast_node","node":"While","bindNode":"sales_loop"},
    {"type":"comparison","name":"!=","constant":0,"variableBind":"sale","ownerRef":"sales_loop"}
  ],
  "anyOf": []
}
```

Reuse one shared structural-contract string between exercise generation and rubric upgrade so the two prompts cannot drift. State that a block cannot use a generic call, assignment, or comparison alone when the reference code supplies structure, operands, scope, or variable relationships. Require every non-terminal Mermaid block to receive a non-empty structural rubric.

- [ ] **Step 4: Write failing storage and API upgrade tests**

```python
def test_replace_blocks_preserves_approved_exercise_content(store):
    exercise = create_approved_exercise(store)
    updated = store.replace_blocks(exercise["id"], precise_blocks())
    assert updated["blocks"] == precise_blocks()
    assert updated["prompt"] == exercise["prompt"]
    assert updated["referenceCode"] == exercise["referenceCode"]
    assert updated["mermaid"] == exercise["mermaid"]


def test_regenerate_rubrics_updates_only_blocks(client, assistant):
    assistant.regenerate_rubrics.return_value = {"blocks": precise_blocks()}
    response = client.post(f"/api/exercises/{exercise_id}/rubrics/regenerate")
    assert response.status_code == 200
    assert response.get_json()["exercise"]["blocks"] == precise_blocks()
```

- [ ] **Step 5: Run storage and API tests and verify RED**

Run: `PYTHONPATH=backend pytest backend/tests/test_storage.py backend/tests/test_api.py -q`

Expected: FAIL because the replacement method and endpoint do not exist.

- [ ] **Step 6: Implement block replacement and the upgrade endpoint**

`replace_blocks` must run in one SQLite transaction: delete existing block rows for the exercise, insert normalized replacements in order, update only `generation_payload.blocks`, and return `get_exercise(exercise_id)`. The endpoint must normalize the AI response through the same structural-rubric validator used for drafts before saving.

Return `404` for a missing exercise, `422` for invalid generated rubrics, and `503` for missing AI configuration.

- [ ] **Step 7: Add the one-time legacy upgrade control**

In `PracticeView.vue`, compute:

```javascript
const needsRubricUpgrade = computed(() =>
  exercise.value?.blocks?.some((block) => block.rubric?.legacy || !block.rubric?.allOf)
);
```

Show `Atualizar critérios` only while `needsRubricUpgrade` is true. On click, call `api.regenerateRubrics(exercise.id)`, replace `exercise.value`, clear the previous validation, and immediately reparse the current editor content. Disable the control and show `Atualizando...` during the request. This prototype has no teacher/student authorization boundary, so the control is intentionally temporary and visible only for legacy data.

- [ ] **Step 8: Test the upgrade UI**

Add a PracticeView test that starts with a legacy exercise, clicks `Atualizar critérios`, verifies the API call, replaces the exercise with precise rubrics, hides the button, and reevaluates the current code without reloading the page.

Run: `npm test -- --run src/tests/practice-view.test.js`

Working directory: `frontend`.

Expected: PASS.

- [ ] **Step 9: Run complete backend and frontend suites**

Run: `PYTHONPATH=backend pytest backend/tests -q`

Expected: PASS.

Run: `npm test -- --run`

Working directory: `frontend`.

Expected: PASS.

- [ ] **Step 10: Commit Task 5**

```bash
git add backend/flow_live/ai.py backend/flow_live/app.py backend/flow_live/storage.py backend/tests frontend/src/api/client.js frontend/src/views/PracticeView.vue frontend/src/tests/practice-view.test.js
git commit -m "feat: generate and upgrade precise flow rubrics"
```

---

### Task 6: End-to-End Verification of the Sales Exercise

**Files:**
- Modify: `frontend/src/tests/practice-view.test.js`
- Modify: `backend/tests/test_api.py`
- Test: `frontend/src/tests/practice-view.test.js`
- Test: `backend/tests/test_api.py`

**Interfaces:**
- Verifies the complete path: generated rubric -> stored exercise -> AST facts -> structural matcher -> green Mermaid nodes.

- [ ] **Step 1: Add the complete sales acceptance test before any final adjustment**

The test must type these programs in sequence and assert completed block IDs:

```javascript
const cases = [
  ['valor = int(input())\nif nota != 0:\n    print("ok")', ['read']],
  ['valor = int(input())\nwhile valor == 0:\n    pass', ['read']],
  ['valor = int(input())\nwhile valor != 1:\n    pass', ['read']],
  ['valor = int(input())\nwhile outro != 0:\n    pass', ['read']],
  ['x = int(input())\ntotal = 0\nwhile x != 0:\n    total += x\n    x = int(input())\nprint("Total arrecadado:", total)', ['read', 'loop', 'accumulate', 'output']],
];
```

- [ ] **Step 2: Run the acceptance test and verify its result**

Run: `npm test -- --run src/tests/practice-view.test.js -t "validates the complete sales flow exactly"`

Working directory: `frontend`.

Expected: PASS if Tasks 1-5 fully satisfy the design. If it fails, change only the smallest responsible extractor, matcher, prompt normalization, or integration behavior and rerun this test.

- [ ] **Step 3: Run all automated verification**

Run: `PYTHONPATH=backend pytest backend/tests -q`

Expected: PASS.

Run: `npm test -- --run`

Expected: PASS.

Run: `npm run build`

Expected: Vite build succeeds without errors.

Working directory for frontend commands: `frontend`.

- [ ] **Step 4: Verify the interface in a browser**

Start the existing backend and frontend development servers. Open the sales exercise, upgrade legacy criteria if prompted, and type the five acceptance programs. Confirm visually that only the intended Mermaid nodes turn green, the left-side reference flow remains visible, and syntax errors preserve the last valid green nodes while displaying an error.

- [ ] **Step 5: Commit any acceptance-only test additions**

```bash
git add frontend/src/tests/practice-view.test.js backend/tests/test_api.py
git commit -m "test: cover exact sales flow validation"
```
