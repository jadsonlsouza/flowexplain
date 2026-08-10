import json
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

from .validation import extract_mermaid_nodes, normalize_mermaid_node_shapes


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

create table if not exists rubric_candidates (
    token text primary key,
    exercise_id text not null references exercises(id) on delete cascade,
    blocks_json text not null,
    attempt integer not null,
    expires_at text not null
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
        with self.connect() as conn:
            current = conn.execute("select status from exercises where id = ?", (exercise_id,)).fetchone()
            if current is None:
                raise KeyError("Exercise not found.")
            if current["status"] != "approved":
                now = utc_now()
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

    def replace_blocks(self, exercise_id, blocks):
        with self.connect() as conn:
            current = conn.execute(
                "select generation_payload_json from exercises where id = ?",
                (exercise_id,),
            ).fetchone()
            if current is None:
                raise KeyError("Exercise not found.")

            generation_payload = json.loads(current["generation_payload_json"])
            generation_payload["blocks"] = blocks
            self._replace_block_rows(conn, exercise_id, blocks)
            conn.execute(
                "update exercises set generation_payload_json = ? where id = ?",
                (json.dumps(generation_payload, ensure_ascii=False), exercise_id),
            )
        return self.get_exercise(exercise_id)

    def create_rubric_candidate(self, exercise_id, blocks, attempt):
        token = uuid4().hex
        expires_at = (datetime.now(timezone.utc) + timedelta(minutes=10)).isoformat()
        with self.connect() as conn:
            conn.execute("delete from rubric_candidates where expires_at <= ?", (utc_now(),))
            conn.execute(
                """
                insert into rubric_candidates (token, exercise_id, blocks_json, attempt, expires_at)
                values (?, ?, ?, ?, ?)
                """,
                (token, exercise_id, json.dumps(blocks, ensure_ascii=False), attempt, expires_at),
            )
        return {
            "token": token,
            "exerciseId": exercise_id,
            "blocks": blocks,
            "attempt": attempt,
        }

    def get_rubric_candidate(self, exercise_id, token):
        with self.connect() as conn:
            conn.execute("delete from rubric_candidates where expires_at <= ?", (utc_now(),))
            row = conn.execute(
                """
                select token, exercise_id, blocks_json, attempt
                  from rubric_candidates
                 where exercise_id = ? and token = ?
                """,
                (exercise_id, token),
            ).fetchone()
        return serialize_rubric_candidate(row) if row else None

    def consume_rubric_candidate(self, exercise_id, token):
        with self.connect() as conn:
            conn.execute("delete from rubric_candidates where expires_at <= ?", (utc_now(),))
            row = conn.execute(
                """
                select token, exercise_id, blocks_json, attempt
                  from rubric_candidates
                 where exercise_id = ? and token = ?
                """,
                (exercise_id, token),
            ).fetchone()
            if row:
                conn.execute("delete from rubric_candidates where token = ?", (token,))
        return serialize_rubric_candidate(row) if row else None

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
        self._replace_block_rows(conn, exercise_id, payload.get("blocks", []))
        conn.execute("delete from test_examples where exercise_id = ?", (exercise_id,))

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

    def _replace_block_rows(self, conn, exercise_id, blocks):
        conn.execute("delete from flow_blocks where exercise_id = ?", (exercise_id,))
        for index, block in enumerate(blocks):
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


def serialize_exercise(row, blocks, examples):
    serialized_blocks = [
        {
            "id": block["id"],
            "mermaidNodeId": block["mermaid_node_id"],
            "label": block["label"],
            "kind": block["kind"],
            "rubric": json.loads(block["rubric_json"]),
            "hint": block["hint"],
        }
        for block in blocks
    ]
    serialized_blocks = add_inferred_blocks(row["mermaid"], serialized_blocks)

    return {
        "id": row["id"],
        "status": row["status"],
        "title": row["title"],
        "prompt": row["prompt"],
        "referenceCode": row["reference_code"],
        "mermaid": normalize_mermaid_node_shapes(row["mermaid"], serialized_blocks),
        "generationPayload": json.loads(row["generation_payload_json"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "approved_at": row["approved_at"],
        "subject": {"id": row["subject_id_value"], "name": row["subject_name"]},
        "blocks": serialized_blocks,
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


def serialize_rubric_candidate(row):
    return {
        "token": row["token"],
        "exerciseId": row["exercise_id"],
        "blocks": json.loads(row["blocks_json"]),
        "attempt": row["attempt"],
    }


def add_inferred_blocks(mermaid, blocks):
    block_node_ids = {block["mermaidNodeId"] for block in blocks}
    next_index = len(blocks) + 1
    inferred_blocks = list(blocks)

    for node in extract_mermaid_nodes(mermaid):
        node_id = node["id"]
        label = node["label"]
        if node_id in block_node_ids or is_terminal_label(label):
            continue

        inferred = infer_block_from_label(node_id, label, next_index)
        if inferred is None:
            continue

        inferred_blocks.append(inferred)
        block_node_ids.add(node_id)
        next_index += 1

    return inferred_blocks


def is_terminal_label(label):
    return str(label or "").strip().lower() in {"início", "inicio", "fim"}


def infer_block_from_label(node_id, label, index):
    normalized = str(label or "").strip().lower()

    if "incrementar contador" in normalized or "contador" in normalized:
        return {
            "id": f"inferred_{node_id.lower()}",
            "mermaidNodeId": node_id,
            "label": label,
            "kind": "process",
            "rubric": {
                "acceptedEvidence": [
                    {"type": "ast_node", "node": "For"},
                    {"type": "ast_node", "node": "While"},
                    {"type": "operator", "name": "+="},
                ]
            },
            "hint": "Use uma repetição ou atualize o contador do laço.",
        }

    return None


def utc_now():
    return datetime.now(timezone.utc).isoformat()
