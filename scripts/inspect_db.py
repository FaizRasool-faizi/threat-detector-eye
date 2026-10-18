import sys
from pathlib import Path
root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(root))

from src.storage.db_manager import DatabaseManager

db = DatabaseManager.get_instance()
cameras = db.list_cameras()
print(f"Total Cameras in Database: {len(cameras)}")
for c in cameras:
    print(f" -> ID: {c.id} | Name: {c.name} | Enabled: {c.is_enabled} | Stream: {c.stream_url}")

incidents = db.list_incidents(limit=10)
print(f"\nTotal Recent Incidents in Database: {len(incidents)}")
for inc in incidents:
    print(f" -> ID: {inc.id} | Status: {inc.status} | Severity: {inc.severity} | Snapshot: {inc.snapshot_path}")
