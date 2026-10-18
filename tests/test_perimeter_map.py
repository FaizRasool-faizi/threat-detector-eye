"""
Unit and Integration Tests for Task 15: Interactive Facility Perimeter 2D GIS Map.
Verifies geometry projection, camera FOV cones, distance/velocity mathematics, and GIS API endpoints.
"""

import math
import pytest
from src.utils.geometry_projection import CameraGISNode, FacilityLayout, PerimeterGISProjector


@pytest.fixture
def client(isolated_api_client):
    return isolated_api_client


def test_camera_gis_node_fov_cone():
    """Verifies that camera FOV cone polygon forms a valid closed arc."""
    cam = CameraGISNode(
        id="test-cam",
        name="Test Camera",
        sector="SEC-NORTH",
        x=50.0,
        y=50.0,
        azimuth_deg=90.0,    # Facing East
        fov_deg=60.0,
        range_meters=40.0,
    )
    poly = cam.fov_cone_polygon
    assert len(poly) >= 10
    # First and last points must be the camera origin
    assert poly[0] == (50.0, 50.0)
    assert poly[-1] == (50.0, 50.0)
    
    # Check that points extend Eastwards (X > 50.0)
    for pt in poly[1:-1]:
        assert pt[0] > 50.0


def test_camera_detection_projection():
    """Verifies normalized camera coordinates map to expected physical ground coordinates."""
    cam = CameraGISNode(
        id="test-cam",
        name="Test Camera",
        sector="SEC-NORTH",
        x=100.0,
        y=100.0,
        azimuth_deg=0.0,     # Facing North
        fov_deg=80.0,
        range_meters=50.0,
        mount_height_meters=4.0,
    )
    # Center-bottom detection (u=0.5, v=1.0) -> closest point right in front of camera
    gx, gy = cam.project_detection(0.5, 1.0)
    assert math.isclose(gx, 100.0, abs_tol=1.0)
    assert gy < 100.0   # North is Y-
    
    # Horizon detection (v=0.0) -> furthest point
    gx_far, gy_far = cam.project_detection(0.5, 0.0)
    assert math.isclose(gx_far, 100.0, abs_tol=1.0)
    assert gy_far < gy  # Further North than near point


def test_perimeter_projector_loading_and_proximity():
    """Verifies layout loading and fence proximity calculations."""
    projector = PerimeterGISProjector.get_instance()
    assert projector.layout.width_meters >= 100.0
    assert projector.layout.height_meters >= 100.0
    assert len(projector.layout.cameras) >= 4

    # Point right near North boundary (10.0, 10.0) -> (190.0, 10.0)
    prox = projector.calculate_fence_proximity(50.0, 12.0)
    assert math.isclose(prox, 2.0, abs_tol=0.2)

    # Point deep inside facility
    prox_center = projector.calculate_fence_proximity(100.0, 75.0)
    assert prox_center > 30.0


def test_velocity_calculation():
    """Verifies physical velocity calculation in km/h."""
    p1 = (10.0, 10.0)
    p2 = (10.0, 20.0)  # 10 meters distance
    # 10 meters in 2 seconds = 5 m/s = 18.0 km/h
    v = PerimeterGISProjector.calculate_velocity_kmh(p1, 0.0, p2, 2.0)
    assert math.isclose(v, 18.0, abs_tol=0.2)

    # Zero time delta
    v_zero = PerimeterGISProjector.calculate_velocity_kmh(p1, 1.0, p2, 1.0)
    assert v_zero == 0.0


def test_api_gis_layout(client):
    """Verifies GET /api/v1/gis/layout returns valid blueprint metadata."""
    resp = client.get("/api/v1/gis/layout")
    assert resp.status_code == 200
    data = resp.json()
    assert "facility" in data
    assert "boundary" in data
    assert "zones" in data
    assert "tripwires" in data
    assert "cameras" in data
    assert len(data["cameras"]) >= 4
    
    first_cam = data["cameras"][0]
    assert "fov_cone_polygon" in first_cam
    assert len(first_cam["fov_cone_polygon"]) > 5


def test_api_gis_projection(client):
    """Verifies POST /api/v1/gis/project converts coordinates with proximity."""
    payload = {
        "camera_id": "cam-01",
        "u": 0.5,
        "v": 0.5,
    }
    resp = client.post("/api/v1/gis/project", json=payload)
    assert resp.status_code == 200
    data = resp.json()
    assert data["camera_id"] == "cam-01"
    assert "ground_x_meters" in data
    assert "ground_y_meters" in data
    assert "fence_proximity_meters" in data
    assert data["fence_proximity_meters"] >= 0.0


def test_api_gis_tracks(client):
    """Verifies GET /api/v1/gis/tracks returns tactical active tracks."""
    resp = client.get("/api/v1/gis/tracks")
    assert resp.status_code == 200
    tracks = resp.json()
    assert len(tracks) >= 1
    t = tracks[0]
    assert "track_id" in t
    assert "threat_level" in t
    assert "ground_x_meters" in t
    assert "ground_y_meters" in t


def test_generate_map_svg():
    """Verifies that SVG markup renders correctly with layers, cones, and tracks."""
    from dashboard.components.perimeter_map import _generate_map_svg
    projector = PerimeterGISProjector.get_instance()
    layout = projector.layout
    
    mock_tracks = [
        {
            "track_id": 99,
            "object_class": "PERSON",
            "threat_level": "P0",
            "x": 45.0,
            "y": 30.0,
            "vx": 0.5,
            "vy": -0.2,
            "is_breaching": True,
        }
    ]
    
    svg = _generate_map_svg(
        layout=layout,
        tracks=mock_tracks,
        selected_camera_id="cam-01",
        active_alarm_cam_id="cam-01",
        show_fov=True,
        show_zones=True,
        show_tripwires=True,
        show_grid=True,
        show_vectors=True,
    )
    
    assert "<svg" in svg
    assert "</svg>" in svg
    assert "cam-01" in svg.lower()
    assert "#99 PERSON" in svg
    assert "tactical-grid" in svg


def test_render_perimeter_map_component():
    """Verifies render_perimeter_map initializes without errors."""
    from dashboard.components.perimeter_map import render_perimeter_map
    from dashboard.services.dashboard_state import DashboardState
    
    state = DashboardState()
    # Should execute without throwing any exception
    render_perimeter_map(state)
