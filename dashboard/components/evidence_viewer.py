"""Visual Evidence & Snapshot Inspector Component.

Displays high-resolution security evidence frames captured automatically by the
alert engine, with timestamps, zone context, and full-screen inspection capabilities.
"""

from pathlib import Path
from typing import Any, Optional
from PIL import Image
import streamlit as st

from dashboard.services.dashboard_state import DashboardState
from dashboard.utils.event_display import (
    format_human_event_title,
    get_event_display_info,
    get_severity_color,
)


def render_evidence_viewer(
    state: DashboardState,
    container: Optional[Any] = None,
) -> None:
    """Render the evidence snapshot inspector gallery.

    Args:
        state: Current DashboardState instance.
        container: Optional Streamlit container or placeholder.
    """
    ctx = container or st

    ctx.subheader("📷 Security Evidence Archive")

    state.refresh_snapshots()

    if not state.recent_snapshots:
        ctx.markdown(
            """
            <div style="
                background: #1e293b;
                border: 1px dashed #334155;
                border-radius: 8px;
                padding: 24px;
                text-align: center;
                color: #94a3b8;
            ">
                No visual evidence snapshots captured yet.
            </div>
            """,
            unsafe_allow_html=True,
        )
        return

    cols = ctx.columns(min(4, len(state.recent_snapshots)))

    for i, snap in enumerate(state.recent_snapshots[:8]):
        col_idx = i % len(cols)
        with cols[col_idx]:
            img_path = Path(snap["path"])
            etype = snap.get("event_type", "ALERT")
            info = get_event_display_info(etype)
            title = info["title"]
            sev = info["default_severity"]
            sev_col = get_severity_color(sev)

            if img_path.exists():
                try:
                    img = Image.open(img_path)
                    st.image(
                        img,
                        use_container_width=True,
                        caption=f"{info['icon']} {title} | {snap['time']}",
                    )
                    with st.expander("🔍 Inspect Evidence"):
                        st.write(f"**Event:** {title}")
                        st.write(f"**Recorded Time:** {snap['time']}")
                        st.write(f"**File:** `{snap['filename']}`")
                        st.image(img, use_container_width=True)
                except Exception as exc:
                    st.caption(f"Error loading {snap['filename']}: {exc}")
