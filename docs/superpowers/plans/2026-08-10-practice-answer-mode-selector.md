# Practice Answer Mode Selector Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the two answer-mode buttons with one accessible dropdown and prepare the practice view for exercise-specific permitted modes.

**Architecture:** Keep mode selection local to `PracticeView.vue`. A computed `availableAnswerModes` exposes both current modes by default and can later be replaced by exercise data. The native select is rendered only when more than one mode is available; existing per-mode draft state remains unchanged.

**Tech Stack:** Vue 3 composition API, Vitest, Vue Test Utils.

## Global Constraints

- Current exercises permit `code` and `natural` modes.
- Keep Python and natural-language drafts when the learner switches modes.
- Use a labelled native select and hide it when one mode is available.
- Do not change exercise storage, API contracts, or the reference-flow reveal threshold.

---

### Task 1: Replace the mode buttons with the configurable dropdown

**Files:**
- Modify: `frontend/src/views/PracticeView.vue:26-32,384-395`
- Modify: `frontend/src/style.css`
- Test: `frontend/src/tests/practice-view.test.js`

**Interfaces:**
- Consumes: `answerMode` ref with `code` or `natural`.
- Produces: `availableAnswerModes` computed list and `data-testid="answer-mode-select"` native select.

- [ ] **Step 1: Write the failing test**

```js
it('switches answer workspaces from one dropdown while preserving drafts', async () => {
  const wrapper = mountPracticeView();
  await flushPromises();

  expect(wrapper.find('[data-testid="answer-mode-select"]').exists()).toBe(true);
  expect(wrapper.find('[data-testid="answer-mode-code"]').exists()).toBe(false);
  await wrapper.find('textarea').setValue('Minha explicação');
  await wrapper.find('[data-testid="answer-mode-select"]').setValue('code');
  await wrapper.findComponent(PythonEditor).vm.$emit('update:modelValue', 'print(1)');
  await wrapper.find('[data-testid="answer-mode-select"]').setValue('natural');

  expect(wrapper.find('[data-testid="natural-language-answer"]').element.value).toBe('Minha explicação');
});
```

- [ ] **Step 2: Run the focused test to verify it fails**

Run: `npm test -- --run src/tests/practice-view.test.js`

Expected: FAIL because `answer-mode-select` does not exist.

- [ ] **Step 3: Write the minimal implementation**

```js
const availableAnswerModes = computed(() => ['code', 'natural']);
```

```vue
<label v-if="availableAnswerModes.length > 1" class="answer-mode-select">
  <span class="sr-only">Modo de resposta</span>
  <select v-model="answerMode" data-testid="answer-mode-select">
    <option value="code">Código Python</option>
    <option value="natural">Linguagem natural</option>
  </select>
</label>
```

Position the control before the workspace content and style it as a compact, upper-left control.

- [ ] **Step 4: Run the focused test to verify it passes**

Run: `npm test -- --run src/tests/practice-view.test.js`

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/views/PracticeView.vue frontend/src/style.css frontend/src/tests/practice-view.test.js
git commit -m "feat: use dropdown for practice answer mode"
```

### Task 2: Verify the frontend build

**Files:**
- Verify only: `frontend/src/views/PracticeView.vue`, `frontend/src/style.css`, `frontend/src/tests/practice-view.test.js`

**Interfaces:**
- Consumes: Task 1 dropdown implementation.
- Produces: validated frontend bundle.

- [ ] **Step 1: Run the full frontend suite**

Run: `npm test -- --run`

Expected: PASS with no failed tests.

- [ ] **Step 2: Build the frontend**

Run: `npm run build`

Expected: exit code 0.
