# Staged Exercise Generation Design

## Goal

Make exercise creation and CSV imports reliable by separating Mermaid generation from structural criteria and block explanations.

## Current Problem

One model response currently has to generate a Mermaid diagram, block identities, structural rubrics, hints, canonical explanations, source-line references, and terminal explanation metadata. The combined contract is large and a failure in any part rejects the whole exercise with HTTP 422, even when the Mermaid itself is useful.

## Proposed Flow

### 1. Mermaid Generation

The first AI request uses the user's established Mermaid prompt. It returns exactly one JSON object with one field:

```json
{"mermaid":"flowchart TD\\n..."}
```

The prompt retains the required diagram rules: abstract actions, quoted labels, shapes for process/decision/start/end/input-output, one node and edge per line, and closed loops. This stage does not ask for blocks, rubrics, hints, explanations, or examples.

The backend validates and normalizes Mermaid syntax before proceeding. Equivalent harmless output forms such as a Mermaid code fence or `graph TD` remain normalized to `flowchart TD`.

### 2. Block Criteria Generation

After Mermaid succeeds, the backend extracts its nonterminal nodes and sends the fixed Mermaid plus the reference Python code to a second AI request. That request returns only `blocks`, preserving an exact block record for every extracted node:

- `id`, `mermaidNodeId`, `label`, `kind`
- `rubric`
- `hint`

The response cannot add, remove, rename, or reorder Mermaid nodes. The existing structural rubric validation, including Bind/Ref ordering, remains authoritative. A stage-two repair repeats only this request while retaining the validated Mermaid.

### 3. Canonical Explanation Generation

After blocks and rubrics succeed, a third AI request receives the fixed reference Python code, Mermaid, and block identities. It returns only canonical block explanations:

- `summary`
- `pythonSnippet`
- `sourceLines`
- `steps`
- terminal `summary` and `steps`

`terminalExplanation.finalAnswer` and its source lines remain derived locally from the reference code. Explanation failures retry only this stage; they never regenerate or discard valid Mermaid and rubrics.

## Shared Service Contract

Introduce a staged generator interface used by both `POST /api/exercises/drafts` and `POST /api/evaluator/import-row`:

1. `generate_mermaid(prompt, reference_code, subject)` returns Mermaid JSON.
2. `generate_blocks(prompt, reference_code, subject, mermaid)` returns block metadata and rubrics.
3. `generate_explanations(prompt, reference_code, mermaid, blocks)` returns explanations.
4. A coordinator assembles and validates the final existing exercise payload before storage.

`OpenAIAssistantService` implements the three model calls. Existing test generators can retain `generate_exercise` as a compatibility fallback while tests migrate to explicit staged fixtures.

## Error Handling

- Stage-one Mermaid error: return a concise diagram-generation error; no draft is stored.
- Stage-two block/rubric error: retry that stage up to the existing repair limit; no Mermaid regeneration occurs.
- Stage-three explanation error: retry only explanations. If it still fails, return the stage-specific error and do not store a partially explained evaluator exercise.
- CSV import continues independently row by row and reports the failing stage in its compact result list.

## Testing

- Unit-test each request builder for its narrow output contract.
- Test coordinator assembly from valid staged responses.
- Test that a stage-two or stage-three retry does not call stage one again.
- Test individual creation and per-row CSV import with the staged service.
- Preserve existing validation, evaluator, and frontend test coverage.

## Scope

This changes generation orchestration and prompts only. It does not change the student exercise screen, evaluator review records, Mermaid rendering component, or CSV evaluator export format.
