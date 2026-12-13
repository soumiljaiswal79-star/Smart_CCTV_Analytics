"""Unit tests for dwell-time loitering detection."""

from __future__ import annotations

from analytics.loitering_detector import LoiteringDetector


def _person_at(tid: int, fx: float, fy: float) -> dict:
    return {
        "track_id": tid,
        "class_name": "person",
        "confidence": 0.90,
        "bbox": [fx - 30.0, fy - 140.0, fx + 30.0, fy],
    }


def test_loitering_threshold_and_single_alert_per_episode():
    zone = [(50.0, 100.0), (250.0, 100.0), (250.0, 420.0), (50.0, 420.0)]
    detector = LoiteringDetector(polygon=zone, threshold_sec=30.0, enabled=True, exit_grace_sec=2.0)

    # Enters at t=0, stays until t=29 -> no alert yet
    assert detector.update([_person_at(4, 150, 300)], now=0.0) == []
    assert detector.update([_person_at(4, 155, 305)], now=29.0) == []
    assert detector.get_dwell_times(now=29.0)[4] == 29.0

    # Crosses 30s threshold at t=30.5 -> single alert
    alerts = detector.update([_person_at(4, 152, 302)], now=30.5)
    assert len(alerts) == 1
    assert alerts[0].track_id == 4
    assert alerts[0].dwell_seconds >= 30.0

    # Continuing to dwell emits no duplicate alerts
    assert detector.update([_person_at(4, 152, 302)], now=45.0) == []
    assert detector.total_loitering_alerts == 1

    # Leaves zone for > grace period -> episode ends
    assert detector.update([_person_at(4, 400, 300)], now=48.0) == []
    assert 4 not in detector.get_dwell_times(now=48.0)

    # Re-enters and dwells again -> new episode alerts after 30s
    assert detector.update([_person_at(4, 150, 300)], now=50.0) == []
    alerts2 = detector.update([_person_at(4, 150, 300)], now=81.0)
    assert len(alerts2) == 1
    assert alerts2[0].episode_id == 2
