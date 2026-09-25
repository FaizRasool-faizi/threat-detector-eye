"""Polygon zone representation and point-in-polygon geometry tests."""

from dataclasses import dataclass
from typing import Any, Dict, List, Tuple
import cv2
import numpy as np


@dataclass
class Zone:
    """Represents a monitored perimeter polygon zone with spatial geometry."""

    zone_id: str
    name: str
    description: str
    coordinate_mode: str  # "normalized" or "absolute"
    raw_polygon: List[Tuple[float, float]]
    color: Tuple[int, int, int] = (0, 255, 0)  # BGR
    active: bool = True

    def __post_init__(self) -> None:
        """Validate polygon vertices and coordinates."""
        self._validate()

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

    def get_pixel_polygon(self, frame_width: int, frame_height: int) -> np.ndarray:
        """Compute integer pixel coordinates for the polygon given the actual frame resolution.

        Args:
            frame_width: Current frame width in pixels.
            frame_height: Current frame height in pixels.

        Returns:
            NumPy array of shape (N, 1, 2) and dtype np.int32 suitable for OpenCV functions.
        """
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
        """Determine if a point (e.g. object bottom-center) is inside or on the boundary of the polygon.

        Boundary Behavior:
            OpenCV pointPolygonTest returns:
                > 0 for points strictly inside
                == 0 for points on the polygon edge/boundary
                < 0 for points outside
            As required, points with result >= 0 are considered INSIDE (inclusive boundary).

        Args:
            point: (x, y) coordinates of the test point.
            frame_width: Current frame width in pixels.
            frame_height: Current frame height in pixels.

        Returns:
            True if point is inside or on boundary, False otherwise.
        """
        if not self.active:
            return False

        poly = self.get_pixel_polygon(frame_width, frame_height)
        pt = (float(point[0]), float(point[1]))

        # measureDist=False returns +1 (inside), 0 (boundary), -1 (outside)
        dist = cv2.pointPolygonTest(poly, pt, measureDist=False)
        return dist >= 0

    def render(
        self,
        frame: np.ndarray,
        occupancy_count: int = 0,
        alpha: float = 0.22,
    ) -> np.ndarray:
        """Render semi-transparent filled polygon, border, and occupancy header onto frame."""
        if not self.active or frame is None or frame.size == 0:
            return frame

        h, w = frame.shape[:2]
        poly = self.get_pixel_polygon(w, h)

        # 1. Semi-transparent fill
        overlay = frame.copy()
        cv2.fillPoly(overlay, [poly], self.color)
        annotated = cv2.addWeighted(overlay, alpha, frame, 1.0 - alpha, 0)

        # 2. Polygon border line
        cv2.polylines(annotated, [poly], isClosed=True, color=self.color, thickness=2)

        # 3. Zone label header (placed at the top-left-most vertex of the polygon)
        pts = poly.reshape((-1, 2))
        top_left_idx = np.argmin(pts[:, 0] + pts[:, 1])
        label_x = int(pts[top_left_idx][0])
        label_y = max(24, int(pts[top_left_idx][1]))

        label = f"{self.name}: {occupancy_count} occupant{'s' if occupancy_count != 1 else ''}"
        (tw, th), baseline = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)

        # Draw label background box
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
            self.color,
            1,
        )
        cv2.putText(
            annotated,
            label,
            (label_x + 4, label_y - 2),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.5,
            (255, 255, 255),
            1,
            cv2.LINE_AA,
        )

        return annotated

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Zone":
        """Instantiate Zone from dictionary configuration."""
        raw_poly = [tuple(pt) for pt in data.get("polygon", [])]
        raw_color = data.get("color", [0, 255, 0])
        color = (int(raw_color[0]), int(raw_color[1]), int(raw_color[2]))

        return cls(
            zone_id=str(data["id"]),
            name=str(data.get("name", data["id"])),
            description=str(data.get("description", "")),
            coordinate_mode=str(data.get("coordinate_mode", "absolute")),
            raw_polygon=raw_poly,
            color=color,
            active=bool(data.get("active", True)),
        )
