"""Unit tests for YOLOv8-Pose temporal fall detection and posture discrimination."""

from __future__ import annotations

import numpy as np

from analytics.fall_detector import (
    LEFT_ANKLE,
    LEFT_HIP,
    LEFT_KNEE,
    LEFT_SHOULDER,
    NOSE,
    RIGHT_ANKLE,
    RIGHT_HIP,
    RIGHT_KNEE,
    RIGHT_SHOULDER,
    FallDetector,
)


def _make_keypoints(
    *,
    nose: tuple[float, float],
    shoulders: tuple[float, float],
    hips: tuple[float, float],
    knees: tuple[float, float],
    ankles: tuple[float, float],
) -> np.ndarray:
    kp = np.zeros((17, 3), dtype=float)
    kp[NOSE] = [nose[0], nose[1], 0.95]
    kp[LEFT_SHOULDER] = [shoulders[0] - 12, shoulders[1], 0.95]
    kp[RIGHT_SHOULDER] = [shoulders[0] + 12, shoulders[1], 0.95]
    kp[LEFT_HIP] = [hips[0] - 10, hips[1], 0.95]
    kp[RIGHT_HIP] = [hips[0] + 10, hips[1], 0.95]
    kp[LEFT_KNEE] = [knees[0] - 10, knees[1], 0.95]
    kp[RIGHT_KNEE] = [knees[0] + 10, knees[1], 0.95]
    kp[LEFT_ANKLE] = [ankles[0] - 10, ankles[1], 0.95]
    kp[RIGHT_ANKLE] = [ankles[0] + 10, ankles[1], 0.95]
    return kp


def test_distinguishes_sitting_and_bending_from_fall():
    detector = FallDetector(confirmation_sec=1.0, min_consecutive_frames=3)

    # Sitting posture: upright torso, knees near hip height
    sit_kp = _make_keypoints(
        nose=(300, 180),
        shoulders=(300, 210),
        hips=(300, 300),
        knees=(330, 315),
        ankles=(330, 410),
    )
    sit_box = [260, 170, 360, 420]
    for i in range(6):
        alerts = detector.update(
            [{"track_id": 1, "bbox": sit_box, "keypoints": sit_kp}],
            frame_height=480,
            now=float(i) * 0.5,
        )
        assert alerts == []
    assert detector.current_postures[1] == "sitting"

    # Bending posture: torso leans ~42 deg forward, lower body remains upright
    bend_kp = _make_keypoints(
        nose=(365, 220),
        shoulders=(355, 235),
        hips=(300, 295),
        knees=(300, 365),
        ankles=(300, 440),
    )
    bend_box = [265, 210, 385, 450]
    for i in range(6):
        alerts = detector.update(
            [{"track_id": 2, "bbox": bend_box, "keypoints": bend_kp}],
            frame_height=480,
            now=float(i) * 0.5,
        )
        assert alerts == []
    assert detector.current_postures[2] == "bending"


def test_single_frame_wide_bbox_without_temporal_confirmation_never_alerts():
    detector = FallDetector(confirmation_sec=1.5, min_consecutive_frames=3)
    lying_kp = _make_keypoints(
        nose=(180, 385),
        shoulders=(210, 390),
        hips=(320, 405),
        knees=(390, 410),
        ankles=(450, 415),
    )
    wide_box = [170, 365, 460, 435]
    alerts = detector.update(
        [{"track_id": 9, "bbox": wide_box, "keypoints": lying_kp}],
        frame_height=480,
        now=1.0,
    )
    assert alerts == []


def test_temporal_fall_triggers_possible_fall_detected_once_per_episode():
    detector = FallDetector(confirmation_sec=1.2, min_consecutive_frames=3)

    stand_kp = _make_keypoints(
        nose=(300, 90),
        shoulders=(300, 125),
        hips=(300, 235),
        knees=(300, 325),
        ankles=(300, 420),
    )
    stand_box = [270, 80, 330, 430]

    lying_kp = _make_keypoints(
        nose=(180, 385),
        shoulders=(210, 390),
        hips=(320, 402),
        knees=(395, 408),
        ankles=(455, 412),
    )
    lying_box = [170, 365, 465, 430]

    # Standing initially
    assert detector.update([{"track_id": 3, "bbox": stand_box, "keypoints": stand_kp}], 480, now=0.0) == []
    assert detector.update([{"track_id": 3, "bbox": stand_box, "keypoints": stand_kp}], 480, now=0.4) == []

    # Sudden fall posture across consecutive frames over >1.2s confirmation period
    assert detector.update([{"track_id": 3, "bbox": lying_box, "keypoints": lying_kp}], 480, now=1.0) == []
    assert detector.update([{"track_id": 3, "bbox": lying_box, "keypoints": lying_kp}], 480, now=1.6) == []
    alerts = detector.update([{"track_id": 3, "bbox": lying_box, "keypoints": lying_kp}], 480, now=2.3)

    assert len(alerts) == 1
    assert alerts[0].label == "POSSIBLE FALL DETECTED"
    assert alerts[0].track_id == 3

    # Continued lying does not duplicate alert
    assert detector.update([{"track_id": 3, "bbox": lying_box, "keypoints": lying_kp}], 480, now=3.5) == []
    assert detector.total_fall_alerts == 1
