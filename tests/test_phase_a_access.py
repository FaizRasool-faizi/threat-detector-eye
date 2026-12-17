import json

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from src.api.main import create_app
from src.auth import SESSION_COOKIE, hash_password


@pytest.fixture
def secured_client(tmp_path, isolated_test_db, monkeypatch):
    password = "phase-a-test-password"
    hashed = hash_password(password)
    accounts_file = tmp_path / "accounts.json"
    accounts_file.write_text(json.dumps({
        role: {"role": role, "password_hash": hashed}
        for role in ("viewer", "operator", "admin")
    }), encoding="utf-8")
    monkeypatch.setenv("PERIMETER_ACCOUNTS_FILE", str(accounts_file))
    with TestClient(create_app(database=isolated_test_db)) as client:
        yield client, password


def sign_in(client, password, role):
    response = client.post("/api/v1/auth/login", json={"username": role, "password": password})
    assert response.status_code == 200
    assert response.json() == {"username": role, "role": role}
    assert "httponly" in response.headers["set-cookie"].lower()
    return client.cookies.get(SESSION_COOKIE)


def test_unauthenticated_operations_and_websocket_denied(secured_client):
    client, _ = secured_client
    for path in ("cameras", "incidents", "analytics/metrics", "agents/dispatches", "streams/sample-video.mp4"):
        assert client.get(f"/api/v1/{path}").status_code == 401
    assert client.get("/outputs/example.jpg").status_code == 401
    assert client.post("/api/v1/incidents/dispatch-all").status_code == 401
    assert client.get("/healthz").status_code == 200
    with pytest.raises(WebSocketDisconnect) as exc, client.websocket_connect("/api/v1/ws/telemetry"):
        pass
    assert exc.value.code == 1008


def test_role_scope_applies_to_camera_zone_and_incident_actions(secured_client):
    client, password = secured_client
    sign_in(client, password, "viewer")
    assert client.get("/api/v1/cameras").status_code == 200
    assert client.get("/api/v1/incidents").status_code == 200
    assert client.post("/api/v1/incidents/unknown/verify", json={}).status_code == 403
    assert client.post("/api/v1/cameras/cam-01/stop").status_code == 403
    sign_in(client, password, "operator")
    assert client.post("/api/v1/incidents/unknown/verify", json={}).status_code == 422
    assert client.patch("/api/v1/cameras/cam-01", json={}).status_code == 403
    assert client.post("/api/v1/zones", json={}).status_code == 403
    assert client.post("/api/v1/incidents/deduplicate").status_code == 403
    sign_in(client, password, "admin")
    assert client.post("/api/v1/zones", json={}).status_code == 422


def test_login_logout_revocation_and_origin_policy(secured_client):
    client, password = secured_client
    assert client.post("/api/v1/auth/login", json={"username": "admin", "password": "wrong"}).status_code == 401
    token = sign_in(client, password, "viewer")
    assert client.get("/api/v1/auth/me").json()["role"] == "viewer"
    assert client.post("/api/v1/auth/logout", headers={"Origin": "https://untrusted.example"}).status_code == 403
    with client.websocket_connect("/api/v1/ws/telemetry") as socket:
        assert socket.receive_json()["type"] == "TELEMETRY_HEARTBEAT"
    with pytest.raises(WebSocketDisconnect), client.websocket_connect(
        "/api/v1/ws/telemetry", headers={"Origin": "https://untrusted.example"}
    ):
        pass
    assert client.post("/api/v1/auth/logout").status_code == 204
    client.cookies.set(SESSION_COOKIE, token)
    assert client.get("/api/v1/auth/me").status_code == 401


def test_streamlit_login_gates_operational_view(tmp_path, monkeypatch):
    from streamlit.testing.v1 import AppTest

    password = "phase-a-test-password"
    accounts = tmp_path / "accounts.json"
    accounts.write_text(json.dumps({
        "viewer": {"role": "viewer", "password_hash": hash_password(password)}
    }), encoding="utf-8")
    monkeypatch.setenv("PERIMETER_ACCOUNTS_FILE", str(accounts))
    monkeypatch.delenv("PERIMETER_STREAMLIT_SHARED_SESSION", raising=False)
    app = AppTest.from_string("""
import streamlit as st
from dashboard.app import require_dashboard_session
principal = require_dashboard_session()
if principal is not None:
    st.write(f"Operational view for {principal.role.name.lower()}")
""", default_timeout=30).run()
    assert not app.exception
    assert not app.markdown
    app.text_input[0].input("viewer")
    app.text_input[1].input(password)
    app.button[0].click().run()
    assert not app.exception
    assert app.markdown[0].value == "Operational view for viewer"
    next(button for button in app.button if button.label == "Sign out").click().run()
    assert not app.exception
    assert not app.markdown
