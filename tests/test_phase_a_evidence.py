import json
import os
import shutil
import socket
import subprocess
import threading
import time
from pathlib import Path

import httpx
import pytest
import uvicorn
from fastapi.testclient import TestClient

from src.api.main import create_app
from src.auth import hash_password
from src.incidents.incident_service import IncidentService
from src.storage.models import IncidentRecord


@pytest.fixture
def evidence_app(tmp_path, monkeypatch, isolated_test_db):
    evidence_root = tmp_path / "outputs"
    evidence_root.mkdir()
    public_media = evidence_root / "snapshot.jpg"
    public_media.write_bytes(b"\xff\xd8\xff\xd9")
    private_media = tmp_path / "private.jpg"
    private_media.write_bytes(b"outside evidence root")
    manifest = tmp_path / "accounts.json"
    manifest.write_text(json.dumps({
        "viewer": {"role": "viewer", "password_hash": hash_password("phase-a-test-password")}
    }), encoding="utf-8")
    monkeypatch.setenv("PERIMETER_ACCOUNTS_FILE", str(manifest))
    return create_app(database=isolated_test_db, evidence_root=evidence_root), public_media, private_media


def _sign_in(client):
    response = client.post("/api/v1/auth/login", json={
        "username": "viewer", "password": "phase-a-test-password",
    })
    assert response.status_code == 200


def test_evidence_requires_session_and_cannot_escape_root(evidence_app):
    app, media, private = evidence_app
    with TestClient(app) as client:
        service = IncidentService(db=app.state.database)
        for identifier, path in (("safe-evidence", media), ("outside-evidence", private)):
            service.create_or_update_incident(IncidentRecord(
                id=identifier, camera_id="cam-01", event_type=identifier,
                timestamp=time.time(), snapshot_path=str(path),
            ), camera_id="cam-01")
        assert client.get("/outputs/snapshot.jpg").status_code == 401
        assert client.get("/api/v1/incidents/safe-evidence/snapshot").status_code == 401
        _sign_in(client)
        safe = client.get("/api/v1/incidents/safe-evidence/snapshot")
        assert safe.content == media.read_bytes()
        assert safe.headers["cache-control"] == "private, no-store"
        assert client.get("/outputs/").status_code == 404
        assert client.get("/outputs/%2e%2e/private.jpg").status_code == 404
        assert client.get("/api/v1/incidents/outside-evidence/snapshot").status_code == 404
        assert client.get("/api/v1/incidents/outside-evidence/dossier/html").status_code == 404
        response = client.get("/outputs/snapshot.jpg", headers={"Range": "bytes=0-1"})
        assert response.status_code == 206
        assert response.content == media.read_bytes()[:2]
        assert client.post("/api/v1/auth/logout").status_code == 204
        assert client.get("/outputs/snapshot.jpg").status_code == 401


def test_vite_forwards_authenticated_evidence_on_nonstandard_port(evidence_app, tmp_path):
    app, media, _ = evidence_app
    frontend = Path(__file__).resolve().parents[1] / "frontend"
    vite = frontend / "node_modules/vite/bin/vite.js"
    node = shutil.which("node")
    if node is None or not vite.is_file():
        pytest.skip("Node and installed frontend dependencies are required for the proxy test")
    upstream = socket.socket()
    upstream.bind(("127.0.0.1", 0))
    upstream.listen(128)
    api_port = upstream.getsockname()[1]
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        proxy_port = probe.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, log_level="error", access_log=False))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [upstream]}, daemon=True)
    thread.start()
    target = f"http://127.0.0.1:{api_port}"
    proxy = f"http://127.0.0.1:{proxy_port}"
    deadline = time.monotonic() + 45
    try:
        while not server.started and thread.is_alive() and time.monotonic() < deadline:
            time.sleep(0.05)
        assert server.started
        assert httpx.get(target + "/healthz", timeout=8, trust_env=False).status_code == 200
        with (tmp_path / "vite.log").open("w+", encoding="utf-8") as log:
            process = subprocess.Popen(
                [node, str(vite), "--port", str(proxy_port), "--strictPort"],
                cwd=frontend, env={**os.environ, "PERIMETER_API_ORIGIN": target},
                stdout=log, stderr=subprocess.STDOUT,
            )
            try:
                with httpx.Client(base_url=proxy, timeout=8, trust_env=False) as client:
                    while time.monotonic() < deadline and process.poll() is None:
                        try:
                            if client.get("/").status_code == 200:
                                break
                        except httpx.TransportError:
                            time.sleep(0.1)
                    else:
                        log.seek(0)
                        pytest.fail(f"Vite did not start: {log.read()}")
                    assert api_port != 8001 and api_port != proxy_port
                    assert client.get("/outputs/snapshot.jpg").status_code == 401
                    login = client.post("/api/v1/auth/login", headers={"Origin": proxy}, json={
                        "username": "viewer", "password": "phase-a-test-password",
                    })
                    assert login.status_code == 200
                    assert client.get("/outputs/snapshot.jpg").content == media.read_bytes()
                    assert client.post("/api/v1/auth/logout", headers={"Origin": proxy}).status_code == 204
                    assert client.get("/outputs/snapshot.jpg").status_code == 401
            finally:
                process.terminate()
                process.wait(timeout=10)
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        upstream.close()
