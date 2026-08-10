# Natural Language Practice Layout Design

## Goal

Place the answer-mode selector in the application navigation beside `Criar exercício` and give natural-language practice a full-width reading and response layout.

## Navigation Ownership

`App.vue` owns the selected practice mode while a practice exercise is open. It displays a compact native select between `Catálogo` and `Criar exercício` only when the active exercise permits more than one answer mode.

`PracticeView` emits its resolved available modes after loading the exercise and receives the selected mode as a prop. The existing default remains both `code` and `natural`; a later exercise can limit the list through `answerModes`.

## Layout

Python mode keeps the current two-column practice layout.

Natural-language mode renders a distinct full-width workspace:

1. The exercise statement spans the full available content width.
2. The explanation field and `Avaliar lógica` action appear below it.
3. Feedback and the learner Mermaid flowchart appear below the explanation.
4. When the score is above 80%, the reference Mermaid flowchart appears below the learner flowchart.

The reference flowchart remains hidden at scores of 80% or lower.

## Testing

Frontend tests cover the top-navigation selector only during practice, mode propagation to the practice view, and the natural-language full-width layout with learner flow below the response field.
