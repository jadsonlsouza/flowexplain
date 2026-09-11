# Staged Exercise Generation Implementation Plan

> **For Codex:** Execute this plan with either the subagent-driven-development or executing-plans skill after the user chooses an execution mode.

**Goal:** Generate evaluator exercises in three validated AI stages so that a stable Mermaid diagram is never discarded because rubrics or explanations fail.

**Architecture:** Split the existing monolithic OpenAI response into Mermaid, block/rubric, and explanation contracts. A single backend coordinator will normalize and validate each stage, retry only the failed dependent stage, assemble the existing complete exercise payload, and be shared by individual draft creation and evaluator CSV imports. Legacy test generators that only expose `generate_exercise` remain supported during the migration.

**Tech Stack:** Python, Flask, OpenAI Chat Completions JSON mode, Mermaid, pytest, Vue 3/Vite.

## Scope Guardrails

- Mermaid stage uses the user's proven Mermaid-only prompt and returns only `{"mermaid":"..."}`.
- Mermaid normalization continues accepting a fenced diagram and `graph TD`, normalizing both to `flowchart TD`.
- Stage two returns only `blocks`; it maps exactly to nonterminal Mermaid nodes and continues using the existing rubric/reference validation.
- Stage three returns only canonical explanations. The backend, not the model, derives `terminalExplanation.finalAnswer` and its source lines from the reference Python code.
- A failure retrying blocks or explanations must never call Mermaid generation again.
- Keep the student screen, evaluator review records, rendering, and CSV export format unchanged.

## Task 1: Add narrow validation and assembly helpers

**Files:**
- Modify: `backend/flow_live/validation.py`
- Modify: `backend/tests/test_validation.py`

**Implementation:**
1. Extract the Mermaid-only checks from `normalize_generated_payload()` into a public helper such as `normalize_generated_mermaid(data)`. It must require a JSON object with a string `mermaid`, pass it through `normalize_mermaid_document()`, require `flowchart` syntax after normalization, parse Mermaid nodes, and return only the normalized Mermaid document.
2. Add `normalize_generated_blocks(data, mermaid)` for stage two. It must require an object containing a `blocks` list; normalize each existing block/rubric/hint through the established functions; require every nonterminal Mermaid node exactly once; reject terminal/start/end nodes as blocks; validate Mermaid node IDs, labels, shapes/kinds, rubric evidence, and `Bind`/`Ref` declaration order. It must preserve Mermaid as the authority rather than trusting a model-provided diagram.
3. Add `normalize_generated_explanations(data, blocks, reference_code)` for stage three. It must require an explanation entry for every finalized block ID, use `normalize_canonical_explanation()`, reject unknown/duplicate/missing IDs, and derive terminal final output with `extract_terminal_final_answer(reference_code)`. It should accept only the model-provided terminal summary/steps and add the locally derived `finalAnswer` and source lines.
4. Add a small assembly helper, for example `assemble_generated_payload(prompt, reference_code, mermaid, blocks, explanations)`, that combines the three normalized parts into the current payload shape and sends the result through `normalize_generated_payload()` as the final invariant check. This keeps storage and downstream APIs untouched.
5. Refactor `normalize_generated_payload()` to reuse these helpers where it reduces duplication, without weakening its legacy full-payload behavior.

**Tests:**
1. Add a valid Mermaid-only payload test including the current code-fence/`graph` normalization behavior.
2. Add stage-two tests for complete exact coverage and for rejection of a missing node, an extra node, a terminal node, and a forward/unknown rubric reference.
3. Add stage-three tests proving the model cannot override `finalAnswer`, that all block explanations are required, and that the source-derived terminal response is preserved.
4. Add an assembly test asserting that the staged result remains compatible with existing `normalize_generated_payload()` expectations.

**Verification:**
```bash
pytest backend/tests/test_validation.py -q
```

## Task 2: Create three focused OpenAI prompts and service methods

**Files:**
- Modify: `backend/flow_live/ai.py`
- Modify: `backend/tests/test_ai.py`

**Implementation:**
1. Add `build_mermaid_generation_messages(prompt, reference_code, subject)` using the exact validated user prompt as the static instruction body. Preserve all of its diagram rules: `flowchart TD`, abstract Portuguese action labels, double-quoted node labels, mandated parallelograms for input/output, safe node delimiters, one node/connection per line, and explicit loop closure. The requested response contract is strictly `{"mermaid":"..."}`; do not mention blocks, rubrics, hints, explanations, or examples.
2. Add `build_block_generation_messages(prompt, reference_code, subject, mermaid)`. Include the fixed normalized Mermaid and enumerate its nonterminal node IDs/labels/kinds. Require only `{"blocks":[...]}` with all existing fields needed by validation (`id`, `mermaidNodeId`, `label`, `kind`, `rubric`, `hint`). State that Mermaid nodes are immutable: no additions, removals, renames, or ordering changes. Retain the existing structural rubric contract, including precise `Bind` then `Ref` reference ordering and valid comparison owners.
3. Add `build_explanation_generation_messages(reference_code, mermaid, blocks)`. Require only block ID-keyed canonical explanations (`summary`, literal `pythonSnippet`, `sourceLines`, `steps`) plus terminal `summary`/`steps`. It must state that it cannot supply `finalAnswer`: the service derives that value locally from reference Python. Explain that snippets must be copied from the source and line references must point to those source lines.
4. Add matching repair-message builders for blocks and explanations. Each repair builder must include the validation error and fixed successful upstream artifacts, but never ask the model to regenerate Mermaid or a previously valid block list.
5. Add `OpenAIAssistantService.generate_mermaid`, `.generate_blocks`, `.generate_explanations`, `.repair_generated_blocks`, and `.repair_generated_explanations`. Each makes one JSON-mode completion and returns the parsed object. Keep existing `generate_exercise`/repair methods for compatibility until callers have moved, or implement them as a documented legacy path without changing the old test-generator protocol.

**Tests:**
1. Assert Mermaid builder text contains the strict one-key JSON contract and does not contain rubric/explanation requirements.
2. Assert block builder includes the fixed Mermaid and rubric contract, and requires exact node mapping.
3. Assert explanation builder contains the code and blocks but does not request `finalAnswer`.
4. Use the fake completions client to verify each new service method sends JSON-object response format and parses its narrow result.
5. Test repair builders preserve supplied Mermaid and fixed block identity data.

**Verification:**
```bash
pytest backend/tests/test_ai.py -q
```

## Task 3: Introduce the shared staged-generation coordinator

**Files:**
- Add: `backend/flow_live/generation.py`
- Modify: `backend/flow_live/app.py`
- Modify: `backend/tests/test_api.py`

**Implementation:**
1. Create `generate_complete_exercise(generator, prompt, reference_code, subject, examples)` in `generation.py`. For generators implementing the new staged interface, it will:
   - Call `generate_mermaid` once and normalize immediately.
   - Call `generate_blocks` using the fixed Mermaid, normalize it, and retry only with `repair_generated_blocks` up to the established repair limit when block validation fails.
   - Call `generate_explanations` using fixed Mermaid/blocks, normalize it, and retry only with `repair_generated_explanations` when explanation validation fails.
   - Assemble the final payload with Task 1's helper.
2. Introduce a meaningful error type such as `GenerationStageError(stage, detail)`. Its serialized message should identify `fluxograma`, `blocos e critérios`, or `explicações`, allowing the existing UI status/error display to tell CSV users which stage failed.
3. Provide a legacy fallback for injected generators exposing only `generate_exercise`. It should retain the current full-payload normalize/repair behavior so existing test fixtures and non-OpenAI integrations do not break abruptly.
4. Update `create_draft_exercise()` in `app.py` to call the coordinator instead of hand-owning full-payload generation and repair.
5. Update both evaluator import endpoints (`/api/evaluator/imports` and `/api/evaluator/import-row`) to call the same coordinator. Keep their existing duplicate detection, per-row continuation, automatic approval, and compact status payload semantics.
6. Translate `GenerationStageError` to the current 422 response style. Do not add a new frontend protocol: existing API error strings should include the stage name.

**Tests:**
1. Add a staged fake generator that records calls and returns the three narrow payloads. Test `POST /api/exercises/drafts` creates the current full draft shape.
2. Make the staged fake's first block response invalid and its repair valid; assert Mermaid was called exactly once, while block repair was called once.
3. Make the staged fake's first explanation response invalid and its repair valid; assert Mermaid and blocks were each called exactly once, while explanation repair was called once.
4. Test a persistent stage error produces HTTP 422 with the correct Portuguese stage label and no draft saved.
5. Test `/api/evaluator/import-row` follows the same staged sequence, automatically approves the generated exercise, and reports a per-row stage error without preventing a later valid row.
6. Preserve existing tests for legacy `FakeGenerator`, per-row duplicate behavior, and evaluator CSV behavior.

**Verification:**
```bash
pytest backend/tests/test_api.py -q
```

## Task 4: Verify batch feedback and regression behavior

**Files:**
- Modify only if necessary: `frontend/src/views/CsvImportView.vue`
- Modify only if necessary: `frontend/src/api.js`
- Modify: `README.md` or evaluator documentation only if generation-flow documentation already exists there

**Implementation:**
1. Confirm the existing compact per-row importer displays the backend's `fluxograma`, `blocos e critérios`, or `explicações` text without expanding every generated exercise. Do not change the user-facing layout unless the current component discards the returned detail.
2. If a frontend change is needed, preserve sequential row calls, duplicate skipping, and the current concise progress list; merely render stage-specific errors as returned.
3. Document the three-stage generation behavior and the local derivation of terminal final output at the project's existing developer-facing documentation location, if such documentation exists.

**Tests and verification:**
```bash
pytest backend/tests -q
npm run build
```

## Task 5: Manual end-to-end verification

**Files:**
- No source changes expected.

**Procedure:**
1. Start backend with an isolated preview SQLite path and start the frontend with `VITE_API_BASE_URL` pointing at that backend.
2. Create one valid draft exercise and verify the stored Mermaid follows the supplied Mermaid-only prompt's required shapes, particularly input/output parallelograms.
3. Upload a small CSV containing one already-known question, one valid new question, and one deliberately malformed reference-code row. Confirm rows process sequentially, duplicates are skipped, successes are concise, and malformed rows name their failing generation stage.
4. Inspect the evaluator entry to confirm the approved exercise includes block explanations and locally sourced terminal final output.

**Verification:**
```bash
curl -s http://127.0.0.1:<backend-port>/health
```

## Final Verification and Delivery

1. Run the full backend suite and frontend production build.
2. Inspect `git diff --check` and `git status --short` to make sure no generated databases, `.env` secrets, or build artifacts are included.
3. Commit the implementation with a focused message, for example `feat: split exercise generation into validated stages`.
4. Report the test/build results, the local URLs for manual testing, and that batch errors now identify the failed stage.
