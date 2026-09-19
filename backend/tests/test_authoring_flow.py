import pytest

from flow_live.authoring_flow import (
    AuthoringFlowError,
    authoring_graph_to_mermaid,
    compare_authoring_graph,
    normalize_authoring_graph,
    parse_reference_mermaid,
)


def graph():
    return {
        "nodes": [
            {"id": "n1", "kind": "terminal", "label": "Início", "x": 10, "y": 20},
            {"id": "n2", "kind": "input_output", "label": "Ler valor", "x": 10, "y": 120},
            {"id": "n3", "kind": "process", "label": "Somar valor", "x": 10, "y": 220},
            {"id": "n4", "kind": "decision", "label": "Valor é válido?", "x": 10, "y": 320},
            {"id": "n5", "kind": "terminal", "label": "Fim", "x": 10, "y": 420},
        ],
        "edges": [
            {"id": "e1", "source": "n1", "target": "n2", "label": ""},
            {"id": "e2", "source": "n2", "target": "n3", "label": ""},
            {"id": "e3", "source": "n3", "target": "n4", "label": ""},
            {"id": "e4", "source": "n4", "target": "n5", "label": "Sim"},
        ],
    }


def test_normalize_authoring_graph_keeps_only_the_canonical_graph_contract():
    payload = graph()
    payload["nodes"][0]["ignored"] = "nope"
    payload["edges"][0]["ignored"] = True

    assert normalize_authoring_graph(payload) == graph()


@pytest.mark.parametrize(
    "mutation, error",
    [
        (lambda payload: payload["nodes"][0].pop("id"), "node id"),
        (lambda payload: payload["nodes"][0].update(kind="circle"), "node kind"),
        (lambda payload: payload["nodes"][0].update(x="10"), "node x"),
        (lambda payload: payload["edges"][0].update(target="missing"), "unknown node"),
    ],
)
def test_normalize_authoring_graph_rejects_invalid_nodes_and_edges(mutation, error):
    payload = graph()
    mutation(payload)

    with pytest.raises(AuthoringFlowError, match=error):
        normalize_authoring_graph(payload)


def test_authoring_graph_to_mermaid_uses_the_required_shape_for_every_kind():
    mermaid = authoring_graph_to_mermaid(graph())

    assert mermaid == '\n'.join([
        'flowchart TD',
        'n1(["Início"])',
        'n2[/"Ler valor"/]',
        'n3["Somar valor"]',
        'n4{"Valor é válido?"}',
        'n5(["Fim"])',
        'n1 --> n2',
        'n2 --> n3',
        'n3 --> n4',
        'n4 -- "Sim" --> n5',
    ])


def test_authoring_graph_to_mermaid_escapes_labels_without_creating_extra_syntax():
    payload = graph()
    payload["nodes"][2]["label"] = 'Calcular "total"\nseguinte'
    payload["edges"][3]["label"] = 'Sim --> n1'

    mermaid = authoring_graph_to_mermaid(payload)

    assert "n3[\"Calcular 'total' seguinte\"]" in mermaid
    assert 'n4 -- "Sim -\\-> n1" --> n5' in mermaid
    assert mermaid.count('\n') == len(graph()["nodes"]) + len(graph()["edges"])


def test_parse_reference_mermaid_extracts_supported_shapes_and_labeled_edges():
    parsed = parse_reference_mermaid(authoring_graph_to_mermaid(graph()))

    assert parsed == {
        "nodes": [
            {"id": node["id"], "kind": node["kind"], "label": node["label"]}
            for node in graph()["nodes"]
        ],
        "edges": [
            {"source": edge["source"], "target": edge["target"], "label": edge["label"]}
            for edge in graph()["edges"]
        ],
    }


def test_compare_authoring_graph_reports_full_match_for_equivalent_labels_and_structure():
    reference = authoring_graph_to_mermaid(graph())
    student = graph()
    student["nodes"][2]["label"] = "somar, valor!"

    comparison = compare_authoring_graph(student, reference)

    assert comparison["score"] == 100
    assert comparison["coverage"] == 100
    assert comparison["shapeFidelity"] == 100
    assert comparison["connectionFidelity"] == 100
    assert comparison["decisionCoverage"] == 100
    assert comparison["branchLabelCoverage"] == 100
    assert comparison["missingReferenceNodeIds"] == []
    assert comparison["pairs"] == [
        {"studentNodeId": node["id"], "referenceNodeId": node["id"], "similarity": 100}
        for node in graph()["nodes"]
    ]
    assert comparison["scoreFormula"] == {
        "expression": (
            "round(coverage*0.25 + nodePrecision*0.10 + shapeFidelity*0.15 + "
            "connectionFidelity*0.25 + edgePrecision*0.10 + decisionCoverage*0.075 + "
            "branchLabelCoverage*0.075)"
        ),
        "weights": {
            "coverage": 0.25,
            "nodePrecision": 0.10,
            "shapeFidelity": 0.15,
            "connectionFidelity": 0.25,
            "edgePrecision": 0.10,
            "decisionCoverage": 0.075,
            "branchLabelCoverage": 0.075,
        },
    }


def test_compare_authoring_graph_penalizes_and_exposes_extra_student_nodes_and_edges():
    reference = authoring_graph_to_mermaid(graph())
    student = graph()
    student["nodes"].append(
        {"id": "n6", "kind": "process", "label": "Etapa auxiliar", "x": 10, "y": 520}
    )
    student["edges"].append({"id": "e5", "source": "n5", "target": "n6", "label": ""})

    comparison = compare_authoring_graph(student, reference)

    assert comparison["coverage"] == 100
    assert comparison["connectionFidelity"] == 100
    assert comparison["nodePrecision"] == 83
    assert comparison["edgePrecision"] == 80
    assert comparison["extraStudentNodeIds"] == ["n6"]
    assert comparison["extraStudentEdges"] == [
        {"id": "e5", "source": "n5", "target": "n6", "label": ""}
    ]
    assert comparison["score"] == 96
    assert comparison["score"] < 100


def test_compare_authoring_graph_keeps_pairs_one_to_one_and_reports_missing_structure():
    reference = authoring_graph_to_mermaid(graph())
    student = graph()
    student["nodes"][3]["kind"] = "process"
    student["nodes"][3]["label"] = "Outra etapa"
    student["edges"].pop()

    comparison = compare_authoring_graph(student, reference)

    assert comparison["coverage"] == 80
    assert comparison["shapeFidelity"] == 80
    assert comparison["connectionFidelity"] == 50
    assert comparison["decisionCoverage"] == 0
    assert comparison["branchLabelCoverage"] == 0
    assert comparison["missingReferenceNodeIds"] == ["n4"]
    assert comparison["missingConnections"] == [
        {"source": "n3", "target": "n4", "label": ""},
        {"source": "n4", "target": "n5", "label": "Sim"},
    ]
    assert len({pair["studentNodeId"] for pair in comparison["pairs"]}) == len(comparison["pairs"])
    assert len({pair["referenceNodeId"] for pair in comparison["pairs"]}) == len(comparison["pairs"])
