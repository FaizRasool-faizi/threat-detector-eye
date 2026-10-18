"""Dashboard UI Components for Perimeter Situational Awareness."""

from dashboard.components.alert_center import render_alert_center
from dashboard.components.alert_panel import render_alert_panel
from dashboard.components.analytics_view import render_analytics_view
from dashboard.components.audio_alert import render_audio_controller
from dashboard.components.camera_wall import render_camera_wall
from dashboard.components.event_panel import render_event_panel
from dashboard.components.event_timeline import render_event_timeline
from dashboard.components.evidence_viewer import render_evidence_viewer
from dashboard.components.investigation_workspace import render_investigation_workspace
from dashboard.components.header import render_header
from dashboard.components.live_monitor import render_live_monitor
from dashboard.components.metrics_panel import render_metrics_panel
from dashboard.components.notification_tray import render_notification_tray
from dashboard.components.perimeter_map import render_perimeter_map
from dashboard.components.snapshot_panel import render_snapshot_panel
from dashboard.components.summary_cards import render_summary_cards
from dashboard.components.system_health import render_system_health
from dashboard.components.system_panel import render_system_panel
from dashboard.components.video_panel import render_video_panel
from dashboard.components.zone_panel import render_zone_panel

__all__ = [
    # Upgraded Security Operations Components
    "render_header",
    "render_summary_cards",
    "render_live_monitor",
    "render_camera_wall",
    "render_perimeter_map",
    "render_alert_center",
    "render_notification_tray",
    "render_audio_controller",
    "render_event_timeline",
    "render_evidence_viewer",
    "render_investigation_workspace",
    "render_analytics_view",
    "render_system_health",
    # Legacy Compatibility Exports
    "render_video_panel",
    "render_metrics_panel",
    "render_alert_panel",
    "render_event_panel",
    "render_zone_panel",
    "render_snapshot_panel",
    "render_system_panel",
]