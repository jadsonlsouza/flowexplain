# Practice Answer Mode Selector Design

## Goal

Replace the two visible answer-mode buttons in the practice panel with one compact dropdown positioned at the upper-left of the response area.

## Learner Experience

The selector shows the active mode and offers `Código Python` and `Linguagem natural`.
Changing it swaps only the response workspace. The Python draft and the natural-language draft remain intact while the learner alternates modes.

This existing practice screen permits both modes. The selector is not part of the exercise statement or reference flowchart.

## Future Restriction Boundary

The view owns an `availableAnswerModes` configuration. It defaults to both `code` and `natural`, so current exercises remain freely switchable. A later exercise-type field can provide a single permitted mode; when only one mode is available, the selector is hidden and that workspace is shown directly.

This change does not add database fields, migrations, or teacher configuration screens.

## Accessibility and Testing

Use a native labelled `select` control. It must be keyboard-operable and expose the active answer mode. Frontend tests verify that it replaces the two buttons, changes the visible workspace, preserves both drafts, and can be hidden when one mode is permitted.
