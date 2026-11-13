import csv
import io
import json
import sqlite3

import pytest

from flow_live.ai import BlockExplanationServiceError, MissingAIConfiguration
from flow_live.app import create_app, normalize_regenerated_blocks


class FakeGenerator:
    def generate_exercise(self, prompt, reference_code, subject, examples):
        return {
            "title": "Dobro",
            "subject": subject or "Entrada",
            "prompt": prompt,
            "referenceCode": reference_code,
            "mermaid": 'flowchart TD\nA(["Início"])\nB[/"Ler número"/]\nC["Calcular dobro"]\nD(["Fim"])\nA --> B\nB --> C\nC --> D',
            "blocks": [
                {
                    "id": "read",
                    "mermaidNodeId": "B",
                    "label": "Ler número",
                    "kind": "input",
                    "rubric": {"allOf": [{"type": "call", "name": "input"}], "anyOf": []},
                    "hint": "Leia o número.",
                }
            ],
            "examples": examples,
        }


class RowFailureGenerator(FakeGenerator):
    def __init__(self):
        self.calls = []

    def generate_exercise(self, prompt, reference_code, subject, examples):
        self.calls.append((prompt, reference_code, subject, examples))
        if prompt == "Falha":
            raise json.JSONDecodeError("Expecting value", "not-json", 0)
        generated = super().generate_exercise(prompt, reference_code, subject, examples)
        return {**generated, "title": prompt}


class EquivalentSyntaxGenerator(FakeGenerator):
    def generate_exercise(self, prompt, reference_code, subject, examples):
        generated = super().generate_exercise(prompt, reference_code, subject, examples)
        return {
            **generated,
            "mermaid": f"```mermaid\n{generated['mermaid'].replace('flowchart TD', 'graph TD', 1)}\n```",
        }


class StagedGenerator:
    mermaid = (
        'flowchart TD\n'
        'A(["Início"])\n'
        'B[/"Ler número"/]\n'
        'C[/"Mostrar resultado"/]\n'
        'D(["Fim"])\n'
        'A --> B\n'
        'B --> C\n'
        'C --> D'
    )

    def __init__(
        self,
        block_failures=0,
        explanation_failures=0,
        persistent_stage=None,
        persistent_block_prompts=None,
    ):
        self.block_failures = block_failures
        self.explanation_failures = explanation_failures
        self.persistent_stage = persistent_stage
        self.persistent_block_prompts = set(persistent_block_prompts or [])
        self.calls = []

    def generate_mermaid(self, prompt, reference_code, subject):
        self.calls.append(("generate_mermaid", prompt, reference_code, subject))
        if self.persistent_stage == "fluxograma":
            return {"mermaid": "not a flowchart"}
        return {"mermaid": self.mermaid}

    def generate_blocks(self, prompt, reference_code, subject, mermaid):
        self.calls.append(("generate_blocks", prompt, reference_code, subject, mermaid))
        if (
            self.persistent_stage == "blocos"
            or prompt in self.persistent_block_prompts
            or self.block_failures > 0
        ):
            self.block_failures = max(0, self.block_failures - 1)
            return self._invalid_blocks()
        return self._valid_blocks()

    def repair_generated_blocks(
        self,
        prompt,
        reference_code,
        subject,
        mermaid,
        invalid_blocks,
        validation_error,
    ):
        self.calls.append(
            (
                "repair_generated_blocks",
                prompt,
                reference_code,
                subject,
                mermaid,
                invalid_blocks,
                validation_error,
            )
        )
        if self.persistent_stage == "blocos" or prompt in self.persistent_block_prompts:
            return self._invalid_blocks()
        return self._valid_blocks()

    def generate_explanations(self, prompt, reference_code, mermaid, blocks):
        self.calls.append(("generate_explanations", prompt, reference_code, mermaid, blocks))
        if self.persistent_stage == "explicações" or self.explanation_failures > 0:
            self.explanation_failures = max(0, self.explanation_failures - 1)
            return self._invalid_explanations()
        return self._valid_explanations()

    def repair_generated_explanations(
        self,
        reference_code,
        mermaid,
        blocks,
        invalid_explanations,
        validation_error,
    ):
        self.calls.append(
            (
                "repair_generated_explanations",
                reference_code,
                mermaid,
                blocks,
                invalid_explanations,
                validation_error,
            )
        )
        if self.persistent_stage == "explicações":
            return self._invalid_explanations()
        return self._valid_explanations()

    @staticmethod
    def _valid_blocks():
        return {
            "blocks": [
                {
                    "id": "read",
                    "mermaidNodeId": "B",
                    "label": "Ler número",
                    "kind": "input",
                    "rubric": {"allOf": [{"type": "call", "name": "input"}], "anyOf": []},
                    "hint": "Leia o número.",
                },
                {
                    "id": "show",
                    "mermaidNodeId": "C",
                    "label": "Mostrar resultado",
                    "kind": "output",
                    "rubric": {"allOf": [{"type": "call", "name": "print"}], "anyOf": []},
                    "hint": "Mostre o resultado.",
                },
            ]
        }

    @classmethod
    def _invalid_blocks(cls):
        return {"blocks": cls._valid_blocks()["blocks"][:-1]}

    @staticmethod
    def _valid_explanations():
        return {
            "explanations": [
                {
                    "id": "read",
                    "summary": "Lê o número.",
                    "pythonSnippet": "n = int(input())",
                    "sourceLines": [1],
                    "steps": ["Solicita um valor.", "Converte o valor para inteiro."],
                },
                {
                    "id": "show",
                    "summary": "Mostra o dobro.",
                    "pythonSnippet": "print(n * 2)",
                    "sourceLines": [2],
                    "steps": ["Calcula o dobro.", "Exibe o resultado."],
                },
            ],
        }

    @classmethod
    def _invalid_explanations(cls):
        payload = cls._valid_explanations()
        payload["explanations"] = payload["explanations"][:-1]
        return payload


class StrictBlockRepairGenerator(StagedGenerator):
    def __init__(self):
        super().__init__(block_failures=1)
        self.repair_candidates = []

    def repair_generated_blocks(
        self,
        prompt,
        reference_code,
        subject,
        mermaid,
        invalid_blocks,
        validation_error,
    ):
        if not isinstance(invalid_blocks, list):
            raise TypeError("invalid_blocks must be a list")
        self.repair_candidates.append(invalid_blocks)
        return super().repair_generated_blocks(
            prompt,
            reference_code,
            subject,
            mermaid,
            invalid_blocks,
            validation_error,
        )


class MermaidRepairGenerator(StagedGenerator):
    def __init__(self):
        super().__init__()
        self.mermaid_repairs = []

    def generate_mermaid(self, prompt, reference_code, subject):
        self.calls.append(("generate_mermaid", prompt, reference_code, subject))
        return {"mermaid": 'flowchart TD\nA(["Início"])\nA --> principal'}

    def repair_generated_mermaid(
        self, prompt, reference_code, subject, invalid_mermaid, validation_error
    ):
        self.calls.append(
            (
                "repair_generated_mermaid",
                prompt,
                reference_code,
                subject,
                invalid_mermaid,
                validation_error,
            )
        )
        self.mermaid_repairs.append((invalid_mermaid, validation_error))
        return {"mermaid": self.mermaid}


class UnexpectedStageFailureGenerator(StagedGenerator):
    def generate_blocks(self, prompt, reference_code, subject, mermaid):
        if prompt == "Falha inesperada":
            raise RuntimeError("provedor indisponível")
        if prompt == "Falha no reparo":
            self.calls.append(("generate_blocks", prompt, reference_code, subject, mermaid))
            return self._invalid_blocks()
        return super().generate_blocks(prompt, reference_code, subject, mermaid)

    def repair_generated_blocks(
        self,
        prompt,
        reference_code,
        subject,
        mermaid,
        invalid_blocks,
        validation_error,
    ):
        if prompt == "Falha no reparo":
            raise RuntimeError("reparo indisponível")
        return super().repair_generated_blocks(
            prompt,
            reference_code,
            subject,
            mermaid,
            invalid_blocks,
            validation_error,
        )


def staged_request_payload(prompt="Leia um número e mostre o dobro."):
    return {
        "subject": "Entrada",
        "prompt": prompt,
        "referenceCode": "n = int(input())\nprint(n * 2)",
        "examples": [{"label": "Cinco", "stdin": "5\n", "expected_stdout": "10\n"}],
    }


def canonical_exercise_fixture():
    payload = {
        "title": "Dobro",
        "subject": "Entrada",
        "prompt": "Leia um número e mostre o dobro.",
        "referenceCode": "n = int(input())\nprint(n * 2)",
        "mermaid": 'flowchart TD\nA(["Início"])\nB[/"Ler número"/]\nC["Mostrar resultado"]\nD(["Fim"])\nA --> B\nB --> C\nC --> D',
        "blocks": [
            {
                "id": "read",
                "mermaidNodeId": "B",
                "label": "Ler número",
                "kind": "input",
                "rubric": {"allOf": [{"type": "call", "name": "input"}], "anyOf": []},
                "hint": "Leia o número.",
                "explanation": {
                    "summary": "Lê o número.",
                    "pythonSnippet": "n = int(input())",
                    "sourceLines": [1],
                    "steps": ["Solicita um valor.", "Converte o valor para inteiro."],
                },
            },
            {
                "id": "show",
                "mermaidNodeId": "C",
                "label": "Mostrar resultado",
                "kind": "output",
                "rubric": {"allOf": [{"type": "call", "name": "print"}], "anyOf": []},
                "hint": "Mostre o resultado.",
                "explanation": {
                    "summary": "Mostra o dobro.",
                    "pythonSnippet": "print(n * 2)",
                    "sourceLines": [2],
                    "steps": ["Calcula o dobro.", "Exibe o resultado."],
                },
            },
        ],
        "terminalExplanation": {
            "summary": "Encerra mostrando o resultado.",
            "finalAnswer": "print(n * 2)",
            "sourceLines": [2],
            "steps": ["Calcula o dobro.", "Exibe a resposta final."],
        },
        "examples": [],
    }
    return {
        "title": payload["title"],
        "subject": {"name": payload["subject"]},
        "prompt": payload["prompt"],
        "referenceCode": payload["referenceCode"],
        "mermaid": payload["mermaid"],
        "blocks": payload["blocks"],
        "generationPayload": payload,
    }


def test_normalize_regenerated_blocks_keeps_canonical_explanations():
    exercise = canonical_exercise_fixture()
    generated = {
        "blocks": [
            {
                "id": "read",
                "mermaidNodeId": "B",
                "label": "Ler número",
                "kind": "input",
                "rubric": {"allOf": [{"type": "call", "name": "input"}], "anyOf": []},
                "hint": "Leia o número.",
            },
            {
                "id": "show",
                "mermaidNodeId": "C",
                "label": "Mostrar resultado",
                "kind": "output",
                "rubric": {"allOf": [{"type": "call", "name": "print"}], "anyOf": []},
                "hint": "Mostre o resultado.",
            },
        ]
    }

    blocks = normalize_regenerated_blocks(exercise, generated)

    assert blocks[0]["explanation"] == exercise["blocks"][0]["explanation"]
    assert blocks[1]["explanation"] == exercise["blocks"][1]["explanation"]


class InvalidJsonGenerator:
    def generate_exercise(self, prompt, reference_code, subject, examples):
        raise json.JSONDecodeError("Expecting value", "not-json", 0)


class FakeAssistant(FakeGenerator):
    def regenerate_rubrics(self, exercise):
        return {
            "blocks": [
                {
                    "id": "read",
                    "mermaidNodeId": "B",
                    "label": "Ler número",
                    "kind": "input",
                    "rubric": {
                        "allOf": [{"type": "call", "name": "input", "targetBind": "number"}],
                        "anyOf": [],
                    },
                    "hint": "Leia o número.",
                }
            ]
        }

    def revise_rubrics(self, exercise, candidate_blocks, failures):
        return self.regenerate_rubrics(exercise)

    def create_hint(self, exercise, student_code, pending_blocks):
        return f"Dica para {pending_blocks[0]['label']}: pense na entrada."

    def create_block_explanation(self, exercise, block, student_code, block_state):
        return f"{block['label']} está em {block_state}."

    def create_final_review(self, exercise, student_code, run_result):
        return "Sua solução está no caminho certo, mas confira a saída esperada."

    def generate_student_flow(self, exercise, student_code):
        return {
            "mermaid": (
                'flowchart TD\n'
                'S1(["Início"])\n'
                'S2[/"Ler nota"/]\n'
                'S3(["Fim"])\n'
                'S1 --> S2\n'
                'S2 --> S3'
            ),
            "nodes": [
                {"id": "S1", "label": "Início", "kind": "start", "lines": [], "evidence": []},
                {
                    "id": "S2",
                    "label": "Ler nota",
                    "kind": "input",
                    "lines": [1],
                    "evidence": [{"type": "call", "name": "input"}],
                },
                {"id": "S3", "label": "Fim", "kind": "end", "lines": [], "evidence": []},
            ],
            "edges": [
                {"from": "S1", "to": "S2", "label": ""},
                {"from": "S2", "to": "S3", "label": ""},
            ],
            "comparison": {
                "matches": [
                    {"studentNodeId": "S2", "referenceNodeId": "B", "reason": "Ambos leem uma entrada."}
                ],
                "missingReferenceNodeIds": [],
                "extraStudentNodeIds": [],
                "pathDifferences": [],
                "summary": "O aluno ainda não calcula o dobro.",
            },
        }


class MissingAIStudentFlowAssistant(FakeAssistant):
    def generate_student_flow(self, exercise, student_code):
        raise MissingAIConfiguration("OPENAI_API_KEY is not configured.")


class MissingAIRubricAssistant(FakeAssistant):
    def regenerate_rubrics(self, exercise):
        raise MissingAIConfiguration("OPENAI_API_KEY is not configured.")


class InvalidRubricAssistant(FakeAssistant):
    def __init__(self, rubric):
        self.rubric = rubric

    def regenerate_rubrics(self, exercise):
        block = super().regenerate_rubrics(exercise)["blocks"][0]
        return {"blocks": [{**block, "rubric": self.rubric}]}


class RepairingRubricAssistant(FakeAssistant):
    def __init__(self):
        self.repair_error = None
        self.repair_blocks = None

    def regenerate_rubrics(self, exercise):
        block = super().regenerate_rubrics(exercise)["blocks"][0]
        invalid_rubric = {
            "allOf": [
                {
                    "type": "call",
                    "name": "input",
                    "targetBind": "number",
                    "afterRef": "total_initialization",
                }
            ],
            "anyOf": [],
        }
        return {"blocks": [{**block, "rubric": invalid_rubric}]}

    def repair_rubrics(self, exercise, invalid_blocks, validation_error):
        self.repair_error = validation_error
        self.repair_blocks = invalid_blocks
        repaired = super().regenerate_rubrics(exercise)
        repaired["blocks"][0].pop("hint")
        return repaired


class RetryingRubricAssistant(RepairingRubricAssistant):
    def __init__(self):
        super().__init__()
        self.repair_calls = []

    def repair_rubrics(self, exercise, invalid_blocks, validation_error):
        self.repair_calls.append(validation_error)
        if len(self.repair_calls) == 1:
            block = FakeAssistant.regenerate_rubrics(self, exercise)["blocks"][0]
            invalid_rubric = {
                "allOf": [
                    {
                        "type": "call",
                        "name": "input",
                        "targetBind": "number",
                        "parentRef": "sales_loop",
                    }
                ],
                "anyOf": [],
            }
            return {"blocks": [{**block, "rubric": invalid_rubric}]}
        return FakeAssistant.regenerate_rubrics(self, exercise)


class PersistentInvalidRelationAssistant(FakeAssistant):
    def __init__(self):
        self.repair_calls = 0

    def regenerate_rubrics(self, exercise):
        block = super().regenerate_rubrics(exercise)["blocks"][0]
        rubric = {
            "allOf": [
                {
                    "type": "call",
                    "name": "input",
                    "targetBind": "number",
                    "parentRef": "sales_loop",
                }
            ],
            "anyOf": [],
        }
        return {"blocks": [{**block, "rubric": rubric}]}

    def repair_rubrics(self, exercise, invalid_blocks, validation_error):
        self.repair_calls += 1
        return self.regenerate_rubrics(exercise)


class RenamedRubricBlockAssistant(FakeAssistant):
    def regenerate_rubrics(self, exercise):
        block = super().regenerate_rubrics(exercise)["blocks"][0]
        return {"blocks": [{**block, "label": "Outro passo"}]}


class SalesRubricAssistant(FakeGenerator):
    def regenerate_rubrics(self, exercise):
        return {
            "blocks": [
                {
                    "id": "read",
                    "mermaidNodeId": "B",
                    "label": "Ler valor",
                    "kind": "input",
                    "rubric": {
                        "allOf": [
                            {
                                "type": "call",
                                "name": "input",
                                "targetBind": "sale",
                                "bindOccurrence": "first_read",
                            }
                        ],
                        "anyOf": [],
                    },
                    "hint": "Leia o proximo valor.",
                },
                {
                    "id": "loop",
                    "mermaidNodeId": "C",
                    "label": "Repetir enquanto houver valor",
                    "kind": "decision",
                    "rubric": {
                        "allOf": [
                            {
                                "type": "ast_node",
                                "node": "While",
                                "bindNode": "salesLoop",
                                "afterRef": "first_read",
                            },
                            {
                                "type": "comparison",
                                "name": "!=",
                                "constant": 0,
                                "variableRef": "sale",
                                "ownerRef": "salesLoop",
                            },
                        ],
                        "anyOf": [],
                    },
                    "hint": "Compare o valor lido com zero.",
                },
                {
                    "id": "accumulate",
                    "mermaidNodeId": "D",
                    "label": "Somar valor",
                    "kind": "process",
                    "rubric": {
                        "allOf": [
                            {
                                "type": "accumulation",
                                "targetBind": "total",
                                "sourceRef": "sale",
                                "operator": "+=",
                                "form": "augmented",
                                "bindOccurrence": "sum_step",
                                "parentRef": "salesLoop",
                            },
                        ],
                        "anyOf": [
                            {
                                "allOf": [
                                    {
                                        "type": "call",
                                        "name": "input",
                                        "targetRef": "sale",
                                        "parentRef": "salesLoop",
                                        "afterRef": "sum_step",
                                    }
                                ]
                            },
                            {
                                "allOf": [
                                    {
                                        "type": "accumulation",
                                        "targetRef": "total",
                                        "sourceRef": "sale",
                                        "operator": "+",
                                        "form": "self_add",
                                        "bindOccurrence": "sum_step",
                                        "parentRef": "salesLoop",
                                    }
                                    ,
                                    {
                                        "type": "call",
                                        "name": "input",
                                        "targetRef": "sale",
                                        "parentRef": "salesLoop",
                                        "afterRef": "sum_step",
                                    },
                                ]
                            },
                        ],
                    },
                    "hint": "Atualize o total e leia novamente no laco.",
                },
                {
                    "id": "output",
                    "mermaidNodeId": "E",
                    "label": "Mostrar total",
                    "kind": "output",
                    "rubric": {
                        "allOf": [
                            {
                                "type": "output_text",
                                "value": "Total arrecadado:",
                                "afterRef": "salesLoop",
                                "outsideRef": "salesLoop",
                            }
                        ],
                        "anyOf": [],
                    },
                    "hint": "Mostre o total ao terminar.",
                },
            ]
        }


class InvalidStudentFlowAssistant(FakeAssistant):
    def generate_student_flow(self, exercise, student_code):
        return {"mermaid": "not a flowchart"}


class InvalidJsonStudentFlowAssistant(FakeAssistant):
    def generate_student_flow(self, exercise, student_code):
        raise json.JSONDecodeError("Expecting value", "not-json", 0)


class TerminalReferenceStudentFlowAssistant(FakeAssistant):
    def generate_student_flow(self, exercise, student_code):
        payload = super().generate_student_flow(exercise, student_code)
        payload["comparison"]["matches"][0]["referenceNodeId"] = "A"
        return payload


@pytest.fixture()
def client(tmp_path):
    app = create_app(
        {
            "TESTING": True,
            "DATABASE_PATH": str(tmp_path / "db.sqlite"),
            "GENERATOR": FakeGenerator(),
            "ASSISTANT": None,
        }
    )
    return app.test_client()


@pytest.fixture()
def assistant_client(tmp_path):
    app = create_app(
        {
            "TESTING": True,
            "DATABASE_PATH": str(tmp_path / "db.sqlite"),
            "GENERATOR": FakeGenerator(),
            "ASSISTANT": FakeAssistant(),
        }
    )
    return app.test_client()


def create_approved_exercise(client):
    created = client.post(
        "/api/exercises/drafts",
        json={
            "subject": "Entrada",
            "prompt": "Leia um número e mostre o dobro.",
            "referenceCode": "n = int(input())\nprint(n * 2)",
            "examples": [],
        },
    ).get_json()["exercise"]
    client.post(f"/api/exercises/{created['id']}/approve")
    return created["id"]


def create_catalog_exercise(client, title, subject):
    created = client.post(
        "/api/exercises/drafts",
        json={
            "subject": subject,
            "prompt": f"Resolva {title}.",
            "referenceCode": "n = int(input())\nprint(n)",
            "examples": [],
        },
    ).get_json()["exercise"]
    payload = created["generationPayload"]
    payload["title"] = title
    payload["subject"] = subject
    updated = client.put(f"/api/exercises/{created['id']}", json=payload)
    assert updated.status_code == 200
    client.post(f"/api/exercises/{created['id']}/approve")
    return client.get(f"/api/exercises/{created['id']}").get_json()["exercise"]


def test_catalog_lists_all_exercises_in_pages_and_filters_by_subject(client):
    entry = create_catalog_exercise(client, "Leitura", "Entrada")
    for index in range(20):
        create_catalog_exercise(client, f"Questão {index:02d}", "Repetição")

    first_page = client.get("/api/catalog/exercises?page=1&perPage=20")
    second_page = client.get("/api/catalog/exercises?page=2&perPage=20")
    filtered = client.get(
        f"/api/catalog/exercises?subjectId={entry['subject']['id']}"
    )

    assert first_page.status_code == 200
    assert first_page.get_json()["total"] == 21
    assert first_page.get_json()["totalPages"] == 2
    assert len(first_page.get_json()["exercises"]) == 20
    assert {subject["name"] for subject in first_page.get_json()["subjects"]} == {
        "Entrada",
        "Repetição",
    }
    assert len(second_page.get_json()["exercises"]) == 1
    assert [item["id"] for item in filtered.get_json()["exercises"]] == [entry["id"]]


def test_catalog_language_filter_keeps_legacy_questions_in_portuguese(client):
    entry = create_catalog_exercise(client, "Leitura", "Entrada")
    pt = client.get('/api/catalog/exercises?language=pt')
    en = client.get('/api/catalog/exercises?language=en')
    assert [item['id'] for item in pt.get_json()['exercises']] == [entry['id']]
    assert en.get_json()['exercises'] == []
    assert en.get_json()['subjects'] == []
    assert client.get('/api/catalog/exercises?language=fr').status_code == 400


@pytest.mark.parametrize(
    "query",
    ["page=0", "page=abc", "perPage=0", "perPage=101", "perPage=abc"],
)
def test_catalog_rejects_invalid_pagination_values(client, query):
    response = client.get(f"/api/catalog/exercises?{query}")

    assert response.status_code == 400


def test_catalog_deletes_selected_exercises_reviews_and_empty_batches(client):
    first = create_catalog_exercise(client, "Excluir", "Entrada")
    second = create_catalog_exercise(client, "Manter", "Repetição")
    batch = client.post(
        "/api/evaluator/batches",
        json={"name": "Lote da questão excluída", "exerciseIds": [first["id"]]},
    ).get_json()["batch"]
    session = client.post(
        "/api/evaluator/access",
        json={"accessCode": batch["accessCode"], "reviewerName": "Ana"},
    ).get_json()["session"]
    client.put(
        f"/api/evaluator/sessions/{session['id']}/reviews/{first['id']}",
        json={"opinion": "Fluxograma coerente."},
    )
    client.put(
        f"/api/evaluator/sessions/{session['id']}/reviews/{first['id']}/blocks/read",
        json={"decision": "correct", "observation": ""},
    )

    deleted = client.delete("/api/exercises", json={"exerciseIds": [first["id"]]})

    assert deleted.status_code == 200
    assert deleted.get_json()["deletedExerciseIds"] == [first["id"]]
    assert deleted.get_json()["deletedReviewCount"] == 2
    assert deleted.get_json()["deletedBatchIds"] == [batch["id"]]
    assert client.get(f"/api/exercises/{first['id']}").status_code == 404
    assert client.get(f"/api/exercises/{second['id']}").status_code == 200
    assert client.get("/api/evaluator/batches").get_json()["batches"] == []


def test_catalog_ignores_unknown_exercises_when_deleting(client):
    exercise = create_catalog_exercise(client, "Existe", "Entrada")

    deleted = client.delete("/api/exercises", json={"exerciseIds": ["ausente", exercise["id"]]})

    assert deleted.status_code == 200
    assert deleted.get_json()["deletedExerciseIds"] == [exercise["id"]]
    assert client.get(f"/api/exercises/{exercise['id']}").status_code == 404


def test_catalog_keeps_campaigns_that_still_have_other_exercises(client):
    first = create_catalog_exercise(client, "Excluir", "Entrada")
    second = create_catalog_exercise(client, "Manter", "Repetição")
    batch = client.post(
        "/api/evaluator/batches",
        json={"name": "Lote misto", "exerciseIds": [first["id"], second["id"]]},
    ).get_json()["batch"]

    deleted = client.delete("/api/exercises", json={"exerciseIds": [first["id"]]})

    assert deleted.status_code == 200
    assert deleted.get_json()["deletedBatchIds"] == []
    assert client.get("/api/evaluator/batches").get_json()["batches"] == [
        {**batch, "exerciseCount": 1, "reviewerProgress": []}
    ]


def legacy_sales_payload():
    blocks = [
        ("read", "B", "Ler valor", "input"),
        ("loop", "C", "Repetir enquanto houver valor", "decision"),
        ("accumulate", "D", "Somar valor", "process"),
        ("output", "E", "Mostrar total", "output"),
    ]
    return {
        "title": "Arrecadacao de vendas",
        "subject": "Lacos",
        "prompt": "Leia valores ate receber zero e mostre o total arrecadado.",
        "referenceCode": (
            "valor = int(input())\n"
            "total = 0\n"
            "while valor != 0:\n"
            "    total += valor\n"
            "    valor = int(input())\n"
            "print(\"Total arrecadado:\", total)"
        ),
        "mermaid": "flowchart TD\nB[Entrada]\nC[Loop]\nD[Acumular]\nE[Saida]",
        "blocks": [
            {
                "id": block_id,
                "mermaidNodeId": node_id,
                "label": label,
                "kind": kind,
                "rubric": {"acceptedEvidence": [{"type": "call", "name": "input"}]},
                "hint": "Siga o fluxo de vendas.",
            }
            for block_id, node_id, label, kind in blocks
        ],
        "examples": [],
    }


def test_create_app_uses_configured_database_path(monkeypatch, tmp_path):
    arguments = []
    created = object()

    def fake_create_store(database_url, database_path):
        arguments.append((database_url, database_path))
        return created

    monkeypatch.setattr("flow_live.app.create_store", fake_create_store)

    create_app(
        {
            "TESTING": True,
            "DATABASE_PATH": str(tmp_path / "configured.sqlite"),
            "GENERATOR": FakeGenerator(),
            "ASSISTANT": None,
        }
    )

    assert arguments == [(None, str(tmp_path / "configured.sqlite"))]


def test_create_draft_approve_and_fetch_for_practice(client):
    created = client.post(
        "/api/exercises/drafts",
        json={
            "subject": "Entrada",
            "prompt": "Leia um número e mostre o dobro.",
            "referenceCode": "n = int(input())\nprint(n * 2)",
            "examples": [{"label": "Cinco", "stdin": "5\n", "expected_stdout": "10\n"}],
        },
    )

    assert created.status_code == 201
    draft = created.get_json()["exercise"]
    assert draft["status"] == "draft"
    assert draft["blocks"][0]["mermaidNodeId"] == "B"

    approved = client.post(f"/api/exercises/{draft['id']}/approve")
    assert approved.status_code == 200
    assert approved.get_json()["exercise"]["status"] == "approved"

    subjects = client.get("/api/subjects").get_json()["subjects"]
    assert subjects[0]["name"] == "Entrada"
    exercises = client.get(f"/api/subjects/{subjects[0]['id']}/exercises").get_json()["exercises"]
    assert exercises[0]["title"] == "Dobro"
    practice = client.get(f"/api/exercises/{draft['id']}").get_json()["exercise"]
    assert practice["examples"][0]["expected_stdout"] == "10\n"


def test_create_draft_assembles_the_complete_staged_payload(tmp_path):
    generator = StagedGenerator()
    app = create_app(
        {
            "TESTING": True,
            "DATABASE_PATH": str(tmp_path / "db.sqlite"),
            "GENERATOR": generator,
            "ASSISTANT": None,
        }
    )

    response = app.test_client().post("/api/exercises/drafts", json=staged_request_payload())

    assert response.status_code == 201
    draft = response.get_json()["exercise"]
    assert draft["status"] == "draft"
    assert draft["title"] == "Entrada"
    assert draft["subject"]["name"] == "Entrada"
    assert [
        {key: example[key] for key in ("label", "stdin", "expected_stdout", "is_suggested")}
        for example in draft["examples"]
    ] == [
        {
            "label": "Cinco",
            "stdin": "5\n",
            "expected_stdout": "10\n",
            "is_suggested": True,
        }
    ]
    assert [block["id"] for block in draft["blocks"]] == ["read", "show"]
    assert draft["blocks"][0]["explanation"]["pythonSnippet"] == "n = int(input())"
    assert draft["terminalExplanation"]["finalAnswer"] == "n = int(input())\nprint(n * 2)"
    assert [call[0] for call in generator.calls] == [
        "generate_mermaid",
        "generate_blocks",
        "generate_explanations",
    ]


def test_create_draft_rejects_invalid_staged_blocks_without_repair(tmp_path):
    generator = StrictBlockRepairGenerator()
    app = create_app(
        {
            "TESTING": True,
            "DATABASE_PATH": str(tmp_path / "db.sqlite"),
            "GENERATOR": generator,
            "ASSISTANT": None,
        }
    )

    response = app.test_client().post("/api/exercises/drafts", json=staged_request_payload())

    assert response.status_code == 422
    call_names = [call[0] for call in generator.calls]
    assert call_names.count("generate_mermaid") == 1
    assert call_names.count("generate_blocks") == 1
    assert call_names.count("repair_generated_blocks") == 0
    assert call_names.count("generate_explanations") == 0
    assert generator.repair_candidates == []


def test_create_draft_rejects_invalid_mermaid_without_repair(tmp_path):
    generator = MermaidRepairGenerator()
    app = create_app(
        {
            "TESTING": True,
            "DATABASE_PATH": str(tmp_path / "db.sqlite"),
            "GENERATOR": generator,
            "ASSISTANT": None,
        }
    )

    response = app.test_client().post("/api/exercises/drafts", json=staged_request_payload())

    assert response.status_code == 422
    assert [call[0] for call in generator.calls] == ["generate_mermaid"]
    assert generator.mermaid_repairs == []


def test_create_draft_rejects_invalid_staged_explanations_without_repair(tmp_path):
    generator = StagedGenerator(explanation_failures=1)
    app = create_app(
        {
            "TESTING": True,
            "DATABASE_PATH": str(tmp_path / "db.sqlite"),
            "GENERATOR": generator,
            "ASSISTANT": None,
        }
    )

    response = app.test_client().post("/api/exercises/drafts", json=staged_request_payload())

    assert response.status_code == 422
    call_names = [call[0] for call in generator.calls]
    assert call_names.count("generate_mermaid") == 1
    assert call_names.count("generate_blocks") == 1
    assert call_names.count("generate_explanations") == 1
    assert call_names.count("repair_generated_explanations") == 0


def test_create_draft_derives_title_from_the_first_prompt_line_without_a_subject(tmp_path):
    app = create_app(
        {
            "TESTING": True,
            "DATABASE_PATH": str(tmp_path / "db.sqlite"),
            "GENERATOR": StagedGenerator(),
            "ASSISTANT": None,
        }
    )
    payload = staged_request_payload("Primeira linha significativa\nDetalhes adicionais")
    payload.pop("subject")

    response = app.test_client().post("/api/exercises/drafts", json=payload)

    assert response.status_code == 201
    exercise = response.get_json()["exercise"]
    assert exercise["title"] == "Primeira linha significativa"
    assert exercise["subject"]["name"] == "Sem assunto"


@pytest.mark.parametrize(
    ("stage", "label"),
    [
        ("fluxograma", "fluxograma"),
        ("blocos", "blocos e critérios"),
        ("explicações", "explicações"),
    ],
)
def test_create_draft_reports_persistent_stage_errors_without_saving(
    tmp_path,
    stage,
    label,
):
    database_path = tmp_path / "db.sqlite"
    app = create_app(
        {
            "TESTING": True,
            "DATABASE_PATH": str(database_path),
            "GENERATOR": StagedGenerator(persistent_stage=stage),
            "ASSISTANT": None,
        }
    )

    response = app.test_client().post("/api/exercises/drafts", json=staged_request_payload())

    assert response.status_code == 422
    assert label in response.get_json()["error"]
    with sqlite3.connect(database_path) as connection:
        assert connection.execute("select count(*) from exercises").fetchone()[0] == 0


def test_update_draft_before_approval(client):
    created = client.post(
        "/api/exercises/drafts",
        json={
            "subject": "Entrada",
            "prompt": "Leia um número.",
            "referenceCode": "n = input()",
            "examples": [],
        },
    ).get_json()["exercise"]

    response = client.put(
        f"/api/exercises/{created['id']}",
        json={
            **created["generationPayload"],
            "title": "Leitura simples",
            "subject": "Variáveis",
            "examples": [],
        },
    )

    assert response.status_code == 200
    assert response.get_json()["exercise"]["title"] == "Leitura simples"


def test_regenerate_rubrics_updates_only_blocks(assistant_client):
    exercise_id = create_approved_exercise(assistant_client)
    before = assistant_client.get(f"/api/exercises/{exercise_id}").get_json()["exercise"]

    response = assistant_client.post(f"/api/exercises/{exercise_id}/rubrics/regenerate")

    assert response.status_code == 200
    updated = response.get_json()["exercise"]
    assert updated["blocks"][0]["rubric"] == {
        "allOf": [{"type": "call", "name": "input", "targetBind": "number"}],
        "anyOf": [],
    }
    for field in (
        "status",
        "title",
        "subject",
        "prompt",
        "referenceCode",
        "mermaid",
        "examples",
        "approved_at",
    ):
        assert updated[field] == before[field]
    assert updated["generationPayload"] == {
        **before["generationPayload"],
        "blocks": updated["blocks"],
    }


def test_rubric_candidate_does_not_replace_blocks_until_commit(assistant_client):
    exercise_id = create_approved_exercise(assistant_client)
    before = assistant_client.get(f"/api/exercises/{exercise_id}").get_json()["exercise"]

    response = assistant_client.post(f"/api/exercises/{exercise_id}/rubrics/candidate")

    assert response.status_code == 201
    candidate = response.get_json()["candidate"]
    assert candidate["blocks"][0]["rubric"]["allOf"][0]["targetBind"] == "number"
    assert assistant_client.get(f"/api/exercises/{exercise_id}").get_json()["exercise"] == before

    committed = assistant_client.post(
        f"/api/exercises/{exercise_id}/rubrics/candidate/{candidate['token']}/commit"
    )
    assert committed.status_code == 200
    assert committed.get_json()["exercise"]["blocks"][0]["rubric"]["allOf"][0]["targetBind"] == "number"


def test_rubric_candidate_rejects_invalid_result_without_repair(tmp_path):
    assistant = RepairingRubricAssistant()
    app = create_app(
        {
            "TESTING": True,
            "DATABASE_PATH": str(tmp_path / "db.sqlite"),
            "GENERATOR": FakeGenerator(),
            "ASSISTANT": assistant,
        }
    )
    candidate_client = app.test_client()
    exercise_id = create_approved_exercise(candidate_client)

    response = candidate_client.post(f"/api/exercises/{exercise_id}/rubrics/candidate")

    assert response.status_code == 422
    assert assistant.repair_error is None
    assert assistant.repair_blocks is None


def test_regenerate_rubrics_rejects_invalid_result_without_repair(tmp_path):
    assistant = RepairingRubricAssistant()
    app = create_app(
        {
            "TESTING": True,
            "DATABASE_PATH": str(tmp_path / "db.sqlite"),
            "GENERATOR": FakeGenerator(),
            "ASSISTANT": assistant,
        }
    )
    repair_client = app.test_client()
    exercise_id = create_approved_exercise(repair_client)

    response = repair_client.post(f"/api/exercises/{exercise_id}/rubrics/regenerate")

    assert response.status_code == 422
    assert assistant.repair_error is None
    assert assistant.repair_blocks is None


def test_regenerate_rubrics_never_starts_a_second_api_attempt(tmp_path):
    assistant = RetryingRubricAssistant()
    app = create_app(
        {
            "TESTING": True,
            "DATABASE_PATH": str(tmp_path / "db.sqlite"),
            "GENERATOR": FakeGenerator(),
            "ASSISTANT": assistant,
        }
    )
    retry_client = app.test_client()
    exercise_id = create_approved_exercise(retry_client)

    response = retry_client.post(f"/api/exercises/{exercise_id}/rubrics/regenerate")

    assert response.status_code == 422
    assert assistant.repair_calls == []


def test_regenerate_rubrics_does_not_accept_an_invalid_result_through_fallback(tmp_path):
    assistant = PersistentInvalidRelationAssistant()
    app = create_app(
        {
            "TESTING": True,
            "DATABASE_PATH": str(tmp_path / "db.sqlite"),
            "GENERATOR": FakeGenerator(),
            "ASSISTANT": assistant,
        }
    )
    fallback_client = app.test_client()
    exercise_id = create_approved_exercise(fallback_client)

    response = fallback_client.post(f"/api/exercises/{exercise_id}/rubrics/regenerate")

    assert response.status_code == 422
    assert assistant.repair_calls == 0


def test_regenerate_rubrics_persists_the_complete_sales_flow_contract(tmp_path):
    app = create_app(
        {
            "TESTING": True,
            "DATABASE_PATH": str(tmp_path / "db.sqlite"),
            "GENERATOR": FakeGenerator(),
            "ASSISTANT": SalesRubricAssistant(),
        }
    )
    sales_client = app.test_client()
    store = app.extensions["exercise_store"]
    exercise_id = store.create_draft(legacy_sales_payload())
    store.approve_exercise(exercise_id)

    before = sales_client.get(f"/api/exercises/{exercise_id}").get_json()["exercise"]
    response = sales_client.post(f"/api/exercises/{exercise_id}/rubrics/regenerate")

    assert response.status_code == 200
    updated = response.get_json()["exercise"]
    assert [block["id"] for block in updated["blocks"]] == ["read", "loop", "accumulate", "output"]
    assert updated["blocks"][1]["rubric"]["allOf"][1] == {
        "type": "comparison",
        "name": "!=",
        "constant": 0,
        "variableRef": "sale",
        "ownerRef": "salesLoop",
    }
    assert updated["blocks"][0]["rubric"]["allOf"][0]["bindOccurrence"] == "first_read"
    assert updated["blocks"][1]["rubric"]["allOf"][0]["afterRef"] == "first_read"
    assert updated["blocks"][2]["rubric"]["allOf"] == [
        {
            "type": "accumulation",
            "targetBind": "total",
            "sourceRef": "sale",
            "operator": "+=",
            "form": "augmented",
            "bindOccurrence": "sum_step",
            "parentRef": "salesLoop",
        },
    ]
    assert updated["blocks"][2]["rubric"]["anyOf"] == [
        {
            "allOf": [
                {
                    "type": "call",
                    "name": "input",
                    "targetRef": "sale",
                    "parentRef": "salesLoop",
                    "afterRef": "sum_step",
                }
            ]
        },
        {
            "allOf": [
                {
                    "type": "accumulation",
                    "targetRef": "total",
                    "sourceRef": "sale",
                    "operator": "+",
                    "form": "self_add",
                    "bindOccurrence": "sum_step",
                    "parentRef": "salesLoop",
                },
                {
                    "type": "call",
                    "name": "input",
                    "targetRef": "sale",
                    "parentRef": "salesLoop",
                    "afterRef": "sum_step",
                },
            ]
        },
    ]
    assert updated["blocks"][3]["rubric"] == {
        "allOf": [
            {
                "type": "output_text",
                "value": "Total arrecadado:",
                "afterRef": "salesLoop",
                "outsideRef": "salesLoop",
            }
        ],
        "anyOf": [],
    }
    assert updated["generationPayload"] == {**before["generationPayload"], "blocks": updated["blocks"]}
    assert sales_client.get(f"/api/exercises/{exercise_id}").get_json()["exercise"] == updated


def test_regenerate_rubrics_returns_404_for_missing_exercise(assistant_client):
    response = assistant_client.post("/api/exercises/missing/rubrics/regenerate")

    assert response.status_code == 404


@pytest.mark.parametrize(
    "rubric",
    [
        {"acceptedEvidence": [{"type": "call", "name": "input"}]},
        {"allOf": [], "anyOf": []},
        {"allOf": [{"type": "unknown"}], "anyOf": []},
        {"allOf": [{"type": "assignment"}], "anyOf": []},
        {"allOf": [{"type": "accumulation"}], "anyOf": []},
    ],
)
def test_regenerate_rubrics_returns_422_for_invalid_generated_rubrics(tmp_path, rubric):
    app = create_app(
        {
            "TESTING": True,
            "DATABASE_PATH": str(tmp_path / "db.sqlite"),
            "GENERATOR": FakeGenerator(),
            "ASSISTANT": InvalidRubricAssistant(rubric),
        }
    )
    invalid_client = app.test_client()
    exercise_id = create_approved_exercise(invalid_client)
    before = invalid_client.get(f"/api/exercises/{exercise_id}").get_json()["exercise"]

    response = invalid_client.post(f"/api/exercises/{exercise_id}/rubrics/regenerate")

    assert response.status_code == 422
    assert invalid_client.get(f"/api/exercises/{exercise_id}").get_json()["exercise"] == before


def test_regenerate_rubrics_rejects_changed_block_identity(tmp_path):
    app = create_app(
        {
            "TESTING": True,
            "DATABASE_PATH": str(tmp_path / "db.sqlite"),
            "GENERATOR": FakeGenerator(),
            "ASSISTANT": RenamedRubricBlockAssistant(),
        }
    )
    invalid_client = app.test_client()
    exercise_id = create_approved_exercise(invalid_client)
    before = invalid_client.get(f"/api/exercises/{exercise_id}").get_json()["exercise"]

    response = invalid_client.post(f"/api/exercises/{exercise_id}/rubrics/regenerate")

    assert response.status_code == 422
    assert invalid_client.get(f"/api/exercises/{exercise_id}").get_json()["exercise"] == before


def test_regenerate_rubrics_returns_503_when_ai_is_unconfigured(tmp_path):
    app = create_app(
        {
            "TESTING": True,
            "DATABASE_PATH": str(tmp_path / "db.sqlite"),
            "GENERATOR": FakeGenerator(),
            "ASSISTANT": MissingAIRubricAssistant(),
        }
    )
    missing_ai_client = app.test_client()
    exercise_id = create_approved_exercise(missing_ai_client)

    response = missing_ai_client.post(f"/api/exercises/{exercise_id}/rubrics/regenerate")

    assert response.status_code == 503


def test_update_draft_requires_complete_payload_without_erasing_existing_values(client):
    created = client.post(
        "/api/exercises/drafts",
        json={
            "subject": "Entrada",
            "prompt": "Leia um número.",
            "referenceCode": "n = input()",
            "examples": [],
        },
    ).get_json()["exercise"]
    incomplete_payload = {
        key: value
        for key, value in created["generationPayload"].items()
        if key not in {"prompt", "referenceCode"}
    }

    response = client.put(f"/api/exercises/{created['id']}", json=incomplete_payload)

    assert response.status_code == 400
    error = response.get_json()["error"]
    assert "prompt" in error
    assert "referenceCode" in error

    fetched = client.get(f"/api/exercises/{created['id']}").get_json()["exercise"]
    assert fetched["prompt"] == "Leia um número."
    assert fetched["referenceCode"] == "n = input()"


def test_update_draft_invalid_generated_payload_returns_422(client):
    created = client.post(
        "/api/exercises/drafts",
        json={
            "subject": "Entrada",
            "prompt": "Leia um número.",
            "referenceCode": "n = input()",
            "examples": [],
        },
    ).get_json()["exercise"]

    response = client.put(
        f"/api/exercises/{created['id']}",
        json={
            **created["generationPayload"],
            "mermaid": "not a flowchart",
        },
    )

    assert response.status_code == 422
    assert "mermaid" in response.get_json()["error"]


def test_create_draft_requires_prompt_and_reference_code(client):
    response = client.post("/api/exercises/drafts", json={"subject": "Entrada"})

    assert response.status_code == 400
    assert "prompt" in response.get_json()["error"]
    assert "referenceCode" in response.get_json()["error"]


def test_create_draft_handles_invalid_ai_json(tmp_path):
    app = create_app(
        {
            "TESTING": True,
            "DATABASE_PATH": str(tmp_path / "db.sqlite"),
            "GENERATOR": InvalidJsonGenerator(),
            "ASSISTANT": None,
        }
    )
    client = app.test_client()

    response = client.post(
        "/api/exercises/drafts",
        json={
            "subject": "Entrada",
            "prompt": "Leia um número.",
            "referenceCode": "n = input()",
            "examples": [],
        },
    )

    assert response.status_code == 422
    assert response.is_json
    assert "error" in response.get_json()


def test_missing_exercise_get_returns_404(client):
    response = client.get("/api/exercises/missing")

    assert response.status_code == 404


def test_update_approved_exercise_keeps_publication_when_content_is_unchanged(client):
    created = client.post(
        "/api/exercises/drafts",
        json={
            "subject": "Entrada",
            "prompt": "Leia um número.",
            "referenceCode": "n = input()",
            "examples": [],
        },
    ).get_json()["exercise"]
    client.post(f"/api/exercises/{created['id']}/approve")

    response = client.put(f"/api/exercises/{created['id']}", json=created["generationPayload"])

    assert response.status_code == 200
    assert response.get_json()["exercise"]["status"] == "approved"


def test_create_draft_missing_ai_config_returns_503(monkeypatch, tmp_path):
    monkeypatch.setenv("OPENAI_API_KEY", "")
    app = create_app(
        {
            "TESTING": True,
            "DATABASE_PATH": str(tmp_path / "db.sqlite"),
            "GENERATOR": None,
            "ASSISTANT": None,
        }
    )
    client = app.test_client()

    response = client.post(
        "/api/exercises/drafts",
        json={
            "subject": "Entrada",
            "prompt": "Leia um número.",
            "referenceCode": "n = input()",
            "examples": [],
        },
    )

    assert response.status_code == 503


def test_hint_endpoint_returns_short_hint(assistant_client):
    exercise_id = create_approved_exercise(assistant_client)

    response = assistant_client.post(
        f"/api/exercises/{exercise_id}/hint",
        json={
            "studentCode": "",
            "pendingBlockIds": ["read"],
        },
    )

    assert response.status_code == 200
    assert "Dica para Ler número" in response.get_json()["hint"]


def test_block_explanation_endpoint_returns_selected_context(assistant_client):
    exercise_id = create_approved_exercise(assistant_client)

    response = assistant_client.post(
        f"/api/exercises/{exercise_id}/blocks/read/explanation",
        json={"studentCode": "n = input()", "blockState": "partial"},
    )

    assert response.status_code == 200
    assert response.get_json()["explanation"] == "Ler número está em partial."


def test_block_explanation_endpoint_rejects_unknown_block(assistant_client):
    exercise_id = create_approved_exercise(assistant_client)

    response = assistant_client.post(
        f"/api/exercises/{exercise_id}/blocks/missing/explanation",
        json={"studentCode": "", "blockState": "pending"},
    )

    assert response.status_code == 404


def test_block_explanation_endpoint_rejects_invalid_state_and_oversized_code(assistant_client):
    exercise_id = create_approved_exercise(assistant_client)
    invalid_state = assistant_client.post(
        f"/api/exercises/{exercise_id}/blocks/read/explanation",
        json={"studentCode": "", "blockState": "unknown"},
    )
    oversized = assistant_client.post(
        f"/api/exercises/{exercise_id}/blocks/read/explanation",
        json={"studentCode": "x" * 12001, "blockState": "pending"},
    )

    assert invalid_state.status_code == 400
    assert oversized.status_code == 400


def test_block_explanation_endpoint_maps_missing_ai_to_503(tmp_path):
    class MissingAIBlockExplanationAssistant(FakeAssistant):
        def create_block_explanation(self, exercise, block, student_code, block_state):
            raise MissingAIConfiguration("OPENAI_API_KEY is not configured.")

    app = create_app({
        "TESTING": True,
        "DATABASE_PATH": str(tmp_path / "db.sqlite"),
        "GENERATOR": FakeGenerator(),
        "ASSISTANT": MissingAIBlockExplanationAssistant(),
    })
    client = app.test_client()
    exercise_id = create_approved_exercise(client)

    response = client.post(
        f"/api/exercises/{exercise_id}/blocks/read/explanation",
        json={"studentCode": "", "blockState": "pending"},
    )

    assert response.status_code == 503


def test_block_explanation_endpoint_maps_provider_failure_to_502(tmp_path):
    class FailedBlockExplanationAssistant(FakeAssistant):
        def create_block_explanation(self, exercise, block, student_code, block_state):
            raise BlockExplanationServiceError("A IA não pôde explicar este bloco agora.")

    app = create_app({
        "TESTING": True,
        "DATABASE_PATH": str(tmp_path / "db.sqlite"),
        "GENERATOR": FakeGenerator(),
        "ASSISTANT": FailedBlockExplanationAssistant(),
    })
    client = app.test_client()
    exercise_id = create_approved_exercise(client)

    response = client.post(
        f"/api/exercises/{exercise_id}/blocks/read/explanation",
        json={"studentCode": "", "blockState": "pending"},
    )

    assert response.status_code == 502


def test_final_review_endpoint_returns_feedback(assistant_client):
    exercise_id = create_approved_exercise(assistant_client)

    response = assistant_client.post(
        f"/api/exercises/{exercise_id}/final-review",
        json={
            "studentCode": "print(10)",
            "runResult": {"stdout": "10\n", "stderr": "", "timedOut": False},
        },
    )

    assert response.status_code == 200
    assert "caminho certo" in response.get_json()["feedback"]


def test_student_flow_endpoint_returns_normalized_abstract_flow(assistant_client):
    exercise_id = create_approved_exercise(assistant_client)

    response = assistant_client.post(
        f"/api/exercises/{exercise_id}/student-flow",
        json={"studentCode": "nota = input()"},
    )

    assert response.status_code == 200
    assert response.get_json()["flow"]["nodes"][0]["id"] == "S1"
    assert response.get_json()["flow"]["comparison"]["missingReferenceNodeIds"] == []


def test_student_flow_endpoint_maps_reference_block_ids_to_mermaid_node_ids(tmp_path):
    class BlockIdAssistant(FakeAssistant):
        def generate_student_flow(self, exercise, student_code):
            payload = super().generate_student_flow(exercise, student_code)
            payload["comparison"]["matches"][0]["referenceNodeId"] = "read"
            return payload

    app = create_app(
        {
            "TESTING": True,
            "DATABASE_PATH": str(tmp_path / "db.sqlite"),
            "GENERATOR": FakeGenerator(),
            "ASSISTANT": BlockIdAssistant(),
        }
    )
    client = app.test_client()
    exercise_id = create_approved_exercise(client)

    response = client.post(
        f"/api/exercises/{exercise_id}/student-flow",
        json={"studentCode": "nota = input()"},
    )

    assert response.status_code == 200
    assert response.get_json()["flow"]["comparison"]["matches"][0]["referenceNodeId"] == "B"


def test_student_flow_endpoint_rejects_comparison_with_reference_terminal(tmp_path):
    app = create_app(
        {
            "TESTING": True,
            "DATABASE_PATH": str(tmp_path / "db.sqlite"),
            "GENERATOR": FakeGenerator(),
            "ASSISTANT": TerminalReferenceStudentFlowAssistant(),
        }
    )
    client = app.test_client()
    exercise_id = create_approved_exercise(client)

    response = client.post(
        f"/api/exercises/{exercise_id}/student-flow",
        json={"studentCode": "nota = input()"},
    )

    assert response.status_code == 422
    assert "unknown reference node" in response.get_json()["error"]


def test_student_flow_endpoint_defensively_ignores_terminal_targeted_blocks(tmp_path):
    app = create_app(
        {
            "TESTING": True,
            "DATABASE_PATH": str(tmp_path / "db.sqlite"),
            "GENERATOR": FakeGenerator(),
            "ASSISTANT": TerminalReferenceStudentFlowAssistant(),
        }
    )
    client = app.test_client()
    exercise_id = create_approved_exercise(client)
    store = app.extensions["exercise_store"]
    with store.connect() as conn:
        updated = conn.execute(
            "update flow_blocks set mermaid_node_id = 'A' where exercise_id = ?",
            (exercise_id,),
        )
        assert updated.rowcount == 1

    response = client.post(
        f"/api/exercises/{exercise_id}/student-flow",
        json={"studentCode": "nota = input()"},
    )

    assert response.status_code == 422
    assert "unknown reference node" in response.get_json()["error"]


def test_student_flow_endpoint_defensively_ignores_a_later_duplicate_terminal_declaration(tmp_path):
    app = create_app(
        {
            "TESTING": True,
            "DATABASE_PATH": str(tmp_path / "db.sqlite"),
            "GENERATOR": FakeGenerator(),
            "ASSISTANT": FakeAssistant(),
        }
    )
    client = app.test_client()
    exercise_id = create_approved_exercise(client)
    store = app.extensions["exercise_store"]
    with store.connect() as conn:
        updated = conn.execute(
            "update exercises set mermaid = ? where id = ?",
            (
                'flowchart TD\nA(["Início"])\nB["Processar"]\nB(["Fim"])\nA --> B',
                exercise_id,
            ),
        )
        assert updated.rowcount == 1

    response = client.post(
        f"/api/exercises/{exercise_id}/student-flow",
        json={"studentCode": "nota = input()"},
    )

    assert response.status_code == 422
    assert "unknown reference node" in response.get_json()["error"]


def test_student_flow_endpoint_returns_404_for_missing_exercise(assistant_client):
    response = assistant_client.post(
        "/api/exercises/missing/student-flow",
        json={"studentCode": "nota = input()"},
    )

    assert response.status_code == 404


def test_student_flow_endpoint_rejects_blank_code(assistant_client):
    exercise_id = create_approved_exercise(assistant_client)

    response = assistant_client.post(
        f"/api/exercises/{exercise_id}/student-flow",
        json={"studentCode": "   "},
    )

    assert response.status_code == 400


def test_student_flow_endpoint_rejects_malformed_json_body(assistant_client):
    exercise_id = create_approved_exercise(assistant_client)

    response = assistant_client.post(
        f"/api/exercises/{exercise_id}/student-flow",
        data='{"studentCode":',
        content_type="application/json",
    )

    assert response.status_code == 422


@pytest.mark.parametrize("payload", [[], "nota = input()", 42])
def test_student_flow_endpoint_rejects_non_object_json_body(assistant_client, payload):
    assistant_client.application.config["PROPAGATE_EXCEPTIONS"] = False
    exercise_id = create_approved_exercise(assistant_client)

    response = assistant_client.post(
        f"/api/exercises/{exercise_id}/student-flow",
        json=payload,
    )

    assert response.status_code == 422


def test_student_flow_endpoint_rejects_non_string_student_code(assistant_client):
    exercise_id = create_approved_exercise(assistant_client)

    response = assistant_client.post(
        f"/api/exercises/{exercise_id}/student-flow",
        json={"studentCode": 42},
    )

    assert response.status_code == 422


def test_student_flow_endpoint_rejects_syntax_errors(assistant_client):
    exercise_id = create_approved_exercise(assistant_client)

    response = assistant_client.post(
        f"/api/exercises/{exercise_id}/student-flow",
        json={"studentCode": "if nota"},
    )

    assert response.status_code == 422


def test_student_flow_endpoint_returns_503_when_ai_is_unconfigured(tmp_path):
    app = create_app(
        {
            "TESTING": True,
            "DATABASE_PATH": str(tmp_path / "db.sqlite"),
            "GENERATOR": FakeGenerator(),
            "ASSISTANT": MissingAIStudentFlowAssistant(),
        }
    )
    client = app.test_client()
    exercise_id = create_approved_exercise(client)

    response = client.post(
        f"/api/exercises/{exercise_id}/student-flow",
        json={"studentCode": "nota = input()"},
    )

    assert response.status_code == 503


@pytest.mark.parametrize("assistant", [InvalidStudentFlowAssistant(), InvalidJsonStudentFlowAssistant()])
def test_student_flow_endpoint_rejects_invalid_generated_payload(tmp_path, assistant):
    app = create_app(
        {
            "TESTING": True,
            "DATABASE_PATH": str(tmp_path / "db.sqlite"),
            "GENERATOR": FakeGenerator(),
            "ASSISTANT": assistant,
        }
    )
    client = app.test_client()
    exercise_id = create_approved_exercise(client)

    response = client.post(
        f"/api/exercises/{exercise_id}/student-flow",
        json={"studentCode": "nota = input()"},
    )

    assert response.status_code == 422


def test_evaluator_csv_import_isolates_failed_rows_and_approves_later_questions(tmp_path):
    generator = RowFailureGenerator()
    app = create_app(
        {
            "TESTING": True,
            "DATABASE_PATH": str(tmp_path / "db.sqlite"),
            "GENERATOR": generator,
            "ASSISTANT": None,
        }
    )
    evaluator_client = app.test_client()
    csv_bytes = (
        "enunciado,codigo,assunto\n"
        '"Primeira","print(1)","Saída"\n'
        '"Falha","print(2)","Saída"\n'
        '"Terceira","print(3)","Laços"\n'
    ).encode("utf-8")

    response = evaluator_client.post(
        "/api/evaluator/imports",
        data={"file": (io.BytesIO(csv_bytes), "questions.csv")},
        content_type="multipart/form-data",
    )

    assert response.status_code == 200
    result = response.get_json()
    assert {key: result[key] for key in ("total", "created", "failed")} == {
        "total": 3,
        "created": 2,
        "failed": 1,
    }
    assert [(row["row"], row.get("title"), row.get("error")) for row in result["rows"]] == [
        (1, "Primeira", None),
        (2, None, "AI response was not valid JSON."),
        (3, "Terceira", None),
    ]
    assert [call[0] for call in generator.calls] == ["Primeira", "Falha", "Terceira"]
    created = [result["rows"][index]["exercise"] for index in (0, 2)]
    assert [exercise["status"] for exercise in created] == ["approved", "approved"]
    assert [exercise["subject"]["name"] for exercise in created] == ["Saída", "Laços"]


def test_evaluator_import_row_skips_an_existing_prompt_and_reference_code(tmp_path):
    generator = RowFailureGenerator()
    app = create_app({"TESTING": True, "DATABASE_PATH": str(tmp_path / "db.sqlite"), "GENERATOR": generator, "ASSISTANT": None})
    client = app.test_client()
    payload = {"enunciado": "Primeira", "codigo": "print(1)", "assunto": "Saída"}

    first = client.post("/api/evaluator/import-row", json=payload)
    second = client.post("/api/evaluator/import-row", json=payload)

    assert first.status_code == 201
    assert second.status_code == 200
    assert second.get_json()["skipped"] is True
    assert len(generator.calls) == 1


def test_evaluator_import_row_uses_the_supplied_name_as_the_exercise_title(tmp_path):
    app = create_app(
        {
            "TESTING": True,
            "DATABASE_PATH": str(tmp_path / "db.sqlite"),
            "GENERATOR": RowFailureGenerator(),
            "ASSISTANT": None,
        }
    )

    response = app.test_client().post(
        "/api/evaluator/import-row",
        json={
            "nome": "Dobro de um número",
            "enunciado": "Leia um número e mostre seu dobro.",
            "codigo": "print(int(input()) * 2)",
            "assunto": "Entrada",
        },
    )

    assert response.status_code == 201
    assert response.get_json()["exercise"]["title"] == "Dobro de um número"


def test_evaluator_csv_import_accepts_names_and_uses_them_as_titles(tmp_path):
    app = create_app(
        {
            "TESTING": True,
            "DATABASE_PATH": str(tmp_path / "db.sqlite"),
            "GENERATOR": RowFailureGenerator(),
            "ASSISTANT": None,
        }
    )
    source = "nome,enunciado,codigo,assunto\nDobro,Leia um número,print(2),Entrada\n"

    response = app.test_client().post(
        "/api/evaluator/imports",
        data={"file": (io.BytesIO(source.encode("utf-8")), "questions.csv")},
        content_type="multipart/form-data",
    )

    assert response.status_code == 200
    assert response.get_json()["rows"][0]["title"] == "Dobro"


def test_evaluator_import_row_accepts_equivalent_mermaid_syntax(tmp_path):
    app = create_app(
        {
            "TESTING": True,
            "DATABASE_PATH": str(tmp_path / "db.sqlite"),
            "GENERATOR": EquivalentSyntaxGenerator(),
            "ASSISTANT": None,
        }
    )
    client = app.test_client()

    response = client.post(
        "/api/evaluator/import-row",
        json={"enunciado": "Leia um número.", "codigo": "print(input())", "assunto": "Entrada"},
    )

    assert response.status_code == 201
    assert response.get_json()["exercise"]["mermaid"].startswith("flowchart TD")


def test_evaluator_import_row_uses_stages_and_recovers_on_a_later_row(tmp_path):
    generator = StagedGenerator(persistent_block_prompts={"Falha"})
    app = create_app(
        {
            "TESTING": True,
            "DATABASE_PATH": str(tmp_path / "db.sqlite"),
            "GENERATOR": generator,
            "ASSISTANT": None,
        }
    )
    client = app.test_client()
    reference_code = "n = int(input())\nprint(n * 2)"

    failed = client.post(
        "/api/evaluator/import-row",
        json={"enunciado": "Falha", "codigo": reference_code, "assunto": "Entrada"},
    )
    created = client.post(
        "/api/evaluator/import-row",
        json={"enunciado": "Válida", "codigo": reference_code, "assunto": "Entrada"},
    )

    assert failed.status_code == 422
    assert "blocos e critérios" in failed.get_json()["error"]
    assert created.status_code == 201
    assert created.get_json()["exercise"]["status"] == "approved"
    assert created.get_json()["exercise"]["title"] == "Entrada"
    assert all(not call[0].startswith("repair_") for call in generator.calls)
    assert [call[0] for call in generator.calls][-3:] == [
        "generate_mermaid",
        "generate_blocks",
        "generate_explanations",
    ]
    exercises = client.get("/api/evaluator/exercises").get_json()["exercises"]
    assert len(exercises) == 1
    assert exercises[0]["prompt"] == "Válida"


@pytest.mark.parametrize("endpoint", ["/api/exercises/drafts", "/api/evaluator/import-row"])
def test_generation_corrects_shapes_before_criteria_without_extra_api_calls(tmp_path, endpoint):
    generator = StagedGenerator()
    generator.mermaid = generator.mermaid.replace('[/"', '["').replace('"/]', '"]')
    app = create_app({
        "TESTING": True,
        "DATABASE_PATH": str(tmp_path / "db.sqlite"),
        "GENERATOR": generator,
        "ASSISTANT": None,
    })
    request = staged_request_payload()
    if endpoint.endswith("import-row"):
        request = {"enunciado": request["prompt"], "codigo": request["referenceCode"], "assunto": "Entrada"}
    response = app.test_client().post(endpoint, json=request)

    assert response.status_code == 201, response.get_json()
    exercise = response.get_json()["exercise"]
    assert exercise["mermaid"] == StagedGenerator.mermaid
    assert generator.calls[1][4] == StagedGenerator.mermaid
    assert generator.calls[2][3] == StagedGenerator.mermaid
    assert exercise["terminalExplanation"]["finalAnswer"] == "n = int(input())\nprint(n * 2)"
    assert [call[0] for call in generator.calls] == [
        "generate_mermaid", "generate_blocks", "generate_explanations",
    ]


def test_evaluator_csv_import_uses_stages_and_continues_after_a_stage_error(tmp_path):
    generator = StagedGenerator(persistent_block_prompts={"Falha"})
    app = create_app(
        {
            "TESTING": True,
            "DATABASE_PATH": str(tmp_path / "db.sqlite"),
            "GENERATOR": generator,
            "ASSISTANT": None,
        }
    )
    source = io.StringIO()
    writer = csv.writer(source)
    writer.writerow(["enunciado", "codigo", "assunto"])
    writer.writerow(["Falha", "n = int(input())\nprint(n * 2)", "Entrada"])
    writer.writerow(["Válida", "n = int(input())\nprint(n * 2)", "Entrada"])

    response = app.test_client().post(
        "/api/evaluator/imports",
        data={"file": (io.BytesIO(source.getvalue().encode("utf-8")), "questions.csv")},
        content_type="multipart/form-data",
    )

    assert response.status_code == 200
    result = response.get_json()
    assert {key: result[key] for key in ("total", "created", "failed")} == {
        "total": 2,
        "created": 1,
        "failed": 1,
    }
    assert "blocos e critérios" in result["rows"][0]["error"]
    assert result["rows"][1]["exercise"]["status"] == "approved"
    assert result["rows"][1]["exercise"]["prompt"] == "Válida"
    assert result["rows"][1]["title"] == "Entrada"


def test_evaluator_csv_import_reports_first_stage_error_without_repair_and_continues(tmp_path):
    app = create_app(
        {
            "TESTING": True,
            "DATABASE_PATH": str(tmp_path / "db.sqlite"),
            "GENERATOR": UnexpectedStageFailureGenerator(),
            "ASSISTANT": None,
        }
    )
    source = io.StringIO()
    writer = csv.writer(source)
    writer.writerow(["enunciado", "codigo", "assunto"])
    writer.writerow(["Falha inesperada", "n = int(input())\nprint(n * 2)", "Entrada"])
    writer.writerow(["Falha no reparo", "n = int(input())\nprint(n * 2)", "Entrada"])
    writer.writerow(["Válida", "n = int(input())\nprint(n * 2)", "Entrada"])

    response = app.test_client().post(
        "/api/evaluator/imports",
        data={"file": (io.BytesIO(source.getvalue().encode("utf-8")), "questions.csv")},
        content_type="multipart/form-data",
    )

    assert response.status_code == 200
    result = response.get_json()
    assert {key: result[key] for key in ("total", "created", "failed")} == {
        "total": 3,
        "created": 1,
        "failed": 2,
    }
    assert "blocos e critérios" in result["rows"][0]["error"]
    assert "provedor indisponível" in result["rows"][0]["error"]
    assert "blocos e critérios" in result["rows"][1]["error"]
    assert "missing blocks for Mermaid node ids: C" in result["rows"][1]["error"]
    assert result["rows"][2]["exercise"]["status"] == "approved"


def test_evaluator_csv_import_rejects_non_exact_columns(client):
    response = client.post(
        "/api/evaluator/imports",
        data={
            "file": (
                io.BytesIO(b"enunciado,codigo,extra\nQuestao,print(1),invalida\n"),
                "questions.csv",
            )
        },
        content_type="multipart/form-data",
    )

    assert response.status_code == 400
    assert "columns" in response.get_json()["error"].lower()


def test_evaluator_csv_import_accepts_exact_columns_in_any_order(client):
    response = client.post(
        "/api/evaluator/imports",
        data={
            "file": (
                io.BytesIO(
                    "assunto,codigo,enunciado\nSaída,print(1),Questão\n".encode("utf-8")
                ),
                "questions.csv",
            )
        },
        content_type="multipart/form-data",
    )

    assert response.status_code == 200
    assert response.get_json()["created"] == 1
    assert response.get_json()["rows"][0]["exercise"]["subject"]["name"] == "Saída"


def test_evaluator_lists_exercises_and_creates_and_lists_batch(client):
    exercise_id = create_approved_exercise(client)

    exercises = client.get("/api/evaluator/exercises")
    created = client.post(
        "/api/evaluator/batches",
        json={"name": "Lote piloto", "exerciseIds": [exercise_id]},
    )
    batches = client.get("/api/evaluator/batches")

    assert exercises.status_code == 200
    assert exercises.get_json()["exercises"][0]["id"] == exercise_id
    assert created.status_code == 201
    assert created.get_json()["batch"]["exerciseCount"] == 1
    assert batches.get_json()["batches"] == [
        {**created.get_json()["batch"], "reviewerProgress": []}
    ]


def test_evaluator_creates_random_non_repeating_batches(tmp_path):
    app = create_app(
        {
            "TESTING": True,
            "DATABASE_PATH": str(tmp_path / "db.sqlite"),
            "GENERATOR": StagedGenerator(),
            "ASSISTANT": None,
        }
    )
    client = app.test_client()
    exercise_ids = []
    for index in range(6):
        created = client.post(
            "/api/exercises/drafts",
            json=staged_request_payload(prompt=f"Leia o número {index}."),
        ).get_json()["exercise"]
        client.post(f"/api/exercises/{created['id']}/approve")
        exercise_ids.append(created["id"])

    response = client.post(
        "/api/evaluator/batches/random",
        json={"name": "Piloto", "reviewerCount": 2, "questionsPerReviewer": 3},
    )

    assert response.status_code == 201
    batches = response.get_json()["batches"]
    assert [batch["name"] for batch in batches] == ["Piloto - Avaliador 1", "Piloto - Avaliador 2"]
    assert all(batch["exerciseCount"] == 3 for batch in batches)
    assert len({batch["accessCode"] for batch in batches}) == 2

    assigned_ids = []
    for batch in batches:
        session = client.post(
            "/api/evaluator/access",
            json={"accessCode": batch["accessCode"], "reviewerName": f"Revisor {batch['id']}"},
        ).get_json()["session"]
        progress = client.get(f"/api/evaluator/sessions/{session['id']}").get_json()["progress"]
        assigned_ids.extend(question["id"] for question in progress["questions"])

    assert set(assigned_ids) == set(exercise_ids)
    assert len(assigned_ids) == len(set(assigned_ids))


def test_evaluator_deletes_only_the_selected_batch_and_its_review_data(client):
    first_exercise = create_approved_exercise(client)
    second_exercise = create_approved_exercise(client)
    first_batch = client.post(
        "/api/evaluator/batches",
        json={"name": "Remover", "exerciseIds": [first_exercise]},
    ).get_json()["batch"]
    second_batch = client.post(
        "/api/evaluator/batches",
        json={"name": "Manter", "exerciseIds": [second_exercise]},
    ).get_json()["batch"]
    session = client.post(
        "/api/evaluator/access",
        json={"accessCode": first_batch["accessCode"], "reviewerName": "Ana"},
    ).get_json()["session"]
    client.put(
        f"/api/evaluator/sessions/{session['id']}/reviews/{first_exercise}",
        json={"opinion": "OK"},
    )

    deleted = client.delete(f"/api/evaluator/batches/{first_batch['id']}")

    assert deleted.status_code == 200
    assert deleted.get_json()["deletedBatchId"] == first_batch["id"]
    assert client.get(f"/api/evaluator/batches/{first_batch['id']}/export.csv").status_code == 404
    assert client.get("/api/evaluator/exercises").get_json()["exercises"]
    assert [batch["id"] for batch in client.get("/api/evaluator/batches").get_json()["batches"]] == [
        second_batch["id"]
    ]


def test_evaluator_batch_delete_is_allowed_by_cors_preflight(client):
    response = client.options(
        "/api/evaluator/batches/batch-id",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "DELETE",
        },
    )

    assert response.status_code == 200
    assert response.headers["Access-Control-Allow-Origin"] == "http://localhost:5173"
    assert "DELETE" in response.headers["Access-Control-Allow-Methods"]


def test_evaluator_access_resumes_name_and_progress_from_legacy_snapshot(client):
    store = client.application.extensions["exercise_store"]
    exercise_id = store.create_draft(legacy_sales_payload())
    store.approve_exercise(exercise_id)
    batch = client.post(
        "/api/evaluator/batches",
        json={"name": "Legado", "exerciseIds": [exercise_id]},
    ).get_json()["batch"]

    with store.connect() as conn:
        conn.execute(
            "update exercises set title = 'Título alterado' where id = ?",
            (exercise_id,),
        )
        conn.execute(
            "update flow_blocks set label = 'Bloco alterado' where exercise_id = ? and id = 'read'",
            (exercise_id,),
        )

    opened = client.post(
        "/api/evaluator/access",
        json={"accessCode": batch["accessCode"].lower(), "reviewerName": "  Ana Silva  "},
    )
    resumed = client.post(
        "/api/evaluator/access",
        json={"accessCode": batch["accessCode"], "reviewerName": "Ana   Silva"},
    )
    progress = client.get(f"/api/evaluator/sessions/{opened.get_json()['session']['id']}")

    assert opened.status_code == 200
    assert resumed.get_json()["session"] == opened.get_json()["session"]
    assert resumed.get_json()["progress"] == opened.get_json()["progress"]
    assert progress.status_code == 200
    assert progress.get_json()["progress"]["questions"][0]["title"] == "Arrecadacao de vendas"
    assert progress.get_json()["progress"]["questions"][0]["blocks"][0]["label"] == "Ler valor"


def test_create_app_migrates_a_legacy_draft_for_evaluator_selection(tmp_path):
    database_path = tmp_path / "legacy.sqlite"
    payload = FakeGenerator().generate_exercise("Questão legada", "print(1)", "Saída", [])
    with sqlite3.connect(database_path) as conn:
        conn.executescript(
            """
            create table subjects (
                id text primary key, name text not null unique, created_at text not null
            );
            create table exercises (
                id text primary key, subject_id text not null, status text not null,
                title text not null, prompt text not null, reference_code text not null,
                mermaid text not null, generation_payload_json text not null,
                created_at text not null, updated_at text not null, approved_at text
            );
            create table flow_blocks (
                id text not null, exercise_id text not null, mermaid_node_id text not null,
                label text not null, kind text not null, sort_order integer not null,
                rubric_json text not null, hint text not null,
                primary key (exercise_id, id)
            );
            """
        )
        conn.execute(
            "insert into subjects values (?, ?, ?)",
            ("legacy-subject", "Saída", "2026-09-07T12:00:00+00:00"),
        )
        conn.execute(
            "insert into exercises values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                "legacy-exercise",
                "legacy-subject",
                "draft",
                payload["title"],
                payload["prompt"],
                payload["referenceCode"],
                payload["mermaid"],
                json.dumps(payload, ensure_ascii=False),
                "2026-09-07T12:00:00+00:00",
                "2026-09-07T12:00:00+00:00",
                None,
            ),
        )
        block = payload["blocks"][0]
        conn.execute(
            "insert into flow_blocks values (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                block["id"],
                "legacy-exercise",
                block["mermaidNodeId"],
                block["label"],
                block["kind"],
                0,
                json.dumps(block["rubric"], ensure_ascii=False),
                block["hint"],
            ),
        )

    app = create_app(
        {
            "TESTING": True,
            "DATABASE_PATH": str(database_path),
            "GENERATOR": FakeGenerator(),
            "ASSISTANT": None,
        }
    )
    legacy_client = app.test_client()

    draft = legacy_client.get("/api/exercises/legacy-exercise")
    approved = legacy_client.post("/api/exercises/legacy-exercise/approve")
    selectable = legacy_client.get("/api/evaluator/exercises")

    assert draft.status_code == 200
    assert "explanation" not in draft.get_json()["exercise"]["blocks"][0]
    assert approved.status_code == 200
    assert selectable.get_json()["exercises"][0]["canonicalExplanationAvailable"] is False


def test_evaluator_autosaves_general_and_block_reviews(client):
    exercise_id = create_approved_exercise(client)
    batch = client.post(
        "/api/evaluator/batches",
        json={"name": "Lote", "exerciseIds": [exercise_id]},
    ).get_json()["batch"]
    session = client.post(
        "/api/evaluator/access",
        json={"accessCode": batch["accessCode"], "reviewerName": "Ana"},
    ).get_json()["session"]

    opinion = client.put(
        f"/api/evaluator/sessions/{session['id']}/reviews/{exercise_id}",
        json={"opinion": "Clara, mas curta."},
    )
    block = client.put(
        f"/api/evaluator/sessions/{session['id']}/reviews/{exercise_id}/blocks/read",
        json={"isCorrect": True, "observation": "OK, sem ressalvas."},
    )
    invalid_block = client.put(
        f"/api/evaluator/sessions/{session['id']}/reviews/{exercise_id}/blocks/read",
        json={"isCorrect": 1, "observation": "Não é bool."},
    )
    completed = client.post(
        f"/api/evaluator/sessions/{session['id']}/reviews/{exercise_id}/complete"
    )

    assert opinion.status_code == 200
    assert opinion.get_json()["review"]["opinion"] == "Clara, mas curta."
    assert "progress" not in opinion.get_json()
    assert block.status_code == 200
    assert block.get_json()["review"]["isCorrect"] is True
    assert block.get_json()["review"]["observation"] == "OK, sem ressalvas."
    assert "progress" not in block.get_json()
    assert invalid_block.status_code == 400
    assert completed.status_code == 200
    assert completed.get_json()["completion"]["sessionStatus"] == "completed"
    assert completed.get_json()["completion"]["nextQuestionId"] is None
    assert "progress" not in completed.get_json()


def test_evaluator_uses_two_block_decisions_and_requires_general_opinion_to_complete(client):
    exercise_id = create_approved_exercise(client)
    batch = client.post(
        "/api/evaluator/batches",
        json={"name": "Lote", "exerciseIds": [exercise_id]},
    ).get_json()["batch"]
    session = client.post(
        "/api/evaluator/access",
        json={"accessCode": batch["accessCode"], "reviewerName": "Ana"},
    ).get_json()["session"]

    partial = client.put(
        f"/api/evaluator/sessions/{session['id']}/reviews/{exercise_id}/blocks/read",
        json={"decision": "partial", "observation": ""},
    )
    correct = client.put(
        f"/api/evaluator/sessions/{session['id']}/reviews/{exercise_id}/blocks/read",
        json={"decision": "correct", "observation": ""},
    )
    complete_without_opinion = client.post(
        f"/api/evaluator/sessions/{session['id']}/reviews/{exercise_id}/complete"
    )
    opinion = client.put(
        f"/api/evaluator/sessions/{session['id']}/reviews/{exercise_id}",
        json={"opinion": "O fluxo representa corretamente a lógica geral."},
    )
    invalid = client.put(
        f"/api/evaluator/sessions/{session['id']}/reviews/{exercise_id}/blocks/read",
        json={"decision": "uncertain", "observation": ""},
    )

    assert partial.status_code == 400
    assert "correct or incorrect" in partial.get_json()["error"]
    assert correct.status_code == 200
    assert complete_without_opinion.status_code == 422
    assert "general opinion" in complete_without_opinion.get_json()["error"].lower()
    assert opinion.status_code == 200
    assert invalid.status_code == 400


def test_evaluator_completion_returns_422_until_every_block_is_reviewed(client):
    exercise_id = create_approved_exercise(client)
    batch = client.post(
        "/api/evaluator/batches",
        json={"name": "Lote", "exerciseIds": [exercise_id]},
    ).get_json()["batch"]
    session = client.post(
        "/api/evaluator/access",
        json={"accessCode": batch["accessCode"], "reviewerName": "Ana"},
    ).get_json()["session"]

    response = client.post(
        f"/api/evaluator/sessions/{session['id']}/reviews/{exercise_id}/complete"
    )

    assert response.status_code == 422
    assert "every snapshot block" in response.get_json()["error"]


def test_evaluator_csv_export_includes_two_names_unanswered_rows_and_quoted_text(client):
    exercise_id = create_approved_exercise(client)
    batch = client.post(
        "/api/evaluator/batches",
        json={"name": "Lote, setembro", "exerciseIds": [exercise_id]},
    ).get_json()["batch"]
    sessions = {}
    for reviewer_name in ("Ana", "Bruno"):
        sessions[reviewer_name] = client.post(
            "/api/evaluator/access",
            json={"accessCode": batch["accessCode"], "reviewerName": reviewer_name},
        ).get_json()["session"]
    client.put(
        f"/api/evaluator/sessions/{sessions['Ana']['id']}/reviews/{exercise_id}",
        json={"opinion": "Bom, com detalhe\nem outra linha."},
    )
    client.put(
        f"/api/evaluator/sessions/{sessions['Ana']['id']}/reviews/{exercise_id}/blocks/read",
        json={"isCorrect": True, "observation": "Certo, mesmo\ncom quebra."},
    )

    response = client.get(f"/api/evaluator/batches/{batch['id']}/export.csv")
    decoded = response.data.decode("utf-8-sig")
    rows = list(csv.DictReader(io.StringIO(decoded)))

    assert response.status_code == 200
    assert response.data.startswith(b"\xef\xbb\xbf")
    assert response.mimetype == "text/csv"
    assert "attachment" in response.headers["Content-Disposition"]
    assert {row["reviewerName"] for row in rows} == {"Ana", "Bruno"}
    ana = next(row for row in rows if row["reviewerName"] == "Ana")
    bruno = next(row for row in rows if row["reviewerName"] == "Bruno")
    assert ana["batchName"] == "Lote, setembro"
    assert ana["questionSubject"] == "Entrada"
    assert bruno["questionSubject"] == "Entrada"
    assert ana["observation"] == "Certo, mesmo\ncom quebra."
    assert ana["generalOpinion"] == "Bom, com detalhe\nem outra linha."
    assert bruno["decision"] == ""
    assert bruno["observation"] == ""


def test_evaluator_csv_export_all_batches_includes_every_batch(client):
    exercise_id = create_approved_exercise(client)
    first_batch = client.post(
        "/api/evaluator/batches",
        json={"name": "Turma A", "exerciseIds": [exercise_id]},
    ).get_json()["batch"]
    second_batch = client.post(
        "/api/evaluator/batches",
        json={"name": "Turma B", "exerciseIds": [exercise_id]},
    ).get_json()["batch"]

    for access_code, reviewer_name in (
        (first_batch["accessCode"], "Ana"),
        (second_batch["accessCode"], "Bruno"),
    ):
        client.post(
            "/api/evaluator/access",
            json={"accessCode": access_code, "reviewerName": reviewer_name},
        )

    response = client.get("/api/evaluator/export.csv")
    rows = list(csv.DictReader(io.StringIO(response.data.decode("utf-8-sig"))))

    assert response.status_code == 200
    assert response.data.startswith(b"\xef\xbb\xbf")
    assert response.mimetype == "text/csv"
    assert "avaliacoes-todos-os-lotes.csv" in response.headers["Content-Disposition"]
    assert {row["batchName"] for row in rows} == {"Turma A", "Turma B"}
    assert {row["reviewerName"] for row in rows} == {"Ana", "Bruno"}
    assert {row["questionSubject"] for row in rows} == {"Entrada"}


def test_evaluator_api_maps_validation_and_missing_resources(client):
    invalid_batch = client.post(
        "/api/evaluator/batches",
        json={"name": "", "exerciseIds": []},
    )
    invalid_code = client.post(
        "/api/evaluator/access",
        json={"accessCode": "missing", "reviewerName": "Ana"},
    )
    missing_progress = client.get("/api/evaluator/sessions/missing")
    missing_export = client.get("/api/evaluator/batches/missing/export.csv")

    assert invalid_batch.status_code == 400
    assert invalid_code.status_code == 404
    assert missing_progress.status_code == 404
    assert missing_export.status_code == 404
