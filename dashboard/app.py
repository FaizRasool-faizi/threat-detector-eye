"""Real-Time Perimeter Monitoring Dashboard.

Streamlit-based operator monitoring interface providing live annotated video streams,
real-time track visualization, polygon zone occupancy, operational telemetry,
event logs, and automated evidence galleries.
"""

from pathlib import Path
import sys
import time

# Ensure project root is in sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import streamlit as st

from dashboard.components import (
    render_alert_panel,
    render_event_panel,
    render_metrics_panel,
    render_snapshot_panel,
    render_system_panel,
    render_video_panel,
    render_zone_panel,
)
from dashboard.services.dashboard_state import DashboardState
from dashboard.services.pipeline_service import PipelineService
from src.utils.config_loader import (
    get_project_root,
    load_events_config,
    load_settings,
    load_zones_config,
)


def init_session_state(settings: dict) -> None:
    """Initialize persistent Streamlit session state."""
    dash_cfg = settings.get("dashboard", {})
    if "dashboard_state" not in st.session_state:
        st.session_state.dashboard_state = DashboardState(
            max_recent_events=dash_cfg.get("max_recent_events", 50),
            max_recent_snapshots=dash_cfg.get("max_recent_snapshots", 8),
        )
    if "pipeline_service" not in st.session_state:
        st.session_state.pipeline_service = None
    if "is_running" not in st.session_state:
        st.session_state.is_running = False


def main() -> None:
    """Main dashboard application layout and execution cycle."""
    st.set_page_config(
        page_title="Perimeter Situational Awareness Monitor",
        page_icon="🛡️",
        layout="wide",
        initial_sidebar_state="expanded",
    )

    settings = load_settings()
    events_cfg = load_events_config()
    zones_cfg = load_zones_config()
    dash_cfg = settings.get("dashboard", {})

    init_session_state(settings)
    state: DashboardState = st.session_state.dashboard_state

    # ---------------------------------------------------------
    # SIDEBAR CONTROLS
    # ---------------------------------------------------------
    st.sidebar.title("🛡️ Perimeter Monitor")
    st.sidebar.markdown("---")

    # Source Selection
    st.sidebar.subheader("Video Source")
    source_type_options = ["Recorded Video", "Webcam", "RTSP / IP Stream"]
    default_idx = 0
    if dash_cfg.get("default_source_type") == "webcam":
        default_idx = 1
    elif dash_cfg.get("default_source_type") == "rtsp":
        default_idx = 2

    source_choice = st.sidebar.radio(
        "Source Type",
        source_type_options,
        index=default_idx,
    )

    source_val = ""
    source_key = "recorded"
    if source_choice == "Recorded Video":
        source_key = "recorded"
        default_vid = dash_cfg.get("default_recorded_path", "recordings/input/sample_perimeter.mp4")
        source_val = st.sidebar.text_input("Video File Path", value=default_vid)
    elif source_choice == "Webcam":
        source_key = "webcam"
        default_cam = int(dash_cfg.get("default_webcam_index", 0))
        source_val = st.sidebar.number_input("Camera Index", min_value=0, max_value=10, value=default_cam)
    else:
        source_key = "rtsp"
        default_rtsp = dash_cfg.get("default_rtsp_url", "rtsp://192.168.1.100:8554/live")
        source_val = st.sidebar.text_input("RTSP / IP URL", value=default_rtsp)

    st.sidebar.markdown("---")
    st.sidebar.subheader("Execution Controls")

    c_start, c_stop = st.sidebar.columns(2)
    c_pause, c_reset = st.sidebar.columns(2)

    start_clicked = c_start.button("▶ START", use_container_width=True, type="primary")
    stop_clicked = c_stop.button("⏹ STOP", use_container_width=True)
    pause_clicked = c_pause.button("⏸ PAUSE", use_container_width=True)
    reset_clicked = c_reset.button("🔄 RESET", use_container_width=True)

    st.sidebar.markdown("---")
    st.sidebar.subheader("Overlay Configuration")

    conf_thresh = st.sidebar.slider(
        "Detection Confidence",
        min_value=0.10,
        max_value=1.0,
        value=float(settings.get("detection", {}).get("confidence_threshold", 0.35)),
        step=0.05,
    )
    show_zones = st.sidebar.checkbox("Render Zones", value=dash_cfg.get("show_zones", True))
    show_tracking = st.sidebar.checkbox("Render Tracking & Trails", value=dash_cfg.get("show_tracking", True))
    show_alerts = st.sidebar.checkbox("Render Alert Banners", value=dash_cfg.get("show_alerts", True))
    save_snapshots = st.sidebar.checkbox("Capture Alert Snapshots", value=dash_cfg.get("save_snapshots", True))
    logging_enabled = st.sidebar.checkbox("Enable Structured Logging", value=dash_cfg.get("logging_enabled", True))

    # ---------------------------------------------------------
    # CONTROL LOGIC
    # ---------------------------------------------------------
    if reset_clicked:
        if st.session_state.pipeline_service is not None:
            st.session_state.pipeline_service.close()
            st.session_state.pipeline_service = None
        st.session_state.is_running = False
        state.reset()
        st.rerun()

    if stop_clicked:
        if st.session_state.pipeline_service is not None:
            st.session_state.pipeline_service.close()
            st.session_state.pipeline_service = None
        st.session_state.is_running = False
        state.running = False
        state.stopped = True
        st.rerun()

    if pause_clicked:
        st.session_state.is_running = False
        state.running = False
        state.paused = True
        st.rerun()

    if start_clicked:
        try:
            state.source_type = source_key
            state.source_val = str(source_val)
            pipeline = PipelineService(
                source=source_val,
                source_type=source_key,
                confidence_threshold=conf_thresh,
                show_zones=show_zones,
                show_tracking=show_tracking,
                show_alerts=show_alerts,
                save_snapshots=save_snapshots,
                logging_enabled=logging_enabled,
                settings=settings,
                events_config=events_cfg,
                zones_config=zones_cfg,
            )
            pipeline.initialize()
            st.session_state.pipeline_service = pipeline
            st.session_state.is_running = True
            state.running = True
            state.stopped = False
            state.paused = False
            state.completed = False
            state.connection_status = "CONNECTED"
        except Exception as exc:
            state.connection_status = "FAILED"
            state.running = False
            state.stopped = True
            st.session_state.is_running = False
            state.add_error(f"Failed to connect to {source_key.upper()} source ({source_val}): {exc}")
            st.sidebar.error(f"Source Connection Failed: {exc}")

    # Track currently selected source in state
    state.source_type = source_key
    state.source_val = str(source_val)

    # ---------------------------------------------------------
    # MAIN MONITORING DASHBOARD LAYOUT
    # ---------------------------------------------------------
    status_label = "READY"
    status_color = "#38bdf8"
    if state.running:
        status_label = "RUNNING"
        status_color = "#22c55e"
    elif state.paused:
        status_label = "PAUSED"
        status_color = "#f59e0b"
    elif state.completed:
        status_label = "COMPLETED"
        status_color = "#94a3b8"
    elif state.stopped:
        status_label = "STOPPED"
        status_color = "#ef4444"

    conn_color = "#22c55e" if state.connection_status == "CONNECTED" else ("#ef4444" if state.connection_status == "FAILED" else "#38bdf8")

    # Header with Status Indicator and Source Telemetry
    st.markdown(
        f"""
        <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px; flex-wrap: wrap; gap: 10px;">
            <div>
                <h1 style="margin: 0; font-size: 26px;">PERIMETER AWARENESS MONITOR</h1>
                <div style="font-size: 13px; color: #94a3b8; margin-top: 4px;">
                    Source: <code>{state.source_val}</code> &nbsp;|&nbsp; Type: <strong style="color: #f8fafc;">{state.source_type.upper()}</strong>
                </div>
            </div>
            <div style="display: flex; gap: 8px; align-items: center;">
                <span style="
                    background: rgba(255,255,255,0.06);
                    border: 1px solid {conn_color};
                    color: {conn_color};
                    padding: 4px 10px;
                    border-radius: 4px;
                    font-weight: 700;
                    font-size: 11px;
                ">FEED: {state.connection_status}</span>
                <span style="
                    background: rgba(255,255,255,0.06);
                    border: 1px solid {status_color};
                    color: {status_color};
                    padding: 4px 12px;
                    border-radius: 4px;
                    font-weight: 700;
                    font-size: 12px;
                ">● {status_label}</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if state.pipeline_errors:
        for err in state.pipeline_errors[-3:]:
            st.error(f"⚠️ {err}")


    # Top KPI Metrics Placeholder
    metrics_placeholder = st.empty()
    render_metrics_panel(state, metrics_placeholder)

    st.markdown("---")

    # Live Video + Active Alerts Columns
    col_video, col_alerts = st.columns([7, 3])

    with col_video:
        video_placeholder = st.empty()
        render_video_panel(state, video_placeholder)

    with col_alerts:
        alerts_placeholder = st.empty()
        render_alert_panel(state, alerts_placeholder)

    # Zones and Snapshots Row
    st.markdown("---")
    col_zones, col_snaps = st.columns([6, 4])

    with col_zones:
        zones_placeholder = st.empty()
        render_zone_panel(state, zones_placeholder)

    with col_snaps:
        snaps_placeholder = st.empty()
        render_snapshot_panel(state, snaps_placeholder)

    # Event History and System Diagnostics Row
    st.markdown("---")
    events_placeholder = st.empty()
    render_event_panel(state, events_placeholder)

    st.markdown("---")
    system_placeholder = st.empty()
    render_system_panel(state, system_placeholder, settings)

    # ---------------------------------------------------------
    # CONTINUOUS FRAME PROCESSING CYCLE
    # ---------------------------------------------------------
    if st.session_state.is_running and st.session_state.pipeline_service is not None:
        pipeline: PipelineService = st.session_state.pipeline_service

        frame_result = pipeline.process_frame()
        if frame_result is not None:
            # Update state with frame results
            state.update_from_pipeline_result(frame_result, events_cfg)

            # Re-render dynamic components
            render_metrics_panel(state, metrics_placeholder)
            render_video_panel(state, video_placeholder)
            render_alert_panel(state, alerts_placeholder)
            render_zone_panel(state, zones_placeholder)
            render_event_panel(state, events_placeholder)

            # Trigger next frame step
            time.sleep(0.01)
            st.rerun()
        else:
            # Stream EOF reached or ended
            state.running = False
            state.completed = True
            st.session_state.is_running = False
            pipeline.close()
            st.rerun()


if __name__ == "__main__":
    main()
