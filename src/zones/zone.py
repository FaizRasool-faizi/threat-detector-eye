"""Polygon zone representation, spatial geometry tests, and hierarchical perimeter tiers."""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
import json
import time
from typing import Any, Dict, List, Optional, Tuple, Union
import cv2
import numpy as np


class ZoneTier(str, Enum):
    """Hierarchical perimeter security tiers defining defense-in-depth classification."""

    EARLY_WARNING = "EARLY_WARNING"
    STERILE_BUFFER = "STERILE_BUFFER"
    TRANSIT_CORRIDOR = "TRANSIT_CORRIDOR"
    RESTRICTED_CORE = "RESTRICTED_CORE"


# Default tactical tier styling (BGR colors, threat multipliers, display headers)
TIER_SPECIFICATIONS: Dict[str, Dict[str, Any]] = {
    "EARLY_WARNING": {
        "tier_level": 1,
        "default_color": (235, 175, 45),  # Cyan / Steel Blue
        "threat_weight": 0.25,
        "header_tag": "[EARLY WARNING]",
        "description": "Exterior buffer monitored for subject approach and early detection.",
    },
    "TRANSIT_CORRIDOR": {
        "tier_level": 2,
        "default_color": (0, 220, 0),  # Tactical Green
        "threat_weight": 0.10,
        "header_tag": "[TRANSIT]",
        "description": "Authorized movement pathway with standard occupancy and dwell tracking.",
    },
    "STERILE_BUFFER": {
        "tier_level": 3,
        "default_color": (0, 140, 255),  # Orange / Amber
        "threat_weight": 0.85,
        "header_tag": "[STERILE BUFFER]",
        "description": "Critical sterile boundary adjacent to perimeter; zero unauthorized presence permitted.",
    },
    "RESTRICTED_CORE": {
        "tier_level": 4,
        "default_color": (0, 0, 240),  # Bright Alert Red
        "threat_weight": 1.00,
        "header_tag": "[RESTRICTED CORE]",
        "description": "High-security facility interior; instantaneous critical intrusion alert.",
    },
}


def normalize_tier_name(tier_or_type: Optional[str]) -> str:
    """Map legacy zone_type strings or tier strings to standard ZoneTier."""
    if not tier_or_type:
        return ZoneTier.TRANSIT_CORRIDOR.value

    s = str(tier_or_type).upper().strip().replace(" ", "_")

    if "EARLY" in s or "WARN" in s:
        return ZoneTier.EARLY_WARNING.value
    elif "STERILE" in s or "BUFFER" in s:
        return ZoneTier.STERILE_BUFFER.value
    elif "RESTRICTED" in s or "CORE" in s:
        return ZoneTier.RESTRICTED_CORE.value
    elif "TRANSIT" in s or "CORRIDOR" in s or "WALKWAY" in s:
        return ZoneTier.TRANSIT_CORRIDOR.value
    else:
        return ZoneTier.TRANSIT_CORRIDOR.value


@dataclass
class Zone:
    """Represents a monitored perimeter polygon zone with spatial geometry and security hierarchy."""

    zone_id: str
    name: str
    description: str
    coordinate_mode: str  # "normalized" or "absolute"
    raw_polygon: List[Tuple[float, float]]
    color: Tuple[int, int, int] = (0, 255, 0)  # BGR
    active: bool = True
    zone_type: str = "transit"  # Legacy compatibility: "transit" or "restricted"
    security_level: str = "NORMAL"  # "NORMAL" or "HIGH_SECURITY"
    max_dwell_seconds: float = 10.0
    max_occupancy: int = 5
    tier: Optional[Union[ZoneTier, str]] = None
    allowed_classes: Optional[List[str]] = None  # None allows all; or e.g. ["person"]
    prohibited_classes: Optional[List[str]] = None  # e.g. ["car", "truck"]
    active_schedule: Optional[Dict[str, Any]] = None  # {"start_time": "18:00", "end_time": "06:00", "days": ["mon", ...]}
    speed_threshold_px_per_sec: Optional[float] = None
    parent_zone_id: Optional[str] = None

    def __post_init__(self) -> None:
        """Validate polygon vertices, coordinates, and initialize security tier."""
        self._validate()

        # Resolve tier
        if self.tier is not None:
            tier_val = self.tier.value if isinstance(self.tier, ZoneTier) else str(self.tier)
            self.tier = normalize_tier_name(tier_val)
        else:
            self.tier = normalize_tier_name(self.zone_type)

        # Normalize allowed and prohibited classes to lowercase
        if self.allowed_classes is not None:
            self.allowed_classes = [c.lower().strip() for c in self.allowed_classes]
        if self.prohibited_classes is not None:
            self.prohibited_classes = [c.lower().strip() for c in self.prohibited_classes]

    def _validate(self) -> None:
        """Ensure polygon has at least 3 vertices and coordinates match the declared mode."""
        if not self.raw_polygon or len(self.raw_polygon) < 3:
            raise ValueError(
                f"Zone '{self.zone_id}' polygon must have at least 3 vertices, got {len(self.raw_polygon) if self.raw_polygon else 0}"
            )

        mode = self.coordinate_mode.lower()
        if mode not in ("normalized", "absolute"):
            raise ValueError(
                f"Zone '{self.zone_id}' coordinate_mode must be 'normalized' or 'absolute', got '{self.coordinate_mode}'"
            )

        for i, vertex in enumerate(self.raw_polygon):
            if not isinstance(vertex, (list, tuple)) or len(vertex) != 2:
                raise ValueError(
                    f"Zone '{self.zone_id}' vertex {i} must be a 2D coordinate [x, y], got {vertex}"
                )
            x, y = float(vertex[0]), float(vertex[1])

            if mode == "normalized":
                if not (0.0 <= x <= 1.0 and 0.0 <= y <= 1.0):
                    raise ValueError(
                        f"Zone '{self.zone_id}' normalized vertex {i} ({x}, {y}) outside [0.0, 1.0] range"
                    )
            elif mode == "absolute":
                if x < 0.0 or y < 0.0:
                    raise ValueError(
                        f"Zone '{self.zone_id}' absolute vertex {i} ({x}, {y}) must be non-negative"
                    )

    @property
    def tier_level(self) -> int:
        """Numeric rank of zone security tier (1=Early Warning, 2=Transit, 3=Sterile Buffer, 4=Restricted Core)."""
        spec = TIER_SPECIFICATIONS.get(str(self.tier), {})
        return spec.get("tier_level", 2)

    @property
    def threat_weight(self) -> float:
        """Base threat weight multiplier for incidents originating in this zone."""
        spec = TIER_SPECIFICATIONS.get(str(self.tier), {})
        return spec.get("threat_weight", 0.5)

    def is_class_authorized(self, object_class: str) -> bool:
        """Check whether a detected object class is permitted inside this zone."""
        cls_clean = object_class.lower().strip()

        # Check explicit blacklist first
        if self.prohibited_classes and cls_clean in self.prohibited_classes:
            return False

        # Check explicit whitelist if defined (empty list means zero tolerance / nothing allowed)
        if self.allowed_classes is not None:
            return cls_clean in self.allowed_classes

        return True

    def is_schedule_active(self, target_time: Optional[Union[datetime, float, int]] = None) -> bool:
        """Determine if zone monitoring is currently active based on schedule rules.

        Supports off-hours perimeter lockdowns, overnight windows, and day-of-week filters.
        """
        if not self.active_schedule:
            return True

        if target_time is None:
            dt = datetime.now()
        elif isinstance(target_time, (int, float)):
            dt = datetime.fromtimestamp(target_time)
        elif isinstance(target_time, datetime):
            dt = target_time
        else:
            dt = datetime.now()

        # Check day-of-week filter if configured
        days_list = self.active_schedule.get("days")
        if days_list:
            day_str = dt.strftime("%a").lower()
            day_full = dt.strftime("%A").lower()
            valid_days = [str(d).lower().strip() for d in days_list]
            if (day_str not in valid_days) and (day_full not in valid_days):
                return False

        # Check time window if configured
        start_str = self.active_schedule.get("start_time")
        end_str = self.active_schedule.get("end_time")
        if start_str and end_str:
            sh, sm = map(int, start_str.split(":"))
            eh, em = map(int, end_str.split(":"))
            curr_mins = dt.hour * 60 + dt.minute
            start_mins = sh * 60 + sm
            end_mins = eh * 60 + em

            if start_mins <= end_mins:
                # Same day window (e.g. 08:00 to 18:00)
                return start_mins <= curr_mins <= end_mins
            else:
                # Overnight window (e.g. 18:00 to 06:00 spanning midnight)
                return curr_mins >= start_mins or curr_mins <= end_mins

        return True

    def get_pixel_polygon(self, frame_width: int, frame_height: int) -> np.ndarray:
        """Compute integer pixel coordinates for the polygon given the actual frame resolution."""
        if frame_width <= 0 or frame_height <= 0:
            raise ValueError(f"Invalid frame dimensions: {frame_width}x{frame_height}")

        pts = []
        mode = self.coordinate_mode.lower()

        for x, y in self.raw_polygon:
            if mode == "normalized":
                px = int(round(x * frame_width))
                py = int(round(y * frame_height))
            else:
                px = int(round(x))
                py = int(round(y))
            pts.append([px, py])

        return np.array(pts, dtype=np.int32).reshape((-1, 1, 2))

    def contains_point(
        self, point: Tuple[float, float], frame_width: int, frame_height: int
    ) -> bool:
        """Determine if a point is inside or on the boundary of the polygon."""
        if not self.active:
            return False

        poly = self.get_pixel_polygon(frame_width, frame_height)
        pt = (float(point[0]), float(point[1]))

        dist = cv2.pointPolygonTest(poly, pt, measureDist=False)
        return dist >= 0

    def render(
        self,
        frame: np.ndarray,
        occupancy_count: int = 0,
        unauthorized_count: int = 0,
        alpha: float = 0.22,
    ) -> np.ndarray:
        """Render tactical semi-transparent polygon with tier-specific styling and headers.

        Args:
            frame: Video frame image.
            occupancy_count: Total tracked objects currently inside this zone.
            unauthorized_count: Number of unauthorized objects inside this zone.
            alpha: Transparency factor for polygon fill.

        Returns:
            Annotated frame.
        """
        if not self.active or frame is None or frame.size == 0:
            return frame

        h, w = frame.shape[:2]
        poly = self.get_pixel_polygon(w, h)
        tier_str = str(self.tier)
        spec = TIER_SPECIFICATIONS.get(tier_str, TIER_SPECIFICATIONS["TRANSIT_CORRIDOR"])

        # Select display color
        if unauthorized_count > 0:
            draw_color = (0, 0, 255)  # Alert Red
            fill_alpha = min(0.40, alpha + 0.15)
        elif self.color != (0, 255, 0):
            draw_color = self.color
            fill_alpha = alpha
        else:
            draw_color = spec["default_color"]
            fill_alpha = alpha

        # 1. Semi-transparent polygon fill
        overlay = frame.copy()
        cv2.fillPoly(overlay, [poly], draw_color)
        annotated = cv2.addWeighted(overlay, fill_alpha, frame, 1.0 - fill_alpha, 0)

        # 2. Polygon border line with tier-specific border aesthetics
        if tier_str == "STERILE_BUFFER":
            # Tactical double border for sterile buffer zones
            cv2.polylines(annotated, [poly], isClosed=True, color=draw_color, thickness=3, lineType=cv2.LINE_AA)
            # Inset secondary contour outline
            pts_inset = poly.reshape((-1, 2))
            center = np.mean(pts_inset, axis=0)
            inset_pts = np.array([pt + np.sign(center - pt) * 2 for pt in pts_inset], dtype=np.int32).reshape((-1, 1, 2))
            cv2.polylines(annotated, [inset_pts], isClosed=True, color=(255, 255, 255), thickness=1, lineType=cv2.LINE_AA)
        elif tier_str == "RESTRICTED_CORE":
            # Solid bold 3px alert border
            cv2.polylines(annotated, [poly], isClosed=True, color=draw_color, thickness=3, lineType=cv2.LINE_AA)
        elif tier_str == "EARLY_WARNING":
            # High-visibility 2px perimeter fence line
            cv2.polylines(annotated, [poly], isClosed=True, color=draw_color, thickness=2, lineType=cv2.LINE_AA)
        else:
            # Transit corridor 2px line
            cv2.polylines(annotated, [poly], isClosed=True, color=draw_color, thickness=2, lineType=cv2.LINE_AA)

        # 3. Zone tactical label badge
        pts = poly.reshape((-1, 2))
        top_left_idx = np.argmin(pts[:, 0] + pts[:, 1])
        label_x = int(pts[top_left_idx][0])
        label_y = max(24, int(pts[top_left_idx][1]))

        tier_tag = spec["header_tag"]
        if unauthorized_count > 0:
            header_prefix = f"[UNAUTHORIZED BREACH: {unauthorized_count}] "
            header_color = (0, 0, 255)
        else:
            header_prefix = f"{tier_tag} "
            header_color = draw_color

        label = f"{header_prefix}{self.name}: {occupancy_count} occupant{'s' if occupancy_count != 1 else ''}"
        (tw, th), baseline = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.45, 1)

        # Draw badge container
        cv2.rectangle(
            annotated,
            (label_x, label_y - th - baseline - 4),
            (label_x + tw + 8, label_y + baseline + 2),
            (20, 20, 20),
            -1,
        )
        cv2.rectangle(
            annotated,
            (label_x, label_y - th - baseline - 4),
            (label_x + tw + 8, label_y + baseline + 2),
            header_color,
            2 if (unauthorized_count > 0 or tier_str in ("RESTRICTED_CORE", "STERILE_BUFFER")) else 1,
        )
        cv2.putText(
            annotated,
            label,
            (label_x + 4, label_y - 2),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.45,
            (255, 255, 255),
            1,
            cv2.LINE_AA,
        )

        return annotated

    def to_dict(self) -> Dict[str, Any]:
        """Serialize Zone to dictionary representation."""
        return {
            "id": self.zone_id,
            "name": self.name,
            "description": self.description,
            "coordinate_mode": self.coordinate_mode,
            "polygon": [[round(x, 4), round(y, 4)] for x, y in self.raw_polygon],
            "color": list(self.color),
            "active": self.active,
            "zone_type": self.zone_type,
            "tier": str(self.tier),
            "security_level": self.security_level,
            "max_dwell_seconds": self.max_dwell_seconds,
            "max_occupancy": self.max_occupancy,
            "allowed_classes": self.allowed_classes,
            "prohibited_classes": self.prohibited_classes,
            "active_schedule": self.active_schedule,
            "speed_threshold_px_per_sec": self.speed_threshold_px_per_sec,
            "parent_zone_id": self.parent_zone_id,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Zone":
        """Instantiate Zone from dictionary configuration."""
        raw_poly = [tuple(pt) for pt in data.get("polygon", [])]
        raw_color = data.get("color", [0, 255, 0])
        color = (int(raw_color[0]), int(raw_color[1]), int(raw_color[2]))

        zid = str(data["id"])
        tier_raw = data.get("tier") or data.get("zone_type")
        tier = normalize_tier_name(tier_raw)

        is_restricted = tier == ZoneTier.RESTRICTED_CORE.value
        default_type = "restricted" if is_restricted else "transit"
        default_sec = "HIGH_SECURITY" if is_restricted else "NORMAL"
        default_dwell = 5.0 if is_restricted else 15.0
        default_occ = 3 if is_restricted else 5

        return cls(
            zone_id=zid,
            name=str(data.get("name", data["id"])),
            description=str(data.get("description", "")),
            coordinate_mode=str(data.get("coordinate_mode", "absolute")),
            raw_polygon=raw_poly,
            color=color,
            active=bool(data.get("active", True)),
            zone_type=str(data.get("zone_type", default_type)),
            security_level=str(data.get("security_level", default_sec)),
            max_dwell_seconds=float(data.get("max_dwell_seconds", default_dwell)),
            max_occupancy=int(data.get("max_occupancy", default_occ)),
            tier=tier,
            allowed_classes=data.get("allowed_classes"),
            prohibited_classes=data.get("prohibited_classes"),
            active_schedule=data.get("active_schedule"),
            speed_threshold_px_per_sec=data.get("speed_threshold_px_per_sec"),
            parent_zone_id=data.get("parent_zone_id"),
        )
