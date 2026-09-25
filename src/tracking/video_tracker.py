"""Video tracking pipeline orchestrating detection, ByteTrack tracking, and video generation."""

from dataclasses import dataclass
from pathlib import Path
import time
from typing import Optional, Set, Union
import cv2

from src.detection.detector import YOLODetector
from src.input.video_stream import VideoMetadata, VideoStream
from src.tracking.tracker import ByteTracker
from src.utils.config_loader import get_project_root


@dataclass
class VideoTrackingResult:
    """Quantitative performance and tracking statistics for a video run."""

    source_path: str
    output_path: Optional[str]
    metadata: VideoMetadata
    frames_processed: int
    frames_with_detections: int
    unique_track_ids: int
    average_active_tracks: float
    total_time_seconds: float
    average_processing_fps: float
    average_inference_latency_ms: float
    average_tracking_latency_ms: float


class VideoTrackingPipeline:
    """Orchestrates video frame reading, YOLO detection, ByteTrack tracking, and video export."""

    def __init__(self, detector: YOLODetector, tracker: ByteTracker) -> None:
        """Initialize pipeline with detector and tracker instances."""
        self.detector = detector
        self.tracker = tracker

    def process_video(
        self,
        video_source: Union[str, int, Path],
        output_path: Optional[Union[str, Path]] = None,
        max_frames: Optional[int] = None,
        save_annotated: bool = True,
        skip_frames: int = 0,
    ) -> VideoTrackingResult:
        """Run object tracking on video stream and collect quantitative metrics.

        Args:
            video_source: Input video path, camera index, or stream URL.
            output_path: Destination path for annotated MP4 video.
            max_frames: Max frames to process (None = entire video).
            save_annotated: If True, writes annotated video with trajectory trails to disk.
            skip_frames: Frame skipping parameter.

        Returns:
            VideoTrackingResult with complete tracking and performance metrics.
        """
        self.tracker.reset()

        resolved_out_path: Optional[Path] = None
        writer: Optional[cv2.VideoWriter] = None

        with VideoStream(video_source, skip_frames=skip_frames) as stream:
            meta = stream.get_metadata()

            if save_annotated and output_path:
                resolved_out_path = Path(output_path)
                if not resolved_out_path.is_absolute():
                    resolved_out_path = get_project_root() / resolved_out_path
                resolved_out_path.parent.mkdir(parents=True, exist_ok=True)

                fourcc = cv2.VideoWriter_fourcc(*"mp4v")
                writer = cv2.VideoWriter(
                    str(resolved_out_path), fourcc, meta.fps, (meta.width, meta.height)
                )

            frames_processed = 0
            frames_with_detections = 0
            seen_track_ids: Set[int] = set()
            active_tracks_sum = 0

            total_infer_time = 0.0
            total_track_time = 0.0

            pipeline_start = time.perf_counter()

            try:
                for frame_idx, frame in stream:
                    if max_frames is not None and frames_processed >= max_frames:
                        break

                    # 1. Object Detection
                    infer_start = time.perf_counter()
                    detections = self.detector.detect(frame)
                    infer_dur = time.perf_counter() - infer_start
                    total_infer_time += infer_dur

                    if detections:
                        frames_with_detections += 1

                    # 2. ByteTrack Association
                    track_start = time.perf_counter()
                    active_tracks = self.tracker.update(detections, frame_idx=frame_idx)
                    track_dur = time.perf_counter() - track_start
                    total_track_time += track_dur

                    active_tracks_sum += len(active_tracks)
                    for trk in active_tracks:
                        seen_track_ids.add(trk.track_id)

                    frames_processed += 1

                    # 3. Video Annotation & Export
                    if writer is not None:
                        annotated = self.tracker.annotate(frame, active_tracks)

                        elapsed = time.perf_counter() - pipeline_start
                        fps_display = frames_processed / elapsed if elapsed > 0 else 0.0
                        overlay = (
                            f"ByteTrack | Frame: {frame_idx} | "
                            f"Active: {len(active_tracks)} | "
                            f"Unique IDs: {len(seen_track_ids)} | "
                            f"FPS: {fps_display:.1f}"
                        )
                        cv2.putText(
                            annotated,
                            overlay,
                            (15, 30),
                            cv2.FONT_HERSHEY_SIMPLEX,
                            0.65,
                            (0, 255, 255),
                            2,
                            cv2.LINE_AA,
                        )
                        writer.write(annotated)
            finally:
                if writer is not None:
                    writer.release()

            total_elapsed = time.perf_counter() - pipeline_start
            avg_fps = (frames_processed / total_elapsed) if total_elapsed > 0 else 0.0
            avg_infer_latency = (
                (total_infer_time / frames_processed * 1000.0) if frames_processed > 0 else 0.0
            )
            avg_track_latency = (
                (total_track_time / frames_processed * 1000.0) if frames_processed > 0 else 0.0
            )
            avg_active_tracks = (
                (active_tracks_sum / frames_processed) if frames_processed > 0 else 0.0
            )

            return VideoTrackingResult(
                source_path=str(video_source),
                output_path=str(resolved_out_path) if resolved_out_path else None,
                metadata=meta,
                frames_processed=frames_processed,
                frames_with_detections=frames_with_detections,
                unique_track_ids=len(seen_track_ids),
                average_active_tracks=avg_active_tracks,
                total_time_seconds=total_elapsed,
                average_processing_fps=avg_fps,
                average_inference_latency_ms=avg_infer_latency,
                average_tracking_latency_ms=avg_track_latency,
            )
