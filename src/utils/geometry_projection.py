"""
Planar Geometry & GIS Projection Engine for Tactical Perimeter Defense.
Maps normalized camera detection coordinates (u, v) into physical 2D site coordinates (X, Y)
and computes camera Field of View (FOV) cones, boundary proximities, and kinetic velocities.
"""

from __future__ import annotations
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import yaml


@dataclass
class CameraGISNode:
    """Represents a physical camera placed in the 2D perimeter coordinate space."""
    id: str
    name: str
    sector: str
    x: float
    y: float
    azimuth_deg: float      # Degrees clockwise from North (0° = North, 90° = East)
    fov_deg: float          # Horizontal Field of View angle
    range_meters: float     # Maximum optical depth
    mount_height_meters: float = 4.0

    @property
    def fov_cone_polygon(self) -> List[Tuple[float, float]]:
        """
        Calculates the 2D triangular/sector polygon for the camera's viewing cone.
        Returns a polygon list: [origin, arc_point_1, arc_point_2, ..., origin].
        """
        origin = (self.x, self.y)
        points = [origin]
        
        half_fov = self.fov_deg / 2.0
        start_angle = self.azimuth_deg - half_fov
        end_angle = self.azimuth_deg + half_fov
        
        # Approximate the curved arc with 8 segments
        num_segments = 8
        for i in range(num_segments + 1):
            deg = start_angle + (i / num_segments) * (end_angle - start_angle)
            rad = math.radians(deg)
            # Navigation angle: 0 deg = North (Y-), 90 deg = East (X+)
            px = self.x + self.range_meters * math.sin(rad)
            py = self.y - self.range_meters * math.cos(rad)
            points.append((round(px, 2), round(py, 2)))
            
        points.append(origin)
        return points

    def project_detection(self, u_norm: float, v_norm: float) -> Tuple[float, float]:
        """
        Projects normalized camera bbox ground point (u_norm, v_norm in [0, 1])
        to physical 2D coordinates (X, Y) in meters.
        u_norm: 0.0 (left) to 1.0 (right)
        v_norm: 0.0 (horizon/far) to 1.0 (camera baseline/near)
        """
        u_clamped = max(0.0, min(1.0, u_norm))
        v_clamped = max(0.0, min(1.0, v_norm))
        
        # Angle relative to camera azimuth
        half_fov = self.fov_deg / 2.0
        angle_offset = (u_clamped - 0.5) * self.fov_deg
        target_angle_deg = self.azimuth_deg + angle_offset
        rad = math.radians(target_angle_deg)
        
        # Ground distance model: v_norm = 1.0 (nearest, ~3m), v_norm = 0.0 (furthest, range_meters)
        # Perspective compression: distance scales inversely with ground y
        min_distance = max(2.5, self.mount_height_meters * 0.8)
        max_distance = self.range_meters
        
        # Quadratic depth interpolation for realistic perspective foreshortening
        depth_factor = 1.0 - math.pow(v_clamped, 0.75)
        distance = min_distance + depth_factor * (max_distance - min_distance)
        
        gx = self.x + distance * math.sin(rad)
        gy = self.y - distance * math.cos(rad)
        return round(gx, 2), round(gy, 2)


@dataclass
class FacilityLayout:
    """Represents the complete 2D physical GIS facility blueprint."""
    name: str
    width_meters: float
    height_meters: float
    grid_step_meters: float
    boundary_polygon: List[Tuple[float, float]]
    zones: List[Dict[str, Any]]
    tripwires: List[Dict[str, Any]]
    cameras: Dict[str, CameraGISNode] = field(default_factory=dict)

    def get_camera(self, camera_id: str) -> Optional[CameraGISNode]:
        return self.cameras.get(camera_id)


class PerimeterGISProjector:
    """
    Tactical GIS Projector managing the facility blueprint, coordinate mapping,
    and target proximity/velocity kinematics.
    """
    _instance: Optional["PerimeterGISProjector"] = None

    def __init__(self, config_path: Optional[str] = None):
        self.config_path = config_path or "configs/facility_layout.yaml"
        self.layout: FacilityLayout = self._load_layout()

    @classmethod
    def get_instance(cls, config_path: Optional[str] = None) -> "PerimeterGISProjector":
        if cls._instance is None:
            cls._instance = cls(config_path)
        return cls._instance

    def _load_layout(self) -> FacilityLayout:
        p = Path(self.config_path)
        if not p.is_file():
            # Fallback default blueprint
            return FacilityLayout(
                name="Tactical Perimeter Defense Base",
                width_meters=200.0,
                height_meters=150.0,
                grid_step_meters=25.0,
                boundary_polygon=[(10.0, 10.0), (190.0, 10.0), (190.0, 140.0), (10.0, 140.0)],
                zones=[],
                tripwires=[],
                cameras={
                    "cam-01": CameraGISNode("cam-01", "Mobile IP Cam 1", "SEC-01", 20.0, 25.0, 45.0, 75.0, 50.0),
                    "cam-02": CameraGISNode("cam-02", "Sector East", "SEC-02", 175.0, 30.0, 180.0, 70.0, 60.0),
                    "cam-03": CameraGISNode("cam-03", "Sector South", "SEC-03", 160.0, 125.0, 270.0, 80.0, 55.0),
                    "cam-04": CameraGISNode("cam-04", "Sector West", "SEC-04", 30.0, 120.0, 0.0, 65.0, 45.0),
                }
            )

        with open(p, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}

        facility_cfg = data.get("facility", {})
        boundary_pts = [tuple(pt) for pt in data.get("boundary", {}).get("polygon", [])]
        
        cameras_dict: Dict[str, CameraGISNode] = {}
        for cam_cfg in data.get("cameras", []):
            pos = cam_cfg.get("position", [0.0, 0.0])
            node = CameraGISNode(
                id=cam_cfg.get("id", "cam-unknown"),
                name=cam_cfg.get("name", "Camera"),
                sector=cam_cfg.get("sector", "Sector"),
                x=float(pos[0]),
                y=float(pos[1]),
                azimuth_deg=float(cam_cfg.get("azimuth_deg", 0.0)),
                fov_deg=float(cam_cfg.get("fov_deg", 75.0)),
                range_meters=float(cam_cfg.get("range_meters", 50.0)),
                mount_height_meters=float(cam_cfg.get("mount_height_meters", 4.0)),
            )
            cameras_dict[node.id] = node

        return FacilityLayout(
            name=facility_cfg.get("name", "Garrison Perimeter"),
            width_meters=float(facility_cfg.get("width_meters", 200.0)),
            height_meters=float(facility_cfg.get("height_meters", 150.0)),
            grid_step_meters=float(facility_cfg.get("grid_step_meters", 25.0)),
            boundary_polygon=boundary_pts,
            zones=data.get("zones", []),
            tripwires=data.get("tripwires", []),
            cameras=cameras_dict,
        )

    def project_detection_to_gis(
        self, camera_id: str, u_norm: float, v_norm: float
    ) -> Optional[Tuple[float, float]]:
        """Maps normalized detection point to (X, Y) meters on the facility 2D blueprint."""
        cam = self.layout.get_camera(camera_id)
        if not cam:
            return None
        return cam.project_detection(u_norm, v_norm)

    @staticmethod
    def distance_point_to_segment(
        px: float, py: float, x1: float, y1: float, x2: float, y2: float
    ) -> float:
        """Computes shortest Euclidean distance from a point to a line segment."""
        dx = x2 - x1
        dy = y2 - y1
        if dx == 0.0 and dy == 0.0:
            return math.hypot(px - x1, py - y1)
        
        # Projection factor t
        t = ((px - x1) * dx + (py - y1) * dy) / (dx * dx + dy * dy)
        t = max(0.0, min(1.0, t))
        proj_x = x1 + t * dx
        proj_y = y1 + t * dy
        return round(math.hypot(px - proj_x, py - proj_y), 2)

    def calculate_fence_proximity(self, x: float, y: float) -> float:
        """Finds minimum distance in meters from (x, y) to the facility boundary fence."""
        poly = self.layout.boundary_polygon
        if not poly or len(poly) < 2:
            return 0.0

        min_dist = float("inf")
        n = len(poly)
        for i in range(n):
            p1 = poly[i]
            p2 = poly[(i + 1) % n]
            dist = self.distance_point_to_segment(x, y, p1[0], p1[1], p2[0], p2[1])
            if dist < min_dist:
                min_dist = dist
        return min_dist

    @staticmethod
    def calculate_velocity_kmh(
        p1: Tuple[float, float], t1: float, p2: Tuple[float, float], t2: float
    ) -> float:
        """Computes ground velocity in km/h between two timestamped 2D coordinates."""
        dt = t2 - t1
        if dt <= 0.001:
            return 0.0
        distance_meters = math.hypot(p2[0] - p1[0], p2[1] - p1[1])
        velocity_mps = distance_meters / dt
        velocity_kmh = velocity_mps * 3.6
        return round(velocity_kmh, 1)

    def serialize_layout_dto(self) -> Dict[str, Any]:
        """Serializes blueprint for REST / WebSocket delivery to UI clients."""
        return {
            "facility": {
                "name": self.layout.name,
                "width_meters": self.layout.width_meters,
                "height_meters": self.layout.height_meters,
                "grid_step_meters": self.layout.grid_step_meters,
            },
            "boundary": {
                "polygon": self.layout.boundary_polygon,
            },
            "zones": self.layout.zones,
            "tripwires": self.layout.tripwires,
            "cameras": [
                {
                    "id": cam.id,
                    "name": cam.name,
                    "sector": cam.sector,
                    "position": [cam.x, cam.y],
                    "azimuth_deg": cam.azimuth_deg,
                    "fov_deg": cam.fov_deg,
                    "range_meters": cam.range_meters,
                    "fov_cone_polygon": cam.fov_cone_polygon,
                }
                for cam in self.layout.cameras.values()
            ],
        }
