# Natural Language Practice Mode Design

## Goal

Add a second way to answer an existing programming exercise: the learner explains the algorithm in natural language, receives an AI-generated flowchart of that explanation, and gets a semantic score against the exercise reference flow.

## Learner Experience

The practice view has a segmented mode selector with `Código Python` and `Explicar a lógica`. Each mode keeps its own draft while the learner switches between them.

In natural-language mode, the page shows the problem statement, a large response field, and an `Avaliar lógica` command. The learner may edit the explanation and submit new attempts at any time. Editing clears the previous natural-language result until the next evaluation.

After each evaluation, the learner always sees:

- percentage score;
- short Portuguese feedback focused on the algorithm's logic and sequence;
- the Mermaid flowchart generated from the learner explanation.

The reference flowchart remains hidden while the score is `80%` or lower. Scores greater than `80%` mark the attempt as correct and reveal the reference flowchart beside the learner flowchart for comparison.

## Evaluation Contract

`POST /api/exercises/:id/natural-language-evaluations` accepts `{ "answer": string }` and uses the exercise prompt, Mermaid reference flow, and reference blocks as context. The model returns JSON with exactly:

```json
{
  "score": 0,
  "feedback": "",
  "studentMermaid": "flowchart TD...",
  "nodes": [],
  "comparison": {
    "coveredReferenceNodeIds": [],
    "missingReferenceNodeIds": [],
    "summary": ""
  }
}
```

`score` is an integer from 0 through 100. The backend derives `isCorrect` from `score > 80`; the model must not choose it. The score measures logical ideas and their sequence, not wording, Python syntax, or variable names.

The backend validates Mermaid syntax and references only known, non-terminal reference node IDs in `comparison`. It returns one compact `evaluation` object containing the validated model fields and `isCorrect`.

## Flowchart and Prompt Rules

The student Mermaid chart follows the existing educational rules: `flowchart TD`, quoted labels, input/output as parallelograms, decisions as diamonds, and no source code in labels. It describes the learner's stated logic, including omissions or incorrect decisions when those are relevant to feedback.

The system prompt requires concise Portuguese feedback that identifies at most two conceptual strengths or gaps without supplying the missing solution. It may discuss categories such as loop, condition, accumulation, or output, but never reveals the hidden reference Mermaid before the threshold is met.

## UI States

- Initial: statement, empty explanation, and no chart.
- Evaluating: response remains visible; evaluation command is disabled.
- Evaluated at `0-80`: score, feedback, and learner chart are visible; reference chart is hidden.
- Evaluated at `81-100`: correct status, score, feedback, learner chart, and reference chart appear in a two-column comparison on wide screens and stacked on small screens.
- Error: response remains editable, no reference chart is revealed, and a short retry message is shown.

## Testing

- Backend API tests cover empty answer rejection, missing exercise, invalid model JSON, score bounds, invalid Mermaid, invalid reference node IDs, and correct derivation at scores 80 and 81.
- AI prompt tests assert semantic scoring, Portuguese feedback, hidden-reference rule, and Mermaid contract.
- Frontend API-client tests cover the evaluation request.
- Practice-view tests cover mode switching, preserved drafts, every result state, threshold behavior, retry after edits, and failed requests.

## Non-Goals

- Do not execute natural-language answers as Python.
- Do not reveal the reference Mermaid at `80%` or below.
- Do not alter the current Python editor, AST validation, or live flowchart behavior.
