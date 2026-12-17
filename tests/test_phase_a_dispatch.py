import time

from fastapi.testclient import TestClient

from src.api.main import create_app
from src.incidents.incident_service import IncidentService
from src.storage.db_manager import DatabaseManager
from src.storage.models import IncidentRecord


def test_dispatch_receipts_and_debrief_persist_after_restart(tmp_path, sign_in_as_admin):
    database_path = tmp_path / "dispatches.sqlite"
    incident_id = "dispatch-case"
    database = DatabaseManager(db_path=database_path)
    with TestClient(create_app(database=database)) as client:
        sign_in_as_admin(client)
        IncidentService(db=database).create_or_update_incident(IncidentRecord(
            id=incident_id, camera_id="cam-01", event_type="ZONE_INTRUSION",
            timestamp=time.time(), status="DETECTED",
        ), camera_id="cam-01")
        assert client.get("/api/v1/agents/dispatches").json() == []
        dispatch_path = f"/api/v1/incidents/{incident_id}/dispatch"
        body = {"operator_id": "untrusted-user", "guard_callsign": "TEAM-1", "contact_channel": "lab"}
        first = client.post(dispatch_path, json=body)
        assert first.status_code == 200, first.text
        record = first.json()["details"]["dispatch_record"]
        assert record["operator_id"] == "test-admin"
        assert record["status"] == "SIMULATED"
        assert record["radio_channel"] == "lab"
        assert record["receipt"].startswith("local:")
        assert record["timestamp"] > 0
        assert client.post(dispatch_path, json=body).status_code == 200
        assert client.get("/api/v1/agents/dispatches").json() == [record]
        drill = client.post("/api/v1/agents/dispatch-manual", json={"camera_id": "cam-01"})
        assert drill.status_code == 200, drill.text
        assert drill.json()["status"] == "DISPATCH_SIMULATED"
        assert drill.json()["record"]["receipt"] != record["receipt"]

    with TestClient(create_app(database=DatabaseManager(db_path=database_path))) as client:
        sign_in_as_admin(client)
        records = client.get("/api/v1/agents/dispatches").json()
        assert len(records) == 2
        assert records[1] == record
        result = client.post("/api/v1/agents/debrief", json={
            "dispatch_id": record["dispatch_id"], "incident_id": incident_id,
            "guard_notes": "Local exercise reviewed", "action_taken": "Checked recording",
        })
        assert result.status_code == 200, result.text
        assert result.json()["report"]["delivery_mode"] == "simulation"

    with TestClient(create_app(database=DatabaseManager(db_path=database_path))) as client:
        sign_in_as_admin(client)
        recorded = client.get("/api/v1/agents/dispatches").json()[1]
        assert recorded["acknowledged"] is True
        assert recorded["acknowledged_by"] == "test-admin"
        assert recorded["receipt"] == record["receipt"]
        assert client.get(f"/api/v1/incidents/{incident_id}").json()["status"] == "RESOLVED"
        assert client.get("/api/v1/agents/reports").json() == [result.json()["report"]]
