import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from threading import Barrier

import pytest

from src.storage.db_manager import DatabaseManager
from src.storage.migrations import SCHEMA_VERSION


SCHEMA = Path(__file__).resolve().parents[1] / "src/storage/schema.sql"


def legacy_database(path):
    lifecycle_columns = {"incident_key", "first_detected_at", "last_detected_at", "resolved_at"}
    schema = "\n".join(
        line for line in SCHEMA.read_text(encoding="utf-8").splitlines()
        if not line.strip() or line.strip().split()[0] not in lifecycle_columns
    )
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.executescript(schema)
        conn.execute(
            """INSERT INTO incidents (id, event_type, status, timestamp, snapshot_path)
               VALUES ('legacy', 'ENTRY', 'GUARD_DISPATCHED', 123, 'outputs/legacy.jpg')"""
        )
        conn.execute(
            """INSERT INTO incident_audit_logs (incident_id, operator_id, previous_status, new_status)
               VALUES ('legacy', 'offline.operator', 'VERIFIED', 'GUARD_DISPATCHED')"""
        )


def test_upgrade_existing_database_without_replaying_case_changes(tmp_path):
    path = tmp_path / "existing.sqlite"
    legacy_database(path)
    for _ in range(2):
        database = DatabaseManager(path)
        with database.get_connection() as conn:
            assert conn.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION
            assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
            incident = conn.execute("SELECT * FROM incidents WHERE id = 'legacy'").fetchone()
            assert incident["snapshot_path"] == "outputs/legacy.jpg"
            assert incident["status"] == "GUARD_DISPATCHED"
            assert incident["first_detected_at"] == incident["last_detected_at"] == 123
            assert conn.execute("SELECT count(*) FROM incident_audit_logs").fetchone()[0] == 1
            assert conn.execute("SELECT count(*) FROM operator_dispatches").fetchone()[0] == 0


def test_failed_upgrade_rolls_back_columns_and_version(tmp_path):
    path = tmp_path / "existing.sqlite"
    legacy_database(path)
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.execute("CREATE INDEX idx_incidents_timestamp ON incidents(event_type)")
    with pytest.raises(sqlite3.OperationalError, match="already exists"):
        DatabaseManager(path)
    with closing(sqlite3.connect(path)) as conn:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 0
        assert "first_detected_at" not in {row[1] for row in conn.execute("PRAGMA table_info(incidents)")}
        assert conn.execute("SELECT status FROM incidents").fetchone()[0] == "GUARD_DISPATCHED"


def test_newer_schema_is_rejected_without_changes(tmp_path):
    path = tmp_path / "future.sqlite"
    future_version = SCHEMA_VERSION + 1
    with closing(sqlite3.connect(path)) as conn:
        conn.execute(f"PRAGMA user_version = {future_version}")
    with pytest.raises(RuntimeError, match="Unsupported database schema version"):
        DatabaseManager(path)
    with closing(sqlite3.connect(path)) as conn:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == future_version
        assert conn.execute("SELECT name FROM sqlite_master").fetchall() == []


def test_concurrent_managers_can_open_an_unversioned_database(tmp_path):
    path = tmp_path / "existing.sqlite"
    legacy_database(path)
    ready = Barrier(4)

    def open_database():
        ready.wait(timeout=5)
        return DatabaseManager(path)

    with ThreadPoolExecutor(max_workers=4) as pool:
        managers = [pool.submit(open_database) for _ in range(4)]
    assert all(manager.result().get_incident("legacy").status == "GUARD_DISPATCHED" for manager in managers)


def test_preupgrade_backup_restores_original_version_and_case_history(tmp_path):
    database_path = tmp_path / "existing.sqlite"
    backup_path = tmp_path / "backup.sqlite"
    legacy_database(database_path)
    with closing(sqlite3.connect(database_path)) as source, closing(sqlite3.connect(backup_path)) as backup:
        source.backup(backup)

    upgraded = DatabaseManager(database_path)
    with upgraded.get_connection() as conn:
        conn.execute("UPDATE incidents SET status = 'RESOLVED' WHERE id = 'legacy'")

    with closing(sqlite3.connect(backup_path)) as backup, closing(sqlite3.connect(database_path)) as restored:
        backup.backup(restored)
        assert restored.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert restored.execute("PRAGMA user_version").fetchone()[0] == 0
        assert restored.execute(
            "SELECT status, snapshot_path FROM incidents WHERE id = 'legacy'"
        ).fetchone() == ("GUARD_DISPATCHED", "outputs/legacy.jpg")
        assert restored.execute(
            "SELECT operator_id FROM incident_audit_logs WHERE incident_id = 'legacy'"
        ).fetchone()[0] == "offline.operator"
