import copy

import pytest

from flow_live.validation import (
    GeneratedPayloadError,
    assemble_generated_payload,
    canonicalize_ai_block_references,
    extract_terminal_final_answer,
    extract_mermaid_node_ids,
    normalize_generated_blocks,
    normalize_generated_explanations,
    normalize_generated_mermaid,
    normalize_generated_payload,
    normalize_mermaid_node_shapes,
)


def valid_payload():
    return {
        "title": "Dobro de um número",
        "subject": "Entrada e saída",
        "prompt": "Leia um número e mostre o dobro.",
        "referenceCode": "n = int(input())\nprint(n * 2)",
        "mermaid": 'flowchart TD\nA(["Início"])\nB[/"Ler número"/]\nC["Calcular dobro"]\nD[/"Mostrar resultado"/]\nE(["Fim"])\nA --> B\nB --> C\nC --> D\nD --> E',
        "blocks": [
            {
                "id": "read_number",
                "mermaidNodeId": "B",
                "label": "Ler número",
                "kind": "input",
                "rubric": {"allOf": [{"type": "call", "name": "input"}], "anyOf": []},
                "hint": "Leia o valor antes de calcular.",
                "explanation": {
                    "summary": "Lê o número que será usado no cálculo.",
                    "pythonSnippet": "n = int(input())",
                    "sourceLines": [1],
                    "steps": [
                        "Solicita um valor ao usuário.",
                        "Converte o valor para número inteiro.",
                    ],
                },
            },
            {
                "id": "calculate_double",
                "mermaidNodeId": "C",
                "label": "Calcular dobro",
                "kind": "process",
                "rubric": {"allOf": [{"type": "call", "name": "print"}], "anyOf": []},
                "hint": "Use o número lido no cálculo.",
                "explanation": {
                    "summary": "Calcula o dobro do número informado.",
                    "pythonSnippet": "n * 2",
                    "sourceLines": [2],
                    "steps": [
                        "Usa o número que foi lido.",
                        "Multiplica o valor por dois.",
                    ],
                },
            },
            {
                "id": "show_result",
                "mermaidNodeId": "D",
                "label": "Mostrar resultado",
                "kind": "output",
                "rubric": {"allOf": [{"type": "call", "name": "print"}], "anyOf": []},
                "hint": "Mostre o resultado no fim.",
                "explanation": {
                    "summary": "Exibe o dobro calculado.",
                    "pythonSnippet": "print(n * 2)",
                    "sourceLines": [2],
                    "steps": [
                        "Calcula o dobro do número.",
                        "Mostra o valor final.",
                    ],
                },
            },
        ],
        "terminalExplanation": {
            "summary": "Exibe o resultado final calculado.",
            "finalAnswer": "print(n * 2)",
            "sourceLines": [2],
            "steps": [
                "Calcula o dobro do número lido.",
                "Mostra o resultado para o usuário.",
            ],
        },
        "examples": [{"label": "Exemplo", "stdin": "5\n", "expected_stdout": "10\n"}],
    }


def staged_explanations_payload():
    payload = valid_payload()
    return {
        "explanations": [
            {
                "id": block["id"],
                **block["explanation"],
            }
            for block in payload["blocks"]
        ],
        "terminalExplanation": {
            "summary": payload["terminalExplanation"]["summary"],
            "steps": payload["terminalExplanation"]["steps"],
        },
    }


def test_extract_mermaid_node_ids_for_common_shapes():
    mermaid = 'flowchart TD\nA(["Início"])\nB[/"Ler número"/]\nC{"É par?"}\nD["Somar"]\nA --> B\nB --> C\nC --> D'

    assert extract_mermaid_node_ids(mermaid) == {"A", "B", "C", "D"}


def test_extract_mermaid_node_ids_from_inline_edge_declarations():
    mermaid = 'flowchart TD\nA(["Início"]) --> B[/"Ler número"/]\nB --> C["Calcular"]'

    assert extract_mermaid_node_ids(mermaid) == {"A", "B", "C"}


def test_normalize_generated_mermaid_accepts_a_fenced_graph_document():
    mermaid = valid_payload()["mermaid"].replace("flowchart TD", "graph TD", 1)

    normalized = normalize_generated_mermaid({"mermaid": f"```mermaid\n{mermaid}\n```"})

    assert normalized.startswith("flowchart TD\n")
    assert "```" not in normalized


@pytest.mark.parametrize(
    ("declaration", "expected"),
    [
        ('B["Ler temperatura"]', 'B[/"Ler temperatura"/]'),
        ('B(["Receber nota"])', 'B[/"Receber nota"/]'),
        ('B{"Imprimir resultado"}', 'B[/"Imprimir resultado"/]'),
        ('B["Exibir média"]', 'B[/"Exibir média"/]'),
        ('B[/"Calcular média"/]', 'B["Calcular média"]'),
        ('B[/"Adicionar temperatura à lista"/]', 'B["Adicionar temperatura à lista"]'),
        ('B["Há dados de entrada?"]', 'B{"Há dados de entrada?"}'),
        ('B["Leitura concluída?"]', 'B{"Leitura concluída?"}'),
        ('B["Enquanto houver valores"]', 'B{"Enquanto houver valores"}'),
        ('B["Fim"]', 'B(["Fim"])'),
    ],
)
def test_normalize_generated_mermaid_corrects_action_shapes_before_block_generation(declaration, expected):
    mermaid = f'flowchart TD\nA(["Início"])\n{declaration}\nA --> B'
    normalized = normalize_generated_mermaid({"mermaid": mermaid})
    assert normalized == mermaid.replace(declaration, expected)
    assert normalize_generated_mermaid({"mermaid": normalized}) == normalized


def test_shape_normalization_preserves_quoted_brackets_ids_and_edges():
    mermaid = 'flowchart TD\nA["Ler lista [valores]"] --> B["Mostrar A[valor] e caminho C:\\tmp"]'
    assert normalize_generated_mermaid({"mermaid": mermaid}) == (
        'flowchart TD\nA[/"Ler lista [valores]"/] --> B[/"Mostrar A[valor] e caminho C:\\tmp"/]'
    )


def test_shape_normalization_uses_block_kind_for_ambiguous_labels():
    mermaid = 'flowchart TD\nA["Resultado"]\nB[/"Atualização"/]\nC["Condição"]\nA --> B\nB --> C'
    blocks = [
        {"mermaidNodeId": "A", "kind": "output"},
        {"mermaidNodeId": "B", "kind": "process"},
        {"mermaidNodeId": "C", "kind": "decision"},
    ]
    assert normalize_mermaid_node_shapes(mermaid, blocks) == (
        'flowchart TD\nA[/"Resultado"/]\nB["Atualização"]\nC{"Condição"}\nA --> B\nB --> C'
    )


@pytest.mark.parametrize("action", ["Armazenar resultado no arquivo", "Armazenar lista no arquivo", "Adicionar lista ao arquivo"])
def test_shape_normalization_preserves_external_storage_and_explicit_kinds(action):
    mermaid = f'flowchart TD\nA[/"{action}"/]\nB["Atualizar relatório"]\nA --> B'
    assert normalize_generated_mermaid({"mermaid": mermaid}) == mermaid
    blocks = [
        {"mermaidNodeId": "A", "kind": "output"},
        {"mermaidNodeId": "B", "kind": "output"},
    ]
    assert normalize_mermaid_node_shapes(mermaid, blocks) == mermaid.replace(
        'B["Atualizar relatório"]', 'B[/"Atualizar relatório"/]'
    )


def test_shape_normalization_keeps_printed_questions_as_output():
    mermaid = "flowchart TD\nA[\"Mostrar a pergunta 'Continuar?'\"]"
    assert normalize_generated_mermaid({"mermaid": mermaid}) == (
        "flowchart TD\nA[/\"Mostrar a pergunta 'Continuar?'\"/]"
    )


def test_normalize_generated_mermaid_rejects_a_flowchart_prefix_that_is_not_the_keyword():
    mermaid = valid_payload()["mermaid"].replace("flowchart TD", "flowcharting TD", 1)

    with pytest.raises(GeneratedPayloadError, match="mermaid must start with flowchart"):
        normalize_generated_mermaid({"mermaid": mermaid})


def test_normalize_generated_blocks_requires_exact_nonterminal_mermaid_coverage():
    payload = valid_payload()

    blocks = normalize_generated_blocks({"blocks": payload["blocks"]}, payload["mermaid"])

    assert [block["mermaidNodeId"] for block in blocks] == ["B", "C", "D"]
    assert all("explanation" not in block for block in blocks)


@pytest.mark.parametrize(
    ("mutate", "error"),
    [
        (
            lambda blocks: blocks.__setitem__(0, {**blocks[0], "label": "Ler outra coisa"}),
            "must match its Mermaid node label",
        ),
        (
            lambda blocks: blocks.__setitem__(1, {**blocks[1], "kind": "decision"}),
            "is incompatible with Mermaid node C",
        ),
    ],
)
def test_normalize_generated_blocks_rejects_non_authoritative_label_and_kind(mutate, error):
    payload = valid_payload()
    blocks = copy.deepcopy(payload["blocks"])
    mutate(blocks)

    with pytest.raises(GeneratedPayloadError, match=error):
        normalize_generated_blocks({"blocks": blocks}, payload["mermaid"])


@pytest.mark.parametrize(
    ("mutate", "error"),
    [
        (lambda blocks: blocks.pop(), "missing blocks for Mermaid node ids: D"),
        (
            lambda blocks: blocks.append(
                {
                    **blocks[-1],
                    "id": "extra",
                    "mermaidNodeId": "Z",
                }
            ),
            "mermaidNodeId Z does not exist in mermaid",
        ),
        (
            lambda blocks: blocks.__setitem__(0, {**blocks[0], "mermaidNodeId": "A"}),
            "cannot reference a start or end node",
        ),
        (
            lambda blocks: blocks.__setitem__(
                0,
                {
                    **blocks[0],
                    "rubric": {
                        "allOf": [{"type": "call", "name": "input", "afterRef": "future"}],
                        "anyOf": [],
                    },
                },
            ),
            "reference future must be declared before use",
        ),
    ],
)
def test_normalize_generated_blocks_rejects_invalid_staged_coverage_and_references(mutate, error):
    payload = valid_payload()
    blocks = copy.deepcopy(payload["blocks"])
    mutate(blocks)

    with pytest.raises(GeneratedPayloadError, match=error):
        normalize_generated_blocks({"blocks": blocks}, payload["mermaid"])


def test_canonicalize_ai_block_references_turns_first_value_refs_into_bindings():
    payload = valid_payload()
    blocks = copy.deepcopy(payload["blocks"])
    blocks[0]["rubric"] = {
        "allOf": [
            {"type": "call", "name": "input", "targetRef": "notas"},
        ],
        "anyOf": [],
    }

    canonical = canonicalize_ai_block_references({"blocks": blocks})

    assert canonical["blocks"][0]["rubric"]["allOf"] == [
        {"type": "call", "name": "input", "targetBind": "notas"},
    ]
    normalize_generated_blocks(canonical, payload["mermaid"])


def test_canonicalize_ai_block_references_pairs_comparison_with_local_owner():
    payload = valid_payload()
    blocks = copy.deepcopy(payload["blocks"])
    blocks[1]["rubric"] = {
        "allOf": [
            {"type": "ast_node", "node": "If", "bindNode": "decision_node"},
            {
                "type": "comparison",
                "name": "==",
                "constant": 2,
                "variableBind": "value",
                "ownerRef": "D",
            },
        ],
        "anyOf": [],
    }

    canonical = canonicalize_ai_block_references({"blocks": blocks})

    assert canonical["blocks"][1]["rubric"]["allOf"][1]["ownerRef"] == "decision_node"
    normalize_generated_blocks(canonical, payload["mermaid"])


def test_canonicalize_ai_block_references_pairs_an_invalid_owner_before_its_node():
    payload = valid_payload()
    blocks = copy.deepcopy(payload["blocks"])
    blocks[1]["rubric"] = {
        "allOf": [
            {
                "type": "comparison",
                "name": "==",
                "constant": 2,
                "variableBind": "value",
                "ownerRef": ".",
            },
            {"type": "ast_node", "node": "If", "bindNode": "decision_node"},
        ],
        "anyOf": [],
    }

    canonical = canonicalize_ai_block_references({"blocks": blocks})

    assert canonical["blocks"][1]["rubric"]["allOf"][0]["type"] == "ast_node"
    assert canonical["blocks"][1]["rubric"]["allOf"][1]["ownerRef"] == "decision_node"
    normalize_generated_blocks(canonical, payload["mermaid"])


def test_canonicalize_ai_block_references_removes_only_unbound_optional_relations():
    payload = valid_payload()
    blocks = copy.deepcopy(payload["blocks"])
    blocks[0]["rubric"] = {
        "allOf": [
            {
                "type": "call",
                "name": "input",
                "targetBind": "value",
                "afterRef": "depois_intervalo",
            },
        ],
        "anyOf": [],
    }

    canonical = canonicalize_ai_block_references({"blocks": blocks})

    assert canonical["blocks"][0]["rubric"]["allOf"] == [
        {"type": "call", "name": "input", "targetBind": "value"},
    ]
    normalize_generated_blocks(canonical, payload["mermaid"])


def test_normalize_generated_explanations_ignores_ai_terminal_and_uses_complete_code():
    payload = valid_payload()
    blocks = normalize_generated_blocks({"blocks": payload["blocks"]}, payload["mermaid"])
    explanations = staged_explanations_payload()
    explanations["terminalExplanation"]["finalAnswer"] = "modelo inventado"

    normalized = normalize_generated_explanations(explanations, blocks, payload["referenceCode"])

    assert normalized["terminalExplanation"]["finalAnswer"] == payload["referenceCode"]
    assert normalized["terminalExplanation"]["sourceLines"] == [1, 2]
    assert normalized["terminalExplanation"]["summary"] != explanations["terminalExplanation"]["summary"]
    explanations.pop("terminalExplanation")
    assert normalize_generated_explanations(explanations, blocks, payload["referenceCode"]) == normalized


def test_terminal_explanation_falls_back_to_complete_reference_code_without_final_print():
    reference_code = "def dobro(valor):\n    return valor * 2"

    final_answer, source_lines = extract_terminal_final_answer(reference_code)

    assert final_answer == reference_code
    assert source_lines == [1, 2]


def test_normalize_generated_explanations_requires_an_entry_for_each_finalized_block():
    payload = valid_payload()
    blocks = normalize_generated_blocks({"blocks": payload["blocks"]}, payload["mermaid"])
    explanations = staged_explanations_payload()
    explanations["explanations"].pop()

    with pytest.raises(GeneratedPayloadError, match="missing explanations for block ids: show_result"):
        normalize_generated_explanations(explanations, blocks, payload["referenceCode"])


def test_normalize_generated_explanations_accepts_concise_single_step_explanations():
    payload = valid_payload()
    blocks = normalize_generated_blocks({"blocks": payload["blocks"]}, payload["mermaid"])
    explanations = staged_explanations_payload()
    explanations["explanations"][0]["steps"] = ["Lê e converte o valor informado."]
    explanations["terminalExplanation"]["steps"] = ["Exibe o resultado final."]

    normalized = normalize_generated_explanations(explanations, blocks, payload["referenceCode"])

    assert normalized["explanations"][0]["steps"] == ["Lê e converte o valor informado."]
    assert len(normalized["terminalExplanation"]["steps"]) == 1
    assert normalized["terminalExplanation"]["finalAnswer"] == payload["referenceCode"]


def test_normalize_generated_explanations_derives_exact_snippet_from_line_range():
    payload = valid_payload()
    blocks = normalize_generated_blocks({"blocks": payload["blocks"]}, payload["mermaid"])
    generated = {
        "explanations": {
            "read_number": {
                "summary": "Obtém o dado necessário para resolver o problema.",
                "sourceStartLine": 1,
                "sourceEndLine": 1,
                "steps": ["Recebe o valor e o prepara para os próximos passos."],
            },
            "calculate_double": {
                "summary": "Transforma o valor conforme o objetivo do enunciado.",
                "sourceStartLine": 2,
                "sourceEndLine": 2,
                "steps": ["Usa o valor lido para calcular o resultado solicitado."],
            },
            "show_result": {
                "summary": "Comunica ao usuário a resposta calculada.",
                "sourceStartLine": 2,
                "sourceEndLine": 2,
                "steps": ["Apresenta o resultado final do problema."],
            },
        },
        "terminalExplanation": {
            "summary": "Conclui a resolução depois de produzir a resposta.",
            "steps": ["Encerra o fluxo após a saída final."],
        },
    }

    normalized = normalize_generated_explanations(generated, blocks, payload["referenceCode"])

    assert normalized["explanations"][0]["pythonSnippet"] == "n = int(input())"
    assert normalized["explanations"][0]["sourceLines"] == [1]
    assert normalized["explanations"][1]["pythonSnippet"] == "print(n * 2)"


def test_explanation_source_range_trims_blank_boundaries_before_building_snippet():
    payload = valid_payload()
    blocks = normalize_generated_blocks({"blocks": payload["blocks"]}, payload["mermaid"])
    generated = {
        "explanations": {
            block["id"]: {
                "summary": "Relaciona o passo ao código que resolve o problema.",
                "sourceStartLine": 1,
                "sourceEndLine": 2,
                "steps": ["Explica o papel do passo na solução."],
            }
            for block in blocks
        },
        "terminalExplanation": {"summary": "Conclui.", "steps": ["Finaliza."]},
    }
    reference_code = "\nprint('resultado')"

    normalized = normalize_generated_explanations(generated, blocks, reference_code)

    assert normalized["explanations"][0]["pythonSnippet"] == "print('resultado')"
    assert normalized["explanations"][0]["sourceLines"] == [2]


def test_explanation_source_range_uses_nearest_code_when_model_points_to_a_blank_line():
    payload = valid_payload()
    blocks = normalize_generated_blocks({"blocks": payload["blocks"]}, payload["mermaid"])
    generated = {
        "explanations": {
            block["id"]: {
                "summary": "Relaciona o passo ao código que resolve o problema.",
                "sourceStartLine": 2,
                "sourceEndLine": 2,
                "steps": ["Explica o papel do passo na solução."],
            }
            for block in blocks
        },
        "terminalExplanation": {"summary": "Conclui.", "steps": ["Finaliza."]},
    }
    reference_code = "entrada = input()\n\nprint(entrada)"

    normalized = normalize_generated_explanations(generated, blocks, reference_code)

    assert normalized["explanations"][0]["pythonSnippet"] == "entrada = input()"
    assert normalized["explanations"][0]["sourceLines"] == [1]


@pytest.mark.parametrize(
    ("start", "end", "message"),
    [
        (2, 1, "sourceStartLine must not be after sourceEndLine"),
        (0, 1, "source line range is outside referenceCode"),
        (1, 9, "source line range is outside referenceCode"),
    ],
)
def test_explanation_source_ranges_are_rejected_instead_of_repaired(start, end, message):
    payload = valid_payload()
    blocks = normalize_generated_blocks({"blocks": payload["blocks"]}, payload["mermaid"])
    generated = {
        "explanations": {
            block["id"]: {
                "summary": "Explica o papel do passo.",
                "sourceStartLine": start,
                "sourceEndLine": end,
                "steps": ["Relaciona o passo ao problema."],
            }
            for block in blocks
        },
        "terminalExplanation": {"summary": "Conclui.", "steps": ["Finaliza."]},
    }

    with pytest.raises(GeneratedPayloadError, match=message):
        normalize_generated_explanations(generated, blocks, payload["referenceCode"])


def test_normalize_generated_mermaid_ignores_node_like_text_inside_quoted_labels():
    mermaid = (
        'flowchart TD\nA(["Início"])\n'
        'B[/"Ler comentário (sim ou não) e nota (1 a 5)"/]\n'
        'C["Processar valor principal (sem nó extra)"]\nD(["Fim"])\n'
        'A --> B\nB --> C\nC --> D'
    )

    normalized = normalize_generated_mermaid({"mermaid": mermaid})

    assert extract_mermaid_node_ids(normalized) == {"A", "B", "C", "D"}


def test_assemble_generated_payload_remains_compatible_with_legacy_normalization():
    payload = valid_payload()
    mermaid = normalize_generated_mermaid({"mermaid": payload["mermaid"]})
    blocks = normalize_generated_blocks({"blocks": payload["blocks"]}, mermaid)
    explanations = normalize_generated_explanations(
        staged_explanations_payload(),
        blocks,
        payload["referenceCode"],
    )

    assembled = assemble_generated_payload(
        payload["prompt"],
        payload["referenceCode"],
        mermaid,
        blocks,
        explanations,
    )

    assert assembled["mermaid"] == normalize_generated_payload(
        assembled,
        payload["prompt"],
        payload["referenceCode"],
    )["mermaid"]
    assert assembled["terminalExplanation"]["finalAnswer"] == payload["referenceCode"]


def test_normalize_generated_payload_keeps_valid_payload():
    normalized = normalize_generated_payload(valid_payload(), fallback_prompt="Prompt original", fallback_code="print(1)")

    assert normalized["title"] == "Dobro de um número"
    assert normalized["blocks"][0]["mermaidNodeId"] == "B"
    assert normalized["blocks"][0]["explanation"]["pythonSnippet"] == "n = int(input())"
    assert normalized["terminalExplanation"]["finalAnswer"] == valid_payload()["referenceCode"]
    assert normalized["examples"][0]["expected_stdout"] == "10\n"


def test_normalize_accepts_equivalent_mermaid_graph_header_and_code_fence():
    payload = valid_payload()
    payload["mermaid"] = f"```mermaid\n{payload['mermaid'].replace('flowchart TD', 'graph TD', 1)}\n```"

    normalized = normalize_generated_payload(payload, fallback_prompt="Prompt original", fallback_code="print(1)")

    assert normalized["mermaid"].startswith("flowchart TD\n")
    assert "```" not in normalized["mermaid"]


def test_normalize_maps_comparison_owner_alias_to_owner_reference():
    payload = valid_payload()
    payload["blocks"][1]["rubric"] = {
        "allOf": [
            {"type": "ast_node", "node": "If", "bindNode": "decision"},
            {
                "type": "comparison",
                "name": "!=",
                "constant": 0,
                "variableBind": "number",
                "owner": "decision",
            },
        ],
        "anyOf": [],
    }

    normalized = normalize_generated_payload(payload, fallback_prompt="Prompt original", fallback_code="print(1)")

    assert normalized["blocks"][1]["rubric"]["allOf"][1]["ownerRef"] == "decision"


def test_normalize_rejects_block_explanation_snippet_not_in_reference_code():
    payload = valid_payload()
    payload["blocks"][0]["explanation"]["pythonSnippet"] = "resultado = n * 2"

    with pytest.raises(GeneratedPayloadError, match="pythonSnippet"):
        normalize_generated_payload(payload, fallback_prompt="Prompt original", fallback_code="print(1)")


def test_normalize_builds_a_local_terminal_explanation():
    normalized = normalize_generated_payload(
        valid_payload(),
        fallback_prompt="Prompt original",
        fallback_code="print(1)",
    )

    assert normalized["terminalExplanation"] == {
        "summary": "Fim do percurso. Veja a resolução completa no código gabarito abaixo.",
        "finalAnswer": valid_payload()["referenceCode"],
        "sourceLines": [1, 2],
        "steps": [
            "Relacione os passos estudados no fluxograma com a sequência completa da solução.",
        ],
    }


def test_normalize_derives_terminal_answer_when_ai_omits_the_final_output_statement():
    payload = valid_payload()
    payload["terminalExplanation"]["finalAnswer"] = "n * 2"

    normalized = normalize_generated_payload(payload, fallback_prompt="Prompt original", fallback_code="print(1)")
    assert normalized["terminalExplanation"]["finalAnswer"] == payload["referenceCode"]


def test_normalize_terminal_answer_includes_inputs_and_multiple_outputs():
    payload = valid_payload()
    payload["referenceCode"] = "n = int(input())\nprint('Total: ', end='')\nprint(n * 2)"
    for block in payload["blocks"][1:]:
        block["explanation"]["sourceLines"] = [3]
    payload["terminalExplanation"]["finalAnswer"] = "print(n * 2)"
    payload["terminalExplanation"]["sourceLines"] = [3]

    normalized = normalize_generated_payload(payload, fallback_prompt="Prompt original", fallback_code="print(1)")
    assert normalized["terminalExplanation"]["finalAnswer"] == payload["referenceCode"]


def test_extract_terminal_answer_keeps_the_complete_program_with_conditional_outputs():
    source = (
        "nota = int(input())\n"
        "if nota >= 7:\n"
        "    print('Aprovado')\n"
        "else:\n"
        "    print('Reprovado')"
    )

    answer, source_lines = extract_terminal_final_answer(source)

    assert answer == source
    assert source_lines == [1, 2, 3, 4, 5]


def test_normalize_rejects_canonical_payload_missing_a_nonterminal_mermaid_node():
    payload = valid_payload()
    payload["blocks"] = [block for block in payload["blocks"] if block["mermaidNodeId"] != "C"]

    with pytest.raises(GeneratedPayloadError, match="missing canonical block"):
        normalize_generated_payload(payload, fallback_prompt="Prompt original", fallback_code="print(1)")


def test_normalize_rejects_canonical_payload_with_an_undeclared_edge_endpoint():
    payload = valid_payload()
    payload["mermaid"] = (
        'flowchart TD\n'
        'A(["Início"])\n'
        'B[/"Ler número"/]\n'
        'E(["Fim"])\n'
        'A --> B\n'
        'B --> C\n'
        'C --> E'
    )
    payload["blocks"] = [payload["blocks"][0]]

    with pytest.raises(GeneratedPayloadError, match="every Mermaid node must have a declaration: C"):
        normalize_generated_payload(payload, fallback_prompt="Prompt original", fallback_code="print(1)")


def test_normalize_keeps_legacy_payload_without_canonical_explanations():
    payload = valid_payload()
    payload.pop("terminalExplanation")
    for block in payload["blocks"]:
        block.pop("explanation")

    normalized = normalize_generated_payload(payload, fallback_prompt="Prompt original", fallback_code="print(1)")

    assert "terminalExplanation" not in normalized
    assert all("explanation" not in block for block in normalized["blocks"])


def test_normalize_generated_payload_coerces_input_and_output_nodes_to_parallelograms():
    payload = valid_payload()
    payload["mermaid"] = (
        'flowchart TD\n'
        'A(["Início"])\n'
        'B["Ler número"]\n'
        'C["Calcular dobro"]\n'
        'D["Mostrar resultado"]\n'
        'E(["Fim"])\n'
        'A --> B\n'
        'B --> C\n'
        'C --> D\n'
        'D --> E'
    )
    normalized = normalize_generated_payload(payload, fallback_prompt="Prompt original", fallback_code="print(1)")

    assert 'B[/"Ler número"/]' in normalized["mermaid"]
    assert 'D[/"Mostrar resultado"/]' in normalized["mermaid"]
    assert 'C["Calcular dobro"]' in normalized["mermaid"]


def test_normalize_rejects_missing_block_node():
    payload = valid_payload()
    payload["blocks"][0]["mermaidNodeId"] = "Z"

    with pytest.raises(GeneratedPayloadError, match="mermaidNodeId"):
        normalize_generated_payload(payload, fallback_prompt="Prompt original", fallback_code="print(1)")


@pytest.mark.parametrize(
    ("mermaid", "terminal_node_id"),
    [
        ('flowchart TD\nA(["Início"])\nB["Processar"]\nA --> B', "A"),
        ('flowchart TD\nA["Início"]\nB["Processar"]\nA --> B', "A"),
        ('flowchart TD\nA(["Preparação"])\nB["Processar"]\nA --> B', "A"),
        ('flowchart TD\nA["Processar"]\nB(["Fim"])\nA --> B', "B"),
    ],
)
def test_normalize_rejects_blocks_targeting_terminal_nodes(mermaid, terminal_node_id):
    payload = valid_payload()
    payload["mermaid"] = mermaid
    payload["blocks"][0]["mermaidNodeId"] = terminal_node_id

    with pytest.raises(GeneratedPayloadError, match="start or end"):
        normalize_generated_payload(payload, fallback_prompt="Prompt original", fallback_code="print(1)")


@pytest.mark.parametrize(
    "duplicate_declarations",
    [
        'A["Processar"]\nA(["Fim"])',
        'A(["Fim"])\nA["Processar"]',
    ],
)
def test_normalize_rejects_duplicate_mermaid_node_ids_in_any_shape_order(duplicate_declarations):
    payload = valid_payload()
    payload["mermaid"] = f"flowchart TD\n{duplicate_declarations}"
    payload["blocks"][0]["mermaidNodeId"] = "A"

    with pytest.raises(GeneratedPayloadError, match="duplicate Mermaid node id: A"):
        normalize_generated_payload(payload, fallback_prompt="Prompt original", fallback_code="print(1)")


def test_normalize_rejects_duplicate_block_ids():
    payload = valid_payload()
    payload["blocks"].append(dict(payload["blocks"][0]))

    with pytest.raises(GeneratedPayloadError, match="duplicate"):
        normalize_generated_payload(payload, fallback_prompt="Prompt original", fallback_code="print(1)")


def test_normalize_uses_fallbacks_for_whitespace_only_top_level_fields():
    payload = valid_payload()
    payload["title"] = "   "
    payload["subject"] = "\n\t"
    payload["prompt"] = "   "
    payload["referenceCode"] = "\n  "
    for block in payload["blocks"]:
        block["explanation"]["pythonSnippet"] = "print(1)"
        block["explanation"]["sourceLines"] = [1]
    payload["terminalExplanation"]["finalAnswer"] = "print(1)"
    payload["terminalExplanation"]["sourceLines"] = [1]

    normalized = normalize_generated_payload(payload, fallback_prompt="Prompt original", fallback_code="print(1)")

    assert normalized["title"] == "Exercício sem título"
    assert normalized["subject"] == "Sem assunto"
    assert normalized["prompt"] == "Prompt original"
    assert normalized["referenceCode"] == "print(1)"


def test_normalize_accepts_expected_stdout_camel_case_alias():
    payload = valid_payload()
    payload["examples"] = [{"label": "Exemplo", "stdin": "5\n", "expectedStdout": "10\n"}]

    normalized = normalize_generated_payload(payload, fallback_prompt="Prompt original", fallback_code="print(1)")

    assert normalized["examples"][0]["expected_stdout"] == "10\n"


def test_normalize_rejects_non_list_examples_when_present():
    payload = valid_payload()
    payload["examples"] = {"label": "Exemplo"}

    with pytest.raises(GeneratedPayloadError, match="examples"):
        normalize_generated_payload(payload, fallback_prompt="Prompt original", fallback_code="print(1)")


def test_normalize_keeps_valid_structural_rubric():
    payload = valid_payload()
    payload["blocks"][0]["rubric"] = {
        "allOf": [
            {"type": "call", "name": "input", "targetBind": "number"},
            {"type": "assignment", "targetRef": "number"},
        ],
        "anyOf": [],
    }

    normalized = normalize_generated_payload(payload, "Prompt", "n = int(input())")

    assert normalized["blocks"][0]["rubric"] == payload["blocks"][0]["rubric"]


@pytest.mark.parametrize(
    "requirement",
    [
        {"type": "assignment", "targetBind": "items"},
        {"type": "assignment", "constant": 0},
        {"type": "accumulation", "targetBind": "total"},
    ],
)
def test_normalize_keeps_meaningful_assignment_and_accumulation_rubrics(requirement):
    payload = valid_payload()
    payload["blocks"][0]["rubric"] = {"allOf": [requirement], "anyOf": []}

    normalized = normalize_generated_payload(payload, "Prompt", "items = []")

    assert normalized["blocks"][0]["rubric"]["allOf"] == [requirement]


def test_normalize_rejects_accepted_evidence_in_generated_payloads():
    payload = valid_payload()
    payload["blocks"][0]["rubric"] = {
        "acceptedEvidence": [{"type": "call", "name": "input"}]
    }

    with pytest.raises(GeneratedPayloadError, match="legacy rubric requires regeneration"):
        normalize_generated_payload(payload, "Prompt", "n = int(input())")


def test_normalize_rejects_unknown_requirement_fields():
    payload = valid_payload()
    payload["blocks"][0]["rubric"] = {
        "allOf": [{"type": "comparison", "name": "!=", "approximate": True}],
        "anyOf": [],
    }

    with pytest.raises(GeneratedPayloadError, match="unknown rubric field: approximate"):
        normalize_generated_payload(payload, "Prompt", "while n != 0: pass")


def test_normalize_rejects_unbound_comparison_requirement():
    payload = valid_payload()
    payload["blocks"][0]["rubric"] = {
        "allOf": [{"type": "comparison", "name": "!="}],
        "anyOf": [],
    }

    with pytest.raises(GeneratedPayloadError, match="comparison must bind a variable, constant, and owner"):
        normalize_generated_payload(payload, "Prompt", "while n != 0: pass")


def test_normalize_discards_nullable_structured_output_fields():
    mermaid = 'flowchart TD\nA(["Início"])\nB[/"Ler número"/]\nC(["Fim"])\nA --> B\nB --> C'
    generated = {
        "blocks": [
            {
                "id": "read_number",
                "mermaidNodeId": "B",
                "label": "Ler número",
                "kind": "input",
                "rubric": {
                    "allOf": [
                        {
                            "type": "call",
                            "name": "input",
                            "node": None,
                            "constant": None,
                            "targetBind": None,
                            "targetRef": None,
                            "insideRef": None,
                        }
                    ],
                    "anyOf": [],
                },
                "hint": "Leia o valor informado.",
            }
        ]
    }

    normalized = normalize_generated_blocks(generated, mermaid)

    assert normalized[0]["rubric"]["allOf"] == [{"type": "call", "name": "input"}]


def test_normalize_rejects_rubric_reference_declared_later_or_never_declared():
    payload = valid_payload()
    payload["blocks"].append(
        {
            "id": "loop",
            "mermaidNodeId": "C",
            "label": "Repetir",
            "kind": "loop",
            "rubric": {
                "allOf": [{"type": "ast_node", "node": "While", "bindNode": "sales_loop"}],
                "anyOf": [],
            },
            "hint": "Repita a leitura.",
            "explanation": {
                "summary": "Repete a operação enquanto a condição for verdadeira.",
                "pythonSnippet": "n = int(input())",
                "sourceLines": [1],
                "steps": [
                    "Verifica a condição do ciclo.",
                    "Repete as instruções necessárias.",
                ],
            },
        }
    )
    payload["blocks"][0]["rubric"] = {
        "allOf": [{"type": "call", "name": "input", "afterRef": "sales_loop"}],
        "anyOf": [],
    }

    with pytest.raises(GeneratedPayloadError, match="reference sales_loop must be declared before use"):
        normalize_generated_payload(payload, "Prompt", "while n != 0: pass")


@pytest.mark.parametrize(
    ("rubric", "error"),
    [
        ({"allOf": {"type": "call", "name": "input"}, "anyOf": []}, "rubric.allOf must be a list"),
        ({"allOf": [], "anyOf": {"allOf": []}}, "rubric.anyOf must be a list"),
        ({"allOf": [], "anyOf": [{"allOf": []}]}, "must contain requirements"),
    ],
)
def test_normalize_rejects_malformed_structural_requirement_groups(rubric, error):
    payload = valid_payload()
    payload["blocks"][0]["rubric"] = rubric

    with pytest.raises(GeneratedPayloadError, match=error):
        normalize_generated_payload(payload, "Prompt", "n = int(input())")


def test_normalize_rejects_empty_structural_rubric():
    payload = valid_payload()
    payload["blocks"][0]["rubric"] = {"allOf": [], "anyOf": []}

    with pytest.raises(GeneratedPayloadError, match="rubric must contain structural requirements"):
        normalize_generated_payload(payload, "Prompt", "n = int(input())")


@pytest.mark.parametrize(
    "requirement",
    [
        {"type": "ast_node", "node": 0},
        {"type": "comparison", "name": []},
        {"type": "output_text", "value": {}},
    ],
)
def test_normalize_rejects_non_string_required_requirement_fields(requirement):
    payload = valid_payload()
    payload["blocks"][0]["rubric"] = {"allOf": [requirement], "anyOf": []}

    with pytest.raises(GeneratedPayloadError, match="must be a non-empty string"):
        normalize_generated_payload(payload, "Prompt", "n = int(input())")


@pytest.mark.parametrize("requirement_type", ["assignment", "accumulation"])
def test_normalize_rejects_requirements_without_meaningful_selectors(requirement_type):
    payload = valid_payload()
    payload["blocks"][0]["rubric"] = {
        "allOf": [{"type": requirement_type}],
        "anyOf": [],
    }

    with pytest.raises(GeneratedPayloadError, match="must contain at least one selector"):
        normalize_generated_payload(payload, "Prompt", "total = 0")


@pytest.mark.parametrize(
    "requirement",
    [
        {"type": "assignment", "targetBind": ""},
        {"type": "assignment", "targetRef": []},
        {"type": "assignment", "insideRef": {}},
        {"type": "accumulation", "targetBind": " "},
        {"type": "accumulation", "targetRef": []},
        {"type": "accumulation", "sourceBind": {}},
        {"type": "accumulation", "sourceRef": 1},
        {"type": "accumulation", "insideRef": False},
        {"type": "accumulation", "form": None},
    ],
)
def test_normalize_rejects_invalid_assignment_and_accumulation_string_selectors(requirement):
    payload = valid_payload()
    payload["blocks"][0]["rubric"] = {"allOf": [requirement], "anyOf": []}

    with pytest.raises(
        GeneratedPayloadError,
        match="must be a non-empty string|must contain at least one selector",
    ):
        normalize_generated_payload(payload, "Prompt", "total = 0")


@pytest.mark.parametrize("constant", [[], {}])
def test_normalize_rejects_non_scalar_assignment_constants(constant):
    payload = valid_payload()
    payload["blocks"][0]["rubric"] = {
        "allOf": [{"type": "assignment", "constant": constant}],
        "anyOf": [],
    }

    with pytest.raises(GeneratedPayloadError, match="constant must be a scalar JSON value"):
        normalize_generated_payload(payload, "Prompt", "total = 0")


def test_normalize_accepts_the_enumerated_occurrence_order_and_scope_contract():
    payload = valid_payload()
    payload["blocks"][0]["rubric"] = {
        "allOf": [
            {
                "type": "call",
                "name": "input",
                "targetBind": "sale",
                "bindOccurrence": "first_read",
            },
            {
                "type": "ast_node",
                "node": "While",
                "bindNode": "sales_loop",
                "afterRef": "first_read",
            },
            {
                "type": "comparison",
                "name": "!=",
                "constant": 0,
                "variableBind": "sale",
                "ownerRef": "sales_loop",
            },
            {
                "type": "assignment",
                "targetBind": "total",
                "constant": 0,
                "bindOccurrence": "total_init",
                "beforeRef": "sales_loop",
                "outsideRef": "sales_loop",
            },
            {
                "type": "accumulation",
                "targetRef": "total",
                "sourceRef": "sale",
                "operator": "+=",
                "form": "augmented",
                "bindOccurrence": "sum_step",
                "parentRef": "sales_loop",
            },
            {
                "type": "call",
                "name": "input",
                "targetRef": "sale",
                "parentRef": "sales_loop",
                "afterRef": "sum_step",
            },
        ],
        "anyOf": [
            {
                "allOf": [
                    {
                        "type": "output_text",
                        "value": "Total",
                    }
                ]
            },
            {
                "allOf": [
                    {
                        "type": "output_text",
                        "value": "Soma",
                    }
                ]
            },
        ],
    }

    normalized = normalize_generated_payload(payload, "Prompt", "while sale != 0: pass")

    assert normalized["blocks"][0]["rubric"] == payload["blocks"][0]["rubric"]


@pytest.mark.parametrize(
    ("requirement", "error"),
    [
        ({"type": "ast_node", "node": "Pass"}, "unsupported ast_node node"),
        ({"type": "comparison", "name": "is"}, "unsupported comparison operator"),
        ({"type": "operator", "name": "**"}, "unsupported operator"),
        (
            {"type": "accumulation", "form": "subtraction", "targetBind": "total"},
            "unsupported accumulation form",
        ),
        (
            {
                "type": "accumulation",
                "form": "self_add",
                "operator": "-=",
                "targetBind": "total",
            },
            r"self_add requires the \+ operator",
        ),
        ({"type": "call", "name": "input", "role": "update"}, "unknown rubric field: role"),
    ],
)
def test_normalize_rejects_values_the_extractor_contract_cannot_emit(requirement, error):
    payload = valid_payload()
    payload["blocks"][0]["rubric"] = {"allOf": [requirement], "anyOf": []}

    with pytest.raises(GeneratedPayloadError, match=error):
        normalize_generated_payload(payload, "Prompt", "pass")


@pytest.mark.parametrize(
    ("operator", "form"),
    [
        ("+", "self_add"),
        ("+=", "augmented"),
        ("+ ", "self_add"),
        (" +=", "augmented"),
    ],
)
def test_normalize_canonicalizes_accumulation_form_from_operator(operator, form):
    payload = valid_payload()
    payload["blocks"][0]["rubric"] = {
        "allOf": [
            {
                "type": "accumulation",
                "targetBind": "total",
                "operator": operator,
                "form": "augmented" if operator.strip() == "+" else "self_add",
            }
        ],
        "anyOf": [],
    }

    normalized = normalize_generated_payload(payload, "Prompt", "pass")

    assert normalized["blocks"][0]["rubric"]["allOf"][0]["form"] == form


def test_normalize_generated_mermaid_rejects_undeclared_edge_endpoints():
    mermaid = 'flowchart TD\nA(["Início"])\nA --> principal'

    with pytest.raises(GeneratedPayloadError, match="every Mermaid node must have a declaration: principal"):
        normalize_generated_mermaid({"mermaid": mermaid})


@pytest.mark.parametrize(
    "requirement",
    [
        {"type": "comparison", "name": "!=", "variableBind": []},
        {"type": "call", "name": "input", "targetRef": False},
        {"type": "output_text", "value": "Total", "afterRef": {}},
        {"type": "assignment", "targetBind": "total", "bindOccurrence": " "},
    ],
)
def test_normalize_rejects_malformed_binding_fields_symmetrically(requirement):
    payload = valid_payload()
    payload["blocks"][0]["rubric"] = {"allOf": [requirement], "anyOf": []}

    with pytest.raises(GeneratedPayloadError, match="must be a non-empty string"):
        normalize_generated_payload(payload, "Prompt", "pass")


def test_normalize_rejects_non_scalar_comparison_constants():
    payload = valid_payload()
    payload["blocks"][0]["rubric"] = {
        "allOf": [{"type": "comparison", "name": "!=", "constant": []}],
        "anyOf": [],
    }

    with pytest.raises(GeneratedPayloadError, match="constant must be a scalar JSON value"):
        normalize_generated_payload(payload, "Prompt", "while value != 0: pass")


@pytest.mark.parametrize("requirement_type", ["assignment", "accumulation"])
def test_normalize_rejects_scope_only_selectorless_requirements(requirement_type):
    payload = valid_payload()
    payload["blocks"][0]["rubric"] = {
        "allOf": [{"type": requirement_type, "insideRef": "loop"}],
        "anyOf": [],
    }

    with pytest.raises(GeneratedPayloadError, match="must contain at least one selector"):
        normalize_generated_payload(payload, "Prompt", "pass")
