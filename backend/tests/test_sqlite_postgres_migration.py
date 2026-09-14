import os
import sqlite3

import pytest

from flow_live.storage import ExerciseStore
from flow_live.postgres_storage import PostgresExerciseStore
from scripts.migrate_sqlite_to_postgres import (
    MigrationError,
    _expected_target_count,
    _remapped_subject_keys,
    _subject_id_map,
    _open_source,
    _validate_evaluator_references,
    migrate,
)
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

    PostgresExerciseStore(POSTGRES_URL)
    with psycopg.connect(POSTGRES_URL) as connection:
        connection.execute(f"truncate {TABLES}")
    yield POSTGRES_URL
    with psycopg.connect(POSTGRES_URL) as connection:
        connection.execute(f"truncate {TABLES}")


def test_preflight_rejects_orphaned_evaluator_reference(tmp_path):
    source = tmp_path / "orphan-preflight.sqlite"
    sqlite_store = ExerciseStore(source)
    exercise_id = sqlite_store.create_draft(canonical_payload())
    sqlite_store.approve_exercise(exercise_id)
    batch = sqlite_store.create_evaluator_batch("Turma A", [exercise_id])
    session = sqlite_store.open_evaluator_session(batch["accessCode"], "Ada")
    sqlite_store.save_evaluator_general_review(session["id"], exercise_id, "Fluxo coerente.")
    with sqlite_store.connect() as connection:
        connection.execute(
            "update evaluator_reviews set exercise_id = ? where session_id = ?",
            ("missing-exercise", session["id"]),
        )

    with _open_source(source) as connection:
        with pytest.raises(MigrationError, match=r"evaluator_reviews.*missing-exercise"):
            _validate_evaluator_references(connection)


def test_subject_id_map_reuses_destination_subject_with_the_same_name():
    source_subjects = [
        {"id": "source-input", "name": "Entrada e saída"},
        {"id": "source-loops", "name": "Laços"},
    ]
    destination_subjects = [{"id": "destination-input", "name": "Entrada e saída"}]

    assert _subject_id_map(source_subjects, destination_subjects) == {
        "source-input": "destination-input",
        "source-loops": "source-loops",
    }


def test_expected_target_count_preserves_unrelated_destination_records():
    assert _expected_target_count(
        source_keys={"local-a", "local-b"},
        destination_keys={"remote-a"},
    ) == 3


def test_remapped_subject_keys_use_the_reused_destination_id():
    assert _remapped_subject_keys(
        {("source-input",), ("source-loops",)},
        {"source-input": "destination-input", "source-loops": "source-loops"},
    ) == {("destination-input",), ("source-loops",)}
    assert _expected_target_count(
        source_keys={"local-a", "shared"},
        destination_keys={"remote-a", "shared"},
    ) == 3


@requires_postgres
def test_migrate_copies_every_table_and_is_idempotent(tmp_path, postgres_url):
    source = tmp_path / "source.sqlite"
    sqlite_store = ExerciseStore(source)
    exercise_id = sqlite_store.create_draft(canonical_payload())
    sqlite_store.approve_exercise(exercise_id)
    sqlite_store.create_rubric_candidate(exercise_id, canonical_payload()["blocks"], 1)
    batch = sqlite_store.create_evaluator_batch("Turma A", [exercise_id])
    session = sqlite_store.open_evaluator_session(batch["accessCode"], "Ada")
    sqlite_store.save_evaluator_general_review(session["id"], exercise_id, "Fluxo coerente.")
    sqlite_store.save_evaluator_block_review(
        session["id"], exercise_id, "read_number", "correct", "Explicação clara."
    )

    first = migrate(source, postgres_url)
    second = migrate(source, postgres_url)

    assert first == second
    assert first == {
        "subjects": (1, 1),
        "exercises": (1, 1),
        "flow_blocks": (2, 2),
        "test_examples": (1, 1),
        "rubric_candidates": (1, 1),
        "evaluator_batches": (1, 1),
        "evaluator_batch_exercises": (1, 1),
        "evaluator_sessions": (1, 1),
        "evaluator_reviews": (1, 1),
        "evaluator_block_reviews": (1, 1),
    }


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


@requires_postgres
def test_migrate_rejects_orphaned_evaluator_reference_before_destination_writes(tmp_path, postgres_url):
    source = tmp_path / "orphan.sqlite"
    sqlite_store = ExerciseStore(source)
    exercise_id = sqlite_store.create_draft(canonical_payload())
    sqlite_store.approve_exercise(exercise_id)
    batch = sqlite_store.create_evaluator_batch("Turma A", [exercise_id])
    session = sqlite_store.open_evaluator_session(batch["accessCode"], "Ada")
    sqlite_store.save_evaluator_general_review(session["id"], exercise_id, "Fluxo coerente.")
    with sqlite_store.connect() as connection:
        connection.execute(
            "update evaluator_reviews set exercise_id = ? where session_id = ?",
            ("missing-exercise", session["id"]),
        )

    with pytest.raises(MigrationError, match=r"evaluator_reviews.*missing-exercise"):
        migrate(source, postgres_url)

    import psycopg

    with psycopg.connect(postgres_url) as connection:
        for table in (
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
        ):
            assert connection.execute(f"select count(*) from {table}").fetchone()[0] == 0
