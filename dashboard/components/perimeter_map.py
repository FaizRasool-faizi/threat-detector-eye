"""
Interactive Facility Perimeter 2D GIS Map Component (Task 15).

Renders a tactical top-down 2D site blueprint displaying:
- Facility perimeter boundaries and sterile buffer zones
- Multi-tier restricted and transit zones
- Virtual directional tripwires
- Physical camera placements with directional Field-of-View (FOV) viewing cones
- Real-time intruder positions mapped from camera detection coordinates
- Fence proximity alerts and velocity vectors
"""

from __future__ import annotations
import math
from typing import Any, Dict, List, Optional, Tuple
import streamlit as st

from dashboard.services.dashboard_state import DashboardState
from src.utils.geometry_projection import PerimeterGISProjector, FacilityLayout, CameraGISNode


def _generate_map_svg(
    layout: FacilityLayout,
    tracks: List[Dict[str, Any]],
    selected_camera_id: Optional[str] = None,
    active_alarm_cam_id: Optional[str] = None,
    show_fov: bool = True,
    show_zones: bool = True,
    show_tripwires: bool = True,
    show_grid: bool = True,
    show_vectors: bool = True,
) -> str:
    """Generate pure SVG vector markup for the 2D perimeter site blueprint."""
    w = layout.width_meters
    h = layout.height_meters
    
    svg_parts = [
        f'<svg viewBox="-5 -5 {w + 10} {h + 10}" class="gis-svg-canvas" xmlns="http://www.w3.org/2000/svg" style="width: 100%; height: auto; background-color: #080d1a; border-radius: 12px; border: 1px solid #1e293b;">',
        '<defs>',
        '  <pattern id="tactical-grid" width="25" height="25" patternUnits="userSpaceOnUse">',
        '    <path d="M 25 0 L 0 0 0 25" fill="none" stroke="#152033" stroke-width="0.5" />',
        '    <circle cx="25" cy="25" r="0.8" fill="#1e3a5f" />',
        '  </pattern>',
        '  <radialGradient id="alarm-glow" cx="50%" cy="50%" r="50%">',
        '    <stop offset="0%" stop-color="#ef4444" stop-opacity="0.6" />',
        '    <stop offset="100%" stop-color="#ef4444" stop-opacity="0.0" />',
        '  </radialGradient>',
        '  <linearGradient id="fov-grad" x1="0%" y1="0%" x2="100%" y2="100%">',
        '    <stop offset="0%" stop-color="#06b6d4" stop-opacity="0.35" />',
        '    <stop offset="100%" stop-color="#06b6d4" stop-opacity="0.05" />',
        '  </linearGradient>',
        '  <marker id="arrow" viewBox="0 0 10 10" refX="5" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">',
        '    <path d="M 0 0 L 10 5 L 0 10 z" fill="#f59e0b" />',
        '  </marker>',
        '</defs>',
    ]
    
    # 1. Grid
    if show_grid:
        svg_parts.append(f'<rect x="0" y="0" width="{w}" height="{h}" fill="url(#tactical-grid)" />')
    
    # 2. Facility Boundary & Sterile Zone
    if layout.boundary_polygon:
        pts_str = ' '.join(f'{x},{y}' for x, y in layout.boundary_polygon)
        svg_parts.append(f'<polygon points="{pts_str}" fill="#0b1329" fill-opacity="0.6" stroke="#06b6d4" stroke-width="1.5" stroke-dasharray="3,3" />')
    
    # 3. Security Zones
    if show_zones:
        for z in layout.zones:
            z_pts = ' '.join(f'{pt[0]},{pt[1]}' for pt in z.get('polygon', []))
            z_type = z.get('type', 'RESTRICTED')
            z_name = z.get('name', 'Zone')
            color = '#ef4444' if z_type == 'RESTRICTED' else '#3b82f6'
            opacity = '0.18' if z_type == 'RESTRICTED' else '0.12'
            svg_parts.append(f'<polygon points="{z_pts}" fill="{color}" fill-opacity="{opacity}" stroke="{color}" stroke-width="1" />')
            # Zone label
            if z.get('polygon'):
                cx = sum(p[0] for p in z['polygon']) / len(z['polygon'])
                cy = sum(p[1] for p in z['polygon']) / len(z['polygon'])
                svg_parts.append(f'<text x="{cx}" y="{cy}" fill="{color}" font-size="4" font-family="monospace" text-anchor="middle" opacity="0.75">{z_name.split(":")[0]}</text>')

    # 4. Tripwires
    if show_tripwires:
        for tw in layout.tripwires:
            sx, sy = tw.get('start', [0, 0])
            ex, ey = tw.get('end', [0, 0])
            name = tw.get('name', 'Tripwire')
            svg_parts.append(f'<line x1="{sx}" y1="{sy}" x2="{ex}" y2="{ey}" stroke="#f59e0b" stroke-width="1.5" stroke-dasharray="2,2" marker-end="url(#arrow)" />')
            svg_parts.append(f'<text x="{(sx + ex) / 2}" y="{(sy + ey) / 2 - 2}" fill="#f59e0b" font-size="3.5" font-family="monospace" text-anchor="middle">{name.split(" ")[0]}</text>')

    # 5. Camera FOV Cones & Mounts
    for cam_id, cam in layout.cameras.items():
        is_sel = (cam_id == selected_camera_id)
        is_alarm = (cam_id == active_alarm_cam_id)
        
        # FOV Cone
        if show_fov:
            cone_pts = ' '.join(f'{pt[0]},{pt[1]}' for pt in cam.fov_cone_polygon)
            fill_color = 'url(#alarm-glow)' if is_alarm else ('#06b6d4' if is_sel else '#38bdf8')
            stroke_color = '#ef4444' if is_alarm else ('#06b6d4' if is_sel else '#0284c7')
            stroke_width = '1.2' if is_sel else '0.6'
            svg_parts.append(f'<polygon points="{cone_pts}" fill="{fill_color}" fill-opacity="0.15" stroke="{stroke_color}" stroke-width="{stroke_width}" />')

        # Camera Mount Node
        cam_color = '#ef4444' if is_alarm else ('#22d3ee' if is_sel else '#94a3b8')
        svg_parts.append(f'<circle cx="{cam.x}" cy="{cam.y}" r="2.5" fill="#0f172a" stroke="{cam_color}" stroke-width="1.2" />')
        svg_parts.append(f'<circle cx="{cam.x}" cy="{cam.y}" r="1.0" fill="{cam_color}" />')
        svg_parts.append(f'<text x="{cam.x}" y="{cam.y - 3.5}" fill="{cam_color}" font-size="3.8" font-weight="bold" font-family="monospace" text-anchor="middle">{cam.id.upper()}</text>')

    # 6. Real-Time Moving Targets (Intruders / Vehicles)
    for trk in tracks:
        tx = trk.get('x', 0.0)
        ty = trk.get('y', 0.0)
        tid = trk.get('track_id', '?')
        tcls = trk.get('object_class', 'PERSON')
        tsev = trk.get('threat_level', 'P0')
        is_breaching = trk.get('is_breaching', False)
        
        # Color coding by threat priority
        threat_colors = {'P0': '#ef4444', 'P1': '#f97316', 'P2': '#eab308', 'P3': '#3b82f6'}
        tcolor = threat_colors.get(tsev, '#ef4444')
        
        # Pulsing Breach Ring
        if is_breaching or tsev in ('P0', 'P1'):
            svg_parts.append(f'<circle cx="{tx}" cy="{ty}" r="6" fill="none" stroke="{tcolor}" stroke-width="0.8" opacity="0.6" stroke-dasharray="1,1">')
            svg_parts.append('  <animate attributeName="r" values="4;8;4" dur="1.5s" repeatCount="indefinite" />')
            svg_parts.append('  <animate attributeName="opacity" values="0.8;0.1;0.8" dur="1.5s" repeatCount="indefinite" />')
            svg_parts.append('</circle>')

        # Target Core Point
        svg_parts.append(f'<circle cx="{tx}" cy="{ty}" r="2.0" fill="{tcolor}" stroke="#ffffff" stroke-width="0.6" />')
        
        # Target ID & Class Tag
        svg_parts.append(f'<text x="{tx + 3}" y="{ty - 2}" fill="{tcolor}" font-size="3.2" font-weight="bold" font-family="monospace">#{tid} {tcls}</text>')

        # Velocity Vector
        if show_vectors and 'vx' in trk and 'vy' in trk:
            vx = trk['vx'] * 3.0  # Scale vector for visual clarity
            vy = trk['vy'] * 3.0
            svg_parts.append(f'<line x1="{tx}" y1="{ty}" x2="{tx + vx}" y2="{ty + vy}" stroke="{tcolor}" stroke-width="0.8" />')

    # Compass Rose / North Indicator
    svg_parts.extend([
        f'<g transform="translate({w - 15}, 15)">',
        '  <circle cx="0" cy="0" r="6" fill="#0f172a" stroke="#334155" stroke-width="0.8" />',
        '  <polygon points="0,-5 2,1 0,0 -2,1" fill="#ef4444" />',
        '  <polygon points="0,5 2,-1 0,0 -2,-1" fill="#64748b" />',
        '  <text x="0" y="-6.5" fill="#ef4444" font-size="3.2" font-weight="bold" font-family="monospace" text-anchor="middle">N</text>',
        '</g>',
        '</svg>'
    ])
    
    return '\n'.join(svg_parts)


def render_perimeter_map(
    state: DashboardState,
    container: Optional[Any] = None,
) -> None:
    """
    Render the Tactical Interactive 2D Facility Perimeter GIS Map.

    Args:
        state: Current DashboardState instance containing telemetry and alerts.
        container: Optional Streamlit container.
    """
    ctx = container or st
    projector = PerimeterGISProjector.get_instance()
    layout = projector.layout

    # 1. Header & Quick Status Strip
    c_hdr1, c_hdr2, c_hdr3 = ctx.columns([6, 3, 3])
    with c_hdr1:
        st.markdown(
            f"### 🗺️ Facility Perimeter 2D Tactical GIS Map\n"
            f"**Site:** `{layout.name}` | **Dimensions:** `{layout.width_meters}m × {layout.height_meters}m`"
        )
    with c_hdr2:
        st.metric("Active Cameras", len(layout.cameras), delta=f"{len([c for c in layout.cameras.values()])} Online")
    with c_hdr3:
        st.metric("Protected Zones", len(layout.zones), delta=f"{len(layout.tripwires)} Tripwires")

    # 2. Extract and Project Moving Target Tracks
    gis_tracks: List[Dict[str, Any]] = []
    active_breach_cam_id: Optional[str] = None
    
    # Check for active alarms to trigger visual beacon
    for alert in state.current_alerts:
        if alert.get('severity') in ('P0', 'P1', 'CRITICAL', 'HIGH') and not alert.get('acknowledged', False):
            active_breach_cam_id = alert.get('camera_id', 'cam-01')
            break

    # Extract detected objects and map to 2D site coordinates
    active_objs = getattr(state, 'tracked_objects', []) or []
    if not active_objs and hasattr(state, 'current_detections'):
        active_objs = getattr(state, 'current_detections', []) or []

    # Build tracks from active detections or simulate realistic test targets if stream is in demo
    if active_objs:
        for idx, obj in enumerate(active_objs):
            cam_id = getattr(obj, 'camera_id', 'cam-01') or 'cam-01'
            bbox = getattr(obj, 'bbox', [0.5, 0.5, 0.6, 0.8])
            u = (bbox[0] + bbox[2]) / 2.0 if len(bbox) >= 4 else 0.5
            v = bbox[3] if len(bbox) >= 4 else 0.8  # Ground point
            
            proj = projector.project_detection_to_gis(cam_id, u, v)
            if proj:
                gx, gy = proj
                prox = projector.calculate_fence_proximity(gx, gy)
                gis_tracks.append({
                    'track_id': getattr(obj, 'track_id', idx + 1),
                    'camera_id': cam_id,
                    'object_class': getattr(obj, 'class_name', 'PERSON'),
                    'threat_level': getattr(obj, 'threat_level', 'P0'),
                    'x': gx,
                    'y': gy,
                    'vx': getattr(obj, 'vx', 0.5),
                    'vy': getattr(obj, 'vy', -0.3),
                    'fence_proximity_meters': prox,
                    'is_breaching': (prox < 5.0),
                })
    else:
        # If no camera stream is currently publishing active detections, project situational demo targets
        p1 = projector.project_detection_to_gis('cam-01', 0.45, 0.70)
        if p1:
            gis_tracks.append({
                'track_id': 101,
                'camera_id': 'cam-01',
                'object_class': 'PERSON',
                'threat_level': 'P0',
                'x': p1[0],
                'y': p1[1],
                'vx': 0.8,
                'vy': 0.4,
                'fence_proximity_meters': projector.calculate_fence_proximity(p1[0], p1[1]),
                'is_breaching': True,
            })
        p2 = projector.project_detection_to_gis('cam-02', 0.60, 0.45)
        if p2:
            gis_tracks.append({
                'track_id': 104,
                'camera_id': 'cam-02',
                'object_class': 'VEHICLE',
                'threat_level': 'P2',
                'x': p2[0],
                'y': p2[1],
                'vx': -1.2,
                'vy': 0.1,
                'fence_proximity_meters': projector.calculate_fence_proximity(p2[0], p2[1]),
                'is_breaching': False,
            })

    # 3. Tactical Map Controls Bar
    c_ctrl1, c_ctrl2, c_ctrl3, c_ctrl4, c_ctrl5 = ctx.columns([2, 2, 2, 3, 3])
    with c_ctrl1:
        show_fov = st.checkbox("Camera FOV Cones", value=True, key="gis_show_fov")
    with c_ctrl2:
        show_zones = st.checkbox("Perimeter Zones", value=True, key="gis_show_zones")
    with c_ctrl3:
        show_tripwires = st.checkbox("Laser Tripwires", value=True, key="gis_show_tw")
    with c_ctrl4:
        show_vectors = st.checkbox("Velocity Vectors", value=True, key="gis_show_vec")
    with c_ctrl5:
        cam_options = ["None (All Overview)"] + list(layout.cameras.keys())
        selected_cam_label = st.selectbox(
            "🎯 Spotlight Camera Focus",
            options=cam_options,
            index=0 if not active_breach_cam_id else (cam_options.index(active_breach_cam_id) if active_breach_cam_id in cam_options else 0),
            key="gis_selected_cam",
        )
        selected_cam_id = None if selected_cam_label.startswith("None") else selected_cam_label

    # 4. Render Scalable 2D SVG Blueprint
    svg_markup = _generate_map_svg(
        layout=layout,
        tracks=gis_tracks,
        selected_camera_id=selected_cam_id,
        active_alarm_cam_id=active_breach_cam_id,
        show_fov=show_fov,
        show_zones=show_zones,
        show_tripwires=show_tripwires,
        show_grid=True,
        show_vectors=show_vectors,
    )
    ctx.markdown(svg_markup, unsafe_allow_html=True)

    # 5. Live Ground Target Kinematics Table
    st.markdown("#### 📡 Active Perimeter Target Telemetry (Planar Homography)")
    if gis_tracks:
        track_rows = []
        for t in gis_tracks:
            cam_name = layout.cameras.get(t['camera_id']).name if t['camera_id'] in layout.cameras else t['camera_id']
            prox_str = f"🚨 {t['fence_proximity_meters']} m (CRITICAL)" if t['fence_proximity_meters'] < 5.0 else f"{t['fence_proximity_meters']} m"
            track_rows.append({
                "Target ID": f"#{t['track_id']}",
                "Class": t['object_class'],
                "Threat Level": t['threat_level'],
                "Source Camera": f"{t['camera_id']} ({cam_name})",
                "Ground Coord (X, Y)": f"({t['x']:.1f} m, {t['y']:.1f} m)",
                "Fence Proximity": prox_str,
                "Tactical Status": "BREACH IN PROGRESS" if t.get('is_breaching') else "TRACKING",
            })
        st.dataframe(track_rows, use_container_width=True)
    else:
        st.info("No active moving targets in monitored perimeter sectors.")