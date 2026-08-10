# Block Explanation Design

## Goal

Allow a student to select a reference-flow block and request a short AI explanation that is contextualized by the code currently in the editor without revealing the solution.

## User Experience

1. Clicking a Mermaid block keeps it selected with the existing active-node treatment.
2. Selecting a block exposes an `Explicar bloco` button in the reference-flow panel.
3. The button requests an explanation for the selected block only.
4. The response appears below the reference flow, not as a modal, tooltip, or floating overlay.
5. A new selection replaces the prior explanation after the student asks for it. The panel identifies the selected block.
6. While waiting, the button shows a loading state and prevents duplicate requests. A short inline error permits another attempt.

## Data Flow

The frontend sends `studentCode` and the selected block ID to a new endpoint:

`POST /api/exercises/<exercise_id>/blocks/<block_id>/explanation`

The backend loads the exercise and validates that the requested block belongs to it. It provides the AI with:

- exercise prompt;
- selected block ID, label, kind, and short stored hint;
- selected block structural rubric;
- current block state from the frontend: `pending`, `partial`, or `completed`;
- student code, capped to a server-side maximum size.

The endpoint returns `{ "explanation": "..." }`. It remains separate from the general hint endpoint so selected-block context does not alter the existing help workflow.

## AI Response Contract

The model answers in Brazilian Portuguese using at most two short sentences. It may reference structures or names that actually appear in the student code, such as an `if`, `while`, `input`, or variable name. If the code has no related evidence, it explains the block's general purpose.

The prompt prohibits:

- Python code or pseudocode;
- the expected expression, operator, comparison constant, variable name, or exact text output;
- a step-by-step solution or a complete solution;
- claims that a student statement is correct unless supported by the supplied context.

For partial progress, the explanation identifies the category to revisit, such as control structure, comparison, accumulation, input, or output, without naming the expected replacement.

## Frontend Components

`PracticeView` remains the owner of the selected Mermaid node, student code, and live validation. It derives the selected block and sends its state to the API client. A compact explanation section below the gabarito flow renders only after a selected-block request succeeds or fails.

`MermaidChart` continues to emit node clicks and does not call the API directly. This preserves its present reusable rendering role.

## Error Handling

- No selected block: the explain action is unavailable.
- Terminal or inferred Mermaid nodes without a stored block: the action is unavailable.
- Invalid exercise or block IDs: backend returns 404.
- Oversized student code or malformed payload: backend returns 400.
- AI failure: backend returns a controlled 502 response; the frontend shows a concise retry message.

## Testing

- Backend tests cover block lookup, request validation, prompt construction, and AI failure mapping.
- API client tests cover the new request path and payload.
- Practice view tests cover selected block state, request payload, loading, successful inline explanation, and failure display.
- Existing Mermaid click tests continue to guarantee node selection behavior.

## Non-Goals

- No automatic AI call on every block click.
- No explanation modal, floating card, or chat history.
- No additional AI call during live typing.
- No change to green/orange structural validation.
