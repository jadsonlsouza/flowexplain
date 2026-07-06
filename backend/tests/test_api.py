import json

import pytest

from flow_live.app import create_app


class FakeGenerator:
    def generate_exercise(self, prompt, reference_code, subject, examples):
        return {
            "title": "Dobro",
            "subject": subject or "Entrada",
            "prompt": prompt,
            "referenceCode": reference_code,
            "mermaid": 'flowchart TD\nA(["Início"])\nB[/"Ler número"/]\nC["Calcular dobro"]\nD(["Fim"])\nA --> B\nB --> C\nC --> D',
            "blocks": [
                {
                    "id": "read",
                    "mermaidNodeId": "B",
                    "label": "Ler número",
                    "kind": "input",
                    "rubric": {"acceptedEvidence": [{"type": "call", "name": "input"}]},
                    "hint": "Leia o número.",
                }
            ],
            "examples": examples,
        }


class InvalidJsonGenerator:
    def generate_exercise(self, prompt, reference_code, subject, examples):
        raise json.JSONDecodeError("Expecting value", "not-json", 0)


class FakeAssistant(FakeGenerator):
    def create_hint(self, exercise, student_code, pending_blocks):
        return f"Dica para {pending_blocks[0]['label']}: pense na entrada."

    def create_final_review(self, exercise, student_code, run_result):
        return "Sua solução está no caminho certo, mas confira a saída esperada."


@pytest.fixture()
def client(tmp_path):
    app = create_app(
        {
            "TESTING": True,
            "DATABASE_PATH": str(tmp_path / "db.sqlite"),
            "GENERATOR": FakeGenerator(),
            "ASSISTANT": None,
        }
    )
    return app.test_client()


@pytest.fixture()
def assistant_client(tmp_path):
    app = create_app(
        {
            "TESTING": True,
            "DATABASE_PATH": str(tmp_path / "db.sqlite"),
            "GENERATOR": FakeGenerator(),
            "ASSISTANT": FakeAssistant(),
        }
    )
    return app.test_client()


def create_approved_exercise(client):
    created = client.post(
        "/api/exercises/drafts",
        json={
            "subject": "Entrada",
            "prompt": "Leia um número e mostre o dobro.",
            "referenceCode": "n = int(input())\nprint(n * 2)",
            "examples": [],
        },
    ).get_json()["exercise"]
    client.post(f"/api/exercises/{created['id']}/approve")
    return created["id"]


def test_create_app_uses_configured_database_path(monkeypatch, tmp_path):
    paths = []

    class FakeStore:
        def __init__(self, database_path):
            paths.append(database_path)

    monkeypatch.setattr("flow_live.app.ExerciseStore", FakeStore)

    create_app(
        {
            "TESTING": True,
            "DATABASE_PATH": str(tmp_path / "configured.sqlite"),
            "GENERATOR": FakeGenerator(),
            "ASSISTANT": None,
        }
    )

    assert paths == [str(tmp_path / "configured.sqlite")]


def test_create_draft_approve_and_fetch_for_practice(client):
    created = client.post(
        "/api/exercises/drafts",
        json={
            "subject": "Entrada",
            "prompt": "Leia um número e mostre o dobro.",
            "referenceCode": "n = int(input())\nprint(n * 2)",
            "examples": [{"label": "Cinco", "stdin": "5\n", "expected_stdout": "10\n"}],
        },
    )

    assert created.status_code == 201
    draft = created.get_json()["exercise"]
    assert draft["status"] == "draft"
    assert draft["blocks"][0]["mermaidNodeId"] == "B"

    approved = client.post(f"/api/exercises/{draft['id']}/approve")
    assert approved.status_code == 200
    assert approved.get_json()["exercise"]["status"] == "approved"

    subjects = client.get("/api/subjects").get_json()["subjects"]
    assert subjects[0]["name"] == "Entrada"
    exercises = client.get(f"/api/subjects/{subjects[0]['id']}/exercises").get_json()["exercises"]
    assert exercises[0]["title"] == "Dobro"
    practice = client.get(f"/api/exercises/{draft['id']}").get_json()["exercise"]
    assert practice["examples"][0]["expected_stdout"] == "10\n"


def test_update_draft_before_approval(client):
    created = client.post(
        "/api/exercises/drafts",
        json={
            "subject": "Entrada",
            "prompt": "Leia um número.",
            "referenceCode": "n = input()",
            "examples": [],
        },
    ).get_json()["exercise"]

    response = client.put(
        f"/api/exercises/{created['id']}",
        json={
            **created["generationPayload"],
            "title": "Leitura simples",
            "subject": "Variáveis",
            "examples": [],
        },
    )

    assert response.status_code == 200
    assert response.get_json()["exercise"]["title"] == "Leitura simples"


def test_update_draft_requires_complete_payload_without_erasing_existing_values(client):
    created = client.post(
        "/api/exercises/drafts",
        json={
            "subject": "Entrada",
            "prompt": "Leia um número.",
            "referenceCode": "n = input()",
            "examples": [],
        },
    ).get_json()["exercise"]
    incomplete_payload = {
        key: value
        for key, value in created["generationPayload"].items()
        if key not in {"prompt", "referenceCode"}
    }

    response = client.put(f"/api/exercises/{created['id']}", json=incomplete_payload)

    assert response.status_code == 400
    error = response.get_json()["error"]
    assert "prompt" in error
    assert "referenceCode" in error

    fetched = client.get(f"/api/exercises/{created['id']}").get_json()["exercise"]
    assert fetched["prompt"] == "Leia um número."
    assert fetched["referenceCode"] == "n = input()"


def test_update_draft_invalid_generated_payload_returns_422(client):
    created = client.post(
        "/api/exercises/drafts",
        json={
            "subject": "Entrada",
            "prompt": "Leia um número.",
            "referenceCode": "n = input()",
            "examples": [],
        },
    ).get_json()["exercise"]

    response = client.put(
        f"/api/exercises/{created['id']}",
        json={
            **created["generationPayload"],
            "mermaid": "not a flowchart",
        },
    )

    assert response.status_code == 422
    assert "mermaid" in response.get_json()["error"]


def test_create_draft_requires_prompt_and_reference_code(client):
    response = client.post("/api/exercises/drafts", json={"subject": "Entrada"})

    assert response.status_code == 400
    assert "prompt" in response.get_json()["error"]
    assert "referenceCode" in response.get_json()["error"]


def test_create_draft_handles_invalid_ai_json(tmp_path):
    app = create_app(
        {
            "TESTING": True,
            "DATABASE_PATH": str(tmp_path / "db.sqlite"),
            "GENERATOR": InvalidJsonGenerator(),
            "ASSISTANT": None,
        }
    )
    client = app.test_client()

    response = client.post(
        "/api/exercises/drafts",
        json={
            "subject": "Entrada",
            "prompt": "Leia um número.",
            "referenceCode": "n = input()",
            "examples": [],
        },
    )

    assert response.status_code == 422
    assert response.is_json
    assert "error" in response.get_json()


def test_missing_exercise_get_returns_404(client):
    response = client.get("/api/exercises/missing")

    assert response.status_code == 404


def test_update_approved_draft_returns_409(client):
    created = client.post(
        "/api/exercises/drafts",
        json={
            "subject": "Entrada",
            "prompt": "Leia um número.",
            "referenceCode": "n = input()",
            "examples": [],
        },
    ).get_json()["exercise"]
    client.post(f"/api/exercises/{created['id']}/approve")

    response = client.put(f"/api/exercises/{created['id']}", json=created["generationPayload"])

    assert response.status_code == 409


def test_create_draft_missing_ai_config_returns_503(monkeypatch, tmp_path):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    app = create_app(
        {
            "TESTING": True,
            "DATABASE_PATH": str(tmp_path / "db.sqlite"),
            "GENERATOR": None,
            "ASSISTANT": None,
        }
    )
    client = app.test_client()

    response = client.post(
        "/api/exercises/drafts",
        json={
            "subject": "Entrada",
            "prompt": "Leia um número.",
            "referenceCode": "n = input()",
            "examples": [],
        },
    )

    assert response.status_code == 503


def test_hint_endpoint_returns_short_hint(assistant_client):
    exercise_id = create_approved_exercise(assistant_client)

    response = assistant_client.post(
        f"/api/exercises/{exercise_id}/hint",
        json={
            "studentCode": "",
            "pendingBlockIds": ["read"],
        },
    )

    assert response.status_code == 200
    assert "Dica para Ler número" in response.get_json()["hint"]


def test_final_review_endpoint_returns_feedback(assistant_client):
    exercise_id = create_approved_exercise(assistant_client)

    response = assistant_client.post(
        f"/api/exercises/{exercise_id}/final-review",
        json={
            "studentCode": "print(10)",
            "runResult": {"stdout": "10\n", "stderr": "", "timedOut": False},
        },
    )

    assert response.status_code == 200
    assert "caminho certo" in response.get_json()["feedback"]
