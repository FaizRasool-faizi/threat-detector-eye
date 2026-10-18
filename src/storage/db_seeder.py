"""Database Seeder for Perimeter Security Zones and Virtual Tripwires.

Seeds default zone and tripwire configurations into SQLite if the tables are empty,
ensuring consistent multi-stage defense tiers across all registered cameras.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from src.storage.db_manager import DatabaseManager
from src.storage.models import CameraRecord, TripwireRecord, ZoneRecord, utc_now_iso
from src.utils.config_loader import load_yaml, load_zones_config

logger = logging.getLogger(__name__)


def seed_default_zones_and_tripwires(db: Optional[DatabaseManager] = None) -> None:
    """Seed cameras, zones, and tripwires from configuration files if database tables are unpopulated."""
    db_mgr = db or DatabaseManager.get_instance()

    existing_cameras = db_mgr.list_cameras()
    existing_zones = db_mgr.list_zones()
    existing_tripwires = db_mgr.list_tripwires()

    now = utc_now_iso()

    # 0. Seed Cameras if empty
    if not existing_cameras:
        default_cameras = [
            CameraRecord(
                id="cam-01",
                name="Main Plaza (North) // CAM-01",
                location="Sector 1 - North Boundary",
                stream_url="recordings/input/sample_perimeter.mp4",
                source_type="file",
                status="ONLINE",
                fps_target=25.0,
                is_enabled=True,
                created_at=now,
                updated_at=now,
            ),
            CameraRecord(
                id="cam-02",
                name="East Gate Checkpoint // CAM-02",
                location="Sector 2 - East Gate Checkpoint",
                stream_url="recordings/input/sample_perimeter.mp4",
                source_type="file",
                status="ONLINE",
                fps_target=25.0,
                is_enabled=True,
                created_at=now,
                updated_at=now,
            ),
            CameraRecord(
                id="cam-03",
                name="West Path (Perimeter) // CAM-03",
                location="Sector 3 - West Perimeter Path",
                stream_url="recordings/input/sample_perimeter.mp4",
                source_type="file",
                status="ONLINE",
                fps_target=25.0,
                is_enabled=True,
                created_at=now,
                updated_at=now,
            ),
            CameraRecord(
                id="cam-04",
                name="South Entrance (Restricted) // CAM-04",
                location="Sector 4 - South Sterile Buffer",
                stream_url="recordings/input/sample_perimeter.mp4",
                source_type="file",
                status="ONLINE",
                fps_target=25.0,
                is_enabled=True,
                created_at=now,
                updated_at=now,
            ),
        ]
        for cam in default_cameras:
            try:
                db_mgr.register_camera(cam)
                logger.info("Seeded default camera '%s' (%s)", cam.id, cam.name)
            except Exception as e:
                logger.warning("Could not seed default camera '%s': %s", cam.id, e)

    if existing_zones and existing_tripwires and existing_cameras:
        logger.debug(
            "Database already populated: %d cameras, %d zones, %d tripwires.",
            len(existing_cameras),
            len(existing_zones),
            len(existing_tripwires),
        )
        return

    # 1. Seed Zones if empty
    if not existing_zones:
        zones_cfg = load_zones_config()
        raw_zones = zones_cfg.get("zones", [])

        # Default camera mapping for zones
        default_cam_ids = ["cam-01", "cam-02", "cam-03", "cam-04"]

        for idx, z in enumerate(raw_zones):
            zid = z.get("id", f"zone_{idx+1}")
            # Map zone to registered cameras (e.g. cam-01 and cam-02 get perimeter zones)
            cam_id = z.get("camera_id")
            if not cam_id or cam_id.startswith("CAM-"):
                cam_id = default_cam_ids[idx % len(default_cam_ids)]

            record = ZoneRecord(
                id=zid,
                name=z.get("name", zid),
                camera_id=cam_id,
                description=z.get("description", ""),
                coordinate_mode=z.get("coordinate_mode", "normalized"),
                zone_type=z.get("zone_type", "transit"),
                security_level=z.get("security_level", "NORMAL"),
                max_dwell_seconds=float(z.get("max_dwell_seconds", 30.0)),
                max_occupancy=int(z.get("max_occupancy", 10)),
                polygon=z.get("polygon", []),
                color=z.get("color", [0, 220, 0]),
                active=bool(z.get("active", True)),
                created_at=now,
                updated_at=now,
            )
            try:
                db_mgr.register_zone(record)
                logger.info("Seeded zone '%s' (%s) for camera '%s'", record.id, record.name, record.camera_id)
            except Exception as e:
                logger.warning("Could not seed zone '%s': %s", zid, e)

    # 2. Seed Tripwires if empty
    if not existing_tripwires:
        zones_cfg = load_zones_config()
        raw_tripwires = zones_cfg.get("tripwires", [])

        default_cam_ids = ["cam-01", "cam-02", "cam-03", "cam-04"]

        for idx, tw in enumerate(raw_tripwires):
            tw_id = tw.get("id", f"tw_{idx+1}")
            cam_id = tw.get("camera_id")
            if not cam_id or cam_id.startswith("CAM-"):
                cam_id = default_cam_ids[idx % len(default_cam_ids)]

            record = TripwireRecord(
                id=tw_id,
                name=tw.get("name", tw_id),
                camera_id=cam_id,
                description=tw.get("description", ""),
                coordinate_mode=tw.get("coordinate_mode", "normalized"),
                line_coordinates=tw.get("line_coordinates", []),
                directional_vector=tw.get("directional_vector", "INBOUND"),
                severity=tw.get("severity", "HIGH"),
                active=bool(tw.get("active", True)),
                created_at=now,
                updated_at=now,
            )
            try:
                db_mgr.register_tripwire(record)
                logger.info(
                    "Seeded tripwire '%s' (%s) for camera '%s'",
                    record.id,
                    record.name,
                    record.camera_id,
                )
            except Exception as e:
                logger.warning("Could not seed tripwire '%s': %s", tw_id, e)
