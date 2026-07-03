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


def test_normalize_generated_payload_keeps_valid_payload():
    normalized = normalize_generated_payload(valid_payload(), fallback_prompt="Prompt original", fallback_code="print(1)")

    assert normalized["title"] == "Dobro de um número"
    assert normalized["blocks"][0]["mermaidNodeId"] == "B"
    assert normalized["examples"][0]["expected_stdout"] == "10\n"


def test_normalize_rejects_missing_block_node():
    payload = valid_payload()
    payload["blocks"][0]["mermaidNodeId"] = "Z"

    with pytest.raises(GeneratedPayloadError, match="mermaidNodeId"):
        normalize_generated_payload(payload, fallback_prompt="Prompt original", fallback_code="print(1)")


def test_normalize_rejects_duplicate_block_ids():
    payload = valid_payload()
    payload["blocks"].append(dict(payload["blocks"][0]))

    with pytest.raises(GeneratedPayloadError, match="duplicate"):
        normalize_generated_payload(payload, fallback_prompt="Prompt original", fallback_code="print(1)")
