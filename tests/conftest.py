"""Shared fixtures for isolated API and data-producing tests."""

from __future__ import annotations

import os

import pytest
from fastapi.testclient import TestClient

from src.api.main import create_app
from src.auth import SESSION_COOKIE, Principal, Role
from src.storage.db_manager import DatabaseManager, db_manager


@pytest.fixture
def sign_in_as_admin():
    """Authenticate pre-existing route tests without coupling them to password setup."""
    def sign_in(client):
        token = client.app.state.sessions.issue(Principal("test-admin", Role.ADMIN))
        client.cookies.set(SESSION_COOKIE, token)
    return sign_in


@pytest.fixture(autouse=True)
def block_configured_database_access(monkeypatch):
    """Fail tests that reach the configured runtime DB instead of an injected DB."""
    def forbidden(*args, **kwargs):
        raise AssertionError("test accessed configured runtime database")

    monkeypatch.setattr(db_manager, "init_db", forbidden)
    monkeypatch.setattr(db_manager, "get_connection", forbidden)


@pytest.fixture
def isolated_test_db(tmp_path):
    """A per-test SQLite database, never the configured application database."""
    database = DatabaseManager(db_path=tmp_path / "perimeter_test.db")
    try:
        yield database
    finally:
        database.close()


@pytest.fixture
def isolated_api_client(isolated_test_db, sign_in_as_admin):
    """FastAPI client with isolated storage and background workers disabled."""
    app = create_app(database=isolated_test_db)
    with TestClient(app) as client:
        sign_in_as_admin(client)
        yield client


@pytest.fixture
def started_api_client_factory(sign_in_as_admin):
    """Create started clients for tests that supply their own temporary DB."""
    clients = []

    def start(database):
        client = TestClient(create_app(database=database))
        client.__enter__()
        clients.append(client)
        sign_in_as_admin(client)
        return client

    try:
        yield start
    finally:
        for client in reversed(clients):
            client.__exit__(None, None, None)


def pytest_configure(config):
    config.addinivalue_line(
        "markers",
        "physical: requires access to a physical camera or external live stream",
    )


def pytest_collection_modifyitems(config, items):
    """Keep physical-device checks opt-in; mocked RTSP/webcam tests remain normal tests."""
    if os.environ.get("RUN_PHYSICAL_TESTS") == "1":
        return
    skip_physical = pytest.mark.skip(reason="set RUN_PHYSICAL_TESTS=1 to run physical-device tests")
    for item in items:
        if "physical" in item.keywords:
            item.add_marker(skip_physical)
