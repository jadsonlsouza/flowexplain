import re
from collections import Counter

from .validation import clean_mermaid_label, extract_mermaid_node_ids


class StudentFlowPayloadError(ValueError):
    pass


ALLOWED_NODE_KINDS = {
    "start",
    "end",
    "input",
    "output",
    "process",
    "decision",
    "loop",
    "function",
}
STUDENT_PATH_REFERENCE_FIELDS = {
    "studentNodeId",
    "earlierStudentNodeId",
    "laterStudentNodeId",
}
REFERENCE_PATH_REFERENCE_FIELDS = {
    "referenceNodeId",
    "earlierReferenceNodeId",
    "laterReferenceNodeId",
}
PATH_DIFFERENCE_FIELDS = (
    "type",
    "studentNodeId",
    "referenceNodeId",
    "earlierStudentNodeId",
    "earlierReferenceNodeId",
    "laterStudentNodeId",
    "laterReferenceNodeId",
    "missingLabels",
)
NODE_ID_PATTERN = re.compile(r"[A-Za-z][\w-]*\Z")
HTML_PATTERN = re.compile(r"<\s*/?\s*[A-Za-z][^>]*>")
MERMAID_NODE_SHAPE_PATTERN = r"(?:\s*(?:\(\[.*?\]\)|\[\/.*?\/\]|\[.*?\]|\{.*?\}|\(.*?\)))?"
MERMAID_CONNECTION_PATTERN = re.compile(
    rf"(?P<from>[A-Za-z][\w-]*){MERMAID_NODE_SHAPE_PATTERN}\s*"
    rf"(?:--\s*\"(?P<quoted_label>[^\"]*)\"\s*-->|-->\|(?P<piped_label>[^|]*)\||-->)\s*"
    rf"(?P<to>[A-Za-z][\w-]*){MERMAID_NODE_SHAPE_PATTERN}"
)


def normalize_student_flow_payload(data, reference_node_ids, reference_node_aliases=None):
    if not isinstance(data, dict):
        raise StudentFlowPayloadError("student flow payload must be a JSON object.")

    mermaid = _normalize_mermaid(data.get("mermaid"))
    mermaid_node_ids = extract_mermaid_node_ids(mermaid)
    nodes = _normalize_nodes(data.get("nodes"), mermaid_node_ids)
    node_ids = {node["id"] for node in nodes}
    _validate_mermaid_node_ids(mermaid_node_ids, node_ids)
    _validate_mermaid_connection_endpoints(mermaid, mermaid_node_ids, node_ids)
    edges = _normalize_edges(data.get("edges"), node_ids)
    _validate_edge_topology(mermaid, edges)
    comparison = _normalize_comparison(
        data.get("comparison"),
        node_ids,
        reference_node_ids,
        reference_node_aliases or {},
    )

    return {
        "mermaid": mermaid,
        "nodes": nodes,
        "edges": edges,
        "comparison": comparison,
    }


def _normalize_mermaid(value):
    mermaid = str(value or "").strip()
    if not re.match(r"^flowchart\s+TD\b", mermaid):
        raise StudentFlowPayloadError("mermaid must start with flowchart TD.")
    if HTML_PATTERN.search(mermaid):
        raise StudentFlowPayloadError("mermaid must not contain HTML.")
    if not extract_mermaid_node_ids(mermaid):
        raise StudentFlowPayloadError("mermaid must contain nodes.")
    return mermaid


def _normalize_nodes(value, mermaid_node_ids):
    if not isinstance(value, list):
        raise StudentFlowPayloadError("nodes must be a list.")

    nodes = []
    seen_ids = set()
    for index, node in enumerate(value):
        if not isinstance(node, dict):
            raise StudentFlowPayloadError(f"node {index + 1} must be an object.")
        node_id = _normalize_node_id(node.get("id"), "node id")
        if node_id in seen_ids:
            raise StudentFlowPayloadError(f"duplicate node id: {node_id}")
        if node_id not in mermaid_node_ids:
            raise StudentFlowPayloadError(f"node id {node_id} does not exist in mermaid.")
        seen_ids.add(node_id)

        kind = _clean_required(node.get("kind"), "node kind").lower()
        if kind not in ALLOWED_NODE_KINDS:
            raise StudentFlowPayloadError(f"node kind is not allowed: {kind}")

        evidence = _normalize_node_evidence(node.get("evidence", []))
        if not all(isinstance(item, dict) for item in evidence):
            raise StudentFlowPayloadError("node evidence items must be objects.")

        nodes.append(
            {
                "id": node_id,
                "label": _clean_required(node.get("label"), "node label", clean_label=True),
                "kind": kind,
                "lines": _normalize_lines(node.get("lines", [])),
                "evidence": [dict(item) for item in evidence],
            }
        )
    return nodes


def _normalize_node_evidence(value):
    if isinstance(value, dict):
        return [value]
    if isinstance(value, list):
        return value
    raise StudentFlowPayloadError("node evidence must be a list.")


def _validate_mermaid_node_ids(mermaid_node_ids, node_ids):
    missing_nodes = mermaid_node_ids - node_ids
    if missing_nodes:
        raise StudentFlowPayloadError(f"mermaid node id {sorted(missing_nodes)[0]} is missing from nodes.")


def _validate_mermaid_connection_endpoints(mermaid, mermaid_node_ids, node_ids):
    for endpoint in _extract_mermaid_connection_endpoint_ids(mermaid):
        if endpoint not in mermaid_node_ids or endpoint not in node_ids:
            raise StudentFlowPayloadError(f"mermaid connection references unknown node: {endpoint}")


def _extract_mermaid_connection_endpoint_ids(mermaid):
    endpoints = set()
    for line in mermaid.splitlines():
        for match in MERMAID_CONNECTION_PATTERN.finditer(line):
            endpoints.update((match.group("from"), match.group("to")))
    return endpoints


def _extract_mermaid_connections(mermaid):
    connections = []
    for line in mermaid.splitlines():
        for match in MERMAID_CONNECTION_PATTERN.finditer(line):
            label = match.group("quoted_label")
            if label is None:
                label = match.group("piped_label")
            connections.append(
                {
                    "from": match.group("from"),
                    "to": match.group("to"),
                    "label": clean_mermaid_label(label),
                }
            )
    return connections


def _validate_edge_topology(mermaid, edges):
    mermaid_topology = Counter(
        (edge["from"], edge["to"], edge["label"])
        for edge in _extract_mermaid_connections(mermaid)
    )
    structured_topology = Counter(
        (edge["from"], edge["to"], edge["label"])
        for edge in edges
    )
    if mermaid_topology != structured_topology:
        raise StudentFlowPayloadError("mermaid and structured edge topology must match.")


def _normalize_lines(value):
    if not isinstance(value, list):
        raise StudentFlowPayloadError("node lines must be a list.")

    lines = []
    for line in value:
        if isinstance(line, bool) or not isinstance(line, int) or line <= 0:
            raise StudentFlowPayloadError("node lines must contain positive integers.")
        lines.append(line)
    return lines


def _normalize_edges(value, node_ids):
    if not isinstance(value, list):
        raise StudentFlowPayloadError("edges must be a list.")

    edges = []
    for index, edge in enumerate(value):
        if not isinstance(edge, dict):
            raise StudentFlowPayloadError(f"edge {index + 1} must be an object.")
        from_id = _normalize_node_id(edge.get("from"), "edge from")
        to_id = _normalize_node_id(edge.get("to"), "edge to")
        if from_id not in node_ids or to_id not in node_ids:
            raise StudentFlowPayloadError("edge references an unknown node.")
        edges.append(
            {
                "from": from_id,
                "to": to_id,
                "label": clean_mermaid_label(edge.get("label")),
            }
        )
    return edges


def _normalize_comparison(value, node_ids, reference_node_ids, reference_node_aliases):
    if not isinstance(value, dict):
        raise StudentFlowPayloadError("comparison must be an object.")
    reference_ids = {_normalize_node_id(node_id, "reference node id") for node_id in reference_node_ids}
    reference_aliases = _normalize_reference_aliases(reference_node_aliases, reference_ids)

    comparison = {
        "matches": _normalize_matches(value.get("matches"), node_ids, reference_ids, reference_aliases),
        "missingReferenceNodeIds": _normalize_reference_ids(
            value.get("missingReferenceNodeIds"),
            reference_ids,
            reference_aliases,
            "missingReferenceNodeIds",
        ),
        "extraStudentNodeIds": _normalize_student_ids(
            value.get("extraStudentNodeIds"), node_ids, "extraStudentNodeIds"
        ),
        "pathDifferences": _normalize_path_differences(
            value.get("pathDifferences"), node_ids, reference_ids, reference_aliases
        ),
        "summary": clean_mermaid_label(value.get("summary")),
    }
    _validate_comparison_sets(comparison)
    return comparison


def _validate_comparison_sets(comparison):
    matched_student_ids = [match["studentNodeId"] for match in comparison["matches"]]
    matched_reference_ids = [match["referenceNodeId"] for match in comparison["matches"]]

    if (
        len(matched_student_ids) != len(set(matched_student_ids))
        or len(matched_reference_ids) != len(set(matched_reference_ids))
    ):
        raise StudentFlowPayloadError("comparison matches must be one-to-one.")

    missing_reference_ids = comparison["missingReferenceNodeIds"]
    extra_student_ids = comparison["extraStudentNodeIds"]
    if (
        set(matched_reference_ids).intersection(missing_reference_ids)
        or set(matched_student_ids).intersection(extra_student_ids)
    ):
        raise StudentFlowPayloadError("matched, missing, and extra comparison sets must be disjoint.")

    if (
        len(missing_reference_ids) != len(set(missing_reference_ids))
        or len(extra_student_ids) != len(set(extra_student_ids))
    ):
        raise StudentFlowPayloadError("missing and extra comparison ids must be unique.")


def _normalize_matches(value, node_ids, reference_ids, reference_aliases):
    _require_list(value, "matches")
    matches = []
    for index, match in enumerate(value):
        if not isinstance(match, dict):
            raise StudentFlowPayloadError(f"match {index + 1} must be an object.")
        student_node_id = _normalize_node_id(match.get("studentNodeId"), "match studentNodeId")
        reference_node_id = _normalize_reference_node_id(
            match.get("referenceNodeId"),
            "match referenceNodeId",
            reference_ids,
            reference_aliases,
        )
        if student_node_id not in node_ids:
            raise StudentFlowPayloadError(f"unknown student node: {student_node_id}")
        if reference_node_id not in reference_ids:
            raise StudentFlowPayloadError(f"unknown reference node: {reference_node_id}")
        matches.append(
            {
                "studentNodeId": student_node_id,
                "referenceNodeId": reference_node_id,
                "reason": _clean_required(match.get("reason"), "match reason", clean_label=True),
            }
        )
    return matches


def _normalize_student_ids(value, node_ids, field):
    _require_list(value, field)
    normalized = [_normalize_node_id(node_id, field) for node_id in value]
    unknown = set(normalized) - node_ids
    if unknown:
        raise StudentFlowPayloadError(f"unknown student node: {sorted(unknown)[0]}")
    return normalized


def _normalize_reference_ids(value, reference_ids, reference_aliases, field):
    _require_list(value, field)
    return [
        _normalize_reference_node_id(node_id, field, reference_ids, reference_aliases)
        for node_id in value
    ]


def _normalize_path_differences(value, node_ids, reference_ids, reference_aliases):
    _require_list(value, "pathDifferences")
    differences = []
    for index, difference in enumerate(value):
        if not isinstance(difference, dict):
            raise StudentFlowPayloadError(f"path difference {index + 1} must be an object.")
        normalized = {"type": _clean_required(difference.get("type"), "path difference type")}
        for field in STUDENT_PATH_REFERENCE_FIELDS:
            if field not in difference:
                continue
            node_id = _normalize_node_id(difference[field], field)
            if node_id not in node_ids:
                raise StudentFlowPayloadError(f"unknown student node: {node_id}")
            normalized[field] = node_id
        for field in REFERENCE_PATH_REFERENCE_FIELDS:
            if field not in difference:
                continue
            node_id = _normalize_reference_node_id(
                difference[field], field, reference_ids, reference_aliases
            )
            normalized[field] = node_id
        if "missingLabels" in difference:
            _require_list(difference["missingLabels"], "missingLabels")
            normalized["missingLabels"] = [clean_mermaid_label(label) for label in difference["missingLabels"]]
        differences.append({field: normalized[field] for field in PATH_DIFFERENCE_FIELDS if field in normalized})
    return differences


def _require_list(value, field):
    if not isinstance(value, list):
        raise StudentFlowPayloadError(f"{field} must be a list.")


def _normalize_reference_aliases(value, reference_ids):
    aliases = {}
    for alias, target in value.items():
        cleaned_alias = str(alias or "").strip()
        target_id = _normalize_node_id(target, "reference node alias target")
        if cleaned_alias and target_id in reference_ids:
            aliases[cleaned_alias] = target_id
    return aliases


def _normalize_reference_node_id(value, label, reference_ids, reference_aliases):
    raw_id = _clean_required(value, label)
    node_id = reference_aliases.get(raw_id, raw_id)
    node_id = _normalize_node_id(node_id, label)
    if node_id not in reference_ids:
        raise StudentFlowPayloadError(f"unknown reference node: {node_id}")
    return node_id


def _normalize_node_id(value, label):
    node_id = _clean_required(value, label)
    if not NODE_ID_PATTERN.fullmatch(node_id):
        raise StudentFlowPayloadError(f"{label} must be a valid node id.")
    return node_id


def _clean_required(value, label, clean_label=False):
    cleaned = clean_mermaid_label(value) if clean_label else str(value or "").strip()
    if not cleaned:
        raise StudentFlowPayloadError(f"{label} is required.")
    return cleaned
