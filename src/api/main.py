"""Perimeter Awareness — Decoupled FastAPI Server and Real-Time Gateway."""

from __future__ import annotations

from contextlib import asynccontextmanager
import logging
import os
from pathlib import Path
from typing import Optional
from fastapi import FastAPI, Request
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

import asyncio
from src.api.routers import analytics, cameras, incidents, streams, tripwires, zones, gis, agents
from src.api.access import AccessPolicy, allowed_origins, router as auth_router
from src.api.evidence import evidence_response
from src.api.routers.cameras import camera_manager
from src.auth import SessionStore, load_accounts
from src.cameras.pipeline_coordinator import PipelineCoordinator
from src.storage.db_seeder import seed_default_zones_and_tripwires
from src.storage.db_manager import DatabaseManager, db_manager
from src.utils.config_loader import get_project_root

logger = logging.getLogger("perimeter_awareness.api")


def _bind_test_database(database: DatabaseManager):
    """Bind module-level route services to an injected test database temporarily.

    Route handlers currently use module-level services. Keep their public behavior,
    but redirect all database-backed handlers during an isolated TestClient lifespan.
    Such clients must run serially in-process because the route services are shared.
    """
    previous = (
        camera_manager.db,
        incidents.incident_service.db,
        analytics.analytics_engine.db,
        zones.db_manager,
        tripwires.db_manager,
    )
    camera_manager.db = database
    incidents.incident_service.db = database
    analytics.analytics_engine.db = database
    zones.db_manager = database
    tripwires.db_manager = database
    return previous


def _restore_test_database(previous) -> None:
    (
        camera_manager.db,
        incidents.incident_service.db,
        analytics.analytics_engine.db,
        zones.db_manager,
        tripwires.db_manager,
    ) = previous


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifecycle manager handling startup initialization and graceful shutdown."""
    logger.info("Initializing Perimeter Awareness Tactical Gateway...")
    database = app.state.database
    isolated = app.state.isolated_database
    previous_bindings = _bind_test_database(database) if isolated else None
    coordinator = None
    try:
        database.init_db()
        app.state.sessions.initialize()
        app.state.accounts = load_accounts()
        try:
            seed_default_zones_and_tripwires(database)
        except Exception as e:
            logger.warning("Could not seed default zones and tripwires: %s", e)

        if app.state.start_background_services:
            try:
                results = camera_manager.start_all_enabled()
                logger.info("Autostarted %d active cameras: %s", len(results), list(results.keys()))
            except Exception as e:
                logger.warning("Could not autostart cameras on startup: %s", e)

            coordinator = PipelineCoordinator.get_instance()
            try:
                coordinator.start(asyncio.get_running_loop())
                logger.info("Computer Vision Pipeline Coordinator started.")
            except Exception as e:
                logger.error("Failed to start PipelineCoordinator: %s", e, exc_info=True)

        yield
    finally:
        logger.info("Shutting down Perimeter Awareness Tactical Gateway...")
        if coordinator is not None:
            coordinator.stop()
        if isolated or app.state.start_background_services:
            camera_manager.stop_all()
        if previous_bindings is not None:
            _restore_test_database(previous_bindings)


def create_app(
    database: Optional[DatabaseManager] = None,
    *,
    start_background_services: Optional[bool] = None,
    evidence_root: Path | None = None,
) -> FastAPI:
    """Create the API application.

    Production defaults to the configured database and background services. Tests
    can inject a temporary DatabaseManager; background camera/pipeline services are
    disabled in that mode unless explicitly enabled.
    """
    isolated_database = database is not None
    if database is None:
        database = db_manager
    if start_background_services is None:
        start_background_services = not isolated_database

    app = FastAPI(
        title="Perimeter Awareness — Autonomous Tactical Defense Gateway",
        description=(
            "Enterprise-grade, GPU-accelerated REST API and WebSocket real-time gateway "
            "for perimeter surveillance, multi-camera streaming, virtual tripwires, "
            "spatial zone intrusion defense, and tactical guard dispatch."
        ),
        version="2.0.0",
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )
    app.state.database = database
    app.state.isolated_database = isolated_database
    app.state.start_background_services = start_background_services
    app.state.sessions = SessionStore(database)

    origins = allowed_origins()
    app.add_middleware(AccessPolicy, origins=origins)
    if origins:
        app.add_middleware(
            CORSMiddleware, allow_origins=origins, allow_credentials=True,
            allow_methods=["GET", "HEAD", "POST", "PATCH", "DELETE"],
            allow_headers=["Content-Type"],
        )

    if evidence_root is None:
        evidence_root = Path(os.getenv("PERIMETER_EVIDENCE_ROOT") or get_project_root() / "outputs")
    app.state.evidence_root = evidence_root.resolve()

    @app.api_route("/outputs/{artifact:path}", methods=["GET", "HEAD"], include_in_schema=False)
    def get_output(artifact: str):
        return evidence_response(app.state.evidence_root, artifact)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, exc: RequestValidationError):
        if request.url.path.rstrip("/") == "/api/v1/auth/login":
            return JSONResponse({"detail": "Invalid login input"}, status_code=422)
        return await request_validation_exception_handler(request, exc)

    # Mount REST & Streaming routers under /api/v1
    app.include_router(cameras.router, prefix="/api/v1")
    app.include_router(zones.router, prefix="/api/v1")
    app.include_router(tripwires.router, prefix="/api/v1")
    app.include_router(incidents.router, prefix="/api/v1")
    app.include_router(analytics.router, prefix="/api/v1")
    app.include_router(streams.router, prefix="/api/v1")
    app.include_router(gis.router, prefix="/api/v1")
    app.include_router(agents.router, prefix="/api/v1")
    app.include_router(auth_router)

    @app.get("/healthz", tags=["System"])
    def health():
        return {"status": "ok"}

    @app.get("/", tags=["System"])
    def root():
        """Root API metadata and documentation links."""
        return {
            "name": "Perimeter Awareness Tactical Gateway",
            "version": "2.0.0",
            "status": "OPERATIONAL",
            "docs": "/docs",
            "redoc": "/redoc",
            "api_prefix": "/api/v1",
        }

    return app


# Application entry point for Uvicorn
app = create_app()
