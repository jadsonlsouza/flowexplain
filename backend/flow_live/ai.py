import json
import os

try:
    from openai import OpenAI
except ImportError:  # pragma: no cover
    OpenAI = None


class MissingAIConfiguration(RuntimeError):
    pass


def build_exercise_generation_messages(prompt, reference_code, subject, examples):
    system = """
Você é um tutor de programação Python e gerador de exercícios interativos.
Responda exclusivamente com JSON válido.
Crie um fluxograma Mermaid abstrato e didático, rubricas para validação ao vivo e dicas que não entregam a resposta.
O Mermaid deve começar com flowchart TD.
Todos os nós Mermaid devem usar texto entre aspas.
Entrada e saída devem usar paralelogramo, por exemplo A[/"Ler número"/].
O JSON deve conter title, subject, prompt, referenceCode, mermaid, blocks e examples.
Cada bloco deve conter id, mermaidNodeId, label, kind, rubric e hint.
rubric deve ser sempre um objeto JSON neste formato:
{"acceptedEvidence":[{"type":"call","name":"input"}]}.
Tipos permitidos em acceptedEvidence:
- {"type":"call","name":"input"} ou {"type":"call","name":"print"}
- {"type":"ast_node","node":"For"} ou {"type":"ast_node","node":"While"}
- {"type":"operator","name":"+="}
- {"type":"comparison","name":"<="}
- {"type":"assignment"}
Nunca retorne rubric como texto, lista solta ou explicação.
""".strip()
    user = {
        "subject": subject,
        "prompt": prompt,
        "referenceCode": reference_code,
        "examples": examples,
    }
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": json.dumps(user, ensure_ascii=False)},
    ]


def build_hint_messages(exercise, student_code, pending_blocks):
    return [
        {
            "role": "system",
            "content": "Você é um tutor de Python. Dê uma dica curta em português sem entregar o código pronto.",
        },
        {
            "role": "user",
            "content": json.dumps(
                {
                    "prompt": exercise["prompt"],
                    "blocksPending": pending_blocks,
                    "studentCode": student_code,
                },
                ensure_ascii=False,
            ),
        },
    ]


def build_final_review_messages(exercise, student_code, run_result):
    return [
        {
            "role": "system",
            "content": "Você é um corretor pedagógico de Python. Avalie a solução por ideias, não por igualdade textual.",
        },
        {
            "role": "user",
            "content": json.dumps(
                {
                    "prompt": exercise["prompt"],
                    "referenceCode": exercise["referenceCode"],
                    "studentCode": student_code,
                    "runResult": run_result,
                    "blocks": exercise["blocks"],
                },
                ensure_ascii=False,
            ),
        },
    ]


class OpenAIAssistantService:
    def __init__(self, api_key=None, model=None, client=None):
        self.api_key = api_key if api_key is not None else os.getenv("OPENAI_API_KEY")
        self.model = model or os.getenv("OPENAI_MODEL", "gpt-4o")
        self._client = client

    @property
    def client(self):
        if self._client is not None:
            return self._client
        if OpenAI is None:
            raise MissingAIConfiguration("The openai package is not installed.")
        if not self.api_key:
            raise MissingAIConfiguration("OPENAI_API_KEY is not configured.")
        self._client = OpenAI(api_key=self.api_key)
        return self._client

    def generate_exercise(self, prompt, reference_code, subject, examples):
        if not self.api_key and self._client is None:
            raise MissingAIConfiguration("OPENAI_API_KEY is not configured.")
        response = self.client.chat.completions.create(
            model=self.model,
            response_format={"type": "json_object"},
            messages=build_exercise_generation_messages(prompt, reference_code, subject, examples),
            temperature=0.3,
        )
        return json.loads(response.choices[0].message.content)

    def create_hint(self, exercise, student_code, pending_blocks):
        if not self.api_key and self._client is None:
            raise MissingAIConfiguration("OPENAI_API_KEY is not configured.")
        response = self.client.chat.completions.create(
            model=self.model,
            messages=build_hint_messages(exercise, student_code, pending_blocks),
            temperature=0.4,
            max_tokens=220,
        )
        return response.choices[0].message.content.strip()

    def create_final_review(self, exercise, student_code, run_result):
        if not self.api_key and self._client is None:
            raise MissingAIConfiguration("OPENAI_API_KEY is not configured.")
        response = self.client.chat.completions.create(
            model=self.model,
            messages=build_final_review_messages(exercise, student_code, run_result),
            temperature=0.2,
            max_tokens=700,
        )
        return response.choices[0].message.content.strip()
