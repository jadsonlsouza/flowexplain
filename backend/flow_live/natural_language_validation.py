from .validation import GeneratedPayloadError, extract_mermaid_node_ids, extract_mermaid_terminal_node_ids


class NaturalLanguageEvaluationError(GeneratedPayloadError):
    pass


def normalize_natural_language_evaluation(data, exercise):
    if not isinstance(data, dict):
        raise NaturalLanguageEvaluationError("evaluation must be an object.")
    score = data.get("score")
    if not isinstance(score, int) or isinstance(score, bool) or not 0 <= score <= 100:
        raise NaturalLanguageEvaluationError("score must be an integer from 0 to 100.")
    feedback = str(data.get("feedback") or "").strip()
    mermaid = str(data.get("studentMermaid") or "").strip()
    if not feedback:
        raise NaturalLanguageEvaluationError("feedback is required.")
    if not mermaid.startswith("flowchart TD"):
        raise NaturalLanguageEvaluationError("studentMermaid must start with flowchart TD.")
    nodes = data.get("nodes", [])
    comparison = data.get("comparison")
    if not isinstance(nodes, list):
        raise NaturalLanguageEvaluationError("nodes must be a list.")
    if comparison is None:
        comparison = {
            "coveredReferenceNodeIds": [],
            "missingReferenceNodeIds": [],
            "summary": "Avaliação sem mapeamento detalhado de blocos.",
        }
    if not isinstance(comparison, dict):
        raise NaturalLanguageEvaluationError("comparison must be an object.")
    known = extract_mermaid_node_ids(exercise.get("mermaid", "")) - extract_mermaid_terminal_node_ids(exercise.get("mermaid", ""))
    normalized_comparison = {}
    for field in ("coveredReferenceNodeIds", "missingReferenceNodeIds"):
        values = comparison.get(field)
        if not isinstance(values, list) or any(value not in known for value in values):
            raise NaturalLanguageEvaluationError("comparison contains an unknown reference node.")
        normalized_comparison[field] = values
    normalized_comparison["summary"] = str(comparison.get("summary") or "").strip()
    if not normalized_comparison["summary"]:
        raise NaturalLanguageEvaluationError("comparison summary is required.")
    return {"score": score, "isCorrect": score > 80, "feedback": feedback, "studentMermaid": mermaid, "nodes": nodes, "comparison": normalized_comparison}
