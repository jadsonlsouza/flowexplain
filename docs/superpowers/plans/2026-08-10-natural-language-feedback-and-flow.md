# Natural Language Feedback and Flow Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Require richer natural-language feedback and standard Mermaid shape semantics, then render feedback and learner flow as separate panels.

**Architecture:** The natural-language AI prompt owns feedback length and flowchart-shape rules. `PracticeView` consumes the unchanged evaluation payload and separates score/feedback from the learner Mermaid chart with dedicated semantic sections.

**Tech Stack:** Python prompt builder and pytest; Vue 3, Vitest, Vue Test Utils.

## Global Constraints

- Feedback is one Portuguese paragraph of 3 to 5 concise sentences.
- Never reveal the reference Mermaid or solution in feedback.
- Mermaid uses terminals for start/end, parallelograms for input/output, rectangles for processing, and diamonds for decisions.
- Keep the reference flow hidden at scores of 80% or lower.

---

### Task 1: Strengthen the natural-language AI contract

**Files:**
- Modify: `backend/flow_live/ai.py:316-343`
- Modify: `backend/tests/test_ai.py:180-197`

**Interfaces:**
- Produces `build_natural_language_evaluation_messages(exercise, answer)` with explicit feedback and Mermaid shape instructions.

- [ ] **Step 1: Write the failing prompt test**

```python
def test_natural_language_prompt_requires_feedback_depth_and_standard_shapes():
    prompt = build_natural_language_evaluation_messages(exercise_fixture(), "Leio e decido.")[0]["content"]

    assert "3 a 5 frases" in prompt
    assert "paralelogramo" in prompt
    assert "retângulo" in prompt
    assert "losango" in prompt
    assert "terminal" in prompt
```

- [ ] **Step 2: Run the focused test to verify it fails**

Run: `PYTHONPATH=backend pytest backend/tests/test_ai.py -q`

Expected: FAIL because the prompt still permits at most two sentences and lacks shape rules.

- [ ] **Step 3: Write the minimal prompt change**

Add the exact four Mermaid shape forms, require each generated node to use the matching purpose, and require a 3-to-5-sentence feedback paragraph.

- [ ] **Step 4: Run the focused test to verify it passes**

Run: `PYTHONPATH=backend pytest backend/tests/test_ai.py -q`

Expected: PASS.

### Task 2: Separate feedback and learner flow in the natural-language interface

**Files:**
- Modify: `frontend/src/views/PracticeView.vue:477-508`
- Modify: `frontend/src/style.css`
- Modify: `frontend/src/tests/practice-view.test.js:939-968`

**Interfaces:**
- Produces `data-testid="natural-language-feedback"` and `data-testid="natural-language-flow"` as sibling sections in response order.

- [ ] **Step 1: Write the failing UI test**

```js
expect(wrapper.find('[data-testid="natural-language-feedback"]').exists()).toBe(true);
expect(wrapper.find('[data-testid="natural-language-flow"]').exists()).toBe(true);
expect(wrapper.find('[data-testid="natural-language-feedback"]').text()).toContain('70%');
```

- [ ] **Step 2: Run the focused test to verify it fails**

Run: `npm test -- --run src/tests/practice-view.test.js`

Expected: FAIL because feedback and Mermaid are in the same section.

- [ ] **Step 3: Write the minimal implementation**

Render `Feedback da avaliação` containing score and paragraph, followed by `Seu fluxograma` containing only the learner Mermaid. Style both as simple full-width panels without nested cards.

- [ ] **Step 4: Run the focused test to verify it passes**

Run: `npm test -- --run src/tests/practice-view.test.js`

Expected: PASS.

### Task 3: Verify and integrate

**Files:**
- Verify only: `backend/flow_live/ai.py`, `backend/tests/test_ai.py`, `frontend/src/views/PracticeView.vue`, `frontend/src/style.css`, `frontend/src/tests/practice-view.test.js`

- [ ] **Step 1: Run backend tests**

Run: `PYTHONPATH=backend pytest backend/tests -q`

Expected: PASS.

- [ ] **Step 2: Run frontend tests and build**

Run: `npm test -- --run && npm run build`

Expected: PASS and build exit code 0.

- [ ] **Step 3: Commit**

```bash
git add backend/flow_live/ai.py backend/tests/test_ai.py frontend/src/views/PracticeView.vue frontend/src/style.css frontend/src/tests/practice-view.test.js
git commit -m "feat: enrich natural language feedback and flow"
```
