import json

import pytest
import flow_live.ai as ai

from flow_live.ai import (
    MissingAIConfiguration,
    OpenAIAssistantService,
    build_exercise_generation_messages,
    build_explanation_generation_messages,
    build_natural_language_evaluation_messages,
    build_rubric_upgrade_messages,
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


def staged_mermaid_fixture():
    return (
        'flowchart TD\nA(["Início"])\nB[/"Ler nota"/]\n'
        'C["Calcular resultado"]\nD(["Fim"])\nA --> B\nB --> C\nC --> D'
    )


def staged_blocks_fixture():
    return [
        {
            "id": "read_note",
            "mermaidNodeId": "B",
            "label": "Ler nota",
            "kind": "input",
            "rubric": {"allOf": [{"type": "call", "name": "input"}], "anyOf": []},
            "hint": "Leia a nota.",
        },
        {
            "id": "calculate_result",
            "mermaidNodeId": "C",
            "label": "Calcular resultado",
            "kind": "process",
            "rubric": {"allOf": [{"type": "assignment", "targetBind": "result"}], "anyOf": []},
            "hint": "Calcule o resultado.",
        },
    ]


def staged_explanations_fixture():
    return {
        "explanations": [
            {
                "id": "read_note",
                "summary": "Lê a nota.",
                "pythonSnippet": "note = int(input())",
                "sourceLines": [1],
                "steps": ["Recebe a nota.", "Converte para inteiro."],
            }
        ],
        "terminalExplanation": {
            "summary": "Encerra o programa.",
            "steps": ["Mostra o resultado.", "Finaliza a execução."],
        },
    }


def test_mermaid_generation_messages_require_only_the_mermaid_json_object():
    messages = ai.build_mermaid_generation_messages(
        "Leia uma nota e informe o resultado.",
        "note = int(input())\nprint(note)",
        "Entrada e saída",
    )

    system_prompt = messages[0]["content"]

    assert '{"mermaid":"..."}' in system_prompt
    assert "flowchart TD" in system_prompt
    assert "A explicação tem que ser abstrata" in system_prompt
    assert "Todos os nós Mermaid devem usar texto entre aspas duplas" in system_prompt
    assert "paralelogramo" in system_prompt
    assert "Um nó por linha" in system_prompt
    assert "Uma conexão por linha" in system_prompt
    assert "A última ação do bloco do loop DEVE se conectar de volta" in system_prompt
    assert "blocks" not in system_prompt
    assert "rubric" not in system_prompt
    assert "hint" not in system_prompt
    assert "examples" not in system_prompt


def test_mermaid_repair_messages_keep_the_one_key_contract_and_invalid_diagram():
    messages = ai.build_mermaid_repair_messages(
        "Leia uma nota.",
        "note = int(input())",
        "Entrada e saída",
        'flowchart TD\nA(["Início"])\nA --> principal',
        "every Mermaid node must have a declaration: principal",
    )

    assert '{"mermaid":"..."}' in messages[0]["content"]
    assert "Corrija somente o Mermaid inválido" in messages[0]["content"]
    user_payload = json.loads(messages[1]["content"])
    assert user_payload["invalidMermaid"].endswith("A --> principal")
    assert user_payload["validationError"] == "every Mermaid node must have a declaration: principal"


def test_block_generation_messages_lock_the_mermaid_node_mapping_and_rubric_contract():
    mermaid = staged_mermaid_fixture()
    messages = ai.build_block_generation_messages(
        "Leia uma nota e informe o resultado.",
        "note = int(input())\nresult = note * 2\nprint(result)",
        "Entrada e saída",
        mermaid,
    )

    system_prompt = messages[0]["content"]
    user_payload = json.loads(messages[1]["content"])

    assert '{"blocks":[...]}' in system_prompt
    assert "não adicione, remova, renomeie ou altere a ordem" in system_prompt
    assert "allOf contém requisitos simultaneamente obrigatórios" in system_prompt
    assert "Toda referência Ref deve apontar para um Bind declarado em um bloco anterior" in system_prompt
    assert "ownerRef" in system_prompt
    assert user_payload["mermaid"] == mermaid
    assert user_payload["nodes"] == [
        {"mermaidNodeId": "B", "label": "Ler nota", "kinds": ["input", "output"]},
        {"mermaidNodeId": "C", "label": "Calcular resultado", "kinds": ["function", "process"]},
    ]


def test_explanation_generation_messages_include_fixed_code_and_blocks_without_final_answer():
    reference_code = "note = int(input())\nresult = note * 2\nprint(result)"
    blocks = staged_blocks_fixture()
    messages = ai.build_explanation_generation_messages(
        "Leia uma nota e informe o dobro.", reference_code, staged_mermaid_fixture(), blocks
    )

    system_prompt = messages[0]["content"]
    user_payload = json.loads(messages[1]["content"])

    assert "sourceStartLine" in system_prompt
    assert "sourceEndLine" in system_prompt
    assert "extrai o trecho literal diretamente" in system_prompt
    assert "monta o Fim localmente" in system_prompt
    assert "finalAnswer" not in system_prompt
    assert user_payload["referenceCode"] == reference_code
    assert user_payload["mermaid"] == staged_mermaid_fixture()
    assert user_payload["blocks"] == staged_blocks_fixture()
    assert "finalAnswer" not in user_payload


def test_repair_generation_messages_preserve_successful_upstream_artifacts():
    mermaid = staged_mermaid_fixture()
    blocks = staged_blocks_fixture()
    block_messages = ai.build_block_repair_messages(
        "Leia uma nota e informe o resultado.",
        "note = int(input())\nresult = note * 2\nprint(result)",
        "Entrada e saída",
        mermaid,
        blocks,
        "reference result must be declared before use.",
    )
    explanation_messages = ai.build_explanation_repair_messages(
        "note = int(input())\nresult = note * 2\nprint(result)",
        mermaid,
        blocks,
        staged_explanations_fixture(),
        "missing explanation for block id: calculate_result",
    )

    block_payload = json.loads(block_messages[1]["content"])
    explanation_payload = json.loads(explanation_messages[1]["content"])

    assert block_payload["mermaid"] == mermaid
    assert block_payload["nodes"] == [
        {"mermaidNodeId": "B", "label": "Ler nota", "kinds": ["input", "output"]},
        {"mermaidNodeId": "C", "label": "Calcular resultado", "kinds": ["function", "process"]},
    ]
    assert block_payload["invalidBlocks"] == blocks
    assert block_payload["validationError"] == "reference result must be declared before use."
    assert explanation_payload["mermaid"] == mermaid
    assert explanation_payload["blocks"] == blocks
    assert explanation_payload["invalidExplanations"] == staged_explanations_fixture()
    assert explanation_payload["validationError"] == "missing explanation for block id: calculate_result"
    assert "mermaid" not in explanation_messages[0]["content"].lower()
    assert "blocks" not in explanation_messages[0]["content"].lower()


def test_block_repair_messages_freeze_candidate_block_identities():
    candidate_blocks = staged_blocks_fixture()
    messages = ai.build_block_repair_messages(
        "Leia uma nota e informe o resultado.",
        "note = int(input())\nresult = note * 2\nprint(result)",
        "Entrada e saída",
        staged_mermaid_fixture(),
        candidate_blocks,
        "reference result must be declared before use.",
    )

    system_prompt = messages[0]["content"]
    user_payload = json.loads(messages[1]["content"])

    assert "identidades de blocos recebidas são imutáveis" in system_prompt
    assert user_payload["fixedBlocks"] == [
        {
            "id": "read_note",
            "mermaidNodeId": "B",
            "label": "Ler nota",
            "kind": "input",
        },
        {
            "id": "calculate_result",
            "mermaidNodeId": "C",
            "label": "Calcular resultado",
            "kind": "process",
        },
    ]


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


def test_generation_messages_require_canonical_explanations_from_reference_code():
    messages = build_exercise_generation_messages(
        prompt="Leia um número e mostre o dobro.",
        reference_code="n = int(input())\nprint(n * 2)",
        subject="Entrada e saída",
        examples=[],
    )

    system_prompt = messages[0]["content"]

    assert "terminalExplanation" in system_prompt
    assert "pythonSnippet" in system_prompt
    assert "código completo do gabarito" in system_prompt
    assert "worked examples" in system_prompt
    assert "CLASSIFICAÇÃO PELA AÇÃO PRINCIPAL" in system_prompt
    assert "sourceLines" in system_prompt
    assert "literal, contínuo e não vazio" in system_prompt
    assert "não pode inventar código, variáveis, comportamento ou linhas" in system_prompt.lower()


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
    assert "Toda comparison deve incluir constant, variableBind ou variableRef e ownerRef" in system_prompt
    assert "Toda referência Ref deve apontar para um Bind declarado em um bloco anterior" in system_prompt
    assert "insideRef" in system_prompt
    assert (
        '{"allOf":[{"type":"ast_node","node":"While","bindNode":"sales_loop"},'
        '{"type":"comparison","name":"!=","constant":0,"variableBind":"sale",'
        '"ownerRef":"sales_loop"}],"anyOf":[]}'
    ) in system_prompt


def test_rubric_upgrade_prompt_reuses_the_strict_structural_contract():
    generation_prompt = build_exercise_generation_messages(
        prompt="Leia vendas ate zero.",
        reference_code="sale = int(input())\nwhile sale != 0:\n    sale = int(input())",
        subject="Repeticao",
        examples=[],
    )[0]["content"]

    messages = build_rubric_upgrade_messages(exercise_fixture())
    system_prompt = messages[0]["content"]

    structural_rules = [
        "allOf contém requisitos simultaneamente obrigatórios",
        "anyOf contém grupos completos de alternativas",
        "While, For e If nunca são equivalentes",
        "== e != nunca são equivalentes",
        "nomes das variáveis podem mudar",
        "ownerRef",
        "insideRef",
    ]
    for rule in structural_rules:
        assert rule in generation_prompt
        assert rule in system_prompt
    assert (
        '{"allOf":[{"type":"ast_node","node":"While","bindNode":"sales_loop"},'
        '{"type":"comparison","name":"!=","constant":0,"variableBind":"sale",'
        '"ownerRef":"sales_loop"}],"anyOf":[]}'
    ) in system_prompt
    assert "chamada, atribuição ou comparação genérica isolada" in system_prompt
    assert "Todo bloco Mermaid que não seja Início ou Fim" in system_prompt


def test_structural_prompt_advertises_only_the_checkable_enumerated_contract():
    generation_prompt = build_exercise_generation_messages(
        prompt="Leia vendas ate zero.",
        reference_code=(
            "sale = int(input())\ntotal = 0\nwhile sale != 0:\n"
            "    total += sale\n    sale = int(input())\nprint(total)"
        ),
        subject="Repeticao",
        examples=[],
    )[0]["content"]
    upgrade_prompt = build_rubric_upgrade_messages(exercise_fixture())[0]["content"]

    for prompt in (generation_prompt, upgrade_prompt):
        assert "bindOccurrence" in prompt
        assert "beforeRef" in prompt
        assert "afterRef" in prompt
        assert "parentRef" in prompt
        assert "outsideRef" in prompt
        assert "augmented ou self_add" in prompt
        assert "operador normalizado do ponto de vista da variável" in prompt
        assert '"operator":"+="' in prompt
        assert '"operator":"+"' in prompt
        assert '"role":"update"' not in prompt
        assert '"role":"condition"' not in prompt


def test_rubric_upgrade_payload_contains_only_reference_flow_and_block_identity():
    messages = build_rubric_upgrade_messages(exercise_fixture())

    user_payload = json.loads(messages[1]["content"])

    assert user_payload == {
        "referenceCode": exercise_fixture()["referenceCode"],
        "mermaid": exercise_fixture()["mermaid"],
        "blocks": [
            {
                "id": "read_note",
                "mermaidNodeId": "B",
                "label": "Ler nota",
                "kind": "input",
            }
        ],
    }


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


def test_natural_language_prompt_declares_the_complete_json_contract():
    messages = build_natural_language_evaluation_messages(
        exercise_fixture(), "Primeiro leio a nota e depois tomo uma decisão."
    )

    system_prompt = messages[0]["content"]
    user_payload = json.loads(messages[1]["content"])

    assert '"nodes": []' in system_prompt
    assert '"comparison"' in system_prompt
    assert "coveredReferenceNodeIds" in system_prompt
    assert "missingReferenceNodeIds" in system_prompt
    assert "Nunca revele o Mermaid de referência" in system_prompt
    assert user_payload["answer"] == "Primeiro leio a nota e depois tomo uma decisão."


def test_natural_language_prompt_requires_feedback_depth_and_standard_shapes():
    system_prompt = build_natural_language_evaluation_messages(
        exercise_fixture(), "Leio a nota e tomo uma decisão."
    )[0]["content"]

    assert "3 a 5 frases" in system_prompt
    assert "paralelogramo" in system_prompt
    assert "retângulo" in system_prompt
    assert "losango" in system_prompt
    assert "terminal" in system_prompt


def test_block_explanation_prompt_uses_selected_block_and_prohibits_solution_details():
    exercise = exercise_fixture()
    block = exercise["blocks"][0]

    messages = ai.build_block_explanation_messages(
        exercise, block, "nota = int(input())", "partial"
    )

    system_prompt = messages[0]["content"]
    user_payload = json.loads(messages[1]["content"])

    assert "no máximo duas frases curtas" in system_prompt
    assert "Não escreva código Python ou pseudocódigo" in system_prompt
    assert "operador, constante, variável esperada" in system_prompt
    assert user_payload["block"] == {
        "id": "read_note",
        "label": "Ler nota",
        "kind": "input",
        "hint": "Leia a nota.",
        "rubric": {"allOf": [{"type": "call", "name": "input"}], "anyOf": []},
    }
    assert user_payload["blockState"] == "partial"
    assert user_payload["studentCode"] == "nota = int(input())"
    assert "segredo do gabarito" not in "\n".join(message["content"] for message in messages)


def test_openai_service_requires_api_key():
    service = OpenAIAssistantService(api_key="", model="gpt-4o")

    with pytest.raises(MissingAIConfiguration):
        service.generate_exercise("Enunciado", "print(1)", "Assunto", [])


class FakeChoice:
    def __init__(self, content):
        self.message = type("Message", (), {"content": content})


class FakeResponse:
    def __init__(self, content, usage=None):
        self.choices = [FakeChoice(content)]
        self.usage = usage


class FakeCompletions:
    def __init__(self, content, usage=None):
        self.content = content
        self.usage = usage
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        return FakeResponse(self.content, self.usage)


class FakeClient:
    def __init__(self, content, usage=None):
        self.chat = type("Chat", (), {"completions": FakeCompletions(content, usage)})


class FailingCompletions:
    def create(self, **_kwargs):
        raise RuntimeError("provider unavailable")


class FailingClient:
    def __init__(self):
        self.chat = type("Chat", (), {"completions": FailingCompletions()})


def test_staged_mermaid_generation_uses_cache_limit_schema_and_usage(caplog):
    caplog.set_level("INFO", logger="flow_live.ai")
    usage = type(
        "Usage",
        (),
        {
            "prompt_tokens": 1200,
            "completion_tokens": 340,
            "total_tokens": 1540,
            "prompt_tokens_details": type("Details", (), {"cached_tokens": 768})(),
        },
    )()
    client = FakeClient(json.dumps({"mermaid": "flowchart TD"}), usage=usage)
    service = OpenAIAssistantService(api_key="test", model="gpt-4o", client=client)

    assert service.generate_mermaid("Leia um número.", "print(input())", "Entrada") == {
        "mermaid": "flowchart TD"
    }

    call = client.chat.completions.calls[0]
    assert call["max_tokens"] == 1600
    assert call["extra_body"] == {"prompt_cache_key": "flow-live:mermaid:v1"}
    assert call["response_format"]["type"] == "json_schema"
    assert call["response_format"]["json_schema"]["name"] == "mermaid_generation"
    assert call["response_format"]["json_schema"]["strict"] is True
    assert "stage=mermaid" in caplog.text
    assert "input_tokens=1200" in caplog.text
    assert "cached_tokens=768" in caplog.text
    assert "print(input())" not in caplog.text


def test_openai_service_parses_each_staged_generation_response_as_json():
    mermaid = staged_mermaid_fixture()
    blocks = staged_blocks_fixture()
    staged_calls = [
        (
            "generate_mermaid",
            ("Leia uma nota.", "note = int(input())", "Entrada"),
            {"mermaid": mermaid},
        ),
        (
            "repair_generated_mermaid",
            (
                "Leia uma nota.",
                "note = int(input())",
                "Entrada",
                'flowchart TD\nA(["Início"])\nA --> principal',
                "every Mermaid node must have a declaration: principal",
            ),
            {"mermaid": mermaid},
        ),
        (
            "generate_blocks",
            ("Leia uma nota.", "note = int(input())", "Entrada", mermaid),
            {"blocks": blocks},
        ),
        (
            "generate_explanations",
            ("Leia uma nota.", "note = int(input())", mermaid, blocks),
            staged_explanations_fixture(),
        ),
        (
            "repair_generated_blocks",
            (
                "Leia uma nota.",
                "note = int(input())",
                "Entrada",
                mermaid,
                blocks,
                "missing blocks for Mermaid node ids: C",
            ),
            {"blocks": blocks},
        ),
        (
            "repair_generated_explanations",
            (
                "note = int(input())",
                mermaid,
                blocks,
                staged_explanations_fixture(),
                "missing explanation for block id: calculate_result",
            ),
            staged_explanations_fixture(),
        ),
    ]

    for method_name, arguments, expected_payload in staged_calls:
        client = FakeClient(json.dumps(expected_payload))
        service = OpenAIAssistantService(api_key="test", model="gpt-4o", client=client)

        payload = getattr(service, method_name)(*arguments)

        assert payload == expected_payload
        response_format = client.chat.completions.calls[0]["response_format"]
        assert response_format["type"] == "json_schema"
        if method_name in {"generate_blocks", "generate_explanations"}:
            assert response_format["json_schema"]["strict"] is True
        assert client.chat.completions.calls[0]["extra_body"]["prompt_cache_key"].startswith(
            "flow-live:"
        )
        assert client.chat.completions.calls[0]["max_tokens"] > 0


@pytest.mark.parametrize("method_name", ["generate_blocks", "regenerate_rubrics"])
def test_rubric_generation_uses_strict_structured_output(method_name):
    client = FakeClient(json.dumps({"blocks": staged_blocks_fixture()}))
    service = OpenAIAssistantService(api_key="test", model="gpt-4o", client=client)

    if method_name == "generate_blocks":
        service.generate_blocks(
            "Leia uma nota.",
            "note = int(input())",
            "Entrada",
            staged_mermaid_fixture(),
        )
    else:
        service.regenerate_rubrics(exercise_fixture())

    response_format = client.chat.completions.calls[0]["response_format"]
    requirement_schema = response_format["json_schema"]["schema"]["$defs"]["requirement"]

    assert response_format["type"] == "json_schema"
    assert response_format["json_schema"]["strict"] is True
    assert "comparison" in json.dumps(requirement_schema)
    assert "variableBind" in json.dumps(requirement_schema)
    assert "variableRef" in json.dumps(requirement_schema)
    assert "constant" in json.dumps(requirement_schema)
    assert "ownerRef" in json.dumps(requirement_schema)
    comparison_variants = [
        variant
        for variant in requirement_schema["anyOf"]
        if variant["properties"]["type"]["enum"] == ["comparison"]
    ]
    assert len(comparison_variants) == 2
    for variant in comparison_variants:
        properties = variant["properties"]
        assert variant["additionalProperties"] is False
        assert set(variant["required"]) == set(properties)
        assert properties["ownerRef"] == {"type": "string", "minLength": 1}
        assert "constant" in variant["required"]
        assert {properties["variableBind"]["type"], properties["variableRef"]["type"]} == {
            "string",
            "null",
        }


def test_structured_rubric_schema_forces_incompatible_fields_to_null():
    requirement_schema = ai.RUBRIC_BLOCKS_RESPONSE_FORMAT["json_schema"]["schema"]["$defs"][
        "requirement"
    ]
    variants = requirement_schema["anyOf"]

    call_variants = [
        variant
        for variant in variants
        if variant["properties"]["type"]["enum"] == ["call"]
    ]
    ast_node_variant = next(
        variant
        for variant in variants
        if variant["properties"]["type"]["enum"] == ["ast_node"]
    )

    assert call_variants
    assert all(
        variant["properties"]["variableBind"] == {"type": "null"}
        for variant in call_variants
    )
    assert all(
        variant["properties"]["ownerRef"] == {"type": "null"}
        for variant in call_variants
    )
    assert ast_node_variant["properties"]["variableBind"] == {"type": "null"}
    assert ast_node_variant["properties"]["targetBind"] == {"type": "null"}


def test_structured_rubric_schema_rejects_empty_reference_strings():
    requirement_schema = ai.RUBRIC_BLOCKS_RESPONSE_FORMAT["json_schema"]["schema"]["$defs"][
        "requirement"
    ]
    accumulation_variants = [
        variant
        for variant in requirement_schema["anyOf"]
        if variant["properties"]["type"]["enum"] == ["accumulation"]
    ]

    source_ref_variants = [
        variant for variant in accumulation_variants
        if variant["properties"]["sourceRef"].get("type") == "string"
    ]

    assert source_ref_variants
    assert all(
        variant["properties"]["sourceRef"]["minLength"] == 1
        for variant in source_ref_variants
    )


def test_structured_rubric_schema_requires_a_mandatory_requirement_per_block():
    rubric_schema = ai.RUBRIC_BLOCKS_RESPONSE_FORMAT["json_schema"]["schema"]["$defs"][
        "rubric"
    ]

    assert rubric_schema["properties"]["allOf"]["minItems"] == 1


def test_block_prompt_does_not_teach_a_future_reference():
    messages = ai.build_block_generation_messages(
        "Leia vendas até zero.",
        "total = 0\nvalor = int(input())\nwhile valor != 0:\n    total += valor\n    valor = int(input())\nprint(total)",
        "Repetição",
        'flowchart TD\nA(["Início"])\nB["Somar"]\nC(["Fim"])\nA --> B\nB --> C',
    )

    system_prompt = messages[0]["content"]

    assert '"bindOccurrence":"read_again","parentRef":"sales_loop","afterRef":"sum_step"' not in system_prompt
    assert "IDs Mermaid nunca são nomes de Bind ou Ref" in system_prompt


def test_explanation_messages_ground_each_step_in_problem_and_numbered_reference_code():
    messages = build_explanation_generation_messages(
        "Leia uma nota e informe o dobro.",
        "nota = int(input())\nresultado = nota * 2\nprint(resultado)",
        staged_mermaid_fixture(),
        staged_blocks_fixture(),
    )

    system_prompt = messages[0]["content"]
    user_payload = json.loads(messages[1]["content"])

    assert "Pensamento Computacional" in system_prompt
    assert "resolução do problema" in system_prompt
    assert "sourceStartLine" in system_prompt
    assert "Não retorne pythonSnippet" in system_prompt
    assert "worked examples" in system_prompt
    assert "mesmos dados" in system_prompt
    assert "input() pausa o programa" in system_prompt
    assert "int(...) converte" in system_prompt
    assert "Nunca use apenas 'exemplo ilustrativo'" in system_prompt
    assert "primeira ocorrência de um conceito" in system_prompt
    assert "Simulação didática" in system_prompt
    assert "Não gere terminalExplanation" in system_prompt
    assert user_payload["prompt"] == "Leia uma nota e informe o dobro."
    assert user_payload["numberedReferenceCode"].startswith("1: nota = int(input())")


def test_explanation_generation_uses_strict_schema_with_every_block_id():
    blocks = staged_blocks_fixture()
    payload = {
        "explanations": {
            block["id"]: {
                "summary": "Explicação.",
                "sourceStartLine": 1,
                "sourceEndLine": 1,
                "steps": ["Passo."],
            }
            for block in blocks
        },
    }
    client = FakeClient(json.dumps(payload))
    service = OpenAIAssistantService(api_key="test", model="gpt-4o", client=client)

    assert service.generate_explanations(
        "Leia uma nota.",
        "note = int(input())\nprint(note)",
        staged_mermaid_fixture(),
        blocks,
    ) == payload

    response_format = client.chat.completions.calls[0]["response_format"]
    explanation_schema = response_format["json_schema"]["schema"]["properties"]["explanations"]
    assert response_format["type"] == "json_schema"
    assert response_format["json_schema"]["strict"] is True
    assert explanation_schema["required"] == ["read_note", "calculate_result"]
    assert explanation_schema["additionalProperties"] is False
    schema = response_format["json_schema"]["schema"]
    assert schema["required"] == ["explanations"]
    assert set(schema["properties"]) == {"explanations"}


def test_openai_service_requests_short_block_explanation():
    client = FakeClient("Revise a leitura.")
    service = OpenAIAssistantService(api_key="test", model="gpt-4o", client=client)

    explanation = service.create_block_explanation(
        exercise_fixture(), exercise_fixture()["blocks"][0], "nota = input()", "pending"
    )

    assert explanation == "Revise a leitura."
    assert client.chat.completions.calls[0]["temperature"] == 0.2
    assert client.chat.completions.calls[0]["max_tokens"] == 90


def test_openai_service_wraps_provider_errors_for_block_explanations():
    service = OpenAIAssistantService(api_key="test", model="gpt-4o", client=FailingClient())

    with pytest.raises(RuntimeError):
        service.create_block_explanation(
            exercise_fixture(), exercise_fixture()["blocks"][0], "", "pending"
        )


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


def test_openai_service_regenerates_rubrics_as_json():
    content = json.dumps(
        {
            "blocks": [
                {
                    "id": "read_note",
                    "mermaidNodeId": "B",
                    "label": "Ler nota",
                    "kind": "input",
                    "rubric": {"allOf": [{"type": "call", "name": "input"}], "anyOf": []},
                    "hint": "Leia a nota.",
                }
            ]
        }
    )
    client = FakeClient(content)
    service = OpenAIAssistantService(api_key="test", model="gpt-4o", client=client)

    payload = service.regenerate_rubrics(exercise_fixture())

    assert payload["blocks"][0]["rubric"]["allOf"][0]["name"] == "input"
    call = client.chat.completions.calls[0]
    assert call["model"] == "gpt-4o"
    assert call["response_format"] == ai.RUBRIC_BLOCKS_RESPONSE_FORMAT
    assert call["messages"] == build_rubric_upgrade_messages(exercise_fixture())
    assert call["temperature"] == 0
    assert call["max_tokens"] == 3600
    assert call["extra_body"] == {"prompt_cache_key": "flow-live:blocks:v1"}


def test_openai_service_generates_student_flow_as_json():
    content = json.dumps({"mermaid": "flowchart TD", "nodes": [], "edges": [], "comparison": {}})
    client = FakeClient(content)
    service = OpenAIAssistantService(api_key="test", model="gpt-4o", client=client)

    payload = service.generate_student_flow(exercise_fixture(), "print('aluno')")

    assert payload["mermaid"] == "flowchart TD"
    call = client.chat.completions.calls[0]
    assert call["model"] == "gpt-4o"
    assert call["messages"] == build_student_flow_messages(exercise_fixture(), "print('aluno')")
    assert call["temperature"] == 0.2
    assert call["max_tokens"] == 1800
    assert call["extra_body"] == {"prompt_cache_key": "flow-live:student_flow:v1"}
    assert call["response_format"] == ai.STUDENT_FLOW_RESPONSE_FORMAT
