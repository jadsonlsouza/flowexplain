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
