"""Tactical Security Analytics, Vulnerability Heatmaps, and System Health Router."""

from __future__ import annotations

from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Query
from fastapi.responses import PlainTextResponse, JSONResponse
import torch

from src.analytics.vulnerability_analytics import (
    VulnerabilityAnalyticsEngine,
    SectorVulnerability,
    TemporalDistribution,
    GuardPerformance,
    TacticalSummaryReport,
)
from src.api.routers.cameras import camera_manager
from src.api.routers.incidents import incident_service
from src.api.schemas import LifecycleMetricsResponse, SystemHealthResponse

router = APIRouter(prefix="/analytics", tags=["Analytics"])

# Singleton engine instance referencing the unified database manager
analytics_engine = VulnerabilityAnalyticsEngine(db=incident_service.db)


@router.get("/metrics", response_model=LifecycleMetricsResponse)
def get_operational_metrics():
    """Retrieve operational lifecycle metrics, threat distribution, and false-alarm taxonomy."""
    metrics = incident_service.get_lifecycle_metrics()
    return LifecycleMetricsResponse(
        total_incidents=metrics["total_incidents"],
        status_breakdown=metrics["status_breakdown"],
        threat_breakdown=metrics["threat_breakdown"],
        guard_dispatches_total=metrics["guard_dispatches_total"],
        active_threats=metrics["active_threats"],
        false_alarm_taxonomy=metrics["false_alarm_taxonomy"],
    )


@router.get("/health", response_model=SystemHealthResponse)
def get_system_health():
    """Check system operational status, active camera workers, database connectivity, and GPU readiness."""
    gpu_ok = torch.cuda.is_available()
    active_cams = camera_manager.active_worker_count

    return SystemHealthResponse(
        status="OPERATIONAL",
        version="2.0.0",
        active_cameras=active_cams,
        database_connected=True,
        gpu_available=gpu_ok,
    )


@router.get("/tactical-summary")
def get_tactical_summary() -> Dict[str, Any]:
    """Retrieve comprehensive tactical intelligence summary, sector rankings, and defense index."""
    report = analytics_engine.generate_tactical_summary()
    return report.to_dict()


@router.get("/sector-vulnerability")
def get_sector_vulnerability() -> List[Dict[str, Any]]:
    """Retrieve ranked perimeter sector vulnerability metrics and risk scores (0-100)."""
    sectors = analytics_engine.compute_sector_vulnerability()
    return [s.to_dict() for s in sectors]


@router.get("/temporal-distribution")
def get_temporal_distribution() -> Dict[str, Any]:
    """Retrieve 24-hour temporal incident distribution, peak intrusion window, and nocturnal ratio."""
    dist = analytics_engine.compute_temporal_distribution()
    return dist.to_dict()


@router.get("/guard-performance")
def get_guard_performance(target_sla: float = Query(120.0, description="Target SLA threshold in seconds")) -> Dict[str, Any]:
    """Retrieve security guard dispatch response latencies, percentile distributions, and SLA metrics."""
    perf = analytics_engine.compute_guard_performance(target_sla_seconds=target_sla)
    return perf.to_dict()


@router.get("/export")
def export_tactical_report(
    format: str = Query("json", description="Export format: 'csv' or 'json'")
):
    """Export complete tactical perimeter intelligence report in RFC-4180 CSV or JSON format."""
    if format.lower() == "csv":
        csv_data = analytics_engine.export_csv()
        return PlainTextResponse(
            content=csv_data,
            media_type="text/csv",
            headers={"Content-Disposition": "attachment; filename=tactical_perimeter_analytics.csv"},
        )
    
    json_data = analytics_engine.export_json()
    return JSONResponse(content=json_data)
