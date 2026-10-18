"""
Test Tactical SOC Agent & Autonomous Wireless Comms Dispatch Engine
"""
import pytest
from src.agents.tactical_soc_agent import (
    TacticalSOCAgent,
    DutyTeam,
    WirelessDispatchRecord,
    AfterActionReport,
)


def test_agent_initialization():
    agent = TacticalSOCAgent()
    assert agent.name == "GUARDIAN-7"
    roster = agent.get_duty_roster()
    assert len(roster) >= 3
    assert any(t["team_id"] == "UNIT-ALPHA" for t in roster)
    assert any(t["team_id"] == "UNIT-BRAVO" for t in roster)
    assert any(t["team_id"] == "UNIT-DELTA-AIR" for t in roster)


def test_manual_dispatch():
    agent = TacticalSOCAgent()
    dispatch = agent.manual_dispatch(
        camera_id="cam-01",
        threat_class="WEAPON",
        severity="P0",
        notes="Field Drill Test",
    )
    assert dispatch is not None
    assert dispatch.sector == "CAM-01"
    assert dispatch.threat_class == "WEAPON"
    assert "TRANSMISSION" in dispatch.radio_transmission_text or "TACTICAL" in dispatch.radio_transmission_text
    assert dispatch.recipient_callsign != ""

    # Team roster should be updated to RESPONDING
    roster = agent.get_duty_roster()
    dispatched_team = next(t for t in roster if t["team_id"] == dispatch.recipient_team_id)
    assert dispatched_team["status"] == "RESPONDING"


def test_guard_debrief_and_aar_generation():
    agent = TacticalSOCAgent()
    dispatch = agent.manual_dispatch(
        camera_id="cam-02",
        threat_class="BREACH",
        severity="P1",
    )
    assert dispatch is not None

    aar = agent.submit_guard_debrief(
        dispatch_id=dispatch.dispatch_id,
        officer_name="Sgt. Tariq Khan",
        resolution="TARGET_APPREHENDED",
        action_taken="Apprehended intruder at gate boundary. Suspect secured in holding.",
        guard_notes="Zero perimeter damage.",
    )
    assert aar is not None
    assert aar.dispatch_id == dispatch.dispatch_id
    assert aar.resolution == "TARGET_APPREHENDED"
    assert len(aar.audit_hash) >= 8
    assert aar.lead_officer == "Sgt. Tariq Khan"

    # Team should be back to ON_PATROL
    roster = agent.get_duty_roster()
    dispatched_team = next(t for t in roster if t["team_id"] == dispatch.recipient_team_id)
    assert dispatched_team["status"] == "ON_PATROL"


def test_agents_api_endpoints(isolated_api_client):
    client = isolated_api_client

    # 1. Fetch duty roster
    resp = client.get("/api/v1/agents/teams")
    assert resp.status_code == 200
    teams = resp.json()
    assert isinstance(teams, list)
    assert len(teams) >= 3

    # 2. Trigger manual dispatch
    payload = {
        "camera_id": "cam-03",
        "threat_class": "INTRUDER",
        "severity": "P0",
        "notes": "FastAPI Agent Router Integration Test",
    }
    resp = client.post("/api/v1/agents/dispatch/manual", json=payload)
    assert resp.status_code == 200
    data = resp.json()
    assert "record" in data
    dispatch = data["record"]
    assert dispatch["camera_id"] == "cam-03"
    assert "dispatch_id" in dispatch
    dispatch_id = dispatch["dispatch_id"]

    # 3. Fetch dispatches
    resp = client.get("/api/v1/agents/dispatches")
    assert resp.status_code == 200
    dispatches = resp.json()
    assert any(d["dispatch_id"] == dispatch_id for d in dispatches)

    # 4. Submit debrief
    debrief_payload = {
        "dispatch_id": dispatch_id,
        "officer_name": "Lt. Rashid",
        "resolution": "FALSE_ALARM_VERIFIED",
        "action_taken": "Investigated sector. Cleared wildlife trigger.",
        "guard_notes": "All clear.",
    }
    resp = client.post("/api/v1/agents/debrief", json=debrief_payload)
    assert resp.status_code == 200
    debrief_res = resp.json()
    assert "report" in debrief_res
    aar = debrief_res["report"]
    assert aar["resolution"] == "FALSE_ALARM_VERIFIED"
    assert aar["dispatch_id"] == dispatch_id

    # 5. Fetch AAR reports
    resp = client.get("/api/v1/agents/reports")
    assert resp.status_code == 200
    reports = resp.json()
    assert any(r["dispatch_id"] == dispatch_id for r in reports)
