import sqlite3

import pytest

from flow_live import storage
from flow_live.storage import ExerciseStore


def sample_payload():
    return {
        "title": "Somar pares",
        "subject": "Laços",
        "prompt": "Leia números e some os pares.",
        "referenceCode": "total = 0\nprint(total)",
        "mermaid": 'flowchart TD\nA(["Início"])\nB[/"Ler número"/]\nC["Somar pares"]\nD(["Fim"])\nA --> B\nB --> C\nC --> D',
        "blocks": [
            {
                "id": "read_number",
                "mermaidNodeId": "B",
                "label": "Ler número",
                "kind": "input",
                "rubric": {"acceptedEvidence": [{"type": "call", "name": "input"}]},
                "hint": "Comece lendo o valor informado.",
            },
            {
                "id": "sum_even",
                "mermaidNodeId": "C",
                "label": "Somar pares",
                "kind": "process",
                "rubric": {"acceptedEvidence": [{"type": "operator", "name": "+="}]},
                "hint": "Use um acumulador para guardar a soma.",
            },
        ],
        "examples": [
            {"label": "Caso simples", "stdin": "3\n2\n4\n5\n", "expected_stdout": "6\n"}
        ],
    }


def precise_blocks():
    return [
        {
            "id": "read_number",
            "mermaidNodeId": "B",
            "label": "Ler número",
            "kind": "input",
            "rubric": {"allOf": [{"type": "call", "name": "input"}], "anyOf": []},
            "hint": "Leia o valor informado.",
        },
        {
            "id": "sum_even",
            "mermaidNodeId": "C",
            "label": "Somar pares",
            "kind": "process",
            "rubric": {
                "allOf": [{"type": "operator", "name": "+="}],
                "anyOf": [],
            },
            "hint": "Acumule somente os valores pares.",
        },
    ]


def test_create_get_approve_and_list_exercise(tmp_path):
    store = ExerciseStore(tmp_path / "db.sqlite")

    exercise_id = store.create_draft(sample_payload())
    draft = store.get_exercise(exercise_id)

    assert draft["status"] == "draft"
    assert draft["subject"]["name"] == "Laços"
    assert draft["title"] == "Somar pares"
    assert draft["blocks"][0]["id"] == "read_number"
    assert draft["examples"][0]["stdin"] == "3\n2\n4\n5\n"

    approved = store.approve_exercise(exercise_id)

    assert approved["status"] == "approved"
    assert approved["approved_at"]
    assert store.list_subjects() == [{"id": draft["subject"]["id"], "name": "Laços", "exercise_count": 1}]
    listed = store.list_approved_exercises(draft["subject"]["id"])
    assert listed[0]["id"] == exercise_id
    assert listed[0]["title"] == "Somar pares"


def test_catalog_filters_questions_by_language_without_changing_existing_data(tmp_path):
    store = ExerciseStore(tmp_path / "db.sqlite")
    old_id = store.create_draft(sample_payload())
    english = {**sample_payload(), "title": "Sum numbers", "subject": "Loops", "language": "en"}
    english_id = store.create_draft(english)
    portuguese = store.list_catalog_exercises(1, 20, language="pt")
    english_catalog = store.list_catalog_exercises(1, 20, language="en")
    assert [row["id"] for row in portuguese["exercises"]] == [old_id]
    assert [row["id"] for row in english_catalog["exercises"]] == [english_id]
    assert [row["name"] for row in english_catalog["subjects"]] == ["Loops"]
    assert store.get_exercise(old_id)["language"] == "pt"
    assert store.get_exercise(english_id)["language"] == "en"


def test_update_draft_replaces_blocks_and_examples(tmp_path):
    store = ExerciseStore(tmp_path / "db.sqlite")
    exercise_id = store.create_draft(sample_payload())
    updated = sample_payload()
    updated["title"] = "Somar números pares"
    updated["blocks"] = updated["blocks"][:1]
    updated["examples"] = []

    saved = store.update_draft(exercise_id, updated)

    assert saved["title"] == "Somar números pares"
    assert len(saved["blocks"]) == 1
    assert saved["examples"] == []


def test_replace_blocks_preserves_approved_exercise_content(tmp_path):
    store = ExerciseStore(tmp_path / "db.sqlite")
    exercise_id = store.create_draft(sample_payload())
    exercise = store.approve_exercise(exercise_id)

    updated = store.replace_blocks(exercise_id, precise_blocks())

    assert updated["blocks"] == precise_blocks()
    for field in (
        "status",
        "title",
        "prompt",
        "referenceCode",
        "mermaid",
        "created_at",
        "updated_at",
        "approved_at",
        "subject",
        "examples",
    ):
        assert updated[field] == exercise[field]
    assert updated["generationPayload"] == {
        **exercise["generationPayload"],
        "blocks": precise_blocks(),
    }


def test_replace_blocks_rolls_back_all_changes_when_an_insert_fails(tmp_path):
    store = ExerciseStore(tmp_path / "db.sqlite")
    exercise_id = store.create_draft(sample_payload())
    original = store.get_exercise(exercise_id)
    duplicate_blocks = [precise_blocks()[0], precise_blocks()[0]]

    with pytest.raises(sqlite3.IntegrityError):
        store.replace_blocks(exercise_id, duplicate_blocks)

    assert store.get_exercise(exercise_id) == original


def test_replace_blocks_raises_for_missing_exercise(tmp_path):
    store = ExerciseStore(tmp_path / "db.sqlite")

    with pytest.raises(KeyError, match="Exercise not found."):
        store.replace_blocks("missing", precise_blocks())


def test_replace_explanations_updates_only_explanation_data(tmp_path):
    store = ExerciseStore(tmp_path / "db.sqlite")
    payload = canonical_payload()
    exercise_id = store.create_draft(payload)
    original = store.get_exercise(exercise_id)
    regenerated = {
        "explanations": [
            {
                "id": block["id"],
                "summary": f"Novo propósito: {block['label']}.",
                "pythonSnippet": block["explanation"]["pythonSnippet"],
                "sourceLines": block["explanation"]["sourceLines"],
                "steps": ["Explica o trecho de forma progressiva."],
            }
            for block in original["blocks"]
        ]
    }

    updated = store.replace_explanations(exercise_id, regenerated)

    assert [block["explanation"]["summary"] for block in updated["blocks"]] == [
        f"Novo propósito: {block['label']}." for block in original["blocks"]
    ]
    assert [block["rubric"] for block in updated["blocks"]] == [
        block["rubric"] for block in original["blocks"]
    ]
    assert updated["mermaid"] == original["mermaid"]
    assert updated["referenceCode"] == original["referenceCode"]


def test_rubric_candidate_is_scoped_to_its_exercise_and_consumed_once(tmp_path):
    store = ExerciseStore(tmp_path / "db.sqlite")
    exercise_id = store.create_draft(sample_payload())
    other_exercise_id = store.create_draft(sample_payload())

    candidate = store.create_rubric_candidate(exercise_id, precise_blocks(), attempt=1)

    assert candidate["exerciseId"] == exercise_id
    assert candidate["blocks"] == precise_blocks()
    assert store.get_rubric_candidate(other_exercise_id, candidate["token"]) is None
    assert store.consume_rubric_candidate(exercise_id, candidate["token"])["token"] == candidate["token"]
    assert store.get_rubric_candidate(exercise_id, candidate["token"]) is None


def test_get_exercise_normalizes_saved_input_and_output_node_shapes(tmp_path):
    store = ExerciseStore(tmp_path / "db.sqlite")
    payload = sample_payload()
    payload["mermaid"] = (
        'flowchart TD\n'
        'A(["Início"])\n'
        'B["Ler número"]\n'
        'C["Somar pares"]\n'
        'D["Mostrar resultado"]\n'
        'A --> B\n'
        'B --> C\n'
        'C --> D'
    )
    payload["blocks"].append(
        {
            "id": "show_result",
            "mermaidNodeId": "D",
            "label": "Mostrar resultado",
            "kind": "output",
            "rubric": {"acceptedEvidence": [{"type": "call", "name": "print"}]},
            "hint": "Mostre o total calculado.",
        }
    )
    exercise_id = store.create_draft(payload)

    saved = store.get_exercise(exercise_id)

    assert 'B[/"Ler número"/]' in saved["mermaid"]
    assert 'D[/"Mostrar resultado"/]' in saved["mermaid"]


def test_get_exercise_infers_missing_counter_block_from_mermaid_node(tmp_path):
    store = ExerciseStore(tmp_path / "db.sqlite")
    payload = sample_payload()
    payload["mermaid"] = (
        'flowchart TD\n'
        'A(["Início"])\n'
        'B["Criar lista"]\n'
        'C[/\"Ler valor\"/]\n'
        'D["Incrementar contador"]\n'
        'A --> B\n'
        'B --> C\n'
        'C --> D\n'
        'D --> C'
    )
    payload["blocks"] = [
        {
            "id": "create_list",
            "mermaidNodeId": "B",
            "label": "Criar lista",
            "kind": "process",
            "rubric": {"acceptedEvidence": [{"type": "assignment"}]},
            "hint": "Crie uma lista para guardar os valores.",
        },
        {
            "id": "read_value",
            "mermaidNodeId": "C",
            "label": "Ler valor",
            "kind": "input",
            "rubric": {"acceptedEvidence": [{"type": "call", "name": "input"}]},
            "hint": "Leia o valor do usuário.",
        },
    ]
    exercise_id = store.create_draft(payload)

    saved = store.get_exercise(exercise_id)
    counter_block = next(block for block in saved["blocks"] if block["mermaidNodeId"] == "D")

    assert counter_block["label"] == "Incrementar contador"
    assert counter_block["kind"] == "process"
    assert counter_block["rubric"] == {
        "acceptedEvidence": [
            {"type": "ast_node", "node": "For"},
            {"type": "ast_node", "node": "While"},
            {"type": "operator", "name": "+="},
        ]
    }


def test_approve_exercise_is_idempotent_for_approved_exercise(tmp_path, monkeypatch):
    timestamps = iter(
        [
            "2026-07-03T12:00:00+00:00",
            "2026-07-03T12:01:00+00:00",
            "2026-07-03T12:02:00+00:00",
        ]
    )
    monkeypatch.setattr(storage, "utc_now", lambda: next(timestamps))
    store = ExerciseStore(tmp_path / "db.sqlite")
    exercise_id = store.create_draft(sample_payload())
    first_approval = store.approve_exercise(exercise_id)

    second_approval = store.approve_exercise(exercise_id)

    assert second_approval["approved_at"] == first_approval["approved_at"]
    assert second_approval["updated_at"] == first_approval["updated_at"]


def test_update_draft_raises_for_missing_exercise(tmp_path):
    store = ExerciseStore(tmp_path / "db.sqlite")

    with pytest.raises(KeyError, match="Exercise not found."):
        store.update_draft("missing", sample_payload())


def test_approve_exercise_raises_for_missing_exercise(tmp_path):
    store = ExerciseStore(tmp_path / "db.sqlite")

    with pytest.raises(KeyError, match="Exercise not found."):
        store.approve_exercise("missing")


def test_update_approved_exercise_keeps_publication_for_title_only_changes(tmp_path):
    store = ExerciseStore(tmp_path / "db.sqlite")
    exercise_id = store.create_draft(sample_payload())
    approved = store.approve_exercise(exercise_id)
    renamed = sample_payload()
    renamed["title"] = "Somar todos os pares"

    saved = store.update_draft(exercise_id, renamed)

    assert saved["status"] == "approved"
    assert saved["approved_at"] == approved["approved_at"]
    assert saved["title"] == "Somar todos os pares"


def test_update_approved_exercise_reopens_for_content_changes(tmp_path):
    store = ExerciseStore(tmp_path / "db.sqlite")
    exercise_id = store.create_draft(sample_payload())
    store.approve_exercise(exercise_id)
    edited = sample_payload()
    edited["prompt"] = "Leia números e some apenas os pares positivos."

    saved = store.update_draft(exercise_id, edited)

    assert saved["status"] == "draft"
    assert saved["approved_at"] is None


def canonical_payload(title="Somar pares"):
    payload = sample_payload()
    payload["title"] = title
    payload["blocks"][0]["explanation"] = {
        "summary": "Lê o número que será usado no cálculo.",
        "pythonSnippet": "total = 0",
        "sourceLines": [1],
        "steps": ["Inicializa o acumulador.", "Prepara a soma dos valores pares."],
    }
    payload["blocks"][1]["explanation"] = {
        "summary": "Mostra o total calculado.",
        "pythonSnippet": "print(total)",
        "sourceLines": [2],
        "steps": ["Exibe o valor acumulado.", "Finaliza a resposta do programa."],
    }
    payload["terminalExplanation"] = {
        "summary": "O programa termina depois de mostrar o total.",
        "finalAnswer": "print(total)",
        "sourceLines": [2],
        "steps": ["Exibe o resultado final.", "Encerra a execução."],
    }
    return payload


def create_approved_exercise(store, title="Somar pares", canonical=True):
    payload = canonical_payload(title) if canonical else sample_payload()
    exercise_id = store.create_draft(payload)
    store.approve_exercise(exercise_id)
    return exercise_id


def test_create_draft_round_trips_canonical_and_terminal_explanations(tmp_path):
    store = ExerciseStore(tmp_path / "db.sqlite")

    exercise_id = store.create_draft(canonical_payload())

    exercise = store.get_exercise(exercise_id)

    assert exercise["blocks"][0]["explanation"] == {
        "summary": "Lê o número que será usado no cálculo.",
        "pythonSnippet": "total = 0",
        "sourceLines": [1],
        "steps": ["Inicializa o acumulador.", "Prepara a soma dos valores pares."],
    }
    assert exercise["terminalExplanation"]["finalAnswer"] == "print(total)"


def test_evaluator_batch_snapshots_two_exercises_in_requested_order(tmp_path):
    store = ExerciseStore(tmp_path / "db.sqlite")
    first_exercise_id = create_approved_exercise(store, "Primeira questão")
    second_exercise_id = create_approved_exercise(store, "Segunda questão")

    selectable = store.list_evaluator_exercises()
    batch = store.create_evaluator_batch("Lote de teste", [second_exercise_id, first_exercise_id])
    session = store.open_evaluator_session(batch["accessCode"], "Ana")
    progress = store.get_evaluator_session_progress(session["id"])
    batches = store.list_evaluator_batches()

    assert {exercise["id"] for exercise in selectable} == {first_exercise_id, second_exercise_id}
    assert all(exercise["canonicalExplanationAvailable"] for exercise in selectable)
    assert batch["name"] == "Lote de teste"
    assert batch["exerciseCount"] == 2
    assert [question["id"] for question in progress["questions"]] == [second_exercise_id, first_exercise_id]
    assert progress["questions"][0]["title"] == "Segunda questão"
    assert batches == [
        {
            "id": batch["id"],
            "name": "Lote de teste",
            "accessCode": batch["accessCode"],
            "status": "open",
            "exerciseCount": 2,
            "createdAt": batch["createdAt"],
            "reviewerProgress": [{
                "reviewerName": "Ana", "completedCount": 0, "totalCount": 2,
                "percent": 0.0,
            }],
        }
    ]


def test_evaluator_batch_progress_counts_only_completed_questions_per_reviewer(tmp_path):
    store = ExerciseStore(tmp_path / "db.sqlite")
    first_id = create_approved_exercise(store, "Primeira")
    second_id = create_approved_exercise(store, "Segunda")
    batch = store.create_evaluator_batch("Lote", [first_id, second_id])
    assert store.list_evaluator_batches()[0]["reviewerProgress"] == []

    ana = store.open_evaluator_session(batch["accessCode"], "Ana")
    store.open_evaluator_session(batch["accessCode"], "Bruno")
    store.save_evaluator_general_review(ana["id"], first_id, "Avaliação em andamento")
    assert store.list_evaluator_batches()[0]["reviewerProgress"][0]["completedCount"] == 0

    for block in store.get_evaluator_session_progress(ana["id"])["questions"][0]["reviewBlocks"]:
        store.save_evaluator_block_review(ana["id"], first_id, block["id"], "correct", "")
    store.complete_evaluator_question(ana["id"], first_id)

    assert store.list_evaluator_batches()[0]["reviewerProgress"] == [
        {"reviewerName": "Ana", "completedCount": 1, "totalCount": 2, "percent": 50.0},
        {"reviewerName": "Bruno", "completedCount": 0, "totalCount": 2, "percent": 0.0},
    ]


def test_open_evaluator_session_resumes_for_same_normalized_reviewer_name(tmp_path):
    store = ExerciseStore(tmp_path / "db.sqlite")
    exercise_id = create_approved_exercise(store)
    batch = store.create_evaluator_batch("Lote", [exercise_id])

    opened = store.open_evaluator_session(batch["accessCode"], "  Ana Silva  ")
    resumed = store.open_evaluator_session(batch["accessCode"], "Ana   Silva")

    assert resumed == opened
    assert opened["reviewerName"] == "Ana Silva"


def test_block_reviews_are_idempotent_and_gate_question_completion(tmp_path, monkeypatch):
    timestamps = iter(
        [
            "2026-09-07T12:00:00+00:00",
            "2026-09-07T12:01:00+00:00",
            "2026-09-07T12:02:00+00:00",
            "2026-09-07T12:03:00+00:00",
            "2026-09-07T12:04:00+00:00",
            "2026-09-07T12:05:00+00:00",
            "2026-09-07T12:06:00+00:00",
            "2026-09-07T12:07:00+00:00",
            "2026-09-07T12:08:00+00:00",
            "2026-09-07T12:09:00+00:00",
            "2026-09-07T12:10:00+00:00",
            "2026-09-07T12:11:00+00:00",
        ]
    )
    monkeypatch.setattr(storage, "utc_now", lambda: next(timestamps))
    store = ExerciseStore(tmp_path / "db.sqlite")
    exercise_id = create_approved_exercise(store)
    batch = store.create_evaluator_batch("Lote", [exercise_id])
    session = store.open_evaluator_session(batch["accessCode"], "Ana")

    store.save_evaluator_general_review(session["id"], exercise_id, "O fluxo está bem organizado.")
    first_save = store.save_evaluator_block_review(session["id"], exercise_id, "read_number", "correct", "Fiel")
    second_save = store.save_evaluator_block_review(session["id"], exercise_id, "read_number", "correct", "Fiel")

    with pytest.raises(ValueError, match="every snapshot block"):
        store.complete_evaluator_question(session["id"], exercise_id)

    store.save_evaluator_block_review(session["id"], exercise_id, "sum_even", "incorrect", "Ajustar o texto")
    store.save_evaluator_block_review(session["id"], exercise_id, "__terminal__", "correct", "Fim coerente")
    completion = store.complete_evaluator_question(session["id"], exercise_id)
    progress = store.get_evaluator_session_progress(session["id"])

    assert second_save["updatedAt"] == "2026-09-07T12:06:00+00:00"
    assert progress["questions"][0]["generalReview"]["opinion"] == "O fluxo está bem organizado."
    assert progress["questions"][0]["blockReviews"] == [
        {
            "blockId": "read_number",
            "decision": "correct",
            "isCorrect": True,
            "observation": "Fiel",
            "updatedAt": second_save["updatedAt"],
        },
        {
            "blockId": "sum_even",
            "decision": "incorrect",
            "isCorrect": False,
            "observation": "Ajustar o texto",
            "updatedAt": "2026-09-07T12:08:00+00:00",
        },
        {
            "blockId": "__terminal__",
            "decision": "correct",
            "isCorrect": True,
            "observation": "Fim coerente",
            "updatedAt": "2026-09-07T12:09:00+00:00",
        },
    ]
    assert completion["nextQuestionId"] is None
    assert progress["firstUncompletedQuestionId"] is None
    assert progress["session"]["status"] == "completed"


def test_terminal_explanation_is_included_in_evaluator_steps_and_completion_gate(tmp_path):
    store = ExerciseStore(tmp_path / "db.sqlite")
    exercise_id = create_approved_exercise(store)
    batch = store.create_evaluator_batch("Lote", [exercise_id])
    session = store.open_evaluator_session(batch["accessCode"], "Ana")

    progress = store.get_evaluator_session_progress(session["id"])

    assert progress["questions"][0]["reviewBlocks"][-1]["id"] == "__terminal__"
    assert progress["questions"][0]["reviewBlocks"][-1]["explanation"]["pythonSnippet"]

    store.save_evaluator_general_review(session["id"], exercise_id, "Fluxo completo.")
    store.save_evaluator_block_review(session["id"], exercise_id, "read_number", "correct", "")
    store.save_evaluator_block_review(session["id"], exercise_id, "sum_even", "correct", "")
    with pytest.raises(ValueError, match="every snapshot block"):
        store.complete_evaluator_question(session["id"], exercise_id)

    store.save_evaluator_block_review(session["id"], exercise_id, "__terminal__", "correct", "")
    completion = store.complete_evaluator_question(session["id"], exercise_id)

    assert completion["nextQuestionId"] is None


def test_export_evaluator_batch_includes_two_reviewers_and_unanswered_blocks(tmp_path):
    store = ExerciseStore(tmp_path / "db.sqlite")
    exercise_id = create_approved_exercise(store)
    batch = store.create_evaluator_batch("Lote", [exercise_id])
    ana = store.open_evaluator_session(batch["accessCode"], "Ana")
    bruno = store.open_evaluator_session(batch["accessCode"], "Bruno")
    store.save_evaluator_general_review(ana["id"], exercise_id, "Explicações claras")
    store.save_evaluator_block_review(ana["id"], exercise_id, "read_number", "incorrect", "OK")

    rows = store.export_evaluator_batch(batch["id"])

    assert len(rows) == 6
    assert {row["reviewerName"] for row in rows} == {"Ana", "Bruno"}
    assert {row["blockId"] for row in rows} == {"read_number", "sum_even", "__terminal__"}
    answered = next(row for row in rows if row["reviewerName"] == "Ana" and row["blockId"] == "read_number")
    assert answered["batchId"] == batch["id"]
    assert answered["batchName"] == "Lote"
    assert answered["batchAccessCode"] == batch["accessCode"]
    assert answered["batchStatus"] == "open"
    assert answered["questionId"] == exercise_id
    assert answered["questionTitle"] == "Somar pares"
    assert answered["questionSubject"] == "Laços"
    assert answered["blockLabel"] == "Ler número"
    assert answered["blockKind"] == "input"
    assert answered["explanationSummary"] == "Lê o número que será usado no cálculo."
    assert answered["explanationPythonSnippet"] == "total = 0"
    assert answered["explanationSourceLines"] == "[1]"
    assert answered["explanationSteps"] == '["Inicializa o acumulador.", "Prepara a soma dos valores pares."]'
    assert answered["decision"] == "incorrect"
    assert answered["observation"] == "OK"
    assert answered["generalOpinion"] == "Explicações claras"
    assert answered["generalReviewUpdatedAt"]
    assert answered["blockReviewUpdatedAt"]
    unanswered = next(
        row for row in rows if row["reviewerName"] == "Bruno" and row["blockId"] == "sum_even"
    )
    assert unanswered["decision"] is None
    assert unanswered["observation"] is None
    assert unanswered["questionSubject"] == "Laços"


def test_export_evaluator_batch_recovers_subject_for_older_snapshot(tmp_path):
    store = ExerciseStore(tmp_path / "db.sqlite")
    exercise_id = create_approved_exercise(store)
    batch = store.create_evaluator_batch("Lote antigo", [exercise_id])
    session = store.open_evaluator_session(batch["accessCode"], "Ana")
    store.save_evaluator_general_review(session["id"], exercise_id, "Avaliação já salva")

    with store.connect() as conn:
        row = conn.execute(
            "select snapshot_json from evaluator_batch_exercises where batch_id = ? and exercise_id = ?",
            (batch["id"], exercise_id),
        ).fetchone()
        snapshot = storage.decode_json(row["snapshot_json"])
        snapshot.pop("subject")
        conn.execute(
            "update evaluator_batch_exercises set snapshot_json = ? where batch_id = ? and exercise_id = ?",
            (storage.json.dumps(snapshot, ensure_ascii=False), batch["id"], exercise_id),
        )

    rows = store.export_evaluator_batch(batch["id"])
    assert {row["questionSubject"] for row in rows} == {"Laços"}
    assert {row["generalOpinion"] for row in rows} == {"Avaliação já salva"}


def test_delete_evaluator_batch_removes_its_reviews_but_keeps_catalog_exercise(tmp_path):
    store = ExerciseStore(tmp_path / "db.sqlite")
    exercise_id = create_approved_exercise(store)
    batch = store.create_evaluator_batch("Lote", [exercise_id])
    session = store.open_evaluator_session(batch["accessCode"], "Ana")
    store.save_evaluator_general_review(session["id"], exercise_id, "Fluxo claro.")
    store.save_evaluator_block_review(session["id"], exercise_id, "read_number", "correct", "")

    deleted = store.delete_evaluator_batch(batch["id"])

    assert deleted["id"] == batch["id"]
    assert store.list_evaluator_batches() == []
    assert store.get_exercise(exercise_id)["id"] == exercise_id
    with store.connect() as conn:
        assert conn.execute("select count(*) from evaluator_sessions").fetchone()[0] == 0
        assert conn.execute("select count(*) from evaluator_reviews").fetchone()[0] == 0
        assert conn.execute("select count(*) from evaluator_block_reviews").fetchone()[0] == 0


def test_delete_evaluator_batch_rejects_a_missing_batch(tmp_path):
    store = ExerciseStore(tmp_path / "db.sqlite")

    with pytest.raises(KeyError, match="Evaluator batch not found"):
        store.delete_evaluator_batch("missing")
