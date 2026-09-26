"""Evidence Snapshot Gallery Panel Component.

Displays recent automated alert evidence captures.
"""

from pathlib import Path
from typing import Any, Optional
from PIL import Image
import streamlit as st

from dashboard.services.dashboard_state import DashboardState


def render_snapshot_panel(state: DashboardState, container: Optional[Any] = None) -> None:
    """Render gallery of recent evidence snapshots.

    Args:
        state: Current DashboardState instance.
        container: Optional Streamlit container or placeholder.
    """
    ctx = container or st

    ctx.subheader("Recent Evidence Snapshots")

    # Refresh snapshots list from disk
    state.refresh_snapshots()

    if not state.recent_snapshots:
        ctx.caption("No snapshots captured yet.")
        return

    cols = ctx.columns(min(4, len(state.recent_snapshots)))

    for i, snap in enumerate(state.recent_snapshots[:4]):
        col_idx = i % len(cols)
        with cols[col_idx]:
            img_path = Path(snap["path"])
            if img_path.exists():
                try:
                    img = Image.open(img_path)
                    st.image(
                        img,
                        use_container_width=True,
                        caption=f"{snap['time']} | {snap['event_type']} (Track {snap['track_id']})",
                    )
                except Exception:
                    st.caption(f"Error loading {snap['filename']}")
