"""Regenerate canonical block explanations once per stored exercise.

This operator-only command never repairs an invalid model response. A failed
question is reported and left untouched; a valid question is replaced as one
transaction containing every block explanation and the terminal explanation.
"""

import argparse
import json
import os

from flow_live.ai import OpenAIAssistantService
from flow_live.store_factory import create_store
from flow_live.validation import normalize_generated_explanations


def regenerate_all_explanations(store, generator, dry_run=False, limit=None):
    exercise_ids = store.list_explanation_regeneration_exercise_ids()
    if limit is not None:
        exercise_ids = exercise_ids[:limit]

    report = {"updated": [], "failed": []}
    for exercise_id in exercise_ids:
        try:
            exercise = store.get_exercise(exercise_id)
            generated = generator.generate_explanations(
                exercise["prompt"],
                exercise["referenceCode"],
                exercise["mermaid"],
                exercise["blocks"],
            )
            explanations = normalize_generated_explanations(
                generated,
                exercise["blocks"],
                exercise["referenceCode"],
            )
            if not dry_run:
                store.replace_explanations(exercise_id, explanations)
            report["updated"].append(exercise_id)
        except Exception as error:
            report["failed"].append({"id": exercise_id, "error": str(error)})
    return report


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Regenerate every stored exercise explanation with one AI call per exercise."
    )
    parser.add_argument("--apply", action="store_true", help="Write valid regenerated explanations.")
    parser.add_argument("--limit", type=int, help="Process only the first N eligible exercises.")
    args = parser.parse_args()

    store = create_store(
        os.getenv("DATABASE_URL"),
        os.getenv("DATABASE_PATH", "backend/flow_live/flow_live.db"),
    )
    exercise_ids = store.list_explanation_regeneration_exercise_ids()
    if args.limit is not None:
        exercise_ids = exercise_ids[:args.limit]
    if not args.apply:
        print(json.dumps({"eligible": len(exercise_ids), "message": "Use --apply to make one AI call per question."}))
        return 0

    report = regenerate_all_explanations(
        store,
        OpenAIAssistantService(),
        limit=args.limit,
    )
    print(json.dumps(report, ensure_ascii=False))
    return 1 if report["failed"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
