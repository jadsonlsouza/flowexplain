import csv
import io

import pytest

from flow_live.app import create_app
from test_storage import canonical_payload


@pytest.fixture()
def client(tmp_path):
    app = create_app(
        {
            "TESTING": True,
            "DATABASE_PATH": str(tmp_path / "authoring-api.sqlite"),
        }
    )
    return app.test_client()


def approved_authoring_exercise(client, title="Questão de autoria"):
    store = client.application.extensions["exercise_store"]
    payload = canonical_payload()
    payload["title"] = title
    payload["prompt"] = "Leia um valor e mostre o resultado."
    payload["referenceCode"] = "valor = int(input())\nprint(valor)"
    exercise_id = store.create_draft(payload)
    store.approve_exercise(exercise_id)
    return exercise_id


def create_study(client, exercise_id):
    response = client.post(
        "/api/authoring-studies",
        json={"name": "Estudo piloto", "exerciseIds": [exercise_id]},
    )
    assert response.status_code == 201
    return response.get_json()


def assert_public_payload(payload):
    encoded = repr(payload)
    for forbidden in ("referenceMermaid", "metrics", "score", "decision", "review"):
        assert forbidden not in encoded


def test_authoring_study_admin_lifecycle_and_csv_export(client):
    exercise_id = approved_authoring_exercise(client)

    listed = client.get("/api/authoring-studies/exercises")
    assert listed.status_code == 200
    assert [item["id"] for item in listed.get_json()["exercises"]] == [exercise_id]

    created = create_study(client, exercise_id)
    study = created["study"]
    assert study["name"] == "Estudo piloto"
    assert created["batches"][0]["exerciseCount"] == 1
    assert client.get("/api/authoring-studies").get_json()["studies"][0]["id"] == study["id"]

    exported = client.get(f"/api/authoring-studies/{study['id']}/export")
    assert exported.status_code == 200
    assert exported.mimetype == "text/csv"
    csv_rows = list(csv.DictReader(io.StringIO(exported.data.decode("utf-8-sig"))))
    assert csv_rows[0]["studyName"] == "Estudo piloto"

    deleted = client.delete(f"/api/authoring-studies/{study['id']}")
    assert deleted.status_code == 200
    assert deleted.get_json()["deletedStudyId"] == study["id"]
    assert client.get("/api/authoring-studies").get_json()["studies"] == []


def test_authoring_study_public_session_never_exposes_private_comparison_data(client):
    exercise_id = approved_authoring_exercise(client)
    created = create_study(client, exercise_id)
    study = created["study"]
    access_code = created["batches"][0]["accessCode"]

    access = client.post(
        "/api/authoring-studies/access",
        json={"accessCode": access_code, "professorName": "Ana"},
    )
    assert access.status_code == 200
    access_payload = access.get_json()
    assert_public_payload(access_payload)
    session_id = access_payload["session"]["id"]
    question_id = access_payload["progress"]["questions"][0]["id"]

    progress = client.get(f"/api/authoring-studies/sessions/{session_id}")
    assert progress.status_code == 200
    assert_public_payload(progress.get_json())
    assert progress.get_json()["progress"]["questions"][0]["referenceCode"]

    started = client.post(
        f"/api/authoring-studies/sessions/{session_id}/questions/{question_id}/start"
    )
    assert started.status_code == 200
    assert_public_payload(started.get_json())

    graph = {
        "nodes": [{"id": "n1", "kind": "process", "label": "Calcular", "x": 20, "y": 30}],
        "edges": [],
    }
    draft = client.put(
        f"/api/authoring-studies/sessions/{session_id}/questions/{question_id}/draft",
        json={"graph": graph},
    )
    assert draft.status_code == 200
    assert_public_payload(draft.get_json())

    complete = client.post(
        f"/api/authoring-studies/sessions/{session_id}/questions/{question_id}/complete",
        json={"graph": graph},
    )
    assert complete.status_code == 200
    assert_public_payload(complete.get_json())

    results = client.get(f"/api/authoring-studies/{study['id']}/results")
    submission_id = results.get_json()["results"][0]["sessions"][0]["submissions"][0]["id"]
    private = client.get(f"/api/authoring-studies/submissions/{submission_id}")
    assert private.status_code == 200
    assert private.get_json()["submission"]["metrics"]["score"] >= 0
    assert private.get_json()["submission"]["exercise"]["referenceMermaid"].startswith("flowchart TD")

    reviewed = client.put(
        f"/api/authoring-studies/submissions/{submission_id}/review",
        json={"decision": "correct", "comment": "Diagrama coerente."},
    )
    assert reviewed.status_code == 200
    assert reviewed.get_json()["review"]["decision"] == "correct"


def test_authoring_study_routes_validate_payloads_and_missing_resources(client):
    assert client.post("/api/authoring-studies", json={}).status_code == 400
    assert client.post("/api/authoring-studies/random", json={}).status_code == 400
    assert client.post("/api/authoring-studies/access", json={}).status_code == 400
    assert client.get("/api/authoring-studies/sessions/missing").status_code == 404
    assert client.delete("/api/authoring-studies/missing").status_code == 404

    exercise_id = approved_authoring_exercise(client)
    created = create_study(client, exercise_id)
    access_code = created["batches"][0]["accessCode"]
    payload = client.post(
        "/api/authoring-studies/access",
        json={"accessCode": access_code, "professorName": "Ana"},
    ).get_json()
    session_id = payload["session"]["id"]
    question_id = payload["progress"]["questions"][0]["id"]
    graph = {"nodes": [{"id": "n1", "kind": "process", "label": "X", "x": 1, "y": 1}], "edges": []}

    assert client.put(
        f"/api/authoring-studies/sessions/{session_id}/questions/{question_id}/draft",
        json={"graph": graph},
    ).status_code == 409
    assert client.post(
        f"/api/authoring-studies/sessions/{session_id}/questions/{question_id}/start"
    ).status_code == 200
    assert client.put(
        f"/api/authoring-studies/sessions/{session_id}/questions/{question_id}/draft",
        json={},
    ).status_code == 400
    assert client.post(
        f"/api/authoring-studies/sessions/{session_id}/questions/{question_id}/complete",
        json={"graph": graph},
    ).status_code == 200
    assert client.put(
        f"/api/authoring-studies/sessions/{session_id}/questions/{question_id}/draft",
        json={"graph": graph},
    ).status_code == 409
