"""Unit tests for restricted-zone intrusion detection using bottom-center foot points."""

from __future__ import annotations

from analytics.intrusion_detector import IntrusionDetector


def _person_with_foot(tid: int, fx: float, fy: float, w: float = 60.0, h: float = 140.0) -> dict:
    return {
        "track_id": tid,
        "class_name": "person",
        "confidence": 0.92,
        "bbox": [fx - w / 2, fy - h, fx + w / 2, fy],
    }


def test_foot_point_triggers_one_alert_per_episode():
    zone = [(400.0, 200.0), (600.0, 200.0), (600.0, 450.0), (400.0, 450.0)]
    detector = IntrusionDetector(polygon=zone, enabled=True, exit_grace_sec=1.5)

    # Outside zone (bbox overlaps slightly horizontally, but foot point at x=380 is outside)
    assert detector.update([_person_with_foot(1, 380, 300)], now=1.0) == []

    # Foot point enters zone -> 1 intrusion alert
    alerts = detector.update([_person_with_foot(1, 450, 300)], now=2.0)
    assert len(alerts) == 1
    assert alerts[0].track_id == 1

    # Staying inside on subsequent frames does NOT duplicate alert
    assert detector.update([_person_with_foot(1, 480, 320)], now=3.0) == []
    assert detector.total_intrusions == 1

    # Brief 1-frame flicker outside within grace period does not start a new episode
    assert detector.update([_person_with_foot(1, 390, 320)], now=3.5) == []
    assert detector.update([_person_with_foot(1, 460, 320)], now=4.0) == []
    assert detector.total_intrusions == 1

    # Full exit beyond grace period ends episode; re-entry raises episode 2
    assert detector.update([_person_with_foot(1, 200, 320)], now=6.0) == []
    alerts2 = detector.update([_person_with_foot(1, 470, 320)], now=7.0)
    assert len(alerts2) == 1
    assert alerts2[0].episode_id == 2
    assert detector.total_intrusions == 2


def test_disabled_zone_never_alerts():
    zone = [(400.0, 200.0), (600.0, 200.0), (600.0, 450.0), (400.0, 450.0)]
    detector = IntrusionDetector(polygon=zone, enabled=False)
    assert detector.update([_person_with_foot(5, 500, 300)], now=1.0) == []
