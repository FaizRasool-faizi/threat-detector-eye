"""Start a loopback-only API with temporary evidence and a disposable Viewer."""

import argparse
import json
import os
import sys
import threading
import time
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageDraw
import uvicorn

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from src.api.main import create_app
from src.auth import hash_password
from src.cameras.camera_manager import CameraManager
from src.cameras.pipeline_coordinator import PipelineCoordinator
from src.incidents.incident_service import IncidentService
from src.storage.db_manager import DatabaseManager
from src.storage.models import CameraRecord, IncidentRecord
from src.utils.config_loader import load_settings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("port", type=int)
    args = parser.parse_args()
    output = args.directory / "evidence"
    output.mkdir()
    image_path = output / "synthetic.jpg"
    image = Image.new("RGB", (96, 64), (24, 36, 52))
    ImageDraw.Draw(image).rectangle((24, 16, 71, 47), outline=(255, 210, 60), width=3)
    image.save(image_path)

    manifest = args.directory / "accounts.json"
    manifest.write_text(json.dumps({
        "fixture-viewer": {
            "role": "viewer",
            "password_hash": hash_password(os.environ["PHASE_B_FIXTURE_PASSWORD"]),
        }
    }), encoding="utf-8")
    os.environ.update(
        PERIMETER_ACCOUNTS_FILE=str(manifest),
        PERIMETER_ALLOWED_ORIGINS="",
        PERIMETER_SECURE_COOKIES="0",
    )

    database = DatabaseManager(args.directory / "browser.sqlite")
    # The API seeds the configured zones and tripwires on startup.
    for camera_id in ("cam-01", "cam-02", "cam-03", "cam-04"):
        database.register_camera(CameraRecord(
            id=camera_id, name=f"Fixture {camera_id}", is_enabled=False,
        ))
    IncidentService(db=database).create_or_update_incident(IncidentRecord(
        id="phase-b-evidence", camera_id="cam-01", event_type="CI_SYNTHETIC_EVIDENCE",
        timestamp=time.time(), snapshot_path=image_path.name,
    ), camera_id="cam-01")
    settings = load_settings()
    settings["hardware"]["arduino"]["enabled"] = False
    settings["outputs"]["snapshot_output_dir"] = str(output)
    with patch("src.cameras.pipeline_coordinator.load_settings", return_value=settings):
        pipeline = PipelineCoordinator(db=database, camera_manager=CameraManager(db=database))
    app = create_app(database=database, evidence_root=output, start_background_services=False)
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=args.port))

    def stop_when_parent_exits():
        sys.stdin.read()
        server.should_exit = True

    threading.Thread(target=stop_when_parent_exits, daemon=True).start()
    try:
        with patch.object(PipelineCoordinator, "get_instance", return_value=pipeline):
            server.run()
    finally:
        pipeline.stop()


if __name__ == "__main__":
    main()
