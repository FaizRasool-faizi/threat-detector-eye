import time

from fastapi.testclient import TestClient

from src.api.main import create_app
from src.incidents.incident_service import IncidentService
from src.storage.db_manager import DatabaseManager
from src.storage.models import IncidentRecord


def test_restart_preserves_incident_acknowledgement_and_evidence(tmp_path, sign_in_as_admin, monkeypatch):
    db_path = tmp_path / "pilot.sqlite"
    open_id, acknowledged_id = "restart-open", "restart-acknowledged"
    with TestClient(create_app(database=DatabaseManager(db_path=db_path))) as client:
        sign_in_as_admin(client)
        for incident_id in (open_id, acknowledged_id):
            IncidentService(db=client.app.state.database).create_or_update_incident(IncidentRecord(
                id=incident_id, camera_id="cam-01", event_type=incident_id,
                timestamp=time.time(), status="DETECTED", snapshot_path="outputs/snapshots/restart.jpg",
            ), camera_id="cam-01")
        assert client.post(
            f"/api/v1/incidents/{acknowledged_id}/verify",
            json={"operator_id": "request-body-value", "notes": "Reviewed camera evidence"},
        ).status_code == 200
        before = {
            incident_id: client.get(f"/api/v1/incidents/{incident_id}").json()
            for incident_id in (open_id, acknowledged_id)
        }
        audit_path = f"/api/v1/incidents/{acknowledged_id}/audits"
        before_audit = client.get(audit_path).json()
        assert before[open_id]["status"] == "DETECTED"
        assert before[acknowledged_id]["status"] == "VERIFIED"
        assert before[acknowledged_id]["snapshot_path"]
        assert before_audit[0]["operator_id"] == "test-admin"
        before_dispatches = client.get("/api/v1/agents/dispatches").json()

    reopened = DatabaseManager(db_path=db_path)
    attempted = []
    monkeypatch.setattr(reopened, "dispatch_all_incidents", lambda *args: attempted.append(args))
    with TestClient(create_app(database=reopened)) as client:
        sign_in_as_admin(client)
        for incident_id, original in before.items():
            assert client.get(f"/api/v1/incidents/{incident_id}").json() == original
        assert client.get(audit_path).json() == before_audit
        assert client.get("/api/v1/agents/dispatches").json() == before_dispatches
    assert not attempted
