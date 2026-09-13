import os
import sqlite3

import pytest

from flow_live.storage import ExerciseStore
from scripts.migrate_sqlite_to_postgres import MigrationError, migrate
from test_storage import canonical_payload


POSTGRES_URL = os.getenv("POSTGRES_TEST_DATABASE_URL")
requires_postgres = pytest.mark.skipif(
    not POSTGRES_URL, reason="PostgreSQL test database is not configured"
)

TABLES = (
    "evaluator_block_reviews, evaluator_reviews, evaluator_sessions, "
    "evaluator_batch_exercises, evaluator_batches, rubric_candidates, "
    "test_examples, flow_blocks, exercises, subjects cascade"
)


@pytest.fixture()
def postgres_url():
    if not POSTGRES_URL:
        pytest.skip("PostgreSQL test database is not configured")

    import psycopg

    with psycopg.connect(POSTGRES_URL) as connection:
        connection.execute(f"truncate {TABLES}")
    yield POSTGRES_URL
    with psycopg.connect(POSTGRES_URL) as connection:
        connection.execute(f"truncate {TABLES}")


@requires_postgres
def test_migrate_copies_every_table_and_is_idempotent(tmp_path, postgres_url):
    source = tmp_path / "source.sqlite"
    sqlite_store = ExerciseStore(source)
    exercise_id = sqlite_store.create_draft(canonical_payload())
    sqlite_store.approve_exercise(exercise_id)
    batch = sqlite_store.create_evaluator_batch("Turma A", [exercise_id])
    sqlite_store.open_evaluator_session(batch["accessCode"], "Ada")

    first = migrate(source, postgres_url)
    second = migrate(source, postgres_url)

    assert first == second
    assert first["subjects"] == (1, 1)
    assert first["exercises"] == (1, 1)
    assert first["flow_blocks"] == (2, 2)
    assert first["evaluator_batches"] == (1, 1)
    assert first["evaluator_sessions"] == (1, 1)


@requires_postgres
def test_migrate_rejects_invalid_json_without_modifying_sqlite_source(tmp_path, postgres_url):
    source = tmp_path / "invalid.sqlite"
    sqlite_store = ExerciseStore(source)
    exercise_id = sqlite_store.create_draft(canonical_payload())
    with sqlite_store.connect() as connection:
        connection.execute(
            "update flow_blocks set rubric_json = ? where exercise_id = ? and id = ?",
            ("{invalid", exercise_id, "read_number"),
        )

    source_before = source.read_bytes()
    with sqlite3.connect(source) as connection:
        source_count_before = connection.execute("select count(*) from flow_blocks").fetchone()[0]

    with pytest.raises(MigrationError, match=r"flow_blocks.*read_number"):
        migrate(source, postgres_url)

    assert source.read_bytes() == source_before
    with sqlite3.connect(source) as connection:
        assert connection.execute("select count(*) from flow_blocks").fetchone()[0] == source_count_before
