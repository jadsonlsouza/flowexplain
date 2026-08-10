import pytest

from flow_live.natural_language_validation import (
    NaturalLanguageEvaluationError,
    normalize_natural_language_evaluation,
)


@pytest.fixture()
def exercise():
    return {
        "mermaid": 'flowchart TD\nA(["Inicio"])\nB["Ler valor"]\nC(["Fim"])',
        "blocks": [{"id": "read", "mermaidNodeId": "B"}],
    }


def payload(score):
    return {
        "score": score,
        "feedback": "A lógica está clara.",
        "studentMermaid": 'flowchart TD\nS(["Inicio"])\nT["Ler valor"]\nU(["Fim"])',
        "nodes": [],
        "comparison": {"coveredReferenceNodeIds": ["B"], "missingReferenceNodeIds": [], "summary": "Boa cobertura."},
    }


def test_score_uses_strictly_greater_than_eighty(exercise):
    assert normalize_natural_language_evaluation(payload(80), exercise)["isCorrect"] is False
    assert normalize_natural_language_evaluation(payload(81), exercise)["isCorrect"] is True


def test_rejects_unknown_reference_node(exercise):
    data = payload(50)
    data["comparison"]["coveredReferenceNodeIds"] = ["unknown"]
    with pytest.raises(NaturalLanguageEvaluationError, match="reference node"):
        normalize_natural_language_evaluation(data, exercise)


def test_accepts_model_response_without_unused_metadata(exercise):
    data = payload(74)
    data.pop("nodes")
    data.pop("comparison")

    evaluation = normalize_natural_language_evaluation(data, exercise)

    assert evaluation["nodes"] == []
    assert evaluation["comparison"] == {
        "coveredReferenceNodeIds": [],
        "missingReferenceNodeIds": [],
        "summary": "Avaliação sem mapeamento detalhado de blocos.",
    }
