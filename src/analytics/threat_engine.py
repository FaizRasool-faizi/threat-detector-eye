"""Dynamic Multi-Factor Threat Prioritization Matrix Engine (P0-P4).

Implements an explainable, multi-factor tactical threat scoring engine that classifies
every perimeter event into prioritized defense levels:
  P0 - CRITICAL: Active sterile-zone breach, restricted core entry, tripwire breach.
  P1 - HIGH: High-speed approach toward perimeter, vehicle in buffer, severe loitering.
  P2 - ELEVATED: Perimeter fence pacing/reconnaissance, moderate dwell violation.
  P3 - WARNING: Transit corridor capacity exceeded, off-hours transit.
  P4 - INFO: Routine authorized patrol movement, normal arrival/departure.
"""

from dataclasses import dataclass, field
from enum import Enum
import time
from typing import Any, Dict, List, Optional, Tuple, Union

from src.analytics.motion_analytics import TrackMotionProfile
from src.zones.zone import ZoneTier, normalize_tier_name


class ThreatLevel(str, Enum):
    """Standardized tactical priority defense tiers."""

    P0 = "P0"  # CRITICAL (Score 85-100)
    P1 = "P1"  # HIGH (Score 70-84)
    P2 = "P2"  # ELEVATED (Score 50-69)
    P3 = "P3"  # WARNING (Score 30-49)
    P4 = "P4"  # INFO (Score 0-29)


@dataclass
class ThreatAssessment:
    """Explainable tactical threat assessment output."""

    score: float  # [0.0, 100.0]
    level: ThreatLevel
    primary_threat_driver: str
    component_scores: Dict[str, float]  # zone, dwell, motion, class, modifiers
    explanation: str
    tactical_recommendation: str
    track_id: Optional[int] = None
    event_type: Optional[str] = None
    timestamp: float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        """Convert assessment to serializable dictionary."""
        return {
            "score": round(self.score, 1),
            "level": self.level.value,
            "primary_threat_driver": self.primary_threat_driver,
            "component_scores": {k: round(v, 1) for k, v in self.component_scores.items()},
            "explanation": self.explanation,
            "tactical_recommendation": self.tactical_recommendation,
            "track_id": self.track_id,
            "event_type": self.event_type,
            "timestamp": self.timestamp,
        }


# Standard priority recommendations and descriptions
THREAT_LEVEL_METADATA: Dict[ThreatLevel, Dict[str, str]] = {
    ThreatLevel.P0: {
        "title": "P0 - CRITICAL PERIMETER BREACH",
        "default_recommendation": "DISPATCH RAPID INTERVENTION SECURITY UNIT IMMEDIATELY. INITIATE EMERGENCY PROTOCOLS.",
        "description": "Active intrusion detected in sterile perimeter boundary or restricted core.",
    },
    ThreatLevel.P1: {
        "title": "P1 - HIGH-PRIORITY INTRUSION THREAT",
        "default_recommendation": "ALERT MOBILE PATROL TO INTERCEPT SUBJECT. VERIFY PERIMETER BARRIER INTEGRITY.",
        "description": "High-velocity approach or unauthorized intrusion vector detected.",
    },
    ThreatLevel.P2: {
        "title": "P2 - ELEVATED SUSPICIOUS BEHAVIOR",
        "default_recommendation": "MONITOR CCTV CLOSELY. DIRECT VISUAL AUDIT OR CONDUCT SECURITY FIELD INTERVIEW.",
        "description": "Reconnaissance pacing or extended dwell violation along perimeter boundary.",
    },
    ThreatLevel.P3: {
        "title": "P3 - PERIMETER WARNING",
        "default_recommendation": "LOG EVENT TELEMETRY. MONITOR FOR FURTHER ESCALATION OR CAPACITY OVERFLOW.",
        "description": "Transit corridor limit reached or off-hours pedestrian activity.",
    },
    ThreatLevel.P4: {
        "title": "P4 - INFORMATIONAL PATROL EVENT",
        "default_recommendation": "NO INTERVENTION REQUIRED. ROUTINE TRANSIT LOGGED.",
        "description": "Standard authorized movement or normal entry/exit in monitored zone.",
    },
}


class ThreatEngine:
    """Multi-factor threat prioritization engine computing tactical defense scores."""

    def __init__(
        self,
        weight_zone: float = 30.0,
        weight_dwell: float = 25.0,
        weight_motion: float = 25.0,
        weight_class: float = 20.0,
    ) -> None:
        """Initialize ThreatEngine with configurable component weights.

        Default weights:
          Zone Tier = 30 pts
          Dwell Persistence = 25 pts
          Motion / Approach Velocity = 25 pts
          Object Class & Authorization = 20 pts
          Total Base = 100 pts
        """
        self.w_zone = float(weight_zone)
        self.w_dwell = float(weight_dwell)
        self.w_motion = float(weight_motion)
        self.w_class = float(weight_class)

    def evaluate(
        self,
        event_type: Optional[str] = None,
        zone_tier: Optional[Union[str, ZoneTier]] = None,
        dwell_seconds: float = 0.0,
        max_dwell_seconds: float = 15.0,
        motion_profile: Optional[TrackMotionProfile] = None,
        object_class: str = "person",
        is_authorized: bool = True,
        is_off_hours: bool = False,
        is_tripwire_breach: bool = False,
        is_armed: bool = False,
        weapon_type: Optional[str] = None,
        track_id: Optional[int] = None,
        timestamp: Optional[float] = None,
    ) -> ThreatAssessment:
        """Calculate multi-factor threat score and determine tactical priority (P0-P4).

        Args:
            event_type: Security event name (e.g. TRIPWIRE_BREACH, OBJECT_PRESENT_TOO_LONG).
            zone_tier: Monitored zone tier (RESTRICTED_CORE, STERILE_BUFFER, etc.).
            dwell_seconds: Elapsed presence time inside the perimeter.
            max_dwell_seconds: Maximum allowed dwell before policy violation.
            motion_profile: Kinematic profile from MotionAnalyticsEngine.
            object_class: Detected object category (person, car, truck, etc.).
            is_authorized: True if class and schedule permits presence.
            is_off_hours: True if current time falls in off-hours lockdown.
            is_tripwire_breach: True if physical line-crossing occurred.
            track_id: Subject tracking identifier.
            timestamp: Event epoch timestamp.

        Returns:
            Structured, explainable ThreatAssessment instance.
        """
        now = time.time() if timestamp is None else timestamp
        tier_str = normalize_tier_name(str(zone_tier)) if zone_tier else "TRANSIT_CORRIDOR"

        # -------------------------------------------------------------
        # 0. ARMED INTRUDER & WEAPON DETECTION OVERRIDE (Priority P0)
        # -------------------------------------------------------------
        obj_lower = (object_class or "person").lower()
        if is_armed or any(w in obj_lower for w in ["knife", "gun", "handgun", "pistol", "rifle", "firearm", "weapon", "armed_intruder"]):
            w_name = weapon_type or ("HANDGUN / KNIFE" if is_armed else obj_lower.upper())
            return ThreatAssessment(
                score=100.0,
                level=ThreatLevel.P0,
                primary_threat_driver=f"ARMED_INTRUDER_{w_name}",
                component_scores={
                    "weapon_override": 100.0,
                    "zone": 30.0,
                    "dwell": 20.0,
                    "motion": 20.0,
                    "authorization": 15.0,
                    "tripwire": 15.0,
                },
                explanation=f"ARMED INTRUDER DETECTED: Deadly weapon ({w_name}) present inside perimeter! Immediate lethal hazard to personnel.",
                tactical_recommendation="IMMEDIATE LETHAL HAZARD: Dispatch armed response patrol, sound perimeter sirens, and scramble interceptor drone.",
                track_id=track_id,
                event_type=event_type or "ARMED_INTRUDER_DETECTED",
                timestamp=now,
            )

        # -------------------------------------------------------------
        # 0.1 AIRSPACE & UNIDENTIFIED DRONE / UAV OVERRIDE (Priority P0)
        # -------------------------------------------------------------
        if any(w in obj_lower for w in ["drone", "uav", "airplane", "quadcopter"]):
            return ThreatAssessment(
                score=95.0,
                level=ThreatLevel.P0,
                primary_threat_driver="AIRSPACE_DRONE_INTRUSION",
                component_scores={
                    "airspace_override": 95.0,
                    "zone": 30.0,
                    "dwell": 15.0,
                    "motion": 20.0,
                    "authorization": 15.0,
                    "tripwire": 15.0,
                },
                explanation=f"AERIAL INTRUSION DETECTED: Unauthorized drone/UAV ({obj_lower.upper()}) detected violating perimeter airspace!",
                tactical_recommendation="AIRSPACE VIOLATION: Activate anti-drone RF jamming protocols, lock down sensitive roofs, and dispatch security teams.",
                track_id=track_id,
                event_type=event_type or "AIRSPACE_DRONE_BREACH",
                timestamp=now,
            )

        # -------------------------------------------------------------
        # 1. ZONE TIER COMPONENT (Weight: 30)
        # -------------------------------------------------------------
        if tier_str == ZoneTier.RESTRICTED_CORE.value:
            s_zone_ratio = 1.00
        elif tier_str == ZoneTier.STERILE_BUFFER.value:
            s_zone_ratio = 0.85
        elif tier_str == ZoneTier.EARLY_WARNING.value:
            s_zone_ratio = 0.35
        elif tier_str == ZoneTier.TRANSIT_CORRIDOR.value:
            s_zone_ratio = 0.15
        else:
            s_zone_ratio = 0.10

        c_zone = s_zone_ratio * self.w_zone

        # -------------------------------------------------------------
        # 2. DWELL PERSISTENCE COMPONENT (Weight: 25)
        # -------------------------------------------------------------
        if max_dwell_seconds <= 0.0:
            # Zero-tolerance zone (like sterile buffer)
            s_dwell_ratio = 1.00 if dwell_seconds > 0.0 else 0.0
        else:
            dwell_ratio = dwell_seconds / max_dwell_seconds
            if dwell_ratio >= 2.0:
                s_dwell_ratio = 1.00  # Severe loitering (>200% limit)
            elif dwell_ratio >= 1.0:
                s_dwell_ratio = 0.70 + 0.30 * min(1.0, dwell_ratio - 1.0)  # Overstay
            elif dwell_ratio >= 0.5:
                s_dwell_ratio = 0.30 * dwell_ratio
            else:
                s_dwell_ratio = 0.05

        c_dwell = s_dwell_ratio * self.w_dwell

        # -------------------------------------------------------------
        # 3. MOTION & APPROACH VELOCITY COMPONENT (Weight: 25)
        # -------------------------------------------------------------
        if motion_profile is not None:
            if motion_profile.is_critical_approach:
                s_motion_ratio = 1.00
            elif motion_profile.is_pacing:
                s_motion_ratio = 0.80
            elif motion_profile.speed_px_per_sec > 130.0 and motion_profile.approach_velocity > 50.0:
                s_motion_ratio = 0.70
            elif str(motion_profile.motion_state.value) in ("FAST_RUN", "SPRINT"):
                s_motion_ratio = 0.50
            elif str(motion_profile.motion_state.value) == "NORMAL_WALK":
                s_motion_ratio = 0.20
            else:
                s_motion_ratio = 0.05
        else:
            # Fallback based on event_type
            if event_type == "APPROACH_VELOCITY_CRITICAL":
                s_motion_ratio = 1.00
            elif event_type == "PERIMETER_RECON_PACING":
                s_motion_ratio = 0.80
            else:
                s_motion_ratio = 0.20

        c_motion = s_motion_ratio * self.w_motion

        # -------------------------------------------------------------
        # 4. CLASS & AUTHORIZATION COMPONENT (Weight: 20)
        # -------------------------------------------------------------
        cls_clean = object_class.lower().strip()
        if not is_authorized:
            s_class_ratio = 1.00  # Prohibited subject in zone
        elif cls_clean in ("truck", "car"):
            s_class_ratio = 0.60  # Vehicle in monitored zone
        elif cls_clean in ("motorcycle", "bicycle"):
            s_class_ratio = 0.45
        elif cls_clean == "person":
            s_class_ratio = 0.30
        else:
            s_class_ratio = 0.15

        c_class = s_class_ratio * self.w_class

        # -------------------------------------------------------------
        # 5. MODIFIERS & TACTICAL OVERRIDES
        # -------------------------------------------------------------
        modifiers = 0.0
        primary_driver = "General Perimeter Activity"
        recommendation = THREAT_LEVEL_METADATA[ThreatLevel.P4]["default_recommendation"]

        if is_off_hours:
            modifiers += 15.0

        base_score = c_zone + c_dwell + c_motion + c_class + modifiers

        if is_off_hours:
            base_score = max(35.0, base_score)
            primary_driver = "Off-Hours Perimeter Activity Violation"

        # Direct Overrides for High-Threat Tactical Incidents
        ev_upper = str(event_type or "").upper()
        if cls_clean in ("gun", "firearm", "rifle", "pistol", "knife", "blade", "weapon") or "WEAPON" in ev_upper:
            base_score = max(96.0, base_score)
            primary_driver = f"Lethal Weapon / Armed Threat Detected: {cls_clean.upper()}"
            recommendation = "DISPATCH TACTICAL ARMED INTERVENTION TEAM. INITIATE ARMED INTRUDER PROTOCOL."
        elif is_tripwire_breach or "TRIPWIRE" in ev_upper:
            base_score = max(92.0, base_score)
            primary_driver = "Physical Perimeter Tripwire Line-Crossing Breach"
            recommendation = "DISPATCH RAPID INTERVENTION SECURITY UNIT IMMEDIATELY. VERIFY INTRUDER ADVANCE AXIS."
        elif cls_clean in ("car", "truck", "bus", "motorcycle", "vehicle") and tier_str in (ZoneTier.RESTRICTED_CORE.value, ZoneTier.STERILE_BUFFER.value):
            base_score = max(90.0, base_score)
            primary_driver = f"Unauthorized Vehicle Intrusion: {cls_clean.upper()} in {tier_str}"
            recommendation = "DEPLOY VEHICLE RAM BARRIERS. DISPATCH PERIMETER VEHICLE INTERCEPT UNIT."
        elif tier_str == ZoneTier.RESTRICTED_CORE.value and (not is_authorized or dwell_seconds > 0):
            base_score = max(88.0, base_score)
            primary_driver = "High-Security Facility Interior Core Intrusion"
            recommendation = "INITIATE IMMEDIATE FACILITY LOCKDOWN. SOUND LOCAL DETERRENT ALARM."
        elif (motion_profile and motion_profile.is_critical_approach) or "APPROACH_VELOCITY_CRITICAL" in ev_upper:
            base_score = max(76.0, base_score)
            primary_driver = "Critical Sprinting Approach Velocity Toward Perimeter"
            recommendation = "ALERT PERIMETER PATROL TO INTERCEPT SUBJECT BEFORE CONTACT WITH BARRIER."
        elif (motion_profile and motion_profile.is_pacing) or "PACING" in ev_upper:
            base_score = max(58.0, base_score)
            primary_driver = "Pre-Intrusion Reconnaissance Pacing Along Boundary"
            recommendation = "DEPLOY CCTV ZOOM AND DIRECT MOBILE PATROL TO CONDUCT FIELD INTERVIEW."
        elif ev_upper == "OBJECT_PRESENT_TOO_LONG" or s_dwell_ratio >= 0.7:
            base_score = max(55.0, base_score)
            primary_driver = f"Excessive Perimeter Loitering Dwell Time ({dwell_seconds:.1f}s)"
            recommendation = "INVESTIGATE PERSISTENT OCCUPANT. CONFIRM AUTHORIZED CREDENTIALS."
        elif not is_authorized:
            base_score = max(52.0, base_score)
            primary_driver = f"Unauthorized Object Class ({object_class}) in {tier_str}"
            recommendation = "VERIFY ENTRY ACCESS PERMIT AND ESCORT OUT OF RESTRICTED AREA."
        elif tier_str == ZoneTier.STERILE_BUFFER.value:
            base_score = max(72.0, base_score)
            primary_driver = "Sterile Boundary Buffer Zero-Tolerance Violation"
            recommendation = "ISSUE IMMEDIATE VERBAL WARNING TO CLEAR BUFFER ZONE."

        final_score = max(0.0, min(100.0, base_score))

        # Assign Tactical Threat Level
        if final_score >= 85.0:
            level = ThreatLevel.P0
        elif final_score >= 70.0:
            level = ThreatLevel.P1
        elif final_score >= 50.0:
            level = ThreatLevel.P2
        elif final_score >= 30.0:
            level = ThreatLevel.P3
        else:
            level = ThreatLevel.P4

        if recommendation == THREAT_LEVEL_METADATA[ThreatLevel.P4]["default_recommendation"] and level != ThreatLevel.P4:
            recommendation = THREAT_LEVEL_METADATA[level]["default_recommendation"]

        explanation = (
            f"{level.value} ({final_score:.1f}/100) triggered by: {primary_driver}. "
            f"Contributions -> Zone: {c_zone:.1f}, Motion: {c_motion:.1f}, Dwell: {c_dwell:.1f}, Class: {c_class:.1f}."
        )

        return ThreatAssessment(
            score=final_score,
            level=level,
            primary_threat_driver=primary_driver,
            component_scores={
                "zone_contribution": c_zone,
                "dwell_contribution": c_dwell,
                "motion_contribution": c_motion,
                "class_contribution": c_class,
                "modifiers": modifiers,
            },
            explanation=explanation,
            tactical_recommendation=recommendation,
            track_id=track_id,
            event_type=event_type,
            timestamp=now,
        )
