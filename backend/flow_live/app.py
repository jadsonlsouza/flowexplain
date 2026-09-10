import ast
import csv
import io
import json
import os
from pathlib import Path

from flask import Flask, jsonify, request, send_file

try:
    from .ai import BlockExplanationServiceError, MissingAIConfiguration, OpenAIAssistantService
    from .storage import ExerciseStore
    from .student_flow_validation import StudentFlowPayloadError, normalize_student_flow_payload
    from .natural_language_validation import NaturalLanguageEvaluationError, normalize_natural_language_evaluation
    from .validation import (
        GeneratedPayloadError,
        extract_mermaid_node_ids,
        extract_mermaid_terminal_node_ids,
        normalize_generated_payload,
    )
except ImportError:  # pragma: no cover - supports `python backend/flow_live/app.py`
    from flow_live.ai import BlockExplanationServiceError, MissingAIConfiguration, OpenAIAssistantService
    from flow_live.storage import ExerciseStore
    from flow_live.student_flow_validation import StudentFlowPayloadError, normalize_student_flow_payload
    from flow_live.natural_language_validation import NaturalLanguageEvaluationError, normalize_natural_language_evaluation
    from flow_live.validation import (
        GeneratedPayloadError,
        extract_mermaid_node_ids,
        extract_mermaid_terminal_node_ids,
        normalize_generated_payload,
    )

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover
    load_dotenv = None

try:
    from flask_cors import CORS
except ImportError:  # pragma: no cover
    CORS = None


def clean(value):
    return str(value or "").strip()


MAX_BLOCK_EXPLANATION_CODE_LENGTH = 12000
BLOCK_EXPLANATION_STATES = {"pending", "partial", "completed"}
MAX_RUBRIC_REPAIR_ATTEMPTS = 3
OPTIONAL_REFERENCE_FIELDS = {
    "insideRef",
    "parentRef",
    "outsideRef",
    "beforeRef",
    "afterRef",
}


def require_fields(payload, fields):
    return [field for field in fields if not clean(payload.get(field))]


def normalize_regenerated_blocks(exercise, generated):
    if not isinstance(generated, dict):
        raise GeneratedPayloadError("Generated payload must be a JSON object.")

    generated_blocks = generated.get("blocks")
    identity_fields = ("id", "mermaidNodeId", "label", "kind")
    if not isinstance(generated_blocks, list) or any(
        not isinstance(block, dict) for block in generated_blocks
    ):
        raise GeneratedPayloadError("blocks must contain block objects.")
    generated_identity = [
        {field: block.get(field) for field in identity_fields}
        for block in generated_blocks
    ]
    existing_identity = [
        {field: block.get(field) for field in identity_fields}
        for block in exercise["blocks"]
    ]
    if generated_identity != existing_identity:
        raise GeneratedPayloadError("Generated blocks must preserve identity, label, kind, and order.")

    existing_hints = {block["id"]: block.get("hint", "") for block in exercise["blocks"]}
    existing_explanations = {
        block["id"]: block["explanation"]
        for block in exercise.get("generationPayload", {}).get("blocks", [])
        if isinstance(block, dict) and "explanation" in block
    }
    generated_blocks = [
        {
            **{field: value for field, value in block.items() if field != "explanation"},
            "hint": clean(block.get("hint")) or existing_hints.get(block.get("id"), ""),
            **(
                {"explanation": existing_explanations[block.get("id")]}
                if block.get("id") in existing_explanations
                else {}
            ),
        }
        for block in generated_blocks
    ]

    normalized = normalize_generated_payload(
        {
            **exercise["generationPayload"],
            "title": exercise["title"],
            "subject": exercise["subject"]["name"],
            "prompt": exercise["prompt"],
            "referenceCode": exercise["referenceCode"],
            "mermaid": exercise["mermaid"],
            "blocks": generated_blocks,
        },
        fallback_prompt=exercise["prompt"],
        fallback_code=exercise["referenceCode"],
    )
    return normalized["blocks"]


def is_reference_order_error(error):
    return str(error).startswith("reference ") and str(error).endswith(
        " must be declared before use."
    )


def drop_impossible_optional_references(generated, error):
    reference = str(error).removeprefix("reference ").removesuffix(
        " must be declared before use."
    )
    if not isinstance(generated, dict) or not reference:
        return generated

    def clean_requirement(requirement):
        if not isinstance(requirement, dict):
            return requirement
        return {
            field: value
            for field, value in requirement.items()
            if field not in OPTIONAL_REFERENCE_FIELDS or value != reference
        }

    def clean_rubric(rubric):
        if not isinstance(rubric, dict):
            return rubric
        return {
            **rubric,
            "allOf": [clean_requirement(item) for item in rubric.get("allOf", [])],
            "anyOf": [
                {
                    **group,
                    "allOf": [clean_requirement(item) for item in group.get("allOf", [])],
                }
                if isinstance(group, dict)
                else group
                for group in rubric.get("anyOf", [])
            ],
        }

    blocks = generated.get("blocks")
    if not isinstance(blocks, list):
        return generated
    return {
        **generated,
        "blocks": [
            {**block, "rubric": clean_rubric(block.get("rubric"))}
            if isinstance(block, dict)
            else block
            for block in blocks
        ],
    }


def create_app(test_config=None):
    if load_dotenv is not None:
        load_dotenv()

    app = Flask(__name__)
    if CORS is not None:
        CORS(app)

    @app.after_request
    def add_cors_headers(response):
        if "Access-Control-Allow-Origin" not in response.headers:
            response.headers["Access-Control-Allow-Origin"] = "*"
        if "Access-Control-Allow-Headers" not in response.headers:
            response.headers["Access-Control-Allow-Headers"] = "Content-Type"
        if "Access-Control-Allow-Methods" not in response.headers:
            response.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, OPTIONS"
        return response

    default_db = Path(__file__).resolve().parent.parent / "data" / "fluxograma_live.sqlite"
    app.config.from_mapping(
        DATABASE_PATH=os.getenv("DATABASE_PATH", str(default_db)),
        PUBLIC_BASE_URL=os.getenv("PUBLIC_BASE_URL", "http://localhost:5173"),
        GENERATOR=None,
        ASSISTANT=None,
    )
    if test_config:
        app.config.update(test_config)

    store = ExerciseStore(app.config["DATABASE_PATH"])
    generator = app.config["GENERATOR"] or OpenAIAssistantService()
    assistant = app.config["ASSISTANT"] or generator
    app.extensions["exercise_store"] = store
    app.extensions["exercise_generator"] = generator
    app.extensions["exercise_assistant"] = assistant

    @app.get("/health")
    def health():
        return jsonify({"status": "ok"})

    @app.post("/api/exercises/drafts")
    def create_draft_exercise():
        payload = request.get_json(silent=True) or {}
        errors = require_fields(payload, ["prompt", "referenceCode"])
        if errors:
            return jsonify({"error": ", ".join(errors)}), 400
        try:
            generated = generator.generate_exercise(
                clean(payload.get("prompt")),
                clean(payload.get("referenceCode")),
                clean(payload.get("subject")) or "Sem assunto",
                payload.get("examples") or [],
            )
            normalized = normalize_generated_payload(
                generated,
                fallback_prompt=clean(payload.get("prompt")),
                fallback_code=clean(payload.get("referenceCode")),
            )
            exercise_id = store.create_draft(normalized)
        except MissingAIConfiguration as exc:
            return jsonify({"error": str(exc)}), 503
        except json.JSONDecodeError:
            return jsonify({"error": "AI response was not valid JSON."}), 422
        except GeneratedPayloadError as exc:
            return jsonify({"error": str(exc)}), 422
        return jsonify({"exercise": store.get_exercise(exercise_id)}), 201

    @app.post("/api/evaluator/imports")
    def import_evaluator_exercises():
        uploaded = request.files.get("file")
        if uploaded is None:
            return jsonify({"error": "file is required."}), 400
        try:
            source = uploaded.read().decode("utf-8-sig")
        except UnicodeDecodeError:
            return jsonify({"error": "file must be UTF-8 CSV."}), 400

        reader = csv.DictReader(io.StringIO(source))
        columns = reader.fieldnames or []
        column_names = set(columns)
        if len(column_names) != len(columns) or column_names not in (
            {"enunciado", "codigo"},
            {"enunciado", "codigo", "assunto"},
        ):
            return jsonify({"error": "CSV columns must be enunciado, codigo, and optional assunto."}), 400

        rows = []
        for source_row, row in enumerate(reader, start=1):
            if not any(clean(value) for value in row.values()):
                continue
            prompt = clean(row.get("enunciado"))
            reference_code = clean(row.get("codigo"))
            subject = clean(row.get("assunto")) or "Sem assunto"
            missing = require_fields(
                {"prompt": prompt, "referenceCode": reference_code},
                ["prompt", "referenceCode"],
            )
            if missing:
                rows.append({"row": source_row, "error": ", ".join(missing)})
                continue
            try:
                generated = generator.generate_exercise(prompt, reference_code, subject, [])
                for repair_attempt in range(3):
                    try:
                        normalized = normalize_generated_payload(generated, fallback_prompt=prompt, fallback_code=reference_code)
                        break
                    except GeneratedPayloadError as exc:
                        if repair_attempt == 2 or not hasattr(generator, "repair_generated_exercise"):
                            raise
                        generated = generator.repair_generated_exercise(generated, str(exc))
                exercise_id = store.create_draft(normalized)
                exercise = store.approve_exercise(exercise_id)
                rows.append(
                    {
                        "row": source_row,
                        "title": exercise["title"],
                        "exercise": exercise,
                    }
                )
            except MissingAIConfiguration as exc:
                rows.append({"row": source_row, "error": str(exc)})
            except json.JSONDecodeError:
                rows.append({"row": source_row, "error": "AI response was not valid JSON."})
            except GeneratedPayloadError as exc:
                rows.append({"row": source_row, "error": str(exc)})

        created = sum("exercise" in row for row in rows)
        return jsonify(
            {
                "total": len(rows),
                "created": created,
                "failed": len(rows) - created,
                "rows": rows,
            }
        )

    @app.post("/api/evaluator/import-row")
    def import_evaluator_row():
        payload = request.get_json(silent=True) or {}
        prompt = clean(payload.get("enunciado"))
        reference_code = clean(payload.get("codigo"))
        subject = clean(payload.get("assunto")) or "Sem assunto"
        missing = require_fields({"prompt": prompt, "referenceCode": reference_code}, ["prompt", "referenceCode"])
        if missing:
            return jsonify({"error": ", ".join(missing)}), 400
        existing = store.find_exercise_by_prompt_and_reference_code(prompt, reference_code)
        if existing is not None:
            return jsonify({"exercise": existing, "skipped": True}), 200
        try:
            generated = generator.generate_exercise(prompt, reference_code, subject, [])
            for repair_attempt in range(3):
                try:
                    normalized = normalize_generated_payload(generated, fallback_prompt=prompt, fallback_code=reference_code)
                    break
                except GeneratedPayloadError as exc:
                    if repair_attempt == 2 or not hasattr(generator, "repair_generated_exercise"):
                        raise
                    generated = generator.repair_generated_exercise(generated, str(exc))
            exercise_id = store.create_draft(normalized)
            exercise = store.approve_exercise(exercise_id)
        except MissingAIConfiguration as exc:
            return jsonify({"error": str(exc)}), 503
        except json.JSONDecodeError:
            return jsonify({"error": "AI response was not valid JSON."}), 422
        except GeneratedPayloadError as exc:
            return jsonify({"error": str(exc)}), 422
        return jsonify({"exercise": exercise}), 201

    @app.get("/api/evaluator/exercises")
    def list_evaluator_exercises():
        return jsonify({"exercises": store.list_evaluator_exercises()})

    @app.get("/api/evaluator/batches")
    def list_evaluator_batches():
        return jsonify({"batches": store.list_evaluator_batches()})

    @app.post("/api/evaluator/batches")
    def create_evaluator_batch():
        payload = request.get_json(silent=True) or {}
        try:
            batch = store.create_evaluator_batch(payload.get("name"), payload.get("exerciseIds"))
        except KeyError as exc:
            return jsonify({"error": str(exc).strip("'")}), 404
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        return jsonify({"batch": batch}), 201

    @app.post("/api/evaluator/access")
    def open_evaluator_access():
        payload = request.get_json(silent=True) or {}
        try:
            session = store.open_evaluator_session(
                payload.get("accessCode"), payload.get("reviewerName")
            )
            progress = store.get_evaluator_session_progress(session["id"])
        except KeyError as exc:
            return jsonify({"error": str(exc).strip("'")}), 404
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        return jsonify({"session": session, "progress": progress})

    @app.get("/api/evaluator/sessions/<session_id>")
    def get_evaluator_session(session_id):
        try:
            progress = store.get_evaluator_session_progress(session_id)
        except KeyError as exc:
            return jsonify({"error": str(exc).strip("'")}), 404
        return jsonify({"progress": progress})

    @app.put("/api/evaluator/sessions/<session_id>/reviews/<exercise_id>")
    def save_evaluator_general_review(session_id, exercise_id):
        payload = request.get_json(silent=True) or {}
        try:
            review = store.save_evaluator_general_review(
                session_id, exercise_id, payload.get("opinion")
            )
            progress = store.get_evaluator_session_progress(session_id)
        except KeyError as exc:
            return jsonify({"error": str(exc).strip("'")}), 404
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        return jsonify({"review": review, "progress": progress})

    @app.put(
        "/api/evaluator/sessions/<session_id>/reviews/<exercise_id>/blocks/<block_id>"
    )
    def save_evaluator_block_review(session_id, exercise_id, block_id):
        payload = request.get_json(silent=True) or {}
        decision = payload.get("decision")
        if decision is None and isinstance(payload.get("isCorrect"), bool):
            decision = "correct" if payload["isCorrect"] else "incorrect"
        if decision not in {"correct", "partial", "incorrect"} or not isinstance(
            payload.get("observation"), str
        ):
            return jsonify({"error": "decision must be correct, partial, or incorrect and observation must be a string."}), 400
        try:
            review = store.save_evaluator_block_review(
                session_id,
                exercise_id,
                block_id,
                decision,
                payload["observation"],
            )
            progress = store.get_evaluator_session_progress(session_id)
        except KeyError as exc:
            return jsonify({"error": str(exc).strip("'")}), 404
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        return jsonify({"review": review, "progress": progress})

    @app.post("/api/evaluator/sessions/<session_id>/reviews/<exercise_id>/complete")
    def complete_evaluator_review(session_id, exercise_id):
        try:
            progress = store.complete_evaluator_question(session_id, exercise_id)
        except KeyError as exc:
            return jsonify({"error": str(exc).strip("'")}), 404
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 422
        return jsonify({"progress": progress})

    def evaluator_csv_download(rows, filename):
        output = io.StringIO(newline="")
        if rows:
            writer = csv.DictWriter(output, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        data = io.BytesIO(output.getvalue().encode("utf-8-sig"))
        return send_file(
            data,
            mimetype="text/csv",
            as_attachment=True,
            download_name=filename,
        )

    @app.get("/api/evaluator/export.csv")
    def export_all_evaluator_batches():
        return evaluator_csv_download(
            store.export_all_evaluator_batches(),
            "avaliacoes-todos-os-lotes.csv",
        )

    @app.get("/api/evaluator/batches/<batch_id>/export.csv")
    def export_evaluator_batch(batch_id):
        try:
            rows = store.export_evaluator_batch(batch_id)
        except KeyError as exc:
            return jsonify({"error": str(exc).strip("'")}), 404
        return evaluator_csv_download(rows, f"evaluator-batch-{batch_id}.csv")

    @app.put("/api/exercises/<exercise_id>")
    def update_draft_exercise(exercise_id):
        payload = request.get_json(silent=True) or {}
        errors = require_fields(payload, ["prompt", "referenceCode"])
        if errors:
            return jsonify({"error": ", ".join(errors)}), 400
        try:
            normalized = normalize_generated_payload(
                payload,
                fallback_prompt=clean(payload.get("prompt")),
                fallback_code=clean(payload.get("referenceCode")),
            )
            exercise = store.update_draft(exercise_id, normalized)
        except KeyError:
            return jsonify({"error": "Exercise not found."}), 404
        except GeneratedPayloadError as exc:
            return jsonify({"error": str(exc)}), 422
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 409
        return jsonify({"exercise": exercise})

    @app.post("/api/exercises/<exercise_id>/approve")
    def approve_exercise(exercise_id):
        exercise = store.get_exercise(exercise_id)
        if exercise is None:
            return jsonify({"error": "Exercise not found."}), 404
        try:
            normalize_generated_payload(
                exercise["generationPayload"],
                fallback_prompt=exercise["prompt"],
                fallback_code=exercise["referenceCode"],
            )
            approved = store.approve_exercise(exercise_id)
        except GeneratedPayloadError as exc:
            return jsonify({"error": str(exc)}), 422
        return jsonify({"exercise": approved})

    @app.get("/api/subjects")
    def list_subjects():
        return jsonify({"subjects": store.list_subjects()})

    @app.get("/api/subjects/<subject_id>/exercises")
    def list_subject_exercises(subject_id):
        return jsonify({"exercises": store.list_approved_exercises(subject_id)})

    @app.get("/api/exercises/<exercise_id>")
    def get_exercise(exercise_id):
        exercise = store.get_exercise(exercise_id)
        if exercise is None:
            return jsonify({"error": "Exercise not found."}), 404
        return jsonify({"exercise": exercise})

    @app.post("/api/exercises/<exercise_id>/rubrics/candidate")
    def create_rubric_candidate(exercise_id):
        exercise = store.get_exercise(exercise_id)
        if exercise is None:
            return jsonify({"error": "Exercise not found."}), 404
        try:
            generated = assistant.regenerate_rubrics(exercise)
            for repair_attempt in range(MAX_RUBRIC_REPAIR_ATTEMPTS + 1):
                try:
                    blocks = normalize_regenerated_blocks(exercise, generated)
                    break
                except GeneratedPayloadError as error:
                    if not is_reference_order_error(error) or repair_attempt == MAX_RUBRIC_REPAIR_ATTEMPTS:
                        raise
                    generated = assistant.repair_rubrics(
                        exercise,
                        generated.get("blocks", []) if isinstance(generated, dict) else [],
                        str(error),
                    )
            else:  # pragma: no cover - loop always breaks or raises.
                raise GeneratedPayloadError("Could not repair generated rubrics.")
            candidate = store.create_rubric_candidate(exercise_id, blocks, attempt=1)
        except MissingAIConfiguration as exc:
            return jsonify({"error": str(exc)}), 503
        except json.JSONDecodeError:
            return jsonify({"error": "AI response was not valid JSON."}), 422
        except GeneratedPayloadError as exc:
            return jsonify({"error": str(exc)}), 422
        return jsonify({"candidate": candidate}), 201

    @app.post("/api/exercises/<exercise_id>/rubrics/candidate/<token>/revise")
    def revise_rubric_candidate(exercise_id, token):
        exercise = store.get_exercise(exercise_id)
        candidate = store.get_rubric_candidate(exercise_id, token)
        payload = request.get_json(silent=True) or {}
        failures = payload.get("failures")
        if exercise is None:
            return jsonify({"error": "Exercise not found."}), 404
        if candidate is None:
            return jsonify({"error": "Rubric candidate not found or expired."}), 404
        if candidate["attempt"] >= 3:
            return jsonify({"error": "Rubric candidate attempt limit reached."}), 422
        if not isinstance(failures, list) or any(
            not isinstance(item, dict) or not all(clean(item.get(field)) for field in ("id", "label", "reason"))
            for item in failures
        ):
            return jsonify({"error": "failures must contain id, label, and reason."}), 422
        try:
            blocks = normalize_regenerated_blocks(
                exercise,
                assistant.revise_rubrics(exercise, candidate["blocks"], failures),
            )
            next_candidate = store.create_rubric_candidate(exercise_id, blocks, candidate["attempt"] + 1)
            store.consume_rubric_candidate(exercise_id, token)
        except MissingAIConfiguration as exc:
            return jsonify({"error": str(exc)}), 503
        except (json.JSONDecodeError, GeneratedPayloadError) as exc:
            return jsonify({"error": str(exc) or "AI response was not valid JSON."}), 422
        return jsonify({"candidate": next_candidate}), 201

    @app.post("/api/exercises/<exercise_id>/rubrics/candidate/<token>/commit")
    def commit_rubric_candidate(exercise_id, token):
        candidate = store.consume_rubric_candidate(exercise_id, token)
        if candidate is None:
            return jsonify({"error": "Rubric candidate not found or expired."}), 404
        return jsonify({"exercise": store.replace_blocks(exercise_id, candidate["blocks"])})

    @app.post("/api/exercises/<exercise_id>/rubrics/regenerate")
    def regenerate_rubrics(exercise_id):
        exercise = store.get_exercise(exercise_id)
        if exercise is None:
            return jsonify({"error": "Exercise not found."}), 404

        try:
            generated = assistant.regenerate_rubrics(exercise)
            for repair_attempt in range(MAX_RUBRIC_REPAIR_ATTEMPTS + 1):
                try:
                    blocks = normalize_regenerated_blocks(exercise, generated)
                    break
                except GeneratedPayloadError as error:
                    if not is_reference_order_error(error):
                        raise
                    if repair_attempt == MAX_RUBRIC_REPAIR_ATTEMPTS:
                        fallback = drop_impossible_optional_references(generated, error)
                        if fallback == generated:
                            raise
                        blocks = normalize_regenerated_blocks(exercise, fallback)
                        break
                    generated = assistant.repair_rubrics(
                        exercise,
                        generated.get("blocks", []) if isinstance(generated, dict) else [],
                        str(error),
                    )
            else:  # pragma: no cover - loop always breaks or raises.
                raise GeneratedPayloadError("Could not repair generated rubrics.")
            updated = store.replace_blocks(exercise_id, blocks)
        except MissingAIConfiguration as exc:
            return jsonify({"error": str(exc)}), 503
        except json.JSONDecodeError:
            return jsonify({"error": "AI response was not valid JSON."}), 422
        except GeneratedPayloadError as exc:
            return jsonify({"error": str(exc)}), 422

        return jsonify({"exercise": updated})

    @app.post("/api/exercises/<exercise_id>/natural-language-evaluations")
    def evaluate_natural_language(exercise_id):
        exercise = store.get_exercise(exercise_id)
        if exercise is None:
            return jsonify({"error": "Exercise not found."}), 404
        answer = clean((request.get_json(silent=True) or {}).get("answer"))
        if not answer:
            return jsonify({"error": "answer is required."}), 400
        try:
            evaluation = normalize_natural_language_evaluation(
                assistant.evaluate_natural_language(exercise, answer), exercise
            )
        except MissingAIConfiguration as exc:
            return jsonify({"error": str(exc)}), 503
        except (json.JSONDecodeError, NaturalLanguageEvaluationError) as exc:
            return jsonify({"error": str(exc)}), 422
        return jsonify({"evaluation": evaluation})

    @app.post("/api/exercises/<exercise_id>/student-flow")
    def generate_student_flow(exercise_id):
        exercise = store.get_exercise(exercise_id)
        if exercise is None:
            return jsonify({"error": "Exercise not found."}), 404

        payload = request.get_json(silent=True)
        if not request.is_json or payload is None or not isinstance(payload, dict):
            return jsonify({"error": "Request body must be a JSON object."}), 422

        student_code = payload.get("studentCode", "")
        if not isinstance(student_code, str):
            return jsonify({"error": "studentCode must be a string."}), 422
        if not student_code.strip():
            return jsonify({"error": "studentCode is required."}), 400

        try:
            ast.parse(student_code)
        except SyntaxError as exc:
            return jsonify({"error": str(exc)}), 422

        try:
            generated = assistant.generate_student_flow(exercise, student_code)
            reference_mermaid_node_ids = extract_mermaid_node_ids(exercise["mermaid"])
            original_mermaid = (exercise.get("generationPayload") or {}).get("mermaid", "")
            reference_terminal_node_ids = (
                extract_mermaid_terminal_node_ids(exercise["mermaid"])
                | extract_mermaid_terminal_node_ids(original_mermaid)
            )
            reference_node_ids = {
                str(block.get("mermaidNodeId"))
                for block in exercise.get("blocks", [])
                if block.get("mermaidNodeId")
                and str(block.get("mermaidNodeId")) in reference_mermaid_node_ids
                and str(block.get("mermaidNodeId")) not in reference_terminal_node_ids
            }
            flow = normalize_student_flow_payload(
                generated,
                reference_node_ids,
                reference_node_aliases={
                    str(block.get("id")): block.get("mermaidNodeId")
                    for block in exercise.get("blocks", [])
                    if block.get("id") is not None
                    and block.get("mermaidNodeId")
                    and str(block.get("mermaidNodeId")) in reference_node_ids
                },
            )
        except MissingAIConfiguration as exc:
            return jsonify({"error": str(exc)}), 503
        except json.JSONDecodeError:
            return jsonify({"error": "AI response was not valid JSON."}), 422
        except StudentFlowPayloadError as exc:
            return jsonify({"error": str(exc)}), 422

        return jsonify({"flow": flow})

    @app.post("/api/exercises/<exercise_id>/hint")
    def create_hint(exercise_id):
        exercise = store.get_exercise(exercise_id)
        if exercise is None:
            return jsonify({"error": "Exercise not found."}), 404
        payload = request.get_json(silent=True) or {}
        pending_ids = set(payload.get("pendingBlockIds") or [])
        pending_blocks = [block for block in exercise["blocks"] if block["id"] in pending_ids]
        if not pending_blocks:
            pending_blocks = exercise["blocks"]
        try:
            hint = assistant.create_hint(exercise, clean(payload.get("studentCode")), pending_blocks)
        except MissingAIConfiguration as exc:
            return jsonify({"error": str(exc)}), 503
        return jsonify({"hint": hint})

    @app.post("/api/exercises/<exercise_id>/blocks/<block_id>/explanation")
    def create_block_explanation(exercise_id, block_id):
        exercise = store.get_exercise(exercise_id)
        if exercise is None:
            return jsonify({"error": "Exercise not found."}), 404

        block = next((item for item in exercise["blocks"] if item["id"] == block_id), None)
        if block is None:
            return jsonify({"error": "Block not found."}), 404

        payload = request.get_json(silent=True)
        if not isinstance(payload, dict) or not isinstance(payload.get("studentCode", ""), str):
            return jsonify({"error": "studentCode must be a string."}), 400

        student_code = payload.get("studentCode", "")
        block_state = payload.get("blockState")
        if block_state not in BLOCK_EXPLANATION_STATES:
            return jsonify({"error": "blockState is invalid."}), 400
        if len(student_code) > MAX_BLOCK_EXPLANATION_CODE_LENGTH:
            return jsonify({"error": "studentCode is too long."}), 400

        try:
            explanation = assistant.create_block_explanation(
                exercise,
                block,
                student_code,
                block_state,
            )
        except MissingAIConfiguration as exc:
            return jsonify({"error": str(exc)}), 503
        except BlockExplanationServiceError as exc:
            return jsonify({"error": str(exc)}), 502
        return jsonify({"explanation": explanation})

    @app.post("/api/exercises/<exercise_id>/final-review")
    def create_final_review(exercise_id):
        exercise = store.get_exercise(exercise_id)
        if exercise is None:
            return jsonify({"error": "Exercise not found."}), 404
        payload = request.get_json(silent=True) or {}
        try:
            feedback = assistant.create_final_review(
                exercise,
                clean(payload.get("studentCode")),
                payload.get("runResult") or {},
            )
        except MissingAIConfiguration as exc:
            return jsonify({"error": str(exc)}), 503
        return jsonify({"feedback": feedback})

    return app


if __name__ == "__main__":
    app = create_app()
    app.run(port=4000, host="0.0.0.0", debug=True)
