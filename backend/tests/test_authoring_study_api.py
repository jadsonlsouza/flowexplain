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
            "AUTHORING_ADMIN_KEY": "admin-test-key",
        }
    )
    return app.test_client()


ADMIN_HEADERS = {"X-Authoring-Admin-Key": "admin-test-key"}


def access_headers(access_code):
    return {"X-Authoring-Access-Code": access_code}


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
        headers=ADMIN_HEADERS,
    )
    assert response.status_code == 201
    return response.get_json()


def assert_public_payload(payload):
    encoded = repr(payload)
    for forbidden in ("referenceMermaid", "metrics", "score", "decision", "review"):
        assert forbidden not in encoded


def test_authoring_study_admin_lifecycle_and_csv_export(client):
    exercise_id = approved_authoring_exercise(client)

    listed = client.get("/api/authoring-studies/exercises", headers=ADMIN_HEADERS)
    assert listed.status_code == 200
    assert [item["id"] for item in listed.get_json()["exercises"]] == [exercise_id]

    created = create_study(client, exercise_id)
    study = created["study"]
    assert study["name"] == "Estudo piloto"
    assert created["batches"][0]["exerciseCount"] == 1
    assert client.get("/api/authoring-studies", headers=ADMIN_HEADERS).get_json()["studies"][0]["id"] == study["id"]

    exported = client.get(f"/api/authoring-studies/{study['id']}/export", headers=ADMIN_HEADERS)
    assert exported.status_code == 200
    assert exported.mimetype == "text/csv"
    csv_rows = list(csv.DictReader(io.StringIO(exported.data.decode("utf-8-sig"))))
    assert csv_rows[0]["studyName"] == "Estudo piloto"

    deleted = client.delete(f"/api/authoring-studies/{study['id']}", headers=ADMIN_HEADERS)
    assert deleted.status_code == 200
    assert deleted.get_json()["deletedStudyId"] == study["id"]
    assert client.get("/api/authoring-studies", headers=ADMIN_HEADERS).get_json()["studies"] == []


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

    progress = client.get(f"/api/authoring-studies/sessions/{session_id}", headers=access_headers(access_code))
    assert progress.status_code == 200
    assert_public_payload(progress.get_json())
    assert progress.get_json()["progress"]["questions"][0]["referenceCode"]

    started = client.post(
        f"/api/authoring-studies/sessions/{session_id}/questions/{question_id}/start",
        headers=access_headers(access_code),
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
        headers=access_headers(access_code),
    )
    assert draft.status_code == 200
    assert_public_payload(draft.get_json())

    complete = client.post(
        f"/api/authoring-studies/sessions/{session_id}/questions/{question_id}/complete",
        json={"graph": graph},
        headers=access_headers(access_code),
    )
    assert complete.status_code == 200
    assert_public_payload(complete.get_json())

    results = client.get(f"/api/authoring-studies/{study['id']}/results", headers=ADMIN_HEADERS)
    submission_id = results.get_json()["results"][0]["sessions"][0]["submissions"][0]["id"]
    private = client.get(f"/api/authoring-studies/submissions/{submission_id}", headers=ADMIN_HEADERS)
    assert private.status_code == 200
    assert private.get_json()["submission"]["metrics"]["score"] >= 0
    assert private.get_json()["submission"]["exercise"]["referenceMermaid"].startswith("flowchart TD")

    reviewed = client.put(
        f"/api/authoring-studies/submissions/{submission_id}/review",
        json={"decision": "correct", "comment": "Diagrama coerente."},
        headers=ADMIN_HEADERS,
    )
    assert reviewed.status_code == 200
    assert reviewed.get_json()["review"]["decision"] == "correct"


def test_authoring_study_routes_validate_payloads_and_missing_resources(client):
    assert client.post("/api/authoring-studies", json={}, headers=ADMIN_HEADERS).status_code == 400
    assert client.post("/api/authoring-studies/random", json={}, headers=ADMIN_HEADERS).status_code == 400
    assert client.post("/api/authoring-studies/access", json={}).status_code == 400
    assert client.get("/api/authoring-studies/sessions/missing", headers=access_headers("ABCDEFGH")).status_code == 404
    assert client.delete("/api/authoring-studies/missing", headers=ADMIN_HEADERS).status_code == 404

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
        headers=access_headers(access_code),
    ).status_code == 409
    assert client.post(
        f"/api/authoring-studies/sessions/{session_id}/questions/{question_id}/start",
        headers=access_headers(access_code),
    ).status_code == 200
    assert client.put(
        f"/api/authoring-studies/sessions/{session_id}/questions/{question_id}/draft",
        json={},
        headers=access_headers(access_code),
    ).status_code == 400
    assert client.post(
        f"/api/authoring-studies/sessions/{session_id}/questions/{question_id}/complete",
        json={"graph": graph},
        headers=access_headers(access_code),
    ).status_code == 200
    assert client.put(
        f"/api/authoring-studies/sessions/{session_id}/questions/{question_id}/draft",
        json={"graph": graph},
        headers=access_headers(access_code),
    ).status_code == 409


def test_authoring_study_protects_admin_and_session_routes(client):
    exercise_id = approved_authoring_exercise(client)

    assert client.get("/api/authoring-studies").status_code == 401
    assert client.post("/api/authoring-studies", json={"name": "x", "exerciseIds": [exercise_id]}).status_code == 401
    for method, path in (
        ("get", "/api/authoring-studies/exercises"),
        ("post", "/api/authoring-studies/random"),
        ("delete", "/api/authoring-studies/missing"),
        ("get", "/api/authoring-studies/missing/results"),
        ("get", "/api/authoring-studies/submissions/missing"),
        ("put", "/api/authoring-studies/submissions/missing/review"),
        ("get", "/api/authoring-studies/export"),
        ("get", "/api/authoring-studies/missing/export"),
    ):
        assert getattr(client, method)(path).status_code == 401

    created = create_study(client, exercise_id)
    access_code = created["batches"][0]["accessCode"]
    opened = client.post(
        "/api/authoring-studies/access",
        json={"accessCode": access_code, "professorName": "Ana"},
    ).get_json()
    session_id = opened["session"]["id"]
    question_id = opened["progress"]["questions"][0]["id"]

    assert client.get(f"/api/authoring-studies/sessions/{session_id}").status_code == 401
    assert client.get(
        f"/api/authoring-studies/sessions/{session_id}", headers=access_headers("WRONGCODE")
    ).status_code == 403
    assert client.post(
        "/api/authoring-studies/access",
        json={"accessCode": access_code, "professorName": "Outra pessoa"},
    ).status_code == 409
    assert client.put(
        f"/api/authoring-studies/submissions/{session_id}/review",
        json={"decision": "correct", "comment": ""},
        headers=ADMIN_HEADERS,
    ).status_code == 404

    assert client.post(
        f"/api/authoring-studies/sessions/{session_id}/questions/{question_id}/start",
        headers=access_headers(access_code),
    ).status_code == 200
    submission_id = client.get(
        f"/api/authoring-studies/{created['study']['id']}/results", headers=ADMIN_HEADERS
    ).get_json()["results"][0]["sessions"][0]["submissions"][0]["id"]
    assert client.put(
        f"/api/authoring-studies/submissions/{submission_id}/review",
        json={"decision": "correct", "comment": ""},
        headers=ADMIN_HEADERS,
    ).status_code == 409
