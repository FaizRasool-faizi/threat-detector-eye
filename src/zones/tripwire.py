"""Virtual Directional Tripwire and High-Performance Line-Crossing Engine.

Provides mathematical line-segment intersection detection, vector cross-product
traversal direction analysis (Inbound/Outbound/Bidirectional), breach tracking,
and tactical visual annotation for perimeter defense.
"""

from dataclasses import dataclass, field
from enum import Enum
import math
import time
from typing import Any, Dict, List, Optional, Tuple, Union
import cv2
import numpy as np

from src.storage.models import TripwireRecord, utc_now_iso


class DirectionalVector(str, Enum):
    """Permitted traversal orientation filters for tripwire breach alerting."""

    INBOUND = "INBOUND"
    OUTBOUND = "OUTBOUND"
    BIDIRECTIONAL = "BIDIRECTIONAL"


@dataclass
class TripwireCrossingResult:
    """Structured result produced when a tracked object intersects a tripwire segment."""

    tripwire_id: str
    tripwire_name: str
    track_id: int
    object_class: str
    traversal_direction: str  # "INBOUND" or "OUTBOUND"
    is_breach: bool  # True if the crossing violates the tripwire's directional policy
    intersection_point: Tuple[float, float]  # Exact (x, y) pixel coordinates of crossing
    previous_point: Tuple[float, float]  # (x, y) prior object position
    current_point: Tuple[float, float]  # (x, y) current object position
    crossing_angle_deg: float  # Angle of motion relative to tripwire segment in degrees [0, 90]
    speed_px_per_sec: float  # Estimated crossing speed in pixels per second
    severity: str = "HIGH"  # Severity level ("LOW", "MEDIUM", "HIGH", "CRITICAL")
    timestamp: float = field(default_factory=time.time)
    frame_idx: int = 0

    def to_dict(self) -> Dict[str, Any]:
        """Convert crossing result to a serializable dictionary."""
        return {
            "tripwire_id": self.tripwire_id,
            "tripwire_name": self.tripwire_name,
            "track_id": self.track_id,
            "object_class": self.object_class,
            "traversal_direction": self.traversal_direction,
            "is_breach": self.is_breach,
            "intersection_point": [round(self.intersection_point[0], 2), round(self.intersection_point[1], 2)],
            "previous_point": [round(self.previous_point[0], 2), round(self.previous_point[1], 2)],
            "current_point": [round(self.current_point[0], 2), round(self.current_point[1], 2)],
            "crossing_angle_deg": round(self.crossing_angle_deg, 1),
            "speed_px_per_sec": round(self.speed_px_per_sec, 1),
            "severity": self.severity,
            "timestamp": self.timestamp,
            "frame_idx": self.frame_idx,
        }


def compute_segment_intersection(
    p1: Tuple[float, float],
    p2: Tuple[float, float],
    p3: Tuple[float, float],
    p4: Tuple[float, float],
    eps: float = 1e-6,
) -> Optional[Tuple[float, float, float, float]]:
    """Determine if line segment p1->p2 intersects line segment p3->p4.

    Args:
        p1: Start of segment 1 (e.g. tripwire point A).
        p2: End of segment 1 (e.g. tripwire point B).
        p3: Start of segment 2 (e.g. object previous pos C).
        p4: End of segment 2 (e.g. object current pos D).
        eps: Numerical tolerance.

    Returns:
        Tuple of (ix, iy, u, v) if segments intersect, where:
            (ix, iy) is the exact intersection coordinate.
            u is the parametric factor along p1->p2 in [0, 1].
            v is the parametric factor along p3->p4 in [0, 1].
        Returns None if segments do not intersect or are parallel.
    """
    x1, y1 = float(p1[0]), float(p1[1])
    x2, y2 = float(p2[0]), float(p2[1])
    x3, y3 = float(p3[0]), float(p3[1])
    x4, y4 = float(p4[0]), float(p4[1])

    # Direction vectors
    dx12 = x2 - x1
    dy12 = y2 - y1
    dx34 = x4 - x3
    dy34 = y4 - y3

    # Cross product of direction vectors (determinant)
    # det = dx12 * dy34 - dy12 * dx34
    det = (dx12 * dy34) - (dy12 * dx34)

    if abs(det) < eps:
        # Segments are parallel or collinear
        return None

    # Vector from p1 to p3
    dx13 = x3 - x1
    dy13 = y3 - y1

    # Solve for parametric parameters u (along p1->p2) and v (along p3->p4)
    # p1 + u*(p2 - p1) = p3 + v*(p4 - p3)
    u = ((dx13 * dy34) - (dy13 * dx34)) / det
    v = ((dx13 * dy12) - (dy13 * dx12)) / det

    if (-eps <= u <= 1.0 + eps) and (-eps <= v <= 1.0 + eps):
        # Clamp within [0.0, 1.0] to handle small numerical margins
        u_clamped = max(0.0, min(1.0, u))
        ix = x1 + u_clamped * dx12
        iy = y1 + u_clamped * dy12
        return (ix, iy, u, v)

    return None


def calculate_traversal_direction(
    wire_p1: Tuple[float, float],
    wire_p2: Tuple[float, float],
    motion_p1: Tuple[float, float],
    motion_p2: Tuple[float, float],
) -> str:
    """Determine traversal orientation using 2D cross-product orientation math.

    In image coordinates (origin top-left, X right, Y down):
    Tripwire heading vector W = wire_p2 - wire_p1.
    Motion vector M = motion_p2 - motion_p1.
    The 2D cross product: W_x * M_y - W_y * M_x

    When cross product > 0: motion crosses from Right of W to Left of W (INBOUND).
    When cross product < 0: motion crosses from Left of W to Right of W (OUTBOUND).

    Returns:
        "INBOUND" or "OUTBOUND"
    """
    wx = wire_p2[0] - wire_p1[0]
    wy = wire_p2[1] - wire_p1[1]

    mx = motion_p2[0] - motion_p1[0]
    my = motion_p2[1] - motion_p1[1]

    cross = (wx * my) - (wy * mx)

    return "INBOUND" if cross >= 0 else "OUTBOUND"


class Tripwire:
    """Virtual perimeter boundary line segment with directional crossing detection."""

    def __init__(
        self,
        tripwire_id: str,
        name: str,
        line_coordinates: List[Tuple[float, float]],
        camera_id: Optional[str] = None,
        description: str = "",
        coordinate_mode: str = "normalized",
        directional_vector: Union[DirectionalVector, str] = DirectionalVector.INBOUND,
        severity: str = "HIGH",
        active: bool = True,
        color: Tuple[int, int, int] = (255, 230, 0),  # BGR Cyan/Yellow default
        breach_color: Tuple[int, int, int] = (0, 0, 255),  # BGR Bright Red
        breach_flash_duration: float = 1.5,
        debounce_seconds: float = 1.0,
    ) -> None:
        """Initialize and validate a virtual tripwire.

        Args:
            tripwire_id: Unique string identifier (e.g. 'tripwire_gate_01').
            name: Human-readable display label.
            line_coordinates: List of at least 2 points [(x1, y1), (x2, y2), ...].
            camera_id: Optional bound camera identifier.
            description: Purpose or location description.
            coordinate_mode: "normalized" (values in [0.0, 1.0]) or "absolute".
            directional_vector: "INBOUND", "OUTBOUND", or "BIDIRECTIONAL".
            severity: Threat severity upon breach ("LOW", "MEDIUM", "HIGH", "CRITICAL").
            active: Operational state flag.
            color: Default line color in BGR.
            breach_color: Highlight color displayed during breach strobe.
            breach_flash_duration: Duration (seconds) to highlight tripwire after breach.
            debounce_seconds: Minimum time (seconds) between repeated breach alerts for same track.
        """
        self.tripwire_id = str(tripwire_id)
        self.name = str(name)
        self.camera_id = str(camera_id) if camera_id else None
        self.description = str(description)
        self.coordinate_mode = str(coordinate_mode).lower()
        self.severity = str(severity).upper()
        self.active = bool(active)
        self.color = color
        self.breach_color = breach_color
        self.breach_flash_duration = float(breach_flash_duration)
        self.debounce_seconds = float(debounce_seconds)

        # Normalize directional vector
        dir_val = directional_vector.value if isinstance(directional_vector, DirectionalVector) else str(directional_vector)
        self.directional_vector = dir_val.upper()
        if self.directional_vector not in ("INBOUND", "OUTBOUND", "BIDIRECTIONAL"):
            raise ValueError(
                f"Invalid directional_vector '{directional_vector}'. Must be INBOUND, OUTBOUND, or BIDIRECTIONAL."
            )

        # Convert line coordinates to floats and validate
        if not line_coordinates or len(line_coordinates) < 2:
            raise ValueError(f"Tripwire '{self.tripwire_id}' must contain at least 2 points, got {len(line_coordinates) if line_coordinates else 0}")

        self.line_coordinates: List[Tuple[float, float]] = []
        for i, pt in enumerate(line_coordinates):
            if not isinstance(pt, (list, tuple)) or len(pt) != 2:
                raise ValueError(f"Tripwire point {i} must be a 2D coordinate [x, y], got {pt}")
            x, y = float(pt[0]), float(pt[1])
            if self.coordinate_mode == "normalized":
                if not (0.0 <= x <= 1.0 and 0.0 <= y <= 1.0):
                    raise ValueError(f"Normalized coordinate {pt} out of bounds [0.0, 1.0]")
            elif self.coordinate_mode == "absolute":
                if x < 0.0 or y < 0.0:
                    raise ValueError(f"Absolute coordinate {pt} must be non-negative")
            self.line_coordinates.append((x, y))

        # Runtime state tracking
        self._last_breach_timestamp: float = 0.0
        self._track_last_crossing: Dict[int, float] = {}  # track_id -> timestamp
        self._recent_crossings: List[TripwireCrossingResult] = []

    def get_pixel_coordinates(self, frame_width: int, frame_height: int) -> List[Tuple[int, int]]:
        """Convert normalized/absolute coordinates into pixel coordinates for the given frame dimensions."""
        if frame_width <= 0 or frame_height <= 0:
            raise ValueError(f"Invalid frame dimensions: {frame_width}x{frame_height}")

        pts: List[Tuple[int, int]] = []
        for x, y in self.line_coordinates:
            if self.coordinate_mode == "normalized":
                px = int(round(x * frame_width))
                py = int(round(y * frame_height))
            else:
                px = int(round(x))
                py = int(round(y))
            pts.append((px, py))
        return pts

    def check_crossing(
        self,
        track_id: int,
        prev_pos: Optional[Tuple[float, float]],
        curr_pos: Tuple[float, float],
        frame_width: int,
        frame_height: int,
        object_class: str = "person",
        timestamp: Optional[float] = None,
        frame_idx: int = 0,
        fps: float = 25.0,
    ) -> Optional[TripwireCrossingResult]:
        """Test if a tracked object's trajectory crossed any segment of this tripwire.

        Args:
            track_id: Track ID of the object.
            prev_pos: Prior bottom-center position in pixels (x, y). If None, crossing is not tested.
            curr_pos: Current bottom-center position in pixels (x, y).
            frame_width: Frame width in pixels.
            frame_height: Frame height in pixels.
            object_class: Detected class name (e.g. 'person', 'car').
            timestamp: Event epoch timestamp (defaults to current time).
            frame_idx: Current frame index.
            fps: Video ingestion frame rate for velocity estimation.

        Returns:
            TripwireCrossingResult if an intersection occurred, otherwise None.
        """
        if not self.active or prev_pos is None:
            return None

        # Ignore if object did not move
        if (prev_pos[0] == curr_pos[0]) and (prev_pos[1] == curr_pos[1]):
            return None

        ts = time.time() if timestamp is None else timestamp
        pixel_pts = self.get_pixel_coordinates(frame_width, frame_height)

        # Check each consecutive segment of the tripwire
        for i in range(len(pixel_pts) - 1):
            w1 = pixel_pts[i]
            w2 = pixel_pts[i + 1]

            intersection = compute_segment_intersection(w1, w2, prev_pos, curr_pos)
            if intersection is not None:
                ix, iy, u, v = intersection

                # Calculate traversal direction
                direction = calculate_traversal_direction(w1, w2, prev_pos, curr_pos)

                # Determine if this crossing is considered a breach
                if self.directional_vector == "BIDIRECTIONAL":
                    is_breach = True
                elif self.directional_vector == direction:
                    is_breach = True
                else:
                    is_breach = False

                # Debounce check per track ID
                last_time = self._track_last_crossing.get(track_id, 0.0)
                if (ts - last_time) < self.debounce_seconds:
                    # Debounced: already registered this crossing recently
                    return None

                self._track_last_crossing[track_id] = ts
                if is_breach:
                    self._last_breach_timestamp = ts

                # Calculate crossing displacement and speed
                dx = curr_pos[0] - prev_pos[0]
                dy = curr_pos[1] - prev_pos[1]
                displacement = math.hypot(dx, dy)
                speed = displacement * max(1.0, fps)

                # Calculate crossing angle relative to tripwire line
                wire_dx = w2[0] - w1[0]
                wire_dy = w2[1] - w1[1]
                wire_len = math.hypot(wire_dx, wire_dy)
                if wire_len > 0 and displacement > 0:
                    dot = (wire_dx * dx + wire_dy * dy) / (wire_len * displacement)
                    dot = max(-1.0, min(1.0, dot))
                    angle = math.degrees(math.acos(abs(dot)))
                else:
                    angle = 90.0

                result = TripwireCrossingResult(
                    tripwire_id=self.tripwire_id,
                    tripwire_name=self.name,
                    track_id=track_id,
                    object_class=object_class,
                    traversal_direction=direction,
                    is_breach=is_breach,
                    intersection_point=(ix, iy),
                    previous_point=prev_pos,
                    current_point=curr_pos,
                    crossing_angle_deg=angle,
                    speed_px_per_sec=speed,
                    severity=self.severity,
                    timestamp=ts,
                    frame_idx=frame_idx,
                )
                self._recent_crossings.append(result)
                if len(self._recent_crossings) > 50:
                    self._recent_crossings.pop(0)

                return result

        return None

    def is_currently_breached(self, current_time: Optional[float] = None) -> bool:
        """Check if tripwire is in active breach flash/strobe state."""
        now = time.time() if current_time is None else current_time
        return (now - self._last_breach_timestamp) < self.breach_flash_duration

    def render(
        self,
        frame: np.ndarray,
        current_time: Optional[float] = None,
        line_thickness: int = 3,
        show_arrows: bool = True,
        show_label: bool = True,
    ) -> np.ndarray:
        """Draw tripwire with directional arrows and breach strobe feedback onto the frame.

        Args:
            frame: Video frame array (BGR).
            current_time: Current epoch timestamp for breach flash calculation.
            line_thickness: Base line stroke width in pixels.
            show_arrows: Whether to render directional orientation arrow markers.
            show_label: Whether to render the tripwire text badge.

        Returns:
            Annotated frame.
        """
        if not self.active or frame is None or frame.size == 0:
            return frame

        h, w = frame.shape[:2]
        pts = self.get_pixel_coordinates(w, h)
        if len(pts) < 2:
            return frame

        is_breached = self.is_currently_breached(current_time)
        draw_color = self.breach_color if is_breached else self.color
        thickness = line_thickness + 2 if is_breached else line_thickness

        # Draw line segments
        for i in range(len(pts) - 1):
            p1 = pts[i]
            p2 = pts[i + 1]

            # Main line
            cv2.line(frame, p1, p2, draw_color, thickness, lineType=cv2.LINE_AA)

            # Draw directional normal arrows
            if show_arrows:
                mx = int((p1[0] + p2[0]) / 2)
                my = int((p1[1] + p2[1]) / 2)

                wx = p2[0] - p1[0]
                wy = p2[1] - p1[1]
                w_len = math.hypot(wx, wy)

                if w_len > 1e-3:
                    # Inbound normal points to left of W: (-wy, wx)
                    nx = -wy / w_len
                    ny = wx / w_len
                    arrow_len = 22

                    if self.directional_vector in ("INBOUND", "BIDIRECTIONAL"):
                        ax = int(mx + nx * arrow_len)
                        ay = int(my + ny * arrow_len)
                        cv2.arrowedLine(
                            frame, (mx, my), (ax, ay), draw_color, thickness=2, tipLength=0.35, line_type=cv2.LINE_AA
                        )

                    if self.directional_vector in ("OUTBOUND", "BIDIRECTIONAL"):
                        ax_out = int(mx - nx * arrow_len)
                        ay_out = int(my - ny * arrow_len)
                        cv2.arrowedLine(
                            frame, (mx, my), (ax_out, ay_out), draw_color, thickness=2, tipLength=0.35, line_type=cv2.LINE_AA
                        )

        # Draw tripwire label badge
        if show_label:
            mid_idx = len(pts) // 2
            lx, ly = pts[mid_idx]
            dir_tag = "⇄" if self.directional_vector == "BIDIRECTIONAL" else ("→" if self.directional_vector == "INBOUND" else "←")
            state_tag = " [BREACH!]" if is_breached else ""
            badge_text = f"TRIPWIRE: {self.name} ({dir_tag}){state_tag}"

            font = cv2.FONT_HERSHEY_SIMPLEX
            scale = 0.45
            thick = 1
            (tw, th), baseline = cv2.getTextSize(badge_text, font, scale, thick)

            # Badge background
            bx = max(5, min(w - tw - 10, lx - tw // 2))
            by = max(th + 10, min(h - 10, ly - 12))

            cv2.rectangle(frame, (bx - 4, by - th - 4), (bx + tw + 4, by + baseline + 2), (20, 20, 20), -1)
            cv2.rectangle(frame, (bx - 4, by - th - 4), (bx + tw + 4, by + baseline + 2), draw_color, 1)
            cv2.putText(frame, badge_text, (bx, by), font, scale, draw_color, thick, cv2.LINE_AA)

        return frame

    def to_dict(self) -> Dict[str, Any]:
        """Serialize tripwire to dictionary representation."""
        return {
            "id": self.tripwire_id,
            "name": self.name,
            "camera_id": self.camera_id,
            "description": self.description,
            "coordinate_mode": self.coordinate_mode,
            "line_coordinates": [[round(x, 4), round(y, 4)] for x, y in self.line_coordinates],
            "directional_vector": self.directional_vector,
            "severity": self.severity,
            "active": self.active,
            "color": list(self.color),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Tripwire":
        """Instantiate Tripwire from dictionary configuration."""
        raw_coords = data.get("line_coordinates") or data.get("line") or data.get("points") or []
        coords = [(float(p[0]), float(p[1])) for p in raw_coords]

        col_raw = data.get("color", [255, 230, 0])
        color = (int(col_raw[0]), int(col_raw[1]), int(col_raw[2]))

        return cls(
            tripwire_id=data.get("id") or data.get("tripwire_id", "tw_default"),
            name=data.get("name", "Perimeter Tripwire"),
            line_coordinates=coords,
            camera_id=data.get("camera_id"),
            description=data.get("description", ""),
            coordinate_mode=data.get("coordinate_mode", "normalized"),
            directional_vector=data.get("directional_vector", "INBOUND"),
            severity=data.get("severity", "HIGH"),
            active=bool(data.get("active", True)),
            color=color,
        )

    def to_record(self) -> TripwireRecord:
        """Convert to relational database TripwireRecord."""
        return TripwireRecord(
            id=self.tripwire_id,
            name=self.name,
            camera_id=self.camera_id,
            description=self.description,
            coordinate_mode=self.coordinate_mode,
            line_coordinates=[[x, y] for x, y in self.line_coordinates],
            directional_vector=self.directional_vector,
            severity=self.severity,
            active=self.active,
            created_at=utc_now_iso(),
            updated_at=utc_now_iso(),
        )

    @classmethod
    def from_record(cls, record: TripwireRecord) -> "Tripwire":
        """Instantiate from relational database TripwireRecord."""
        coords = [(float(p[0]), float(p[1])) for p in record.line_coordinates]
        return cls(
            tripwire_id=record.id,
            name=record.name,
            line_coordinates=coords,
            camera_id=record.camera_id,
            description=record.description,
            coordinate_mode=record.coordinate_mode,
            directional_vector=record.directional_vector,
            severity=record.severity,
            active=record.active,
        )
