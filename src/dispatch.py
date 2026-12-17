"""Build local dispatch receipts for explicit operator actions."""

import time
from uuid import uuid4


def simulated_dispatch(
    *,
    operator_id: str,
    camera_id: str,
    channel: str,
    callsign: str,
    incident_id: str | None = None,
    team_id: str = "",
    officer: str = "",
    threat_level: str = "",
    threat_class: str = "RESTRICTED_ZONE",
    track_id: int = 0,
    message: str = "",
) -> dict:
    timestamp = time.time()
    dispatch_id = "DSP-" + uuid4().hex
    tones = {
        "WEAPON": "WEAPON_WARBLE",
        "VEHICLE": "VEHICLE_KLAXON",
        "OBJECT": "OBJECT_SONAR",
    }
    return {
        "dispatch_id": dispatch_id,
        "incident_id": incident_id,
        "operator_id": operator_id,
        "timestamp": timestamp,
        "iso_time": time.strftime("%H:%M:%S Zulu", time.gmtime(timestamp)),
        "camera_id": camera_id,
        "sector": camera_id.upper(),
        "threat_level": threat_level,
        "threat_class": threat_class,
        "target_track_id": track_id,
        "recipient_team_id": team_id,
        "recipient_callsign": callsign,
        "recipient_officer": officer,
        "radio_channel": channel or "Local simulation",
        "radio_transmission_text": "Simulated dispatch. " + (
            message or f"Local receipt recorded for {callsign} in {camera_id}."
        ),
        "siren_tone": tones.get(threat_class, "RESTRICTED_WAIL"),
        "status": "SIMULATED",
        "delivery_mode": "simulation",
        "receipt": "local:" + dispatch_id,
        "acknowledged": False,
    }
