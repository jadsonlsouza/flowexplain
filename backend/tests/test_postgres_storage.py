import os
from contextlib import nullcontext

import pytest

from flow_live.postgres_storage import POSTGRES_SCHEMA, PostgresExerciseStore
from flow_live.store_factory import create_store
from flow_live.storage import ExerciseStore
from test_storage import canonical_payload, create_approved_exercise, precise_blocks


POSTGRES_URL = os.getenv("POSTGRES_TEST_DATABASE_URL")
requires_postgres = pytest.mark.skipif(
    not POSTGRES_URL, reason="PostgreSQL test database is not configured"
)


def test_create_store_uses_sqlite_without_database_url(tmp_path):
    store = create_store(None, str(tmp_path / "local.sqlite"))

    assert isinstance(store, ExerciseStore)


def test_create_store_uses_postgres_when_database_url_is_set(monkeypatch):
    created = object()
    monkeypatch.setattr("flow_live.store_factory.PostgresExerciseStore", lambda url: created)

    assert create_store("postgresql://example", "unused.sqlite") is created


def test_postgres_schema_initialization_enables_rls_and_revokes_data_api_roles():
    class RecordingConnection:
        def __init__(self):
            self.statements = []

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return None

        def execute(self, statement):
            self.statements.append(statement.strip())

        def transaction(self):
            return nullcontext()

    connection = RecordingConnection()
    store = object.__new__(PostgresExerciseStore)
    store.connect = lambda: connection

    store.init_db()

    assert connection.statements[0] == "select pg_advisory_xact_lock(73194721)"
    assert len(connection.statements) == 4
    assert "add column if not exists language" in connection.statements[2]
    executed_sql = "\n".join(connection.statements)
    for table in ("subjects", "exercises", "flow_blocks", "evaluator_block_reviews", "authoring_study_reviews"):
        assert f"alter table {table} enable row level security" in executed_sql
        assert f"revoke all on table {table} from anon" in executed_sql
        assert f"revoke all on table {table} from authenticated" in executed_sql
        assert "from pg_roles" in executed_sql


def test_postgres_store_uses_a_bounded_connection_pool(monkeypatch):
    calls = []

    class FakePool:
        def __init__(self, **kwargs):
            calls.append(kwargs)

        def connection(self):
            return object()

    monkeypatch.setattr("flow_live.postgres_storage.ConnectionPool", FakePool)
    monkeypatch.setattr("flow_live.postgres_storage.psycopg", object())
    monkeypatch.setattr(PostgresExerciseStore, "init_db", lambda self: None)

    store = PostgresExerciseStore("postgresql://example")

    assert calls == [{
        "conninfo": "postgresql://example",
        "min_size": 1,
        "max_size": 5,
        "kwargs": {"row_factory": store.row_factory},
        "open": True,
    }]
    assert store.pool.connection() is not None


def test_postgres_schema_indexes_catalog_order_and_subject_filter():
    assert "idx_exercises_catalog_updated" in POSTGRES_SCHEMA
    assert "idx_exercises_subject_updated" in POSTGRES_SCHEMA


def test_postgres_schema_includes_isolated_authoring_study_tables_and_indexes():
    for table in (
        "authoring_studies",
        "authoring_study_batches",
        "authoring_study_exercises",
        "authoring_study_sessions",
        "authoring_study_submissions",
        "authoring_study_comparisons",
        "authoring_study_reviews",
    ):
        assert f"create table if not exists {table}" in POSTGRES_SCHEMA
    assert "idx_authoring_batches_access_code" in POSTGRES_SCHEMA
    assert "idx_authoring_sessions_batch_professor" in POSTGRES_SCHEMA
    assert "idx_authoring_sessions_one_professor" in POSTGRES_SCHEMA
    assert "idx_authoring_submissions_session_exercise" in POSTGRES_SCHEMA


@pytest.fixture()
def store():
    instance = PostgresExerciseStore(POSTGRES_URL)
    tables = (
        "authoring_study_reviews, authoring_study_comparisons, authoring_study_submissions, "
        "authoring_study_sessions, authoring_study_exercises, authoring_study_batches, authoring_studies, "
        "evaluator_block_reviews, evaluator_reviews, evaluator_sessions, "
        "evaluator_batch_exercises, evaluator_batches, rubric_candidates, "
        "test_examples, flow_blocks, exercises, subjects cascade"
    )
    with instance.connect() as connection:
        connection.execute(f"truncate {tables}")
        connection.commit()
    yield instance
    with instance.connect() as connection:
        connection.execute(f"truncate {tables}")
        connection.commit()


@requires_postgres
def test_postgres_catalog_filters_by_language(store):
    portuguese_id = store.create_draft(canonical_payload())
    english = {**canonical_payload(), 'title': 'English question', 'language': 'en'}
    english_id = store.create_draft(english)
    portuguese = store.list_catalog_exercises(1, 20, language='pt')
    english_catalog = store.list_catalog_exercises(1, 20, language='en')
    assert [item['id'] for item in portuguese['exercises']] == [portuguese_id]
    assert [item['id'] for item in english_catalog['exercises']] == [english_id]
    assert store.get_exercise(portuguese_id)['language'] == 'pt'


@requires_postgres
def test_postgres_draft_approval_and_subject_listing(store):
    exercise_id = store.create_draft(canonical_payload())
    draft = store.get_exercise(exercise_id)
    approved = store.approve_exercise(exercise_id)

    assert draft["status"] == "draft"
    assert approved["status"] == "approved"
    assert store.list_subjects() == [
        {"id": draft["subject"]["id"], "name": "Laços", "exercise_count": 1}
    ]


@requires_postgres
def test_postgres_block_replacement_rolls_back_on_duplicate_block(store):
    exercise_id = store.create_draft(canonical_payload())
    original = store.get_exercise(exercise_id)
    duplicate_blocks = [precise_blocks()[0], precise_blocks()[0]]

    with pytest.raises(Exception):
        store.replace_blocks(exercise_id, duplicate_blocks)

    assert store.get_exercise(exercise_id) == original


@requires_postgres
def test_postgres_batch_deletion_keeps_catalog_exercise(store):
    exercise_id = create_approved_exercise(store)
    batch = store.create_evaluator_batch("Lote A", [exercise_id])
    session = store.open_evaluator_session(batch["accessCode"], "Ana")
    store.save_evaluator_general_review(session["id"], exercise_id, "Fluxo claro.")

    store.delete_evaluator_batch(batch["id"])

    assert store.get_exercise(exercise_id)["id"] == exercise_id
    assert store.list_evaluator_batches() == []


@requires_postgres
def test_postgres_reopens_same_reviewer_session(store):
    exercise_id = create_approved_exercise(store)
    batch = store.create_evaluator_batch("Lote", [exercise_id])

    opened = store.open_evaluator_session(batch["accessCode"], "  Ana Silva  ")
    resumed = store.open_evaluator_session(batch["accessCode"], "Ana   Silva")

    assert resumed == opened


@requires_postgres
def test_postgres_lists_completion_progress_for_each_evaluator(store):
    first_id = create_approved_exercise(store, "Primeira")
    second_id = create_approved_exercise(store, "Segunda")
    batch = store.create_evaluator_batch("Lote", [first_id, second_id])
    session = store.open_evaluator_session(batch["accessCode"], "Ana")
    store.save_evaluator_general_review(session["id"], first_id, "Fluxo correto")

    for block in store.get_evaluator_session_progress(session["id"])["questions"][0]["reviewBlocks"]:
        store.save_evaluator_block_review(session["id"], first_id, block["id"], "correct", "")
    store.complete_evaluator_question(session["id"], first_id)

    assert store.list_evaluator_batches()[0]["reviewerProgress"] == [{
        "reviewerName": "Ana", "completedCount": 1, "totalCount": 2, "percent": 50.0,
    }]


@requires_postgres
def test_postgres_exports_reviews_from_all_batches(store):
    first_exercise_id = create_approved_exercise(store, "Primeira")
    second_exercise_id = create_approved_exercise(store, "Segunda")
    first_batch = store.create_evaluator_batch("Lote A", [first_exercise_id])
    second_batch = store.create_evaluator_batch("Lote B", [second_exercise_id])
    store.open_evaluator_session(first_batch["accessCode"], "Ana")
    store.open_evaluator_session(second_batch["accessCode"], "Bruno")

    rows = store.export_all_evaluator_batches()

    assert {row["batchId"] for row in rows} == {first_batch["id"], second_batch["id"]}
    assert {row["questionSubject"] for row in rows} == {"Laços"}


@requires_postgres
def test_postgres_authoring_study_persists_a_completed_visual_submission(store):
    exercise_id = create_approved_exercise(store, "Autoria")
    study = store.create_authoring_study("Estudo visual", [exercise_id])
    session = store.open_authoring_study_session(study["batches"][0]["accessCode"], "Ana")
    question = store.get_authoring_study_session_progress(session["id"])["questions"][0]
    graph = {
        "nodes": [{"id": "n1", "kind": "process", "label": "Somar pares", "x": 1, "y": 2}],
        "edges": [],
    }

    store.start_authoring_submission(session["id"], question["id"])
    completed = store.complete_authoring_submission(session["id"], question["id"], graph)

    assert completed["status"] == "completed"
    assert store.export_authoring_study(study["study"]["id"])[0]["metricsJson"]
