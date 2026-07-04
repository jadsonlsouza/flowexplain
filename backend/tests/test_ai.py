import json

import pytest

from flow_live.ai import (
    MissingAIConfiguration,
    OpenAIAssistantService,
    build_exercise_generation_messages,
)


def test_generation_messages_include_prompt_and_reference_code():
    messages = build_exercise_generation_messages(
        prompt="Leia um número e mostre o dobro.",
        reference_code="n = int(input())\nprint(n * 2)",
        subject="Entrada e saída",
        examples=[{"stdin": "5\n", "expected_stdout": "10\n"}],
    )

    combined = "\n".join(message["content"] for message in messages)
    assert "Leia um número" in combined
    assert "n = int(input())" in combined
    assert "flowchart TD" in combined
    assert "blocks" in combined


def test_openai_service_requires_api_key():
    service = OpenAIAssistantService(api_key="", model="gpt-4o")

    with pytest.raises(MissingAIConfiguration):
        service.generate_exercise("Enunciado", "print(1)", "Assunto", [])


class FakeChoice:
    def __init__(self, content):
        self.message = type("Message", (), {"content": content})


class FakeResponse:
    def __init__(self, content):
        self.choices = [FakeChoice(content)]


class FakeCompletions:
    def __init__(self, content):
        self.content = content
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        return FakeResponse(self.content)


class FakeClient:
    def __init__(self, content):
        self.chat = type("Chat", (), {"completions": FakeCompletions(content)})


def test_openai_service_parses_generation_json():
    content = json.dumps(
        {
            "title": "Dobro",
            "subject": "Entrada",
            "prompt": "Leia e dobre.",
            "referenceCode": "n = int(input())\nprint(n * 2)",
            "mermaid": 'flowchart TD\nA(["Início"])\nB[/"Ler número"/]\nA --> B',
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
            "examples": [],
        }
    )
    service = OpenAIAssistantService(api_key="test", model="gpt-4o", client=FakeClient(content))

    payload = service.generate_exercise("Leia e dobre.", "n = int(input())\nprint(n * 2)", "Entrada", [])

    assert payload["title"] == "Dobro"
    assert payload["blocks"][0]["id"] == "read"
