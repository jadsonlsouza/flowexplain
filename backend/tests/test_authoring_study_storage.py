import json

import pytest

from flow_live import storage
from flow_live.storage import ExerciseStore
from test_storage import canonical_payload, create_approved_exercise


@pytest.fixture()
def store(tmp_path):
    return ExerciseStore(tmp_path / "authoring.sqlite")


def _approved_exercises(store, count=3):
    exercise_ids = []
    for index in range(count):
        payload = canonical_payload()
        payload["title"] = f"Questão {index + 1}"
        payload["prompt"] = f"Enunciado {index + 1}"
        payload["referenceCode"] = f"valor = {index + 1}\nprint(valor)"
        exercise_id = store.create_draft(payload)
        store.approve_exercise(exercise_id)
        exercise_ids.append(exercise_id)
    return exercise_ids


def _graph(label="Somar valores"):
    return {
        "nodes": [{"id": "n1", "kind": "process", "label": label, "x": 10, "y": 20}],
        "edges": [],
    }


def test_manual_study_snapshots_approved_exercises_in_requested_order(store):
    first_id, second_id = _approved_exercises(store, 2)

    created = store.create_authoring_study("  Estudo de autoria  ", [second_id, first_id])
    opened = store.open_authoring_study_session(created["batches"][0]["accessCode"], "  Ana   Silva ")
    progress = store.get_authoring_study_session_progress(opened["id"])

    assert created["study"]["name"] == "Estudo de autoria"
    assert [question["exerciseId"] for question in progress["questions"]] == [second_id, first_id]
    assert progress["questions"][0]["title"] == "Questão 2"
    assert progress["questions"][0]["referenceCode"] == "valor = 2\nprint(valor)"
    assert "referenceMermaid" not in progress["questions"][0]


def test_authoring_studies_only_offer_exercises_with_complete_explanations(store):
    eligible_id = create_approved_exercise(store, "Completa")
    incomplete_id = create_approved_exercise(store, "Sem explicações", canonical=False)

    selectable = store.list_authoring_study_exercises()

    assert [exercise["id"] for exercise in selectable] == [eligible_id]
    with pytest.raises(KeyError, match="Eligible approved exercise not found"):
        store.create_authoring_study("Estudo", [incomplete_id])


def test_authoring_study_session_schema_allows_only_one_professor_per_batch(store):
    with store.connect() as conn:
        indexes = conn.execute("pragma index_list('authoring_study_sessions')").fetchall()

    assert any(index["name"] == "idx_authoring_sessions_one_professor" and index["unique"] for index in indexes)


def test_authoring_session_unique_constraint_is_retryable():
    error = storage.sqlite3.IntegrityError(
        "UNIQUE constraint failed: authoring_study_sessions.batch_id"
    )

    assert storage.is_authoring_session_unique_constraint(error) is True
    assert storage.is_authoring_session_unique_constraint(ValueError("other error")) is False


def test_random_study_is_exclusive_and_rolls_back_when_not_enough_questions(store):
    _approved_exercises(store, 3)

    with pytest.raises(ValueError, match="São necessárias 4 questões elegíveis"):
        store.create_random_authoring_study("Distribuição", 2, 2)
    assert store.list_authoring_studies() == []

    created = store.create_random_authoring_study("Distribuição", 3, 1)
    assigned = []
    for batch in created["batches"]:
        session = store.open_authoring_study_session(batch["accessCode"], batch["name"])
        progress = store.get_authoring_study_session_progress(session["id"])
        assigned.extend(question["exerciseId"] for question in progress["questions"])

    assert len(assigned) == len(set(assigned)) == 3


def test_session_start_draft_complete_review_export_and_deletion(store, monkeypatch):
    exercise_id = _approved_exercises(store, 1)[0]
    timestamps = iter([
        "2026-09-18T12:00:00+00:00",
        "2026-09-18T12:00:05+00:00",
        "2026-09-18T12:00:10+00:00",
        "2026-09-18T12:00:15+00:00",
        "2026-09-18T12:00:27+00:00",
        "2026-09-18T12:00:30+00:00",
    ])
    monkeypatch.setattr(storage, "utc_now", lambda: next(timestamps))
    created = store.create_authoring_study("Estudo", [exercise_id])
    access_code = created["batches"][0]["accessCode"]
    opened = store.open_authoring_study_session(access_code, "  Maria  ")
    resumed = store.open_authoring_study_session(access_code, "maria")
    study_exercise_id = store.get_authoring_study_session_progress(opened["id"])["questions"][0]["id"]

    assert resumed["id"] == opened["id"]
    assert resumed["studyId"] == opened["studyId"] == created["study"]["id"]
    started = store.start_authoring_submission(opened["id"], study_exercise_id)
    started_again = store.start_authoring_submission(opened["id"], study_exercise_id)
    draft = store.save_authoring_submission_draft(opened["id"], study_exercise_id, _graph())
    complete = store.complete_authoring_submission(opened["id"], study_exercise_id, _graph())

    assert started["startedAt"] == "2026-09-18T12:00:10+00:00"
    assert started_again["startedAt"] == started["startedAt"]
    assert draft["startedAt"] == started["startedAt"]
    assert complete["durationSeconds"] == 17
    assert complete["mermaid"].startswith("flowchart TD")
    assert "metrics" not in complete

    results = store.list_authoring_study_results(created["study"]["id"])
    submission = results[0]["sessions"][0]["submissions"][0]
    review = store.save_authoring_submission_review(submission["id"], "correct", "Fluxo compreensível.")
    exported = store.export_authoring_study(created["study"]["id"])

    assert review["decision"] == "correct"
    assert exported[0]["exerciseId"] == exercise_id
    assert json.loads(exported[0]["graphJson"])["nodes"][0]["id"] == "n1"
    store.delete_authoring_study(created["study"]["id"])
    assert store.list_authoring_studies() == []
    assert store.export_authoring_study() == []


def test_authoring_completion_requires_a_started_submission_and_at_least_one_node(store):
    exercise_id = _approved_exercises(store, 1)[0]
    created = store.create_authoring_study("Estudo", [exercise_id])
    opened = store.open_authoring_study_session(created["batches"][0]["accessCode"], "João")
    study_exercise_id = store.get_authoring_study_session_progress(opened["id"])["questions"][0]["id"]

    with pytest.raises(ValueError, match="must be started"):
        store.save_authoring_submission_draft(opened["id"], study_exercise_id, _graph())
    store.start_authoring_submission(opened["id"], study_exercise_id)
    with pytest.raises(ValueError, match="at least one node"):
        store.complete_authoring_submission(opened["id"], study_exercise_id, {"nodes": [], "edges": []})
