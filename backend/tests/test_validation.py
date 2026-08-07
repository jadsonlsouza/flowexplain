import pytest

from flow_live.validation import (
    GeneratedPayloadError,
    extract_mermaid_node_ids,
    normalize_generated_payload,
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
                "rubric": {"acceptedEvidence": [{"type": "call", "name": "input"}]},
                "hint": "Leia o valor antes de calcular.",
            }
        ],
        "examples": [{"label": "Exemplo", "stdin": "5\n", "expected_stdout": "10\n"}],
    }


def test_extract_mermaid_node_ids_for_common_shapes():
    mermaid = 'flowchart TD\nA(["Início"])\nB[/"Ler número"/]\nC{"É par?"}\nD["Somar"]\nA --> B\nB --> C\nC --> D'

    assert extract_mermaid_node_ids(mermaid) == {"A", "B", "C", "D"}


def test_extract_mermaid_node_ids_from_inline_edge_declarations():
    mermaid = 'flowchart TD\nA(["Início"]) --> B[/"Ler número"/]\nB --> C["Calcular"]'

    assert extract_mermaid_node_ids(mermaid) == {"A", "B", "C"}


def test_normalize_generated_payload_keeps_valid_payload():
    normalized = normalize_generated_payload(valid_payload(), fallback_prompt="Prompt original", fallback_code="print(1)")

    assert normalized["title"] == "Dobro de um número"
    assert normalized["blocks"][0]["mermaidNodeId"] == "B"
    assert normalized["examples"][0]["expected_stdout"] == "10\n"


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
    payload["blocks"].append(
        {
            "id": "show_result",
            "mermaidNodeId": "D",
            "label": "Mostrar resultado",
            "kind": "output",
            "rubric": {"acceptedEvidence": [{"type": "call", "name": "print"}]},
            "hint": "Mostre o resultado no fim.",
        }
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


def test_normalize_wraps_list_rubric_as_accepted_evidence():
    payload = valid_payload()
    payload["blocks"][0]["rubric"] = [{"type": "call", "name": "input"}]

    normalized = normalize_generated_payload(payload, fallback_prompt="Prompt original", fallback_code="print(1)")

    assert normalized["blocks"][0]["rubric"] == {"acceptedEvidence": [{"type": "call", "name": "input"}]}


def test_normalize_keeps_non_object_rubric_pending_instead_of_failing():
    payload = valid_payload()
    payload["blocks"][0]["rubric"] = "usar input"

    normalized = normalize_generated_payload(payload, fallback_prompt="Prompt original", fallback_code="print(1)")

    assert normalized["blocks"][0]["rubric"] == {"acceptedEvidence": []}
