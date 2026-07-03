import re


class GeneratedPayloadError(ValueError):
    pass


NODE_PATTERN = re.compile(r"^([A-Za-z][\w-]*)\s*(?:\(\[|\[/|\[|\{|\()", re.MULTILINE)


def extract_mermaid_node_ids(mermaid):
    node_ids = set()
    for line in str(mermaid or "").splitlines():
        stripped = line.strip()
        if not stripped or "-->" in stripped or stripped.lower().startswith(("flowchart", "graph")):
            continue
        match = NODE_PATTERN.match(stripped)
        if match:
            node_ids.add(match.group(1))
    return node_ids


def normalize_generated_payload(data, fallback_prompt, fallback_code):
    if not isinstance(data, dict):
        raise GeneratedPayloadError("Generated payload must be a JSON object.")

    mermaid = str(data.get("mermaid") or "").strip()
    if not mermaid.startswith("flowchart"):
        raise GeneratedPayloadError("mermaid must start with flowchart.")
    mermaid_node_ids = extract_mermaid_node_ids(mermaid)
    if not mermaid_node_ids:
        raise GeneratedPayloadError("mermaid must contain nodes.")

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
        rubric = block.get("rubric")
        if not isinstance(rubric, dict):
            raise GeneratedPayloadError(f"block {block_id} rubric must be an object.")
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

    examples = []
    for index, example in enumerate(data.get("examples") or []):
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

    return {
        "title": str(data.get("title") or "Exercício sem título").strip(),
        "subject": str(data.get("subject") or "Sem assunto").strip(),
        "prompt": str(data.get("prompt") or fallback_prompt).strip(),
        "referenceCode": str(data.get("referenceCode") or data.get("reference_code") or fallback_code).strip(),
        "mermaid": mermaid,
        "blocks": normalized_blocks,
        "examples": examples,
    }


def clean_required(value, label):
    cleaned = str(value or "").strip()
    if not cleaned:
        raise GeneratedPayloadError(f"{label} is required.")
    return cleaned
