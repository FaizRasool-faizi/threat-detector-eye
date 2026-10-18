"""Unit tests for Multi-Camera Wall & Alarm-to-Focus (Task 13)."""

import numpy as np
import pytest
from unittest.mock import MagicMock, patch

from dashboard.services.dashboard_state import DashboardState
from dashboard.components.camera_wall import render_camera_wall, _get_mock_feed


class TestCameraWall:
    """Test suite for the Tactical Multi-Camera Wall and Alarm-to-Focus Engine."""

    def test_dashboard_state_camera_wall_initialization(self):
        """Verify Task 13 state fields are properly initialized with defaults."""
        state = DashboardState()
        assert state.camera_wall_mode == "2x2"
        assert state.alarm_to_focus_enabled is True
        assert state.selected_camera_id == "cam-01"
        assert state.active_focus_camera_id is None
        assert isinstance(state.camera_frames, dict)
        assert isinstance(state.overlay_toggles, dict)
        assert state.overlay_toggles["bboxes"] is True
        assert state.overlay_toggles["tripwires"] is True
        assert state.overlay_toggles["zones"] is True

    def test_mock_feed_generation(self):
        """Verify mock feed generates proper dimensions and RGB/BGR data."""
        feed = _get_mock_feed(w=320, h=180, label="CAM-TEST", is_alert=False)
        assert feed.shape == (180, 320, 3)
        assert feed.dtype == np.uint8

        alert_feed = _get_mock_feed(w=320, h=180, label="ALERT-CAM", is_alert=True)
        assert alert_feed.shape == (180, 320, 3)

    @patch("streamlit.selectbox")
    @patch("streamlit.toggle")
    @patch("streamlit.columns")
    @patch("streamlit.markdown")
    def test_render_camera_wall_2x2_default(
        self, mock_markdown, mock_columns, mock_toggle, mock_selectbox
    ):
        """Verify 2x2 grid rendering without exceptions."""
        state = DashboardState()
        state.camera_wall_mode = "2x2"
        state.current_frame = np.zeros((480, 640, 3), dtype=np.uint8)

        mock_col = MagicMock()
        mock_columns.side_effect = lambda n: [mock_col] * (n if isinstance(n, int) else len(n))
        mock_selectbox.side_effect = ["2x2", "cam-01"]
        mock_toggle.return_value = True

        render_camera_wall(state)

        assert state.camera_wall_mode == "2x2"
        assert mock_columns.called
        assert mock_col.image.call_count >= 4

    @patch("streamlit.selectbox")
    @patch("streamlit.toggle")
    @patch("streamlit.columns")
    @patch("streamlit.markdown")
    def test_alarm_to_focus_auto_switch(
        self, mock_markdown, mock_columns, mock_toggle, mock_selectbox
    ):
        """Verify P0/P1 threat automatically triggers spotlight magnification."""
        state = DashboardState()
        state.camera_wall_mode = "2x2"
        state.alarm_to_focus_enabled = True
        state.selected_camera_id = "cam-01"

        # Inject P0 critical alert on cam-02
        state.current_alerts = [
            {
                "id": "alert-test-01",
                "camera_id": "cam-02",
                "severity": "P0",
                "event_type": "TRIPWIRE_BREACH",
                "acknowledged": False,
            }
        ]

        mock_col = MagicMock()
        mock_columns.side_effect = lambda n: [mock_col] * (n if isinstance(n, int) else len(n))
        mock_selectbox.side_effect = ["2x2", "cam-02"]
        mock_toggle.return_value = True

        render_camera_wall(state)

        # Focus should be automatically redirected to cam-02
        assert state.active_focus_camera_id == "cam-02"

    @patch("streamlit.selectbox")
    @patch("streamlit.toggle")
    @patch("streamlit.columns")
    @patch("streamlit.markdown")
    def test_alarm_to_focus_disabled_manual_lock(
        self, mock_markdown, mock_columns, mock_toggle, mock_selectbox
    ):
        """Verify focus remains locked to operator selection when auto-focus is disabled."""
        state = DashboardState()
        state.camera_wall_mode = "2x2"
        state.alarm_to_focus_enabled = False
        state.active_focus_camera_id = "cam-03"

        # Inject P0 alert on cam-02
        state.current_alerts = [
            {
                "id": "alert-test-02",
                "camera_id": "cam-02",
                "severity": "P0",
                "event_type": "TRIPWIRE_BREACH",
                "acknowledged": False,
            }
        ]

        mock_col = MagicMock()
        mock_columns.side_effect = lambda n: [mock_col] * (n if isinstance(n, int) else len(n))
        mock_selectbox.side_effect = ["2x2", "cam-03"]
        mock_toggle.return_value = False

        render_camera_wall(state)

        # Focus should stay on cam-03
        assert state.active_focus_camera_id == "cam-03"

    @patch("streamlit.selectbox")
    @patch("streamlit.toggle")
    @patch("streamlit.columns")
    @patch("streamlit.markdown")
    @patch("streamlit.image")
    def test_render_camera_wall_1_up_focus_mode(
        self, mock_image, mock_markdown, mock_columns, mock_toggle, mock_selectbox
    ):
        """Verify 1-up single focus layout renders spotlight feed."""
        state = DashboardState()
        state.camera_wall_mode = "1-up"
        state.active_focus_camera_id = "cam-02"

        mock_col = MagicMock()
        mock_columns.side_effect = lambda n: [mock_col] * (n if isinstance(n, int) else len(n))
        mock_selectbox.side_effect = ["1-up", "cam-02"]
        mock_toggle.return_value = True

        render_camera_wall(state)

        assert state.camera_wall_mode == "1-up"
        assert mock_image.called

    @patch("streamlit.selectbox")
    @patch("streamlit.toggle")
    @patch("streamlit.columns")
    @patch("streamlit.markdown")
    def test_render_camera_wall_3x3_overview(
        self, mock_markdown, mock_columns, mock_toggle, mock_selectbox
    ):
        """Verify 3x3 overview grid renders all 9 surveillance slots."""
        state = DashboardState()
        state.camera_wall_mode = "3x3"

        mock_col = MagicMock()
        mock_columns.side_effect = lambda n: [mock_col] * (n if isinstance(n, int) else len(n))
        mock_selectbox.side_effect = ["3x3", "cam-01"]
        mock_toggle.return_value = True

        render_camera_wall(state)

        assert state.camera_wall_mode == "3x3"
        assert mock_col.image.call_count >= 9
