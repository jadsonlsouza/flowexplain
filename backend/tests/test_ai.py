import json

import pytest

from flow_live.ai import (
    MissingAIConfiguration,
    OpenAIAssistantService,
    build_exercise_generation_messages,
    build_student_flow_messages,
)


def exercise_fixture():
    return {
        "prompt": "Leia uma nota e informe o resultado.",
        "referenceCode": "print('segredo do gabarito')",
        "mermaid": 'flowchart TD\nA(["Início"])\nB[/"Ler nota"/]\nC(["Fim"])\nA --> B\nB --> C',
        "blocks": [
            {
                "id": "read_note",
                "mermaidNodeId": "B",
                "label": "Ler nota",
                "kind": "input",
                "rubric": {"allOf": [{"type": "call", "name": "input"}], "anyOf": []},
                "hint": "Leia a nota.",
            }
        ],
    }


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


def test_generation_prompt_keeps_flow_explain_mermaid_rules():
    messages = build_exercise_generation_messages(
        prompt="Some números pares.",
        reference_code="for n in range(3):\n    print(n)",
        subject="Repetição",
        examples=[],
    )

    system_prompt = messages[0]["content"]

    assert "A explicação tem que ser abstrata" in system_prompt
    assert "cada nó deve conter a ação principal" in system_prompt
    assert "nós auxiliares" in system_prompt
    assert "Proibido usar <br> ou qualquer HTML" in system_prompt
    assert "Um nó por linha" in system_prompt
    assert "Uma conexão por linha" in system_prompt
    assert "Proibido encadear A --> B --> C" in system_prompt
    assert "Proibido usar \\n ou \\\\n dentro de textos de nós" in system_prompt
    assert "A última ação do bloco do loop DEVE se conectar de volta" in system_prompt
    assert "Todo nó de ação, decisão, entrada ou saída" in system_prompt
    assert "allOf contém requisitos simultaneamente obrigatórios" in system_prompt
    assert "anyOf contém grupos completos de alternativas" in system_prompt
    assert "While, For e If nunca são equivalentes" in system_prompt
    assert "== e != nunca são equivalentes" in system_prompt
    assert "nomes das variáveis podem mudar" in system_prompt
    assert "ownerRef" in system_prompt
    assert "insideRef" in system_prompt
    assert (
        '{"allOf":[{"type":"ast_node","node":"While","bindNode":"sales_loop"},'
        '{"type":"comparison","name":"!=","constant":0,"variableBind":"sale",'
        '"ownerRef":"sales_loop"}],"anyOf":[{"allOf":[{"type":"operator",'
        '"name":"+="}]},{"allOf":[{"type":"accumulation","form":"self_add"}]}]}'
    ) in system_prompt


def test_student_flow_prompt_uses_reference_flow_but_not_reference_code():
    messages = build_student_flow_messages(exercise_fixture(), "print('aluno')")

    combined = "\n".join(message["content"] for message in messages)
    user_payload = json.loads(messages[1]["content"])

    assert user_payload["mermaid"] == exercise_fixture()["mermaid"]
    assert user_payload["blocks"] == [{"id": "B", "label": "Ler nota", "kind": "input"}]
    assert "print('segredo do gabarito')" not in combined
    assert "studentCode" in combined
    assert "flowchart TD" in combined
    assert "paralelogramo" in combined
    assert "Use o campo id de blocks" in messages[0]["content"]
    assert "português do Brasil" in messages[0]["content"]
    assert "evidence deve ser sempre uma lista" in messages[0]["content"]
    assert '[{"type":"call","name":"input"}]' in messages[0]["content"]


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
                    "rubric": {"allOf": [{"type": "call", "name": "input"}], "anyOf": []},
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


def test_openai_service_generates_student_flow_as_json():
    content = json.dumps({"mermaid": "flowchart TD", "nodes": [], "edges": [], "comparison": {}})
    client = FakeClient(content)
    service = OpenAIAssistantService(api_key="test", model="gpt-4o", client=client)

    payload = service.generate_student_flow(exercise_fixture(), "print('aluno')")

    assert payload["mermaid"] == "flowchart TD"
    assert client.chat.completions.calls == [
        {
            "model": "gpt-4o",
            "response_format": {"type": "json_object"},
            "messages": build_student_flow_messages(exercise_fixture(), "print('aluno')"),
            "temperature": 0.2,
        }
    ]
