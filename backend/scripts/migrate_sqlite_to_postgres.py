"""Explicit, idempotent migration from the local SQLite database to PostgreSQL.

This utility is intentionally operator-run. It is not called by the Flask app or
by CI/CD, and opens the SQLite source in read-only mode.
"""

import argparse
import json
import os
import sqlite3
import sys
from pathlib import Path

from flow_live.postgres_storage import Jsonb, PostgresExerciseStore
from flow_live.storage import evaluator_review_blocks


TABLES = (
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
)

PRIMARY_KEYS = {
    "subjects": ("id",),
    "exercises": ("id",),
    "flow_blocks": ("exercise_id", "id"),
    "test_examples": ("id",),
    "rubric_candidates": ("token",),
    "evaluator_batches": ("id",),
    "evaluator_batch_exercises": ("batch_id", "exercise_id"),
    "evaluator_sessions": ("id",),
    "evaluator_reviews": ("session_id", "exercise_id"),
    "evaluator_block_reviews": ("session_id", "exercise_id", "block_id"),
}

JSON_COLUMNS = {
    "exercises": {"generation_payload_json", "terminal_explanation_json"},
    "flow_blocks": {"rubric_json", "explanation_json"},
    "rubric_candidates": {"blocks_json"},
    "evaluator_batch_exercises": {"snapshot_json"},
}


class MigrationError(RuntimeError):
    """Raised when a source record cannot be safely migrated."""


def _open_source(sqlite_path: Path) -> sqlite3.Connection:
    if not sqlite_path.is_file():
        raise MigrationError(f"SQLite source does not exist: {sqlite_path}")

    connection = sqlite3.connect(f"{sqlite_path.resolve().as_uri()}?mode=ro", uri=True)
    connection.row_factory = sqlite3.Row
    return connection


def _source_row_label(table: str, row: sqlite3.Row) -> str:
    keys = PRIMARY_KEYS[table]
    return ", ".join(f"{key}={row[key]!r}" for key in keys)


def _jsonb_value(table: str, column: str, row: sqlite3.Row):
    raw = row[column]
    if raw is None:
        return None
    try:
        return Jsonb(json.loads(raw))
    except (TypeError, json.JSONDecodeError) as error:
        raise MigrationError(
            f"{table} row {_source_row_label(table, row)}: invalid JSON in {column}"
        ) from error


def _snapshot_value(table: str, row: sqlite3.Row) -> dict:
    try:
        snapshot = json.loads(row["snapshot_json"])
    except (TypeError, json.JSONDecodeError) as error:
        raise MigrationError(
            f"{table} row {_source_row_label(table, row)}: invalid JSON in snapshot_json"
        ) from error
    if not isinstance(snapshot, dict):
        raise MigrationError(
            f"{table} row {_source_row_label(table, row)}: snapshot_json must be an object"
        )
    return snapshot


def _validate_evaluator_references(source: sqlite3.Connection) -> None:
    """Ensure evaluator records refer only to their frozen batch snapshots."""
    exercise_ids = {
        row["id"] for row in source.execute("select id from exercises").fetchall()
    }
    batch_ids = {
        row["id"] for row in source.execute("select id from evaluator_batches").fetchall()
    }
    snapshots_by_batch: dict[str, dict[str, dict]] = {}
    for row in source.execute("select * from evaluator_batch_exercises").fetchall():
        if row["batch_id"] not in batch_ids:
            raise MigrationError(
                f"evaluator_batch_exercises row {_source_row_label('evaluator_batch_exercises', row)}: "
                "batch does not exist"
            )
        if row["exercise_id"] not in exercise_ids:
            raise MigrationError(
                f"evaluator_batch_exercises row {_source_row_label('evaluator_batch_exercises', row)}: "
                "exercise does not exist"
            )
        snapshots_by_batch.setdefault(row["batch_id"], {})[row["exercise_id"]] = _snapshot_value(
            "evaluator_batch_exercises", row
        )

    session_batches = {}
    for row in source.execute("select * from evaluator_sessions").fetchall():
        if row["batch_id"] not in batch_ids:
            raise MigrationError(
                f"evaluator_sessions row {_source_row_label('evaluator_sessions', row)}: batch does not exist"
            )
        session_batches[row["id"]] = row["batch_id"]

    def snapshot_for_review(table: str, row: sqlite3.Row) -> dict:
        batch_id = session_batches.get(row["session_id"])
        if batch_id is None:
            raise MigrationError(
                f"{table} row {_source_row_label(table, row)}: session does not exist"
            )
        snapshot = snapshots_by_batch.get(batch_id, {}).get(row["exercise_id"])
        if snapshot is None:
            raise MigrationError(
                f"{table} row {_source_row_label(table, row)}: exercise is not in the session batch snapshot"
            )
        return snapshot

    for row in source.execute("select * from evaluator_reviews").fetchall():
        snapshot_for_review("evaluator_reviews", row)

    for row in source.execute("select * from evaluator_block_reviews").fetchall():
        snapshot = snapshot_for_review("evaluator_block_reviews", row)
        block_ids = {block["id"] for block in evaluator_review_blocks(snapshot)}
        if row["block_id"] not in block_ids:
            raise MigrationError(
                f"evaluator_block_reviews row {_source_row_label('evaluator_block_reviews', row)}: "
                "block does not exist in the exercise snapshot"
            )


def _upsert_statement(table: str, columns: tuple[str, ...]) -> str:
    primary_keys = PRIMARY_KEYS[table]
    updates = [column for column in columns if column not in primary_keys]
    placeholders = ", ".join("%s" for _ in columns)
    update_sql = ", ".join(f"{column} = excluded.{column}" for column in updates)
    return (
        f"insert into {table} ({', '.join(columns)}) values ({placeholders}) "
        f"on conflict ({', '.join(primary_keys)}) do update set {update_sql}"
    )


def _subject_id_map(source_subjects, destination_subjects) -> dict[str, str]:
    """Reuse destination subjects by name without changing their stable IDs."""
    destination_ids_by_name = {
        subject["name"]: subject["id"] for subject in destination_subjects
    }
    return {
        subject["id"]: destination_ids_by_name.get(subject["name"], subject["id"])
        for subject in source_subjects
    }


def _expected_target_count(source_keys: set, destination_keys: set) -> int:
    """Return the count after an upsert without discarding unrelated records."""
    return len(source_keys | destination_keys)


def _remapped_subject_keys(
    source_keys: set[tuple], subject_ids: dict[str, str]
) -> set[tuple]:
    return {(subject_ids[subject_id],) for (subject_id,) in source_keys}


def _primary_key_set(connection, table: str) -> set[tuple]:
    keys = PRIMARY_KEYS[table]
    rows = connection.execute(f"select {', '.join(keys)} from {table}").fetchall()
    return {tuple(row[key] for key in keys) for row in rows}


def _copy_table(
    source: sqlite3.Connection,
    target,
    table: str,
    subject_ids: dict[str, str] | None = None,
) -> None:
    rows = source.execute(f"select * from {table}").fetchall()
    if not rows:
        return

    columns = tuple(rows[0].keys())
    statement = _upsert_statement(table, columns)
    json_columns = JSON_COLUMNS.get(table, set())
    for row in rows:
        if table == "subjects" and subject_ids and subject_ids[row["id"]] != row["id"]:
            continue

        values_by_column = {
            column: _jsonb_value(table, column, row) if column in json_columns else row[column]
            for column in columns
        }
        if table == "exercises" and subject_ids:
            values_by_column["subject_id"] = subject_ids[row["subject_id"]]
        values = tuple(values_by_column[column] for column in columns)
        target.execute(statement, values)


def _count(connection, table: str) -> int:
    return connection.execute(f"select count(*) as count from {table}").fetchone()["count"]


def migrate(sqlite_path: Path, database_url: str) -> dict[str, tuple[int, int]]:
    """Copy all supported SQLite records to PostgreSQL and validate table counts."""
    if not database_url:
        raise MigrationError("DATABASE_URL is required.")
    if Jsonb is None:
        raise MigrationError("psycopg is required for PostgreSQL migration.")

    sqlite_path = Path(sqlite_path)
    with _open_source(sqlite_path) as source:
        source_counts = {table: _count(source, table) for table in TABLES}
        _validate_evaluator_references(source)
        target_store = PostgresExerciseStore(database_url)
        with target_store.connect() as target:
            with target.transaction():
                source_subjects = source.execute("select id, name from subjects").fetchall()
                destination_subjects = target.execute("select id, name from subjects").fetchall()
                subject_ids = _subject_id_map(source_subjects, destination_subjects)
                expected_target_counts = {
                    table: _expected_target_count(
                        (
                            _remapped_subject_keys(_primary_key_set(source, table), subject_ids)
                            if table == "subjects"
                            else _primary_key_set(source, table)
                        ),
                        _primary_key_set(target, table),
                    )
                    for table in TABLES
                }
                for table in TABLES:
                    _copy_table(source, target, table, subject_ids)
                for table in TABLES:
                    target_count = _count(target, table)
                    if target_count != expected_target_counts[table]:
                        raise MigrationError(
                            f"{table}: expected PostgreSQL={expected_target_counts[table]}, got {target_count}"
                        )

        with target_store.connect() as target:
            result = {
                table: (source_counts[table], _count(target, table)) for table in TABLES
            }

    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="Migrate a SQLite database to PostgreSQL.")
    parser.add_argument("--sqlite-path", required=True, type=Path)
    args = parser.parse_args()

    try:
        result = migrate(args.sqlite_path, os.getenv("DATABASE_URL", ""))
    except MigrationError as error:
        print(f"Migration failed: {error}", file=sys.stderr)
        return 1

    for table, (source_count, target_count) in result.items():
        print(f"{table}: {source_count} -> {target_count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
