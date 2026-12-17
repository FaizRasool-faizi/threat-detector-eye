"""Regression checks that isolated API apps cannot reach configured storage."""

from fastapi.testclient import TestClient

from src.api import main as api_main
from src.storage.models import CameraRecord


def test_injected_api_database_never_uses_configured_database(
    isolated_test_db, monkeypatch, sign_in_as_admin
):
    configured_db = api_main.db_manager

    def forbidden(*args, **kwargs):
        raise AssertionError("isolated API app accessed configured database")

    # Fail fast if app startup or any mounted database-backed route escapes the
    # injected test database. The shared DB is guarded, not opened or modified.
    for method_name in (
        "init_db",
        "get_connection",
        "list_cameras",
        "list_zones",
        "list_tripwires",
        "list_incidents",
    ):
        monkeypatch.setattr(configured_db, method_name, forbidden)

    for camera_id in ("cam-01", "cam-02", "cam-03", "cam-04"):
        isolated_test_db.register_camera(
            CameraRecord(id=camera_id, name=f"Isolation seed {camera_id}")
        )

    app = api_main.create_app(database=isolated_test_db)
    with TestClient(app) as client:
        sign_in_as_admin(client)
        assert client.get("/api/v1/cameras").status_code == 200
        zones = client.get("/api/v1/zones")
        tripwires = client.get("/api/v1/tripwires")
        assert zones.status_code == 200
        assert tripwires.status_code == 200
        assert zones.json()
        assert tripwires.json()

    assert api_main.camera_manager.db is configured_db
