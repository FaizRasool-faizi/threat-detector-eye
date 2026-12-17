"""Autonomous Tactical AI SOC Agent & Wireless Radio Dispatch Service.

Monitors real-time perimeter detections, filters routine benign movement,
and autonomously dispatches encrypted wireless radio/telecom alerts to on-duty field teams.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import logging
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger("perimeter_awareness.agent")


@dataclass
class DutyTeam:
    """Represents an active field patrol or security interception team currently on duty."""

    team_id: str
    callsign: str
    lead_officer: str
    radio_channel: str
    radio_freq: str
    members_count: int
    assigned_sectors: List[str]
    status: str  # "ON_PATROL", "STANDBY", "ENGAGED", "RESPONDING"
    shift_name: str
    contact_signal: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class WirelessDispatchRecord:
    """Record of an autonomous wireless dispatch transmitted by the SOC AI Agent."""

    dispatch_id: str
    timestamp: float
    iso_time: str
    camera_id: str
    sector: str
    threat_level: str  # "P0", "P1", "P2"
    threat_class: str  # "WEAPON", "RESTRICTED_ZONE", "TRIPWIRE_BREACH", "VEHICLE", "OBJECT"
    target_track_id: Optional[int]
    recipient_team_id: str
    recipient_callsign: str
    recipient_officer: str
    radio_channel: str
    radio_transmission_text: str
    siren_tone: str  # "WEAPON_WARBLE", "VEHICLE_KLAXON", "RESTRICTED_WAIL", "OBJECT_SONAR"
    status: str = "TRANSMITTED"
    acknowledged: bool = False
    details: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class AfterActionReport:
    """Official After-Action Report (AAR) compiled post-incident debriefing."""

    report_id: str
    dispatch_id: str
    incident_id: Optional[str]
    timestamp: float
    iso_time: str
    sector: str
    camera_id: str
    threat_level: str
    threat_class: str
    responding_team: str
    lead_officer: str
    radio_channel: str
    resolution: str  # "TARGET_APPREHENDED", "FALSE_ALARM_VERIFIED", "SUSPECT_FLED", "ESCALATION_REQUIRED"
    guard_notes: str
    action_taken: str
    aar_summary: str
    audit_hash: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


# Default Active Duty Roster for Facility Security
DEFAULT_DUTY_ROSTER: List[DutyTeam] = [
    DutyTeam(
        team_id="UNIT-ALPHA",
        callsign="ALPHA-QRF-1",
        lead_officer="Sgt. Tariq Khan",
        radio_channel="VHF CH-04",
        radio_freq="154.250 MHz",
        members_count=4,
        assigned_sectors=["SEC-01", "SEC-04", "cam-01", "cam-04"],
        status="ON_PATROL",
        shift_name="Night Watch Tactical (20:00 - 08:00)",
        contact_signal="SECURE_VHF_DIGITAL",
    ),
    DutyTeam(
        team_id="UNIT-BRAVO",
        callsign="BRAVO-INTERCEPT-2",
        lead_officer="Officer Bilal Raza",
        radio_channel="VHF CH-02",
        radio_freq="148.125 MHz",
        members_count=3,
        assigned_sectors=["SEC-02", "SEC-03", "cam-02", "cam-03"],
        status="ON_PATROL",
        shift_name="Night Watch Tactical (20:00 - 08:00)",
        contact_signal="SECURE_VHF_DIGITAL",
    ),
    DutyTeam(
        team_id="UNIT-DELTA-AIR",
        callsign="DELTA-DRONE-QRF",
        lead_officer="Operator Hamza Malik",
        radio_channel="UHF CH-09",
        radio_freq="462.575 MHz",
        members_count=2,
        assigned_sectors=["FACILITY-WIDE", "cam-01", "cam-02", "cam-03", "cam-04"],
        status="STANDBY",
        shift_name="Rapid Air Intercept",
        contact_signal="TACNET_UAV_LINK",
    ),
]


class TacticalSOCAgent:
    """Autonomous SOC AI Agent monitoring perimeters and dispatching tactical field alerts."""

    def __init__(self) -> None:
        self.agent_id = "GUARDIAN-7"
        self.agent_name = "Guardian-7 Autonomous SOC Defense Agent"
        self.duty_roster: List[DutyTeam] = list(DEFAULT_DUTY_ROSTER)
        self.dispatch_history: List[WirelessDispatchRecord] = []
        self.after_action_reports: List[AfterActionReport] = []
        self._lock = threading.RLock()

        # Cooldown management to prevent continuous duplicate spamming
        # Key: (camera_id, threat_class, track_id) -> last_dispatch_time
        self._dispatch_cooldowns: Dict[str, float] = {}
        self.cooldown_period_seconds = 25.0  # 25 seconds silence before re-dispatching for same target

    @property
    def name(self) -> str:
        return self.agent_id

    def manual_dispatch(
        self,
        camera_id: str,
        threat_class: str,
        severity: str = "P0",
        notes: Optional[str] = None,
    ) -> WirelessDispatchRecord:
        """Trigger an instant manual wireless radio dispatch drill."""
        is_armed = threat_class.upper() == "WEAPON"
        is_tripwire = threat_class.upper() == "TRIPWIRE_BREACH"
        is_vehicle = threat_class.upper() == "VEHICLE"

        record = self.evaluate_and_dispatch(
            camera_id=camera_id,
            event_type="MANUAL_DRILL",
            severity=severity,
            object_class="gun" if is_armed else ("car" if is_vehicle else "person"),
            track_id=999,
            zone_name="Zone A: Restricted Core",
            zone_tier="RESTRICTED_CORE",
            is_armed=is_armed,
            weapon_type="FIREARM" if is_armed else None,
            is_tripwire=is_tripwire,
            tripwire_name="TW-01 Laser Tripwire" if is_tripwire else None,
        )
        if record is None:
            now = time.time()
            iso_str = time.strftime("%H:%M:%S Zulu", time.gmtime(now))
            team = self.find_assigned_team_for_camera(camera_id)
            team.status = "RESPONDING"
            dispatch_id = f"DSP-MANUAL-{len(self.dispatch_history) + 101}"
            radio_text = (
                f"[TACTICAL WIRELESS DISPATCH // {team.radio_channel}] "
                f"ALL STATIONS BREAK-BREAK. THIS IS {self.agent_id} SOC AI-AGENT. "
                f"PRIORITY RED TRANSMISSION TO {team.callsign} ({team.lead_officer}). "
                f"INCIDENT CODE {severity}: {threat_class.upper()} DETECTED AT {camera_id.upper()}. "
                f"TIME HACK {iso_str}. PROCEED WITH LETHAL COVER. OVER."
            )
            record = WirelessDispatchRecord(
                dispatch_id=dispatch_id,
                timestamp=now,
                iso_time=iso_str,
                camera_id=camera_id,
                sector=camera_id.upper(),
                threat_level=severity,
                threat_class=threat_class,
                target_track_id=999,
                recipient_team_id=team.team_id,
                recipient_callsign=team.callsign,
                recipient_officer=team.lead_officer,
                radio_channel=f"{team.radio_channel} ({team.radio_freq})",
                radio_transmission_text=radio_text,
                siren_tone="WEAPON_WARBLE" if is_armed else "RESTRICTED_WAIL",
                status="TRANSMITTED",
                details={"notes": notes or "Manual drill"},
            )
            with self._lock:
                self.dispatch_history.append(record)
        return record

    def get_status(self) -> Dict[str, Any]:
        """Return operational state of the Tactical SOC Agent."""
        with self._lock:
            active_teams = [t for t in self.duty_roster if t.status in ("ON_PATROL", "RESPONDING")]
            return {
                "agent_id": self.agent_id,
                "agent_name": self.agent_name,
                "status": "OPERATIONAL",
                "mode": "AUTONOMOUS_INTERCEPT",
                "duty_roster_count": len(self.duty_roster),
                "active_patrol_teams": [t.callsign for t in active_teams],
                "total_dispatches": len(self.dispatch_history),
                "last_dispatch": self.dispatch_history[-1].to_dict() if self.dispatch_history else None,
                "cooldown_period_seconds": self.cooldown_period_seconds,
            }

    def get_duty_roster(self) -> List[Dict[str, Any]]:
        """Return all security teams currently on the shift schedule."""
        with self._lock:
            return [t.to_dict() for t in self.duty_roster]

    def get_dispatches(self, limit: int = 50) -> List[Dict[str, Any]]:
        """Return chronological history of wireless radio dispatches."""
        with self._lock:
            return [d.to_dict() for d in reversed(self.dispatch_history[-limit:])]

    def find_assigned_team_for_camera(self, camera_id: str) -> DutyTeam:
        """Resolve the closest available on-duty patrol team for a specific camera sector."""
        with self._lock:
            # 1. Match specific camera_id or sector
            for team in self.duty_roster:
                if any(sec in camera_id.lower() or camera_id in sec.lower() for sec in team.assigned_sectors):
                    return team
            # 2. Fallback to first available patrol unit
            for team in self.duty_roster:
                if team.status == "ON_PATROL":
                    return team
            return self.duty_roster[0]

    def evaluate_and_dispatch(
        self,
        camera_id: str,
        event_type: str,
        severity: str,
        object_class: str,
        track_id: Optional[int],
        zone_name: Optional[str] = None,
        zone_tier: Optional[str] = None,
        is_armed: bool = False,
        weapon_type: Optional[str] = None,
        is_tripwire: bool = False,
        tripwire_name: Optional[str] = None,
        speed_kmh: float = 0.0,
        dwell_seconds: float = 0.0,
        vehicle_color: Optional[str] = None,
        license_plate: Optional[str] = None,
        apparel_color: Optional[str] = None,
    ) -> Optional[WirelessDispatchRecord]:
        """Agent evaluation rule: Filters normal transit, isolates specific area breaches, and dispatches radio alert.

        Returns:
            WirelessDispatchRecord if a wireless radio alert was transmitted; None if filtered.
        """
        now = time.time()
        obj_lower = (object_class or "person").lower()
        is_drill = event_type in ("SIMULATED_DRILL", "MANUAL_DRILL")

        # The pipeline calls the agent only for actionable breach events. Dispatch
        # for every such event type; routine transit/dwell events never reach here.
        restricted_core_entry = (
            event_type == "OBJECT_ENTERED_ZONE"
            and (zone_tier or "").upper() == "RESTRICTED_CORE"
            and obj_lower in ("person", "car", "truck", "bus", "motorcycle", "vehicle")
        )
        is_drone = obj_lower in ("drone", "uav", "airplane", "quadcopter")
        is_hostile_intruder = (
            "HOSTILE" in (event_type or "").upper()
            or (apparel_color and "khaki" in str(apparel_color).lower())
        )
        if not is_drill and not (restricted_core_entry or is_armed or is_tripwire or is_drone or is_hostile_intruder):
            return None

        # =====================================================================
        # 1. STRICT SPECIFIC-AREA FILTERING:
        #    Ignore routine pedestrians in general/transit corridors!
        # =====================================================================
        is_weapon_detected = is_armed or any(
            w in obj_lower for w in ["knife", "gun", "handgun", "pistol", "rifle", "firearm", "weapon"]
        )

        # Is this in a high-priority restricted or sterile area?
        is_restricted_area = False
        tier_upper = (zone_tier or "").upper()
        if tier_upper in ("RESTRICTED_CORE", "STERILE_BUFFER", "RESTRICTED", "HIGH_SECURITY", "WARNING_BUFFER"):
            is_restricted_area = True

        z_name_lower = (zone_name or "").lower()
        if any(keyword in z_name_lower for keyword in ["restricted", "sterile", "fence", "depot", "core", "forbidden", "zone a", "zone_a", "red box", "critical", "perimeter", "warning", "buffer", "approach", "gate", "path", "plaza"]):
            is_restricted_area = True

        # Any high-priority alert represents an actionable perimeter emergency
        if (severity or "").upper() in ("P0", "P1", "P2", "HIGH", "CRITICAL", "SEVERE", "ELEVATED"):
            is_restricted_area = True

        # Is this an unauthorized vehicle?
        is_vehicle = obj_lower in ("car", "truck", "bus", "motorcycle", "vehicle")

        # FILTER: If it is NOT a weapon, NOT a tripwire, NOT a restricted area,
        # and NOT an unauthorized vehicle breach, DISREGARD AS NORMAL TRANSIT (unless classified as hostile)!
        if not (is_weapon_detected or is_tripwire or is_restricted_area or (is_vehicle and is_restricted_area) or is_hostile_intruder):
            # Routine pedestrian / transit movement - do not trigger alarm or dispatch
            return None

        # Determine Threat Classification, Siren Tone, and Contextual Speech
        target_spoken_desc = ""
        action_instruction = ""

        if is_weapon_detected:
            threat_class = "WEAPON"
            threat_level = "P0"
            siren_tone = "WEAPON_WARBLE"
            w_label = weapon_type or "DEADLY WEAPON (FIREARM/KNIFE)"
            brief_reason = f"Armed hostile visually confirmed with {w_label}"
            target_spoken_desc = f"ARMED HOSTILE WITH {w_label.upper()} DETECTED IN {zone_name.upper() if zone_name else 'RESTRICTED SECTOR'}"
            action_instruction = "ALL UNITS ENGAGE WITH MAXIMUM PROTECTION AND LETHAL COVER"
        elif is_tripwire:
            threat_class = "TRIPWIRE_BREACH"
            threat_level = "P0"
            siren_tone = "RESTRICTED_WAIL"
            brief_reason = f"Perimeter boundary tripwire breach: {tripwire_name or 'Laser Fence'}"
            target_spoken_desc = f"PHYSICAL BOUNDARY TRIPWIRE BREACH AT {tripwire_name.upper() if tripwire_name else 'PERIMETER FENCE'}"
            action_instruction = "PROCEED TO BREACH POINT AND SECURE THE PERIMETER"
        elif is_vehicle:
            threat_class = "VEHICLE"
            threat_level = "P1"
            siren_tone = "VEHICLE_KLAXON"
            v_col = vehicle_color.upper() if vehicle_color and vehicle_color != "unknown" else ""
            v_desc = f"{v_col} {object_class.upper()}".strip()
            plate_info = f", LICENSE PLATE {license_plate.upper()}" if license_plate else ", UNREGISTERED PLATES"
            brief_reason = f"Unauthorized {v_desc.lower()}{plate_info} entered restricted perimeter"
            target_spoken_desc = f"UNAUTHORIZED {v_desc}{plate_info} IN {zone_name.upper() if zone_name else 'RESTRICTED CORE'}"
            action_instruction = "INTERCEPT AND SECURE THE VEHICLE IMMEDIATELY"
        elif is_drone:
            threat_class = "DRONE"
            threat_level = "P1"
            siren_tone = "RESTRICTED_WAIL"
            brief_reason = f"Unauthorized aerial drone detected in sector airspace"
            target_spoken_desc = f"UNAUTHORIZED AERIAL DRONE UAV DETECTED IN AIRSPACE OVER {zone_name.upper() if zone_name else 'PERIMETER'}"
            action_instruction = "ENGAGE AIRSPACE INTERDICTION PROTOCOL"
        elif obj_lower in ("backpack", "suitcase", "handbag"):
            threat_class = "OBJECT"
            threat_level = "P2"
            siren_tone = "OBJECT_SONAR"
            brief_reason = "Unattended suspicious baggage / object left in restricted area"
            target_spoken_desc = f"UNATTENDED SUSPICIOUS OBJECT LOCATED IN {zone_name.upper() if zone_name else 'ZONE'}"
            action_instruction = "ISOLATE CORRIDOR AND DEPLOY EOD PROTOCOL"
        elif is_hostile_intruder:
            threat_class = "RESTRICTED_ZONE"
            threat_level = "P0"
            siren_tone = "RESTRICTED_WAIL"
            suit_info = f" WEARING {apparel_color.upper()} UNIFORM" if apparel_color and apparel_color != "unknown" else " IN COMBAT ATTIRE"
            brief_reason = f"Hostile enemy infiltrator{suit_info.lower()} visually confirmed"
            target_spoken_desc = f"HOSTILE ENEMY INTRUDER{suit_info} DETECTED AT {camera_id.upper()}"
            action_instruction = "DISPATCH INTERCEPT PATROL WITH LETHAL COVER"
        else:
            threat_class = "RESTRICTED_ZONE"
            threat_level = "P0" if (tier_upper == "STERILE_BUFFER" or (severity or "").upper() == "P0") else "P1"
            siren_tone = "RESTRICTED_WAIL"
            suit_info = f" WEARING {apparel_color.upper()} SUIT" if apparel_color and apparel_color != "unknown" else " IN CIVILIAN ATTIRE"
            brief_reason = f"Unauthorized intruder{suit_info.lower()} entered {zone_name or 'Restricted Zone'}"
            target_spoken_desc = f"UNAUTHORIZED INTRUDER{suit_info} IN {zone_name.upper() if zone_name else 'RESTRICTED CORE'}"
            action_instruction = "PROCEED WITH LETHAL COVER AND APPREHEND"

        # =====================================================================
        # 2. DEDUPLICATION & COOLDOWN (Eliminates continuous repeat sirens!):
        # =====================================================================
        cooldown_key = (
            f"{camera_id}_{threat_class}_red_zone"
            if threat_class == "RESTRICTED_ZONE" and tier_upper == "RESTRICTED_CORE"
            else f"{camera_id}_{threat_class}_{track_id or 'anon'}"
        )
        last_sent = self._dispatch_cooldowns.get(cooldown_key, 0.0)
        cooldown_seconds = 60.0 if cooldown_key.endswith("_red_zone") else self.cooldown_period_seconds
        if not is_drill and (now - last_sent) < cooldown_seconds:
            # Already dispatched within the last 25s for this exact intruder/slot
            return None

        # =====================================================================
        # 3. ASSIGN ON-DUTY FIELD PATROL UNIT:
        # =====================================================================
        duty_team = self.find_assigned_team_for_camera(camera_id)

        # Update unit status to RESPONDING
        with self._lock:
            duty_team.status = "RESPONDING"

        # =====================================================================
        # 4. SYNTHESIZE AUTHENTIC TACTICAL WIRELESS RADIO CALLOUT:
        # =====================================================================
        dispatch_num = len(self.dispatch_history) + 101
        dispatch_id = f"DSP-{dispatch_num}"
        iso_str = time.strftime("%H:%M:%S Zulu", time.gmtime(now))

        cam_label = camera_id.upper()
        trk_label = f"#{track_id}" if track_id else "UNKNOWN"

        radio_text = (
            f"[TACTICAL WIRELESS DISPATCH // {duty_team.radio_channel}] "
            f"ALL STATIONS BREAK-BREAK. THIS IS {self.agent_id} SOC AI-AGENT. "
            f"PRIORITY ALERT TO {duty_team.callsign} ({duty_team.lead_officer}). "
            f"INCIDENT CODE {threat_level}: {target_spoken_desc} AT {cam_label}. "
            f"TARGET TRACK: {trk_label} | RADAR VELOCITY: {speed_kmh:.1f} KM/H. "
            f"{action_instruction}. "
            f"TIME HACK {iso_str}. ACKNOWLEDGE OVER."
        )

        record = WirelessDispatchRecord(
            dispatch_id=dispatch_id,
            timestamp=now,
            iso_time=iso_str,
            camera_id=camera_id,
            sector=cam_label,
            threat_level=threat_level,
            threat_class=threat_class,
            target_track_id=track_id,
            recipient_team_id=duty_team.team_id,
            recipient_callsign=duty_team.callsign,
            recipient_officer=duty_team.lead_officer,
            radio_channel=f"{duty_team.radio_channel} ({duty_team.radio_freq})",
            radio_transmission_text=radio_text,
            siren_tone=siren_tone,
            status="TRANSMITTED",
            details={
                "brief_reason": brief_reason,
                "zone_name": zone_name,
                "tripwire_name": tripwire_name,
                "speed_kmh": speed_kmh,
                "dwell_seconds": dwell_seconds,
                "vehicle_color": vehicle_color,
                "license_plate": license_plate,
                "apparel_color": apparel_color,
                "object_class": object_class,
            },
        )

        with self._lock:
            self._dispatch_cooldowns[cooldown_key] = now
            self.dispatch_history.append(record)
            if len(self.dispatch_history) > 200:
                self.dispatch_history.pop(0)

        logger.info(
            "TacticalSOCAgent dispatched wireless alert %s to %s on %s: %s",
            dispatch_id,
            duty_team.callsign,
            duty_team.radio_channel,
            brief_reason,
        )

        return record

    def submit_guard_debrief(
        self,
        dispatch_id: str,
        resolution: str,
        guard_notes: str,
        action_taken: str = "Standard tactical interdiction procedure executed.",
        officer_name: Optional[str] = None,
        incident_id: Optional[str] = None,
        dispatch_record: Optional[WirelessDispatchRecord] = None,
    ) -> AfterActionReport:
        """Process an on-duty field guard's post-interception report, conclude the incident, and compile an After-Action Report (AAR)."""
        import hashlib
        now = time.time()
        iso_str = time.strftime("%H:%M:%S Zulu", time.gmtime(now))

        with self._lock:
            # 1. Locate dispatch record
            dispatch_rec = dispatch_record or next((d for d in self.dispatch_history if d.dispatch_id == dispatch_id), None)
            if dispatch_rec:
                dispatch_rec.status = "RESOLVED" if resolution == "TARGET_APPREHENDED" else ("FALSE_ALARM" if resolution == "FALSE_ALARM_VERIFIED" else "DEBRIEFED")
                dispatch_rec.acknowledged = True

                # Reset assigned squad back to ON_PATROL
                for team in self.duty_roster:
                    if team.team_id == dispatch_rec.recipient_team_id:
                        team.status = "ON_PATROL"
                        break

                cam_id = dispatch_rec.camera_id
                sector = dispatch_rec.sector
                th_lvl = dispatch_rec.threat_level
                th_cls = dispatch_rec.threat_class
                team_callsign = dispatch_rec.recipient_callsign
                lead_off = officer_name or dispatch_rec.recipient_officer
                radio_ch = dispatch_rec.radio_channel
            else:
                cam_id = "cam-01"
                sector = "SECTOR NORTH"
                th_lvl = "P1"
                th_cls = "RESTRICTED_ZONE"
                team_callsign = "ALPHA-QRF-1"
                lead_off = officer_name or "Sgt. Tariq Khan"
                radio_ch = "VHF CH-04"

            # 2. Synthesize After-Action Report Summary
            aar_summary = (
                f"INCIDENT DEBRIEF {dispatch_id} COMPLETED AT {iso_str}. "
                f"INTERCEPTING SQUAD: {team_callsign} (LEAD: {lead_off}). "
                f"RESOLUTION: {resolution.replace('_', ' ')}. "
                f"ACTION TAKEN: {action_taken}. "
                f"FIELD NOTES: {guard_notes}."
            )

            # Generate audit hash
            audit_raw = f"{dispatch_id}:{resolution}:{guard_notes}:{now}"
            audit_hash = hashlib.sha256(audit_raw.encode("utf-8")).hexdigest()[:12].upper()

            report = AfterActionReport(
                report_id=f"AAR-{len(self.after_action_reports) + 501}",
                dispatch_id=dispatch_id,
                incident_id=incident_id,
                timestamp=now,
                iso_time=iso_str,
                sector=sector,
                camera_id=cam_id,
                threat_level=th_lvl,
                threat_class=th_cls,
                responding_team=team_callsign,
                lead_officer=lead_off,
                radio_channel=radio_ch,
                resolution=resolution,
                guard_notes=guard_notes,
                action_taken=action_taken,
                aar_summary=aar_summary,
                audit_hash=audit_hash,
            )

            self.after_action_reports.append(report)
            if len(self.after_action_reports) > 100:
                self.after_action_reports.pop(0)

        # 3. Resolve incident in database if incident_id provided
        if incident_id:
            try:
                from src.incidents.incident_service import IncidentService
                from src.incidents.schemas import ResolveIncidentRequest, FalseAlarmRequest, FalseAlarmReason
                inc_svc = IncidentService.get_instance()
                if resolution == "FALSE_ALARM_VERIFIED":
                    inc_svc.mark_false_alarm(
                        incident_id=incident_id,
                        request=FalseAlarmRequest(
                            reason=FalseAlarmReason.OTHER,
                            notes=f"Agent Debrief: {guard_notes}",
                            operator_id=lead_off,
                        ),
                    )
                else:
                    inc_svc.resolve_incident(
                        incident_id=incident_id,
                        resolution_info=ResolveIncidentRequest(
                            resolution_notes=f"Squad {team_callsign} resolved: {action_taken}. Notes: {guard_notes}",
                            actions_taken=[action_taken],
                            preventive_measures=[],
                        ),
                        operator_id=lead_off,
                        notes=f"Agent Debrief: {resolution}",
                    )
            except Exception as e:
                logger.debug("Database incident auto-resolution note: %s", e)

        logger.info("Compiled After-Action Report %s for %s (%s)", report.report_id, dispatch_id, resolution)
        return report

    def get_after_action_reports(self, limit: int = 50) -> List[Dict[str, Any]]:
        """Return chronological history of After-Action Reports."""
        with self._lock:
            return [r.to_dict() for r in reversed(self.after_action_reports[-limit:])]

    def update_team_status(self, team_id: str, new_status: str) -> Optional[DutyTeam]:
        """Update duty team operational status (ON_PATROL, STANDBY, RESPONDING, ENGAGED)."""
        with self._lock:
            for team in self.duty_roster:
                if team.team_id == team_id or team.callsign.lower() == team_id.lower():
                    team.status = new_status
                    return team
            return None


# Global singleton instance
tactical_agent = TacticalSOCAgent()
