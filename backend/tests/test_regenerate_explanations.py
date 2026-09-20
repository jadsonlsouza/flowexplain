from scripts.regenerate_explanations import regenerate_all_explanations


def _exercise(exercise_id):
    return {
        "id": exercise_id,
        "prompt": "Leia um número e mostre o dobro.",
        "referenceCode": "numero = int(input())\nprint(numero * 2)",
        "mermaid": 'flowchart TD\nA(["Início"])\nB[/"Ler número"/]\nC[/"Exibir dobro"/]\nD(["Fim"])\nA --> B\nB --> C\nC --> D',
        "blocks": [
            {
                "id": "read_number",
                "mermaidNodeId": "B",
                "label": "Ler número",
                "kind": "input",
                "rubric": {"allOf": [], "anyOf": []},
                "hint": "Leia o número.",
                "explanation": {
                    "summary": "Lê o valor.",
                    "pythonSnippet": "numero = int(input())",
                    "sourceLines": [1],
                    "steps": ["Lê o valor."],
                },
            }
        ],
    }


class FakeStore:
    def __init__(self):
        self.exercises = {"first": _exercise("first"), "second": _exercise("second")}
        self.replaced = []

    def list_explanation_regeneration_exercise_ids(self):
        return list(self.exercises)

    def get_exercise(self, exercise_id):
        return self.exercises[exercise_id]

    def replace_explanations(self, exercise_id, explanations):
        self.replaced.append((exercise_id, explanations))


class FakeGenerator:
    def __init__(self):
        self.calls = []

    def generate_explanations(self, prompt, reference_code, mermaid, blocks):
        self.calls.append((prompt, reference_code, mermaid, blocks))
        return {
            "explanations": {
                "read_number": {
                    "summary": "Explica a leitura.",
                    "sourceStartLine": 1,
                    "sourceEndLine": 1,
                    "steps": ["input() recebe texto.", "int(...) converte o texto."],
                }
            }
        }


def test_regeneration_calls_ai_once_per_question_and_replaces_only_valid_results():
    store = FakeStore()
    generator = FakeGenerator()

    report = regenerate_all_explanations(store, generator)

    assert report == {"updated": ["first", "second"], "failed": []}
    assert len(generator.calls) == 2
    assert [exercise_id for exercise_id, _ in store.replaced] == ["first", "second"]


def test_regeneration_dry_run_makes_no_database_writes():
    store = FakeStore()
    generator = FakeGenerator()

    report = regenerate_all_explanations(store, generator, dry_run=True)

    assert report == {"updated": ["first", "second"], "failed": []}
    assert store.replaced == []
