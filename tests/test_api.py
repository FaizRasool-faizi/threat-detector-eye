"""Comprehensive Unit and Integration Test Suite for FastAPI Server & WebSocket Gateway."""

from __future__ import annotations

import time
from fastapi.testclient import TestClient
import pytest

from src.api.main import create_app
from src.storage.db_manager import DatabaseManager
from src.storage.models import IncidentRecord


@pytest.fixture
def temp_db(tmp_path):
    """Create an isolated, temporary SQLite database for API testing."""
    db = DatabaseManager(db_path=tmp_path / "test_api.db")
    try:
        yield db
    finally:
        db.close()


@pytest.fixture
def client(temp_db, sign_in_as_admin):
    """FastAPI TestClient with isolated temporary database."""
    app = create_app(database=temp_db)
    with TestClient(app) as test_client:
        sign_in_as_admin(test_client)
        yield test_client


# =============================================================================
# 1. ROOT & SYSTEM HEALTH TESTS
# =============================================================================

def test_root_endpoint(client):
    res = client.get("/")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "OPERATIONAL"
    assert "version" in data
    assert data["api_prefix"] == "/api/v1"


def test_system_health_endpoint(client):
    res = client.get("/api/v1/analytics/health")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "OPERATIONAL"
    assert data["database_connected"] is True
    assert "gpu_available" in data


def test_analytics_metrics_endpoint(client):
    res = client.get("/api/v1/analytics/metrics")
    assert res.status_code == 200
    data = res.json()
    assert "total_incidents" in data
    assert "status_breakdown" in data
    assert "threat_breakdown" in data


# =============================================================================
# 2. CAMERA CRUD & CONTROL TESTS
# =============================================================================

def test_camera_crud_lifecycle(client):
    # 1. Register camera
    payload = {
        "id": "cam_gate_test",
        "name": "North Perimeter Gate",
        "stream_url": "test_stream_source.mp4",
        "location": "North Sector",
        "source_type": "file",
        "fps_target": 30.0,
        "is_enabled": True,
    }
    res = client.post("/api/v1/cameras", json=payload)
    assert res.status_code == 201
    data = res.json()
    assert data["id"] == "cam_gate_test"
    assert data["name"] == "North Perimeter Gate"

    # 2. List cameras
    res_list = client.get("/api/v1/cameras")
    assert res_list.status_code == 200
    cams = res_list.json()
    assert any(c["id"] == "cam_gate_test" for c in cams)

    # 3. Get single camera
    res_get = client.get("/api/v1/cameras/cam_gate_test")
    assert res_get.status_code == 200
    assert res_get.json()["location"] == "North Sector"

    # 4. Partial update
    res_patch = client.patch(
        "/api/v1/cameras/cam_gate_test",
        json={"name": "North Gate Upgraded", "fps_target": 25.0},
    )
    assert res_patch.status_code == 200
    assert res_patch.json()["name"] == "North Gate Upgraded"
    assert res_patch.json()["fps_target"] == 25.0

    # 5. Tamper check
    res_tamper = client.post("/api/v1/cameras/cam_gate_test/tamper-check")
    assert res_tamper.status_code == 200
    assert "tamper_type" in res_tamper.json()

    # 6. Delete camera
    res_del = client.delete("/api/v1/cameras/cam_gate_test")
    assert res_del.status_code == 200
    assert res_del.json()["deleted"] is True

    # 7. Verify 404
    res_404 = client.get("/api/v1/cameras/cam_gate_test")
    assert res_404.status_code == 404


def test_camera_connection_probe(client):
    client.post(
        "/api/v1/cameras",
        json={
            "id": "cam_probe_test",
            "name": "Probe Target",
            "stream_url": "invalid_rtsp_stream_for_testing",
            "source_type": "rtsp",
        },
    )
    res = client.post("/api/v1/cameras/cam_probe_test/probe?timeout_seconds=0.5")
    assert res.status_code == 200
    data = res.json()
    assert data["camera_id"] == "cam_probe_test"
    assert data["is_online"] is False


def test_probe_url_endpoint(client):
    res = client.post(
        "/api/v1/cameras/probe-url?timeout_seconds=0.5",
        json={"stream_url": "invalid_rtsp_stream_for_testing"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["is_online"] is False
    assert "source_url" in data


def test_cameras_health_summary(client):
    client.post(
        "/api/v1/cameras",
        json={
            "id": "cam_health_sum",
            "name": "Health Sum Cam",
            "stream_url": "recordings/input/sample_perimeter.mp4",
            "source_type": "file",
            "location": "East Fence Line",
        },
    )
    res = client.get("/api/v1/cameras/health-summary")
    assert res.status_code == 200
    data = res.json()
    assert "cameras" in data
    assert data["total"] >= 1
    assert any(c["id"] == "cam_health_sum" for c in data["cameras"])


# =============================================================================
# 3. ZONE & TRIPWIRE CRUD TESTS
# =============================================================================

def test_zone_crud_lifecycle(client):
    payload = {
        "id": "zone_sterile_north",
        "name": "North Sterile Buffer",
        "camera_id": None,
        "zone_type": "sterile_buffer",
        "security_level": "CRITICAL",
        "max_dwell_seconds": 0.0,
        "max_occupancy": 0,
        "polygon": [[0.1, 0.1], [0.9, 0.1], [0.9, 0.5], [0.1, 0.5]],
        "color": [0, 0, 255],
        "active": True,
    }
    # Create
    res = client.post("/api/v1/zones", json=payload)
    assert res.status_code == 201
    assert res.json()["id"] == "zone_sterile_north"

    # List
    res_list = client.get("/api/v1/zones")
    assert res_list.status_code == 200
    assert any(z["id"] == "zone_sterile_north" for z in res_list.json())

    # Get
    res_get = client.get("/api/v1/zones/zone_sterile_north")
    assert res_get.status_code == 200
    assert res_get.json()["security_level"] == "CRITICAL"

    # Delete
    res_del = client.delete("/api/v1/zones/zone_sterile_north")
    assert res_del.status_code == 200
    assert client.get("/api/v1/zones/zone_sterile_north").status_code == 404


def test_tripwire_crud_lifecycle(client):
    payload = {
        "id": "tripwire_fence_east",
        "name": "East Fence Sensor",
        "line_coordinates": [[0.05, 0.5], [0.95, 0.5]],
        "directional_vector": "INBOUND",
        "severity": "CRITICAL",
        "active": True,
    }
    # Create
    res = client.post("/api/v1/tripwires", json=payload)
    assert res.status_code == 201
    assert res.json()["id"] == "tripwire_fence_east"

    # List
    res_list = client.get("/api/v1/tripwires")
    assert res_list.status_code == 200
    assert any(t["id"] == "tripwire_fence_east" for t in res_list.json())

    # Delete
    res_del = client.delete("/api/v1/tripwires/tripwire_fence_east")
    assert res_del.status_code == 200
    assert client.get("/api/v1/tripwires/tripwire_fence_east").status_code == 404


# =============================================================================
# 4. INCIDENT LIFECYCLE & GUARD DISPATCH TESTS
# =============================================================================

def test_incident_lifecycle_api_workflow(client, temp_db):
    # Setup test incident
    inc = IncidentRecord(
        id="inc_api_01",
        event_type="fence_breach",
        timestamp=time.time(),
        camera_id="cam_gate_01",
        zone_id="zone_sterile",
        threat_level="P0",
        threat_score=95.0,
        object_class="person",
        track_id=7,
        confidence=0.96,
        status="DETECTED",
        details={"location": "East Sector Gate"},
    )
    temp_db.log_incident(inc)

    # 1. Get incident
    res_get = client.get("/api/v1/incidents/inc_api_01")
    assert res_get.status_code == 200
    assert res_get.json()["status"] == "DETECTED"
    assert res_get.json()["threat_level"] == "P0"

    # 2. Operator Verify
    res_verify = client.post(
        "/api/v1/incidents/inc_api_01/verify",
        json={"operator_id": "operator_tariq", "notes": "Confirmed visual breach"},
    )
    assert res_verify.status_code == 200
    assert res_verify.json()["status"] == "VERIFIED"

    # 3. Guard Dispatch
    res_dispatch = client.post(
        "/api/v1/incidents/inc_api_01/dispatch",
        json={
            "guard_callsign": "ALPHA-PATROL-1",
            "operator_id": "operator_tariq",
            "target_zone": "zone_sterile",
            "estimated_arrival_minutes": 1.5,
            "instructions": "Armed intruder; approach with caution",
        },
    )
    assert res_dispatch.status_code == 200
    assert res_dispatch.json()["status"] == "GUARD_DISPATCHED"

    # 4. Resolve Incident
    res_resolve = client.post(
        "/api/v1/incidents/inc_api_01/resolve",
        json={
            "operator_id": "operator_tariq",
            "summary": "Intruder apprehended by Alpha-Patrol-1",
            "actions_taken": ["Intruder detained", "Police notified"],
            "perimeter_status": "SECURED",
        },
    )
    assert res_resolve.status_code == 200
    assert res_resolve.json()["status"] == "RESOLVED"

    # 5. Check Audit Trail
    res_audits = client.get("/api/v1/incidents/inc_api_01/audits")
    assert res_audits.status_code == 200
    audits = res_audits.json()
    assert len(audits) == 3
    assert audits[0]["new_status"] == "VERIFIED"
    assert audits[1]["new_status"] == "GUARD_DISPATCHED"
    assert audits[2]["new_status"] == "RESOLVED"

    # 6. Reject invalid transition on terminal state
    res_invalid = client.post(
        "/api/v1/incidents/inc_api_01/dispatch",
        json={"guard_callsign": "UNIT-2", "operator_id": "op_test"},
    )
    assert res_invalid.status_code == 400
    assert "Invalid incident state transition" in res_invalid.json()["detail"]


def test_incident_false_alarm_api(client, temp_db):
    inc = IncidentRecord(
        id="inc_fa_api",
        event_type="motion",
        timestamp=time.time(),
        threat_level="P3",
        status="DETECTED",
    )
    temp_db.log_incident(inc)

    res = client.post(
        "/api/v1/incidents/inc_fa_api/false-alarm",
        json={
            "operator_id": "operator_salman",
            "reason": "ANIMAL_WILDLIFE",
            "notes": "Bird on wire",
        },
    )
    assert res.status_code == 200
    assert res.json()["status"] == "FALSE_ALARM"


# =============================================================================
# 5. STREAMING & WEBSOCKET TESTS
# =============================================================================

def test_camera_snapshot_and_mjpeg_endpoints(client):
    client.post(
        "/api/v1/cameras",
        json={
            "id": "cam_stream_test",
            "name": "Streaming Camera",
            "stream_url": "test_source",
        },
    )

    # 1. Snapshot JPEG test
    res_snap = client.get("/api/v1/streams/cam_stream_test/snapshot.jpg")
    assert res_snap.status_code == 200
    assert res_snap.headers["content-type"] == "image/jpeg"
    assert len(res_snap.content) > 100

    # 2. MJPEG stream headers test
    with client.stream("GET", "/api/v1/streams/cam_stream_test/live.mjpeg?max_frames=1") as stream_res:
        assert stream_res.status_code == 200
        assert "multipart/x-mixed-replace" in stream_res.headers["content-type"]
        chunk = next(stream_res.iter_bytes())
        assert b"--frame" in chunk


def test_websocket_telemetry_gateway(client):
    with client.websocket_connect("/api/v1/ws/telemetry") as ws:
        # Receive initial heartbeat
        data = ws.receive_json()
        assert data["type"] == "TELEMETRY_HEARTBEAT"
        assert "cameras" in data

        # Send ping
        ws.send_text("ping")
        resp = ws.receive_text()
        assert resp == "pong"


# =============================================================================
# 6. LATENCY BENCHMARK (< 20ms)
# =============================================================================

def test_rest_api_latency_benchmark(client):
    iterations = 50
    start = time.perf_counter()
    for _ in range(iterations):
        client.get("/api/v1/analytics/health")
    total_ms = (time.perf_counter() - start) * 1000.0
    avg_latency = total_ms / iterations

    print(f"\n[BENCHMARK] Average REST Endpoint Latency: {avg_latency:.2f} ms")
    assert avg_latency < 20.0, f"Average REST latency {avg_latency:.2f}ms exceeded 20ms limit"
