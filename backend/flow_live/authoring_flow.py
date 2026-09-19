"""Deterministic graph helpers for the visual flow authoring study."""

from __future__ import annotations

from difflib import SequenceMatcher
import math
import re
import unicodedata


class AuthoringFlowError(ValueError):
    pass


NODE_KINDS = {"terminal", "input_output", "process", "decision"}
NODE_ID_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9_-]{0,79}$")
MAX_NODES = 200
MAX_EDGES = 400
MAX_NODE_LABEL_LENGTH = 500
MAX_EDGE_LABEL_LENGTH = 160
MAX_POSITION = 100000
SCORE_WEIGHTS = {
    "coverage": 0.25,
    "nodePrecision": 0.10,
    "shapeFidelity": 0.15,
    "connectionFidelity": 0.25,
    "edgePrecision": 0.10,
    "decisionCoverage": 0.075,
    "branchLabelCoverage": 0.075,
}
SCORE_EXPRESSION = (
    "round(coverage*0.25 + nodePrecision*0.10 + shapeFidelity*0.15 + "
    "connectionFidelity*0.25 + edgePrecision*0.10 + decisionCoverage*0.075 + "
    "branchLabelCoverage*0.075)"
)


def normalize_authoring_graph(graph):
    """Return the persisted authoring graph contract without UI-only properties."""
    if not isinstance(graph, dict):
        raise AuthoringFlowError("graph must be an object.")

    raw_nodes = graph.get("nodes")
    raw_edges = graph.get("edges")
    if not isinstance(raw_nodes, list):
        raise AuthoringFlowError("graph nodes must be a list.")
    if not isinstance(raw_edges, list):
        raise AuthoringFlowError("graph edges must be a list.")
    if len(raw_nodes) > MAX_NODES:
        raise AuthoringFlowError(f"graph cannot contain more than {MAX_NODES} nodes.")
    if len(raw_edges) > MAX_EDGES:
        raise AuthoringFlowError(f"graph cannot contain more than {MAX_EDGES} edges.")

    nodes = []
    node_ids = set()
    for index, raw_node in enumerate(raw_nodes):
        if not isinstance(raw_node, dict):
            raise AuthoringFlowError(f"node {index + 1} must be an object.")
        node_id = _required_id(raw_node.get("id"), "node id")
        if node_id in node_ids:
            raise AuthoringFlowError(f"duplicate node id: {node_id}")
        node_ids.add(node_id)
        kind = raw_node.get("kind")
        if kind not in NODE_KINDS:
            raise AuthoringFlowError("node kind must be terminal, input_output, process, or decision.")
        nodes.append(
            {
                "id": node_id,
                "kind": kind,
                "label": _clean_label(raw_node.get("label"), "node label", MAX_NODE_LABEL_LENGTH),
                "x": _position(raw_node.get("x"), "node x"),
                "y": _position(raw_node.get("y"), "node y"),
            }
        )

    edges = []
    edge_ids = set()
    for index, raw_edge in enumerate(raw_edges):
        if not isinstance(raw_edge, dict):
            raise AuthoringFlowError(f"edge {index + 1} must be an object.")
        edge_id = _required_id(raw_edge.get("id"), "edge id")
        if edge_id in edge_ids:
            raise AuthoringFlowError(f"duplicate edge id: {edge_id}")
        edge_ids.add(edge_id)
        source = _required_id(raw_edge.get("source"), "edge source")
        target = _required_id(raw_edge.get("target"), "edge target")
        if source not in node_ids or target not in node_ids:
            raise AuthoringFlowError("edge references an unknown node.")
        edges.append(
            {
                "id": edge_id,
                "source": source,
                "target": target,
                "label": _clean_label(raw_edge.get("label", ""), "edge label", MAX_EDGE_LABEL_LENGTH),
            }
        )

    return {"nodes": nodes, "edges": edges}


def authoring_graph_to_mermaid(graph):
    """Serialize the canonical graph using only the four allowed Mermaid shapes."""
    normalized = normalize_authoring_graph(graph)
    lines = ["flowchart TD"]
    lines.extend(_mermaid_node(node) for node in normalized["nodes"])
    lines.extend(_mermaid_edge(edge) for edge in normalized["edges"])
    return "\n".join(lines)


def parse_reference_mermaid(mermaid):
    """Parse the deliberately small Mermaid subset emitted by this module."""
    lines = [line.strip() for line in str(mermaid or "").splitlines() if line.strip()]
    if not lines or lines[0] != "flowchart TD":
        raise AuthoringFlowError("reference Mermaid must start with flowchart TD.")

    nodes = []
    node_ids = set()
    edge_lines = []
    for line in lines[1:]:
        parsed_node = _parse_mermaid_node(line)
        if parsed_node:
            if parsed_node["id"] in node_ids:
                raise AuthoringFlowError(f"duplicate Mermaid node id: {parsed_node['id']}")
            node_ids.add(parsed_node["id"])
            nodes.append(parsed_node)
        else:
            edge_lines.append(line)

    if not nodes:
        raise AuthoringFlowError("reference Mermaid must contain nodes.")

    edges = []
    for line in edge_lines:
        parsed_edge = _parse_mermaid_edge(line)
        if not parsed_edge:
            raise AuthoringFlowError("reference Mermaid contains unsupported syntax.")
        if parsed_edge["source"] not in node_ids or parsed_edge["target"] not in node_ids:
            raise AuthoringFlowError("reference Mermaid edge references an unknown node.")
        edges.append(parsed_edge)
    return {"nodes": nodes, "edges": edges}


def compare_authoring_graph(student_graph, reference_mermaid):
    """Calculate private, deterministic graph similarity metrics without AI."""
    student = normalize_authoring_graph(student_graph)
    reference = parse_reference_mermaid(reference_mermaid)
    pairs = _pair_nodes(student["nodes"], reference["nodes"])
    student_to_reference = {pair["studentNodeId"]: pair["referenceNodeId"] for pair in pairs}
    student_by_id = {node["id"]: node for node in student["nodes"]}
    reference_by_id = {node["id"]: node for node in reference["nodes"]}
    paired_reference_ids = set(student_to_reference.values())

    coverage = _percentage(len(paired_reference_ids), len(reference["nodes"]))
    node_precision = _percentage(len(student_to_reference), len(student["nodes"]))
    shape_matches = sum(
        1
        for student_node_id, reference_node_id in student_to_reference.items()
        if student_by_id[student_node_id]["kind"] == reference_by_id[reference_node_id]["kind"]
    )
    shape_fidelity = _percentage(shape_matches, len(reference["nodes"]))

    matched_connections = []
    missing_connections = []
    matched_student_edge_ids = set()
    labeled_reference_edges = [edge for edge in reference["edges"] if _normalize_text(edge["label"])]
    matched_labeled_edges = 0
    for edge in reference["edges"]:
        student_source = _student_for_reference(student_to_reference, edge["source"])
        student_target = _student_for_reference(student_to_reference, edge["target"])
        matched_student_edge = next(
            (
                student_edge
                for student_edge in student["edges"]
                if student_edge["id"] not in matched_student_edge_ids
                and student_edge["source"] == student_source
                and student_edge["target"] == student_target
                and _normalize_text(student_edge["label"]) == _normalize_text(edge["label"])
            ),
            None,
        )
        if matched_student_edge:
            matched_student_edge_ids.add(matched_student_edge["id"])
            matched_connections.append({"source": edge["source"], "target": edge["target"], "label": edge["label"]})
            if _normalize_text(edge["label"]):
                matched_labeled_edges += 1
        else:
            missing_connections.append({"source": edge["source"], "target": edge["target"], "label": edge["label"]})

    reference_decisions = [node for node in reference["nodes"] if node["kind"] == "decision"]
    matched_decisions = sum(
        1
        for reference_node in reference_decisions
        if _student_for_reference(student_to_reference, reference_node["id"])
        and student_by_id[_student_for_reference(student_to_reference, reference_node["id"])]["kind"] == "decision"
    )
    connection_fidelity = _percentage(len(matched_connections), len(reference["edges"]))
    edge_precision = _percentage(len(matched_student_edge_ids), len(student["edges"]))
    decision_coverage = _percentage(matched_decisions, len(reference_decisions))
    branch_label_coverage = _percentage(matched_labeled_edges, len(labeled_reference_edges))
    score = round(
        coverage * SCORE_WEIGHTS["coverage"]
        + node_precision * SCORE_WEIGHTS["nodePrecision"]
        + shape_fidelity * SCORE_WEIGHTS["shapeFidelity"]
        + connection_fidelity * SCORE_WEIGHTS["connectionFidelity"]
        + edge_precision * SCORE_WEIGHTS["edgePrecision"]
        + decision_coverage * SCORE_WEIGHTS["decisionCoverage"]
        + branch_label_coverage * SCORE_WEIGHTS["branchLabelCoverage"]
    )

    return {
        "score": score,
        "scoreFormula": {"expression": SCORE_EXPRESSION, "weights": dict(SCORE_WEIGHTS)},
        "coverage": coverage,
        "nodePrecision": node_precision,
        "shapeFidelity": shape_fidelity,
        "connectionFidelity": connection_fidelity,
        "edgePrecision": edge_precision,
        "decisionCoverage": decision_coverage,
        "branchLabelCoverage": branch_label_coverage,
        "pairs": pairs,
        "missingReferenceNodeIds": [
            node["id"] for node in reference["nodes"] if node["id"] not in paired_reference_ids
        ],
        "extraStudentNodeIds": [
            node["id"] for node in student["nodes"] if node["id"] not in student_to_reference
        ],
        "missingConnections": missing_connections,
        "matchedConnections": matched_connections,
        "extraStudentEdges": [
            edge for edge in student["edges"] if edge["id"] not in matched_student_edge_ids
        ],
    }


def _required_id(value, field):
    if not isinstance(value, str) or not NODE_ID_PATTERN.fullmatch(value):
        raise AuthoringFlowError(f"{field} must be a Mermaid-safe identifier.")
    return value


def _clean_label(value, field, maximum):
    if not isinstance(value, str):
        raise AuthoringFlowError(f"{field} must be a string.")
    cleaned = " ".join(value.split())
    if len(cleaned) > maximum:
        raise AuthoringFlowError(f"{field} cannot exceed {maximum} characters.")
    return cleaned


def _position(value, field):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise AuthoringFlowError(f"{field} must be a finite number.")
    if abs(value) > MAX_POSITION:
        raise AuthoringFlowError(f"{field} is outside the allowed canvas.")
    return value


def _mermaid_node(node):
    label = _escape_mermaid_label(node["label"])
    node_id = node["id"]
    if node["kind"] == "terminal":
        return f'{node_id}(["{label}"])'
    if node["kind"] == "input_output":
        return f'{node_id}[/"{label}"/]'
    if node["kind"] == "decision":
        return f'{node_id}{{"{label}"}}'
    return f'{node_id}["{label}"]'


def _mermaid_edge(edge):
    if not edge["label"]:
        return f'{edge["source"]} --> {edge["target"]}'
    return f'{edge["source"]} -- "{_escape_mermaid_label(edge["label"])}" --> {edge["target"]}'


def _escape_mermaid_label(label):
    return str(label).replace("\\", "/").replace('"', "'").replace("-->", "-\\->")


def _parse_mermaid_node(line):
    patterns = (
        ("terminal", re.compile(r'^([A-Za-z][A-Za-z0-9_-]*)\(\["(.*)"\]\)$')),
        ("input_output", re.compile(r'^([A-Za-z][A-Za-z0-9_-]*)\[/"(.*)"/\]$')),
        ("process", re.compile(r'^([A-Za-z][A-Za-z0-9_-]*)\["(.*)"\]$')),
        ("decision", re.compile(r'^([A-Za-z][A-Za-z0-9_-]*)\{"(.*)"\}$')),
    )
    for kind, pattern in patterns:
        match = pattern.fullmatch(line)
        if match:
            return {"id": match.group(1), "kind": kind, "label": match.group(2)}
    return None


def _parse_mermaid_edge(line):
    labeled = re.fullmatch(r'^([A-Za-z][A-Za-z0-9_-]*) -- "(.*)" --> ([A-Za-z][A-Za-z0-9_-]*)$', line)
    if labeled:
        return {"source": labeled.group(1), "target": labeled.group(3), "label": labeled.group(2)}
    plain = re.fullmatch(r'^([A-Za-z][A-Za-z0-9_-]*) --> ([A-Za-z][A-Za-z0-9_-]*)$', line)
    if plain:
        return {"source": plain.group(1), "target": plain.group(2), "label": ""}
    return None


def _pair_nodes(student_nodes, reference_nodes):
    candidates = []
    for student_index, student_node in enumerate(student_nodes):
        for reference_index, reference_node in enumerate(reference_nodes):
            similarity = _label_similarity(student_node["label"], reference_node["label"])
            if similarity < 55:
                continue
            candidates.append((student_node["kind"] == reference_node["kind"], similarity, -student_index, -reference_index, student_node, reference_node))
    candidates.sort(reverse=True, key=lambda item: item[:4])
    pairs = []
    used_students = set()
    used_references = set()
    for _, similarity, _, _, student_node, reference_node in candidates:
        if student_node["id"] in used_students or reference_node["id"] in used_references:
            continue
        used_students.add(student_node["id"])
        used_references.add(reference_node["id"])
        pairs.append(
            {
                "studentNodeId": student_node["id"],
                "referenceNodeId": reference_node["id"],
                "similarity": round(similarity),
            }
        )
    return pairs


def _label_similarity(left, right):
    normalized_left = _normalize_text(left)
    normalized_right = _normalize_text(right)
    if not normalized_left or not normalized_right:
        return 100 if normalized_left == normalized_right else 0
    return SequenceMatcher(None, normalized_left, normalized_right).ratio() * 100


def _normalize_text(value):
    normalized = unicodedata.normalize("NFD", str(value or "").lower())
    normalized = "".join(character for character in normalized if unicodedata.category(character) != "Mn")
    normalized = re.sub(r"[^\w\s]", " ", normalized)
    return " ".join(normalized.split())


def _percentage(numerator, denominator):
    return round((numerator / denominator) * 100) if denominator else 100


def _student_for_reference(student_to_reference, reference_node_id):
    return next(
        (student_node_id for student_node_id, paired_reference_id in student_to_reference.items() if paired_reference_id == reference_node_id),
        None,
    )
