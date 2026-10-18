"""Micro-Behavioral Motion Analytics Engine.

Computes instantaneous and smoothed velocity vectors, trajectory heading angles,
boundary approach velocities, time-to-breach estimations, and fence-line pacing
reconnaissance detection for perimeter surveillance.
"""

from collections import deque
from dataclasses import dataclass, field
from enum import Enum
import math
import time
from typing import Any, Dict, List, Optional, Tuple, Union
import cv2
import numpy as np

from src.tracking.tracker import TrackedObject
from src.zones.tripwire import Tripwire
from src.zones.zone import Zone


class MotionState(str, Enum):
    """Dynamic kinematic state of a monitored perimeter subject."""

    STATIONARY = "STATIONARY"
    SLOW_WALK = "SLOW_WALK"
    NORMAL_WALK = "NORMAL_WALK"
    FAST_RUN = "FAST_RUN"
    SPRINT = "SPRINT"


class BehavioralAnomalyType(str, Enum):
    """Identified high-threat behavioral anomalies."""

    APPROACH_VELOCITY_CRITICAL = "APPROACH_VELOCITY_CRITICAL"
    PERIMETER_RECON_PACING = "PERIMETER_RECON_PACING"
    ERRATIC_TRAJECTORY = "ERRATIC_TRAJECTORY"
    SUDDEN_ACCELERATION = "SUDDEN_ACCELERATION"


@dataclass
class TrackMotionProfile:
    """Kinematic and behavioral threat profile for a tracked perimeter subject."""

    track_id: int
    object_class: str
    speed_px_per_sec: float
    velocity_vector: Tuple[float, float]  # (vx, vy) in px/sec
    heading_deg: float  # [0, 360) where 0=East (+x), 90=South (+y), 180=West (-x), 270=North (-y)
    motion_state: MotionState
    distance_to_nearest_boundary: float  # Pixels to closest fence/zone boundary
    nearest_boundary_name: str
    approach_velocity: float  # Positive = moving towards boundary; negative = moving away
    approach_angle_deg: float  # Angle between velocity vector and line to boundary [0, 180]
    time_to_boundary_sec: Optional[float] = None  # Estimated seconds to contact boundary
    pacing_reversals: int = 0  # Number of direction reversals along boundary line
    pacing_score: float = 0.0  # Pacing intensity index [0.0, 1.0]
    is_pacing: bool = False
    is_critical_approach: bool = False
    active_anomalies: List[str] = field(default_factory=list)
    timestamp: float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        """Convert profile to serializable dictionary."""
        return {
            "track_id": self.track_id,
            "object_class": self.object_class,
            "speed_px_per_sec": round(self.speed_px_per_sec, 1),
            "velocity_vector": [round(self.velocity_vector[0], 1), round(self.velocity_vector[1], 1)],
            "heading_deg": round(self.heading_deg, 1),
            "motion_state": self.motion_state.value,
            "distance_to_nearest_boundary": round(self.distance_to_nearest_boundary, 1),
            "nearest_boundary_name": self.nearest_boundary_name,
            "approach_velocity": round(self.approach_velocity, 1),
            "approach_angle_deg": round(self.approach_angle_deg, 1),
            "time_to_boundary_sec": round(self.time_to_boundary_sec, 2) if self.time_to_boundary_sec is not None else None,
            "pacing_reversals": self.pacing_reversals,
            "pacing_score": round(self.pacing_score, 2),
            "is_pacing": self.is_pacing,
            "is_critical_approach": self.is_critical_approach,
            "active_anomalies": self.active_anomalies,
            "timestamp": self.timestamp,
        }


def point_to_segment_distance(
    pt: Tuple[float, float],
    seg_start: Tuple[float, float],
    seg_end: Tuple[float, float],
) -> Tuple[float, Tuple[float, float]]:
    """Compute Euclidean distance and closest point from a 2D point to a line segment.

    Returns:
        (distance, (closest_x, closest_y))
    """
    px, py = pt
    x1, y1 = seg_start
    x2, y2 = seg_end

    dx = x2 - x1
    dy = y2 - y1
    seg_len_sq = dx * dx + dy * dy

    if seg_len_sq < 1e-6:
        # Segment is a single point
        d = math.hypot(px - x1, py - y1)
        return (d, (x1, y1))

    # Project point onto segment parameter t
    t = ((px - x1) * dx + (py - y1) * dy) / seg_len_sq
    t = max(0.0, min(1.0, t))

    closest_x = x1 + t * dx
    closest_y = y1 + t * dy
    dist = math.hypot(px - closest_x, py - closest_y)
    return (dist, (closest_x, closest_y))


class MotionAnalyticsEngine:
    """Real-time micro-behavioral trajectory analytics for perimeter surveillance."""

    def __init__(
        self,
        fps: float = 25.0,
        velocity_window_frames: int = 5,
        pacing_history_seconds: float = 15.0,
        sprint_speed_threshold_px_per_sec: float = 130.0,
        approach_critical_distance_px: float = 250.0,
        pacing_reversals_threshold: int = 3,
        pacing_proximity_threshold_px: float = 180.0,
    ) -> None:
        """Initialize MotionAnalyticsEngine with tactical kinematic thresholds.

        Args:
            fps: Video stream frame rate.
            velocity_window_frames: Number of recent frames for velocity smoothing.
            pacing_history_seconds: Rolling window (seconds) to detect reconnaissance pacing.
            sprint_speed_threshold_px_per_sec: Velocity above which motion is considered sprinting.
            approach_critical_distance_px: Max distance to boundary to trigger approach alert.
            pacing_reversals_threshold: Min direction flips along fence to flag pacing reconnaissance.
            pacing_proximity_threshold_px: Max distance from fence to be considered pacing the fence.
        """
        self.fps = max(1.0, float(fps))
        self.velocity_window = max(2, int(velocity_window_frames))
        self.pacing_history_seconds = float(pacing_history_seconds)
        self.sprint_speed = float(sprint_speed_threshold_px_per_sec)
        self.approach_critical_distance = float(approach_critical_distance_px)
        self.pacing_reversals_threshold = int(pacing_reversals_threshold)
        self.pacing_proximity_threshold = float(pacing_proximity_threshold_px)

        # Internal state tracking: track_id -> deque of (timestamp, (x, y))
        self._track_histories: Dict[int, deque] = {}
        # track_id -> deque of (timestamp, parallel_velocity_sign)
        self._pacing_components: Dict[int, deque] = {}

    def update(
        self,
        tracks: List[TrackedObject],
        zones: Optional[List[Zone]] = None,
        tripwires: Optional[List[Tripwire]] = None,
        frame_width: int = 640,
        frame_height: int = 480,
        timestamp: Optional[float] = None,
    ) -> Dict[int, TrackMotionProfile]:
        """Compute kinematic metrics and behavioral anomalies for all active tracks.

        Args:
            tracks: List of active TrackedObject instances.
            zones: Active perimeter zones for boundary modeling.
            tripwires: Active tripwires for boundary modeling.
            frame_width: Frame width in pixels.
            frame_height: Frame height in pixels.
            timestamp: Event epoch timestamp.

        Returns:
            Dictionary mapping track_id to TrackMotionProfile.
        """
        now = time.time() if timestamp is None else timestamp
        dt = 1.0 / self.fps
        profiles: Dict[int, TrackMotionProfile] = {}

        # Collect active boundary segments from tripwires and zones
        boundary_segments: List[Tuple[str, Tuple[float, float], Tuple[float, float]]] = []

        if tripwires:
            for tw in tripwires:
                if tw.active:
                    pts = tw.get_pixel_coordinates(frame_width, frame_height)
                    for i in range(len(pts) - 1):
                        boundary_segments.append((tw.name, pts[i], pts[i + 1]))

        if zones:
            for z in zones:
                if z.active and str(z.tier) in ("STERILE_BUFFER", "RESTRICTED_CORE", "restricted"):
                    poly = z.get_pixel_polygon(frame_width, frame_height).reshape((-1, 2))
                    n_pts = len(poly)
                    for i in range(n_pts):
                        p1 = (float(poly[i][0]), float(poly[i][1]))
                        p2 = (float(poly[(i + 1) % n_pts][0]), float(poly[(i + 1) % n_pts][1]))
                        boundary_segments.append((z.name, p1, p2))

        active_track_ids = set()

        for track in tracks:
            tid = track.track_id
            active_track_ids.add(tid)
            curr_pt = track.bottom_center

            # Maintain trajectory history with timestamps
            if tid not in self._track_histories:
                max_pts = int(self.fps * self.pacing_history_seconds) + 10
                self._track_histories[tid] = deque(maxlen=max_pts)
                self._pacing_components[tid] = deque(maxlen=max_pts)

            hist = self._track_histories[tid]
            hist.append((now, curr_pt))

            # 1. Compute Smoothed Velocity Vector
            vx, vy, speed = self._calculate_velocity(hist)
            heading = math.degrees(math.atan2(vy, vx)) % 360.0

            # Classify motion state
            if speed < 15.0:
                motion_state = MotionState.STATIONARY
            elif speed < 60.0:
                motion_state = MotionState.SLOW_WALK
            elif speed < self.sprint_speed:
                motion_state = MotionState.NORMAL_WALK
            elif speed < 220.0:
                motion_state = MotionState.FAST_RUN
            else:
                motion_state = MotionState.SPRINT

            # 2. Nearest Perimeter Boundary Analysis
            min_dist = float("inf")
            nearest_boundary_name = "None"
            nearest_closest_pt = curr_pt
            nearest_tangent = (1.0, 0.0)

            for b_name, seg_p1, seg_p2 in boundary_segments:
                d, c_pt = point_to_segment_distance(curr_pt, seg_p1, seg_p2)
                if d < min_dist:
                    min_dist = d
                    nearest_boundary_name = b_name
                    nearest_closest_pt = c_pt
                    seg_dx = seg_p2[0] - seg_p1[0]
                    seg_dy = seg_p2[1] - seg_p1[1]
                    seg_len = math.hypot(seg_dx, seg_dy)
                    if seg_len > 1e-3:
                        nearest_tangent = (seg_dx / seg_len, seg_dy / seg_len)
                    else:
                        nearest_tangent = (1.0, 0.0)

            # 3. Boundary Approach Vector & Time-To-Breach
            to_boundary_x = nearest_closest_pt[0] - curr_pt[0]
            to_boundary_y = nearest_closest_pt[1] - curr_pt[1]
            dist_to_bound = math.hypot(to_boundary_x, to_boundary_y)

            if dist_to_bound > 1e-3 and speed > 1e-3:
                # Normal vector toward boundary
                nb_x = to_boundary_x / dist_to_bound
                nb_y = to_boundary_y / dist_to_bound

                # Approach velocity: projection of velocity onto boundary direction
                v_approach = vx * nb_x + vy * nb_y

                # Angle between velocity and boundary normal
                dot_val = (vx * to_boundary_x + vy * to_boundary_y) / (speed * dist_to_bound)
                dot_val = max(-1.0, min(1.0, dot_val))
                approach_angle = math.degrees(math.acos(dot_val))
            else:
                v_approach = 0.0
                approach_angle = 90.0

            # Time to boundary estimation (TTB)
            if v_approach > 20.0 and dist_to_bound > 5.0:
                ttb = dist_to_bound / v_approach
            else:
                ttb = None

            # Check Critical Approach Anomaly
            is_critical_approach = False
            anomalies = []

            if (
                speed >= self.sprint_speed
                and v_approach >= 75.0
                and approach_angle <= 55.0
                and dist_to_bound <= self.approach_critical_distance
            ):
                is_critical_approach = True
                anomalies.append(BehavioralAnomalyType.APPROACH_VELOCITY_CRITICAL.value)

            # 4. Fence-Pacing / Reconnaissance Analytics
            pacing_reversals, pacing_score, is_pacing = self._analyze_pacing(
                tid=tid,
                hist=hist,
                current_time=now,
                speed=speed,
                vx=vx,
                vy=vy,
                dist_to_boundary=dist_to_bound,
                boundary_tangent=nearest_tangent,
            )

            if is_pacing:
                anomalies.append(BehavioralAnomalyType.PERIMETER_RECON_PACING.value)

            profile = TrackMotionProfile(
                track_id=tid,
                object_class=track.class_name,
                speed_px_per_sec=speed,
                velocity_vector=(vx, vy),
                heading_deg=heading,
                motion_state=motion_state,
                distance_to_nearest_boundary=dist_to_bound,
                nearest_boundary_name=nearest_boundary_name,
                approach_velocity=v_approach,
                approach_angle_deg=approach_angle,
                time_to_boundary_sec=ttb,
                pacing_reversals=pacing_reversals,
                pacing_score=pacing_score,
                is_pacing=is_pacing,
                is_critical_approach=is_critical_approach,
                active_anomalies=anomalies,
                timestamp=now,
            )
            profiles[tid] = profile

        # Purge stale track histories
        stale_ids = [tid for tid in self._track_histories if tid not in active_track_ids]
        for tid in stale_ids:
            self._track_histories.pop(tid, None)
            self._pacing_components.pop(tid, None)

        return profiles

    def _calculate_velocity(self, hist: deque) -> Tuple[float, float, float]:
        """Compute smoothed velocity vector (vx, vy) and magnitude from recent history."""
        if len(hist) < 2:
            return (0.0, 0.0, 0.0)

        # Look back up to velocity_window frames
        window = min(len(hist), self.velocity_window)
        t_start, p_start = hist[-window]
        t_end, p_end = hist[-1]

        dt = t_end - t_start
        if dt < 1e-4:
            # Fallback to estimated frame duration
            dt = (window - 1) / self.fps

        dx = p_end[0] - p_start[0]
        dy = p_end[1] - p_start[1]

        vx = dx / dt
        vy = dy / dt
        speed = math.hypot(vx, vy)
        return (vx, vy, speed)

    def _analyze_pacing(
        self,
        tid: int,
        hist: deque,
        current_time: float,
        speed: float,
        vx: float,
        vy: float,
        dist_to_boundary: float,
        boundary_tangent: Tuple[float, float],
    ) -> Tuple[int, float, bool]:
        """Detect fence-pacing by tracking direction reversals along boundary tangent."""
        if dist_to_boundary > self.pacing_proximity_threshold or speed < 15.0:
            # Subject is too far from boundary or completely still to be pacing fence
            return (0, 0.0, False)

        # Project velocity onto boundary tangent
        tx, ty = boundary_tangent
        v_tangent = vx * tx + vy * ty

        # Record sign of tangential velocity (1 for forward along tangent, -1 for reverse)
        if abs(v_tangent) > 10.0:
            sign = 1 if v_tangent > 0 else -1
            pacing_hist = self._pacing_components[tid]
            pacing_hist.append((current_time, sign))

        # Filter pacing history to rolling window
        cutoff = current_time - self.pacing_history_seconds
        p_queue = self._pacing_components[tid]
        while p_queue and p_queue[0][0] < cutoff:
            p_queue.popleft()

        # Count sign reversals (transitions between +1 and -1)
        reversals = 0
        last_sign = 0
        min_reversal_interval = 0.8  # Must sustain direction at least 0.8s to count as a reversal
        last_flip_time = 0.0

        for t_stamp, sign in p_queue:
            if last_sign != 0 and sign != last_sign:
                if (t_stamp - last_flip_time) >= min_reversal_interval:
                    reversals += 1
                    last_flip_time = t_stamp
            last_sign = sign

        # Compute pacing intensity score [0.0, 1.0]
        pacing_score = min(1.0, reversals / float(self.pacing_reversals_threshold))
        is_pacing = reversals >= self.pacing_reversals_threshold

        return (reversals, pacing_score, is_pacing)

    def annotate(
        self,
        frame: np.ndarray,
        profiles: Dict[int, TrackMotionProfile],
        tracks: List[TrackedObject],
        draw_velocity_arrows: bool = True,
        draw_predicted_path: bool = True,
    ) -> np.ndarray:
        """Render velocity vector arrows, approach headings, and behavioral alert badges on frame.

        Args:
            frame: Video frame (BGR).
            profiles: Dictionary of TrackMotionProfile instances.
            tracks: Active TrackedObject instances.
            draw_velocity_arrows: Draw dynamic velocity arrow from object reference point.
            draw_predicted_path: Draw dashed predictive approach vector line for high-threat tracks.

        Returns:
            Annotated frame.
        """
        if frame is None or frame.size == 0:
            return frame

        annotated = frame.copy()
        h, w = frame.shape[:2]

        for track in tracks:
            tid = track.track_id
            prof = profiles.get(tid)
            if prof is None:
                continue

            cx = int(track.bottom_center[0])
            cy = int(track.bottom_center[1])

            # 1. Draw Velocity Vector Arrow
            if draw_velocity_arrows and prof.speed_px_per_sec > 12.0:
                vx, vy = prof.velocity_vector
                speed = prof.speed_px_per_sec

                # Arrow length scaled by speed (between 15 and 75 pixels)
                arrow_scale = min(75.0, max(18.0, speed * 0.28))
                dir_x = vx / speed
                dir_y = vy / speed
                end_x = int(cx + dir_x * arrow_scale)
                end_y = int(cy + dir_y * arrow_scale)

                # Determine color based on threat state
                if prof.is_critical_approach:
                    arrow_col = (0, 0, 255)  # Bright Red
                    thick = 3
                elif prof.is_pacing:
                    arrow_col = (255, 0, 255)  # Magenta / Purple for reconnaissance
                    thick = 2
                elif prof.speed_px_per_sec > self.sprint_speed:
                    arrow_col = (0, 165, 255)  # Amber
                    thick = 2
                else:
                    arrow_col = (0, 255, 128)  # Tactical Light Green
                    thick = 2

                cv2.arrowedLine(
                    annotated,
                    (cx, cy),
                    (end_x, end_y),
                    arrow_col,
                    thickness=thick,
                    tipLength=0.35,
                    line_type=cv2.LINE_AA,
                )

                # Small speed tag next to arrow
                speed_str = f"{int(prof.speed_px_per_sec)}px/s"
                cv2.putText(
                    annotated,
                    speed_str,
                    (end_x + 4, end_y + 4),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.38,
                    arrow_col,
                    1,
                    cv2.LINE_AA,
                )

            # 2. Draw Predictive Path for Critical Approach
            if draw_predicted_path and prof.is_critical_approach and prof.time_to_boundary_sec:
                pred_x = int(cx + prof.velocity_vector[0] * min(2.0, prof.time_to_boundary_sec))
                pred_y = int(cy + prof.velocity_vector[1] * min(2.0, prof.time_to_boundary_sec))

                # Draw dashed line to predicted impact point
                cv2.line(annotated, (cx, cy), (pred_x, pred_y), (0, 0, 255), 2, lineType=cv2.LINE_AA)
                cv2.circle(annotated, (pred_x, pred_y), 6, (0, 0, 255), -1, lineType=cv2.LINE_AA)
                cv2.putText(
                    annotated,
                    f"IMPACT IN {prof.time_to_boundary_sec:.1f}s",
                    (pred_x + 8, pred_y - 4),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.45,
                    (0, 0, 255),
                    2,
                    cv2.LINE_AA,
                )

            # 3. Draw Behavioral Anomaly Badges Above Bounding Box
            if prof.active_anomalies:
                bx = int(track.box[0])
                by = max(18, int(track.box[1]) - 8)

                for anom in prof.active_anomalies:
                    if anom == BehavioralAnomalyType.APPROACH_VELOCITY_CRITICAL.value:
                        badge_txt = "🚨 SPRINTING TOWARD BOUNDARY!"
                        b_col = (0, 0, 255)
                    elif anom == BehavioralAnomalyType.PERIMETER_RECON_PACING.value:
                        badge_txt = f"⚠️ RECON PACING ({prof.pacing_reversals} flips)"
                        b_col = (255, 0, 255)
                    else:
                        badge_txt = anom
                        b_col = (0, 165, 255)

                    (bw, bh), _ = cv2.getTextSize(badge_txt, cv2.FONT_HERSHEY_SIMPLEX, 0.45, 1)
                    cv2.rectangle(annotated, (bx - 2, by - bh - 4), (bx + bw + 4, by + 2), (20, 20, 20), -1)
                    cv2.rectangle(annotated, (bx - 2, by - bh - 4), (bx + bw + 4, by + 2), b_col, 1)
                    cv2.putText(annotated, badge_txt, (bx, by - 2), cv2.FONT_HERSHEY_SIMPLEX, 0.45, b_col, 1, cv2.LINE_AA)
                    by -= (bh + 8)

        return annotated
