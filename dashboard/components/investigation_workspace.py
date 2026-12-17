"""Forensic Incident Investigation & Evidence Dossier Workspace Component (Task 16).

Provides an enterprise-grade forensic investigation environment:
- Sub-50ms multi-parameter incident search (camera, zone, tripwire, threat level, status, time range, keyword)
- Cryptographic SHA-256 chain-of-custody verification
- Visual evidence inspector (high-res snapshots, crops, and replayable 5s MP4 clips)
- Intruder trajectory vector reconstruction (SVG)
- Tactical guard dispatch & operator lifecycle audit log
- One-click court-admissible standalone HTML dossier generation
"""

from __future__ import annotations

import json
import os
from dataclasses import replace
from pathlib import Path
import time
from typing import Any, Dict, List, Optional
from PIL import Image
import streamlit as st

from dashboard.services.dashboard_state import DashboardState
from dashboard.utils.event_display import (
    get_event_display_info,
    get_severity_color,
)
from src.analytics.dossier_generator import ForensicDossierGenerator
from src.api.evidence import evidence_candidate
from src.auth import Principal, Role
from src.incidents.incident_service import IncidentService
from src.incidents.schemas import (
    DispatchGuardRequest,
    FalseAlarmRequest,
    ResolveIncidentRequest,
)
from src.storage.db_manager import db_manager
from src.storage.models import IncidentRecord
from src.utils.config_loader import get_project_root


def _get_threat_badge(threat_level: str) -> str:
    color_map = {
        "P0": ("#ef4444", "#450a0a"),
        "P1": ("#f97316", "#431407"),
        "P2": ("#f59e0b", "#451a03"),
        "P3": ("#3b82f6", "#172554"),
        "P4": ("#10b981", "#064e3b"),
    }
    fg, bg = color_map.get(threat_level, ("#94a3b8", "#1e293b"))
    return f"""<span style="background:{bg};color:{fg};border:1px solid {fg};padding:2px 8px;border-radius:4px;font-weight:700;font-size:12px;letter-spacing:0.5px;">{threat_level}</span>"""


def _get_status_badge(status_str: str) -> str:
    color_map = {
        "DETECTED": ("#e2e8f0", "#334155"),
        "VERIFIED": ("#38bdf8", "#082f49"),
        "GUARD_DISPATCHED": ("#f59e0b", "#451a03"),
        "RESOLVED": ("#10b981", "#064e3b"),
        "FALSE_ALARM": ("#94a3b8", "#1e293b"),
    }
    fg, bg = color_map.get(status_str, ("#94a3b8", "#1e293b"))
    return f"""<span style="background:{bg};color:{fg};border:1px solid {fg};padding:2px 8px;border-radius:4px;font-weight:600;font-size:11px;">{status_str}</span>"""


def render_investigation_workspace(
    state: DashboardState,
    container: Optional[Any] = None,
    incident_service: Optional[IncidentService] = None,
    principal: Principal | None = None,
) -> None:
    """Render the forensic incident investigation and dossier workspace."""
    ctx = container or st
    service = incident_service or IncidentService(db=db_manager)
    can_operate = principal is not None and principal.role >= Role.OPERATOR
    evidence_root = Path(os.getenv("PERIMETER_EVIDENCE_ROOT") or get_project_root() / "outputs").resolve()

    def contained_path(location: str | None) -> str | None:
        candidate = evidence_candidate(evidence_root, location) if location else None
        return str(candidate) if candidate else None

    ctx.markdown(
        """
        <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:12px;">
            <h2 style="margin:0;color:#f8fafc;font-size:22px;letter-spacing:-0.5px;">
                🔍 Forensic Incident Investigation & Evidence Dossier Workspace
            </h2>
            <span style="background:#0f172a;border:1px solid #3b82f6;color:#60a5fa;padding:4px 10px;border-radius:6px;font-family:monospace;font-size:12px;">
                CHAIN OF CUSTODY: ACTIVE SHA-256
            </span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # -------------------------------------------------------------------------
    # 1. Forensic Multi-Parameter Filter Bar
    # -------------------------------------------------------------------------
    with ctx.expander("🔎 Multi-Parameter Search & Filter Engine", expanded=True):
        f_col1, f_col2, f_col3, f_col4 = st.columns([4, 2, 2, 2])

        with f_col1:
            search_query = st.text_input(
                "Keyword Search",
                value="",
                placeholder="Search Incident ID, notes, zone, tripwire, object class...",
                help="Full-text forensic filter across IDs, notes, and metadata",
            )
        with f_col2:
            all_cams = ["ALL"]
            try:
                cams = db_manager.list_cameras()
                all_cams.extend([c.id for c in cams])
            except Exception:
                pass
            sel_cam = st.selectbox("Camera Sensor", options=all_cams, index=0)
        with f_col3:
            threat_opts = ["ALL", "P0", "P1", "P2", "P3", "P4"]
            sel_threat = st.selectbox("Threat Level", options=threat_opts, index=0)
        with f_col4:
            status_opts = ["ALL", "DETECTED", "VERIFIED", "GUARD_DISPATCHED", "RESOLVED", "FALSE_ALARM"]
            sel_status = st.selectbox("Lifecycle Status", options=status_opts, index=0)

        f_col5, f_col6, f_col7 = st.columns([3, 3, 4])
        with f_col5:
            class_opts = ["ALL", "person", "vehicle", "car", "truck", "motorcycle", "dog", "animal"]
            sel_class = st.selectbox("Target Classification", options=class_opts, index=0)
        with f_col6:
            limit = st.slider("Result Limit", min_value=10, max_value=200, value=50, step=10)
        with f_col7:
            st.markdown("<div style='margin-top:28px;'></div>", unsafe_allow_html=True)
            run_btn = st.button("⚡ Execute Forensic Query", use_container_width=True, type="primary")

    # -------------------------------------------------------------------------
    # 2. Database Query Execution & Latency Benchmark
    # -------------------------------------------------------------------------
    t_start = time.perf_counter()
    cam_filter = None if sel_cam == "ALL" else sel_cam
    threat_filter = None if sel_threat == "ALL" else sel_threat
    status_filter = None if sel_status == "ALL" else sel_status
    class_filter = None if sel_class == "ALL" else sel_class
    kw_filter = search_query.strip() if search_query.strip() else None

    incidents = service.search_incidents(
        camera_id=cam_filter,
        threat_level=threat_filter,
        status=status_filter,
        object_class=class_filter,
        query=kw_filter,
        limit=limit,
    )
    query_latency_ms = (time.perf_counter() - t_start) * 1000

    # Display Query Stats Header
    latency_color = "#10b981" if query_latency_ms < 50.0 else "#f59e0b"
    ctx.markdown(
        f"""
        <div style="display:flex;align-items:center;gap:12px;margin:8px 0 16px 0;background:#0d1527;padding:8px 14px;border-radius:6px;border:1px solid #1e293b;">
            <span style="color:#94a3b8;font-size:13px;">Found <b>{len(incidents)}</b> matching incidents</span>
            <span style="color:#334155;">|</span>
            <span style="color:{latency_color};font-family:monospace;font-size:12px;font-weight:600;">
                ⚡ Query Latency: {query_latency_ms:.2f} ms (Target &lt; 50 ms: {"PASSED" if query_latency_ms < 50.0 else "SUB-OPTIMAL"})
            </span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if not incidents:
        ctx.info("No security incidents matched the specified forensic criteria.")
        return

    # -------------------------------------------------------------------------
    # 3. Two-Column Workspace Layout (Selector & Forensic Dossier Inspector)
    # -------------------------------------------------------------------------
    col_list, col_detail = ctx.columns([4, 6])

    # Incident Selection List
    with col_list:
        st.markdown("#### 📁 Incident Evidence Records")
        
        # Build options map
        incident_labels = {}
        for inc in incidents:
            dt = time.strftime("%H:%M:%S", time.localtime(inc.timestamp))
            label = f"[{inc.threat_level}] {inc.id} | {inc.event_type} ({inc.status}) - {dt}"
            incident_labels[label] = inc.id

        selected_label = st.selectbox(
            "Select Incident to Inspect",
            options=list(incident_labels.keys()),
            key="investigation_selected_incident_label",
        )
        selected_id = incident_labels[selected_label]
        selected_inc = next(i for i in incidents if i.id == selected_id)
        selected_inc = replace(
            selected_inc,
            snapshot_path=contained_path(selected_inc.snapshot_path),
            thumbnail_path=contained_path(selected_inc.thumbnail_path),
            video_clip_path=contained_path(selected_inc.video_clip_path),
        )

        # Quick Incident Table / Summary Card
        st.markdown(
            f"""
            <div style="background:#0f172a;border:1px solid #1e293b;border-radius:8px;padding:12px;margin-top:10px;">
                <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
                    <span style="font-weight:700;color:#f8fafc;font-size:14px;">{selected_inc.id}</span>
                    <div>
                        {_get_threat_badge(selected_inc.threat_level)}
                        {_get_status_badge(selected_inc.status)}
                    </div>
                </div>
                <div style="font-size:12px;color:#94a3b8;line-height:1.6;">
                    <div><b>Event Type:</b> <code style="color:#60a5fa;">{selected_inc.event_type}</code></div>
                    <div><b>Sensor:</b> <code>{selected_inc.camera_id}</code> | <b>Target:</b> <code>{selected_inc.object_class} (Track #{selected_inc.track_id})</code></div>
                    <div><b>Zone / Tripwire:</b> {selected_inc.zone_id or 'N/A'} / {selected_inc.tripwire_id or 'N/A'}</div>
                    <div><b>Breach Time:</b> {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(selected_inc.timestamp))}</div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        # Mini Gallery of Search Results
        st.markdown("<div style='margin-top:14px;font-size:13px;font-weight:600;color:#cbd5e1;'>Recent Incident Snapshots:</div>", unsafe_allow_html=True)
        thumb_cols = st.columns(3)
        for idx, inc in enumerate(incidents[:6]):
            t_col = thumb_cols[idx % 3]
            with t_col:
                snapshot = contained_path(inc.snapshot_path)
                if snapshot and Path(snapshot).is_file():
                    try:
                        im = Image.open(snapshot)
                        st.image(im, use_container_width=True, caption=f"{inc.id} ({inc.threat_level})")
                    except Exception:
                        st.caption(f"{inc.id}")
                else:
                    st.caption(f"No snap: {inc.id}")

    # -------------------------------------------------------------------------
    # 4. Deep Forensic Dossier Inspection Pane
    # -------------------------------------------------------------------------
    with col_detail:
        st.markdown("#### 🛡️ Tamper-Evident Forensic Dossier")

        # Fetch audits and build dossier
        audits = service.get_audit_history(selected_inc.id)
        dossier = ForensicDossierGenerator.build_dossier_data(selected_inc, audits)
        integ = dossier["integrity"]
        kin = dossier["kinetics"]

        # Cryptographic Chain of Custody Banner
        st.markdown(
            f"""
            <div style="background:#080d1a;border-left:4px solid #10b981;border-radius:6px;padding:10px 14px;margin-bottom:12px;border-top:1px solid #1e293b;border-right:1px solid #1e293b;border-bottom:1px solid #1e293b;">
                <div style="display:flex;align-items:center;justify-content:space-between;">
                    <span style="font-weight:700;color:#10b981;font-size:12px;letter-spacing:0.5px;">
                        🔒 CRYPTOGRAPHIC INTEGRITY: {integ['verification_status']}
                    </span>
                    <span style="color:#64748b;font-size:11px;">SHA-256 ROOT DIGEST</span>
                </div>
                <div style="font-family:monospace;font-size:11px;color:#94a3b8;word-break:break-all;margin-top:4px;">
                    {integ['chain_of_custody_hash']}
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        # Tabs for Visual Evidence, Trajectory, and Audit Trail
        d_tab_visual, d_tab_traj, d_tab_kinetics, d_tab_audit = st.tabs([
            "📸 Photographic & Video Evidence",
            "🗺️ Intruder Trajectory Vector",
            "⚡ Tactical Kinetics",
            "📜 Chain of Custody Audits",
        ])

        with d_tab_visual:
            v_col1, v_col2 = st.columns(2)
            with v_col1:
                st.markdown("**High-Resolution Breach Snapshot**")
                if selected_inc.snapshot_path and Path(selected_inc.snapshot_path).is_file():
                    try:
                        im = Image.open(selected_inc.snapshot_path)
                        st.image(im, use_container_width=True, caption=f"SHA-256: {integ['snapshot_sha256'][:16]}...")
                    except Exception as e:
                        st.warning(f"Error loading image: {e}")
                else:
                    st.info("No photographic snapshot registered for this incident.")

            with v_col2:
                st.markdown("**5-Second Incident MP4 Clip**")
                if selected_inc.video_clip_path and Path(selected_inc.video_clip_path).is_file():
                    try:
                        st.video(selected_inc.video_clip_path)
                        st.caption(f"SHA-256: {integ['clip_sha256'][:16]}...")
                    except Exception as e:
                        st.warning(f"Error loading video clip: {e}")
                else:
                    st.markdown(
                        f"""
                        <div style="background:#0f172a;border:1px dashed #334155;border-radius:8px;padding:30px 16px;text-align:center;color:#64748b;">
                            <div style="font-size:24px;margin-bottom:6px;">🎥</div>
                            <div>No pre-recorded MP4 video clip attached</div>
                            <div style="font-size:11px;color:#475569;margin-top:4px;">Vault path: <code>{selected_inc.video_clip_path or 'N/A'}</code></div>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )

        with d_tab_traj:
            st.markdown("**Intruder Spatial Trajectory Reconstruction**")
            traj = kin.get("trajectory", [])
            svg_content = ForensicDossierGenerator.render_trajectory_svg(traj, width=440, height=220)
            st.markdown(svg_content, unsafe_allow_html=True)
            st.caption("Coordinate points normalized across sensor coordinate grid. Green: Approach origin; Red: Breach threshold.")

        with d_tab_kinetics:
            k1, k2, k3, k4 = st.columns(4)
            k1.metric("Approach Velocity", f"{kin.get('approach_velocity_kmh', 0.0):.1f} km/h")
            k2.metric("Fence Proximity", f"{kin.get('fence_proximity_meters', 0.0):.2f} m")
            k3.metric("Dwell Time", f"{kin.get('dwell_duration_seconds', 0.0):.1f} s")
            k4.metric("Heading", f"{kin.get('heading_degrees', 0.0):.0f}°")

            st.json(selected_inc.details, expanded=False)

        with d_tab_audit:
            st.markdown("**Chronological Operator & Guard Audit Trail**")
            if audits:
                audit_data = []
                for a in audits:
                    audit_data.append({
                        "Time": a.timestamp,
                        "Operator": a.operator_id,
                        "Transition": f"{a.previous_status} ➔ {a.new_status}",
                        "Notes": a.notes,
                    })
                st.table(audit_data)
            else:
                st.info("No prior status transitions recorded. Incident is in initial DETECTED state.")

        # ---------------------------------------------------------------------
        # 5. Incident Lifecycle Dispatch & Actions
        # ---------------------------------------------------------------------
        st.markdown("---")
        st.markdown("#### ⚡ Operator Lifecycle Actions")

        act_col1, act_col2, act_col3 = st.columns(3)

        with act_col1:
            if can_operate and selected_inc.status == "DETECTED":
                if st.button("✅ Verify Physical Threat", use_container_width=True, key=f"btn_ver_{selected_inc.id}"):
                    service.verify_incident(selected_inc.id, operator_id=principal.username, notes="Verified via Forensic Workspace")
                    st.success("Incident verified.")
                    st.rerun()

        with act_col2:
            if can_operate and selected_inc.status in ("DETECTED", "VERIFIED"):
                with st.popover("Simulate patrol dispatch", use_container_width=True):
                    callsign = st.text_input("Patrol Callsign", value="PATROL-ALPHA-1", key=f"callsign_{selected_inc.id}")
                    instructions = st.text_input("Exercise notes", value="", key=f"inst_{selected_inc.id}")
                    eta = st.number_input("ETA (minutes)", min_value=0.5, max_value=30.0, value=2.0, key=f"eta_{selected_inc.id}")
                    if st.button("Record simulated dispatch", type="primary", key=f"btn_conf_disp_{selected_inc.id}"):
                        req = DispatchGuardRequest(
                            guard_callsign=callsign,
                            operator_id=principal.username,
                            target_zone=selected_inc.zone_id or "ZONE_PERIMETER",
                            instructions=instructions,
                            estimated_arrival_minutes=float(eta),
                        )
                        service.dispatch_guard(selected_inc.id, req)
                        st.success(f"Simulated dispatch recorded for {callsign}.")
                        st.rerun()

        with act_col3:
            if can_operate and selected_inc.status == "GUARD_DISPATCHED":
                with st.popover("🛡️ Conclude & Secure", use_container_width=True):
                    summary = st.text_input("Resolution Summary", value="Intruder escorted off premises", key=f"res_{selected_inc.id}")
                    if st.button("Confirm Resolution", type="primary", key=f"btn_conf_res_{selected_inc.id}"):
                        res_req = ResolveIncidentRequest(
                            operator_id=principal.username,
                            summary=summary,
                            actions_taken=["Guard intercept", "Perimeter physical check"],
                            perimeter_status="SECURED",
                        )
                        service.resolve_incident(selected_inc.id, res_req)
                        st.success("Incident resolved.")
                        st.rerun()

        # ---------------------------------------------------------------------
        # 6. Court-Admissible Dossier Export Actions
        # ---------------------------------------------------------------------
        st.markdown("<div style='margin-top:14px;'></div>", unsafe_allow_html=True)
        exp_col1, exp_col2 = st.columns(2)

        with exp_col1:
            html_report = ForensicDossierGenerator.generate_html_report(dossier, standalone=True)
            st.download_button(
                label="📥 Download Court-Admissible HTML Dossier",
                data=html_report,
                file_name=f"Forensic_Dossier_{selected_inc.id}.html",
                mime="text/html",
                use_container_width=True,
                type="primary",
            )

        with exp_col2:
            json_report = json.dumps(dossier, indent=2)
            st.download_button(
                label="📄 Export Forensic JSON Dataset",
                data=json_report,
                file_name=f"Forensic_Dossier_{selected_inc.id}.json",
                mime="application/json",
                use_container_width=True,
            )
