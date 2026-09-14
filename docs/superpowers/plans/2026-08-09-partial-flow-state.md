# Partial Flow State Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Mostrar blocos laranja quando o codigo do aluno contem evidencia estrutural parcial, mantendo verde apenas para correspondencias completas.

**Architecture:** O matcher estrutural continuara decidindo os blocos completos sem alteracao. Ele recebera uma avaliacao adicional e isolada de evidencia parcial para cada bloco pendente. O validador convertera essa avaliacao em IDs de blocos e nos; a view os encaminhara para o Mermaid, cujo estilo dara precedencia ao verde.

**Tech Stack:** Vue 3, Vitest, Mermaid, AST Python via Pyodide.

## Global Constraints

- Verde significa correspondencia estrutural completa e e o unico estado contado como progresso.
- Laranja representa evidencia parcial; nao pode consumir fatos nem alterar o algoritmo de correspondencia completa.
- Rubricas legadas, malformadas ou com referencias impossiveis continuam cinza.
- Sem chamadas adicionais de IA durante a digitacao.

---

### Task 1: Expor evidencia parcial no matcher e no validador

**Files:**
- Modify: `frontend/src/lib/structuralMatcher.js`
- Modify: `frontend/src/lib/liveValidator.js`
- Test: `frontend/src/tests/structural-matcher.test.js`
- Test: `frontend/src/tests/liveValidator.test.js`

**Interfaces:**
- Consumes: `matchStructuralBlocks(blocks, facts)` e fatos AST extraidos localmente.
- Produces: `matchStructuralBlocks(...).partialBlockIds` e `evaluateBlocks(...).partialBlockIds` / `partialNodeIds`.

- [ ] **Step 1: Write failing matcher tests for partial evidence**

```js
it('marks a decision as partial when the control structure matches but its constant differs', () => {
  const result = matchStructuralBlocks([decisionBlock], [ifFact, comparisonWithConstant10]);
  expect(result.matchedBlockIds).toEqual([]);
  expect(result.partialBlockIds).toEqual(['decision']);
});

it('marks a loop requirement as partial when the student uses If instead of While', () => {
  const result = matchStructuralBlocks([whileBlock], [ifFact, matchingComparison]);
  expect(result.partialBlockIds).toEqual(['loop']);
});
```

- [ ] **Step 2: Run the matcher test to verify it fails**

Run: `cd frontend && npm test -- --run src/tests/structural-matcher.test.js`

Expected: FAIL because `partialBlockIds` does not exist.

- [ ] **Step 3: Implement isolated partial requirement scoring**

Add a helper that evaluates only valid pending rubrics. It must scan the block's `allOf` plus each `anyOf` alternative without changing bindings, fact consumption, frontier state, or `matchedBlockIds`. A requirement counts as partial when a fact shares its AST type and primary semantic key:

```js
function hasPartialEvidence(requirement, facts) {
  return facts.some((fact) => {
    if (requirement.type === 'ast_node') return fact.type === 'ast_node';
    if (requirement.type === 'comparison') return fact.type === 'comparison';
    if (requirement.type === 'call') return fact.type === 'call' && fact.callName === requirement.name;
    if (requirement.type === 'accumulation') return fact.type === 'accumulation';
    return fact.type === requirement.type;
  });
}
```

Only add a block ID to `partialBlockIds` when it is not in `matchedBlockIds` and has at least one partial requirement match. Invalid rubrics never receive partial evidence.

- [ ] **Step 4: Write failing validator tests for partial IDs**

```js
it('maps partial block IDs to Mermaid node IDs without counting them as completed', () => {
  const result = evaluateBlocks([decisionBlock], { syntaxOk: true, facts: [ifFact] });
  expect(result.completedBlockIds).toEqual([]);
  expect(result.partialBlockIds).toEqual(['decision']);
  expect(result.partialNodeIds).toEqual(['C']);
});
```

- [ ] **Step 5: Implement validator mapping**

Extend every `evaluateBlocks` return shape with `partialBlockIds` and `partialNodeIds`. For syntax errors return both as empty arrays. Filter partial IDs to exclude completed blocks before mapping Mermaid node IDs.

- [ ] **Step 6: Run focused tests**

Run: `cd frontend && npm test -- --run src/tests/structural-matcher.test.js src/tests/liveValidator.test.js`

Expected: PASS.

- [ ] **Step 7: Commit**

```bash
git add frontend/src/lib/structuralMatcher.js frontend/src/lib/liveValidator.js frontend/src/tests/structural-matcher.test.js frontend/src/tests/liveValidator.test.js
git commit -m "feat: classify partial flow evidence"
```

### Task 2: Pintar os nos parciais no Mermaid

**Files:**
- Modify: `frontend/src/components/MermaidChart.vue`
- Test: `frontend/src/tests/mermaid-chart.test.js`

**Interfaces:**
- Consumes: nova prop `partialNodeIds: string[]` e a existente `completedNodeIds: string[]`.
- Produces: classe DOM `is-partial-node`; `is-completed-node` tem precedencia quando o ID aparece nos dois arrays.

- [ ] **Step 1: Write failing component tests**

```js
it('adds the partial class to supplied node IDs', async () => {
  const wrapper = mount(MermaidChart, { props: { code, partialNodeIds: ['C'] } });
  await flushPromises();
  expect(wrapper.find('[data-node-id="C"]').classes()).toContain('is-partial-node');
});

it('keeps a completed node green when it is also partial', async () => {
  const wrapper = mount(MermaidChart, { props: { code, completedNodeIds: ['C'], partialNodeIds: ['C'] } });
  await flushPromises();
  expect(wrapper.find('[data-node-id="C"]').classes()).toContain('is-completed-node');
  expect(wrapper.find('[data-node-id="C"]').classes()).not.toContain('is-partial-node');
});
```

- [ ] **Step 2: Run the component tests to verify failure**

Run: `cd frontend && npm test -- --run src/tests/mermaid-chart.test.js`

Expected: FAIL because `partialNodeIds` and `is-partial-node` are absent.

- [ ] **Step 3: Add the prop and class precedence**

Add `partialNodeIds` with an empty-array default. In `applyNodeClasses`, build both ID sets and toggle the partial class only when an ID is partial and not completed. Add `partialNodeIds` to the watch source.

- [ ] **Step 4: Add orange styles**

Use the same Mermaid shapes supported by the green selector and apply a warm accessible treatment:

```css
.mermaid-chart-canvas :deep(.node.is-partial-node rect),
.mermaid-chart-canvas :deep(.node.is-partial-node polygon),
.mermaid-chart-canvas :deep(.node.is-partial-node circle),
.mermaid-chart-canvas :deep(.node.is-partial-node ellipse),
.mermaid-chart-canvas :deep(.node.is-partial-node path) {
  fill: #ffedd5 !important;
  stroke: #ea580c !important;
  stroke-width: 2px !important;
}
```

Use `#9a3412` for the partial label color.

- [ ] **Step 5: Run component tests**

Run: `cd frontend && npm test -- --run src/tests/mermaid-chart.test.js`

Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add frontend/src/components/MermaidChart.vue frontend/src/tests/mermaid-chart.test.js
git commit -m "feat: render partial flow nodes in orange"
```

### Task 3: Integrar o estado parcial na tela de pratica

**Files:**
- Modify: `frontend/src/views/PracticeView.vue`
- Test: `frontend/src/tests/practice-view.test.js`

**Interfaces:**
- Consumes: `evaluateBlocks` com `partialBlockIds` e `partialNodeIds`.
- Produces: `MermaidChart` recebe `partial-node-ids`; o contador usa apenas `completedBlockIds`.

- [ ] **Step 1: Write a failing practice-view test**

```js
it('shows a partial decision in orange without increasing the completed counter', async () => {
  const wrapper = mountPracticeWithTree(ifWithWrongConstantTree);
  await flushLiveAnalysis();
  expect(wrapper.text()).toContain('0 de 1 blocos');
  expect(wrapper.findComponent(MermaidChart).props('partialNodeIds')).toEqual(['C']);
  expect(wrapper.findComponent(MermaidChart).props('completedNodeIds')).toEqual([]);
});
```

- [ ] **Step 2: Run the view test to verify failure**

Run: `cd frontend && npm test -- --run src/tests/practice-view.test.js`

Expected: FAIL because the Mermaid component does not receive `partialNodeIds`.

- [ ] **Step 3: Propagate the data**

Use an initial validation state containing empty partial arrays. Reset those arrays during rubric upgrades. Bind `:partial-node-ids="validation.partialNodeIds"` on the reference Mermaid chart. Do not alter `completedCount`.

- [ ] **Step 4: Run focused integration tests**

Run: `cd frontend && npm test -- --run src/tests/practice-view.test.js`

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/views/PracticeView.vue frontend/src/tests/practice-view.test.js
git commit -m "feat: surface partial flow progress in practice"
```

### Task 4: Verificacao final e teste visual

**Files:**
- No source changes expected.

- [ ] **Step 1: Run all frontend tests**

Run: `cd frontend && npm test -- --run`

Expected: PASS with all test files green.

- [ ] **Step 2: Build the frontend**

Run: `cd frontend && npm run build`

Expected: exit code 0.

- [ ] **Step 3: Test the live UI manually**

Start the local servers, open a valid decision exercise, and type a condition with the expected `if` but a wrong constant. Verify the decision node is orange, the progress counter remains unchanged, and correcting the constant changes the node to green.

- [ ] **Step 4: Verify the working tree**

Run: `git status --short`

Expected: no unexpected files after the task commits.
