"""Enterprise Security Operations Center (SOC) Perimeter Monitoring Dashboard.

Streamlit-based operator interface translating computer vision detection, tracking,
and spatial state machines into an intuitive, non-technical security control-room
experience with live video surveillance, active alert center, evidence archive,
audio alerts, and operational analytics.
"""

import os
from pathlib import Path
import sys
import time
import warnings

# Suppress minor Streamlit deprecation warnings
warnings.filterwarnings("ignore")

# Ensure project root is in sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import streamlit as st

from dashboard.components import (
    render_alert_center,
    render_analytics_view,
    render_audio_controller,
    render_event_timeline,
    render_evidence_viewer,
    render_investigation_workspace,
    render_header,
    render_live_monitor,
    render_camera_wall,
    render_perimeter_map,
    render_notification_tray,
    render_summary_cards,
    render_system_health,
    render_zone_panel,
)
from dashboard.services.dashboard_state import DashboardState
from dashboard.services.pipeline_service import PipelineService
from dashboard.utils.event_display import mask_rtsp_url
from src.auth import SESSION_COOKIE, SESSION_SECONDS, Role, SessionStore, authenticate, load_accounts
from src.storage.db_manager import db_manager
from src.utils.config_loader import (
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
            max_recent_snapshots=dash_cfg.get("max_recent_snapshots", 12),
        )
    if "pipeline_service" not in st.session_state:
        st.session_state.pipeline_service = None
    if "is_running" not in st.session_state:
        st.session_state.is_running = False


def require_dashboard_session():
    """Authenticate before loading any operational data into Streamlit widgets."""
    if os.getenv("PERIMETER_STREAMLIT_SHARED_SESSION") == "1":
        token = st.context.cookies.get(SESSION_COOKIE)
        sessions = SessionStore(db_manager)
        principal = sessions.identify(token)
        if principal:
            st.sidebar.caption(f"{principal.username} · {principal.role.name.lower()}")
            st.sidebar.caption("Simulated dispatch")
            if not st.sidebar.button("Sign out"):
                return principal
            sessions.revoke(token)
        pipeline = st.session_state.get("pipeline_service")
        if pipeline is not None:
            pipeline.close()
        st.session_state.clear()
        st.link_button("Sign in to Perimeter Awareness", "/")
        return None

    principal = st.session_state.get("operator")
    if principal and time.time() < st.session_state.get("operator_expires", 0):
        st.sidebar.caption(f"{principal.username} · {principal.role.name.lower()}")
        st.sidebar.caption("Simulated dispatch")
        if not st.sidebar.button("Sign out"):
            return principal
    if principal:
        pipeline = st.session_state.get("pipeline_service")
        if pipeline is not None:
            pipeline.close()
        st.session_state.clear()
        st.rerun()

    st.title("Sign in to Perimeter Awareness")
    with st.form("perimeter_sign_in", clear_on_submit=True):
        username = st.text_input("Username", max_chars=128)
        password = st.text_input("Password", type="password", max_chars=256)
        if st.form_submit_button("Sign in"):
            principal = authenticate(load_accounts(), username, password)
            if principal is not None:
                st.session_state.operator = principal
                st.session_state.operator_expires = time.time() + SESSION_SECONDS
                st.rerun()
            st.error("Invalid username or password.")
    return None


def main() -> None:
    """Main security monitoring dashboard execution cycle."""
    st.set_page_config(
        page_title="Perimeter Situational Awareness — Security Operations",
        page_icon="🛡️",
        layout="wide",
        initial_sidebar_state="expanded",
    )

    principal = require_dashboard_session()
    if principal is None:
        return
    can_operate = principal.role >= Role.OPERATOR
    can_configure = principal.role >= Role.ADMIN

    settings = load_settings()
    events_cfg = load_events_config()
    zones_cfg = load_zones_config()
    dash_cfg = settings.get("dashboard", {})

    init_session_state(settings)
    state: DashboardState = st.session_state.dashboard_state

    # ---------------------------------------------------------
    # SIDEBAR CONTROLS
    # ---------------------------------------------------------
    st.sidebar.markdown(
        """
        <div style="display: flex; align-items: center; gap: 10px; margin-bottom: 8px;">
            <span style="font-size: 26px;">🛡️</span>
            <div>
                <div style="font-size: 18px; font-weight: 800; color: #f8fafc;">PERIMETER OPS</div>
                <div style="font-size: 11px; color: #94a3b8;">CONTROL ROOM CONSOLE</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.sidebar.markdown("---")

    # Camera / Source Selection
    st.sidebar.subheader("📹 Camera Source")
    source_type_options = ["Mobile RTSP / IP Stream", "Hardware Camera", "Recorded Video File"]
    default_idx = 0
    if dash_cfg.get("default_source_type") == "webcam":
        default_idx = 1
    elif dash_cfg.get("default_source_type") == "recorded":
        default_idx = 2

    # Source Type Selection
    source_choice = st.sidebar.radio(
        "Source Type",
        source_type_options,
        index=default_idx,
        disabled=not can_configure,
    )
    if not can_configure:
        source_choice = source_type_options[default_idx]

    # Automatically stop and reset previous pipeline and state when user switches camera source
    if "current_source_choice" not in st.session_state:
        st.session_state.current_source_choice = source_choice
    elif st.session_state.current_source_choice != source_choice:
        if st.session_state.pipeline_service is not None:
            st.session_state.pipeline_service.close()
            st.session_state.pipeline_service = None
        st.session_state.is_running = False
        state.reset()
        st.session_state.current_source_choice = source_choice

    source_val = ""
    source_key = "rtsp"
    if source_choice == "Mobile RTSP / IP Stream":
        source_key = "rtsp"
        default_rtsp = dash_cfg.get("default_rtsp_url", "rtsp://192.168.100.42:8554/live/0")
        source_val = st.sidebar.text_input("RTSP Stream URL", value=default_rtsp, type="password") if can_configure else default_rtsp
    elif source_choice == "Hardware Camera":
        source_key = "webcam"
        default_cam = int(dash_cfg.get("default_webcam_index", 0))
        source_val = st.sidebar.number_input("Camera Device Index", min_value=0, max_value=10, value=default_cam) if can_configure else default_cam
    else:
        source_key = "recorded"
        default_vid = dash_cfg.get("default_recorded_path", "recordings/input/sample_perimeter.mp4")
        source_val = st.sidebar.text_input("Video File Path", value=default_vid) if can_configure else default_vid

    # Zone Presets tailored to camera context
    st.sidebar.markdown("---")
    st.sidebar.subheader("📐 Perimeter Zone Preset")
    zone_preset_options = [
        "Room / Office Camera Perimeter",
        "Outdoor Walkway (Courtyard Demo)",
        "Wide Angle Full Surveillance",
    ]
    default_preset_idx = 0 if source_choice in ("Mobile RTSP / IP Stream", "Hardware Camera") else 1
    selected_preset = st.sidebar.selectbox("Active Zone Configuration", zone_preset_options, index=default_preset_idx, disabled=not can_configure)
    if not can_configure:
        selected_preset = zone_preset_options[default_preset_idx]

    # Dynamic zones configuration tailored to the scene
    if selected_preset == "Room / Office Camera Perimeter":
        active_zones_cfg = {
            "zones": [
                {
                    "id": "zone_office_workspace",
                    "name": "Office Workspace Area",
                    "description": "General office workspace and desk transit corridor",
                    "coordinate_mode": "normalized",
                    "zone_type": "transit",
                    "security_level": "NORMAL",
                    "max_dwell_seconds": 15.0,
                    "max_occupancy": 5,
                    "polygon": [[0.06, 0.25], [0.94, 0.25], [0.94, 0.98], [0.06, 0.98]],
                    "color": [0, 220, 0],
                    "active": True,
                },
                {
                    "id": "zone_restricted_desk",
                    "name": "Restricted Secure Area",
                    "description": "Restricted access zone around secure desk / doorway",
                    "coordinate_mode": "normalized",
                    "zone_type": "restricted",
                    "security_level": "HIGH_SECURITY",
                    "max_dwell_seconds": 5.0,
                    "max_occupancy": 2,
                    "polygon": [[0.35, 0.18], [0.70, 0.18], [0.70, 0.65], [0.35, 0.65]],
                    "color": [0, 0, 240],
                    "active": True,
                },
            ]
        }
    elif selected_preset == "Wide Angle Full Surveillance":
        active_zones_cfg = {
            "zones": [
                {
                    "id": "zone_general_perimeter",
                    "name": "General Monitored Perimeter",
                    "description": "Full view general monitoring boundary",
                    "coordinate_mode": "normalized",
                    "zone_type": "transit",
                    "security_level": "NORMAL",
                    "max_dwell_seconds": 20.0,
                    "max_occupancy": 8,
                    "polygon": [[0.05, 0.10], [0.95, 0.10], [0.95, 0.98], [0.05, 0.98]],
                    "color": [0, 220, 0],
                    "active": True,
                },
                {
                    "id": "zone_inner_restricted",
                    "name": "Restricted Inner Core",
                    "description": "High security center zone",
                    "coordinate_mode": "normalized",
                    "zone_type": "restricted",
                    "security_level": "HIGH_SECURITY",
                    "max_dwell_seconds": 5.0,
                    "max_occupancy": 3,
                    "polygon": [[0.25, 0.30], [0.75, 0.30], [0.75, 0.80], [0.25, 0.80]],
                    "color": [0, 0, 240],
                    "active": True,
                },
            ]
        }
    else:
        active_zones_cfg = zones_cfg

    st.sidebar.markdown("---")
    st.sidebar.subheader("🕹️ Execution Controls")

    c_start, c_stop = st.sidebar.columns(2)
    c_pause, c_reset = st.sidebar.columns(2)

    start_clicked = c_start.button("▶ START", use_container_width=True, type="primary", disabled=not can_operate)
    stop_clicked = c_stop.button("⏹ STOP", use_container_width=True, disabled=not can_operate)
    pause_clicked = c_pause.button("⏸ PAUSE", use_container_width=True, disabled=not can_operate)
    reset_clicked = c_reset.button("🔄 RESET", use_container_width=True, disabled=not can_operate)

    st.sidebar.markdown("---")
    st.sidebar.subheader("🔊 Audio Alerts")
    sound_toggle = st.sidebar.toggle("Enable Security Chime", value=state.sound_enabled)
    state.sound_enabled = sound_toggle

    with st.sidebar.expander("⚙️ Advanced Detection Settings", expanded=False):
        conf_thresh = st.slider(
            "Sensitivity Threshold",
            min_value=0.10,
            max_value=1.0,
            value=float(settings.get("detection", {}).get("confidence_threshold", 0.35)),
            step=0.05,
            disabled=not can_configure,
        )
        show_zones = st.checkbox("Render Perimeter Zones", value=dash_cfg.get("show_zones", True))
        show_tracking = st.checkbox("Render Subject Tracking", value=dash_cfg.get("show_tracking", True))
        show_alerts = st.checkbox("Render Live Visual Alerts", value=dash_cfg.get("show_alerts", True))
        save_snapshots = st.checkbox("Save Photographic Evidence", value=dash_cfg.get("save_snapshots", True), disabled=not can_configure)
        logging_enabled = st.checkbox("Enable Security Audit Logging", value=dash_cfg.get("logging_enabled", True), disabled=not can_configure)
    if not can_configure:
        conf_thresh = float(settings.get("detection", {}).get("confidence_threshold", 0.35))
        save_snapshots = dash_cfg.get("save_snapshots", True)
        logging_enabled = dash_cfg.get("logging_enabled", True)

    # ---------------------------------------------------------
    # CONTROL LOGIC
    # ---------------------------------------------------------
    if can_operate and reset_clicked:
        if st.session_state.pipeline_service is not None:
            st.session_state.pipeline_service.close()
            st.session_state.pipeline_service = None
        st.session_state.is_running = False
        state.reset()
        st.rerun()

    if can_operate and stop_clicked:
        if st.session_state.pipeline_service is not None:
            st.session_state.pipeline_service.close()
            st.session_state.pipeline_service = None
        st.session_state.is_running = False
        state.running = False
        state.stopped = True
        st.rerun()

    if can_operate and pause_clicked:
        st.session_state.is_running = False
        state.running = False
        state.paused = True
        st.rerun()

    if can_operate and start_clicked:
        try:
            # Cleanly close previous pipeline and reset previous session state
            if st.session_state.pipeline_service is not None:
                st.session_state.pipeline_service.close()
                st.session_state.pipeline_service = None
            state.reset()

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
                zones_config=active_zones_cfg,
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
            clean_err = f"Failed to connect to camera source ({mask_rtsp_url(str(source_val))}): {exc}"
            state.add_error(clean_err)
            st.sidebar.error(clean_err)

    # Track currently selected source in state
    state.source_type = source_key
    state.source_val = str(source_val)

    # ---------------------------------------------------------
    # PROCESS ACTIVE FRAME BEFORE RENDERING
    # ---------------------------------------------------------
    if st.session_state.is_running and st.session_state.pipeline_service is not None:
        pipeline: PipelineService = st.session_state.pipeline_service
        frame_result = pipeline.process_frame()
        if frame_result is not None:
            state.update_from_pipeline_result(frame_result, events_cfg)
        else:
            state.running = False
            state.completed = True
            st.session_state.is_running = False
            pipeline.close()

    # ---------------------------------------------------------
    # MAIN DASHBOARD VIEW
    # ---------------------------------------------------------
    # 1. Top Enterprise SOC Header
    render_header(state)

    # 2. Audio Chime Controller (Plays sound if new alert triggered)
    render_audio_controller(state)

    # 3. Notification Tray / Triage Drawer
    render_notification_tray(state)

    if state.pipeline_errors:
        for err in state.pipeline_errors[-2:]:
            st.error(f"⚠️ {err}")

    # 4. Top Operational Summary KPI Cards
    render_summary_cards(state)

    st.markdown("<div style='margin-top: 14px;'></div>", unsafe_allow_html=True)

        # 5. Core Operational Views (Tabs)
    tab_monitor, tab_gis, tab_evidence, tab_analytics, tab_health = st.tabs([
        "📹 Live Surveillance & Alert Center",
        "🗺️ 2D Facility Perimeter GIS",
        "🔍 Forensic Investigation & Evidence Workspace",
        "📊 Security Analytics",
        "🛡️ System Health",
    ])

    with tab_monitor:
        col_video, col_alerts = st.columns([7, 5])

        with col_video:
            wall_toggle = st.radio(
                "Video Wall Mode",
                options=["Tactical Multi-Camera Wall", "Single Feed Spotlight", "2D Perimeter GIS Blueprint"],
                horizontal=True,
                label_visibility="collapsed",
                key="soc_display_mode_radio",
            )
            if wall_toggle == "Tactical Multi-Camera Wall":
                render_camera_wall(state)
            elif wall_toggle == "2D Perimeter GIS Blueprint":
                render_perimeter_map(state)
            else:
                render_live_monitor(state)

        with col_alerts:
            render_alert_center(state, can_acknowledge=can_operate)

        st.markdown("---")
        render_zone_panel(state)

        st.markdown("---")
        render_event_timeline(state)

    with tab_gis:
        render_perimeter_map(state)

    with tab_evidence:
        render_investigation_workspace(state, principal=principal)

    with tab_analytics:
        render_analytics_view(state)

    with tab_health:
        render_system_health(state, settings=settings)

    # Continuous frame loop
    if st.session_state.is_running:
        time.sleep(0.01)
        st.rerun()


if __name__ == "__main__":
    main()
