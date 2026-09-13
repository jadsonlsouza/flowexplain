import ast
import copy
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
EDGE_ENDPOINT_PATTERN = re.compile(
    r"^\s*([A-Za-z][\w-]*)(?:\s*(?:\(\[.*?\]\)|\[/.*?/\]|\[.*?\]|\{.*?\}|\(.*?\)))?"
    r"\s*--(?:[^>\n]*?--)?\s*>\s*([A-Za-z][\w-]*)"
)
OCCURRENCE_FIELDS = {
    "bindOccurrence",
    "insideRef",
    "parentRef",
    "outsideRef",
    "beforeRef",
    "afterRef",
}
REQUIREMENT_FIELDS = {
    "ast_node": {"type", "node", "bindNode"} | OCCURRENCE_FIELDS,
    "comparison": {
        "type", "name", "constant", "variableBind", "variableRef", "ownerRef",
    } | OCCURRENCE_FIELDS,
    "call": {"type", "name", "targetBind", "targetRef"} | OCCURRENCE_FIELDS,
    "assignment": {"type", "targetBind", "targetRef", "constant"} | OCCURRENCE_FIELDS,
    "accumulation": {
        "type", "targetBind", "targetRef", "sourceBind", "sourceRef", "operator", "form",
    } | OCCURRENCE_FIELDS,
    "operator": {"type", "name"} | OCCURRENCE_FIELDS,
    "output_text": {"type", "value"} | OCCURRENCE_FIELDS,
}
REQUIRED_REQUIREMENT_FIELDS = {
    "ast_node": "node",
    "comparison": "name",
    "call": "name",
    "operator": "name",
    "output_text": "value",
}
MINIMUM_SELECTOR_FIELDS = {
    "assignment": {"targetBind", "targetRef", "constant"},
    "accumulation": {"targetBind", "targetRef", "sourceBind", "sourceRef", "operator", "form"},
}
COMPARISON_REQUIRED_SELECTORS = {"constant", "ownerRef"}
COMPARISON_VARIABLE_SELECTORS = {"variableBind", "variableRef"}
REFERENCE_FIELDS = OCCURRENCE_FIELDS | {
    "bindNode",
    "variableBind",
    "variableRef",
    "ownerRef",
    "targetBind",
    "targetRef",
    "sourceBind",
    "sourceRef",
}
BINDING_FIELDS = {"bindNode", "bindOccurrence", "variableBind", "targetBind", "sourceBind"}
STRUCTURAL_REFERENCE_FIELDS = REFERENCE_FIELDS - BINDING_FIELDS
VALUE_REFERENCE_BIND_PAIRS = (
    ("variableRef", "variableBind"),
    ("targetRef", "targetBind"),
    ("sourceRef", "sourceBind"),
)
AST_NODE_NAMES = {"If", "While", "For", "FunctionDef", "Return", "Assign", "AnnAssign", "AugAssign", "Expr"}
COMPARISON_OPERATORS = {"==", "!=", "<", "<=", ">", ">="}
ARITHMETIC_OPERATORS = {"+", "-", "*", "/", "%"}
OPERATOR_NAMES = COMPARISON_OPERATORS | ARITHMETIC_OPERATORS | {
    f"{operator}=" for operator in ARITHMETIC_OPERATORS
}
ACCUMULATION_FORMS = {"augmented", "self_add"}
ACCUMULATION_OPERATORS = {"+=", "+"}


def extract_mermaid_node_ids(mermaid):
    node_ids = set()
    for line in str(mermaid or "").splitlines():
        stripped = line.strip()
        if not stripped or stripped.lower().startswith(("flowchart", "graph")):
            continue
        for match in NODE_PATTERN.finditer(mask_quoted_mermaid_text(stripped)):
            node_ids.add(match.group(1))
    return node_ids


def extract_mermaid_coverage_node_ids(mermaid):
    node_ids = extract_mermaid_node_ids(mermaid)
    for line in str(mermaid or "").splitlines():
        stripped = line.strip()
        if not stripped or stripped.lower().startswith(("flowchart", "graph")):
            continue
        for match in EDGE_ENDPOINT_PATTERN.finditer(stripped):
            node_ids.update(match.groups())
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
        masked = mask_quoted_mermaid_text(stripped)
        for match in NODE_DECLARATION_PATTERN.finditer(masked):
            node_id = match.group(1)
            shape = stripped[match.start(2):match.end(2)]
            label = clean_mermaid_label(extract_shape_label(shape))
            nodes.append({"id": node_id, "label": label, "shape": shape})
    return nodes


def mask_quoted_mermaid_text(line):
    masked = []
    inside_quotes = False
    escaped = False
    for character in str(line or ""):
        if character == '"' and not escaped:
            inside_quotes = not inside_quotes
            masked.append(character)
        elif inside_quotes:
            masked.append(" ")
        else:
            masked.append(character)
        escaped = character == "\\" and not escaped
        if character != "\\":
            escaped = False
    return "".join(masked)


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


def normalize_mermaid_document(value):
    lines = str(value or "").strip().splitlines()
    if lines and lines[0].strip().startswith("```"):
        lines = lines[1:]
    if lines and lines[-1].strip() == "```":
        lines = lines[:-1]
    if lines:
        lines[0] = re.sub(r"^\s*graph\b", "flowchart", lines[0], count=1, flags=re.IGNORECASE)
    return "\n".join(lines).strip()


def normalize_generated_mermaid(data):
    if not isinstance(data, dict):
        raise GeneratedPayloadError("Generated payload must be a JSON object.")
    if not isinstance(data.get("mermaid"), str):
        raise GeneratedPayloadError("mermaid must be a string.")

    mermaid = normalize_mermaid_document(data["mermaid"])
    if not re.match(r"^flowchart(?:\s+(?:TB|TD|BT|RL|LR)\b|$)", mermaid, re.IGNORECASE):
        raise GeneratedPayloadError("mermaid must start with flowchart.")
    validate_mermaid_nodes(mermaid)
    return mermaid


def validate_mermaid_nodes(mermaid):
    declarations = extract_mermaid_node_declarations(mermaid)
    seen_node_ids = set()
    for node in declarations:
        if node["id"] in seen_node_ids:
            raise GeneratedPayloadError(f"duplicate Mermaid node id: {node['id']}")
        seen_node_ids.add(node["id"])

    node_ids = extract_mermaid_coverage_node_ids(mermaid)
    if not node_ids:
        raise GeneratedPayloadError("mermaid must contain nodes.")
    undeclared_node_ids = sorted(node_ids - seen_node_ids)
    if undeclared_node_ids:
        raise GeneratedPayloadError(
            "every Mermaid node must have a declaration: "
            f"{', '.join(undeclared_node_ids)}"
        )
    return declarations, node_ids, extract_mermaid_terminal_node_ids(mermaid)


def normalize_generated_blocks(data, mermaid):
    if not isinstance(data, dict):
        raise GeneratedPayloadError("Generated payload must be a JSON object.")

    raw_blocks = data.get("blocks")
    if not isinstance(raw_blocks, list) or not raw_blocks:
        raise GeneratedPayloadError("blocks must contain at least one block.")

    declarations, node_ids, terminal_node_ids = validate_mermaid_nodes(mermaid)
    declared_nodes = {node["id"]: node for node in declarations}
    undeclared_node_ids = sorted(node_ids - set(declared_nodes))
    if undeclared_node_ids:
        raise GeneratedPayloadError(
            "every Mermaid node must have a declaration: "
            f"{', '.join(undeclared_node_ids)}"
        )

    expected_nodes = [node for node in declarations if node["id"] not in terminal_node_ids]
    normalized_blocks = []
    seen_block_ids = set()
    seen_mermaid_node_ids = set()
    for index, block in enumerate(raw_blocks):
        if not isinstance(block, dict):
            raise GeneratedPayloadError(f"block {index + 1} must be an object.")

        block_id = clean_required(block.get("id"), "block id")
        if block_id in seen_block_ids:
            raise GeneratedPayloadError(f"duplicate block id: {block_id}")
        seen_block_ids.add(block_id)

        mermaid_node_id = clean_required(block.get("mermaidNodeId"), "mermaidNodeId")
        if mermaid_node_id not in node_ids:
            raise GeneratedPayloadError(f"mermaidNodeId {mermaid_node_id} does not exist in mermaid.")
        if mermaid_node_id in terminal_node_ids:
            raise GeneratedPayloadError(
                f"mermaidNodeId {mermaid_node_id} cannot reference a start or end node."
            )
        if mermaid_node_id in seen_mermaid_node_ids:
            raise GeneratedPayloadError(f"duplicate mermaidNodeId: {mermaid_node_id}")
        seen_mermaid_node_ids.add(mermaid_node_id)

        mermaid_node = declared_nodes[mermaid_node_id]
        label = clean_required(block.get("label"), "block label")
        if clean_mermaid_label(label) != mermaid_node["label"]:
            raise GeneratedPayloadError(
                f"block label for {mermaid_node_id} must match its Mermaid node label."
            )
        kind = clean_required(block.get("kind"), "block kind").lower()
        if kind not in mermaid_shape_kinds(mermaid_node["shape"]):
            raise GeneratedPayloadError(
                f"block kind {kind} is incompatible with Mermaid node {mermaid_node_id}."
            )

        rubric = normalize_rubric(block.get("rubric"))
        if rubric.get("legacy"):
            raise GeneratedPayloadError("legacy rubric requires regeneration.")
        normalized_blocks.append(
            {
                "id": block_id,
                "mermaidNodeId": mermaid_node_id,
                "label": mermaid_node["label"],
                "kind": kind,
                "rubric": rubric,
                "hint": clean_required(block.get("hint"), "block hint"),
            }
        )

    expected_node_ids = [node["id"] for node in expected_nodes]
    actual_node_ids = [block["mermaidNodeId"] for block in normalized_blocks]
    missing_node_ids = [node_id for node_id in expected_node_ids if node_id not in seen_mermaid_node_ids]
    if missing_node_ids:
        raise GeneratedPayloadError(
            f"missing blocks for Mermaid node ids: {', '.join(missing_node_ids)}"
        )
    if actual_node_ids != expected_node_ids:
        raise GeneratedPayloadError("blocks must preserve Mermaid nonterminal node order.")

    validate_block_reference_order(normalized_blocks)
    return normalized_blocks


def canonicalize_ai_block_references(data):
    """Compile recoverable model aliases without changing structural selectors."""
    if not isinstance(data, dict) or not isinstance(data.get("blocks"), list):
        return data

    canonical = copy.deepcopy(data)
    available_bindings = set()
    for block in canonical["blocks"]:
        rubric = block.get("rubric") if isinstance(block, dict) else None
        if not isinstance(rubric, dict):
            continue

        all_of = rubric.get("allOf")
        if isinstance(all_of, list):
            available_bindings = _canonicalize_ai_requirement_group(
                all_of, available_bindings
            )

        alternatives = rubric.get("anyOf")
        if not isinstance(alternatives, list) or not alternatives:
            continue
        branch_bindings = []
        for alternative in alternatives:
            group = alternative.get("allOf") if isinstance(alternative, dict) else None
            if isinstance(group, list):
                branch_bindings.append(
                    _canonicalize_ai_requirement_group(group, available_bindings)
                )
        if branch_bindings:
            available_bindings = set.intersection(*branch_bindings)
    return canonical


def _canonicalize_ai_requirement_group(requirements, available_bindings):
    bindings = set(available_bindings)
    local_node_bindings = [
        requirement.get("bindNode")
        for requirement in requirements
        if isinstance(requirement, dict)
        and isinstance(requirement.get("bindNode"), str)
        and requirement["bindNode"].strip()
    ]
    node_bindings_to_declare = set(local_node_bindings)
    ordered_requirements = sorted(
        requirements,
        key=lambda requirement: (
            0
            if isinstance(requirement, dict)
            and requirement.get("bindNode") in node_bindings_to_declare
            else 1
        ),
    )
    requirements[:] = ordered_requirements
    declared_local_nodes = []
    for requirement in ordered_requirements:
        if not isinstance(requirement, dict):
            continue

        for ref_field, bind_field in VALUE_REFERENCE_BIND_PAIRS:
            ref_name = requirement.get(ref_field)
            if (
                isinstance(ref_name, str)
                and ref_name.strip()
                and ref_name not in bindings
            ):
                requirement.pop(ref_field, None)
                requirement[bind_field] = ref_name

        owner_ref = requirement.get("ownerRef")
        if (
            isinstance(owner_ref, str)
            and owner_ref.strip()
            and owner_ref not in bindings
            and local_node_bindings
        ):
            requirement["ownerRef"] = (
                declared_local_nodes[-1]
                if declared_local_nodes
                else local_node_bindings[0]
            )

        for field in OCCURRENCE_FIELDS - {"bindOccurrence"}:
            ref_name = requirement.get(field)
            if (
                isinstance(ref_name, str)
                and ref_name.strip()
                and ref_name not in bindings
            ):
                requirement.pop(field, None)

        for field in BINDING_FIELDS:
            binding = requirement.get(field)
            if isinstance(binding, str) and binding.strip():
                bindings.add(binding)
                if field == "bindNode":
                    declared_local_nodes.append(binding)
    return bindings


def mermaid_shape_kinds(shape):
    normalized_shape = str(shape or "").strip()
    if normalized_shape.startswith("[/") and normalized_shape.endswith("/]"):
        return {"input", "output"}
    if normalized_shape.startswith("{") and normalized_shape.endswith("}"):
        return {"decision", "loop"}
    if normalized_shape.startswith("[") and normalized_shape.endswith("]"):
        return {"process", "function"}
    return set()


def normalize_generated_explanations(data, blocks, reference_code):
    if not isinstance(data, dict):
        raise GeneratedPayloadError("Generated payload must be a JSON object.")
    raw_explanations = data.get("explanations")
    if not isinstance(raw_explanations, (list, dict)):
        raise GeneratedPayloadError("explanations must be a list or object.")

    block_ids = []
    for block in blocks:
        if not isinstance(block, dict):
            raise GeneratedPayloadError("blocks must contain block objects.")
        block_id = clean_required(block.get("id"), "block id")
        if block_id in block_ids:
            raise GeneratedPayloadError(f"duplicate block id: {block_id}")
        block_ids.append(block_id)

    if isinstance(raw_explanations, dict):
        explanation_items = [
            {"id": block_id, **explanation}
            if isinstance(explanation, dict) else explanation
            for block_id, explanation in raw_explanations.items()
        ]
    else:
        explanation_items = raw_explanations

    normalized_by_id = {}
    for index, explanation in enumerate(explanation_items):
        if not isinstance(explanation, dict):
            raise GeneratedPayloadError(f"explanation {index + 1} must be an object.")
        block_id = clean_required(explanation.get("id"), "explanation id")
        if block_id not in block_ids:
            raise GeneratedPayloadError(f"unknown explanation block id: {block_id}")
        if block_id in normalized_by_id:
            raise GeneratedPayloadError(f"duplicate explanation block id: {block_id}")
        canonical_explanation = explanation
        if "sourceStartLine" in explanation or "sourceEndLine" in explanation:
            canonical_explanation = explanation_from_source_range(explanation, reference_code)
        normalized_by_id[block_id] = {
            "id": block_id,
            **normalize_canonical_explanation(
                canonical_explanation,
                reference_code,
                "pythonSnippet",
                1,
                5,
                "block explanation",
            ),
        }

    missing_block_ids = [block_id for block_id in block_ids if block_id not in normalized_by_id]
    if missing_block_ids:
        raise GeneratedPayloadError(
            f"missing explanations for block ids: {', '.join(missing_block_ids)}"
        )

    raw_terminal = data.get("terminalExplanation")
    if not isinstance(raw_terminal, dict):
        raise GeneratedPayloadError("terminalExplanation must be an object.")
    if set(raw_terminal) - {"summary", "steps"}:
        raise GeneratedPayloadError("terminalExplanation only accepts summary and steps.")
    final_answer, source_lines = extract_terminal_final_answer(reference_code)
    terminal_explanation = normalize_canonical_explanation(
        {**raw_terminal, "finalAnswer": final_answer, "sourceLines": source_lines},
        reference_code,
        "finalAnswer",
        1,
        4,
        "terminalExplanation",
    )
    return {
        "explanations": [normalized_by_id[block_id] for block_id in block_ids],
        "terminalExplanation": terminal_explanation,
    }


def explanation_from_source_range(explanation, reference_code):
    allowed_fields = {"id", "summary", "sourceStartLine", "sourceEndLine", "steps"}
    extra_fields = set(explanation) - allowed_fields
    if extra_fields:
        raise GeneratedPayloadError(
            f"block explanation contains unknown fields: {', '.join(sorted(extra_fields))}"
        )

    source_lines = str(reference_code or "").splitlines()
    if not source_lines:
        raise GeneratedPayloadError("referenceCode must contain source lines.")
    start = explanation.get("sourceStartLine")
    end = explanation.get("sourceEndLine")
    if isinstance(start, bool) or not isinstance(start, int):
        raise GeneratedPayloadError("block explanation sourceStartLine must be an integer.")
    if isinstance(end, bool) or not isinstance(end, int):
        raise GeneratedPayloadError("block explanation sourceEndLine must be an integer.")

    if start > end:
        raise GeneratedPayloadError(
            "block explanation sourceStartLine must not be after sourceEndLine."
        )
    if start < 1 or end > len(source_lines):
        raise GeneratedPayloadError(
            "block explanation source line range is outside referenceCode."
        )

    first_line, last_line = _non_empty_explanation_line_range(source_lines, start, end)
    selected = source_lines[first_line - 1:last_line]

    return {
        "id": explanation.get("id"),
        "summary": explanation.get("summary"),
        "pythonSnippet": "\n".join(selected),
        "sourceLines": list(range(first_line, last_line + 1)),
        "steps": explanation.get("steps"),
    }


def _non_empty_explanation_line_range(source_lines, start, end):
    first_line = start
    last_line = end
    while first_line <= last_line and not source_lines[first_line - 1].strip():
        first_line += 1
    while first_line <= last_line and not source_lines[last_line - 1].strip():
        last_line -= 1
    if first_line <= last_line:
        return first_line, last_line

    nearest_line = _nearest_non_empty_source_line(source_lines, start, end)
    if nearest_line is None:
        raise GeneratedPayloadError("referenceCode must contain non-empty source code.")
    return nearest_line, nearest_line


def _nearest_non_empty_source_line(source_lines, start, end):
    maximum_distance = max(start - 1, len(source_lines) - end)
    for distance in range(1, maximum_distance + 1):
        previous = start - distance
        if previous >= 1 and source_lines[previous - 1].strip():
            return previous
        following = end + distance
        if following <= len(source_lines) and source_lines[following - 1].strip():
            return following
    return None


def assemble_generated_payload(prompt, reference_code, mermaid, blocks, explanations):
    if not isinstance(explanations, dict):
        raise GeneratedPayloadError("explanations must be a JSON object.")
    normalized_explanations = explanations.get("explanations")
    if not isinstance(normalized_explanations, list):
        raise GeneratedPayloadError("explanations must contain a list.")
    explanations_by_id = {
        explanation.get("id"): explanation
        for explanation in normalized_explanations
        if isinstance(explanation, dict)
    }
    assembled_blocks = []
    for block in blocks:
        block_id = block.get("id") if isinstance(block, dict) else None
        explanation = explanations_by_id.get(block_id)
        if not isinstance(explanation, dict):
            raise GeneratedPayloadError(f"missing explanation for block id: {block_id}")
        assembled_blocks.append(
            {
                **block,
                "explanation": {field: value for field, value in explanation.items() if field != "id"},
            }
        )

    return normalize_generated_payload(
        {
            "prompt": prompt,
            "referenceCode": reference_code,
            "mermaid": mermaid,
            "blocks": assembled_blocks,
            "terminalExplanation": explanations.get("terminalExplanation"),
            "examples": [],
        },
        fallback_prompt=prompt,
        fallback_code=reference_code,
    )


def normalize_generated_payload(data, fallback_prompt, fallback_code):
    if not isinstance(data, dict):
        raise GeneratedPayloadError("Generated payload must be a JSON object.")

    mermaid = normalize_generated_mermaid(data)
    _, mermaid_node_ids, terminal_node_ids = validate_mermaid_nodes(mermaid)
    reference_code = clean_first_present(
        data.get("referenceCode"),
        data.get("reference_code"),
        fallback_code,
    )

    blocks = data.get("blocks")
    if not isinstance(blocks, list) or not blocks:
        raise GeneratedPayloadError("blocks must contain at least one block.")
    has_canonical_explanations = "terminalExplanation" in data or any(
        isinstance(block, dict) and "explanation" in block for block in blocks
    )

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
        if rubric.get("legacy"):
            raise GeneratedPayloadError("legacy rubric requires regeneration.")
        normalized_block = {
            "id": block_id,
            "mermaidNodeId": mermaid_node_id,
            "label": clean_required(block.get("label"), "block label"),
            "kind": clean_required(block.get("kind"), "block kind"),
            "rubric": rubric,
            "hint": clean_required(block.get("hint"), "block hint"),
        }
        if has_canonical_explanations:
            normalized_block["explanation"] = normalize_canonical_explanation(
                block.get("explanation"),
                reference_code,
                "pythonSnippet",
                1,
                5,
                "block explanation",
            )
        normalized_blocks.append(normalized_block)

    validate_block_reference_order(normalized_blocks)
    terminal_explanation = None
    if has_canonical_explanations:
        validate_canonical_block_coverage(mermaid_node_ids, terminal_node_ids, normalized_blocks)
        final_answer, source_lines = extract_terminal_final_answer(reference_code)
        raw_terminal_explanation = data.get("terminalExplanation") or {}
        terminal_explanation = normalize_canonical_explanation(
            {**raw_terminal_explanation, "finalAnswer": final_answer, "sourceLines": source_lines},
            reference_code,
            "finalAnswer",
            1,
            4,
            "terminalExplanation",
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

    normalized_payload = {
        "title": clean_first_present(data.get("title"), "Exercício sem título"),
        "subject": clean_first_present(data.get("subject"), "Sem assunto"),
        "prompt": clean_first_present(data.get("prompt"), fallback_prompt),
        "referenceCode": reference_code,
        "mermaid": mermaid,
        "blocks": normalized_blocks,
        "examples": examples,
    }
    if terminal_explanation is not None:
        normalized_payload["terminalExplanation"] = terminal_explanation
    return normalized_payload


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


def normalize_canonical_explanation(
    explanation,
    reference_code,
    snippet_field,
    minimum_steps,
    maximum_steps,
    label,
):
    if not isinstance(explanation, dict):
        raise GeneratedPayloadError(f"{label} must be an object.")

    summary = clean_explanation_text(explanation.get("summary"), f"{label}.summary")
    snippet = clean_explanation_text(explanation.get(snippet_field), f"{label}.{snippet_field}")
    source_lines = normalize_explanation_source_lines(
        explanation.get("sourceLines"),
        f"{label}.sourceLines",
    )
    steps = normalize_explanation_steps(
        explanation.get("steps"),
        minimum_steps,
        maximum_steps,
        f"{label}.steps",
    )
    if not source_lines_cover_snippet(reference_code, snippet, source_lines):
        raise GeneratedPayloadError(
            f"{label}.{snippet_field} must be a literal substring of referenceCode covered by sourceLines."
        )

    return {
        "summary": summary,
        snippet_field: snippet,
        "sourceLines": source_lines,
        "steps": steps,
    }


def clean_explanation_text(value, label):
    if not isinstance(value, str) or not value.strip():
        raise GeneratedPayloadError(f"{label} must be a non-empty string.")
    return value.strip()


def normalize_explanation_source_lines(source_lines, label):
    if not isinstance(source_lines, list) or not source_lines:
        raise GeneratedPayloadError(f"{label} must be a non-empty list.")
    if any(not isinstance(line, int) or isinstance(line, bool) or line < 1 for line in source_lines):
        raise GeneratedPayloadError(f"{label} must contain positive integer line numbers.")
    if source_lines != sorted(set(source_lines)):
        raise GeneratedPayloadError(f"{label} must be ordered without duplicates.")
    return source_lines


def normalize_explanation_steps(steps, minimum, maximum, label):
    if not isinstance(steps, list) or not minimum <= len(steps) <= maximum:
        raise GeneratedPayloadError(f"{label} must contain between {minimum} and {maximum} steps.")
    return [clean_explanation_text(step, f"{label}[{index}]") for index, step in enumerate(steps)]


def source_lines_cover_snippet(reference_code, snippet, source_lines):
    start = reference_code.find(snippet)
    while start != -1:
        end = start + len(snippet)
        first_line = reference_code.count("\n", 0, start) + 1
        last_line = reference_code.count("\n", 0, end - 1) + 1
        if source_lines == list(range(first_line, last_line + 1)):
            return True
        start = reference_code.find(snippet, start + 1)
    return False


def validate_canonical_block_coverage(mermaid_node_ids, terminal_node_ids, blocks):
    covered_node_ids = {block["mermaidNodeId"] for block in blocks}
    missing_node_ids = sorted((mermaid_node_ids - terminal_node_ids) - covered_node_ids)
    if missing_node_ids:
        raise GeneratedPayloadError(
            f"missing canonical block explanations for Mermaid node ids: {', '.join(missing_node_ids)}"
        )


def extract_terminal_final_answer(reference_code):
    try:
        tree = ast.parse(reference_code)
    except SyntaxError as error:
        raise GeneratedPayloadError("terminalExplanation requires valid referenceCode.") from error
    trailing_outputs = []
    for statement in reversed(tree.body):
        if not is_response_producing_statement(statement):
            break
        trailing_outputs.append(statement)
    if not trailing_outputs:
        complete_code = str(reference_code or "").strip()
        if not complete_code:
            raise GeneratedPayloadError("terminalExplanation requires non-empty referenceCode.")
        return complete_code, list(range(1, complete_code.count("\n") + 2))
    answer = extract_source_sequence(reference_code, trailing_outputs[-1], trailing_outputs[0])
    start = reference_code.find(answer)
    first = reference_code.count("\n", 0, start) + 1
    return answer, list(range(first, first + answer.count("\n") + 1))

def is_print_statement(statement):
    return (
        isinstance(statement, ast.Expr)
        and isinstance(statement.value, ast.Call)
        and isinstance(statement.value.func, ast.Name)
        and statement.value.func.id == "print"
    )


def is_response_producing_statement(statement):
    if is_print_statement(statement):
        return True

    control_statements = (ast.If, ast.For, ast.While, ast.Try, ast.With)
    match_statement = getattr(ast, "Match", None)
    if match_statement is not None:
        control_statements += (match_statement,)
    return isinstance(statement, control_statements) and any(
        is_print_statement(candidate) for candidate in ast.walk(statement)
    )


def extract_source_sequence(source, first_statement, last_statement):
    lines = source.splitlines(keepends=True)
    start = sum(len(line) for line in lines[: first_statement.lineno - 1]) + first_statement.col_offset
    end = sum(len(line) for line in lines[: last_statement.end_lineno - 1]) + last_statement.end_col_offset
    return source[start:end]


def normalize_rubric(rubric):
    if not isinstance(rubric, dict):
        return {"allOf": [], "anyOf": [], "legacy": True}
    if "acceptedEvidence" in rubric and "allOf" not in rubric:
        return {"allOf": [], "anyOf": [], "legacy": True}

    for field in rubric:
        if field not in {"allOf", "anyOf"}:
            raise GeneratedPayloadError(f"unknown rubric field: {field}")

    all_of = normalize_requirements(rubric.get("allOf", []), "rubric.allOf")
    any_of = []
    for index, group in enumerate(require_list(rubric.get("anyOf", []), "rubric.anyOf")):
        if not isinstance(group, dict):
            raise GeneratedPayloadError(f"rubric.anyOf[{index}] must be an object.")
        unknown_fields = set(group) - {"allOf"}
        if unknown_fields:
            raise GeneratedPayloadError(f"unknown rubric field: {sorted(unknown_fields)[0]}")
        group_all_of = normalize_requirements(
            group.get("allOf", []),
            f"rubric.anyOf[{index}].allOf",
        )
        if not group_all_of:
            raise GeneratedPayloadError(f"rubric.anyOf[{index}].allOf must contain requirements.")
        any_of.append({"allOf": group_all_of})

    if not all_of and not any_of:
        raise GeneratedPayloadError("rubric must contain structural requirements.")
    return {"allOf": all_of, "anyOf": any_of}


def validate_block_reference_order(blocks):
    available_bindings = set()
    for block in blocks:
        available_bindings = validate_requirement_group(
            block["rubric"]["allOf"], available_bindings
        )
        alternatives = block["rubric"]["anyOf"]
        if not alternatives:
            continue
        branch_bindings = [
            validate_requirement_group(alternative["allOf"], available_bindings)
            for alternative in alternatives
        ]
        available_bindings = set.intersection(*branch_bindings)


def validate_requirement_group(requirements, available_bindings):
    bindings = set(available_bindings)
    for requirement in requirements:
        for field in BINDING_FIELDS:
            if field in requirement:
                bindings.add(requirement[field])
        for field in STRUCTURAL_REFERENCE_FIELDS:
            if field in requirement and requirement[field] not in bindings:
                raise GeneratedPayloadError(
                    f"reference {requirement[field]} must be declared before use."
                )
    return bindings


def require_list(value, label):
    if not isinstance(value, list):
        raise GeneratedPayloadError(f"{label} must be a list.")
    return value


def normalize_requirements(requirements, label):
    normalized = []
    for index, requirement in enumerate(require_list(requirements, label)):
        item_label = f"{label}[{index}]"
        if not isinstance(requirement, dict):
            raise GeneratedPayloadError(f"{item_label} must be an object.")
        requirement = dict(requirement)
        requirement_type = requirement.get("type")
        if requirement_type not in REQUIREMENT_FIELDS:
            raise GeneratedPayloadError(f"unknown rubric requirement type: {requirement_type}")
        requirement = {
            field: value
            for field, value in requirement.items()
            if value is not None
            or (field == "constant" and requirement_type in {"assignment", "comparison"})
        }
        if (
            requirement_type == "comparison"
            and "owner" in requirement
            and "ownerRef" not in requirement
        ):
            requirement["ownerRef"] = requirement.pop("owner")
        unknown_fields = set(requirement) - REQUIREMENT_FIELDS[requirement_type]
        if unknown_fields:
            raise GeneratedPayloadError(f"unknown rubric field: {sorted(unknown_fields)[0]}")
        required_field = REQUIRED_REQUIREMENT_FIELDS.get(requirement_type)
        if required_field and (
            not isinstance(requirement.get(required_field), str)
            or not requirement[required_field].strip()
        ):
            raise GeneratedPayloadError(f"{item_label} {required_field} must be a non-empty string.")
        for field in REFERENCE_FIELDS:
            if field in requirement and (
                not isinstance(requirement[field], str)
                or not requirement[field].strip()
            ):
                raise GeneratedPayloadError(f"{item_label} {field} must be a non-empty string.")
        selector_fields = MINIMUM_SELECTOR_FIELDS.get(requirement_type, set())
        if selector_fields and not any(field in requirement for field in selector_fields):
            raise GeneratedPayloadError(f"{item_label} must contain at least one selector.")
        if "constant" in requirement:
            constant = requirement["constant"]
            if constant is not None and not isinstance(constant, (str, int, float, bool)):
                raise GeneratedPayloadError(f"{item_label} constant must be a scalar JSON value.")
        if requirement_type == "ast_node" and requirement["node"] not in AST_NODE_NAMES:
            raise GeneratedPayloadError(f"{item_label} unsupported ast_node node: {requirement['node']}")
        if requirement_type == "comparison" and requirement["name"] not in COMPARISON_OPERATORS:
            raise GeneratedPayloadError(
                f"{item_label} unsupported comparison operator: {requirement['name']}"
            )
        if requirement_type == "comparison" and (
            not COMPARISON_REQUIRED_SELECTORS.issubset(requirement)
            or not any(field in requirement for field in COMPARISON_VARIABLE_SELECTORS)
        ):
            raise GeneratedPayloadError(
                f"{item_label} comparison must bind a variable, constant, and owner."
            )
        if requirement_type == "operator" and requirement["name"] not in OPERATOR_NAMES:
            raise GeneratedPayloadError(f"{item_label} unsupported operator: {requirement['name']}")
        if requirement_type == "accumulation":
            form = requirement.get("form")
            operator = requirement.get("operator")
            if "form" in requirement and (
                not isinstance(form, str) or not form.strip()
            ):
                raise GeneratedPayloadError(f"{item_label} form must be a non-empty string.")
            if "operator" in requirement and (
                not isinstance(operator, str) or not operator.strip()
            ):
                raise GeneratedPayloadError(f"{item_label} operator must be a non-empty string.")
            if isinstance(form, str):
                form = form.strip()
                requirement["form"] = form
            if isinstance(operator, str):
                operator = operator.strip()
                requirement["operator"] = operator
            if form is not None and form not in ACCUMULATION_FORMS:
                raise GeneratedPayloadError(f"{item_label} unsupported accumulation form: {form}")
            if operator == "+":
                requirement["form"] = "self_add"
                form = "self_add"
            elif operator == "+=":
                requirement["form"] = "augmented"
                form = "augmented"
            if form == "self_add" and operator is not None and operator != "+":
                raise GeneratedPayloadError(f"{item_label} self_add requires the + operator.")
            if form == "augmented" and operator is not None and operator != "+=":
                raise GeneratedPayloadError(f"{item_label} augmented requires the += operator.")
            if operator is not None and operator not in ACCUMULATION_OPERATORS:
                raise GeneratedPayloadError(f"{item_label} unsupported accumulation operator: {operator}")
        normalized.append(dict(requirement))
    return normalized
