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


def test_create_draft_requires_prompt_and_reference_code(client):
    response = client.post("/api/exercises/drafts", json={"subject": "Entrada"})

    assert response.status_code == 400
    assert "prompt" in response.get_json()["error"]
    assert "referenceCode" in response.get_json()["error"]
