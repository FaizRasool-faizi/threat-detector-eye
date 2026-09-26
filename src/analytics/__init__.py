"""Perimeter Analytics & Reporting Engine Package.

Provides event log parsing, operational metric calculation, and report generation
for perimeter awareness situational monitoring.
"""

from src.analytics.analytics_engine import (
    AnalyticsEngine,
    AnalyticsResult,
    ConsistencyReport,
    DwellAnalytics,
    EventTypeMetric,
    GlobalMetrics,
    OccupancyAnalytics,
    PerformanceMetric,
    SeverityMetric,
    TimeAnalytics,
    ZoneMetric,
)
from src.analytics.event_reader import EventLogReader, EventRecord
from src.analytics.report_generator import ReportGenerator

__all__ = [
    "EventRecord",
    "EventLogReader",
    "AnalyticsEngine",
    "AnalyticsResult",
    "GlobalMetrics",
    "EventTypeMetric",
    "SeverityMetric",
    "ZoneMetric",
    "DwellAnalytics",
    "OccupancyAnalytics",
    "TimeAnalytics",
    "PerformanceMetric",
    "ConsistencyReport",
    "ReportGenerator",
]
