"""Perimeter Awareness — Decoupled FastAPI Server and Real-Time Gateway."""

from __future__ import annotations

from contextlib import asynccontextmanager
import logging
from pathlib import Path
from typing import Optional
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

import asyncio
from src.api.routers import analytics, cameras, incidents, streams, tripwires, zones, gis, agents
from src.api.routers.cameras import camera_manager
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
        try:
            database.deduplicate_incidents()
        except Exception as e:
            logger.warning("Could not deduplicate incidents on startup: %s", e)

        try:
            database.dispatch_all_incidents()
        except Exception:
            pass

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

    # Configure CORS for modern web dashboards (React, Next.js, Streamlit, Electron)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Mount static outputs directory for snapshots and evidence
    outputs_dir = get_project_root() / "outputs"
    outputs_dir.mkdir(parents=True, exist_ok=True)
    app.mount("/outputs", StaticFiles(directory=str(outputs_dir)), name="outputs")

    # Mount REST & Streaming routers under /api/v1
    app.include_router(cameras.router, prefix="/api/v1")
    app.include_router(zones.router, prefix="/api/v1")
    app.include_router(tripwires.router, prefix="/api/v1")
    app.include_router(incidents.router, prefix="/api/v1")
    app.include_router(analytics.router, prefix="/api/v1")
    app.include_router(streams.router, prefix="/api/v1")
    app.include_router(gis.router, prefix="/api/v1")
    app.include_router(agents.router, prefix="/api/v1")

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
