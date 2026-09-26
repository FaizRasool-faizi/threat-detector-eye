"""Dashboard UI Components for Perimeter Situational Awareness."""

from dashboard.components.alert_panel import render_alert_panel
from dashboard.components.event_panel import render_event_panel
from dashboard.components.metrics_panel import render_metrics_panel
from dashboard.components.snapshot_panel import render_snapshot_panel
from dashboard.components.system_panel import render_system_panel
from dashboard.components.video_panel import render_video_panel
from dashboard.components.zone_panel import render_zone_panel

__all__ = [
    "render_video_panel",
    "render_metrics_panel",
    "render_alert_panel",
    "render_event_panel",
    "render_zone_panel",
    "render_snapshot_panel",
    "render_system_panel",
]
