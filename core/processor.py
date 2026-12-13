"""Frame processor combining detection, tracking, pose estimation, analytics, and rendering."""

from __future__ import annotations

import time
from typing import Any

import numpy as np

from analytics.analytics_engine import AnalyticsEngine
from config import SentinelConfig
from core.detector import YOLODetector
from core.tracker import TrackHistoryManager
from utils.image_utils import draw_surveillance_overlay, encode_jpeg


class FrameProcessor:
    """Processes single video frames through CV models and analytics."""

    def __init__(
        self,
        config: SentinelConfig,
        detector: YOLODetector,
        analytics: AnalyticsEngine,
        track_history: TrackHistoryManager,
    ) -> None:
        self.config = config
        self.detector = detector
        self.analytics = analytics
        self.track_history = track_history

        self._frame_counter = 0
        self._last_detections: list[dict[str, Any]] = []
        self._last_poses: dict[int, np.ndarray] = {}
        self._last_inference_ms = 0.0
        self._fps_ema = 0.0
        self._last_frame_time: float | None = None

    def update_config(self, config: SentinelConfig) -> None:
        self.config = config
        self.detector.set_device(config.device)
        if config.model_name != self.detector.model_name:
            self.detector.load_detection_model(config.model_name)
        if config.pose_model_name != self.detector.pose_model_name:
            self.detector.load_pose_model(config.pose_model_name)
        self.detector.update_tracker_params(
            track_high_thresh=config.track_high_thresh,
            track_low_thresh=config.track_low_thresh,
            new_track_thresh=config.new_track_thresh,
            track_buffer=config.track_buffer,
            match_thresh=config.match_thresh,
        )

    def process(self, frame: np.ndarray) -> tuple[bytes, dict[str, Any]]:
        """Process one BGR frame and return (annotated_jpeg_bytes, telemetry_snapshot)."""
        now = time.perf_counter()
        if self._last_frame_time is not None:
            dt = max(1e-4, now - self._last_frame_time)
            inst_fps = 1.0 / dt
            self._fps_ema = inst_fps if self._fps_ema == 0.0 else (0.85 * self._fps_ema + 0.15 * inst_fps)
        self._last_frame_time = now
        self._frame_counter += 1

        run_inference = (self._frame_counter - 1) % max(1, int(self.config.frame_skip)) == 0
        detections = self._last_detections
        pose_keypoints = self._last_poses
        inference_ms = self._last_inference_ms

        if self.config.detection_enabled and run_inference:
            detections, det_ms = self.detector.detect(
                frame,
                confidence=self.config.confidence_threshold,
                iou=self.config.iou_threshold,
                imgsz=self.config.inference_size,
                enabled_classes=self.config.enabled_classes,
                use_tracking=self.config.tracking_enabled,
            )
            pose_ms = 0.0
            if self.config.fall_detection_enabled:
                person_dets = [d for d in detections if d["class_name"] == "person"]
                pose_keypoints, pose_ms = self.detector.estimate_poses(
                    frame,
                    person_dets,
                    confidence=max(0.30, self.config.confidence_threshold - 0.10),
                    imgsz=self.config.inference_size,
                )
            else:
                pose_keypoints = {}

            inference_ms = det_ms + pose_ms
            self._last_detections = detections
            self._last_poses = pose_keypoints
            self._last_inference_ms = inference_ms
            self.track_history.update(detections, time.monotonic())
        elif not self.config.detection_enabled:
            detections = []
            pose_keypoints = {}
            inference_ms = 0.0
            self._last_detections = []
            self._last_poses = {}
            self._last_inference_ms = 0.0

        overlay_state = self.analytics.process_frame_analytics(
            frame,
            detections,
            pose_keypoints,
            fps=self._fps_ema,
            inference_ms=inference_ms,
        )

        annotated = draw_surveillance_overlay(
            frame,
            detections,
            counting_enabled=self.config.counting_enabled,
            counting_line=overlay_state["counting_line"],
            entries=overlay_state["entries"],
            exits=overlay_state["exits"],
            intrusion_enabled=self.config.intrusion_enabled,
            intrusion_polygon=overlay_state["intrusion_polygon"],
            intrusion_active=overlay_state["intrusion_active"],
            loitering_enabled=self.config.loitering_enabled,
            loitering_polygon=overlay_state["loitering_polygon"],
            loitering_dwells=overlay_state["loitering_dwells"],
            loitering_active_ids=overlay_state["loitering_active_ids"],
            intrusion_active_ids=overlay_state["intrusion_active_ids"],
            fall_active_ids=overlay_state["fall_active_ids"],
            fall_postures=overlay_state["fall_postures"],
            pose_keypoints=pose_keypoints,
            fps=self._fps_ema,
            inference_ms=inference_ms,
            device=self.detector.device,
            occupancy=overlay_state["occupancy"],
        )

        jpeg_bytes = encode_jpeg(annotated, quality=80)
        telemetry = {
            "fps": round(self._fps_ema, 2),
            "inference_ms": round(inference_ms, 2),
            "detections": detections,
        }
        return jpeg_bytes, telemetry
