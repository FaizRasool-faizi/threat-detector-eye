"""Armed Intruder & Weapon Detection Engine (Task 17-B).

Provides specialized tactical threat evaluation for firearms (handguns, pistols, rifles)
and edged weapons (knives, blades) carried by intruders inside secure facility perimeters.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
import math
from typing import Any, Dict, List, Optional, Tuple, Union

from src.detection.detector import Detection


class WeaponType(str, Enum):
    """Classified weapon category."""

    HANDGUN = "HANDGUN"
    RIFLE = "RIFLE"
    FIREARM = "FIREARM"
    KNIFE = "KNIFE"
    BLADE = "BLADE"
    UNKNOWN_WEAPON = "UNKNOWN_WEAPON"


class BallisticHazardLevel(str, Enum):
    """Tactical ballistic danger tier."""

    EXTREME = "EXTREME"   # Firearms (handguns, rifles)
    HIGH = "HIGH"         # Edged weapons (knives, blades)
    NONE = "NONE"


@dataclass
class ArmedIntruderAssessment:
    """Structured evaluation outcome for weapon detection and person association."""

    is_armed: bool = False
    weapon_class: str = "none"
    weapon_type: str = "UNKNOWN_WEAPON"
    confidence: float = 0.0
    associated_person_track_id: Optional[int] = None
    person_box: Optional[Tuple[float, float, float, float]] = None
    weapon_box: Optional[Tuple[float, float, float, float]] = None
    ballistic_hazard: str = "NONE"
    summary: str = "No weapons detected."

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class ArmedIntruderDetector:
    """Specialized Tactical Weapon and Armed Intruder Evaluation Engine."""

    def __init__(self, proximity_threshold_pixels: float = 180.0):
        self.proximity_threshold_pixels = proximity_threshold_pixels

    def classify_weapon(self, class_name: str, class_id: int = -1) -> Tuple[WeaponType, BallisticHazardLevel]:
        """Classify raw detection class name into standardized WeaponType and BallisticHazardLevel."""
        name_lower = class_name.lower()
        
        if any(w in name_lower for w in ["handgun", "pistol", "revolver"]):
            return WeaponType.HANDGUN, BallisticHazardLevel.EXTREME
        if any(w in name_lower for w in ["rifle", "shotgun", "carbine", "assault"]):
            return WeaponType.RIFLE, BallisticHazardLevel.EXTREME
        if any(w in name_lower for w in ["gun", "firearm", "weapon"]):
            return WeaponType.FIREARM, BallisticHazardLevel.EXTREME
        if any(w in name_lower for w in ["knife", "machete", "dagger"]):
            return WeaponType.KNIFE, BallisticHazardLevel.HIGH
        if any(w in name_lower for w in ["blade", "scissors", "razor"]):
            return WeaponType.BLADE, BallisticHazardLevel.HIGH
        
        # COCO class 43 is knife
        if class_id == 43:
            return WeaponType.KNIFE, BallisticHazardLevel.HIGH

        return WeaponType.UNKNOWN_WEAPON, BallisticHazardLevel.HIGH

    def compute_proximity(
        self,
        box_a: Tuple[float, float, float, float],
        box_b: Tuple[float, float, float, float],
    ) -> float:
        """Compute Euclidean distance between center points of two bounding boxes."""
        cx_a = (box_a[0] + box_a[2]) / 2.0
        cy_a = (box_a[1] + box_a[3]) / 2.0
        cx_b = (box_b[0] + box_b[2]) / 2.0
        cy_b = (box_b[1] + box_b[3]) / 2.0
        return math.hypot(cx_a - cx_b, cy_a - cy_b)

    def analyze_detections(self, detections: List[Detection]) -> List[ArmedIntruderAssessment]:
        """Analyze frame detections for weapons and associate them with nearby person subjects."""
        weapons: List[Detection] = []
        persons: List[Detection] = []

        for det in detections:
            c_lower = det.class_name.lower()
            if (
                det.category == "WEAPON"
                or det.class_id == 43
                or any(w in c_lower for w in ["gun", "handgun", "pistol", "rifle", "firearm", "knife", "blade", "weapon"])
            ):
                weapons.append(det)
            elif det.category == "PERSON" or det.class_id == 0 or "person" in c_lower:
                persons.append(det)

        if not weapons:
            return []

        assessments: List[ArmedIntruderAssessment] = []

        for w_det in weapons:
            w_type, hazard = self.classify_weapon(w_det.class_name, w_det.class_id)
            
            # Find nearest person subject
            best_person: Optional[Detection] = None
            min_dist = float("inf")

            for p_det in persons:
                dist = self.compute_proximity(w_det.box, p_det.box)
                if dist < min_dist:
                    min_dist = dist
                    best_person = p_det

            track_id = getattr(best_person, "track_id", None) if best_person else None
            p_box = best_person.box if best_person else None

            summary = (
                f"ARMED INTRUDER: Deadly {w_type.value} detected! Ballistic Hazard: {hazard.value}."
                if best_person
                else f"UNATTENDED WEAPON: {w_type.value} detected on ground/surface."
            )

            assessments.append(
                ArmedIntruderAssessment(
                    is_armed=True,
                    weapon_class=w_det.class_name,
                    weapon_type=w_type.value,
                    confidence=w_det.confidence,
                    associated_person_track_id=track_id,
                    person_box=p_box,
                    weapon_box=w_det.box,
                    ballistic_hazard=hazard.value,
                    summary=summary,
                )
            )

        return assessments
