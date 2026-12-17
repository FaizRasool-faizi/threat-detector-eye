"""Deterministic forensic-search fixture shared by the benchmark and tests."""

from datetime import datetime, timedelta, timezone
import sqlite3


def seed_incidents(connection: sqlite3.Connection, count: int) -> None:
    start = datetime(2025, 1, 1, tzinfo=timezone.utc)
    statuses = ("DETECTED", "VERIFIED", "GUARD_DISPATCHED", "RESOLVED")
    camera_ids = tuple(f"camera-{index}" for index in range(8))
    connection.executemany(
        "INSERT INTO cameras (id, name, stream_url, is_enabled) VALUES (?, ?, '', 0)",
        ((camera_id, f"Fixture {camera_id}") for camera_id in camera_ids),
    )
    connection.executemany(
        """INSERT INTO incidents (id, camera_id, status, event_type, timestamp, created_at)
           VALUES (?, ?, ?, 'SYNTHETIC_ENTRY', ?, ?)""",
        (
            (
                f"fixture-{index:08d}",
                camera_ids[index % len(camera_ids)],
                statuses[(index // len(camera_ids)) % len(statuses)],
                start.timestamp() + index,
                (start + timedelta(seconds=index)).isoformat(),
            )
            for index in range(count)
        ),
    )
