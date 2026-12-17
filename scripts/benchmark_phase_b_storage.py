"""Compare schema v1 and v2 plans and timings on the same synthetic rows."""

import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3
from statistics import median, quantiles
import sys
import tempfile
from time import perf_counter_ns

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.storage.db_manager import DatabaseManager
from src.storage.migrations import _bootstrap
from tests.fixtures.phase_b.seed_incidents import seed_incidents

QUERIES = {
    "recent_forensic_search": ("SELECT * FROM incidents ORDER BY timestamp DESC LIMIT 100 OFFSET 0", ()),
    "camera_and_status_search": (
        """SELECT * FROM incidents WHERE camera_id = ? AND status = ?
           ORDER BY timestamp DESC LIMIT 100 OFFSET 0""",
        ("camera-2", "VERIFIED"),
    ),
    "status_list": ("SELECT * FROM incidents WHERE status = ? ORDER BY created_at DESC LIMIT 100 OFFSET 0",
                    ("DETECTED",)),
}


def measure(path: Path, iterations: int) -> tuple[dict, dict]:
    report, results = {}, {}
    with closing(sqlite3.connect(path)) as connection:
        for name, (query, params) in QUERIES.items():
            plan = [row[3] for row in connection.execute("EXPLAIN QUERY PLAN " + query, params)]
            results[name] = connection.execute(query, params).fetchall()
            for _ in range(5):
                connection.execute(query, params).fetchall()
            samples = []
            for _ in range(iterations):
                start = perf_counter_ns()
                connection.execute(query, params).fetchall()
                samples.append((perf_counter_ns() - start) / 1_000_000)
            report[name] = {
                "plan": plan, "rows_returned": len(results[name]), "p50_ms": round(median(samples), 4),
                "p95_ms": round(quantiles(samples, n=100, method="inclusive")[94], 4),
            }
    return report, results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rows", type=int, default=40000)
    parser.add_argument("--iterations", type=int, default=150)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.rows < 3200 or args.iterations < 2:
        parser.error("At least 3200 rows and two iterations are required")

    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "perf.sqlite"
        with closing(sqlite3.connect(path)) as connection:
            connection.execute("PRAGMA foreign_keys = ON")
            with connection:
                _bootstrap(connection, ROOT / "src/storage/schema.sql")
                connection.execute("PRAGMA user_version = 1")
                seed_incidents(connection, args.rows)
            connection.execute("PRAGMA journal_mode = WAL")
        before, expected = measure(path, args.iterations)
        DatabaseManager(path)
        after, actual = measure(path, args.iterations)
        assert actual == expected, "Index migration changed the benchmark query results"

    output = json.dumps({
        "sqlite_version": sqlite3.sqlite_version, "synthetic_rows": args.rows,
        "iterations_per_query_per_version": args.iterations, "results_match": True,
        "schema_v1": before, "schema_v2": after,
    }, indent=2)
    if args.output:
        args.output.write_text(output + "\n", encoding="utf-8")
    print(output)


if __name__ == "__main__":
    main()
