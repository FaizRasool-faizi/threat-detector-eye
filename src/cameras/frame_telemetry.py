"""Browser annotation encoding, independent of capture, detection and persistence."""

from collections.abc import Mapping, Sequence
from typing import Any

from src.analytics.motion_analytics import TrackMotionProfile
from src.tracking.tracker import TrackedObject
from src.zones.tripwire import Tripwire
from src.zones.zone import Zone
from src.zones.zone_manager import ZoneEvaluationResult


def format_tracks(
    tracked_objects: Sequence[TrackedObject],
    motion_profiles: Mapping[int, TrackMotionProfile],
    zone_eval: ZoneEvaluationResult,
    *,
    w: int,
    h: int,
    highest_threat_str: str | None,
    has_active_breach: bool,
    track_color_map: Mapping[int, str],
    track_plate_map: Mapping[int, dict[str, Any]],
    track_apparel_map: Mapping[int, str],
    track_iff_map: Mapping[int, str],
) -> list[dict[str, Any]]:
    tracks_dto: list[dict[str, Any]] = []
    for trk in tracked_objects:
        x1, y1, x2, y2 = trk.box
        prof = motion_profiles.get(trk.track_id)
        vx, vy = prof.velocity_vector if prof else (0.0, 0.0)
        spd = prof.speed_px_per_sec if prof else 0.0

        # Find zones object is in
        in_zones = zone_eval.object_to_zones.get(trk.track_id, [])

        v_col = track_color_map.get(trk.track_id)
        v_pl = track_plate_map.get(trk.track_id)

        tracks_dto.append({
            "track_id": trk.track_id,
            "class_name": trk.class_name,
            "confidence": round(float(trk.confidence), 2),
            "box": [round(float(x1), 1), round(float(y1), 1), round(float(x2), 1), round(float(y2), 1)],
            "normalized_box": [
                round(float(x1 / w), 4),
                round(float(y1 / h), 4),
                round(float(x2 / w), 4),
                round(float(y2 / h), 4),
            ],
            "velocity": [round(float(vx), 1), round(float(vy), 1)],
            "speed_px_per_sec": round(float(spd), 1),
            "trail": [[round(float(pt[0]), 1), round(float(pt[1]), 1)] for pt in trk.trajectory[-12:]],
            "zones": in_zones,
            "threat_level": highest_threat_str,
            "is_breach": has_active_breach,
            "vehicle_color": v_col,
            "apparel_color": track_apparel_map.get(trk.track_id),
            "iff_status": track_iff_map.get(trk.track_id),
            "license_plate": v_pl.get("plate_number") if v_pl else None,
            "license_plate_confidence": v_pl.get("confidence") if v_pl else None,
        })
    return tracks_dto


def format_zones(zones: Sequence[Zone]) -> list[dict[str, Any]]:
    zones_dto: list[dict[str, Any]] = []
    for z in zones:
        zd = z.to_dict()
        zones_dto.append({
            "id": zd["id"],
            "name": zd["name"],
            "tier": zd.get("tier", "TRANSIT_CORRIDOR"),
            "polygon": zd["polygon"],
            "coordinate_mode": zd["coordinate_mode"],
            "color": zd.get("color", [0, 255, 0]),
            "active": zd.get("active", True),
        })
    return zones_dto


def format_tripwires(tripwires: Sequence[Tripwire]) -> list[dict[str, Any]]:
    tripwires_dto: list[dict[str, Any]] = []
    for tw in tripwires:
        twd = tw.to_dict()
        pts = twd.get("line_coordinates", [])
        p_start = pts[0] if len(pts) > 0 else [0.0, 0.5]
        p_end = pts[1] if len(pts) > 1 else [1.0, 0.5]
        tripwires_dto.append({
            "id": twd["id"],
            "name": twd["name"],
            "start": p_start,
            "end": p_end,
            "coordinate_mode": twd.get("coordinate_mode", "normalized"),
            "direction": str(twd.get("directional_vector", "INBOUND")),
            "severity": twd.get("severity", "HIGH"),
            "active": twd.get("active", True),
        })
    return tripwires_dto
