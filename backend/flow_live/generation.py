import json

from .ai import MissingAIConfiguration
from .validation import (
    GeneratedPayloadError,
    assemble_generated_payload,
    normalize_generated_blocks,
    normalize_generated_explanations,
    normalize_generated_mermaid,
    normalize_generated_payload,
)


MAX_GENERATION_ATTEMPTS = 3
STAGED_GENERATION_METHODS = (
    "generate_mermaid",
    "generate_blocks",
    "generate_explanations",
)


class GenerationStageError(ValueError):
    def __init__(self, stage, detail):
        self.stage = stage
        self.detail = detail
        super().__init__(f"Falha na etapa de {stage}: {detail}")


def generate_complete_exercise(generator, prompt, reference_code, subject, examples):
    supplied_subject = str(subject or "").strip()
    normalized_subject = supplied_subject or "Sem assunto"
    if not all(callable(getattr(generator, method, None)) for method in STAGED_GENERATION_METHODS):
        return _generate_legacy_exercise(
            generator,
            prompt,
            reference_code,
            normalized_subject,
            examples,
        )

    mermaid = _generate_mermaid(generator, prompt, reference_code, normalized_subject)
    blocks = _generate_blocks(generator, prompt, reference_code, normalized_subject, mermaid)
    explanations = _generate_explanations(generator, reference_code, mermaid, blocks)

    try:
        assembled = assemble_generated_payload(
            prompt,
            reference_code,
            mermaid,
            blocks,
            explanations,
        )
    except GeneratedPayloadError as error:
        raise GenerationStageError("explicações", str(error)) from error

    return normalize_generated_payload(
        {
            **assembled,
            "title": _derive_title(supplied_subject, prompt),
            "subject": normalized_subject,
            "examples": examples or [],
        },
        fallback_prompt=prompt,
        fallback_code=reference_code,
    )


def _generate_mermaid(generator, prompt, reference_code, subject):
    generated = _call_stage(
        "fluxograma",
        generator.generate_mermaid,
        prompt,
        reference_code,
        subject,
    )
    repair = getattr(generator, "repair_generated_mermaid", None)

    for attempt in range(MAX_GENERATION_ATTEMPTS):
        try:
            return normalize_generated_mermaid(generated)
        except GeneratedPayloadError as error:
            if attempt == MAX_GENERATION_ATTEMPTS - 1 or not callable(repair):
                raise GenerationStageError("fluxograma", str(error)) from error
            invalid_mermaid = generated.get("mermaid", "") if isinstance(generated, dict) else ""
            generated = _call_stage(
                "fluxograma",
                repair,
                prompt,
                reference_code,
                subject,
                invalid_mermaid,
                str(error),
            )

    raise AssertionError("unreachable")


def _generate_blocks(generator, prompt, reference_code, subject, mermaid):
    generated = _call_stage(
        "blocos e critérios",
        generator.generate_blocks,
        prompt,
        reference_code,
        subject,
        mermaid,
    )
    repair = getattr(generator, "repair_generated_blocks", None)

    for attempt in range(MAX_GENERATION_ATTEMPTS):
        try:
            return normalize_generated_blocks(generated, mermaid)
        except GeneratedPayloadError as error:
            if attempt == MAX_GENERATION_ATTEMPTS - 1 or not callable(repair):
                raise GenerationStageError("blocos e critérios", str(error)) from error
            generated = _call_stage(
                "blocos e critérios",
                repair,
                prompt,
                reference_code,
                subject,
                mermaid,
                _extract_candidate_blocks(generated),
                str(error),
            )

    raise AssertionError("unreachable")


def _generate_explanations(generator, reference_code, mermaid, blocks):
    generated = _call_stage(
        "explicações",
        generator.generate_explanations,
        reference_code,
        mermaid,
        blocks,
    )
    repair = getattr(generator, "repair_generated_explanations", None)

    for attempt in range(MAX_GENERATION_ATTEMPTS):
        try:
            return normalize_generated_explanations(generated, blocks, reference_code)
        except GeneratedPayloadError as error:
            if attempt == MAX_GENERATION_ATTEMPTS - 1 or not callable(repair):
                raise GenerationStageError("explicações", str(error)) from error
            generated = _call_stage(
                "explicações",
                repair,
                reference_code,
                mermaid,
                blocks,
                generated,
                str(error),
            )

    raise AssertionError("unreachable")


def _generate_legacy_exercise(generator, prompt, reference_code, subject, examples):
    generated = generator.generate_exercise(prompt, reference_code, subject, examples)
    repair = getattr(generator, "repair_generated_exercise", None)

    for attempt in range(MAX_GENERATION_ATTEMPTS):
        try:
            return normalize_generated_payload(
                generated,
                fallback_prompt=prompt,
                fallback_code=reference_code,
            )
        except GeneratedPayloadError as error:
            if attempt == MAX_GENERATION_ATTEMPTS - 1 or not callable(repair):
                raise
            generated = repair(generated, str(error))

    raise AssertionError("unreachable")


def _call_stage(stage, operation, *args):
    try:
        return operation(*args)
    except MissingAIConfiguration:
        raise
    except json.JSONDecodeError as error:
        raise GenerationStageError(stage, "AI response was not valid JSON.") from error
    except GeneratedPayloadError as error:
        raise GenerationStageError(stage, str(error)) from error
    except Exception as error:
        detail = str(error).strip() or error.__class__.__name__
        raise GenerationStageError(stage, detail) from error


def _extract_candidate_blocks(generated):
    if not isinstance(generated, dict):
        return []
    blocks = generated.get("blocks")
    return blocks if isinstance(blocks, list) else []


def _derive_title(subject, prompt):
    if subject:
        return subject
    return next(
        (line.strip() for line in str(prompt or "").splitlines() if line.strip()),
        "Exercício",
    )
