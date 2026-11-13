"""PostgreSQL implementation of the existing exercise storage contract."""

from datetime import datetime, timedelta, timezone
from random import SystemRandom
from uuid import uuid4

try:  # Keeps SQLite-only development and test environments importable.
    import psycopg
    from psycopg.rows import dict_row
    from psycopg.types.json import Jsonb
except ImportError:  # pragma: no cover - exercised only before dependencies are installed
    psycopg = None
    dict_row = None
    Jsonb = None

try:
    from psycopg_pool import ConnectionPool
except ImportError:  # pragma: no cover - exercised only before dependencies are installed
    ConnectionPool = None

from .storage import (
    ExerciseStore,
    clean_evaluator_name,
    create_access_code,
    decode_json,
    get_exercise_from_connection,
    requires_reapproval,
    serialize_exercise_snapshot,
    utc_now,
    validate_exercise_ids,
    validate_random_batch_request,
)


POSTGRES_SCHEMA = """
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
    generation_payload_json jsonb not null,
    terminal_explanation_json jsonb,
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
    rubric_json jsonb not null,
    hint text not null,
    explanation_json jsonb,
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
    blocks_json jsonb not null,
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
    snapshot_json jsonb not null,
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
    graph_json jsonb,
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
    metrics_json jsonb not null,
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

POSTGRES_TABLES = (
    "subjects",
    "exercises",
    "flow_blocks",
    "test_examples",
    "rubric_candidates",
    "evaluator_batches",
    "evaluator_batch_exercises",
    "evaluator_sessions",
    "evaluator_reviews",
    "evaluator_block_reviews",
    "authoring_studies",
    "authoring_study_batches",
    "authoring_study_exercises",
    "authoring_study_sessions",
    "authoring_study_submissions",
    "authoring_study_comparisons",
    "authoring_study_reviews",
)


def _postgres_security_statement(table):
    return f"""
    do $$
    begin
        if exists (select 1 from pg_roles where rolname = 'anon') then
            revoke all on table {table} from anon;
        end if;
        if exists (select 1 from pg_roles where rolname = 'authenticated') then
            revoke all on table {table} from authenticated;
        end if;
    end
    $$;
    """


class _PostgresConnection:
    """Adapter that keeps the established SQLite method contract reusable."""

    def __init__(self, connection_context):
        self._connection_context = connection_context
        self._connection = None

    def __enter__(self):
        self._connection = self._connection_context.__enter__()
        return self

    def __exit__(self, *args):
        return self._connection_context.__exit__(*args)

    def execute(self, query, params=None):
        return self._connection.execute(query.replace("?", "%s"), params)

    def transaction(self):
        return self._connection.transaction()

    def commit(self):
        self._connection.commit()


class PostgresExerciseStore(ExerciseStore):
    def __init__(self, database_url):
        if psycopg is None or ConnectionPool is None:
            raise RuntimeError("psycopg and psycopg-pool are required for PostgreSQL storage.")
        self.database_url = database_url
        self.row_factory = dict_row
        self.pool = ConnectionPool(
            conninfo=database_url,
            min_size=1,
            max_size=5,
            kwargs={"row_factory": self.row_factory},
            open=True,
        )
        self.init_db()

    def connect(self):
        return _PostgresConnection(self.pool.connection())

    def init_db(self):
        with self.connect() as connection:
            with connection.transaction():
                # Cloud Run instances can initialize together; serialize their DDL transaction.
                connection.execute("select pg_advisory_xact_lock(73194721)")
                connection.execute(POSTGRES_SCHEMA)
                connection.execute("alter table exercises add column if not exists language text not null default 'pt'")
                connection.execute(
                    "\n".join(
                        f"alter table {table} enable row level security;"
                        + _postgres_security_statement(table)
                        for table in POSTGRES_TABLES
                    )
                )

    def _authoring_transaction(self, conn):
        return conn.transaction()

    def _encode_authoring_json(self, value):
        return Jsonb(value)

    def create_draft(self, payload):
        now = utc_now()
        exercise_id = uuid4().hex
        with self.connect() as conn:
            with conn.transaction():
                subject_id = self._ensure_subject(conn, payload["subject"], now)
                self._insert_exercise(conn, exercise_id, subject_id, "draft", payload, now, None)
                self._replace_children(conn, exercise_id, payload)
        return exercise_id

    def update_draft(self, exercise_id, payload):
        now = utc_now()
        with self.connect() as conn:
            with conn.transaction():
                current = conn.execute(
                    "select status, approved_at, generation_payload_json from exercises where id = %s",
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
                       set subject_id = %s, title = %s, prompt = %s, reference_code = %s,
                           mermaid = %s, generation_payload_json = %s, terminal_explanation_json = %s,
                           status = %s, approved_at = %s, updated_at = %s
                     where id = %s
                    """,
                    (
                        subject_id,
                        payload["title"],
                        payload["prompt"],
                        payload["referenceCode"],
                        payload["mermaid"],
                        Jsonb(payload),
                        Jsonb(payload["terminalExplanation"]) if "terminalExplanation" in payload else None,
                        "draft" if reapprove else current["status"],
                        None if reapprove else current["approved_at"],
                        now,
                        exercise_id,
                    ),
                )
                self._replace_children(conn, exercise_id, payload)
        return self.get_exercise(exercise_id)

    def replace_blocks(self, exercise_id, blocks):
        with self.connect() as conn:
            with conn.transaction():
                current = conn.execute(
                    "select generation_payload_json from exercises where id = %s", (exercise_id,)
                ).fetchone()
                if current is None:
                    raise KeyError("Exercise not found.")
                generation_payload = decode_json(current["generation_payload_json"])
                generation_payload["blocks"] = blocks
                self._replace_block_rows(conn, exercise_id, blocks)
                conn.execute(
                    "update exercises set generation_payload_json = %s where id = %s",
                    (Jsonb(generation_payload), exercise_id),
                )
        return self.get_exercise(exercise_id)

    def create_rubric_candidate(self, exercise_id, blocks, attempt):
        token = uuid4().hex
        expires_at = (datetime.now(timezone.utc) + timedelta(minutes=10)).isoformat()
        with self.connect() as conn:
            conn.execute("delete from rubric_candidates where expires_at <= %s", (utc_now(),))
            conn.execute(
                """
                insert into rubric_candidates (token, exercise_id, blocks_json, attempt, expires_at)
                values (%s, %s, %s, %s, %s)
                """,
                (token, exercise_id, Jsonb(blocks), attempt, expires_at),
            )
        return {"token": token, "exerciseId": exercise_id, "blocks": blocks, "attempt": attempt}

    def create_evaluator_batch(self, name, exercise_ids):
        cleaned_name = clean_evaluator_name(name, "Batch name")
        validated_ids = validate_exercise_ids(exercise_ids)
        now = utc_now()
        batch_id = uuid4().hex
        with self.connect() as conn:
            with conn.transaction():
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
                    values (%s, %s, %s, 'open', %s)
                    """,
                    (batch_id, cleaned_name, access_code, now),
                )
                for sort_order, snapshot in enumerate(snapshots):
                    conn.execute(
                        """
                        insert into evaluator_batch_exercises (batch_id, exercise_id, sort_order, snapshot_json)
                        values (%s, %s, %s, %s)
                        """,
                        (batch_id, snapshot["id"], sort_order, Jsonb(snapshot)),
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
            with conn.transaction():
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
                        values (%s, %s, %s, 'open', %s)
                        """,
                        (batch_id, batch_name, access_code, now),
                    )
                    for sort_order, exercise_id in enumerate(exercise_ids):
                        exercise = get_exercise_from_connection(conn, exercise_id)
                        snapshot = serialize_exercise_snapshot(exercise)
                        conn.execute(
                            """
                            insert into evaluator_batch_exercises (batch_id, exercise_id, sort_order, snapshot_json)
                            values (%s, %s, %s, %s)
                            """,
                            (batch_id, exercise_id, sort_order, Jsonb(snapshot)),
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

    def _insert_exercise(self, conn, exercise_id, subject_id, status, payload, now, approved_at):
        conn.execute(
            """
            insert into exercises (
                id, subject_id, status, title, prompt, reference_code, mermaid,
                generation_payload_json, terminal_explanation_json, created_at, updated_at, approved_at, language
            ) values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                exercise_id,
                subject_id,
                status,
                payload["title"],
                payload["prompt"],
                payload["referenceCode"],
                payload["mermaid"],
                Jsonb(payload),
                Jsonb(payload["terminalExplanation"]) if "terminalExplanation" in payload else None,
                now,
                now,
                approved_at,
                payload.get("language", "pt"),
            ),
        )

    def _replace_block_rows(self, conn, exercise_id, blocks):
        conn.execute("delete from flow_blocks where exercise_id = %s", (exercise_id,))
        for index, block in enumerate(blocks):
            conn.execute(
                """
                insert into flow_blocks (
                    id, exercise_id, mermaid_node_id, label, kind, sort_order, rubric_json, hint, explanation_json
                ) values (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    block["id"],
                    exercise_id,
                    block["mermaidNodeId"],
                    block["label"],
                    block["kind"],
                    index,
                    Jsonb(block["rubric"]),
                    block["hint"],
                    Jsonb(block["explanation"]) if "explanation" in block else None,
                ),
            )
