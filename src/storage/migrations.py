"""Versioned SQLite upgrades shared by fresh and existing installations."""

import sqlite3
from collections.abc import Callable
from pathlib import Path


def _bootstrap(connection: sqlite3.Connection, schema_file: Path) -> None:
    # executescript commits an open transaction. Execute whole statements
    # individually so the bootstrap and its version roll back together.
    statement = ""
    for line in schema_file.read_text(encoding="utf-8").splitlines(keepends=True):
        statement += line
        if sqlite3.complete_statement(statement):
            connection.execute(statement)
            statement = ""
    if any(line.strip() and not line.lstrip().startswith("--") for line in statement.splitlines()):
        raise ValueError(f"Incomplete SQLite schema statement in {schema_file}")

    columns = {row[1] for row in connection.execute("PRAGMA table_info(incidents)")}
    for name, sql_type in (
        ("incident_key", "TEXT"),
        ("first_detected_at", "REAL"),
        ("last_detected_at", "REAL"),
        ("resolved_at", "TEXT"),
    ):
        if name not in columns:
            connection.execute(f"ALTER TABLE incidents ADD COLUMN {name} {sql_type}")

    connection.execute("UPDATE incidents SET first_detected_at = timestamp WHERE first_detected_at IS NULL")
    connection.execute("UPDATE incidents SET last_detected_at = timestamp WHERE last_detected_at IS NULL")
    connection.execute(
        "CREATE INDEX IF NOT EXISTS idx_incidents_incident_key_status "
        "ON incidents(incident_key, status, last_detected_at)"
    )


def _incident_query_indexes(connection: sqlite3.Connection, _schema_file: Path) -> None:
    connection.execute("CREATE INDEX idx_incidents_timestamp ON incidents(timestamp DESC)")
    connection.execute(
        "CREATE INDEX idx_incidents_camera_status_timestamp "
        "ON incidents(camera_id, status, timestamp DESC)"
    )
    connection.execute(
        "CREATE INDEX idx_incidents_status_created_at "
        "ON incidents(status, created_at DESC)"
    )


_MIGRATIONS: tuple[Callable[[sqlite3.Connection, Path], None], ...] = (
    _bootstrap,
    _incident_query_indexes,
)
SCHEMA_VERSION = len(_MIGRATIONS)


def migrate(connection: sqlite3.Connection, schema_file: Path) -> None:
    """Upgrade atomically under a write lock. The caller owns commit/rollback."""
    connection.execute("BEGIN IMMEDIATE")
    version = connection.execute("PRAGMA user_version").fetchone()[0]
    if not 0 <= version <= SCHEMA_VERSION:
        raise RuntimeError(f"Unsupported database schema version {version}; expected at most {SCHEMA_VERSION}")
    for next_version, apply in enumerate(_MIGRATIONS[version:], start=version + 1):
        apply(connection, schema_file)
        connection.execute(f"PRAGMA user_version = {next_version}")
