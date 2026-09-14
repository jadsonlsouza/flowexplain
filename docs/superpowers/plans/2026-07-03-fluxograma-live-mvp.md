# Fluxograma Live MVP Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a local web MVP where a teacher generates, reviews, approves, and organizes Python exercises, and students solve them with a live Mermaid flowchart that turns blocks green.

**Architecture:** A Flask backend owns exercise generation, validation, persistence, and AI-assisted hint/final-review endpoints. A Vue + Vite frontend owns the teacher workflow, student catalog, Mermaid rendering, live code analysis, and Pyodide-based Python execution in the browser. SQLite stores approved exercises, drafts, flow blocks, subjects, and examples locally.

**Tech Stack:** Flask, SQLite, pytest, OpenAI Python SDK, Vue 3, Vite, Vitest, Mermaid, CodeMirror, Pyodide.

---

## Scope Check

This plan implements one coherent MVP, not a hosted platform. It includes local creation, approval, catalog, practice, live validation, browser execution, and AI help. It excludes login, turmas, individual student history, online deploy, rankings, and formal proof-level correction.

## Source References

- Spec: `docs/superpowers/specs/2026-07-03-fluxograma-live-design.md`
- Prior backend reference: `/Users/jadsonsouza/Documents/Flow Explain System/apps explica/teste mermaid - interativo/flow_backend`
- Prior Mermaid component reference: `/Users/jadsonsouza/Documents/Flow Explain System/apps explica/teste mermaid - interativo/front-teste/src/components/MermaidChart.vue`

## File Structure

Create this structure:

```text
backend/
  flow_live/
    __init__.py
    ai.py
    app.py
    storage.py
    validation.py
  tests/
    test_ai.py
    test_api.py
    test_health.py
    test_storage.py
    test_validation.py
frontend/
  index.html
  package.json
  vite.config.js
  vitest.config.js
  src/
    App.vue
    main.js
    style.css
    api/client.js
    components/MermaidChart.vue
    components/PythonEditor.vue
    lib/liveValidator.js
    lib/pyodideWorkerClient.js
    workers/pyodideWorker.js
    views/CreateExerciseView.vue
    views/ReviewDraftView.vue
    views/CatalogView.vue
    views/PracticeView.vue
    tests/api-client.test.js
    tests/liveValidator.test.js
    tests/mermaid-chart.test.js
    tests/practice-view.test.js
.env.example
.gitignore
README.md
requirements.txt
```

Responsibilities:

- `backend/flow_live/app.py`: Flask app factory, route registration, request parsing.
- `backend/flow_live/storage.py`: SQLite schema and persistence methods.
- `backend/flow_live/validation.py`: Mermaid node extraction, generated JSON normalization, approval checks.
- `backend/flow_live/ai.py`: AI service interfaces, OpenAI-backed generation, hint, and final-review calls.
- `frontend/src/api/client.js`: typed fetch wrapper for backend endpoints.
- `frontend/src/components/MermaidChart.vue`: Mermaid rendering plus completed-node styling.
- `frontend/src/lib/liveValidator.js`: local rubric-to-code evidence matching.
- `frontend/src/workers/pyodideWorker.js`: Pyodide loading, AST feature extraction, code execution.
- `frontend/src/lib/pyodideWorkerClient.js`: Promise wrapper around worker messages.
- `frontend/src/views/*.vue`: teacher and student workflows.

## Setup Commands

Run these after Task 1 creates dependency files:

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
cd frontend
npm install
```

Backend tests use:

```bash
PYTHONPATH=backend python -m pytest backend/tests -q
```

Frontend tests use:

```bash
cd frontend && npm test -- --run
```

---

### Task 1: Backend Foundation

**Files:**
- Create: `.gitignore`
- Create: `.env.example`
- Create: `requirements.txt`
- Create: `backend/flow_live/__init__.py`
- Create: `backend/flow_live/app.py`
- Create: `backend/tests/test_health.py`

- [ ] **Step 1: Write the failing health test**

Create `backend/tests/test_health.py`:

```python
from flow_live.app import create_app


def test_health_returns_ok():
    app = create_app({"TESTING": True})
    client = app.test_client()

    response = client.get("/health")

    assert response.status_code == 200
    assert response.get_json() == {"status": "ok"}
```

- [ ] **Step 2: Run the test to verify it fails**

Run:

```bash
PYTHONPATH=backend python -m pytest backend/tests/test_health.py -q
```

Expected: FAIL because `flow_live.app` does not exist.

- [ ] **Step 3: Add backend package and project config**

Create `.gitignore`:

```gitignore
.env
.venv/
__pycache__/
.pytest_cache/
*.pyc
backend/data/
frontend/node_modules/
frontend/dist/
.DS_Store
```

Create `.env.example`:

```bash
OPENAI_API_KEY=
OPENAI_MODEL=gpt-4o
DATABASE_PATH=backend/data/fluxograma_live.sqlite
PUBLIC_BASE_URL=http://localhost:5173
```

Create `requirements.txt`:

```text
flask>=3.0.0
flask-cors>=4.0.0
openai>=1.0.0
python-dotenv>=1.0.0
pytest>=8.0.0
```

Create `backend/flow_live/__init__.py`:

```python
"""Fluxograma Live backend package."""
```

Create `backend/flow_live/app.py`:

```python
import os
from pathlib import Path

from flask import Flask, jsonify

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover
    load_dotenv = None

try:
    from flask_cors import CORS
except ImportError:  # pragma: no cover
    CORS = None


def create_app(test_config=None):
    if load_dotenv is not None:
        load_dotenv()

    app = Flask(__name__)
    if CORS is not None:
        CORS(app)

    default_db = Path(__file__).resolve().parent.parent / "data" / "fluxograma_live.sqlite"
    app.config.from_mapping(
        DATABASE_PATH=os.getenv("DATABASE_PATH", str(default_db)),
        PUBLIC_BASE_URL=os.getenv("PUBLIC_BASE_URL", "http://localhost:5173"),
        GENERATOR=None,
        ASSISTANT=None,
    )
    if test_config:
        app.config.update(test_config)

    @app.get("/health")
    def health():
        return jsonify({"status": "ok"})

    return app


app = create_app()


if __name__ == "__main__":
    app.run(port=4000, host="0.0.0.0", debug=True)
```

- [ ] **Step 4: Run the health test**

Run:

```bash
PYTHONPATH=backend python -m pytest backend/tests/test_health.py -q
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add .gitignore .env.example requirements.txt backend/flow_live/__init__.py backend/flow_live/app.py backend/tests/test_health.py
git commit -m "feat: add backend foundation"
```

---

### Task 2: SQLite Exercise Store

**Files:**
- Create: `backend/flow_live/storage.py`
- Create: `backend/tests/test_storage.py`

- [ ] **Step 1: Write storage tests**

Create `backend/tests/test_storage.py`:

```python
from flow_live.storage import ExerciseStore


def sample_payload():
    return {
        "title": "Somar pares",
        "subject": "Laços",
        "prompt": "Leia números e some os pares.",
        "referenceCode": "total = 0\nprint(total)",
        "mermaid": 'flowchart TD\nA(["Início"])\nB[/"Ler número"/]\nC["Somar pares"]\nD([\"Fim\"])\nA --> B\nB --> C\nC --> D',
        "blocks": [
            {
                "id": "read_number",
                "mermaidNodeId": "B",
                "label": "Ler número",
                "kind": "input",
                "rubric": {"acceptedEvidence": [{"type": "call", "name": "input"}]},
                "hint": "Comece lendo o valor informado.",
            },
            {
                "id": "sum_even",
                "mermaidNodeId": "C",
                "label": "Somar pares",
                "kind": "process",
                "rubric": {"acceptedEvidence": [{"type": "operator", "name": "+="}]},
                "hint": "Use um acumulador para guardar a soma.",
            },
        ],
        "examples": [
            {"label": "Caso simples", "stdin": "3\n2\n4\n5\n", "expected_stdout": "6\n"}
        ],
    }


def test_create_get_approve_and_list_exercise(tmp_path):
    store = ExerciseStore(tmp_path / "db.sqlite")

    exercise_id = store.create_draft(sample_payload())
    draft = store.get_exercise(exercise_id)

    assert draft["status"] == "draft"
    assert draft["subject"]["name"] == "Laços"
    assert draft["title"] == "Somar pares"
    assert draft["blocks"][0]["id"] == "read_number"
    assert draft["examples"][0]["stdin"] == "3\n2\n4\n5\n"

    approved = store.approve_exercise(exercise_id)

    assert approved["status"] == "approved"
    assert approved["approved_at"]
    assert store.list_subjects() == [{"id": draft["subject"]["id"], "name": "Laços", "exercise_count": 1}]
    listed = store.list_approved_exercises(draft["subject"]["id"])
    assert listed[0]["id"] == exercise_id
    assert listed[0]["title"] == "Somar pares"


def test_update_draft_replaces_blocks_and_examples(tmp_path):
    store = ExerciseStore(tmp_path / "db.sqlite")
    exercise_id = store.create_draft(sample_payload())
    updated = sample_payload()
    updated["title"] = "Somar números pares"
    updated["blocks"] = updated["blocks"][:1]
    updated["examples"] = []

    saved = store.update_draft(exercise_id, updated)

    assert saved["title"] == "Somar números pares"
    assert len(saved["blocks"]) == 1
    assert saved["examples"] == []
```

- [ ] **Step 2: Run tests to verify they fail**

Run:

```bash
PYTHONPATH=backend python -m pytest backend/tests/test_storage.py -q
```

Expected: FAIL because `flow_live.storage` does not exist.

- [ ] **Step 3: Implement SQLite store**

Create `backend/flow_live/storage.py` with these public methods:

```python
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4


SCHEMA = """
create table if not exists subjects (
    id text primary key,
    name text not null unique,
    created_at text not null
);

create table if not exists exercises (
    id text primary key,
    subject_id text not null references subjects(id),
    status text not null check(status in ('draft', 'approved')),
    title text not null,
    prompt text not null,
    reference_code text not null,
    mermaid text not null,
    generation_payload_json text not null,
    created_at text not null,
    updated_at text not null,
    approved_at text
);

create table if not exists flow_blocks (
    id text not null,
    exercise_id text not null references exercises(id) on delete cascade,
    mermaid_node_id text not null,
    label text not null,
    kind text not null,
    sort_order integer not null,
    rubric_json text not null,
    hint text not null,
    primary key (exercise_id, id)
);

create table if not exists test_examples (
    id text primary key,
    exercise_id text not null references exercises(id) on delete cascade,
    label text not null,
    stdin text not null,
    expected_stdout text not null,
    is_suggested integer not null default 1,
    sort_order integer not null
);
"""


class ExerciseStore:
    def __init__(self, database_path):
        self.database_path = Path(database_path)
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self.init_db()

    def connect(self):
        conn = sqlite3.connect(self.database_path)
        conn.row_factory = sqlite3.Row
        conn.execute("pragma foreign_keys = on")
        return conn

    def init_db(self):
        with self.connect() as conn:
            conn.executescript(SCHEMA)

    def create_draft(self, payload):
        now = utc_now()
        exercise_id = uuid4().hex
        with self.connect() as conn:
            subject_id = self._ensure_subject(conn, payload["subject"], now)
            self._insert_exercise(conn, exercise_id, subject_id, "draft", payload, now, None)
            self._replace_children(conn, exercise_id, payload)
        return exercise_id

    def update_draft(self, exercise_id, payload):
        now = utc_now()
        with self.connect() as conn:
            current = conn.execute("select status from exercises where id = ?", (exercise_id,)).fetchone()
            if current is None:
                raise KeyError("Exercise not found.")
            if current["status"] != "draft":
                raise ValueError("Only draft exercises can be edited.")
            subject_id = self._ensure_subject(conn, payload["subject"], now)
            conn.execute(
                """
                update exercises
                   set subject_id = ?, title = ?, prompt = ?, reference_code = ?,
                       mermaid = ?, generation_payload_json = ?, updated_at = ?
                 where id = ?
                """,
                (
                    subject_id,
                    payload["title"],
                    payload["prompt"],
                    payload["referenceCode"],
                    payload["mermaid"],
                    json.dumps(payload, ensure_ascii=False),
                    now,
                    exercise_id,
                ),
            )
            self._replace_children(conn, exercise_id, payload)
        return self.get_exercise(exercise_id)

    def approve_exercise(self, exercise_id):
        now = utc_now()
        with self.connect() as conn:
            result = conn.execute(
                "update exercises set status = 'approved', approved_at = ?, updated_at = ? where id = ?",
                (now, now, exercise_id),
            )
            if result.rowcount == 0:
                raise KeyError("Exercise not found.")
        return self.get_exercise(exercise_id)

    def get_exercise(self, exercise_id):
        with self.connect() as conn:
            row = conn.execute(
                """
                select e.*, s.id as subject_id_value, s.name as subject_name
                  from exercises e
                  join subjects s on s.id = e.subject_id
                 where e.id = ?
                """,
                (exercise_id,),
            ).fetchone()
            if row is None:
                return None
            blocks = conn.execute(
                "select * from flow_blocks where exercise_id = ? order by sort_order",
                (exercise_id,),
            ).fetchall()
            examples = conn.execute(
                "select * from test_examples where exercise_id = ? order by sort_order",
                (exercise_id,),
            ).fetchall()
        return serialize_exercise(row, blocks, examples)

    def list_subjects(self):
        with self.connect() as conn:
            rows = conn.execute(
                """
                select s.id, s.name, count(e.id) as exercise_count
                  from subjects s
                  join exercises e on e.subject_id = s.id and e.status = 'approved'
                 group by s.id, s.name
                 order by lower(s.name)
                """
            ).fetchall()
        return [dict(row) for row in rows]

    def list_approved_exercises(self, subject_id):
        with self.connect() as conn:
            rows = conn.execute(
                """
                select id, title, prompt, approved_at
                  from exercises
                 where subject_id = ? and status = 'approved'
                 order by approved_at desc, title
                """,
                (subject_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    def _ensure_subject(self, conn, name, now):
        cleaned = str(name).strip()
        if not cleaned:
            cleaned = "Sem assunto"
        row = conn.execute("select id from subjects where lower(name) = lower(?)", (cleaned,)).fetchone()
        if row:
            return row["id"]
        subject_id = uuid4().hex
        conn.execute(
            "insert into subjects (id, name, created_at) values (?, ?, ?)",
            (subject_id, cleaned, now),
        )
        return subject_id

    def _insert_exercise(self, conn, exercise_id, subject_id, status, payload, now, approved_at):
        conn.execute(
            """
            insert into exercises (
                id, subject_id, status, title, prompt, reference_code, mermaid,
                generation_payload_json, created_at, updated_at, approved_at
            )
            values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                exercise_id,
                subject_id,
                status,
                payload["title"],
                payload["prompt"],
                payload["referenceCode"],
                payload["mermaid"],
                json.dumps(payload, ensure_ascii=False),
                now,
                now,
                approved_at,
            ),
        )

    def _replace_children(self, conn, exercise_id, payload):
        conn.execute("delete from flow_blocks where exercise_id = ?", (exercise_id,))
        conn.execute("delete from test_examples where exercise_id = ?", (exercise_id,))
        for index, block in enumerate(payload.get("blocks", [])):
            conn.execute(
                """
                insert into flow_blocks (
                    id, exercise_id, mermaid_node_id, label, kind, sort_order, rubric_json, hint
                )
                values (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    block["id"],
                    exercise_id,
                    block["mermaidNodeId"],
                    block["label"],
                    block["kind"],
                    index,
                    json.dumps(block["rubric"], ensure_ascii=False),
                    block["hint"],
                ),
            )
        for index, example in enumerate(payload.get("examples", [])):
            conn.execute(
                """
                insert into test_examples (
                    id, exercise_id, label, stdin, expected_stdout, is_suggested, sort_order
                )
                values (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    uuid4().hex,
                    exercise_id,
                    example["label"],
                    example.get("stdin", ""),
                    example.get("expected_stdout", ""),
                    1 if example.get("is_suggested", True) else 0,
                    index,
                ),
            )


def serialize_exercise(row, blocks, examples):
    return {
        "id": row["id"],
        "status": row["status"],
        "title": row["title"],
        "prompt": row["prompt"],
        "referenceCode": row["reference_code"],
        "mermaid": row["mermaid"],
        "generationPayload": json.loads(row["generation_payload_json"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "approved_at": row["approved_at"],
        "subject": {"id": row["subject_id_value"], "name": row["subject_name"]},
        "blocks": [
            {
                "id": block["id"],
                "mermaidNodeId": block["mermaid_node_id"],
                "label": block["label"],
                "kind": block["kind"],
                "rubric": json.loads(block["rubric_json"]),
                "hint": block["hint"],
            }
            for block in blocks
        ],
        "examples": [
            {
                "id": example["id"],
                "label": example["label"],
                "stdin": example["stdin"],
                "expected_stdout": example["expected_stdout"],
                "is_suggested": bool(example["is_suggested"]),
            }
            for example in examples
        ],
    }


def utc_now():
    return datetime.now(timezone.utc).isoformat()
```

- [ ] **Step 4: Run storage tests**

Run:

```bash
PYTHONPATH=backend python -m pytest backend/tests/test_storage.py -q
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/flow_live/storage.py backend/tests/test_storage.py
git commit -m "feat: add exercise store"
```

---

### Task 3: Generated Payload Validation

**Files:**
- Create: `backend/flow_live/validation.py`
- Create: `backend/tests/test_validation.py`

- [ ] **Step 1: Write validation tests**

Create `backend/tests/test_validation.py`:

```python
import pytest

from flow_live.validation import (
    GeneratedPayloadError,
    extract_mermaid_node_ids,
    normalize_generated_payload,
)


def valid_payload():
    return {
        "title": "Dobro de um número",
        "subject": "Entrada e saída",
        "prompt": "Leia um número e mostre o dobro.",
        "referenceCode": "n = int(input())\nprint(n * 2)",
        "mermaid": 'flowchart TD\nA(["Início"])\nB[/"Ler número"/]\nC["Calcular dobro"]\nD[/"Mostrar resultado"/]\nE(["Fim"])\nA --> B\nB --> C\nC --> D\nD --> E',
        "blocks": [
            {
                "id": "read_number",
                "mermaidNodeId": "B",
                "label": "Ler número",
                "kind": "input",
                "rubric": {"acceptedEvidence": [{"type": "call", "name": "input"}]},
                "hint": "Leia o valor antes de calcular.",
            }
        ],
        "examples": [{"label": "Exemplo", "stdin": "5\n", "expected_stdout": "10\n"}],
    }


def test_extract_mermaid_node_ids_for_common_shapes():
    mermaid = 'flowchart TD\nA(["Início"])\nB[/"Ler número"/]\nC{"É par?"}\nD["Somar"]\nA --> B\nB --> C\nC --> D'

    assert extract_mermaid_node_ids(mermaid) == {"A", "B", "C", "D"}


def test_normalize_generated_payload_keeps_valid_payload():
    normalized = normalize_generated_payload(valid_payload(), fallback_prompt="Prompt original", fallback_code="print(1)")

    assert normalized["title"] == "Dobro de um número"
    assert normalized["blocks"][0]["mermaidNodeId"] == "B"
    assert normalized["examples"][0]["expected_stdout"] == "10\n"


def test_normalize_rejects_missing_block_node():
    payload = valid_payload()
    payload["blocks"][0]["mermaidNodeId"] = "Z"

    with pytest.raises(GeneratedPayloadError, match="mermaidNodeId"):
        normalize_generated_payload(payload, fallback_prompt="Prompt original", fallback_code="print(1)")


def test_normalize_rejects_duplicate_block_ids():
    payload = valid_payload()
    payload["blocks"].append(dict(payload["blocks"][0]))

    with pytest.raises(GeneratedPayloadError, match="duplicate"):
        normalize_generated_payload(payload, fallback_prompt="Prompt original", fallback_code="print(1)")
```

- [ ] **Step 2: Run tests to verify they fail**

Run:

```bash
PYTHONPATH=backend python -m pytest backend/tests/test_validation.py -q
```

Expected: FAIL because `flow_live.validation` does not exist.

- [ ] **Step 3: Implement validation**

Create `backend/flow_live/validation.py`:

```python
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
```

- [ ] **Step 4: Run validation tests**

Run:

```bash
PYTHONPATH=backend python -m pytest backend/tests/test_validation.py -q
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/flow_live/validation.py backend/tests/test_validation.py
git commit -m "feat: validate generated exercises"
```

---

### Task 4: AI Generation Service

**Files:**
- Create: `backend/flow_live/ai.py`
- Create: `backend/tests/test_ai.py`

- [ ] **Step 1: Write AI service tests**

Create `backend/tests/test_ai.py`:

```python
import json

import pytest

from flow_live.ai import (
    MissingAIConfiguration,
    OpenAIAssistantService,
    build_exercise_generation_messages,
)


def test_generation_messages_include_prompt_and_reference_code():
    messages = build_exercise_generation_messages(
        prompt="Leia um número e mostre o dobro.",
        reference_code="n = int(input())\nprint(n * 2)",
        subject="Entrada e saída",
        examples=[{"stdin": "5\n", "expected_stdout": "10\n"}],
    )

    combined = "\n".join(message["content"] for message in messages)
    assert "Leia um número" in combined
    assert "n = int(input())" in combined
    assert "flowchart TD" in combined
    assert "blocks" in combined


def test_openai_service_requires_api_key():
    service = OpenAIAssistantService(api_key="", model="gpt-4o")

    with pytest.raises(MissingAIConfiguration):
        service.generate_exercise("Enunciado", "print(1)", "Assunto", [])


class FakeChoice:
    def __init__(self, content):
        self.message = type("Message", (), {"content": content})


class FakeResponse:
    def __init__(self, content):
        self.choices = [FakeChoice(content)]


class FakeCompletions:
    def __init__(self, content):
        self.content = content
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        return FakeResponse(self.content)


class FakeClient:
    def __init__(self, content):
        self.chat = type("Chat", (), {"completions": FakeCompletions(content)})


def test_openai_service_parses_generation_json():
    content = json.dumps(
        {
            "title": "Dobro",
            "subject": "Entrada",
            "prompt": "Leia e dobre.",
            "referenceCode": "n = int(input())\nprint(n * 2)",
            "mermaid": 'flowchart TD\nA(["Início"])\nB[/"Ler número"/]\nA --> B',
            "blocks": [
                {
                    "id": "read",
                    "mermaidNodeId": "B",
                    "label": "Ler número",
                    "kind": "input",
                    "rubric": {"acceptedEvidence": [{"type": "call", "name": "input"}]},
                    "hint": "Leia o número.",
                }
            ],
            "examples": [],
        }
    )
    service = OpenAIAssistantService(api_key="test", model="gpt-4o", client=FakeClient(content))

    payload = service.generate_exercise("Leia e dobre.", "n = int(input())\nprint(n * 2)", "Entrada", [])

    assert payload["title"] == "Dobro"
    assert payload["blocks"][0]["id"] == "read"
```

- [ ] **Step 2: Run tests to verify they fail**

Run:

```bash
PYTHONPATH=backend python -m pytest backend/tests/test_ai.py -q
```

Expected: FAIL because `flow_live.ai` does not exist.

- [ ] **Step 3: Implement AI service**

Create `backend/flow_live/ai.py`:

```python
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
```

- [ ] **Step 4: Run AI tests**

Run:

```bash
PYTHONPATH=backend python -m pytest backend/tests/test_ai.py -q
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/flow_live/ai.py backend/tests/test_ai.py
git commit -m "feat: add ai exercise service"
```

---

### Task 5: Exercise API

**Files:**
- Modify: `backend/flow_live/app.py`
- Modify: `backend/tests/test_api.py`

- [ ] **Step 1: Write API tests**

Create `backend/tests/test_api.py`:

```python
import pytest

from flow_live.app import create_app


class FakeGenerator:
    def generate_exercise(self, prompt, reference_code, subject, examples):
        return {
            "title": "Dobro",
            "subject": subject or "Entrada",
            "prompt": prompt,
            "referenceCode": reference_code,
            "mermaid": 'flowchart TD\nA(["Início"])\nB[/"Ler número"/]\nC["Calcular dobro"]\nD([\"Fim\"])\nA --> B\nB --> C\nC --> D',
            "blocks": [
                {
                    "id": "read",
                    "mermaidNodeId": "B",
                    "label": "Ler número",
                    "kind": "input",
                    "rubric": {"acceptedEvidence": [{"type": "call", "name": "input"}]},
                    "hint": "Leia o número.",
                }
            ],
            "examples": examples,
        }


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


def test_create_draft_requires_prompt_and_reference_code(client):
    response = client.post("/api/exercises/drafts", json={"subject": "Entrada"})

    assert response.status_code == 400
    assert "prompt" in response.get_json()["error"]
    assert "referenceCode" in response.get_json()["error"]
```

- [ ] **Step 2: Run tests to verify they fail**

Run:

```bash
PYTHONPATH=backend python -m pytest backend/tests/test_api.py -q
```

Expected: FAIL because the exercise API routes do not exist.

- [ ] **Step 3: Wire store, generator, and routes**

Modify `backend/flow_live/app.py` to import and initialize services:

```python
from flask import Flask, jsonify, request

from .ai import MissingAIConfiguration, OpenAIAssistantService
from .storage import ExerciseStore
from .validation import GeneratedPayloadError, normalize_generated_payload
```

Inside `create_app`, after config is loaded:

```python
    store = ExerciseStore(app.config["DATABASE_PATH"])
    generator = app.config["GENERATOR"] or OpenAIAssistantService()
    assistant = app.config["ASSISTANT"] or generator
    app.extensions["exercise_store"] = store
    app.extensions["exercise_generator"] = generator
    app.extensions["exercise_assistant"] = assistant
```

Add these route functions before `return app`:

```python
    @app.post("/api/exercises/drafts")
    def create_draft_exercise():
        payload = request.get_json(silent=True) or {}
        errors = require_fields(payload, ["prompt", "referenceCode"])
        if errors:
            return jsonify({"error": ", ".join(errors)}), 400
        try:
            generated = generator.generate_exercise(
                clean(payload.get("prompt")),
                clean(payload.get("referenceCode")),
                clean(payload.get("subject")) or "Sem assunto",
                payload.get("examples") or [],
            )
            normalized = normalize_generated_payload(
                generated,
                fallback_prompt=clean(payload.get("prompt")),
                fallback_code=clean(payload.get("referenceCode")),
            )
            exercise_id = store.create_draft(normalized)
        except MissingAIConfiguration as exc:
            return jsonify({"error": str(exc)}), 503
        except GeneratedPayloadError as exc:
            return jsonify({"error": str(exc)}), 422
        return jsonify({"exercise": store.get_exercise(exercise_id)}), 201

    @app.put("/api/exercises/<exercise_id>")
    def update_draft_exercise(exercise_id):
        payload = request.get_json(silent=True) or {}
        try:
            normalized = normalize_generated_payload(
                payload,
                fallback_prompt=clean(payload.get("prompt")),
                fallback_code=clean(payload.get("referenceCode")),
            )
            exercise = store.update_draft(exercise_id, normalized)
        except KeyError:
            return jsonify({"error": "Exercise not found."}), 404
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 409
        except GeneratedPayloadError as exc:
            return jsonify({"error": str(exc)}), 422
        return jsonify({"exercise": exercise})

    @app.post("/api/exercises/<exercise_id>/approve")
    def approve_exercise(exercise_id):
        exercise = store.get_exercise(exercise_id)
        if exercise is None:
            return jsonify({"error": "Exercise not found."}), 404
        try:
            normalize_generated_payload(
                exercise["generationPayload"],
                fallback_prompt=exercise["prompt"],
                fallback_code=exercise["referenceCode"],
            )
            approved = store.approve_exercise(exercise_id)
        except GeneratedPayloadError as exc:
            return jsonify({"error": str(exc)}), 422
        return jsonify({"exercise": approved})

    @app.get("/api/subjects")
    def list_subjects():
        return jsonify({"subjects": store.list_subjects()})

    @app.get("/api/subjects/<subject_id>/exercises")
    def list_subject_exercises(subject_id):
        return jsonify({"exercises": store.list_approved_exercises(subject_id)})

    @app.get("/api/exercises/<exercise_id>")
    def get_exercise(exercise_id):
        exercise = store.get_exercise(exercise_id)
        if exercise is None:
            return jsonify({"error": "Exercise not found."}), 404
        return jsonify({"exercise": exercise})
```

Add helpers at module level:

```python
def clean(value):
    return str(value or "").strip()


def require_fields(payload, fields):
    return [field for field in fields if not clean(payload.get(field))]
```

- [ ] **Step 4: Run backend API tests**

Run:

```bash
PYTHONPATH=backend python -m pytest backend/tests/test_api.py -q
```

Expected: PASS.

- [ ] **Step 5: Run all backend tests**

Run:

```bash
PYTHONPATH=backend python -m pytest backend/tests -q
```

Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add backend/flow_live/app.py backend/tests/test_api.py
git commit -m "feat: add exercise api"
```

---

### Task 6: Hint And Final Review API

**Files:**
- Modify: `backend/flow_live/app.py`
- Modify: `backend/tests/test_api.py`

- [ ] **Step 1: Add assistant route tests**

Append to `backend/tests/test_api.py`:

```python
class FakeAssistant(FakeGenerator):
    def create_hint(self, exercise, student_code, pending_blocks):
        return f"Dica para {pending_blocks[0]['label']}: pense na entrada."

    def create_final_review(self, exercise, student_code, run_result):
        return "Sua solução está no caminho certo, mas confira a saída esperada."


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
```

- [ ] **Step 2: Run tests to verify they fail**

Run:

```bash
PYTHONPATH=backend python -m pytest backend/tests/test_api.py::test_hint_endpoint_returns_short_hint backend/tests/test_api.py::test_final_review_endpoint_returns_feedback -q
```

Expected: FAIL because hint and final-review routes do not exist.

- [ ] **Step 3: Add assistant routes**

Add to `backend/flow_live/app.py` before `return app`:

```python
    @app.post("/api/exercises/<exercise_id>/hint")
    def create_hint(exercise_id):
        exercise = store.get_exercise(exercise_id)
        if exercise is None:
            return jsonify({"error": "Exercise not found."}), 404
        payload = request.get_json(silent=True) or {}
        pending_ids = set(payload.get("pendingBlockIds") or [])
        pending_blocks = [block for block in exercise["blocks"] if block["id"] in pending_ids]
        if not pending_blocks:
            pending_blocks = exercise["blocks"]
        try:
            hint = assistant.create_hint(exercise, clean(payload.get("studentCode")), pending_blocks)
        except MissingAIConfiguration as exc:
            return jsonify({"error": str(exc)}), 503
        return jsonify({"hint": hint})

    @app.post("/api/exercises/<exercise_id>/final-review")
    def create_final_review(exercise_id):
        exercise = store.get_exercise(exercise_id)
        if exercise is None:
            return jsonify({"error": "Exercise not found."}), 404
        payload = request.get_json(silent=True) or {}
        try:
            feedback = assistant.create_final_review(
                exercise,
                clean(payload.get("studentCode")),
                payload.get("runResult") or {},
            )
        except MissingAIConfiguration as exc:
            return jsonify({"error": str(exc)}), 503
        return jsonify({"feedback": feedback})
```

- [ ] **Step 4: Run backend tests**

Run:

```bash
PYTHONPATH=backend python -m pytest backend/tests -q
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/flow_live/app.py backend/tests/test_api.py
git commit -m "feat: add exercise assistance api"
```

---

### Task 7: Frontend Foundation And API Client

**Files:**
- Create: `frontend/package.json`
- Create: `frontend/index.html`
- Create: `frontend/vite.config.js`
- Create: `frontend/vitest.config.js`
- Create: `frontend/src/main.js`
- Create: `frontend/src/App.vue`
- Create: `frontend/src/style.css`
- Create: `frontend/src/api/client.js`
- Create: `frontend/src/tests/api-client.test.js`

- [ ] **Step 1: Write API client tests**

Create `frontend/src/tests/api-client.test.js`:

```javascript
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiClient } from '../api/client.js';

describe('ApiClient', () => {
  beforeEach(() => {
    global.fetch = vi.fn(async () => ({
      ok: true,
      json: async () => ({ subjects: [{ id: 's1', name: 'Laços' }] }),
    }));
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('loads subjects from the backend', async () => {
    const client = new ApiClient('http://localhost:4000');

    const subjects = await client.listSubjects();

    expect(subjects).toEqual([{ id: 's1', name: 'Laços' }]);
    expect(fetch).toHaveBeenCalledWith('http://localhost:4000/api/subjects', expect.objectContaining({ headers: expect.any(Object) }));
  });

  it('throws backend error messages', async () => {
    global.fetch = vi.fn(async () => ({
      ok: false,
      json: async () => ({ error: 'Falha controlada' }),
    }));
    const client = new ApiClient('http://localhost:4000');

    await expect(client.listSubjects()).rejects.toThrow('Falha controlada');
  });
});
```

- [ ] **Step 2: Run frontend test to verify it fails**

Run:

```bash
cd frontend && npm test -- --run src/tests/api-client.test.js
```

Expected: FAIL because frontend files do not exist.

- [ ] **Step 3: Add frontend foundation**

Create `frontend/package.json`:

```json
{
  "name": "fluxograma-live-frontend",
  "private": true,
  "version": "0.1.0",
  "type": "module",
  "scripts": {
    "dev": "vite",
    "build": "vite build",
    "test": "vitest"
  },
  "dependencies": {
    "@codemirror/lang-python": "^6.1.7",
    "@codemirror/theme-one-dark": "^6.1.3",
    "@vue/test-utils": "^2.4.6",
    "codemirror": "^6.0.1",
    "lucide-vue-next": "^0.468.0",
    "mermaid": "^11.4.1",
    "vue": "^3.5.13"
  },
  "devDependencies": {
    "@vitejs/plugin-vue": "^5.2.1",
    "jsdom": "^25.0.1",
    "vite": "^6.0.1",
    "vitest": "^2.1.8"
  }
}
```

Create `frontend/index.html`:

```html
<!doctype html>
<html lang="pt-BR">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>Fluxograma Live</title>
  </head>
  <body>
    <div id="app"></div>
    <script type="module" src="/src/main.js"></script>
  </body>
</html>
```

Create `frontend/vite.config.js`:

```javascript
import { defineConfig } from 'vite';
import vue from '@vitejs/plugin-vue';

export default defineConfig({
  plugins: [vue()],
  server: {
    port: 5173,
  },
});
```

Create `frontend/vitest.config.js`:

```javascript
import { defineConfig } from 'vitest/config';
import vue from '@vitejs/plugin-vue';

export default defineConfig({
  plugins: [vue()],
  test: {
    environment: 'jsdom',
    globals: true,
  },
});
```

Create `frontend/src/main.js`:

```javascript
import { createApp } from 'vue';
import App from './App.vue';
import './style.css';

createApp(App).mount('#app');
```

Create `frontend/src/App.vue`:

```vue
<template>
  <main class="app-shell">
    <header class="topbar">
      <div>
        <p class="eyebrow">Fluxograma Live</p>
        <h1>Exercícios Python com fluxograma vivo</h1>
      </div>
    </header>
    <section class="panel">
      <p>Base do app carregada.</p>
    </section>
  </main>
</template>
```

Create `frontend/src/style.css`:

```css
:root {
  font-family: Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
  color: #172033;
  background: #eef2f7;
  font-synthesis: none;
  text-rendering: optimizeLegibility;
  -webkit-font-smoothing: antialiased;
  -moz-osx-font-smoothing: grayscale;
}

* {
  box-sizing: border-box;
}

body {
  margin: 0;
  min-width: 320px;
  min-height: 100vh;
}

button,
textarea,
input {
  font: inherit;
}

button {
  border: 0;
  cursor: pointer;
}

button:disabled {
  cursor: not-allowed;
  opacity: 0.55;
}

code,
pre,
.code-font {
  font-family: "SFMono-Regular", Consolas, "Liberation Mono", monospace;
}

.app-shell {
  width: min(1500px, 100%);
  margin: 0 auto;
  padding: 24px;
}

.topbar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 16px;
  margin-bottom: 18px;
}

.topbar h1 {
  margin: 0;
  font-size: 2rem;
  letter-spacing: 0;
}

.eyebrow {
  margin: 0 0 6px;
  color: #64748b;
  font-size: 0.76rem;
  font-weight: 700;
  letter-spacing: 0.08em;
  text-transform: uppercase;
}

.panel {
  background: #ffffff;
  border: 1px solid #dbe4ee;
  border-radius: 8px;
  box-shadow: 0 12px 35px rgba(15, 23, 42, 0.06);
  padding: 22px;
}
```

Create `frontend/src/api/client.js`:

```javascript
export class ApiClient {
  constructor(baseUrl = import.meta.env.VITE_API_BASE_URL || 'http://localhost:4000') {
    this.baseUrl = baseUrl.replace(/\/$/, '');
  }

  async listSubjects() {
    const data = await this.request('/api/subjects');
    return data.subjects || [];
  }

  async listExercises(subjectId) {
    const data = await this.request(`/api/subjects/${encodeURIComponent(subjectId)}/exercises`);
    return data.exercises || [];
  }

  async getExercise(exerciseId) {
    const data = await this.request(`/api/exercises/${encodeURIComponent(exerciseId)}`);
    return data.exercise;
  }

  async createDraft(payload) {
    const data = await this.request('/api/exercises/drafts', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
    return data.exercise;
  }

  async updateDraft(exerciseId, payload) {
    const data = await this.request(`/api/exercises/${encodeURIComponent(exerciseId)}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    });
    return data.exercise;
  }

  async approveExercise(exerciseId) {
    const data = await this.request(`/api/exercises/${encodeURIComponent(exerciseId)}/approve`, {
      method: 'POST',
    });
    return data.exercise;
  }

  async requestHint(exerciseId, payload) {
    return this.request(`/api/exercises/${encodeURIComponent(exerciseId)}/hint`, {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  }

  async requestFinalReview(exerciseId, payload) {
    return this.request(`/api/exercises/${encodeURIComponent(exerciseId)}/final-review`, {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  }

  async request(path, options = {}) {
    const response = await fetch(`${this.baseUrl}${path}`, {
      ...options,
      headers: {
        'Content-Type': 'application/json',
        ...(options.headers || {}),
      },
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw new Error(data.error || 'Erro inesperado.');
    }
    return data;
  }
}
```

- [ ] **Step 4: Install frontend dependencies**

Run:

```bash
cd frontend && npm install
```

Expected: exits with code 0 and creates `frontend/package-lock.json`.

- [ ] **Step 5: Run API client test**

Run:

```bash
cd frontend && npm test -- --run src/tests/api-client.test.js
```

Expected: PASS.

- [ ] **Step 6: Build frontend**

Run:

```bash
cd frontend && npm run build
```

Expected: PASS and `frontend/dist/` is generated.

- [ ] **Step 7: Commit**

```bash
git add frontend .gitignore
git commit -m "feat: add frontend foundation"
```

---

### Task 8: Teacher Creation, Review, And Catalog Views

**Files:**
- Modify: `frontend/src/App.vue`
- Modify: `frontend/src/style.css`
- Create: `frontend/src/views/CreateExerciseView.vue`
- Create: `frontend/src/views/ReviewDraftView.vue`
- Create: `frontend/src/views/CatalogView.vue`
- Create: `frontend/src/tests/practice-view.test.js`

- [ ] **Step 1: Write navigation smoke test**

Create `frontend/src/tests/practice-view.test.js` with this initial smoke test:

```javascript
import { mount } from '@vue/test-utils';
import { describe, expect, it } from 'vitest';
import App from '../App.vue';

describe('App workflow shell', () => {
  it('starts on the catalog and can switch to creation', async () => {
    const wrapper = mount(App);

    expect(wrapper.text()).toContain('Assuntos');
    await wrapper.get('[data-testid="nav-create"]').trigger('click');
    expect(wrapper.text()).toContain('Criar exercício');
  });
});
```

- [ ] **Step 2: Run test to verify it fails**

Run:

```bash
cd frontend && npm test -- --run src/tests/practice-view.test.js
```

Expected: FAIL because App does not render catalog or creation.

- [ ] **Step 3: Add workflow views**

Create `frontend/src/views/CreateExerciseView.vue`:

```vue
<template>
  <section class="panel stack">
    <div class="panel-header">
      <div>
        <p class="eyebrow">Professor</p>
        <h2>Criar exercício</h2>
      </div>
      <button class="secondary-button" type="button" @click="fillExample">Exemplo</button>
    </div>

    <form class="exercise-form" @submit.prevent="submit">
      <label>
        <span>Assunto</span>
        <input v-model="form.subject" aria-label="Assunto do exercício" />
      </label>
      <label>
        <span>Enunciado</span>
        <textarea v-model="form.prompt" rows="7" aria-label="Enunciado do exercício" />
      </label>
      <label>
        <span>Código gabarito</span>
        <textarea v-model="form.referenceCode" rows="9" class="code-font" aria-label="Código gabarito Python" />
      </label>
      <label>
        <span>Exemplos de entrada/saída opcionais</span>
        <textarea v-model="examplesText" rows="4" aria-label="Exemplos de entrada e saída" />
      </label>
      <p v-if="error" class="error-text">{{ error }}</p>
      <button class="primary-button" type="submit" :disabled="loading">
        {{ loading ? 'Gerando...' : 'Gerar rascunho' }}
      </button>
    </form>
  </section>
</template>

<script setup>
import { reactive, ref } from 'vue';

const props = defineProps({
  api: { type: Object, required: true },
});
const emit = defineEmits(['draft-created']);

const loading = ref(false);
const error = ref('');
const examplesText = ref('');
const form = reactive({
  subject: '',
  prompt: '',
  referenceCode: '',
});

const submit = async () => {
  error.value = '';
  loading.value = true;
  try {
    const draft = await props.api.createDraft({
      ...form,
      examples: parseExamples(examplesText.value),
    });
    emit('draft-created', draft);
  } catch (err) {
    error.value = err.message;
  } finally {
    loading.value = false;
  }
};

const fillExample = () => {
  form.subject = 'Entrada e saída';
  form.prompt = 'Leia um número inteiro e mostre o dobro dele.';
  form.referenceCode = 'n = int(input())\nprint(n * 2)';
  examplesText.value = 'Entrada: 5\nSaída: 10';
};

const parseExamples = (value) => {
  if (!value.trim()) return [];
  const inputMatch = value.match(/Entrada:\s*([\s\S]*?)(?:\nSaída:|$)/i);
  const outputMatch = value.match(/Saída:\s*([\s\S]*)/i);
  return [
    {
      label: 'Exemplo informado',
      stdin: inputMatch ? `${inputMatch[1].trim()}\n` : '',
      expected_stdout: outputMatch ? `${outputMatch[1].trim()}\n` : '',
    },
  ];
};
</script>
```

Create `frontend/src/views/ReviewDraftView.vue`:

```vue
<template>
  <section class="panel stack">
    <div class="panel-header">
      <div>
        <p class="eyebrow">Revisão</p>
        <h2>Revisar rascunho</h2>
      </div>
    </div>
    <label>
      <span>Título</span>
      <input v-model="editable.title" />
    </label>
    <label>
      <span>Assunto</span>
      <input v-model="editable.subject" />
    </label>
    <label>
      <span>Mermaid</span>
      <textarea v-model="editable.mermaid" rows="10" class="code-font" />
    </label>
    <div class="review-blocks">
      <article v-for="block in editable.blocks" :key="block.id" class="mini-card">
        <strong>{{ block.label }}</strong>
        <small>{{ block.kind }} - nó {{ block.mermaidNodeId }}</small>
        <p>{{ block.hint }}</p>
      </article>
    </div>
    <p v-if="error" class="error-text">{{ error }}</p>
    <div class="button-row">
      <button class="secondary-button" type="button" :disabled="loading" @click="save">Salvar ajustes</button>
      <button class="primary-button" type="button" :disabled="loading" @click="approve">Aprovar exercício</button>
    </div>
  </section>
</template>

<script setup>
import { reactive, watch, ref } from 'vue';

const props = defineProps({
  api: { type: Object, required: true },
  draft: { type: Object, required: true },
});
const emit = defineEmits(['approved']);
const loading = ref(false);
const error = ref('');
const editable = reactive({});

watch(
  () => props.draft,
  (draft) => {
    Object.assign(editable, {
      ...draft.generationPayload,
      title: draft.title,
      subject: draft.subject.name,
      mermaid: draft.mermaid,
      blocks: draft.blocks,
      examples: draft.examples,
    });
  },
  { immediate: true }
);

const save = async () => {
  loading.value = true;
  error.value = '';
  try {
    const saved = await props.api.updateDraft(props.draft.id, editable);
    Object.assign(editable, saved.generationPayload);
  } catch (err) {
    error.value = err.message;
  } finally {
    loading.value = false;
  }
};

const approve = async () => {
  loading.value = true;
  error.value = '';
  try {
    const approved = await props.api.approveExercise(props.draft.id);
    emit('approved', approved);
  } catch (err) {
    error.value = err.message;
  } finally {
    loading.value = false;
  }
};
</script>
```

Create `frontend/src/views/CatalogView.vue`:

```vue
<template>
  <section class="catalog-grid">
    <aside class="panel stack">
      <div class="panel-header compact">
        <h2>Assuntos</h2>
        <button class="icon-button" title="Atualizar" @click="loadSubjects">↻</button>
      </div>
      <p v-if="error" class="error-text">{{ error }}</p>
      <button
        v-for="subject in subjects"
        :key="subject.id"
        class="list-button"
        type="button"
        @click="selectSubject(subject)"
      >
        <strong>{{ subject.name }}</strong>
        <span>{{ subject.exercise_count }} exercício(s)</span>
      </button>
    </aside>
    <section class="panel stack">
      <h2>{{ selectedSubject ? selectedSubject.name : 'Exercícios' }}</h2>
      <p v-if="!selectedSubject" class="muted">Escolha um assunto para ver os exercícios aprovados.</p>
      <button
        v-for="exercise in exercises"
        :key="exercise.id"
        class="list-button"
        type="button"
        @click="$emit('open-exercise', exercise.id)"
      >
        <strong>{{ exercise.title }}</strong>
        <span>{{ exercise.prompt }}</span>
      </button>
    </section>
  </section>
</template>

<script setup>
import { onMounted, ref } from 'vue';

const props = defineProps({
  api: { type: Object, required: true },
});
defineEmits(['open-exercise']);

const subjects = ref([]);
const exercises = ref([]);
const selectedSubject = ref(null);
const error = ref('');

const loadSubjects = async () => {
  error.value = '';
  try {
    subjects.value = await props.api.listSubjects();
  } catch (err) {
    error.value = err.message;
  }
};

const selectSubject = async (subject) => {
  selectedSubject.value = subject;
  exercises.value = await props.api.listExercises(subject.id);
};

onMounted(loadSubjects);
</script>
```

Modify `frontend/src/App.vue`:

```vue
<template>
  <main class="app-shell">
    <header class="topbar">
      <div>
        <p class="eyebrow">Fluxograma Live</p>
        <h1>Exercícios Python com fluxograma vivo</h1>
      </div>
      <nav class="button-row">
        <button class="secondary-button" type="button" @click="view = 'catalog'">Catálogo</button>
        <button data-testid="nav-create" class="primary-button" type="button" @click="view = 'create'">Criar</button>
      </nav>
    </header>

    <CatalogView v-if="view === 'catalog'" :api="api" @open-exercise="openExercise" />
    <CreateExerciseView v-else-if="view === 'create'" :api="api" @draft-created="showDraft" />
    <ReviewDraftView v-else-if="view === 'review'" :api="api" :draft="currentDraft" @approved="showCatalog" />
    <section v-else class="panel">Exercício selecionado: {{ currentExerciseId }}</section>
  </main>
</template>

<script setup>
import { ref } from 'vue';
import { ApiClient } from './api/client.js';
import CatalogView from './views/CatalogView.vue';
import CreateExerciseView from './views/CreateExerciseView.vue';
import ReviewDraftView from './views/ReviewDraftView.vue';

const api = new ApiClient();
const view = ref('catalog');
const currentDraft = ref(null);
const currentExerciseId = ref('');

const showDraft = (draft) => {
  currentDraft.value = draft;
  view.value = 'review';
};

const showCatalog = () => {
  currentDraft.value = null;
  view.value = 'catalog';
};

const openExercise = (exerciseId) => {
  currentExerciseId.value = exerciseId;
  view.value = 'practice';
};
</script>
```

- [ ] **Step 4: Extend shared CSS**

Append to `frontend/src/style.css`:

```css
.panel-header,
.button-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.panel-header.compact {
  margin-bottom: 8px;
}

.stack {
  display: grid;
  gap: 14px;
}

.exercise-form {
  display: grid;
  gap: 14px;
}

label {
  display: grid;
  gap: 8px;
  color: #334155;
  font-weight: 700;
}

input,
textarea {
  width: 100%;
  color: #0f172a;
  background: #f8fafc;
  border: 1px solid #cbd5e1;
  border-radius: 8px;
  padding: 12px;
  line-height: 1.5;
}

.primary-button,
.secondary-button,
.icon-button,
.list-button {
  min-height: 40px;
  border-radius: 8px;
  font-weight: 700;
}

.primary-button {
  padding: 0 18px;
  color: #ffffff;
  background: #0f766e;
}

.secondary-button {
  padding: 0 14px;
  color: #1f2937;
  background: #e2e8f0;
}

.icon-button {
  width: 40px;
  color: #334155;
  background: #e2e8f0;
}

.catalog-grid {
  display: grid;
  grid-template-columns: minmax(260px, 0.34fr) minmax(0, 1fr);
  gap: 18px;
}

.list-button {
  display: grid;
  gap: 4px;
  padding: 14px;
  text-align: left;
  color: #172033;
  background: #f8fafc;
  border: 1px solid #dbe4ee;
}

.list-button span,
.muted {
  color: #64748b;
  font-weight: 500;
}

.error-text {
  color: #b91c1c;
  font-weight: 700;
}

.review-blocks {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
  gap: 12px;
}

.mini-card {
  border: 1px solid #dbe4ee;
  border-radius: 8px;
  padding: 12px;
  background: #f8fafc;
}

@media (max-width: 820px) {
  .catalog-grid {
    grid-template-columns: 1fr;
  }

  .topbar {
    align-items: flex-start;
    flex-direction: column;
  }
}
```

- [ ] **Step 5: Run frontend tests**

Run:

```bash
cd frontend && npm test -- --run src/tests/practice-view.test.js src/tests/api-client.test.js
```

Expected: PASS.

- [ ] **Step 6: Build frontend**

Run:

```bash
cd frontend && npm run build
```

Expected: PASS.

- [ ] **Step 7: Commit**

```bash
git add frontend/src/App.vue frontend/src/style.css frontend/src/views frontend/src/tests/practice-view.test.js
git commit -m "feat: add teacher and catalog views"
```

---

### Task 9: Mermaid Chart With Completed Nodes

**Files:**
- Create: `frontend/src/components/MermaidChart.vue`
- Create: `frontend/src/tests/mermaid-chart.test.js`

- [ ] **Step 1: Write Mermaid component tests**

Create `frontend/src/tests/mermaid-chart.test.js`:

```javascript
import { mount } from '@vue/test-utils';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import MermaidChart from '../components/MermaidChart.vue';

vi.mock('mermaid', () => ({
  default: {
    initialize: vi.fn(),
    render: vi.fn(async () => ({
      svg: '<svg><g class="node" id="flowchart-B-1"><rect></rect><span class="nodeLabel">Ler número</span></g></svg>',
    })),
  },
}));

describe('MermaidChart', () => {
  beforeEach(() => {
    document.body.innerHTML = '';
  });

  it('applies completed class to matching Mermaid nodes', async () => {
    const wrapper = mount(MermaidChart, {
      props: {
        code: 'flowchart TD\nB[/"Ler número"/]',
        completedNodeIds: ['B'],
      },
    });
    await new Promise((resolve) => setTimeout(resolve, 0));

    expect(wrapper.html()).toContain('is-completed-node');
  });
});
```

- [ ] **Step 2: Run test to verify it fails**

Run:

```bash
cd frontend && npm test -- --run src/tests/mermaid-chart.test.js
```

Expected: FAIL because `MermaidChart.vue` does not exist.

- [ ] **Step 3: Implement Mermaid component**

Create `frontend/src/components/MermaidChart.vue`:

```vue
<template>
  <div class="mermaid-wrapper">
    <div v-if="error" class="error-box">
      <strong>Erro no fluxograma:</strong>
      <pre>{{ error }}</pre>
    </div>
    <div v-else ref="chartRef" class="mermaid-chart" v-html="svgContent"></div>
  </div>
</template>

<script setup>
import { nextTick, onMounted, ref, watch } from 'vue';
import mermaid from 'mermaid';

const props = defineProps({
  code: { type: String, required: true },
  completedNodeIds: { type: Array, default: () => [] },
  activeNodeId: { type: String, default: '' },
});

const emit = defineEmits(['node-click']);
const chartRef = ref(null);
const svgContent = ref('');
const error = ref('');

mermaid.initialize({
  startOnLoad: false,
  theme: 'neutral',
  securityLevel: 'loose',
  fontFamily: 'Segoe UI, sans-serif',
  flowchart: {
    htmlLabels: false,
    useMaxWidth: true,
    wrap: true,
  },
});

const renderChart = async () => {
  if (!props.code) return;
  error.value = '';
  try {
    const cleanedCode = props.code.trim().replace(/^(graph\s+(TD|LR|TB|BT|RL))\s*;/im, '$1');
    const { svg } = await mermaid.render(`mermaid-${Date.now()}`, cleanedCode);
    svgContent.value = svg;
    await nextTick();
    bindNodes();
  } catch (err) {
    error.value = err.message || 'Sintaxe Mermaid inválida.';
  }
};

const bindNodes = () => {
  if (!chartRef.value) return;
  chartRef.value.querySelectorAll('.node').forEach((node) => {
    const nodeId = getNodeId(node);
    node.setAttribute('data-node-id', nodeId);
    node.style.cursor = 'pointer';
    node.addEventListener('click', () => {
      emit('node-click', { nodeId, label: getNodeText(node) });
    });
  });
  applyNodeState();
};

const applyNodeState = () => {
  if (!chartRef.value) return;
  const completed = new Set(props.completedNodeIds);
  chartRef.value.querySelectorAll('.node').forEach((node) => {
    const nodeId = node.getAttribute('data-node-id') || getNodeId(node);
    node.classList.toggle('is-completed-node', completed.has(nodeId));
    node.classList.toggle('is-active-node', Boolean(props.activeNodeId && props.activeNodeId === nodeId));
  });
};

const getNodeId = (node) => {
  const rawId = node.id || '';
  const match = rawId.match(/flowchart-(.+?)-\d+$/);
  if (match) return match[1];
  return rawId.replace(/^flowchart-/, '');
};

const getNodeText = (node) => {
  const label = node.querySelector('.nodeLabel') || node.querySelector('.label');
  return (label ? label.textContent : node.textContent || '').trim();
};

onMounted(renderChart);
watch(() => props.code, renderChart);
watch(() => [props.completedNodeIds, props.activeNodeId], () => nextTick(applyNodeState), { deep: true });
</script>

<style scoped>
.mermaid-wrapper {
  width: 100%;
  min-height: 360px;
  overflow: auto;
  display: flex;
  justify-content: center;
  align-items: flex-start;
  background: #ffffff;
}

.mermaid-chart {
  width: 100%;
  display: flex;
  justify-content: center;
}

.mermaid-chart :deep(svg) {
  max-width: 100%;
  overflow: visible;
}

.mermaid-chart :deep(.node.is-completed-node rect),
.mermaid-chart :deep(.node.is-completed-node circle),
.mermaid-chart :deep(.node.is-completed-node polygon),
.mermaid-chart :deep(.node.is-completed-node path) {
  fill: #dcfce7 !important;
  stroke: #16a34a !important;
  stroke-width: 3px !important;
}

.mermaid-chart :deep(.node.is-active-node rect),
.mermaid-chart :deep(.node.is-active-node circle),
.mermaid-chart :deep(.node.is-active-node polygon),
.mermaid-chart :deep(.node.is-active-node path) {
  stroke: #0f766e !important;
  stroke-width: 4px !important;
}

.error-box {
  width: 100%;
  color: #991b1b;
  background: #fee2e2;
  border-radius: 8px;
  padding: 14px;
}
</style>
```

- [ ] **Step 4: Run Mermaid component test**

Run:

```bash
cd frontend && npm test -- --run src/tests/mermaid-chart.test.js
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/MermaidChart.vue frontend/src/tests/mermaid-chart.test.js
git commit -m "feat: render completed mermaid nodes"
```

---

### Task 10: Live Validator

**Files:**
- Create: `frontend/src/lib/liveValidator.js`
- Create: `frontend/src/tests/liveValidator.test.js`

- [ ] **Step 1: Write validator tests**

Create `frontend/src/tests/liveValidator.test.js`:

```javascript
import { describe, expect, it } from 'vitest';
import { evaluateBlocks } from '../lib/liveValidator.js';

const blocks = [
  {
    id: 'read',
    mermaidNodeId: 'B',
    label: 'Ler número',
    kind: 'input',
    rubric: { acceptedEvidence: [{ type: 'call', name: 'input' }] },
  },
  {
    id: 'loop',
    mermaidNodeId: 'C',
    label: 'Percorrer valores',
    kind: 'loop',
    rubric: { acceptedEvidence: [{ type: 'ast_node', node: 'For' }, { type: 'ast_node', node: 'While' }] },
  },
  {
    id: 'output',
    mermaidNodeId: 'D',
    label: 'Mostrar resultado',
    kind: 'output',
    rubric: { acceptedEvidence: [{ type: 'call', name: 'print' }] },
  },
];

describe('evaluateBlocks', () => {
  it('marks blocks completed from analyzer features', () => {
    const result = evaluateBlocks(blocks, {
      syntaxOk: true,
      calls: ['input', 'print'],
      astNodes: ['Assign', 'For'],
      operators: ['+='],
    });

    expect(result.completedBlockIds).toEqual(['read', 'loop', 'output']);
    expect(result.completedNodeIds).toEqual(['B', 'C', 'D']);
  });

  it('keeps blocks pending when syntax is invalid', () => {
    const result = evaluateBlocks(blocks, { syntaxOk: false, error: 'invalid syntax' });

    expect(result.completedBlockIds).toEqual([]);
    expect(result.pendingBlockIds).toEqual(['read', 'loop', 'output']);
  });
});
```

- [ ] **Step 2: Run test to verify it fails**

Run:

```bash
cd frontend && npm test -- --run src/tests/liveValidator.test.js
```

Expected: FAIL because `liveValidator.js` does not exist.

- [ ] **Step 3: Implement live validator**

Create `frontend/src/lib/liveValidator.js`:

```javascript
export function evaluateBlocks(blocks, features) {
  if (!features?.syntaxOk) {
    return {
      completedBlockIds: [],
      completedNodeIds: [],
      pendingBlockIds: blocks.map((block) => block.id),
      error: features?.error || '',
    };
  }

  const completedBlocks = [];
  for (const block of blocks) {
    if (matchesRubric(block.rubric, features)) {
      completedBlocks.push(block);
    }
  }

  return {
    completedBlockIds: completedBlocks.map((block) => block.id),
    completedNodeIds: completedBlocks.map((block) => block.mermaidNodeId),
    pendingBlockIds: blocks.filter((block) => !completedBlocks.includes(block)).map((block) => block.id),
    error: '',
  };
}

export function matchesRubric(rubric = {}, features = {}) {
  const evidence = rubric.acceptedEvidence || [];
  if (evidence.length === 0) return false;
  return evidence.some((item) => matchesEvidence(item, features));
}

function matchesEvidence(item, features) {
  if (item.type === 'call') {
    return (features.calls || []).includes(item.name);
  }
  if (item.type === 'ast_node') {
    return (features.astNodes || []).includes(item.node);
  }
  if (item.type === 'operator') {
    return (features.operators || []).includes(item.name);
  }
  if (item.type === 'comparison') {
    return (features.comparisons || []).includes(item.name);
  }
  if (item.type === 'assignment') {
    return (features.assignments || 0) > 0;
  }
  return false;
}
```

- [ ] **Step 4: Run validator tests**

Run:

```bash
cd frontend && npm test -- --run src/tests/liveValidator.test.js
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/lib/liveValidator.js frontend/src/tests/liveValidator.test.js
git commit -m "feat: add live block validator"
```

---

### Task 11: Pyodide Worker And Python Editor

**Files:**
- Create: `frontend/src/workers/pyodideWorker.js`
- Create: `frontend/src/lib/pyodideWorkerClient.js`
- Create: `frontend/src/components/PythonEditor.vue`
- Modify: `frontend/src/tests/practice-view.test.js`

- [ ] **Step 1: Add worker client unit test**

Modify the imports at the top of `frontend/src/tests/practice-view.test.js` so the file starts with:

```javascript
import { mount } from '@vue/test-utils';
import { describe, expect, it } from 'vitest';
import App from '../App.vue';
import { createWorkerClient } from '../lib/pyodideWorkerClient.js';
```

Then append this test block:

```javascript
class FakeWorker {
  constructor() {
    this.listeners = {};
  }
  postMessage(message) {
    queueMicrotask(() => {
      this.listeners.message({
        data: {
          requestId: message.requestId,
          ok: true,
          result: { stdout: '10\n', stderr: '', timedOut: false },
        },
      });
    });
  }
  addEventListener(name, callback) {
    this.listeners[name] = callback;
  }
  terminate() {}
}

describe('pyodide worker client', () => {
  it('resolves worker responses by request id', async () => {
    const client = createWorkerClient(new FakeWorker());

    const result = await client.runCode('print(10)', '');

    expect(result.stdout).toBe('10\n');
  });
});
```

- [ ] **Step 2: Run test to verify it fails**

Run:

```bash
cd frontend && npm test -- --run src/tests/practice-view.test.js
```

Expected: FAIL because `pyodideWorkerClient.js` does not exist.

- [ ] **Step 3: Implement worker client**

Create `frontend/src/lib/pyodideWorkerClient.js`:

```javascript
export function createWorkerClient(worker = new Worker(new URL('../workers/pyodideWorker.js', import.meta.url))) {
  let nextRequestId = 1;
  const pending = new Map();

  worker.addEventListener('message', (event) => {
    const { requestId, ok, result, error } = event.data;
    const entry = pending.get(requestId);
    if (!entry) return;
    pending.delete(requestId);
    clearTimeout(entry.timer);
    if (ok) {
      entry.resolve(result);
    } else {
      entry.reject(new Error(error || 'Erro no worker Python.'));
    }
  });

  const request = (type, payload, timeoutMs = 8000) => {
    const requestId = nextRequestId++;
    worker.postMessage({ requestId, type, payload });
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => {
        pending.delete(requestId);
        const timeoutError = new Error('Tempo limite de execução excedido.');
        timeoutError.timedOut = true;
        reject(timeoutError);
      }, timeoutMs);
      pending.set(requestId, { resolve, reject, timer });
    });
  };

  return {
    analyzeCode(code) {
      return request('analyze', { code }, 3000);
    },
    runCode(code, stdin) {
      return request('run', { code, stdin }, 6000).catch((err) => ({
        stdout: '',
        stderr: err.message,
        timedOut: Boolean(err.timedOut),
      }));
    },
    terminate() {
      worker.terminate();
    },
  };
}
```

- [ ] **Step 4: Implement Pyodide worker**

Create `frontend/src/workers/pyodideWorker.js`:

```javascript
let pyodidePromise;

const getPyodide = async () => {
  if (!pyodidePromise) {
    importScripts('https://cdn.jsdelivr.net/pyodide/v0.26.4/full/pyodide.js');
    pyodidePromise = loadPyodide();
  }
  return pyodidePromise;
};

self.addEventListener('message', async (event) => {
  const { requestId, type, payload } = event.data;
  try {
    const pyodide = await getPyodide();
    if (type === 'analyze') {
      const result = await analyze(pyodide, payload.code || '');
      self.postMessage({ requestId, ok: true, result });
      return;
    }
    if (type === 'run') {
      const result = await run(pyodide, payload.code || '', payload.stdin || '');
      self.postMessage({ requestId, ok: true, result });
      return;
    }
    self.postMessage({ requestId, ok: false, error: `Unknown worker action: ${type}` });
  } catch (err) {
    self.postMessage({ requestId, ok: false, error: err.message || String(err) });
  }
});

async function analyze(pyodide, code) {
  pyodide.globals.set('student_code', code);
  return JSON.parse(pyodide.runPython(`
import ast, json
code = student_code
try:
    tree = ast.parse(code)
    calls = []
    ast_nodes = []
    operators = []
    comparisons = []
    assignments = 0
    for node in ast.walk(tree):
        ast_nodes.append(type(node).__name__)
        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name):
                calls.append(node.func.id)
            elif isinstance(node.func, ast.Attribute):
                calls.append(node.func.attr)
        if isinstance(node, (ast.Assign, ast.AugAssign, ast.AnnAssign)):
            assignments += 1
        if isinstance(node, ast.AugAssign):
            operators.append(type(node.op).__name__)
            if type(node.op).__name__ == "Add":
                operators.append("+=")
        if isinstance(node, ast.Compare):
            comparisons.extend(type(op).__name__ for op in node.ops)
    json.dumps({
        "syntaxOk": True,
        "calls": sorted(set(calls)),
        "astNodes": sorted(set(ast_nodes)),
        "operators": sorted(set(operators)),
        "comparisons": sorted(set(comparisons)),
        "assignments": assignments
    })
except SyntaxError as exc:
    json.dumps({"syntaxOk": False, "error": f"{exc.msg} na linha {exc.lineno}"})
`));
}

async function run(pyodide, code, stdin) {
  pyodide.globals.set('student_code', code);
  pyodide.globals.set('student_stdin', stdin);
  return JSON.parse(pyodide.runPython(`
import builtins, io, json, sys, traceback
code = student_code
stdin_lines = iter(str(student_stdin).splitlines())
stdout = io.StringIO()
stderr = ""
old_stdout = sys.stdout
old_input = builtins.input
def fake_input(prompt=""):
    try:
        return next(stdin_lines)
    except StopIteration:
        raise EOFError("Sem entrada suficiente para input()")
try:
    sys.stdout = stdout
    builtins.input = fake_input
    exec(compile(code, "<student>", "exec"), {})
except Exception:
    stderr = traceback.format_exc()
finally:
    sys.stdout = old_stdout
    builtins.input = old_input
json.dumps({"stdout": stdout.getvalue(), "stderr": stderr, "timedOut": False})
`));
}
```

Create `frontend/src/components/PythonEditor.vue`:

```vue
<template>
  <label class="editor-wrap">
    <span>Código Python</span>
    <textarea
      class="python-editor code-font"
      :value="modelValue"
      spellcheck="false"
      aria-label="Código Python do aluno"
      @input="$emit('update:modelValue', $event.target.value)"
    />
  </label>
</template>

<script setup>
defineProps({
  modelValue: { type: String, default: '' },
});
defineEmits(['update:modelValue']);
</script>

<style scoped>
.editor-wrap {
  min-height: 100%;
}

.python-editor {
  min-height: 360px;
  resize: vertical;
  tab-size: 4;
}
</style>
```

- [ ] **Step 5: Run frontend tests**

Run:

```bash
cd frontend && npm test -- --run src/tests/practice-view.test.js
```

Expected: PASS.

- [ ] **Step 6: Build frontend**

Run:

```bash
cd frontend && npm run build
```

Expected: PASS.

- [ ] **Step 7: Commit**

```bash
git add frontend/src/workers/pyodideWorker.js frontend/src/lib/pyodideWorkerClient.js frontend/src/components/PythonEditor.vue frontend/src/tests/practice-view.test.js
git commit -m "feat: add browser python worker"
```

---

### Task 12: Practice View Integration

**Files:**
- Create: `frontend/src/views/PracticeView.vue`
- Modify: `frontend/src/App.vue`
- Modify: `frontend/src/style.css`
- Modify: `frontend/src/tests/practice-view.test.js`

- [ ] **Step 1: Add PracticeView test**

Modify the imports at the top of `frontend/src/tests/practice-view.test.js` so the file starts with:

```javascript
import { mount } from '@vue/test-utils';
import { describe, expect, it } from 'vitest';
import App from '../App.vue';
import { createWorkerClient } from '../lib/pyodideWorkerClient.js';
import PracticeView from '../views/PracticeView.vue';
```

Then append this test block:

```javascript

describe('PracticeView', () => {
  it('shows progress and asks for hints with pending blocks', async () => {
    const api = {
      getExercise: async () => ({
        id: 'e1',
        title: 'Dobro',
        prompt: 'Leia e dobre.',
        mermaid: 'flowchart TD\nB[/"Ler número"/]',
        blocks: [
          {
            id: 'read',
            mermaidNodeId: 'B',
            label: 'Ler número',
            kind: 'input',
            rubric: { acceptedEvidence: [{ type: 'call', name: 'input' }] },
            hint: 'Leia o número.',
          },
        ],
        examples: [{ label: 'Cinco', stdin: '5\n', expected_stdout: '10\n' }],
      }),
      requestHint: async () => ({ hint: 'Comece lendo a entrada.' }),
      requestFinalReview: async () => ({ feedback: 'Boa solução.' }),
    };
    const workerClient = {
      analyzeCode: async () => ({ syntaxOk: true, calls: [], astNodes: [], operators: [] }),
      runCode: async () => ({ stdout: '', stderr: '', timedOut: false }),
      terminate: () => {},
    };

    const wrapper = mount(PracticeView, {
      props: { api, exerciseId: 'e1', workerClient },
      global: { stubs: { MermaidChart: true } },
    });
    await new Promise((resolve) => setTimeout(resolve, 0));

    expect(wrapper.text()).toContain('0 de 1 blocos');
    await wrapper.get('[data-testid="hint-button"]').trigger('click');
    await new Promise((resolve) => setTimeout(resolve, 0));
    expect(wrapper.text()).toContain('Comece lendo a entrada.');
  });
});
```

- [ ] **Step 2: Run test to verify it fails**

Run:

```bash
cd frontend && npm test -- --run src/tests/practice-view.test.js
```

Expected: FAIL because `PracticeView.vue` does not exist.

- [ ] **Step 3: Implement PracticeView**

Create `frontend/src/views/PracticeView.vue`:

```vue
<template>
  <section class="practice-grid">
    <aside class="flow-column panel">
      <div class="panel-header">
        <div>
          <p class="eyebrow">Fluxograma vivo</p>
          <h2>{{ exercise?.title || 'Carregando...' }}</h2>
        </div>
        <strong>{{ completedCount }} de {{ totalBlocks }} blocos</strong>
      </div>
      <MermaidChart
        v-if="exercise"
        :code="exercise.mermaid"
        :completed-node-ids="validation.completedNodeIds"
        @node-click="activeNode = $event"
      />
      <p v-if="validation.error" class="error-text">{{ validation.error }}</p>
    </aside>

    <section class="work-column panel stack">
      <article v-if="exercise" class="prompt-box">
        <h3>Enunciado</h3>
        <p>{{ exercise.prompt }}</p>
      </article>

      <PythonEditor v-model="studentCode" />

      <div class="execution-grid">
        <label>
          <span>Entrada de teste</span>
          <textarea v-model="stdin" rows="5" class="code-font" />
        </label>
        <div class="stack">
          <div class="button-row">
            <button class="secondary-button" type="button" :disabled="!exercise" @click="loadFirstExample">Carregar exemplo</button>
            <button class="primary-button" type="button" :disabled="running" @click="runCode">Rodar</button>
          </div>
          <pre class="output-box">{{ outputText }}</pre>
        </div>
      </div>

      <div class="button-row">
        <button data-testid="hint-button" class="secondary-button" type="button" :disabled="hintLoading" @click="requestHint">
          Pedir ajuda
        </button>
        <button class="primary-button" type="button" :disabled="reviewLoading" @click="requestFinalReview">
          Verificar solução
        </button>
      </div>
      <p v-if="hint" class="feedback-box">{{ hint }}</p>
      <p v-if="finalReview" class="feedback-box">{{ finalReview }}</p>
    </section>
  </section>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue';
import MermaidChart from '../components/MermaidChart.vue';
import PythonEditor from '../components/PythonEditor.vue';
import { evaluateBlocks } from '../lib/liveValidator.js';
import { createWorkerClient } from '../lib/pyodideWorkerClient.js';

const props = defineProps({
  api: { type: Object, required: true },
  exerciseId: { type: String, required: true },
  workerClient: { type: Object, default: null },
});

const exercise = ref(null);
const studentCode = ref('');
const stdin = ref('');
const runResult = ref(null);
const outputText = ref('');
const hint = ref('');
const finalReview = ref('');
const hintLoading = ref(false);
const reviewLoading = ref(false);
const running = ref(false);
const activeNode = ref(null);
const validation = ref({ completedBlockIds: [], completedNodeIds: [], pendingBlockIds: [], error: '' });
const worker = props.workerClient || createWorkerClient();

const totalBlocks = computed(() => exercise.value?.blocks.length || 0);
const completedCount = computed(() => validation.value.completedBlockIds.length);

onMounted(async () => {
  exercise.value = await props.api.getExercise(props.exerciseId);
  validation.value = evaluateBlocks(exercise.value.blocks, { syntaxOk: true, calls: [], astNodes: [], operators: [] });
});

watch(studentCode, async (code) => {
  if (!exercise.value) return;
  const features = await worker.analyzeCode(code);
  validation.value = evaluateBlocks(exercise.value.blocks, features);
});

const loadFirstExample = () => {
  const example = exercise.value?.examples?.[0];
  if (example) {
    stdin.value = example.stdin;
  }
};

const runCode = async () => {
  running.value = true;
  try {
    runResult.value = await worker.runCode(studentCode.value, stdin.value);
    outputText.value = runResult.value.stderr || runResult.value.stdout || 'Sem saída.';
  } finally {
    running.value = false;
  }
};

const requestHint = async () => {
  hintLoading.value = true;
  try {
    const response = await props.api.requestHint(exercise.value.id, {
      studentCode: studentCode.value,
      pendingBlockIds: validation.value.pendingBlockIds,
    });
    hint.value = response.hint;
  } finally {
    hintLoading.value = false;
  }
};

const requestFinalReview = async () => {
  reviewLoading.value = true;
  try {
    const response = await props.api.requestFinalReview(exercise.value.id, {
      studentCode: studentCode.value,
      runResult: runResult.value || {},
    });
    finalReview.value = response.feedback;
  } finally {
    reviewLoading.value = false;
  }
};

onBeforeUnmount(() => {
  worker.terminate?.();
});
</script>
```

Modify `frontend/src/App.vue` to import and use `PracticeView`:

```vue
<script setup>
import { ref } from 'vue';
import { ApiClient } from './api/client.js';
import CatalogView from './views/CatalogView.vue';
import CreateExerciseView from './views/CreateExerciseView.vue';
import ReviewDraftView from './views/ReviewDraftView.vue';
import PracticeView from './views/PracticeView.vue';

const api = new ApiClient();
const view = ref('catalog');
const currentDraft = ref(null);
const currentExerciseId = ref('');

const showDraft = (draft) => {
  currentDraft.value = draft;
  view.value = 'review';
};

const showCatalog = () => {
  currentDraft.value = null;
  view.value = 'catalog';
};

const openExercise = (exerciseId) => {
  currentExerciseId.value = exerciseId;
  view.value = 'practice';
};
</script>
```

Replace the temporary practice section in `frontend/src/App.vue` template with:

```vue
    <PracticeView v-else :api="api" :exercise-id="currentExerciseId" />
```

Append to `frontend/src/style.css`:

```css
.practice-grid {
  display: grid;
  grid-template-columns: minmax(360px, 0.95fr) minmax(420px, 1.05fr);
  gap: 18px;
  align-items: start;
}

.flow-column,
.work-column {
  min-width: 0;
}

.prompt-box {
  border: 1px solid #dbe4ee;
  border-radius: 8px;
  background: #f8fafc;
  padding: 14px;
}

.execution-grid {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(240px, 0.9fr);
  gap: 14px;
}

.output-box,
.feedback-box {
  min-height: 120px;
  margin: 0;
  white-space: pre-wrap;
  border-radius: 8px;
  border: 1px solid #dbe4ee;
  background: #0f172a;
  color: #f8fafc;
  padding: 12px;
}

.feedback-box {
  min-height: auto;
  background: #ecfdf5;
  color: #14532d;
}

@media (max-width: 980px) {
  .practice-grid,
  .execution-grid {
    grid-template-columns: 1fr;
  }
}
```

- [ ] **Step 4: Run PracticeView tests**

Run:

```bash
cd frontend && npm test -- --run src/tests/practice-view.test.js
```

Expected: PASS.

- [ ] **Step 5: Run all frontend tests and build**

Run:

```bash
cd frontend && npm test -- --run && npm run build
```

Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add frontend/src/App.vue frontend/src/style.css frontend/src/views/PracticeView.vue frontend/src/tests/practice-view.test.js
git commit -m "feat: add live practice view"
```

---

### Task 13: Run Documentation And Full Verification

**Files:**
- Create: `README.md`
- Modify: `.env.example`

- [ ] **Step 1: Write run documentation**

Create `README.md`:

```markdown
# Fluxograma Live

MVP local para criar exercícios Python, gerar fluxogramas Mermaid com IA e permitir que alunos resolvam exercícios com blocos ficando verdes ao vivo.

## Requisitos

- Python 3.11+
- Node.js 20+
- Chave `OPENAI_API_KEY` para criação, dicas e verificação final

## Backend

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
python backend/flow_live/app.py
```

Backend: `http://localhost:4000`

## Frontend

```bash
cd frontend
npm install
npm run dev
```

Frontend: `http://localhost:5173`

## Testes

```bash
PYTHONPATH=backend python -m pytest backend/tests -q
cd frontend && npm test -- --run && npm run build
```

## Fluxo De Uso

1. Abra o frontend.
2. Clique em Criar.
3. Informe assunto, enunciado e gabarito.
4. Gere o rascunho com IA.
5. Revise e aprove.
6. Volte ao catálogo.
7. Abra o exercício.
8. Digite uma solução Python.
9. Rode exemplos, peça dicas e faça verificação final.
```

- [ ] **Step 2: Run backend test suite**

Run:

```bash
PYTHONPATH=backend python -m pytest backend/tests -q
```

Expected: PASS.

- [ ] **Step 3: Run frontend tests and build**

Run:

```bash
cd frontend && npm test -- --run && npm run build
```

Expected: PASS.

- [ ] **Step 4: Manual smoke test with local servers**

Run backend:

```bash
PYTHONPATH=backend python backend/flow_live/app.py
```

In a second terminal, run frontend:

```bash
cd frontend && npm run dev
```

Open `http://localhost:5173`. Verify:

- The catalog loads.
- The creation page opens.
- With `OPENAI_API_KEY` configured, a draft can be generated.
- A draft can be approved.
- The approved exercise appears under its subject.
- The practice page opens.
- Typing code with `input()` and `print()` changes matching Mermaid nodes to green.
- Running code with example input shows stdout or an exception.
- Hint and final review buttons return backend responses when OpenAI is configured.

- [ ] **Step 5: Commit**

```bash
git add README.md .env.example
git commit -m "docs: add local run instructions"
```

---

## Final Verification

Run:

```bash
git status --short
PYTHONPATH=backend python -m pytest backend/tests -q
cd frontend && npm test -- --run && npm run build
```

Expected:

- `git status --short` shows no unstaged implementation changes after final commit.
- Backend tests pass.
- Frontend tests pass.
- Frontend build passes.

## Self-Review Notes

Spec coverage:

- Local MVP with no login: Tasks 1, 5, 7, 8, 13.
- Flask + SQLite backend: Tasks 1, 2, 5, 6.
- OpenAI generation, hints, final review: Tasks 4, 5, 6.
- JSON validation and Mermaid node checks: Task 3.
- Subject catalog and approved exercises: Tasks 2, 5, 8.
- Mermaid live blocks: Tasks 9, 10, 12.
- Pyodide browser execution and input/stdout capture: Task 11.
- Error handling for missing OpenAI, invalid generation, syntax, execution: Tasks 3, 5, 6, 10, 11, 12.
- Tests for backend, frontend, validator, Mermaid, and practice flow: Tasks 1 through 13.

No scope outside MVP is included: login, turmas, hosted deploy, ranking, and student history remain excluded.
