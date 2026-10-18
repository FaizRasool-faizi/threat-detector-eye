"""Unit and Integration Tests for Forensic Investigation & Evidence Dossier Workspace (Task 16)."""

from __future__ import annotations

import json
from pathlib import Path
import time
from typing import Generator
import pytest

from src.analytics.dossier_generator import ForensicDossierGenerator
from src.incidents.incident_service import IncidentService
from src.storage.db_manager import DatabaseManager
from src.storage.models import IncidentRecord, IncidentAuditLog


@pytest.fixture
def temp_investigation_db(tmp_path: Path) -> Generator[DatabaseManager, None, None]:
    """Provide an isolated temporary database pre-seeded with forensic test records."""
    db = DatabaseManager(db_path=tmp_path / "investigation.db")
    
    # Pre-seed 30 incident records spanning different parameters
    base_time = 1700000000.0  # reference epoch
    threats = ["P0", "P1", "P2", "P3", "P4"]
    statuses = ["DETECTED", "VERIFIED", "GUARD_DISPATCHED", "RESOLVED", "FALSE_ALARM"]
    classes = ["person", "vehicle", "animal"]
    
    for i in range(30):
        inc = IncidentRecord(
            id=f"inc_forensic_{i:03d}",
            event_type="fence_breach" if i % 2 == 0 else "zone_loiter",
            timestamp=base_time + (i * 60),  # spaced by 1 minute
            camera_id=f"cam_{(i % 4) + 1:02d}",
            zone_id=f"zone_{(i % 3) + 1:02d}",
            tripwire_id=f"tripwire_{(i % 2) + 1:02d}",
            threat_level=threats[i % len(threats)],
            threat_score=float(80 + (i % 20)),
            object_class=classes[i % len(classes)],
            track_id=100 + i,
            confidence=0.92,
            status=statuses[i % len(statuses)],
            snapshot_path=f"data/evidence/snapshots/inc_{i:03d}.jpg",
            thumbnail_path="",
            video_clip_path=f"data/evidence/clips/inc_{i:03d}.mp4",
            details={
                "notes": f"Suspicious activity observed near sector {i % 4}",
                "velocity_kmh": 6.5 + (i * 0.2),
                "fence_proximity_meters": 1.2 + (i * 0.1),
                "dwell_time_seconds": 12.0 + i,
                "heading_degrees": (i * 30) % 360,
                "trajectory": [[0.1 * j, 0.2 * j] for j in range(5)],
            },
        )
        db.log_incident(inc)
        
    yield db
    db.close()


@pytest.fixture
def investigation_service(temp_investigation_db: DatabaseManager) -> IncidentService:
    return IncidentService(db=temp_investigation_db)


# =============================================================================
# 1. FORENSIC SEARCH ENGINE & SUB-50MS BENCHMARK TESTS
# =============================================================================

def test_forensic_search_latency_under_50ms(investigation_service: IncidentService):
    """Verify multi-parameter forensic search executes strictly under 50ms."""
    t_start = time.perf_counter()
    results = investigation_service.search_incidents(
        camera_id="cam_01",
        threat_level="P0",
        limit=50,
    )
    latency_ms = (time.perf_counter() - t_start) * 1000
    
    assert latency_ms < 50.0, f"Search latency {latency_ms:.2f}ms exceeded 50ms SLA"
    assert isinstance(results, list)
    for r in results:
        assert r.camera_id == "cam_01"
        assert r.threat_level == "P0"


def test_forensic_search_multi_filtering(investigation_service: IncidentService):
    """Verify precise multi-parameter query filtering."""
    # Filter by status
    res_status = investigation_service.search_incidents(status="GUARD_DISPATCHED")
    assert len(res_status) > 0
    assert all(r.status == "GUARD_DISPATCHED" for r in res_status)

    # Filter by object class
    res_class = investigation_service.search_incidents(object_class="person")
    assert len(res_class) > 0
    assert all(r.object_class == "person" for r in res_class)

    # Keyword search across details/notes
    res_kw = investigation_service.search_incidents(query="sector 1")
    assert len(res_kw) > 0
    for r in res_kw:
        assert "sector 1" in str(r.details).lower() or "sector 1" in r.id.lower()


def test_forensic_search_pagination_and_counting(investigation_service: IncidentService):
    """Verify limit, offset, and total count synchronization."""
    total = investigation_service.count_search_incidents(object_class="person")
    assert total > 0
    
    page1 = investigation_service.search_incidents(object_class="person", limit=5, offset=0)
    page2 = investigation_service.search_incidents(object_class="person", limit=5, offset=5)
    
    assert len(page1) <= 5
    assert len(page2) <= 5
    if len(page1) == 5 and len(page2) > 0:
        assert page1[0].id != page2[0].id


# =============================================================================
# 2. CRYPTOGRAPHIC CHAIN OF CUSTODY & INTEGRITY TESTS
# =============================================================================

def test_sha256_checksum_calculation(tmp_path: Path):
    """Verify tamper-evident SHA-256 checksum computation."""
    data = b"forensic-perimeter-breach-evidence"
    expected = "f84389500893cb2c345da2129e9643b290e701a9c0120a66ab248c878e9c551b"
    computed = ForensicDossierGenerator.calculate_sha256(data)
    assert computed == expected

    f_path = tmp_path / "evidence.txt"
    f_path.write_bytes(data)
    assert ForensicDossierGenerator.calculate_sha256(f_path) == expected


def test_dossier_chain_of_custody_tamper_evidence():
    """Verify root chain of custody hash detects any field or evidence mutation."""
    inc = IncidentRecord(
        id="inc_custody_01",
        event_type="fence_breach",
        timestamp=1700000000.0,
        camera_id="cam_01",
        zone_id="zone_sterile",
        threat_level="P0",
        threat_score=98.0,
        object_class="person",
        track_id=42,
        confidence=0.97,
        status="DETECTED",
        snapshot_path="",
        video_clip_path="",
        details={},
    )
    
    dossier1 = ForensicDossierGenerator.build_dossier_data(inc)
    hash1 = dossier1["integrity"]["chain_of_custody_hash"]
    assert hash1 is not None and len(hash1) == 64

    # Mutate threat level -> hash must change
    inc_mutated = IncidentRecord(
        id="inc_custody_01",
        event_type="fence_breach",
        timestamp=1700000000.0,
        camera_id="cam_01",
        zone_id="zone_sterile",
        threat_level="P1",  # altered
        threat_score=98.0,
        object_class="person",
        track_id=42,
        confidence=0.97,
        status="DETECTED",
        snapshot_path="",
        video_clip_path="",
        details={},
    )
    dossier2 = ForensicDossierGenerator.build_dossier_data(inc_mutated)
    hash2 = dossier2["integrity"]["chain_of_custody_hash"]
    
    assert hash1 != hash2, "Tampering failed to trigger hash mismatch"


# =============================================================================
# 3. INTRUDER TRAJECTORY & HTML DOSSIER GENERATION TESTS
# =============================================================================

def test_trajectory_svg_rendering():
    """Verify SVG intruder route mapping generator."""
    # Valid trajectory
    traj = [[10.0, 20.0], [25.0, 35.0], [50.0, 80.0]]
    svg = ForensicDossierGenerator.render_trajectory_svg(traj, width=400, height=200)
    assert "<svg" in svg
    assert "START" in svg
    assert "BREACH" in svg
    assert "polyline" in svg

    # Empty trajectory fallback
    empty_svg = ForensicDossierGenerator.render_trajectory_svg([])
    assert "<svg" in empty_svg
    assert "No trajectory path recorded" in empty_svg


def test_html_forensic_dossier_generation():
    """Verify standalone, court-admissible HTML dossier structure and styling."""
    inc = IncidentRecord(
        id="inc_court_999",
        event_type="fence_breach",
        timestamp=1700001234.0,
        camera_id="cam_thermal_02",
        zone_id="zone_perimeter_north",
        tripwire_id="tripwire_outer_fence",
        threat_level="P0",
        threat_score=99.5,
        object_class="person",
        track_id=88,
        confidence=0.99,
        status="RESOLVED",
        snapshot_path="",
        video_clip_path="",
        details={
            "velocity_kmh": 8.4,
            "fence_proximity_meters": 0.4,
            "dwell_time_seconds": 15.0,
            "heading_degrees": 135.0,
            "trajectory": [[0, 0], [10, 20], [30, 40]],
        },
    )
    audits = [
        IncidentAuditLog(
            id=1,
            incident_id=inc.id,
            operator_id="operator_farooq",
            previous_status="DETECTED",
            new_status="VERIFIED",
            notes="Confirmed physical breach on camera 02",
            timestamp="2026-09-30 08:00:00",
        ),
        IncidentAuditLog(
            id=2,
            incident_id=inc.id,
            operator_id="operator_farooq",
            previous_status="VERIFIED",
            new_status="GUARD_DISPATCHED",
            notes="Dispatched ALPHA-1 to North Sector",
            timestamp="2026-09-30 08:01:15",
        ),
    ]

    dossier = ForensicDossierGenerator.build_dossier_data(inc, audits)
    html = ForensicDossierGenerator.generate_html_report(dossier, standalone=True)

    assert "<!DOCTYPE html>" in html
    assert "inc_court_999" in html
    assert "DIGITAL CHAIN OF CUSTODY" in html
    assert dossier["integrity"]["chain_of_custody_hash"] in html
    assert "cam_thermal_02" in html
    assert "operator_farooq" in html
    assert "Dispatched ALPHA-1" in html
    assert "Approach Velocity" in html or "8.4" in html


# =============================================================================
# 4. FASTAPI INVESTIGATION & DOSSIER ENDPOINTS
# =============================================================================

def test_api_incident_search_endpoint(
    monkeypatch, temp_investigation_db: DatabaseManager, started_api_client_factory
):
    """Verify GET /api/v1/incidents/search endpoint with pagination and filters."""
    # Monkeypatch db_manager in router to use temp_investigation_db
    from src.api.routers import incidents as router_module
    test_svc = IncidentService(db=temp_investigation_db)
    monkeypatch.setattr(router_module, "incident_service", test_svc)

    client = started_api_client_factory(temp_investigation_db)
    
    # 1. Search with threat_level filter
    res = client.get("/api/v1/incidents/search?threat_level=P0&limit=10")
    assert res.status_code == 200
    data = res.json()
    assert "total" in data
    assert "items" in data
    assert data["limit"] == 10
    assert len(data["items"]) <= 10
    for item in data["items"]:
        assert item["threat_level"] == "P0"

    # 2. Search with keyword
    res_kw = client.get("/api/v1/incidents/search?query=inc_forensic_001")
    assert res_kw.status_code == 200
    kw_data = res_kw.json()
    assert any(i["id"] == "inc_forensic_001" for i in kw_data["items"])


def test_api_incident_dossier_endpoints(
    monkeypatch, temp_investigation_db: DatabaseManager, started_api_client_factory
):
    """Verify GET /api/v1/incidents/{id}/dossier and /dossier/html endpoints."""
    from src.api.routers import incidents as router_module
    test_svc = IncidentService(db=temp_investigation_db)
    monkeypatch.setattr(router_module, "incident_service", test_svc)

    client = started_api_client_factory(temp_investigation_db)

    # 1. JSON Dossier Endpoint
    res_dossier = client.get("/api/v1/incidents/inc_forensic_000/dossier")
    assert res_dossier.status_code == 200
    d_json = res_dossier.json()
    assert d_json["dossier_id"] == "DOSSIER-inc_forensic_000"
    assert "integrity" in d_json
    assert "chain_of_custody_hash" in d_json["integrity"]
    assert d_json["incident"]["id"] == "inc_forensic_000"

    # 2. HTML Dossier Endpoint
    res_html = client.get("/api/v1/incidents/inc_forensic_000/dossier/html")
    assert res_html.status_code == 200
    assert "text/html" in res_html.headers.get("content-type", "")
    assert "<!DOCTYPE html>" in res_html.text
    assert "inc_forensic_000" in res_html.text

    # 3. 404 on nonexistent incident
    res_404_json = client.get("/api/v1/incidents/nonexistent_id/dossier")
    assert res_404_json.status_code == 404

    res_404_html = client.get("/api/v1/incidents/nonexistent_id/dossier/html")
    assert res_404_html.status_code == 404


def test_render_investigation_workspace_component(isolated_test_db: DatabaseManager):
    """Verify render_investigation_workspace initializes and renders without exception."""
    from dashboard.components.investigation_workspace import render_investigation_workspace
    from dashboard.services.dashboard_state import DashboardState

    state = DashboardState()
    service = IncidentService(db=isolated_test_db)
    # Execute component rendering against clean DashboardState
    render_investigation_workspace(state, incident_service=service)
