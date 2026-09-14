# Natural Language Practice Layout Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Move the answer-mode selector to the application navigation and render natural-language practice as a full-width workspace.

**Architecture:** `App.vue` stores the selected answer mode while a practice exercise is open, receives the exercise modes from `PracticeView`, and conditionally renders the navigation select. `PracticeView` receives the active mode and uses separate code and natural-language layout branches, preserving all existing response state.

**Tech Stack:** Vue 3 composition API, Vitest, Vue Test Utils, CSS Grid.

## Global Constraints

- Show the navigation selector only on practice pages with more than one permitted mode.
- Keep Python mode's current two-column layout unchanged.
- Natural-language mode must show statement, response, feedback, learner flow, then eligible reference flow in one full-width column.
- Keep the reference Mermaid hidden at scores at or below 80%.
- Do not modify backend APIs or exercise storage.

---

### Task 1: Lift answer-mode selection into the application navigation

**Files:**
- Modify: `frontend/src/App.vue`
- Modify: `frontend/src/views/PracticeView.vue`
- Test: `frontend/src/tests/practice-view.test.js`

**Interfaces:**
- `PracticeView` consumes `answerMode: String` and emits `answer-modes` with `Array<{ value: String, label: String }>`.
- `App` passes `answerMode` and updates it from the top-navigation select.

- [ ] **Step 1: Write the failing test**

```js
it('shows the answer mode select beside practice navigation only', async () => {
  const wrapper = mount(App, { global: { stubs: { PracticeView: practiceStub } } });
  await wrapper.get('button.exercise-card').trigger('click');
  await flushPromises();

  expect(wrapper.find('[data-testid="app-answer-mode-select"]').exists()).toBe(true);
  expect(wrapper.find('[data-testid="nav-create"]').exists()).toBe(true);
});
```

- [ ] **Step 2: Run the focused test to verify it fails**

Run: `npm test -- --run src/tests/practice-view.test.js`

Expected: FAIL because `app-answer-mode-select` does not exist.

- [ ] **Step 3: Write the minimal implementation**

```vue
<select v-if="currentView === 'practice' && practiceAnswerModes.length > 1"
  v-model="practiceAnswerMode" data-testid="app-answer-mode-select">
  <option v-for="mode in practiceAnswerModes" :key="mode.value" :value="mode.value">{{ mode.label }}</option>
</select>
```

Remove the local practice selector, accept the prop, and emit the resolved mode list after exercise loading.

- [ ] **Step 4: Run the focused test to verify it passes**

Run: `npm test -- --run src/tests/practice-view.test.js`

Expected: PASS.

### Task 2: Create the full-width natural-language layout

**Files:**
- Modify: `frontend/src/views/PracticeView.vue`
- Modify: `frontend/src/style.css`
- Test: `frontend/src/tests/practice-view.test.js`

**Interfaces:**
- Consumes the `answerMode` prop from Task 1.
- Produces `.practice-natural-layout` with statement and learner Mermaid in response order.

- [ ] **Step 1: Write the failing test**

```js
it('places the learner flow below the natural-language response in the full-width layout', async () => {
  const wrapper = mountPracticeView({ answerMode: 'natural' });
  await wrapper.get('[data-testid="natural-language-answer"]').setValue('Leio e decido.');
  await wrapper.get('[data-testid="evaluate-natural-language"]').trigger('click');
  await flushPromises();

  expect(wrapper.find('.practice-natural-layout').exists()).toBe(true);
  expect(wrapper.find('[data-testid="reference-flow"]').exists()).toBe(false);
  expect(wrapper.find('[data-testid="natural-language-result"]').exists()).toBe(true);
});
```

- [ ] **Step 2: Run the focused test to verify it fails**

Run: `npm test -- --run src/tests/practice-view.test.js`

Expected: FAIL because the natural layout class and result test id do not exist.

- [ ] **Step 3: Write the minimal implementation**

Use `v-if="answerMode === 'natural'"` for a full-width natural section; keep the existing grid only for code mode. Render the learner result below the evaluate action and move the reference panel after it only for a correct evaluation.

- [ ] **Step 4: Run the focused test to verify it passes**

Run: `npm test -- --run src/tests/practice-view.test.js`

Expected: PASS.

### Task 3: Verify and integrate

**Files:**
- Verify only: `frontend/src/App.vue`, `frontend/src/views/PracticeView.vue`, `frontend/src/style.css`, `frontend/src/tests/practice-view.test.js`

- [ ] **Step 1: Run frontend tests**

Run: `npm test -- --run`

Expected: PASS.

- [ ] **Step 2: Build frontend**

Run: `npm run build`

Expected: exit code 0.

- [ ] **Step 3: Commit**

```bash
git add frontend/src/App.vue frontend/src/views/PracticeView.vue frontend/src/style.css frontend/src/tests/practice-view.test.js
git commit -m "feat: expand natural language practice layout"
```
