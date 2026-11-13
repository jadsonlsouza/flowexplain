import ast
import csv
import io
import json
import os
from functools import wraps
from pathlib import Path

from flask import Flask, jsonify, request, send_file

try:
    from .ai import BlockExplanationServiceError, MissingAIConfiguration, OpenAIAssistantService
    from .cors import configure_cors, is_valid_http_origin, parse_allowed_origins
    from .generation import GenerationStageError, generate_complete_exercise
    from .store_factory import create_store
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
    from flow_live.cors import configure_cors, is_valid_http_origin, parse_allowed_origins
    from flow_live.generation import GenerationStageError, generate_complete_exercise
    from flow_live.store_factory import create_store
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

def clean(value):
    return str(value or "").strip()


def positive_query_parameter(value, name, default, maximum=None):
    if value is None or not str(value).strip():
        return default
    try:
        parsed = int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a positive integer.") from exc
    if parsed < 1 or (maximum is not None and parsed > maximum):
        raise ValueError(f"{name} must be between 1 and {maximum or 'infinity'}.")
    return parsed


MAX_BLOCK_EXPLANATION_CODE_LENGTH = 12000
BLOCK_EXPLANATION_STATES = {"pending", "partial", "completed"}


def require_fields(payload, fields):
    return [field for field in fields if not clean(payload.get(field))]


def apply_imported_title(generated, title):
    if not title:
        return generated
    return {**generated, "title": title}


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


def create_app(test_config=None):
    if load_dotenv is not None:
        load_dotenv()

    app = Flask(__name__)
    default_db = Path(__file__).resolve().parent.parent / "data" / "fluxograma_live.sqlite"
    app.config.from_mapping(
        DATABASE_PATH=os.getenv("DATABASE_PATH", str(default_db)),
        DATABASE_URL=os.getenv("DATABASE_URL"),
        ALLOWED_ORIGINS=os.getenv("ALLOWED_ORIGINS", "http://localhost:5173"),
        PUBLIC_BASE_URL=os.getenv("PUBLIC_BASE_URL", "http://localhost:5173"),
        AUTHORING_ADMIN_KEY=os.getenv("AUTHORING_ADMIN_KEY"),
        FLASK_ENV=os.getenv("FLASK_ENV", "development"),
        GENERATOR=None,
        ASSISTANT=None,
    )
    if test_config:
        app.config.update(test_config)

    origins = parse_allowed_origins(app.config.get("ALLOWED_ORIGINS"))
    production = clean(app.config.get("FLASK_ENV")).lower() == "production"
    configured_origins = os.getenv("ALLOWED_ORIGINS") or (
        test_config and "ALLOWED_ORIGINS" in test_config
    )
    if production and not clean(app.config.get("DATABASE_URL")):
        raise RuntimeError("DATABASE_URL is required in production.")
    if production and (not origins or not configured_origins):
        raise RuntimeError("ALLOWED_ORIGINS is required in production.")
    if production and any("*" in origin for origin in origins):
        raise RuntimeError("ALLOWED_ORIGINS cannot contain a wildcard in production.")
    if production and any(not is_valid_http_origin(origin) for origin in origins):
        raise RuntimeError("ALLOWED_ORIGINS must contain valid HTTP(S) origins in production.")
    if production and not clean(app.config.get("AUTHORING_ADMIN_KEY")):
        raise RuntimeError("AUTHORING_ADMIN_KEY is required in production.")

    configure_cors(app, origins)
    store = create_store(app.config.get("DATABASE_URL"), app.config["DATABASE_PATH"])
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
            normalized = generate_complete_exercise(
                generator,
                clean(payload.get("prompt")),
                clean(payload.get("referenceCode")),
                clean(payload.get("subject")),
                payload.get("examples") or [],
            )
            exercise_id = store.create_draft(normalized)
        except MissingAIConfiguration as exc:
            return jsonify({"error": str(exc)}), 503
        except json.JSONDecodeError:
            return jsonify({"error": "AI response was not valid JSON."}), 422
        except GenerationStageError as exc:
            return jsonify({"error": str(exc)}), 422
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
            {"enunciado", "codigo", "nome"},
            {"enunciado", "codigo", "assunto", "nome"},
        ):
            return jsonify({"error": "CSV columns must include enunciado and codigo, with optional assunto and nome."}), 400

        rows = []
        for source_row, row in enumerate(reader, start=1):
            if not any(clean(value) for value in row.values()):
                continue
            prompt = clean(row.get("enunciado"))
            reference_code = clean(row.get("codigo"))
            subject = clean(row.get("assunto"))
            title = clean(row.get("nome"))
            missing = require_fields(
                {"prompt": prompt, "referenceCode": reference_code},
                ["prompt", "referenceCode"],
            )
            if missing:
                rows.append({"row": source_row, "error": ", ".join(missing)})
                continue
            try:
                normalized = apply_imported_title(
                    generate_complete_exercise(
                        generator,
                        prompt,
                        reference_code,
                        subject,
                        [],
                    ),
                    title,
                )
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
            except GenerationStageError as exc:
                rows.append({"row": source_row, "error": str(exc)})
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
        subject = clean(payload.get("assunto"))
        title = clean(payload.get("nome"))
        missing = require_fields({"prompt": prompt, "referenceCode": reference_code}, ["prompt", "referenceCode"])
        if missing:
            return jsonify({"error": ", ".join(missing)}), 400
        existing = store.find_exercise_by_prompt_and_reference_code(prompt, reference_code)
        if existing is not None:
            return jsonify({"exercise": existing, "skipped": True}), 200
        try:
            normalized = apply_imported_title(
                generate_complete_exercise(
                    generator,
                    prompt,
                    reference_code,
                    subject,
                    [],
                ),
                title,
            )
            exercise_id = store.create_draft(normalized)
            exercise = store.approve_exercise(exercise_id)
        except MissingAIConfiguration as exc:
            return jsonify({"error": str(exc)}), 503
        except json.JSONDecodeError:
            return jsonify({"error": "AI response was not valid JSON."}), 422
        except GenerationStageError as exc:
            return jsonify({"error": str(exc)}), 422
        except GeneratedPayloadError as exc:
            return jsonify({"error": str(exc)}), 422
        return jsonify({"exercise": exercise}), 201

    def authoring_json_payload():
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return None
        return payload

    def authoring_admin_required(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            expected_key = clean(app.config.get("AUTHORING_ADMIN_KEY"))
            provided_key = clean(request.headers.get("X-Authoring-Admin-Key"))
            if not provided_key:
                return jsonify({"error": "Authoring administrator key is required."}), 401
            if not expected_key or provided_key != expected_key:
                return jsonify({"error": "Authoring administrator key is invalid."}), 403
            return view(*args, **kwargs)
        return wrapped

    def require_authoring_session_access(session_id):
        access_code = clean(request.headers.get("X-Authoring-Access-Code")).upper()
        if not access_code:
            return None, (jsonify({"error": "Authoring access code is required."}), 401)
        try:
            store.verify_authoring_study_session_access(session_id, access_code)
        except KeyError as exc:
            return None, (jsonify({"error": str(exc).strip("'")}), 404)
        except PermissionError:
            return None, (jsonify({"error": "Authoring access code is invalid for this session."}), 403)
        return access_code, None

    def authoring_value_error_response(exc):
        message = str(exc)
        status = 409 if any(
            condition in message
            for condition in ("already completed", "must be started", "must be completed")
        ) else 400
        return jsonify({"error": message}), status

    def authoring_csv_download(rows, filename):
        output = io.StringIO(newline="")
        fieldnames = [
            "studyId", "studyName", "batchId", "batchName", "accessCode", "sessionId",
            "professorName", "exerciseId", "title", "submissionId", "status", "startedAt",
            "completedAt", "durationSeconds", "graphJson", "mermaid", "metricsJson", "decision",
            "comment", "reviewedAt",
        ]
        writer = csv.DictWriter(output, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
        data = io.BytesIO(output.getvalue().encode("utf-8-sig"))
        return send_file(data, mimetype="text/csv", as_attachment=True, download_name=filename)

    @app.get("/api/authoring-studies/exercises")
    @authoring_admin_required
    def list_authoring_study_exercises():
        return jsonify({"exercises": store.list_authoring_study_exercises()})

    @app.get("/api/authoring-studies")
    @authoring_admin_required
    def list_authoring_studies():
        return jsonify({"studies": store.list_authoring_studies()})

    @app.post("/api/authoring-studies")
    @authoring_admin_required
    def create_authoring_study():
        payload = authoring_json_payload()
        if payload is None:
            return jsonify({"error": "JSON object is required."}), 400
        try:
            created = store.create_authoring_study(payload.get("name"), payload.get("exerciseIds"))
        except KeyError as exc:
            return jsonify({"error": str(exc).strip("'")}), 404
        except PermissionError as exc:
            return jsonify({"error": str(exc)}), 409
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        return jsonify(created), 201

    @app.post("/api/authoring-studies/random")
    @authoring_admin_required
    def create_random_authoring_study():
        payload = authoring_json_payload()
        if payload is None:
            return jsonify({"error": "JSON object is required."}), 400
        try:
            created = store.create_random_authoring_study(
                payload.get("name"), payload.get("professorCount"), payload.get("questionsPerProfessor")
            )
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        return jsonify(created), 201

    @app.delete("/api/authoring-studies/<study_id>")
    @authoring_admin_required
    def delete_authoring_study(study_id):
        try:
            deleted = store.delete_authoring_study(study_id)
        except KeyError as exc:
            return jsonify({"error": str(exc).strip("'")}), 404
        return jsonify({"deletedStudyId": deleted["id"]})

    @app.get("/api/authoring-studies/<study_id>/results")
    @authoring_admin_required
    def list_authoring_study_results(study_id):
        try:
            results = store.list_authoring_study_results(study_id)
        except KeyError as exc:
            return jsonify({"error": str(exc).strip("'")}), 404
        return jsonify({"results": results})

    @app.get("/api/authoring-studies/submissions/<submission_id>")
    @authoring_admin_required
    def get_authoring_submission_for_review(submission_id):
        try:
            submission = store.get_authoring_submission_for_review(submission_id)
        except KeyError as exc:
            return jsonify({"error": str(exc).strip("'")}), 404
        return jsonify({"submission": submission})

    @app.put("/api/authoring-studies/submissions/<submission_id>/review")
    @authoring_admin_required
    def save_authoring_submission_review(submission_id):
        payload = authoring_json_payload()
        if payload is None:
            return jsonify({"error": "JSON object is required."}), 400
        decision = payload.get("decision")
        comment = payload.get("comment")
        if decision not in {"correct", "incorrect"} or not isinstance(comment, str):
            return jsonify({"error": "decision must be correct or incorrect and comment must be a string."}), 400
        try:
            review = store.save_authoring_submission_review(submission_id, decision, comment)
        except KeyError as exc:
            return jsonify({"error": str(exc).strip("'")}), 404
        except ValueError as exc:
            return authoring_value_error_response(exc)
        return jsonify({"review": review})

    @app.get("/api/authoring-studies/export")
    @authoring_admin_required
    def export_all_authoring_studies():
        return authoring_csv_download(store.export_authoring_study(), "estudos-de-autoria.csv")

    @app.get("/api/authoring-studies/<study_id>/export")
    @authoring_admin_required
    def export_authoring_study(study_id):
        try:
            rows = store.export_authoring_study(study_id)
            if not store.list_authoring_study_results(study_id):
                return jsonify({"error": "Authoring study not found."}), 404
        except KeyError as exc:
            return jsonify({"error": str(exc).strip("'")}), 404
        return authoring_csv_download(rows, f"estudo-de-autoria-{study_id}.csv")

    @app.post("/api/authoring-studies/access")
    def open_authoring_study_access():
        payload = authoring_json_payload()
        if payload is None:
            return jsonify({"error": "JSON object is required."}), 400
        try:
            session = store.open_authoring_study_session(payload.get("accessCode"), payload.get("professorName"))
            progress = store.get_authoring_study_session_progress(session["id"])
        except KeyError as exc:
            return jsonify({"error": str(exc).strip("'")}), 404
        except PermissionError as exc:
            return jsonify({"error": str(exc)}), 409
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        return jsonify({"session": session, "progress": progress})

    @app.get("/api/authoring-studies/sessions/<session_id>")
    def get_authoring_study_session(session_id):
        _, error = require_authoring_session_access(session_id)
        if error is not None:
            return error
        try:
            progress = store.get_authoring_study_session_progress(session_id)
        except KeyError as exc:
            return jsonify({"error": str(exc).strip("'")}), 404
        return jsonify({"progress": progress})

    @app.post("/api/authoring-studies/sessions/<session_id>/questions/<study_exercise_id>/start")
    def start_authoring_study_submission(session_id, study_exercise_id):
        _, error = require_authoring_session_access(session_id)
        if error is not None:
            return error
        try:
            submission = store.start_authoring_submission(session_id, study_exercise_id)
        except KeyError as exc:
            return jsonify({"error": str(exc).strip("'")}), 404
        except ValueError as exc:
            return authoring_value_error_response(exc)
        return jsonify({"submission": submission})

    @app.put("/api/authoring-studies/sessions/<session_id>/questions/<study_exercise_id>/draft")
    def save_authoring_study_submission_draft(session_id, study_exercise_id):
        _, error = require_authoring_session_access(session_id)
        if error is not None:
            return error
        payload = authoring_json_payload()
        if payload is None or not isinstance(payload.get("graph"), dict):
            return jsonify({"error": "graph must be an object."}), 400
        try:
            submission = store.save_authoring_submission_draft(session_id, study_exercise_id, payload["graph"])
        except KeyError as exc:
            return jsonify({"error": str(exc).strip("'")}), 404
        except ValueError as exc:
            return authoring_value_error_response(exc)
        return jsonify({"submission": submission})

    @app.post("/api/authoring-studies/sessions/<session_id>/questions/<study_exercise_id>/complete")
    def complete_authoring_study_submission(session_id, study_exercise_id):
        _, error = require_authoring_session_access(session_id)
        if error is not None:
            return error
        payload = authoring_json_payload()
        if payload is None or not isinstance(payload.get("graph"), dict):
            return jsonify({"error": "graph must be an object."}), 400
        try:
            submission = store.complete_authoring_submission(session_id, study_exercise_id, payload["graph"])
        except KeyError as exc:
            return jsonify({"error": str(exc).strip("'")}), 404
        except ValueError as exc:
            return authoring_value_error_response(exc)
        return jsonify({"submission": submission})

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

    @app.post("/api/evaluator/batches/random")
    def create_random_evaluator_batches():
        payload = request.get_json(silent=True) or {}
        try:
            batches = store.create_random_evaluator_batches(
                payload.get("name"), payload.get("reviewerCount"), payload.get("questionsPerReviewer")
            )
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        return jsonify({"batches": batches}), 201

    @app.delete("/api/evaluator/batches/<batch_id>")
    def delete_evaluator_batch(batch_id):
        try:
            store.delete_evaluator_batch(batch_id)
        except KeyError as exc:
            return jsonify({"error": str(exc).strip("'")}), 404
        return jsonify({"deletedBatchId": batch_id})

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
        except KeyError as exc:
            return jsonify({"error": str(exc).strip("'")}), 404
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        return jsonify({"review": review})

    @app.put(
        "/api/evaluator/sessions/<session_id>/reviews/<exercise_id>/blocks/<block_id>"
    )
    def save_evaluator_block_review(session_id, exercise_id, block_id):
        payload = request.get_json(silent=True) or {}
        decision = payload.get("decision")
        if decision is None and isinstance(payload.get("isCorrect"), bool):
            decision = "correct" if payload["isCorrect"] else "incorrect"
        if decision not in {"correct", "incorrect"} or not isinstance(
            payload.get("observation"), str
        ):
            return jsonify({"error": "decision must be correct or incorrect and observation must be a string."}), 400
        try:
            review = store.save_evaluator_block_review(
                session_id,
                exercise_id,
                block_id,
                decision,
                payload["observation"],
            )
        except KeyError as exc:
            return jsonify({"error": str(exc).strip("'")}), 404
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        return jsonify({"review": review})

    @app.post("/api/evaluator/sessions/<session_id>/reviews/<exercise_id>/complete")
    def complete_evaluator_review(session_id, exercise_id):
        try:
            completion = store.complete_evaluator_question(session_id, exercise_id)
        except KeyError as exc:
            return jsonify({"error": str(exc).strip("'")}), 404
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 422
        return jsonify({"completion": completion})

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

    @app.get("/api/catalog/exercises")
    def list_catalog_exercises():
        language = clean(request.args.get("language")) or None
        if language not in (None, "pt", "en"):
            return jsonify({"error": "Unsupported language."}), 400
        try:
            page = positive_query_parameter(request.args.get("page"), "page", default=1)
            per_page = positive_query_parameter(
                request.args.get("perPage"), "perPage", default=20, maximum=100
            )
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        return jsonify(
            store.list_catalog_exercises(
                page,
                per_page,
                clean(request.args.get("subjectId")) or None,
                language,
            )
        )

    @app.delete("/api/exercises")
    def delete_exercises():
        payload = request.get_json(silent=True) or {}
        try:
            result = store.delete_exercises(payload.get("exerciseIds"))
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        return jsonify(result)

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
            blocks = normalize_regenerated_blocks(exercise, generated)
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
            blocks = normalize_regenerated_blocks(exercise, generated)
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
