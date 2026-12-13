"""Coordinates analytics modules, metrics aggregation, and batched SQLite event persistence."""

from __future__ import annotations

import threading
import time
from collections import deque
from datetime import datetime
from typing import Any, Sequence

import numpy as np

from analytics.fall_detector import FallDetector
from analytics.intrusion_detector import IntrusionDetector
from analytics.loitering_detector import LoiteringDetector
from analytics.people_counter import PeopleCounter
from config import SentinelConfig
from database.event_repository import EventRepository
from database.models import EventType, Severity, SurveillanceEvent
from utils.alert_manager import AlertManager
from utils.helpers import denormalize_line, denormalize_polygon
from utils.image_utils import save_snapshot
from utils.logger import get_logger

logger = get_logger("analytics_engine")


class AnalyticsEngine:
    """Central surveillance analytics coordinator and real-time metrics tracker."""

    def __init__(
        self,
        config: SentinelConfig,
        repository: EventRepository,
        alert_manager: AlertManager,
    ) -> None:
        self.config = config
        self.repository = repository
        self.alert_manager = alert_manager
        self._lock = threading.RLock()

        w, h = config.frame_width, config.frame_height
        self.people_counter = PeopleCounter(
            line=denormalize_line(config.counting_line, w, h),
            enabled=config.counting_enabled,
            invert_direction=config.counting_invert_direction,
        )
        self.intrusion_detector = IntrusionDetector(
            polygon=denormalize_polygon(config.intrusion_zone, w, h),
            enabled=config.intrusion_enabled,
        )
        self.loitering_detector = LoiteringDetector(
            polygon=denormalize_polygon(config.loitering_zone, w, h),
            threshold_sec=config.loitering_threshold_sec,
            enabled=config.loitering_enabled,
        )
        self.fall_detector = FallDetector(
            enabled=config.fall_detection_enabled,
            confirmation_sec=config.fall_confirmation_sec,
            torso_angle_threshold=config.fall_torso_angle_threshold,
            aspect_ratio_threshold=config.fall_aspect_ratio_threshold,
        )

        # Runtime telemetry counters
        self._seen_person_ids: set[int] = set()
        self._logged_detection_ids: set[int] = set()
        self._current_people_in_frame = 0
        self._total_detected_objects = 0
        self._fps_window: deque[float] = deque(maxlen=40)
        self._conf_window: deque[float] = deque(maxlen=120)
        self._inference_ms_window: deque[float] = deque(maxlen=40)
        self._monitored_seconds = 0.0
        self._last_update_mono: float | None = None
        self._last_metric_persist = 0.0
        self._last_frame_size = (w, h)
        self._pending_events: list[SurveillanceEvent] = []
        self._last_flush_time = time.monotonic()

    def apply_config(self, config: SentinelConfig, frame_size: tuple[int, int] | None = None) -> None:
        with self._lock:
            self.config = config
            w, h = frame_size or self._last_frame_size
            self._last_frame_size = (w, h)
            self.people_counter.configure(
                line=denormalize_line(config.counting_line, w, h),
                enabled=config.counting_enabled,
                invert_direction=config.counting_invert_direction,
            )
            self.intrusion_detector.configure(
                polygon=denormalize_polygon(config.intrusion_zone, w, h),
                enabled=config.intrusion_enabled,
            )
            self.loitering_detector.configure(
                polygon=denormalize_polygon(config.loitering_zone, w, h),
                threshold_sec=config.loitering_threshold_sec,
                enabled=config.loitering_enabled,
            )
            self.fall_detector.configure(
                enabled=config.fall_detection_enabled,
                confirmation_sec=config.fall_confirmation_sec,
                torso_angle_threshold=config.fall_torso_angle_threshold,
                aspect_ratio_threshold=config.fall_aspect_ratio_threshold,
            )
            self.alert_manager.set_sound_enabled(config.sound_alerts_enabled)

    def reset_counters(self) -> None:
        with self._lock:
            self.people_counter.reset()
            self.intrusion_detector.reset()
            self.loitering_detector.reset()
            self.fall_detector.reset()
            self._seen_person_ids.clear()
            self._logged_detection_ids.clear()
            self._current_people_in_frame = 0
            self._total_detected_objects = 0

    def process_frame_analytics(
        self,
        frame: np.ndarray,
        detections: Sequence[dict[str, Any]],
        pose_keypoints: dict[int, np.ndarray],
        *,
        fps: float,
        inference_ms: float,
    ) -> dict[str, Any]:
        """Run all analytics detectors on the frame detections and persist events."""
        with self._lock:
            h, w = frame.shape[:2]
            if (w, h) != self._last_frame_size:
                self.apply_config(self.config, frame_size=(w, h))

            now_mono = time.monotonic()
            now_iso = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
            if self._last_update_mono is not None:
                dt = min(2.0, max(0.0, now_mono - self._last_update_mono))
                self._monitored_seconds += dt
            self._last_update_mono = now_mono

            self._fps_window.append(float(fps))
            self._inference_ms_window.append(float(inference_ms))
            for det in detections:
                self._conf_window.append(float(det["confidence"]))

            persons = [d for d in detections if d["class_name"] == "person"]
            self._current_people_in_frame = len(persons)
            self._total_detected_objects = len(detections)

            for p in persons:
                tid = p.get("track_id")
                if tid is not None:
                    self._seen_person_ids.add(int(tid))

            # Log general informational detection once per new persistent track ID
            if self.config.alerts_enabled:
                for p in persons:
                    tid = p.get("track_id")
                    if tid is not None and int(tid) not in self._logged_detection_ids:
                        self._logged_detection_ids.add(int(tid))
                        self._pending_events.append(
                            SurveillanceEvent(
                                event_type=EventType.DETECTION,
                                tracking_id=int(tid),
                                description=f"Person detected and assigned Tracking ID #{int(tid)} (conf {p['confidence']:.2f})",
                                severity=Severity.INFO,
                                timestamp=now_iso,
                                dedupe_key=f"DETECTION:{int(tid)}:{now_iso[:13]}",
                            )
                        )

            # 1. People counting
            crossing_events = self.people_counter.update(persons, now=now_mono)
            for cross in crossing_events:
                self._pending_events.append(
                    SurveillanceEvent(
                        event_type=cross.direction,
                        tracking_id=cross.track_id,
                        description=f"Person #{cross.track_id} crossed virtual line ({cross.direction})",
                        severity=Severity.INFO,
                        timestamp=now_iso,
                    )
                )

            # 2. Restricted-zone intrusion
            intrusion_alerts = self.intrusion_detector.update(persons, now=now_mono)
            if self.config.alerts_enabled:
                for alert in intrusion_alerts:
                    snap = self._maybe_save_snapshot(frame, f"intrusion_id{alert.track_id}")
                    self._pending_events.append(
                        SurveillanceEvent(
                            event_type=EventType.INTRUSION,
                            tracking_id=alert.track_id,
                            description=f"Restricted zone intrusion by Tracking ID #{alert.track_id}",
                            severity=Severity.HIGH,
                            timestamp=now_iso,
                            snapshot_path=snap,
                            dedupe_key=alert.dedupe_key,
                        )
                    )
                    self.alert_manager.trigger(Severity.HIGH, EventType.INTRUSION)

            # 3. Loitering
            loitering_alerts = self.loitering_detector.update(persons, now=now_mono)
            if self.config.alerts_enabled:
                for alert in loitering_alerts:
                    snap = self._maybe_save_snapshot(frame, f"loitering_id{alert.track_id}")
                    self._pending_events.append(
                        SurveillanceEvent(
                            event_type=EventType.LOITERING,
                            tracking_id=alert.track_id,
                            description=(
                                f"Tracking ID #{alert.track_id} dwelled in monitored zone for "
                                f"{alert.dwell_seconds:.1f}s (threshold {alert.threshold_seconds:.0f}s)"
                            ),
                            severity=Severity.MEDIUM,
                            timestamp=now_iso,
                            snapshot_path=snap,
                            dedupe_key=alert.dedupe_key,
                        )
                    )
                    self.alert_manager.trigger(Severity.MEDIUM, EventType.LOITERING)

            # 4. Possible fall detection
            tracked_poses = [
                {
                    "track_id": p.get("track_id"),
                    "bbox": p["bbox"],
                    "keypoints": pose_keypoints.get(int(p["track_id"])) if p.get("track_id") is not None else None,
                }
                for p in persons
            ]
            fall_alerts = self.fall_detector.update(tracked_poses, frame_height=h, now=now_mono)
            if self.config.alerts_enabled:
                for alert in fall_alerts:
                    snap = self._maybe_save_snapshot(frame, f"possible_fall_id{alert.track_id}")
                    self._pending_events.append(
                        SurveillanceEvent(
                            event_type=EventType.POSSIBLE_FALL,
                            tracking_id=alert.track_id,
                            description=(
                                f"{alert.label} for Tracking ID #{alert.track_id} "
                                f"(torso angle {alert.torso_angle_deg:.1f} deg, confirmed over {alert.confirmation_duration_sec:.1f}s)"
                            ),
                            severity=Severity.CRITICAL,
                            timestamp=now_iso,
                            snapshot_path=snap,
                            dedupe_key=alert.dedupe_key,
                        )
                    )
                    self.alert_manager.trigger(Severity.CRITICAL, EventType.POSSIBLE_FALL)

            # Flush batched DB events immediately on high/critical alerts or every 1.0s
            has_urgent = bool(intrusion_alerts or fall_alerts or loitering_alerts)
            if self._pending_events and (has_urgent or (now_mono - self._last_flush_time) >= 1.0):
                self.flush_events()

            # Persist periodic metric sample every 3 seconds
            if (now_mono - self._last_metric_persist) >= 3.0:
                self._last_metric_persist = now_mono
                avg_fps = self._mean(self._fps_window)
                avg_conf = self._mean(self._conf_window)
                self.repository.record_metric_sample(
                    detected_people=len(persons),
                    occupancy=self.people_counter.occupancy,
                    entries=self.people_counter.entries,
                    exits=self.people_counter.exits,
                    avg_fps=avg_fps,
                    avg_confidence=avg_conf,
                    timestamp=now_iso,
                )

            return {
                "counting_line": denormalize_line(self.config.counting_line, w, h),
                "intrusion_polygon": denormalize_polygon(self.config.intrusion_zone, w, h),
                "loitering_polygon": denormalize_polygon(self.config.loitering_zone, w, h),
                "entries": self.people_counter.entries,
                "exits": self.people_counter.exits,
                "occupancy": self.people_counter.occupancy,
                "intrusion_active": len(self.intrusion_detector.active_ids) > 0,
                "intrusion_active_ids": self.intrusion_detector.active_ids,
                "loitering_dwells": self.loitering_detector.get_dwell_times(now=now_mono),
                "loitering_active_ids": self.loitering_detector.active_alerted_ids,
                "fall_active_ids": self.fall_detector.active_fall_ids,
                "fall_postures": self.fall_detector.current_postures,
            }

    def flush_events(self) -> None:
        with self._lock:
            if not self._pending_events:
                return
            batch = list(self._pending_events)
            self._pending_events.clear()
            self._last_flush_time = time.monotonic()
        try:
            self.repository.insert_events_batch(batch)
        except Exception as exc:
            logger.error("Failed to flush event batch to SQLite: %s", exc)

    def get_live_stats(self) -> dict[str, Any]:
        with self._lock:
            counts = self.repository.count_events()
            intrusion_alerts = counts.get(EventType.INTRUSION, 0)
            loitering_alerts = counts.get(EventType.LOITERING, 0)
            fall_alerts = counts.get(EventType.POSSIBLE_FALL, 0)
            return {
                "total_detected_people": len(self._seen_person_ids),
                "current_people_in_frame": self._current_people_in_frame,
                "current_objects_in_frame": self._total_detected_objects,
                "current_occupancy": self.people_counter.occupancy,
                "entries": self.people_counter.entries,
                "exits": self.people_counter.exits,
                "intrusion_count_session": self.intrusion_detector.total_intrusions,
                "loitering_count_session": self.loitering_detector.total_loitering_alerts,
                "fall_count_session": self.fall_detector.total_fall_alerts,
                "intrusion_alerts_total": intrusion_alerts,
                "loitering_alerts_total": loitering_alerts,
                "fall_alerts_total": fall_alerts,
                "total_alerts": intrusion_alerts + loitering_alerts + fall_alerts,
                "unacknowledged_events": counts.get("unacknowledged", 0),
                "total_stored_events": counts.get("total", 0),
                "average_confidence": round(self._mean(self._conf_window), 3),
                "average_fps": round(self._mean(self._fps_window), 2),
                "average_inference_ms": round(self._mean(self._inference_ms_window), 2),
                "monitored_seconds": round(self._monitored_seconds, 1),
                "active_intrusion_ids": sorted(self.intrusion_detector.active_ids),
                "active_loitering_ids": sorted(self.loitering_detector.active_alerted_ids),
                "active_fall_ids": sorted(self.fall_detector.active_fall_ids),
            }

    def _maybe_save_snapshot(self, frame: np.ndarray, prefix: str) -> str | None:
        if not self.config.save_snapshots:
            return None
        try:
            return save_snapshot(frame, self.config.snapshots_dir, prefix=prefix)
        except Exception as exc:
            logger.error("Failed to save snapshot: %s", exc)
            return None

    @staticmethod
    def _mean(values: deque[float]) -> float:
        return sum(values) / len(values) if values else 0.0
