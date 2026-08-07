import re
import unicodedata


class GeneratedPayloadError(ValueError):
    pass


NODE_PATTERN = re.compile(r"(?:^|(?<=[\s>-]))([A-Za-z][\w-]*)\s*(?:\(\[|\[/|\[|\{|\()", re.MULTILINE)
NODE_SHAPE_TEMPLATE = r"(?<![\w-])({node_id})\s*(\(\[.*?\]\)|\[/.*?/\]|\[.*?\]|\{{.*?\}}|\(.*?\))"
NODE_DECLARATION_PATTERN = re.compile(
    r"(?:^|(?<=[\s>-]))([A-Za-z][\w-]*)\s*(\(\[.*?\]\)|\[/.*?/\]|\[.*?\]|\{.*?\}|\(.*?\))",
    re.MULTILINE,
)


def extract_mermaid_node_ids(mermaid):
    node_ids = set()
    for line in str(mermaid or "").splitlines():
        stripped = line.strip()
        if not stripped or stripped.lower().startswith(("flowchart", "graph")):
            continue
        for match in NODE_PATTERN.finditer(stripped):
            node_ids.add(match.group(1))
    return node_ids


def extract_mermaid_nodes(mermaid):
    nodes = []
    seen_ids = set()
    for node in extract_mermaid_node_declarations(mermaid):
        if node["id"] in seen_ids:
            continue
        seen_ids.add(node["id"])
        nodes.append(node)
    return nodes


def extract_mermaid_node_declarations(mermaid):
    nodes = []
    for line in str(mermaid or "").splitlines():
        stripped = line.strip()
        if not stripped or stripped.lower().startswith(("flowchart", "graph")):
            continue
        for match in NODE_DECLARATION_PATTERN.finditer(stripped):
            node_id = match.group(1)
            shape = match.group(2)
            label = clean_mermaid_label(extract_shape_label(shape))
            nodes.append({"id": node_id, "label": label, "shape": shape})
    return nodes


def extract_mermaid_terminal_node_ids(mermaid):
    return {
        node["id"]
        for node in extract_mermaid_node_declarations(mermaid)
        if is_mermaid_terminal_node(node)
    }


def is_mermaid_terminal_node(node):
    shape = str(node.get("shape") or "").strip()
    normalized_label = unicodedata.normalize("NFD", str(node.get("label") or ""))
    normalized_label = "".join(char for char in normalized_label if unicodedata.category(char) != "Mn")
    normalized_label = normalized_label.strip().lower()
    return (shape.startswith("([") and shape.endswith("])")) or normalized_label in {
        "inicio",
        "fim",
        "start",
        "end",
    }


def extract_shape_label(shape):
    value = str(shape or "").strip()
    for prefix, suffix in (("([", "])"), ("[/", "/]"), ("[", "]"), ("{", "}"), ("(", ")")):
        if value.startswith(prefix) and value.endswith(suffix):
            value = value[len(prefix):-len(suffix)]
            break
    return value.strip().strip('"')


def normalize_generated_payload(data, fallback_prompt, fallback_code):
    if not isinstance(data, dict):
        raise GeneratedPayloadError("Generated payload must be a JSON object.")

    mermaid = str(data.get("mermaid") or "").strip()
    if not mermaid.startswith("flowchart"):
        raise GeneratedPayloadError("mermaid must start with flowchart.")
    mermaid_declarations = extract_mermaid_node_declarations(mermaid)
    seen_mermaid_node_ids = set()
    for node in mermaid_declarations:
        if node["id"] in seen_mermaid_node_ids:
            raise GeneratedPayloadError(f"duplicate Mermaid node id: {node['id']}")
        seen_mermaid_node_ids.add(node["id"])
    mermaid_node_ids = extract_mermaid_node_ids(mermaid)
    if not mermaid_node_ids:
        raise GeneratedPayloadError("mermaid must contain nodes.")
    terminal_node_ids = extract_mermaid_terminal_node_ids(mermaid)

    blocks = data.get("blocks")
    if not isinstance(blocks, list) or not blocks:
        raise GeneratedPayloadError("blocks must contain at least one block.")

    normalized_blocks = []
    seen_block_ids = set()
    for index, block in enumerate(blocks):
        if not isinstance(block, dict):
            raise GeneratedPayloadError(f"block {index + 1} must be an object.")
        block_id = clean_required(block.get("id"), "block id")
        if block_id in seen_block_ids:
            raise GeneratedPayloadError(f"duplicate block id: {block_id}")
        seen_block_ids.add(block_id)
        mermaid_node_id = clean_required(block.get("mermaidNodeId"), "mermaidNodeId")
        if mermaid_node_id not in mermaid_node_ids:
            raise GeneratedPayloadError(f"mermaidNodeId {mermaid_node_id} does not exist in mermaid.")
        if mermaid_node_id in terminal_node_ids:
            raise GeneratedPayloadError(
                f"mermaidNodeId {mermaid_node_id} cannot reference a start or end node."
            )
        rubric = normalize_rubric(block.get("rubric"))
        normalized_blocks.append(
            {
                "id": block_id,
                "mermaidNodeId": mermaid_node_id,
                "label": clean_required(block.get("label"), "block label"),
                "kind": clean_required(block.get("kind"), "block kind"),
                "rubric": rubric,
                "hint": clean_required(block.get("hint"), "block hint"),
            }
        )

    raw_examples = data.get("examples", [])
    if not isinstance(raw_examples, list):
        raise GeneratedPayloadError("examples must be a list.")

    examples = []
    for index, example in enumerate(raw_examples):
        if not isinstance(example, dict):
            raise GeneratedPayloadError(f"example {index + 1} must be an object.")
        examples.append(
            {
                "label": str(example.get("label") or f"Exemplo {index + 1}").strip(),
                "stdin": str(example.get("stdin") or ""),
                "expected_stdout": str(example.get("expected_stdout") or example.get("expectedStdout") or ""),
                "is_suggested": bool(example.get("is_suggested", True)),
            }
        )

    mermaid = normalize_mermaid_node_shapes(mermaid, normalized_blocks)

    return {
        "title": clean_first_present(data.get("title"), "Exercício sem título"),
        "subject": clean_first_present(data.get("subject"), "Sem assunto"),
        "prompt": clean_first_present(data.get("prompt"), fallback_prompt),
        "referenceCode": clean_first_present(data.get("referenceCode"), data.get("reference_code"), fallback_code),
        "mermaid": mermaid,
        "blocks": normalized_blocks,
        "examples": examples,
    }


def normalize_mermaid_node_shapes(mermaid, blocks):
    normalized_mermaid = str(mermaid or "")

    for block in blocks or []:
        kind = str(block.get("kind") or "").strip().lower()
        if kind not in {"input", "output"}:
            continue

        node_id = str(block.get("mermaidNodeId") or "").strip()
        label = clean_mermaid_label(block.get("label"))
        if not node_id or not label:
            continue

        pattern = re.compile(NODE_SHAPE_TEMPLATE.format(node_id=re.escape(node_id)))
        replacement = rf'\1[/"{label}"/]'
        normalized_mermaid = pattern.sub(replacement, normalized_mermaid, count=1)

    return normalized_mermaid


def clean_mermaid_label(value):
    return re.sub(r"\s+", " ", str(value or "")).strip().replace('"', "'")


def clean_first_present(*values):
    for value in values:
        cleaned = str(value or "").strip()
        if cleaned:
            return cleaned
    return ""


def clean_required(value, label):
    cleaned = str(value or "").strip()
    if not cleaned:
        raise GeneratedPayloadError(f"{label} is required.")
    return cleaned


def normalize_rubric(rubric):
    if isinstance(rubric, dict):
        evidence = rubric.get("acceptedEvidence", [])
        if not isinstance(evidence, list):
            evidence = []
        return {**rubric, "acceptedEvidence": evidence}
    if isinstance(rubric, list):
        evidence = [item for item in rubric if isinstance(item, dict)]
        return {"acceptedEvidence": evidence}
    return {"acceptedEvidence": []}
