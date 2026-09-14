# Rubric Reference Validation Design

## Goal

Prevent saving regenerated flowchart rubrics unless the reference Python solution satisfies every block through the same AST fact extractor and structural matcher used for a student solution. This replaces code-text equality shortcuts and keeps the live green state grounded in the rubric itself.

## Scope

The change applies only to the `Atualizar critérios` workflow. Existing practice-time validation remains unchanged. No generated candidate updates the exercise until it passes reference validation.

## Candidate Workflow

1. The backend generates a structurally valid rubric candidate and returns it without persisting it.
2. The frontend parses the exercise `referenceCode` with the existing Pyodide worker, extracts AST facts, and runs `matchStructuralBlocks` against the candidate.
3. When every candidate block matches, the frontend requests confirmation and the backend replaces the stored blocks.
4. When one or more blocks fail, the frontend sends the candidate and failed block diagnostics for a repair attempt. The backend calls the model again with this feedback.
5. The workflow allows three candidate attempts. If none validates, the stored exercise is left untouched and the UI identifies the failed block labels.

## API Boundaries

- `POST /api/exercises/:id/rubrics/candidate` returns a candidate with a server-issued candidate token. It never writes blocks.
- `POST /api/exercises/:id/rubrics/candidate/:token/revise` accepts frontend diagnostics, creates a replacement candidate, and invalidates the previous token.
- `POST /api/exercises/:id/rubrics/candidate/:token/commit` writes the candidate only after identity, structural JSON, and token checks succeed.
- Candidate tokens are short-lived in the exercise store and are invalidated after commit or revision.

## Prompt Contract

The rubric prompt continues to require exact block identity and includes these constraints:

- Temporal fields (`beforeRef`, `afterRef`, `insideRef`, `parentRef`, `outsideRef`) must reference a prior `bindOccurrence` or `bindNode`, never a variable binding.
- `anyOf` alternatives are complete code forms. They cannot require an augmented assignment and a self-add assignment for the same flow block.
- `output_text.value` must be an exact literal segment emitted by the reference `print` call.
- Criteria must express the reference code's AST shape, operator, constants, variable relationships, scope, and lexical order.

Each revision prompt includes the failed block IDs, labels, and matcher failures from the previous candidate.

## Error Handling

- Invalid model JSON, changed block identity, invalid references, and expired tokens are rejected by the backend and do not modify the exercise.
- Reference-code syntax errors prevent candidate validation and are reported without saving a candidate.
- After the third failed candidate, the UI keeps the previous criteria and presents concise block labels that prevented validation.

## Tests

- Backend tests cover candidate creation without persistence, token revision and invalidation, commit success, and invalid or expired token rejection.
- Frontend tests cover reference AST validation, failed diagnostics passed into a revision request, successful commit only after every block matches, and unchanged persisted exercise after exhaustion.
- Existing matcher tests retain coverage for `While` versus `If`, comparison operators, output literals, self-add versus augmented accumulation, scope, and order.

## Non-Goals

- Do not mark all blocks completed because the source text equals the reference code.
- Do not silently remove rubric relations to force a candidate to pass.
- Do not duplicate the JavaScript AST matcher in Python for this iteration.
