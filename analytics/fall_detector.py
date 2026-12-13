"""Multi-factor temporal fall detection using YOLOv8-Pose keypoints and bbox geometry."""

from __future__ import annotations

import math
import time
from collections import deque
from dataclasses import dataclass
from typing import Any, Sequence

import numpy as np

# COCO 17-keypoint indices
NOSE = 0
LEFT_SHOULDER = 5
RIGHT_SHOULDER = 6
LEFT_HIP = 11
RIGHT_HIP = 12
LEFT_KNEE = 13
RIGHT_KNEE = 14
LEFT_ANKLE = 15
RIGHT_ANKLE = 16


@dataclass
class FallAlert:
    track_id: int
    episode_id: int
    torso_angle_deg: float
    aspect_ratio: float
    posture: str
    confirmation_duration_sec: float
    timestamp: float
    label: str
    dedupe_key: str


@dataclass
class _PostureSample:
    timestamp: float
    posture: str
    torso_angle: float
    aspect_ratio: float
    center_y_norm: float
    height_norm: float
    fall_score: float


class FallDetector:
    """Detects possible falls by combining pose torso angle, proportions, bbox geometry,
    and temporal posture transitions across consecutive frames tracked by ID.

    Never uses single-frame aspect ratio alone, distinguishes sitting and bending
    from lying/fallen postures, and always labels events as POSSIBLE FALL DETECTED.
    """

    ALERT_LABEL = "POSSIBLE FALL DETECTED"

    def __init__(
        self,
        *,
        enabled: bool = True,
        confirmation_sec: float = 1.5,
        torso_angle_threshold: float = 50.0,
        aspect_ratio_threshold: float = 1.10,
        min_consecutive_frames: int = 3,
        recovery_grace_sec: float = 2.0,
    ) -> None:
        self.enabled = enabled
        self.confirmation_sec = float(confirmation_sec)
        self.torso_angle_threshold = float(torso_angle_threshold)
        self.aspect_ratio_threshold = float(aspect_ratio_threshold)
        self.min_consecutive_frames = int(min_consecutive_frames)
        self.recovery_grace_sec = float(recovery_grace_sec)

        self._history: dict[int, deque[_PostureSample]] = {}
        self._lying_since: dict[int, float] = {}
        self._lying_frames: dict[int, int] = {}
        self._last_lying_at: dict[int, float] = {}
        self._last_posture: dict[int, str] = {}
        self._episode_num: dict[int, int] = {}
        self._alerted_ids: set[int] = set()
        self.total_fall_alerts = 0

    @property
    def active_fall_ids(self) -> set[int]:
        return set(self._alerted_ids)

    @property
    def current_postures(self) -> dict[int, str]:
        return dict(self._last_posture)

    def configure(
        self,
        *,
        enabled: bool | None = None,
        confirmation_sec: float | None = None,
        torso_angle_threshold: float | None = None,
        aspect_ratio_threshold: float | None = None,
    ) -> None:
        if enabled is not None:
            self.enabled = bool(enabled)
            if not self.enabled:
                self._alerted_ids.clear()
        if confirmation_sec is not None:
            self.confirmation_sec = max(0.4, float(confirmation_sec))
        if torso_angle_threshold is not None:
            self.torso_angle_threshold = float(torso_angle_threshold)
        if aspect_ratio_threshold is not None:
            self.aspect_ratio_threshold = float(aspect_ratio_threshold)

    def reset(self) -> None:
        self._history.clear()
        self._lying_since.clear()
        self._lying_frames.clear()
        self._last_lying_at.clear()
        self._last_posture.clear()
        self._episode_num.clear()
        self._alerted_ids.clear()
        self.total_fall_alerts = 0

    def classify_frame_posture(
        self,
        bbox: Sequence[float],
        keypoints: np.ndarray | Sequence[Sequence[float]] | None,
        frame_height: int,
    ) -> tuple[str, float, float, float]:
        """Classify posture for a single frame using pose keypoints + bbox geometry.

        Returns (posture, torso_angle_deg, aspect_ratio, fall_score).
        """
        x1, y1, x2, y2 = [float(v) for v in bbox]
        bw = max(1.0, x2 - x1)
        bh = max(1.0, y2 - y1)
        aspect_ratio = bw / bh

        if keypoints is None or len(keypoints) < 17:
            return ("unknown", 0.0, aspect_ratio, 0.0)

        kp = np.asarray(keypoints, dtype=float)
        shoulder_pt = self._midpoint(kp[LEFT_SHOULDER], kp[RIGHT_SHOULDER])
        hip_pt = self._midpoint(kp[LEFT_HIP], kp[RIGHT_HIP])
        knee_pt = self._midpoint(kp[LEFT_KNEE], kp[RIGHT_KNEE])
        ankle_pt = self._midpoint(kp[LEFT_ANKLE], kp[RIGHT_ANKLE])

        if shoulder_pt is None and kp[NOSE][2] > 0.3:
            shoulder_pt = (float(kp[NOSE][0]), float(kp[NOSE][1]))

        if shoulder_pt is None or hip_pt is None:
            return ("unknown", 0.0, aspect_ratio, 0.0)

        # Torso angle relative to vertical axis (0° = upright, 90° = horizontal)
        dx = shoulder_pt[0] - hip_pt[0]
        dy = hip_pt[1] - shoulder_pt[1]  # positive when shoulders are above hips
        torso_angle = math.degrees(math.atan2(abs(dx), max(1.0, abs(dy))))
        if dy <= 0:
            # Inverted or completely flat/collapsed torso
            torso_angle = max(torso_angle, 75.0)

        torso_len = math.hypot(dx, dy)
        lower_pt = ankle_pt or knee_pt
        lower_vertical = (lower_pt[1] - hip_pt[1]) if lower_pt is not None else (bh * 0.4)
        total_vertical_span = abs((lower_pt[1] if lower_pt is not None else y2) - shoulder_pt[1])
        norm_height = bh / max(1.0, float(frame_height))

        # Distinguish sitting: upright torso (<38°) with compact lower-body vertical extension
        if torso_angle < 38.0 and aspect_ratio < 1.25:
            if knee_pt is not None and abs(knee_pt[1] - hip_pt[1]) < max(12.0, torso_len * 0.45):
                return ("sitting", torso_angle, aspect_ratio, 0.15)
            return ("standing", torso_angle, aspect_ratio, 0.05)

        # Distinguish bending: torso leans forward (38°..torso_angle_threshold) while hips remain
        # substantially elevated above ankles/knees and bounding box is not horizontal
        if (
            38.0 <= torso_angle < self.torso_angle_threshold
            and aspect_ratio < self.aspect_ratio_threshold
            and lower_vertical > max(18.0, torso_len * 0.45)
        ):
            return ("bending", torso_angle, aspect_ratio, 0.25)

        # Multi-factor lying / fallen evaluation (never single-frame aspect ratio alone):
        # Requires horizontal/collapsed torso angle AND either wide bbox or collapsed vertical span
        score = 0.0
        if torso_angle >= self.torso_angle_threshold:
            score += 0.45
        if torso_angle >= 68.0:
            score += 0.15
        if aspect_ratio >= self.aspect_ratio_threshold:
            score += 0.25
        if total_vertical_span < max(25.0, bw * 0.55) or norm_height < 0.35:
            score += 0.15

        if torso_angle >= self.torso_angle_threshold and score >= 0.60:
            return ("lying", torso_angle, aspect_ratio, min(1.0, score))

        if torso_angle >= 38.0:
            return ("bending", torso_angle, aspect_ratio, score)

        return ("standing", torso_angle, aspect_ratio, score)

    def update(
        self,
        tracked_poses: Sequence[dict[str, Any]],
        frame_height: int,
        now: float | None = None,
    ) -> list[FallAlert]:
        """Evaluate temporal posture trajectories across tracked IDs and return confirmed FallAlerts."""
        if now is None:
            now = time.monotonic()

        if not self.enabled:
            return []

        alerts: list[FallAlert] = []
        seen_ids: set[int] = set()
        fh = max(1.0, float(frame_height))

        for item in tracked_poses:
            track_id = item.get("track_id")
            if track_id is None:
                continue
            tid = int(track_id)
            seen_ids.add(tid)

            bbox = item["bbox"]
            keypoints = item.get("keypoints")
            x1, y1, x2, y2 = [float(v) for v in bbox]
            center_y_norm = ((y1 + y2) * 0.5) / fh
            height_norm = max(1.0, y2 - y1) / fh

            posture, torso_angle, aspect_ratio, score = self.classify_frame_posture(
                bbox, keypoints, int(fh)
            )
            self._last_posture[tid] = posture

            hist = self._history.setdefault(tid, deque(maxlen=45))
            hist.append(
                _PostureSample(
                    timestamp=now,
                    posture=posture,
                    torso_angle=torso_angle,
                    aspect_ratio=aspect_ratio,
                    center_y_norm=center_y_norm,
                    height_norm=height_norm,
                    fall_score=score,
                )
            )

            if posture == "lying":
                if tid not in self._lying_since:
                    self._lying_since[tid] = now
                    self._lying_frames[tid] = 1
                else:
                    self._lying_frames[tid] = self._lying_frames.get(tid, 0) + 1
                self._last_lying_at[tid] = now

                lying_duration = now - self._lying_since[tid]
                frames_count = self._lying_frames[tid]

                # Temporal confirmation: sustained lying across consecutive frames + confirmation period,
                # OR clear rapid downward posture transition followed by confirmation period
                if (
                    lying_duration >= self.confirmation_sec
                    and frames_count >= self.min_consecutive_frames
                    and self._has_temporal_evidence(hist)
                    and tid not in self._alerted_ids
                ):
                    ep = self._episode_num.get(tid, 0) + 1
                    self._episode_num[tid] = ep
                    self._alerted_ids.add(tid)
                    self.total_fall_alerts += 1
                    alerts.append(
                        FallAlert(
                            track_id=tid,
                            episode_id=ep,
                            torso_angle_deg=round(torso_angle, 1),
                            aspect_ratio=round(aspect_ratio, 2),
                            posture=posture,
                            confirmation_duration_sec=round(lying_duration, 2),
                            timestamp=now,
                            label=self.ALERT_LABEL,
                            dedupe_key=f"POSSIBLE_FALL:{tid}:ep{ep}:{int(now)}",
                        )
                    )
            else:
                # Reset lying streak only if non-lying posture persists or person clearly recovers
                if posture in ("standing", "sitting"):
                    self._lying_since.pop(tid, None)
                    self._lying_frames.pop(tid, None)
                    if tid in self._alerted_ids and (now - self._last_lying_at.get(tid, 0.0)) >= self.recovery_grace_sec:
                        self._alerted_ids.discard(tid)

        # Prune tracks missing for > 15s
        stale = [
            tid
            for tid, hist in self._history.items()
            if tid not in seen_ids and hist and (now - hist[-1].timestamp) > 15.0
        ]
        for tid in stale:
            self._history.pop(tid, None)
            self._lying_since.pop(tid, None)
            self._lying_frames.pop(tid, None)
            self._last_lying_at.pop(tid, None)
            self._last_posture.pop(tid, None)
            self._alerted_ids.discard(tid)

        return alerts

    def _has_temporal_evidence(self, hist: deque[_PostureSample]) -> bool:
        """Verify temporal multi-frame evidence rather than a single isolated frame."""
        if len(hist) < self.min_consecutive_frames:
            return False

        recent = list(hist)[-self.min_consecutive_frames :]
        lying_recent = sum(1 for s in recent if s.posture == "lying")
        if lying_recent < self.min_consecutive_frames:
            return False

        # Either observed a downward drop / posture change OR sustained multi-frame lying
        early = hist[0]
        latest = hist[-1]
        dropped_vertically = (latest.center_y_norm - early.center_y_norm) > 0.08 or (
            early.height_norm - latest.height_norm
        ) > 0.10
        transitioned = any(s.posture in ("standing", "bending", "sitting") for s in hist)
        sustained_horizontal = all(s.torso_angle >= self.torso_angle_threshold for s in recent)
        return dropped_vertically or transitioned or sustained_horizontal

    @staticmethod
    def _midpoint(pt_a: np.ndarray, pt_b: np.ndarray, min_conf: float = 0.25) -> tuple[float, float] | None:
        ca, cb = float(pt_a[2]), float(pt_b[2])
        if ca >= min_conf and cb >= min_conf:
            return ((float(pt_a[0]) + float(pt_b[0])) * 0.5, (float(pt_a[1]) + float(pt_b[1])) * 0.5)
        if ca >= min_conf:
            return (float(pt_a[0]), float(pt_a[1]))
        if cb >= min_conf:
            return (float(pt_b[0]), float(pt_b[1]))
        return None
