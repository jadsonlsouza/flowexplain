import copy

import pytest

from flow_live.student_flow_validation import (
    StudentFlowPayloadError,
    normalize_student_flow_payload,
)


def valid_payload():
    return {
        "mermaid": (
            'flowchart TD\n'
            'S1(["Início"])\n'
            'S2[/"Ler nota"/]\n'
            'S3["Avaliar resultado"]\n'
            'S4(["Fim"])\n'
            'S1 --> S2\n'
            'S2 --> S3\n'
            'S3 --> S4'
        ),
        "nodes": [
            {"id": "S1", "label": "Início", "kind": "start", "lines": [], "evidence": []},
            {
                "id": "S2",
                "label": 'Ler "nota"',
                "kind": "input",
                "lines": [1],
                "evidence": [{"type": "call", "name": "input"}],
                "ignored": "remove me",
            },
            {"id": "S3", "label": "Avaliar resultado", "kind": "process", "lines": [2], "evidence": []},
            {"id": "S4", "label": "Fim", "kind": "end", "lines": [], "evidence": []},
        ],
        "edges": [
            {"from": "S1", "to": "S2", "label": "", "ignored": True},
            {"from": "S2", "to": "S3", "label": ""},
            {"from": "S3", "to": "S4", "label": ""},
        ],
        "comparison": {
            "matches": [{"studentNodeId": "S2", "referenceNodeId": "B", "reason": "Ambos leem a nota", "ignored": True}],
            "missingReferenceNodeIds": ["C"],
            "extraStudentNodeIds": ["S3"],
            "pathDifferences": [
                {
                    "type": "order",
                    "earlierStudentNodeId": "S2",
                    "earlierReferenceNodeId": "B",
                    "laterStudentNodeId": "S3",
                    "laterReferenceNodeId": "C",
                    "ignored": True,
                }
            ],
            "summary": "Há uma diferença de ordem.",
            "ignored": True,
        },
        "ignored": True,
    }


def test_normalize_student_flow_payload_returns_the_unified_contract():
    normalized = normalize_student_flow_payload(valid_payload(), {"B", "C"})

    assert normalized == {
        "mermaid": valid_payload()["mermaid"],
        "nodes": [
            {"id": "S1", "label": "Início", "kind": "start", "lines": [], "evidence": []},
            {
                "id": "S2",
                "label": "Ler 'nota'",
                "kind": "input",
                "lines": [1],
                "evidence": [{"type": "call", "name": "input"}],
            },
            {"id": "S3", "label": "Avaliar resultado", "kind": "process", "lines": [2], "evidence": []},
            {"id": "S4", "label": "Fim", "kind": "end", "lines": [], "evidence": []},
        ],
        "edges": [
            {"from": "S1", "to": "S2", "label": ""},
            {"from": "S2", "to": "S3", "label": ""},
            {"from": "S3", "to": "S4", "label": ""},
        ],
        "comparison": {
            "matches": [{"studentNodeId": "S2", "referenceNodeId": "B", "reason": "Ambos leem a nota"}],
            "missingReferenceNodeIds": ["C"],
            "extraStudentNodeIds": ["S3"],
            "pathDifferences": [
                {
                    "type": "order",
                    "earlierStudentNodeId": "S2",
                    "earlierReferenceNodeId": "B",
                    "laterStudentNodeId": "S3",
                    "laterReferenceNodeId": "C",
                }
            ],
            "summary": "Há uma diferença de ordem.",
        },
    }


def test_normalize_student_flow_payload_maps_reference_block_aliases_to_mermaid_ids():
    payload = valid_payload()
    payload["comparison"]["matches"][0]["referenceNodeId"] = "2"
    payload["comparison"]["missingReferenceNodeIds"] = ["3"]
    payload["comparison"]["pathDifferences"][0]["earlierReferenceNodeId"] = "2"
    payload["comparison"]["pathDifferences"][0]["laterReferenceNodeId"] = "3"

    normalized = normalize_student_flow_payload(
        payload,
        {"B", "C"},
        reference_node_aliases={"2": "B", "3": "C"},
    )

    assert normalized["comparison"]["matches"][0]["referenceNodeId"] == "B"
    assert normalized["comparison"]["missingReferenceNodeIds"] == ["C"]
    assert normalized["comparison"]["pathDifferences"][0]["earlierReferenceNodeId"] == "B"
    assert normalized["comparison"]["pathDifferences"][0]["laterReferenceNodeId"] == "C"


def test_normalize_student_flow_payload_defaults_optional_node_metadata():
    payload = valid_payload()
    payload["nodes"][2].pop("lines")
    payload["nodes"][2].pop("evidence")

    normalized = normalize_student_flow_payload(payload, {"B", "C"})

    assert normalized["nodes"][2]["lines"] == []
    assert normalized["nodes"][2]["evidence"] == []


def test_normalize_student_flow_payload_wraps_single_node_evidence_object():
    payload = valid_payload()
    payload["nodes"][1]["evidence"] = {"type": "call", "name": "input"}

    normalized = normalize_student_flow_payload(payload, {"B", "C"})

    assert normalized["nodes"][1]["evidence"] == [{"type": "call", "name": "input"}]


def test_normalize_student_flow_payload_rejects_non_flowchart_mermaid():
    payload = valid_payload()
    payload["mermaid"] = 'sequenceDiagram\nS1->>S2: ler'

    with pytest.raises(StudentFlowPayloadError, match="flowchart"):
        normalize_student_flow_payload(payload, {"B", "C"})


def test_normalize_student_flow_payload_rejects_duplicate_node_ids():
    payload = valid_payload()
    payload["nodes"].append(copy.deepcopy(payload["nodes"][1]))

    with pytest.raises(StudentFlowPayloadError, match="duplicate node id"):
        normalize_student_flow_payload(payload, {"B", "C"})


def test_normalize_student_flow_payload_rejects_edge_with_unknown_node():
    payload = valid_payload()
    payload["edges"][0]["to"] = "S99"

    with pytest.raises(StudentFlowPayloadError, match="unknown node"):
        normalize_student_flow_payload(payload, {"B", "C"})


def test_normalize_student_flow_payload_rejects_unknown_mermaid_connection_endpoint():
    payload = valid_payload()
    payload["mermaid"] = f'{payload["mermaid"]}\nS4 -- "Sim" --> X'

    with pytest.raises(StudentFlowPayloadError, match="mermaid connection references unknown node: X"):
        normalize_student_flow_payload(payload, {"B", "C"})


def test_normalize_student_flow_payload_rejects_match_with_unknown_student_node():
    payload = valid_payload()
    payload["comparison"]["matches"][0]["studentNodeId"] = "S99"

    with pytest.raises(StudentFlowPayloadError, match="unknown student node"):
        normalize_student_flow_payload(payload, {"B", "C"})


def test_normalize_student_flow_payload_rejects_match_with_unknown_reference_node():
    payload = valid_payload()
    payload["comparison"]["matches"][0]["referenceNodeId"] = "Z"

    with pytest.raises(StudentFlowPayloadError, match="unknown reference node"):
        normalize_student_flow_payload(payload, {"B", "C"})


@pytest.mark.parametrize(
    "field",
    ["matches", "missingReferenceNodeIds", "extraStudentNodeIds", "pathDifferences"],
)
def test_normalize_student_flow_payload_rejects_non_list_comparison_fields(field):
    payload = valid_payload()
    payload["comparison"][field] = {}

    with pytest.raises(StudentFlowPayloadError, match=field):
        normalize_student_flow_payload(payload, {"B", "C"})


def test_normalize_student_flow_payload_rejects_non_positive_lines():
    payload = valid_payload()
    payload["nodes"][1]["lines"] = [0]

    with pytest.raises(StudentFlowPayloadError, match="positive integer"):
        normalize_student_flow_payload(payload, {"B", "C"})


@pytest.mark.parametrize(
    "student_node_id,reference_node_id",
    [("S2", "C"), ("S3", "B")],
)
def test_normalize_student_flow_payload_rejects_non_one_to_one_matches(
    student_node_id, reference_node_id
):
    payload = valid_payload()
    payload["comparison"]["matches"].append(
        {
            "studentNodeId": student_node_id,
            "referenceNodeId": reference_node_id,
            "reason": "Correspondência duplicada.",
        }
    )

    with pytest.raises(StudentFlowPayloadError, match="one-to-one"):
        normalize_student_flow_payload(payload, {"B", "C"})


def test_normalize_student_flow_payload_rejects_overlapping_comparison_sets():
    payload = valid_payload()
    payload["comparison"]["missingReferenceNodeIds"] = ["B"]
    payload["comparison"]["extraStudentNodeIds"] = ["S2"]

    with pytest.raises(StudentFlowPayloadError, match="disjoint"):
        normalize_student_flow_payload(payload, {"B", "C"})


@pytest.mark.parametrize(
    "edge_update",
    [
        {"from": "S2", "to": "S4", "label": ""},
        {"from": "S2", "to": "S3", "label": "Sim"},
    ],
)
def test_normalize_student_flow_payload_rejects_mermaid_edge_topology_mismatch(edge_update):
    payload = valid_payload()
    payload["edges"][1] = edge_update

    with pytest.raises(StudentFlowPayloadError, match="topology"):
        normalize_student_flow_payload(payload, {"B", "C"})
