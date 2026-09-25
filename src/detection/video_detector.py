"""Video object detection pipeline connecting VideoStream and YOLODetector."""

from dataclasses import dataclass
from pathlib import Path
import time
from typing import Optional, Union
import cv2

from src.detection.detector import YOLODetector
from src.input.video_stream import VideoMetadata, VideoStream
from src.utils.config_loader import get_project_root


@dataclass
class VideoProcessingResult:
    """Quantitative performance and processing metrics for a video run."""

    source_path: str
    output_path: Optional[str]
    metadata: VideoMetadata
    frames_processed: int
    total_time_seconds: float
    total_inference_time_seconds: float
    average_processing_fps: float
    average_inference_latency_ms: float
    total_detections: int


class VideoDetectorPipeline:
    """Orchestrates frame ingestion, YOLO GPU inference, and optional video recording."""

    def __init__(self, detector: YOLODetector) -> None:
        """Initialize pipeline with a configured detector."""
        self.detector = detector

    def process_video(
        self,
        video_source: Union[str, int, Path],
        output_path: Optional[Union[str, Path]] = None,
        max_frames: Optional[int] = None,
        save_annotated: bool = True,
        skip_frames: int = 0,
    ) -> VideoProcessingResult:
        """Stream a video source through the detector and measure throughput.

        Args:
            video_source: Path to input video or camera stream.
            output_path: Destination path for annotated MP4 (optional).
            max_frames: Maximum number of frames to process (None = entire stream).
            save_annotated: Whether to encode and save annotated video to disk.
            skip_frames: Number of frames to skip between detections.

        Returns:
            VideoProcessingResult with full performance metrics.
        """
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
            total_detections = 0
            total_infer_time = 0.0

            start_time = time.perf_counter()

            try:
                for frame_idx, frame in stream:
                    if max_frames is not None and frames_processed >= max_frames:
                        break

                    infer_start = time.perf_counter()
                    detections = self.detector.detect(frame)
                    infer_duration = time.perf_counter() - infer_start

                    total_infer_time += infer_duration
                    total_detections += len(detections)
                    frames_processed += 1

                    if writer is not None:
                        annotated = self.detector.annotate(frame, detections)
                        # Add runtime telemetry overlay
                        fps_display = frames_processed / (time.perf_counter() - start_time)
                        overlay_text = f"YOLO11n (RTX 4060) | Frame: {frame_idx} | Det: {len(detections)} | FPS: {fps_display:.1f}"
                        cv2.putText(
                            annotated,
                            overlay_text,
                            (15, 30),
                            cv2.FONT_HERSHEY_SIMPLEX,
                            0.7,
                            (0, 255, 255),
                            2,
                            cv2.LINE_AA,
                        )
                        writer.write(annotated)
            finally:
                if writer is not None:
                    writer.release()

            total_elapsed = time.perf_counter() - start_time
            avg_fps = (frames_processed / total_elapsed) if total_elapsed > 0 else 0.0
            avg_latency_ms = (
                (total_infer_time / frames_processed * 1000.0) if frames_processed > 0 else 0.0
            )

            return VideoProcessingResult(
                source_path=str(video_source),
                output_path=str(resolved_out_path) if resolved_out_path else None,
                metadata=meta,
                frames_processed=frames_processed,
                total_time_seconds=total_elapsed,
                total_inference_time_seconds=total_infer_time,
                average_processing_fps=avg_fps,
                average_inference_latency_ms=avg_latency_ms,
                total_detections=total_detections,
            )
