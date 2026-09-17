# Catalog Bulk Exercise Management Design

## Goal

Replace the catalog's exercise cards with a pageable list that lets an author view, open, edit, select, and delete one or more registered exercises. A confirmed deletion also removes every evaluator batch association, review, and block review for the selected exercises.

## Scope

This design changes the existing catalog only. It does not change the evaluator's access page, batch import, exercise creation, or practice workflow.

## Catalog Experience

The catalog opens directly on a list of all registered exercises, including drafts and approved exercises. It provides a subject filter and a server-paged result set of 20 rows.

Each row presents a checkbox, title, subject, status, and concise actions for opening the exercise, editing it, and selecting it for deletion. A header checkbox selects every row on the current page. The bulk toolbar stays disabled until at least one row is selected, then displays the selected count and an exclusion command. Page controls show the active page, total results, and previous/next navigation.

Deletion uses the browser's confirmation dialog. Its text names the selected count and states that evaluator batches, access sessions, general opinions, and block reviews linked to those questions will be removed. The same confirmation is used for the row-level delete action, with a single selected ID. After deletion, the catalog reloads the same page; if the last page becomes empty, it moves to the nearest valid page.

## API

`GET /api/catalog/exercises?page=<positive integer>&perPage=<positive integer up to 100>&subjectId=<optional id>` returns:

```json
{
  "exercises": [{ "id": "...", "title": "...", "subjectName": "...", "status": "draft", "updatedAt": "..." }],
  "page": 1,
  "perPage": 20,
  "total": 47,
  "totalPages": 3
}
```

`DELETE /api/exercises` accepts `{ "exerciseIds": ["..."] }` and returns `{ "deletedExerciseIds": ["..."], "deletedReviewCount": 0, "deletedBatchCount": 0 }`. The service returns `400` for an empty or malformed selection and deletes only IDs that exist. A missing ID does not make a valid selection fail.

## Deletion Integrity

The store performs deletion inside one transaction for both SQLite and PostgreSQL. It deletes evaluator block reviews and evaluator general reviews for the selected exercise IDs, removes selected question associations from evaluator batches, deletes batches left without questions (which cascades their sessions), and finally deletes the exercises. Existing flow blocks, examples, and rubric candidates already cascade from exercises.

The catalog's question deletion intentionally removes evaluator data rather than retaining snapshots or blocking authors, as approved by the product owner.

## Storage Interfaces

The common storage protocol gains `list_catalog_exercises(page, per_page, subject_id=None)` and `delete_exercises(exercise_ids)`. SQLite and PostgreSQL implement the same page metadata and deletion result contract.

## Error Handling

The frontend keeps the current list visible when loading, pagination, or deletion fails, then shows the API error. It clears only successfully deleted IDs from selection. The backend validates page values and caps `perPage` at 100 so the catalog cannot request an unbounded result set.

## Tests

Backend tests cover page ordering, subject filtering, page metadata, invalid query values, bulk deletion, evaluator review cleanup, empty-batch cleanup, and the existing exercise workflow after deletion. Frontend tests cover list rendering, selection, single and bulk confirmation paths, reload after deletion, subject filter changes, and page navigation.
