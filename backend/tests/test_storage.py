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


def test_update_draft_raises_for_approved_exercise(tmp_path):
    store = ExerciseStore(tmp_path / "db.sqlite")
    exercise_id = store.create_draft(sample_payload())
    store.approve_exercise(exercise_id)

    with pytest.raises(ValueError, match="Only draft exercises can be edited."):
        store.update_draft(exercise_id, sample_payload())
