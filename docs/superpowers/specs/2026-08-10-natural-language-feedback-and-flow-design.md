# Natural Language Feedback and Flow Design

## Goal

Improve natural-language evaluations with a more substantial pedagogical response and a Mermaid flowchart that consistently uses standard flowchart shapes.

## AI Response

The model returns one Portuguese feedback paragraph of three to five concise sentences. It identifies relevant strengths, logical gaps, and a conceptual next step without revealing the reference solution or Mermaid.

The prompt requires these Mermaid shapes:

- start and end: terminal `A(["Texto"])`;
- input and output: parallelogram `A[/"Texto"/]`;
- processing: rectangle `A["Texto"]`;
- decisions: diamond `A{"Texto"}`.

The flow remains abstract, in Portuguese, starts with `flowchart TD`, and does not use Python source code in labels.

## Learner Interface

In natural-language practice, the feedback score and paragraph appear in a dedicated `Feedback da avaliação` panel. The learner Mermaid chart appears in a separate `Seu fluxograma` panel below it. A correct evaluation continues to reveal the reference chart only after a score above 80%.

## Testing

Backend prompt tests assert the expanded feedback guidance and all four Mermaid shape rules. Frontend tests assert that feedback and learner flow are separate panels after evaluation.
