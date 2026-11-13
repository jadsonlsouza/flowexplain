import json
import sqlite3
from contextlib import nullcontext
from random import SystemRandom
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

from .validation import (
    extract_mermaid_nodes,
    is_mermaid_terminal_node,
    normalize_generated_explanations,
    normalize_mermaid_node_shapes,
)
from .authoring_flow import (
    authoring_graph_to_mermaid,
    compare_authoring_graph,
    normalize_authoring_graph,
)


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

create table if not exists evaluator_batches (
    id text primary key,
    name text not null,
    access_code text not null unique,
    status text not null check(status in ('open', 'closed')),
    created_at text not null
);

create table if not exists evaluator_batch_exercises (
    batch_id text not null references evaluator_batches(id) on delete cascade,
    exercise_id text not null,
    sort_order integer not null,
    snapshot_json text not null,
    primary key (batch_id, exercise_id),
    unique (batch_id, sort_order)
);

create table if not exists evaluator_sessions (
    id text primary key,
    batch_id text not null references evaluator_batches(id) on delete cascade,
    reviewer_name text not null,
    reviewer_name_key text not null,
    status text not null check(status in ('active', 'completed')),
    created_at text not null,
    updated_at text not null,
    unique (batch_id, reviewer_name_key)
);

create table if not exists evaluator_reviews (
    session_id text not null references evaluator_sessions(id) on delete cascade,
    exercise_id text not null,
    opinion text not null default '',
    completed_at text,
    created_at text not null,
    updated_at text not null,
    primary key (session_id, exercise_id)
);

create table if not exists evaluator_block_reviews (
    session_id text not null references evaluator_sessions(id) on delete cascade,
    exercise_id text not null,
    block_id text not null,
    is_correct integer not null check(is_correct in (0, 1)),
    decision text not null default 'correct' check(decision in ('correct', 'partial', 'incorrect')),
    observation text not null,
    created_at text not null,
    updated_at text not null,
    primary key (session_id, exercise_id, block_id)
);

create table if not exists authoring_studies (
    id text primary key,
    name text not null,
    created_at text not null
);

create table if not exists authoring_study_batches (
    id text primary key,
    study_id text not null references authoring_studies(id) on delete cascade,
    name text not null,
    access_code text not null unique,
    professor_ordinal integer not null,
    created_at text not null,
    unique (study_id, professor_ordinal)
);

create table if not exists authoring_study_exercises (
    id text primary key,
    batch_id text not null references authoring_study_batches(id) on delete cascade,
    exercise_id text not null,
    position integer not null,
    title text not null,
    prompt text not null,
    reference_code text not null,
    reference_mermaid text not null,
    unique (batch_id, exercise_id),
    unique (batch_id, position)
);

create table if not exists authoring_study_sessions (
    id text primary key,
    batch_id text not null references authoring_study_batches(id) on delete cascade,
    professor_name text not null,
    professor_name_normalized text not null,
    created_at text not null,
    updated_at text not null,
    unique (batch_id, professor_name_normalized)
);

create table if not exists authoring_study_submissions (
    id text primary key,
    session_id text not null references authoring_study_sessions(id) on delete cascade,
    study_exercise_id text not null references authoring_study_exercises(id) on delete cascade,
    graph_json text,
    mermaid text,
    status text not null check(status in ('draft', 'completed')),
    started_at text,
    completed_at text,
    duration_seconds integer,
    updated_at text not null,
    unique (session_id, study_exercise_id)
);

create table if not exists authoring_study_comparisons (
    id text primary key,
    submission_id text not null unique references authoring_study_submissions(id) on delete cascade,
    metrics_json text not null,
    created_at text not null
);

create table if not exists authoring_study_reviews (
    id text primary key,
    submission_id text not null unique references authoring_study_submissions(id) on delete cascade,
    decision text not null check(decision in ('correct', 'incorrect')),
    comment text not null,
    reviewed_at text not null
);

create index if not exists idx_exercises_catalog_updated
    on exercises (updated_at desc, lower(title), id);
create index if not exists idx_exercises_subject_updated
    on exercises (subject_id, updated_at desc, lower(title), id);
create index if not exists idx_authoring_batches_access_code
    on authoring_study_batches (access_code);
create index if not exists idx_authoring_sessions_batch_professor
    on authoring_study_sessions (batch_id, professor_name_normalized);
create unique index if not exists idx_authoring_sessions_one_professor
    on authoring_study_sessions (batch_id);
create index if not exists idx_authoring_submissions_session_exercise
    on authoring_study_submissions (session_id, study_exercise_id);
"""


REAPPROVAL_FIELDS = ("prompt", "referenceCode", "mermaid", "blocks", "examples")


def requires_reapproval(current_payload, updated_payload):
    """Content changes need a new approval; naming and subject changes do not."""
    return any(
        current_payload.get(field) != updated_payload.get(field)
        for field in REAPPROVAL_FIELDS
    )


class ExerciseStore:
    def __init__(self, database_path):
        self.database_path = Path(database_path)
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self.init_db()

    def connect(self):
        conn = sqlite3.connect(self.database_path)
        conn.row_factory = sqlite3.Row
        conn.execute("pragma foreign_keys = on")
        conn.execute("pragma journal_mode = wal")
        conn.execute("pragma busy_timeout = 5000")
        return conn

    def init_db(self):
        with self.connect() as conn:
            conn.executescript(SCHEMA)
            ensure_column(conn, "exercises", "terminal_explanation_json", "text")
            ensure_column(conn, "exercises", "language", "text not null default 'pt'")
            ensure_column(conn, "flow_blocks", "explanation_json", "text")
            ensure_column(conn, "evaluator_block_reviews", "decision", "text")
            conn.execute(
                """
                update evaluator_block_reviews
                   set decision = case is_correct when 1 then 'correct' else 'incorrect' end
                 where decision is null
                """
            )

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
            current = conn.execute(
                "select status, approved_at, generation_payload_json from exercises where id = ?",
                (exercise_id,),
            ).fetchone()
            if current is None:
                raise KeyError("Exercise not found.")
            reapprove = current["status"] == "approved" and requires_reapproval(
                decode_json(current["generation_payload_json"]), payload
            )
            subject_id = self._ensure_subject(conn, payload["subject"], now)
            conn.execute(
                """
                update exercises
                   set subject_id = ?, title = ?, prompt = ?, reference_code = ?,
                       mermaid = ?, generation_payload_json = ?, terminal_explanation_json = ?,
                       status = ?, approved_at = ?, updated_at = ?
                 where id = ?
                """,
                (
                    subject_id,
                    payload["title"],
                    payload["prompt"],
                    payload["referenceCode"],
                    payload["mermaid"],
                    json.dumps(payload, ensure_ascii=False),
                    json.dumps(payload["terminalExplanation"], ensure_ascii=False)
                    if "terminalExplanation" in payload
                    else None,
                    "draft" if reapprove else current["status"],
                    None if reapprove else current["approved_at"],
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

    def find_exercise_by_prompt_and_reference_code(self, prompt, reference_code):
        with self.connect() as conn:
            row = conn.execute(
                "select id from exercises where prompt = ? and reference_code = ? order by created_at limit 1",
                (prompt, reference_code),
            ).fetchone()
        return self.get_exercise(row["id"]) if row else None

    def replace_blocks(self, exercise_id, blocks):
        with self.connect() as conn:
            current = conn.execute(
                "select generation_payload_json from exercises where id = ?",
                (exercise_id,),
            ).fetchone()
            if current is None:
                raise KeyError("Exercise not found.")

            generation_payload = decode_json(current["generation_payload_json"])
            generation_payload["blocks"] = blocks
            self._replace_block_rows(conn, exercise_id, blocks)
            conn.execute(
                "update exercises set generation_payload_json = ? where id = ?",
                (json.dumps(generation_payload, ensure_ascii=False), exercise_id),
            )
        return self.get_exercise(exercise_id)

    def list_explanation_regeneration_exercise_ids(self):
        with self.connect() as conn:
            rows = conn.execute(
                """
                select e.id
                  from exercises e
                 where trim(e.reference_code) <> ''
                   and trim(e.mermaid) <> ''
                   and exists (select 1 from flow_blocks b where b.exercise_id = e.id)
                 order by e.created_at, e.id
                """
            ).fetchall()
        return [row["id"] for row in rows]

    def replace_explanations(self, exercise_id, explanations):
        exercise = self.get_exercise(exercise_id)
        if exercise is None:
            raise KeyError("Exercise not found.")

        normalized = normalize_generated_explanations(
            explanations,
            exercise["blocks"],
            exercise["referenceCode"],
        )
        explanations_by_id = {
            explanation["id"]: {field: value for field, value in explanation.items() if field != "id"}
            for explanation in normalized["explanations"]
        }
        updated_blocks = [
            {**block, "explanation": explanations_by_id[block["id"]]}
            for block in exercise["blocks"]
        ]
        generation_payload = {
            **exercise["generationPayload"],
            "blocks": updated_blocks,
            "terminalExplanation": normalized["terminalExplanation"],
        }

        with self.connect() as conn:
            current = conn.execute(
                "select id from exercises where id = ?", (exercise_id,)
            ).fetchone()
            if current is None:
                raise KeyError("Exercise not found.")
            self._replace_block_rows(conn, exercise_id, updated_blocks)
            conn.execute(
                """
                update exercises
                   set generation_payload_json = ?, terminal_explanation_json = ?, updated_at = ?
                 where id = ?
                """,
                (
                    json.dumps(generation_payload, ensure_ascii=False),
                    json.dumps(normalized["terminalExplanation"], ensure_ascii=False),
                    utc_now(),
                    exercise_id,
                ),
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
                  join exercises e on e.subject_id = s.id
                 group by s.id, s.name
                 order by lower(s.name)
                """
            ).fetchall()
        return [dict(row) for row in rows]

    def list_catalog_exercises(self, page, per_page, subject_id=None, language=None):
        conditions = []
        parameters = []
        if subject_id:
            conditions.append("e.subject_id = ?")
            parameters.append(subject_id)
        if language:
            conditions.append("e.language = ?")
            parameters.append(language)
        filters = "where " + " and ".join(conditions) if conditions else ""

        with self.connect() as conn:
            total = conn.execute(
                f"select count(*) as total from exercises e {filters}", parameters
            ).fetchone()["total"]
            rows = conn.execute(
                f"""
                select e.id, e.title, e.status, e.updated_at, s.name as subject_name
                  from exercises e
                  join subjects s on s.id = e.subject_id
                  {filters}
                 order by e.updated_at desc, lower(e.title), e.id
                 limit ? offset ?
                """,
                [*parameters, per_page, (page - 1) * per_page],
            ).fetchall()
            subject_rows = conn.execute(
                f"""
                select s.id, s.name, count(e.id) as exercise_count
                  from subjects s
                  join exercises e on e.subject_id = s.id
                 {"where e.language = ?" if language else ""}
                 group by s.id, s.name
                 order by lower(s.name)
                """, [language] if language else []
            ).fetchall()

        total_pages = max(1, (total + per_page - 1) // per_page)
        return {
            "exercises": [
                {
                    "id": row["id"],
                    "title": row["title"],
                    "status": row["status"],
                    "updatedAt": row["updated_at"],
                    "subjectName": row["subject_name"],
                }
                for row in rows
            ],
            "subjects": [dict(row) for row in subject_rows],
            "page": page,
            "perPage": per_page,
            "total": total,
            "totalPages": total_pages,
        }

    def delete_exercises(self, exercise_ids):
        validated_ids = validate_exercise_ids(exercise_ids)
        placeholders = ", ".join("?" for _ in validated_ids)

        with self.connect() as conn:
            existing_rows = conn.execute(
                f"select id from exercises where id in ({placeholders})", validated_ids
            ).fetchall()
            existing_ids = {row["id"] for row in existing_rows}
            deleted_exercise_ids = [
                exercise_id for exercise_id in validated_ids if exercise_id in existing_ids
            ]
            if not deleted_exercise_ids:
                return {
                    "deletedExerciseIds": [],
                    "deletedReviewCount": 0,
                    "deletedBatchIds": [],
                }

            selected_placeholders = ", ".join("?" for _ in deleted_exercise_ids)
            deleted_review_count = conn.execute(
                f"""
                select
                    (select count(*) from evaluator_reviews where exercise_id in ({selected_placeholders}))
                    +
                    (select count(*) from evaluator_block_reviews where exercise_id in ({selected_placeholders}))
                    as review_count
                """,
                [*deleted_exercise_ids, *deleted_exercise_ids],
            ).fetchone()["review_count"]
            affected_batch_rows = conn.execute(
                f"""
                select distinct batch_id
                  from evaluator_batch_exercises
                 where exercise_id in ({selected_placeholders})
                """,
                deleted_exercise_ids,
            ).fetchall()
            affected_batch_ids = [row["batch_id"] for row in affected_batch_rows]

            conn.execute(
                f"delete from evaluator_block_reviews where exercise_id in ({selected_placeholders})",
                deleted_exercise_ids,
            )
            conn.execute(
                f"delete from evaluator_reviews where exercise_id in ({selected_placeholders})",
                deleted_exercise_ids,
            )
            conn.execute(
                f"delete from evaluator_batch_exercises where exercise_id in ({selected_placeholders})",
                deleted_exercise_ids,
            )
            # Only campaigns touched by this operation may be removed.
            empty_batch_rows = []
            if affected_batch_ids:
                batch_placeholders = ", ".join("?" for _ in affected_batch_ids)
                empty_batch_rows = conn.execute(
                    f"""
                    select b.id
                      from evaluator_batches b
                     where b.id in ({batch_placeholders})
                       and not exists (
                            select 1
                              from evaluator_batch_exercises e
                             where e.batch_id = b.id
                       )
                    """,
                    affected_batch_ids,
                ).fetchall()
            deleted_batch_ids = [row["id"] for row in empty_batch_rows]
            if deleted_batch_ids:
                batch_placeholders = ", ".join("?" for _ in deleted_batch_ids)
                conn.execute(
                    f"delete from evaluator_batches where id in ({batch_placeholders})",
                    deleted_batch_ids,
                )
            conn.execute(
                f"delete from exercises where id in ({selected_placeholders})",
                deleted_exercise_ids,
            )

        return {
            "deletedExerciseIds": deleted_exercise_ids,
            "deletedReviewCount": deleted_review_count,
            "deletedBatchIds": deleted_batch_ids,
        }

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

    def _authoring_transaction(self, conn):
        return nullcontext()

    def _encode_authoring_json(self, value):
        return json.dumps(value, ensure_ascii=False)

    def list_authoring_study_exercises(self):
        with self.connect() as conn:
            rows = conn.execute(
                """
                select e.id, e.title, e.prompt, s.name as subject_name
                 from exercises e
                  join subjects s on s.id = e.subject_id
                 where e.status = 'approved'
                   and trim(e.reference_code) <> ''
                   and trim(e.mermaid) <> ''
                   and e.terminal_explanation_json is not null
                   and exists (select 1 from flow_blocks b where b.exercise_id = e.id)
                   and not exists (
                       select 1 from flow_blocks b
                        where b.exercise_id = e.id and b.explanation_json is null
                   )
                 order by lower(e.title), e.id
                """
            ).fetchall()
        return [
            {"id": row["id"], "title": row["title"], "prompt": row["prompt"], "subjectName": row["subject_name"]}
            for row in rows
        ]

    def create_authoring_study(self, name, exercise_ids):
        cleaned_name = clean_evaluator_name(name, "Study name")
        validated_ids = validate_exercise_ids(exercise_ids)
        now = utc_now()
        study_id = uuid4().hex
        batch_id = uuid4().hex
        with self.connect() as conn:
            with self._authoring_transaction(conn):
                snapshots = self._authoring_snapshots(conn, validated_ids)
                conn.execute(
                    "insert into authoring_studies (id, name, created_at) values (?, ?, ?)",
                    (study_id, cleaned_name, now),
                )
                batch = self._insert_authoring_study_batch(
                    conn, study_id, batch_id, cleaned_name, 1, snapshots, now
                )
        return {"study": {"id": study_id, "name": cleaned_name, "createdAt": now}, "batches": [batch]}

    def create_random_authoring_study(self, name, professor_count, questions_per_professor):
        cleaned_name, professor_count, questions_per_professor = validate_random_batch_request(
            name, professor_count, questions_per_professor
        )
        required_count = professor_count * questions_per_professor
        now = utc_now()
        study_id = uuid4().hex
        with self.connect() as conn:
            with self._authoring_transaction(conn):
                eligible_rows = conn.execute(
                    """
                    select id from exercises
                     where status = 'approved' and trim(reference_code) <> '' and trim(mermaid) <> ''
                       and terminal_explanation_json is not null
                       and exists (select 1 from flow_blocks b where b.exercise_id = exercises.id)
                       and not exists (
                           select 1 from flow_blocks b
                            where b.exercise_id = exercises.id and b.explanation_json is null
                       )
                     order by id
                    """
                ).fetchall()
                eligible_ids = [row["id"] for row in eligible_rows]
                if len(eligible_ids) < required_count:
                    raise ValueError(
                        f"São necessárias {required_count} questões elegíveis, mas existem apenas {len(eligible_ids)}."
                    )
                conn.execute(
                    "insert into authoring_studies (id, name, created_at) values (?, ?, ?)",
                    (study_id, cleaned_name, now),
                )
                assigned_ids = SystemRandom().sample(eligible_ids, required_count)
                batches = []
                for index in range(professor_count):
                    exercise_ids = assigned_ids[index * questions_per_professor:(index + 1) * questions_per_professor]
                    snapshots = self._authoring_snapshots(conn, exercise_ids)
                    batches.append(self._insert_authoring_study_batch(
                        conn, study_id, uuid4().hex, cleaned_name, index + 1, snapshots, now
                    ))
        return {"study": {"id": study_id, "name": cleaned_name, "createdAt": now}, "batches": batches}

    def list_authoring_studies(self):
        with self.connect() as conn:
            studies = conn.execute(
                "select id, name, created_at from authoring_studies order by created_at desc, id desc"
            ).fetchall()
            batches = conn.execute(
                """
                select b.id, b.study_id, b.name, b.access_code, b.professor_ordinal, b.created_at,
                       count(e.id) as exercise_count
                  from authoring_study_batches b
                  left join authoring_study_exercises e on e.batch_id = b.id
                 group by b.id, b.study_id, b.name, b.access_code, b.professor_ordinal, b.created_at
                 order by b.professor_ordinal
                """
            ).fetchall()
        batches_by_study = {}
        for batch in batches:
            batches_by_study.setdefault(batch["study_id"], []).append(serialize_authoring_batch(batch))
        return [
            {"id": study["id"], "name": study["name"], "createdAt": study["created_at"], "batches": batches_by_study.get(study["id"], [])}
            for study in studies
        ]

    def delete_authoring_study(self, study_id):
        with self.connect() as conn:
            study = conn.execute("select id, name, created_at from authoring_studies where id = ?", (study_id,)).fetchone()
            if study is None:
                raise KeyError("Authoring study not found.")
            conn.execute("delete from authoring_studies where id = ?", (study_id,))
        return {"id": study["id"], "name": study["name"], "createdAt": study["created_at"]}

    def open_authoring_study_session(self, access_code, professor_name):
        cleaned_code = str(access_code or "").strip().upper()
        cleaned_name = clean_evaluator_name(professor_name, "Professor name")
        normalized_name = cleaned_name.casefold()
        for attempt in range(2):
            try:
                with self.connect() as conn:
                    with self._authoring_transaction(conn):
                        batch = conn.execute(
                            "select id, study_id from authoring_study_batches where access_code = ?", (cleaned_code,)
                        ).fetchone()
                        if batch is None:
                            raise KeyError("Authoring study batch not found.")
                        session = conn.execute(
                            """select s.id, s.batch_id, b.study_id, s.professor_name, s.created_at, s.updated_at
                                 from authoring_study_sessions s
                                 join authoring_study_batches b on b.id = s.batch_id
                                where s.batch_id = ? and s.professor_name_normalized = ?""",
                            (batch["id"], normalized_name),
                        ).fetchone()
                        if session is None:
                            existing_session = conn.execute(
                                "select 1 from authoring_study_sessions where batch_id = ? limit 1",
                                (batch["id"],),
                            ).fetchone()
                            if existing_session is not None:
                                raise PermissionError("Authoring study batch is already associated with another professor.")
                            now = utc_now()
                            session_id = uuid4().hex
                            conn.execute(
                                """insert into authoring_study_sessions
                                   (id, batch_id, professor_name, professor_name_normalized, created_at, updated_at)
                                   values (?, ?, ?, ?, ?, ?)""",
                                (session_id, batch["id"], cleaned_name, normalized_name, now, now),
                            )
                            return {"id": session_id, "batchId": batch["id"], "studyId": batch["study_id"], "professorName": cleaned_name}
                        return serialize_authoring_session(session)
            except Exception as exc:
                if attempt == 0 and is_authoring_session_unique_constraint(exc):
                    continue
                raise

        raise RuntimeError("Authoring study session retry unexpectedly exhausted.")

    def verify_authoring_study_session_access(self, session_id, access_code):
        cleaned_code = str(access_code or "").strip().upper()
        with self.connect() as conn:
            session = conn.execute(
                """select s.id
                     from authoring_study_sessions s
                     join authoring_study_batches b on b.id = s.batch_id
                    where s.id = ? and b.access_code = ?""",
                (session_id, cleaned_code),
            ).fetchone()
            if session is not None:
                return True
            exists = conn.execute(
                "select 1 from authoring_study_sessions where id = ?", (session_id,)
            ).fetchone()
        if exists is None:
            raise KeyError("Authoring study session not found.")
        raise PermissionError("Authoring study session access denied.")

    def get_authoring_study_session_progress(self, session_id):
        with self.connect() as conn:
            session = get_authoring_session(conn, session_id)
            exercises = conn.execute(
                """select id, exercise_id, position, title, prompt, reference_code
                     from authoring_study_exercises where batch_id = ? order by position""",
                (session["batch_id"],),
            ).fetchall()
            submissions = conn.execute(
                """select id, study_exercise_id, graph_json, status, started_at, completed_at,
                           duration_seconds, updated_at
                     from authoring_study_submissions where session_id = ?""",
                (session_id,),
            ).fetchall()
        submission_by_exercise = {row["study_exercise_id"]: row for row in submissions}
        questions = []
        for exercise in exercises:
            submission = submission_by_exercise.get(exercise["id"])
            questions.append({
                "id": exercise["id"], "exerciseId": exercise["exercise_id"], "position": exercise["position"],
                "title": exercise["title"], "prompt": exercise["prompt"], "referenceCode": exercise["reference_code"],
                "submission": serialize_authoring_submission_public(submission) if submission else None,
            })
        return {"session": serialize_authoring_session(session), "questions": questions}

    def start_authoring_submission(self, session_id, study_exercise_id):
        with self.connect() as conn:
            with self._authoring_transaction(conn):
                ensure_authoring_study_exercise(conn, session_id, study_exercise_id)
                submission = conn.execute(
                    "select * from authoring_study_submissions where session_id = ? and study_exercise_id = ?",
                    (session_id, study_exercise_id),
                ).fetchone()
                if submission is None:
                    now = utc_now()
                    submission_id = uuid4().hex
                    conn.execute(
                        """insert into authoring_study_submissions
                           (id, session_id, study_exercise_id, graph_json, mermaid, status, started_at, completed_at, duration_seconds, updated_at)
                           values (?, ?, ?, ?, null, 'draft', null, null, null, ?)""",
                        (submission_id, session_id, study_exercise_id, self._encode_authoring_json({"nodes": [], "edges": []}), now),
                    )
                    conn.execute("update authoring_study_submissions set started_at = ? where id = ?", (now, submission_id))
                    conn.execute("update authoring_study_sessions set updated_at = ? where id = ?", (now, session_id))
                    submission = conn.execute("select * from authoring_study_submissions where id = ?", (submission_id,)).fetchone()
                return serialize_authoring_submission_public(submission)

    def save_authoring_submission_draft(self, session_id, study_exercise_id, graph):
        normalized = normalize_authoring_graph(graph)
        now = utc_now()
        with self.connect() as conn:
            with self._authoring_transaction(conn):
                submission = ensure_authoring_submission(conn, session_id, study_exercise_id)
                if submission["status"] == "completed":
                    raise ValueError("Authoring submission is already completed.")
                conn.execute(
                    "update authoring_study_submissions set graph_json = ?, updated_at = ? where id = ?",
                    (self._encode_authoring_json(normalized), now, submission["id"]),
                )
                conn.execute("update authoring_study_sessions set updated_at = ? where id = ?", (now, session_id))
                saved = conn.execute("select * from authoring_study_submissions where id = ?", (submission["id"],)).fetchone()
        return serialize_authoring_submission_public(saved)

    def complete_authoring_submission(self, session_id, study_exercise_id, graph):
        normalized = normalize_authoring_graph(graph)
        if not normalized["nodes"]:
            raise ValueError("Authoring submission must contain at least one node.")
        now = utc_now()
        with self.connect() as conn:
            with self._authoring_transaction(conn):
                submission = ensure_authoring_submission(conn, session_id, study_exercise_id)
                if submission["status"] == "completed":
                    raise ValueError("Authoring submission is already completed.")
                exercise = ensure_authoring_study_exercise(conn, session_id, study_exercise_id)
                mermaid = authoring_graph_to_mermaid(normalized)
                metrics = compare_authoring_graph(normalized, exercise["reference_mermaid"])
                duration = duration_between(submission["started_at"], now)
                conn.execute(
                    """update authoring_study_submissions set graph_json = ?, mermaid = ?, status = 'completed',
                         completed_at = ?, duration_seconds = ?, updated_at = ? where id = ?""",
                    (self._encode_authoring_json(normalized), mermaid, now, duration, now, submission["id"]),
                )
                conn.execute(
                    """insert into authoring_study_comparisons (id, submission_id, metrics_json, created_at)
                       values (?, ?, ?, ?)""",
                    (uuid4().hex, submission["id"], self._encode_authoring_json(metrics), now),
                )
                conn.execute("update authoring_study_sessions set updated_at = ? where id = ?", (now, session_id))
                saved = conn.execute("select * from authoring_study_submissions where id = ?", (submission["id"],)).fetchone()
        return {**serialize_authoring_submission_public(saved), "mermaid": mermaid}

    def list_authoring_study_results(self, study_id):
        with self.connect() as conn:
            study = conn.execute("select id, name, created_at from authoring_studies where id = ?", (study_id,)).fetchone()
            if study is None:
                raise KeyError("Authoring study not found.")
            rows = conn.execute(
                """select b.id as batch_id, b.name as batch_name, b.access_code, s.id as session_id,
                           s.professor_name, e.id as study_exercise_id, e.exercise_id, e.position, e.title,
                           sub.id as submission_id, sub.status, sub.started_at, sub.completed_at, sub.duration_seconds,
                           cmp.metrics_json, rev.decision, rev.comment, rev.reviewed_at
                     from authoring_study_batches b
                     left join authoring_study_sessions s on s.batch_id = b.id
                     left join authoring_study_exercises e on e.batch_id = b.id
                     left join authoring_study_submissions sub on sub.session_id = s.id and sub.study_exercise_id = e.id
                     left join authoring_study_comparisons cmp on cmp.submission_id = sub.id
                     left join authoring_study_reviews rev on rev.submission_id = sub.id
                    where b.study_id = ? order by b.professor_ordinal, s.professor_name, e.position""",
                (study_id,),
            ).fetchall()
        grouped = {}
        for row in rows:
            if row["session_id"] is None:
                continue
            session = grouped.setdefault(row["session_id"], {"id": row["session_id"], "batchId": row["batch_id"], "batchName": row["batch_name"], "accessCode": row["access_code"], "professorName": row["professor_name"], "submissions": []})
            session["submissions"].append({"id": row["submission_id"], "studyExerciseId": row["study_exercise_id"], "exerciseId": row["exercise_id"], "position": row["position"], "title": row["title"], "status": row["status"], "startedAt": row["started_at"], "completedAt": row["completed_at"], "durationSeconds": row["duration_seconds"], "metrics": decode_json(row["metrics_json"]) if row["metrics_json"] else None, "review": {"decision": row["decision"], "comment": row["comment"], "reviewedAt": row["reviewed_at"]} if row["decision"] else None})
        return [{"id": study["id"], "name": study["name"], "createdAt": study["created_at"], "sessions": list(grouped.values())}]

    def get_authoring_submission_for_review(self, submission_id):
        with self.connect() as conn:
            row = conn.execute(
                """select sub.*, e.exercise_id, e.title, e.prompt, e.reference_code, e.reference_mermaid,
                           cmp.metrics_json, rev.decision, rev.comment, rev.reviewed_at
                     from authoring_study_submissions sub
                     join authoring_study_exercises e on e.id = sub.study_exercise_id
                     left join authoring_study_comparisons cmp on cmp.submission_id = sub.id
                     left join authoring_study_reviews rev on rev.submission_id = sub.id
                    where sub.id = ?""", (submission_id,)
            ).fetchone()
        if row is None:
            raise KeyError("Authoring submission not found.")
        return serialize_authoring_submission_review(row)

    def save_authoring_submission_review(self, submission_id, decision, comment):
        if decision not in {"correct", "incorrect"}:
            raise ValueError("Decision must be correct or incorrect.")
        if not isinstance(comment, str):
            raise ValueError("Comment must be a string.")
        now = utc_now()
        with self.connect() as conn:
            with self._authoring_transaction(conn):
                exists = conn.execute(
                    "select status from authoring_study_submissions where id = ?", (submission_id,)
                ).fetchone()
                if exists is None:
                    raise KeyError("Authoring submission not found.")
                if exists["status"] != "completed":
                    raise ValueError("Authoring submission must be completed before review.")
                conn.execute(
                    """insert into authoring_study_reviews (id, submission_id, decision, comment, reviewed_at)
                       values (?, ?, ?, ?, ?)
                       on conflict(submission_id) do update set decision = excluded.decision,
                           comment = excluded.comment, reviewed_at = excluded.reviewed_at""",
                    (uuid4().hex, submission_id, decision, comment, now),
                )
        return {"submissionId": submission_id, "decision": decision, "comment": comment, "reviewedAt": now}

    def export_authoring_study(self, study_id=None):
        where_clause = ""
        params = ()
        if study_id is not None:
            where_clause = "where st.id = ?"
            params = (study_id,)
        with self.connect() as conn:
            rows = conn.execute(
                f"""select st.id as study_id, st.name as study_name, b.id as batch_id, b.name as batch_name,
                           b.access_code, s.id as session_id, s.professor_name, e.exercise_id, e.title,
                           sub.id as submission_id, sub.status, sub.started_at, sub.completed_at, sub.duration_seconds,
                           sub.graph_json, sub.mermaid, cmp.metrics_json, rev.decision, rev.comment, rev.reviewed_at
                     from authoring_studies st
                     join authoring_study_batches b on b.study_id = st.id
                     left join authoring_study_sessions s on s.batch_id = b.id
                     left join authoring_study_exercises e on e.batch_id = b.id
                     left join authoring_study_submissions sub on sub.session_id = s.id and sub.study_exercise_id = e.id
                     left join authoring_study_comparisons cmp on cmp.submission_id = sub.id
                     left join authoring_study_reviews rev on rev.submission_id = sub.id
                    {where_clause}
                    order by st.created_at, b.professor_ordinal, s.professor_name, e.position""",
                params,
            ).fetchall()
        return [{"studyId": row["study_id"], "studyName": row["study_name"], "batchId": row["batch_id"], "batchName": row["batch_name"], "accessCode": row["access_code"], "sessionId": row["session_id"], "professorName": row["professor_name"], "exerciseId": row["exercise_id"], "title": row["title"], "submissionId": row["submission_id"], "status": row["status"], "startedAt": row["started_at"], "completedAt": row["completed_at"], "durationSeconds": row["duration_seconds"], "graphJson": row["graph_json"], "mermaid": row["mermaid"], "metricsJson": row["metrics_json"], "decision": row["decision"], "comment": row["comment"], "reviewedAt": row["reviewed_at"]} for row in rows]

    def _authoring_snapshots(self, conn, exercise_ids):
        snapshots = []
        for exercise_id in exercise_ids:
            row = conn.execute(
                """select id, title, prompt, reference_code, mermaid from exercises
                     where id = ? and status = 'approved' and trim(reference_code) <> '' and trim(mermaid) <> ''
                       and terminal_explanation_json is not null
                       and exists (select 1 from flow_blocks b where b.exercise_id = exercises.id)
                       and not exists (
                           select 1 from flow_blocks b
                            where b.exercise_id = exercises.id and b.explanation_json is null
                       )""",
                (exercise_id,),
            ).fetchone()
            if row is None:
                raise KeyError("Eligible approved exercise not found.")
            snapshots.append(row)
        return snapshots

    def _insert_authoring_study_batch(self, conn, study_id, batch_id, study_name, ordinal, snapshots, now):
        access_code = create_authoring_access_code(conn)
        batch_name = f"{study_name} - Professor {ordinal}"
        conn.execute(
            """insert into authoring_study_batches (id, study_id, name, access_code, professor_ordinal, created_at)
               values (?, ?, ?, ?, ?, ?)""", (batch_id, study_id, batch_name, access_code, ordinal, now)
        )
        for position, snapshot in enumerate(snapshots):
            conn.execute(
                """insert into authoring_study_exercises
                   (id, batch_id, exercise_id, position, title, prompt, reference_code, reference_mermaid)
                   values (?, ?, ?, ?, ?, ?, ?, ?)""",
                (uuid4().hex, batch_id, snapshot["id"], position, snapshot["title"], snapshot["prompt"], snapshot["reference_code"], snapshot["mermaid"]),
            )
        return {"id": batch_id, "name": batch_name, "accessCode": access_code, "professorOrdinal": ordinal, "exerciseCount": len(snapshots), "createdAt": now}

    def list_evaluator_exercises(self):
        with self.connect() as conn:
            rows = conn.execute(
                """
                select e.id, e.title, e.prompt, e.status, s.name as subject_name,
                       e.terminal_explanation_json is not null
                       and exists (select 1 from flow_blocks b where b.exercise_id = e.id)
                       and not exists (
                           select 1 from flow_blocks b
                            where b.exercise_id = e.id and b.explanation_json is null
                       ) as canonical_explanation_available
                  from exercises e
                  join subjects s on s.id = e.subject_id
                 where e.status = 'approved'
                 order by lower(e.title), e.id
                """
            ).fetchall()
        return [
            {
                "id": row["id"],
                "title": row["title"],
                "prompt": row["prompt"],
                "status": row["status"],
                "subjectName": row["subject_name"],
                "canonicalExplanationAvailable": bool(row["canonical_explanation_available"]),
            }
            for row in rows
        ]

    def create_evaluator_batch(self, name, exercise_ids):
        cleaned_name = clean_evaluator_name(name, "Batch name")
        validated_ids = validate_exercise_ids(exercise_ids)
        now = utc_now()
        batch_id = uuid4().hex

        with self.connect() as conn:
            snapshots = []
            for exercise_id in validated_ids:
                exercise = get_exercise_from_connection(conn, exercise_id)
                if exercise is None:
                    raise KeyError("Exercise not found.")
                snapshots.append(serialize_exercise_snapshot(exercise))

            access_code = create_access_code(conn)
            conn.execute(
                """
                insert into evaluator_batches (id, name, access_code, status, created_at)
                values (?, ?, ?, 'open', ?)
                """,
                (batch_id, cleaned_name, access_code, now),
            )
            for sort_order, snapshot in enumerate(snapshots):
                conn.execute(
                    """
                    insert into evaluator_batch_exercises (batch_id, exercise_id, sort_order, snapshot_json)
                    values (?, ?, ?, ?)
                    """,
                    (batch_id, snapshot["id"], sort_order, json.dumps(snapshot, ensure_ascii=False)),
                )

        return {
            "id": batch_id,
            "name": cleaned_name,
            "accessCode": access_code,
            "status": "open",
            "exerciseCount": len(snapshots),
            "createdAt": now,
        }

    def create_random_evaluator_batches(self, name, reviewer_count, questions_per_reviewer):
        cleaned_name, reviewer_count, questions_per_reviewer = validate_random_batch_request(
            name, reviewer_count, questions_per_reviewer
        )
        required_count = reviewer_count * questions_per_reviewer
        now = utc_now()

        with self.connect() as conn:
            eligible_rows = conn.execute(
                """
                select e.id
                  from exercises e
                 where e.status = 'approved'
                   and not exists (
                       select 1
                         from flow_blocks b
                        where b.exercise_id = e.id and b.explanation_json is null
                   )
                 order by e.id
                """
            ).fetchall()
            eligible_ids = [row["id"] for row in eligible_rows]
            if len(eligible_ids) < required_count:
                raise ValueError(
                    f"São necessárias {required_count} questões elegíveis, mas existem apenas {len(eligible_ids)}."
                )

            assigned_ids = SystemRandom().sample(eligible_ids, required_count)
            batches = []
            for reviewer_index in range(reviewer_count):
                exercise_ids = assigned_ids[
                    reviewer_index * questions_per_reviewer:(reviewer_index + 1) * questions_per_reviewer
                ]
                batch_id = uuid4().hex
                access_code = create_access_code(conn)
                batch_name = f"{cleaned_name} - Avaliador {reviewer_index + 1}"
                conn.execute(
                    """
                    insert into evaluator_batches (id, name, access_code, status, created_at)
                    values (?, ?, ?, 'open', ?)
                    """,
                    (batch_id, batch_name, access_code, now),
                )
                for sort_order, exercise_id in enumerate(exercise_ids):
                    exercise = get_exercise_from_connection(conn, exercise_id)
                    snapshot = serialize_exercise_snapshot(exercise)
                    conn.execute(
                        """
                        insert into evaluator_batch_exercises (batch_id, exercise_id, sort_order, snapshot_json)
                        values (?, ?, ?, ?)
                        """,
                        (batch_id, exercise_id, sort_order, json.dumps(snapshot, ensure_ascii=False)),
                    )
                batches.append({
                    "id": batch_id,
                    "name": batch_name,
                    "accessCode": access_code,
                    "status": "open",
                    "exerciseCount": questions_per_reviewer,
                    "createdAt": now,
                })

        return batches

    def list_evaluator_batches(self):
        with self.connect() as conn:
            rows = conn.execute(
                """
                select b.id, b.name, b.access_code, b.status, b.created_at,
                       count(e.exercise_id) as exercise_count
                  from evaluator_batches b
                  left join evaluator_batch_exercises e on e.batch_id = b.id
                 group by b.id, b.name, b.access_code, b.status, b.created_at
                 order by b.created_at desc, b.id desc
                """
            ).fetchall()
            progress_rows = conn.execute(
                """
                select s.batch_id, s.reviewer_name,
                       count(e.exercise_id) as total_count,
                       count(r.exercise_id) as completed_count
                  from evaluator_sessions s
                  left join evaluator_batch_exercises e on e.batch_id = s.batch_id
                  left join evaluator_reviews r
                    on r.session_id = s.id
                   and r.exercise_id = e.exercise_id
                   and r.completed_at is not null
                 group by s.id, s.batch_id, s.reviewer_name, s.created_at
                 order by s.created_at, s.id
                """
            ).fetchall()

        progress_by_batch = {}
        for row in progress_rows:
            total = row["total_count"]
            completed = row["completed_count"]
            progress_by_batch.setdefault(row["batch_id"], []).append({
                "reviewerName": row["reviewer_name"],
                "completedCount": completed,
                "totalCount": total,
                "percent": round(100 * completed / total, 1) if total else 0.0,
            })

        return [
            {**serialize_evaluator_batch(row), "reviewerProgress": progress_by_batch.get(row["id"], [])}
            for row in rows
        ]

    def delete_evaluator_batch(self, batch_id):
        with self.connect() as conn:
            batch = conn.execute(
                """
                select b.id, b.name, b.access_code, b.status, b.created_at,
                       count(e.exercise_id) as exercise_count
                  from evaluator_batches b
                  left join evaluator_batch_exercises e on e.batch_id = b.id
                 where b.id = ?
                 group by b.id, b.name, b.access_code, b.status, b.created_at
                """,
                (batch_id,),
            ).fetchone()
            if batch is None:
                raise KeyError("Evaluator batch not found.")
            conn.execute("delete from evaluator_batches where id = ?", (batch_id,))
        return serialize_evaluator_batch(batch)

    def open_evaluator_session(self, access_code, reviewer_name):
        cleaned_code = str(access_code or "").strip().upper()
        cleaned_name = clean_evaluator_name(reviewer_name, "Reviewer name")
        reviewer_name_key = cleaned_name.casefold()
        now = utc_now()

        with self.connect() as conn:
            batch = conn.execute(
                "select id from evaluator_batches where access_code = ?", (cleaned_code,)
            ).fetchone()
            if batch is None:
                raise KeyError("Evaluator batch not found.")
            session = conn.execute(
                """
                select id, batch_id, reviewer_name, status
                  from evaluator_sessions
                 where batch_id = ? and reviewer_name_key = ?
                """,
                (batch["id"], reviewer_name_key),
            ).fetchone()
            if session is None:
                session_id = uuid4().hex
                conn.execute(
                    """
                    insert into evaluator_sessions (
                        id, batch_id, reviewer_name, reviewer_name_key, status, created_at, updated_at
                    ) values (?, ?, ?, ?, 'active', ?, ?)
                    """,
                    (session_id, batch["id"], cleaned_name, reviewer_name_key, now, now),
                )
                return {
                    "id": session_id,
                    "batchId": batch["id"],
                    "reviewerName": cleaned_name,
                    "status": "active",
                }
        return serialize_evaluator_session(session)

    def get_evaluator_session_progress(self, session_id):
        with self.connect() as conn:
            session = get_evaluator_session(conn, session_id)
            snapshot_rows = conn.execute(
                """
                select exercise_id, snapshot_json
                  from evaluator_batch_exercises
                 where batch_id = ?
                 order by sort_order
                """,
                (session["batch_id"],),
            ).fetchall()
            review_rows = conn.execute(
                """
                select exercise_id, opinion, completed_at, updated_at
                  from evaluator_reviews
                 where session_id = ?
                """,
                (session_id,),
            ).fetchall()
            block_review_rows = conn.execute(
                """
                select exercise_id, block_id, is_correct, decision, observation, updated_at
                  from evaluator_block_reviews
                 where session_id = ?
                """,
                (session_id,),
            ).fetchall()

        reviews = {row["exercise_id"]: row for row in review_rows}
        block_reviews = {}
        for row in block_review_rows:
            block_reviews.setdefault(row["exercise_id"], {})[row["block_id"]] = row

        questions = []
        for row in snapshot_rows:
            snapshot = decode_json(row["snapshot_json"])
            review = reviews.get(row["exercise_id"])
            question = dict(snapshot)
            question["generalReview"] = (
                {
                    "opinion": review["opinion"],
                    "updatedAt": review["updated_at"],
                }
                if review is not None
                else None
            )
            question["completedAt"] = review["completed_at"] if review is not None else None
            saved_block_reviews = block_reviews.get(row["exercise_id"], {})
            review_blocks = evaluator_review_blocks(snapshot)
            question["reviewBlocks"] = review_blocks
            question["blockReviews"] = [
                {
                    "blockId": block["id"],
                    "decision": evaluator_decision(saved_block_reviews[block["id"]]),
                    "isCorrect": evaluator_decision(saved_block_reviews[block["id"]]) == "correct",
                    "observation": saved_block_reviews[block["id"]]["observation"],
                    "updatedAt": saved_block_reviews[block["id"]]["updated_at"],
                }
                for block in review_blocks
                if block["id"] in saved_block_reviews
            ]
            questions.append(question)

        first_uncompleted_question_id = next(
            (question["id"] for question in questions if question["completedAt"] is None), None
        )
        return {
            "session": serialize_evaluator_session(session),
            "questions": questions,
            "firstUncompletedQuestionId": first_uncompleted_question_id,
        }

    def save_evaluator_general_review(self, session_id, exercise_id, opinion):
        if not isinstance(opinion, str):
            raise ValueError("Opinion must be a string.")
        now = utc_now()
        with self.connect() as conn:
            ensure_snapshot_exercise(conn, session_id, exercise_id)
            conn.execute(
                """
                insert into evaluator_reviews (
                    session_id, exercise_id, opinion, completed_at, created_at, updated_at
                ) values (?, ?, ?, null, ?, ?)
                on conflict(session_id, exercise_id) do update set
                    opinion = excluded.opinion,
                    updated_at = excluded.updated_at
                """,
                (session_id, exercise_id, opinion, now, now),
            )
        return {"exerciseId": exercise_id, "opinion": opinion, "updatedAt": now}

    def save_evaluator_block_review(self, session_id, exercise_id, block_id, decision, observation):
        if isinstance(decision, bool):
            decision = "correct" if decision else "incorrect"
        if decision not in {"correct", "incorrect"}:
            raise ValueError("Decision must be correct or incorrect.")
        if not isinstance(observation, str):
            raise ValueError("Observation must be a string.")
        now = utc_now()
        with self.connect() as conn:
            snapshot = ensure_snapshot_exercise(conn, session_id, exercise_id)
            if block_id not in {block["id"] for block in evaluator_review_blocks(snapshot)}:
                raise KeyError("Block not found in evaluator snapshot.")
            conn.execute(
                """
                insert into evaluator_block_reviews (
                    session_id, exercise_id, block_id, is_correct, decision, observation, created_at, updated_at
                ) values (?, ?, ?, ?, ?, ?, ?, ?)
                on conflict(session_id, exercise_id, block_id) do update set
                    is_correct = excluded.is_correct,
                    decision = excluded.decision,
                    observation = excluded.observation,
                    updated_at = excluded.updated_at
                """,
                (session_id, exercise_id, block_id, int(decision == "correct"), decision, observation, now, now),
            )
        return {
            "exerciseId": exercise_id,
            "blockId": block_id,
            "decision": decision,
            "isCorrect": decision == "correct",
            "observation": observation,
            "updatedAt": now,
        }

    def complete_evaluator_question(self, session_id, exercise_id):
        now = utc_now()
        with self.connect() as conn:
            snapshot = ensure_snapshot_exercise(conn, session_id, exercise_id)
            saved_block_ids = {
                row["block_id"]
                for row in conn.execute(
                    """
                    select block_id from evaluator_block_reviews
                     where session_id = ? and exercise_id = ?
                    """,
                    (session_id, exercise_id),
                ).fetchall()
            }
            required_block_ids = {block["id"] for block in evaluator_review_blocks(snapshot)}
            if not required_block_ids.issubset(saved_block_ids):
                raise ValueError("Cannot complete question until every snapshot block has a saved block decision.")
            general_review = conn.execute(
                """
                select opinion from evaluator_reviews
                 where session_id = ? and exercise_id = ?
                """,
                (session_id, exercise_id),
            ).fetchone()
            if general_review is None or not general_review["opinion"].strip():
                raise ValueError("A general opinion is required before completing the question.")
            conn.execute(
                """
                update evaluator_reviews
                   set completed_at = ?, updated_at = ?
                 where session_id = ? and exercise_id = ?
                """,
                (now, now, session_id, exercise_id),
            )
            next_question = conn.execute(
                """
                select entry.exercise_id
                  from evaluator_batch_exercises entry
                  join evaluator_sessions session on session.batch_id = entry.batch_id
                  left join evaluator_reviews review
                    on review.session_id = session.id
                   and review.exercise_id = entry.exercise_id
                 where session.id = ? and review.completed_at is null
                 order by entry.sort_order
                 limit 1
                """,
                (session_id,),
            ).fetchone()
            next_question_id = next_question["exercise_id"] if next_question else None
            session_status = "active"
            if next_question_id is None:
                session_status = "completed"
                conn.execute(
                    "update evaluator_sessions set status = 'completed', updated_at = ? where id = ?",
                    (now, session_id),
                )

        return {
            "exerciseId": exercise_id,
            "completedAt": now,
            "nextQuestionId": next_question_id,
            "sessionStatus": session_status,
        }

    def export_evaluator_batch(self, batch_id):
        with self.connect() as conn:
            batch = conn.execute(
                "select * from evaluator_batches where id = ?", (batch_id,)
            ).fetchone()
            if batch is None:
                raise KeyError("Evaluator batch not found.")
            sessions = conn.execute(
                """
                select * from evaluator_sessions
                 where batch_id = ?
                 order by lower(reviewer_name), id
                """,
                (batch_id,),
            ).fetchall()
            snapshots = conn.execute(
                """
                select entry.exercise_id, entry.snapshot_json,
                       subject.name as catalog_subject_name
                  from evaluator_batch_exercises entry
                  left join exercises exercise on exercise.id = entry.exercise_id
                  left join subjects subject on subject.id = exercise.subject_id
                 where entry.batch_id = ?
                 order by entry.sort_order
                """,
                (batch_id,),
            ).fetchall()
            reviews = conn.execute(
                """
                select session_id, exercise_id, opinion, completed_at, updated_at
                  from evaluator_reviews
                 where session_id in (select id from evaluator_sessions where batch_id = ?)
                """,
                (batch_id,),
            ).fetchall()
            block_reviews = conn.execute(
                """
                select session_id, exercise_id, block_id, is_correct, decision, observation, updated_at
                  from evaluator_block_reviews
                 where session_id in (select id from evaluator_sessions where batch_id = ?)
                """,
                (batch_id,),
            ).fetchall()

        reviews_by_key = {(row["session_id"], row["exercise_id"]): row for row in reviews}
        block_reviews_by_key = {
            (row["session_id"], row["exercise_id"], row["block_id"]): row for row in block_reviews
        }
        rows = []
        for session in sessions:
            for snapshot_row in snapshots:
                snapshot = decode_json(snapshot_row["snapshot_json"])
                snapshot_subject = snapshot.get("subject")
                question_subject = (
                    snapshot_subject.get("name") if isinstance(snapshot_subject, dict)
                    else snapshot_subject
                ) or snapshot_row["catalog_subject_name"] or ""
                general_review = reviews_by_key.get((session["id"], snapshot["id"]))
                terminal_explanation = snapshot.get("terminalExplanation") or {}
                for block in evaluator_review_blocks(snapshot):
                    explanation = block.get("explanation") or {}
                    block_review = block_reviews_by_key.get((session["id"], snapshot["id"], block["id"]))
                    rows.append(
                        {
                            "batchId": batch["id"],
                            "batchName": batch["name"],
                            "batchAccessCode": batch["access_code"],
                            "batchStatus": batch["status"],
                            "batchCreatedAt": batch["created_at"],
                            "reviewerName": session["reviewer_name"],
                            "questionId": snapshot["id"],
                            "questionTitle": snapshot["title"],
                            "questionSubject": question_subject,
                            "blockId": block["id"],
                            "blockLabel": block["label"],
                            "blockKind": block["kind"],
                            "explanationSummary": explanation.get("summary"),
                            "explanationPythonSnippet": explanation.get("pythonSnippet"),
                            "explanationSourceLines": serialize_json_field(explanation.get("sourceLines")),
                            "explanationSteps": serialize_json_field(explanation.get("steps")),
                            "terminalExplanationSummary": terminal_explanation.get("summary"),
                            "terminalExplanationFinalAnswer": terminal_explanation.get("finalAnswer"),
                            "terminalExplanationSourceLines": serialize_json_field(
                                terminal_explanation.get("sourceLines")
                            ),
                            "terminalExplanationSteps": serialize_json_field(terminal_explanation.get("steps")),
                            "decision": evaluator_decision(block_review) if block_review else None,
                            "observation": block_review["observation"] if block_review else None,
                            "generalOpinion": general_review["opinion"] if general_review else None,
                            "generalReviewUpdatedAt": general_review["updated_at"] if general_review else None,
                            "blockReviewUpdatedAt": block_review["updated_at"] if block_review else None,
                            "questionCompletedAt": general_review["completed_at"] if general_review else None,
                        }
                    )
        return rows

    def export_all_evaluator_batches(self):
        with self.connect() as conn:
            batch_ids = [
                row["id"]
                for row in conn.execute(
                    "select id from evaluator_batches order by created_at, id"
                ).fetchall()
            ]

        rows = []
        for batch_id in batch_ids:
            rows.extend(self.export_evaluator_batch(batch_id))
        return rows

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
                generation_payload_json, terminal_explanation_json, created_at, updated_at, approved_at, language
            )
            values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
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
                json.dumps(payload["terminalExplanation"], ensure_ascii=False)
                if "terminalExplanation" in payload
                else None,
                now,
                now,
                approved_at,
                payload.get("language", "pt"),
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
                    id, exercise_id, mermaid_node_id, label, kind, sort_order, rubric_json, hint, explanation_json
                )
                values (?, ?, ?, ?, ?, ?, ?, ?, ?)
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
                    json.dumps(block["explanation"], ensure_ascii=False)
                    if "explanation" in block
                    else None,
                ),
            )


def serialize_exercise(row, blocks, examples):
    serialized_blocks = []
    for block in blocks:
        serialized_block = {
            "id": block["id"],
            "mermaidNodeId": block["mermaid_node_id"],
            "label": block["label"],
            "kind": block["kind"],
            "rubric": decode_json(block["rubric_json"]),
            "hint": block["hint"],
        }
        if block["explanation_json"] is not None:
            serialized_block["explanation"] = decode_json(block["explanation_json"])
        serialized_blocks.append(serialized_block)
    serialized_blocks = add_inferred_blocks(row["mermaid"], serialized_blocks)

    exercise = {
        "id": row["id"],
        "status": row["status"],
        "language": row["language"],
        "title": row["title"],
        "prompt": row["prompt"],
        "referenceCode": row["reference_code"],
        "mermaid": normalize_mermaid_node_shapes(row["mermaid"], serialized_blocks),
        "generationPayload": decode_json(row["generation_payload_json"]),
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
    if row["terminal_explanation_json"] is not None:
        exercise["terminalExplanation"] = decode_json(row["terminal_explanation_json"])
    return exercise


def get_exercise_from_connection(conn, exercise_id):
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
        "select * from flow_blocks where exercise_id = ? order by sort_order", (exercise_id,)
    ).fetchall()
    examples = conn.execute(
        "select * from test_examples where exercise_id = ? order by sort_order", (exercise_id,)
    ).fetchall()
    return serialize_exercise(row, blocks, examples)


def serialize_exercise_snapshot(exercise):
    return {
        **{key: value for key, value in exercise.items() if key not in {"created_at", "updated_at", "approved_at"}},
        "createdAt": exercise["created_at"],
        "updatedAt": exercise["updated_at"],
        "approvedAt": exercise["approved_at"],
    }


def ensure_column(conn, table_name, column_name, column_definition):
    columns = {row["name"] for row in conn.execute(f"pragma table_info({table_name})")}
    if column_name not in columns:
        conn.execute(f"alter table {table_name} add column {column_name} {column_definition}")


def evaluator_review_blocks(snapshot):
    blocks = list(snapshot.get("blocks") or [])
    terminal = snapshot.get("terminalExplanation")
    if not isinstance(terminal, dict):
        return blocks
    terminal_node_ids = [
        node["id"]
        for node in extract_mermaid_nodes(snapshot.get("mermaid", ""))
        if is_mermaid_terminal_node(node)
    ]
    return [
        *blocks,
        {
            "id": "__terminal__",
            "mermaidNodeId": terminal_node_ids[-1] if terminal_node_ids else "",
            "label": "Fim",
            "kind": "terminal",
            "explanation": {
                "summary": terminal.get("summary", ""),
                "pythonSnippet": terminal.get("finalAnswer", ""),
                "sourceLines": terminal.get("sourceLines", []),
                "steps": terminal.get("steps", []),
            },
        },
    ]


def evaluator_decision(row):
    decision = row["decision"] if "decision" in row.keys() else None
    if decision in {"correct", "incorrect"}:
        return decision
    if decision == "partial":
        return "incorrect"
    return "correct" if row["is_correct"] else "incorrect"


def clean_evaluator_name(value, label):
    cleaned = " ".join(str(value or "").split())
    if not cleaned:
        raise ValueError(f"{label} is required.")
    return cleaned


def validate_exercise_ids(exercise_ids):
    if not isinstance(exercise_ids, list) or not exercise_ids:
        raise ValueError("exercise_ids must be a non-empty list.")
    if any(not isinstance(exercise_id, str) or not exercise_id.strip() for exercise_id in exercise_ids):
        raise ValueError("exercise_ids must contain non-empty strings.")
    if len(set(exercise_ids)) != len(exercise_ids):
        raise ValueError("exercise_ids must be distinct.")
    return exercise_ids


def validate_random_batch_request(name, reviewer_count, questions_per_reviewer):
    cleaned_name = clean_evaluator_name(name, "Batch name")
    values = (reviewer_count, questions_per_reviewer)
    if any(isinstance(value, bool) or not isinstance(value, int) or value < 1 for value in values):
        raise ValueError("Reviewer count and questions per reviewer must be positive integers.")
    return cleaned_name, reviewer_count, questions_per_reviewer


def create_access_code(conn):
    while True:
        access_code = uuid4().hex[:8].upper()
        existing = conn.execute(
            "select 1 from evaluator_batches where access_code = ?", (access_code,)
        ).fetchone()
        if existing is None:
            return access_code


def create_authoring_access_code(conn):
    while True:
        access_code = uuid4().hex[:8].upper()
        existing = conn.execute(
            "select 1 from authoring_study_batches where access_code = ?", (access_code,)
        ).fetchone()
        if existing is None:
            return access_code


def serialize_authoring_batch(row):
    return {
        "id": row["id"],
        "studyId": row["study_id"],
        "name": row["name"],
        "accessCode": row["access_code"],
        "professorOrdinal": row["professor_ordinal"],
        "exerciseCount": row["exercise_count"],
        "createdAt": row["created_at"],
    }


def serialize_authoring_session(row):
    return {
        "id": row["id"],
        "batchId": row["batch_id"],
        "studyId": row["study_id"],
        "professorName": row["professor_name"],
    }


def serialize_authoring_submission_public(row):
    return {
        "id": row["id"],
        "status": row["status"],
        "graph": decode_json(row["graph_json"]) if row["graph_json"] else {"nodes": [], "edges": []},
        "startedAt": row["started_at"],
        "completedAt": row["completed_at"],
        "durationSeconds": row["duration_seconds"],
        "updatedAt": row["updated_at"],
    }


def serialize_authoring_submission_review(row):
    return {
        "id": row["id"],
        "status": row["status"],
        "graph": decode_json(row["graph_json"]) if row["graph_json"] else {"nodes": [], "edges": []},
        "mermaid": row["mermaid"],
        "startedAt": row["started_at"],
        "completedAt": row["completed_at"],
        "durationSeconds": row["duration_seconds"],
        "exercise": {
            "id": row["exercise_id"], "title": row["title"], "prompt": row["prompt"],
            "referenceCode": row["reference_code"], "referenceMermaid": row["reference_mermaid"],
        },
        "metrics": decode_json(row["metrics_json"]) if row["metrics_json"] else None,
        "review": {"decision": row["decision"], "comment": row["comment"], "reviewedAt": row["reviewed_at"]} if row["decision"] else None,
    }


def get_authoring_session(conn, session_id):
    session = conn.execute(
        """select s.id, s.batch_id, b.study_id, s.professor_name, s.created_at, s.updated_at
             from authoring_study_sessions s
             join authoring_study_batches b on b.id = s.batch_id
            where s.id = ?""",
        (session_id,),
    ).fetchone()
    if session is None:
        raise KeyError("Authoring study session not found.")
    return session


def ensure_authoring_study_exercise(conn, session_id, study_exercise_id):
    session = get_authoring_session(conn, session_id)
    exercise = conn.execute(
        "select * from authoring_study_exercises where id = ? and batch_id = ?",
        (study_exercise_id, session["batch_id"]),
    ).fetchone()
    if exercise is None:
        raise KeyError("Exercise not found in authoring study batch.")
    return exercise


def ensure_authoring_submission(conn, session_id, study_exercise_id):
    ensure_authoring_study_exercise(conn, session_id, study_exercise_id)
    submission = conn.execute(
        "select * from authoring_study_submissions where session_id = ? and study_exercise_id = ?",
        (session_id, study_exercise_id),
    ).fetchone()
    if submission is None or not submission["started_at"]:
        raise ValueError("Authoring submission must be started before it can be saved.")
    return submission


def duration_between(started_at, completed_at):
    if not started_at:
        raise ValueError("Authoring submission must be started before it can be completed.")
    started = datetime.fromisoformat(started_at)
    completed = datetime.fromisoformat(completed_at)
    return max(0, int((completed - started).total_seconds()))


def serialize_evaluator_batch(row):
    return {
        "id": row["id"],
        "name": row["name"],
        "accessCode": row["access_code"],
        "status": row["status"],
        "exerciseCount": row["exercise_count"],
        "createdAt": row["created_at"],
    }


def serialize_evaluator_session(row):
    return {
        "id": row["id"],
        "batchId": row["batch_id"],
        "reviewerName": row["reviewer_name"],
        "status": row["status"],
    }


def get_evaluator_session(conn, session_id):
    session = conn.execute(
        "select id, batch_id, reviewer_name, status from evaluator_sessions where id = ?", (session_id,)
    ).fetchone()
    if session is None:
        raise KeyError("Evaluator session not found.")
    return session


def ensure_snapshot_exercise(conn, session_id, exercise_id):
    session = get_evaluator_session(conn, session_id)
    snapshot = conn.execute(
        """
        select snapshot_json
          from evaluator_batch_exercises
         where batch_id = ? and exercise_id = ?
        """,
        (session["batch_id"], exercise_id),
    ).fetchone()
    if snapshot is None:
        raise KeyError("Exercise not found in evaluator batch.")
    return decode_json(snapshot["snapshot_json"])


def serialize_json_field(value):
    return json.dumps(value, ensure_ascii=False) if value is not None else None


def decode_json(value):
    if isinstance(value, (dict, list)):
        return value
    return json.loads(value)


def serialize_rubric_candidate(row):
    return {
        "token": row["token"],
        "exerciseId": row["exercise_id"],
        "blocks": decode_json(row["blocks_json"]),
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


def is_authoring_session_unique_constraint(error):
    """True only for the batch-exclusive session constraint across supported DBs."""
    if getattr(error, "sqlstate", None) == "23505":
        return True
    return isinstance(error, sqlite3.IntegrityError) and "authoring_study_sessions.batch_id" in str(error)
