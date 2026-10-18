"""Perimeter Analytics & Reporting Engine Package.

Provides event log parsing, operational metric calculation, micro-behavioral
motion vector analytics, dynamic threat prioritization (P0-P4), and report generation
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
from src.analytics.motion_analytics import (
    BehavioralAnomalyType,
    MotionAnalyticsEngine,
    MotionState,
    TrackMotionProfile,
)
from src.analytics.report_generator import ReportGenerator
from src.analytics.threat_engine import (
    THREAT_LEVEL_METADATA,
    ThreatAssessment,
    ThreatEngine,
    ThreatLevel,
)

__all__ = [
    "AnalyticsEngine",
    "AnalyticsResult",
    "BehavioralAnomalyType",
    "ConsistencyReport",
    "DwellAnalytics",
    "EventLogReader",
    "EventRecord",
    "EventTypeMetric",
    "GlobalMetrics",
    "MotionAnalyticsEngine",
    "MotionState",
    "OccupancyAnalytics",
    "PerformanceMetric",
    "ReportGenerator",
    "SeverityMetric",
    "THREAT_LEVEL_METADATA",
    "ThreatAssessment",
    "ThreatEngine",
    "ThreatLevel",
    "TimeAnalytics",
    "TrackMotionProfile",
    "ZoneMetric",
]
