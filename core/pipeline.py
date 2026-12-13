"""Background capture and CV inference pipeline for SENTINEL AI."""

from __future__ import annotations

import threading
import time
from typing import Any

from analytics.analytics_engine import AnalyticsEngine
from config import SentinelConfig, get_device_info
from core.camera import WebcamCapture
from core.detector import YOLODetector
from core.processor import FrameProcessor
from core.tracker import TrackHistoryManager
from database.db import DatabaseManager
from database.event_repository import EventRepository
from database.models import EventType, Severity, SurveillanceEvent
from utils.alert_manager import AlertManager
from utils.helpers import LatestFrameBuffer
from utils.image_utils import create_status_frame, encode_jpeg
from utils.logger import get_logger, set_log_level

logger = get_logger("pipeline")


class SurveillancePipeline:
    """Orchestrates background webcam capture, CV inference, analytics, and clean shutdown."""

    def __init__(self, config: SentinelConfig | None = None) -> None:
        self.config = config or SentinelConfig.load()
        set_log_level(self.config.log_level)

        self.db = DatabaseManager(self.config.db_path)
        self.repository = EventRepository(self.db)
        self.alert_manager = AlertManager(sound_enabled=self.config.sound_alerts_enabled)
        self.frame_buffer = LatestFrameBuffer()
        self.track_history = TrackHistoryManager()

        self.camera = WebcamCapture(
            camera_index=self.config.camera_index,
            width=self.config.frame_width,
            height=self.config.frame_height,
            fps=self.config.camera_fps,
        )
        self.detector = YOLODetector(
            model_name=self.config.model_name,
            pose_model_name=self.config.pose_model_name,
            device=self.config.device,
            models_dir=self.config.models_dir,
        )
        self.analytics = AnalyticsEngine(
            config=self.config,
            repository=self.repository,
            alert_manager=self.alert_manager,
        )
        self.processor = FrameProcessor(
            config=self.config,
            detector=self.detector,
            analytics=self.analytics,
            track_history=self.track_history,
        )

        self._lock = threading.RLock()
        self._stop_event = threading.Event()
        self._worker: threading.Thread | None = None
        self._running = False
        self._last_detections: list[dict[str, Any]] = []
        self._last_fps = 0.0
        self._last_inference_ms = 0.0
        self._publish_status_frame("CAMERA STANDBY", "Press Start Camera to begin live AI surveillance")

    def start_camera(self) -> dict[str, Any]:
        """Start the background capture and inference worker thread."""
        with self._lock:
            if self._running and self._worker is not None and self._worker.is_alive():
                return self.get_status()

            self._stop_event.clear()
            self.detector.reset_tracker()
            self.track_history.clear()

            opened = self.camera.open()
            if not opened:
                health = self.camera.get_health()
                err = health.get("last_error") or "Webcam failed to open"
                self._publish_status_frame("CAMERA ERROR", err, is_error=True)
                self.repository.insert_event(
                    SurveillanceEvent(
                        event_type=EventType.SYSTEM,
                        description=err,
                        severity=Severity.HIGH,
                    )
                )
                return self.get_status()

            self._running = True
            self._worker = threading.Thread(
                target=self._worker_loop,
                name="SurveillanceWorker",
                daemon=True,
            )
            self._worker.start()
            self.repository.insert_event(
                SurveillanceEvent(
                    event_type=EventType.SYSTEM,
                    description=f"Surveillance started on camera index {self.config.camera_index}",
                    severity=Severity.INFO,
                )
            )
            return self.get_status()

    def stop_camera(self) -> dict[str, Any]:
        """Immediately stop the camera capture and inference thread."""
        with self._lock:
            self._stop_event.set()
            worker = self._worker
            self._running = False

        if worker is not None and worker.is_alive():
            worker.join(timeout=4.0)

        self.camera.release()
        self.analytics.flush_events()
        self._last_fps = 0.0
        self._last_inference_ms = 0.0
        self._last_detections = []
        self._publish_status_frame("CAMERA STOPPED", "Webcam feed halted by operator")
        self.repository.insert_event(
            SurveillanceEvent(
                event_type=EventType.SYSTEM,
                description="Surveillance camera stopped",
                severity=Severity.INFO,
            )
        )
        return self.get_status()

    def _worker_loop(self) -> None:
        logger.info("Surveillance worker thread started")
        last_error_logged = ""
        while not self._stop_event.is_set():
            loop_start = time.perf_counter()
            ok, frame = self.camera.read()
            if not ok or frame is None:
                health = self.camera.get_health()
                err = health.get("last_error") or "Waiting for webcam frame..."
                if err != last_error_logged:
                    last_error_logged = err
                    self._publish_status_frame(
                        "CAMERA DISCONNECTED",
                        err,
                        is_error=True,
                    )
                time.sleep(0.15)
                continue

            last_error_logged = ""
            try:
                jpeg_bytes, telemetry = self.processor.process(frame)
                h, w = frame.shape[:2]
                self.frame_buffer.put(jpeg_bytes, w, h)
                self._last_fps = telemetry["fps"]
                self._last_inference_ms = telemetry["inference_ms"]
                self._last_detections = telemetry["detections"]
            except Exception as exc:
                logger.exception("Error in frame processing loop: %s", exc)
                time.sleep(0.05)

            # Throttle loop to target_fps to prevent unnecessary CPU saturation
            target_period = 1.0 / max(1.0, float(self.config.target_fps))
            elapsed = time.perf_counter() - loop_start
            if elapsed < target_period:
                time.sleep(target_period - elapsed)

        logger.info("Surveillance worker thread exited cleanly")

    def update_settings(self, updates: dict[str, Any]) -> SentinelConfig:
        """Validate, persist, and apply runtime configuration updates."""
        with self._lock:
            candidate = SentinelConfig(**self.config.to_dict())
            valid_fields = set(candidate.__dataclass_fields__.keys())
            for key, value in updates.items():
                if key in valid_fields:
                    setattr(candidate, key, value)
            candidate.validate()

            cam_changed = (
                candidate.camera_index != self.config.camera_index
                or candidate.frame_width != self.config.frame_width
                or candidate.frame_height != self.config.frame_height
                or candidate.camera_fps != self.config.camera_fps
            )
            self.config = candidate
            self.config.save()
            set_log_level(self.config.log_level)

            self.processor.update_config(self.config)
            self.analytics.apply_config(self.config)
            if cam_changed:
                self.camera.reconfigure(
                    self.config.camera_index,
                    self.config.frame_width,
                    self.config.frame_height,
                    self.config.camera_fps,
                )
            return self.config

    def reset_counters(self) -> None:
        self.analytics.reset_counters()

    def get_status(self) -> dict[str, Any]:
        cam_health = self.camera.get_health()
        dev_info = get_device_info()
        return {
            "pipeline_running": self._running,
            "camera": cam_health,
            "device": self.detector.device,
            "device_info": dev_info,
            "fps": round(self._last_fps, 2),
            "inference_ms": round(self._last_inference_ms, 2),
            "detection_enabled": self.config.detection_enabled,
            "tracking_enabled": self.config.tracking_enabled,
            "alerts_enabled": self.config.alerts_enabled,
            "counting_enabled": self.config.counting_enabled,
            "intrusion_enabled": self.config.intrusion_enabled,
            "loitering_enabled": self.config.loitering_enabled,
            "fall_detection_enabled": self.config.fall_detection_enabled,
            "active_detections": len(self._last_detections),
            "active_tracks": self.track_history.get_active_summary(time.monotonic()),
        }

    def _publish_status_frame(self, title: str, subtitle: str, is_error: bool = False) -> None:
        frame = create_status_frame(
            title,
            subtitle,
            width=self.config.frame_width,
            height=self.config.frame_height,
            is_error=is_error,
        )
        self.frame_buffer.put(encode_jpeg(frame, quality=85), self.config.frame_width, self.config.frame_height)

    def shutdown(self) -> None:
        """Release camera, worker threads, alert manager, and flush DB writes."""
        self.stop_camera()
        self.analytics.flush_events()
        self.alert_manager.shutdown()
