"""Loitering detection based on per-ID dwell time inside a configurable region."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any, Sequence

from utils.helpers import Point2D, bbox_foot_point, point_in_polygon


@dataclass
class LoiteringAlert:
    track_id: int
    episode_id: int
    dwell_seconds: float
    threshold_seconds: float
    timestamp: float
    dedupe_key: str


class LoiteringDetector:
    """Measures per-ID dwell duration in a monitored region and alerts once per episode.

    Loitering is strictly a time-and-location occupancy metric; no identity or intent
    is inferred.
    """

    def __init__(
        self,
        polygon: Sequence[Point2D] = (),
        *,
        threshold_sec: float = 30.0,
        enabled: bool = True,
        exit_grace_sec: float = 2.0,
    ) -> None:
        self.polygon: list[Point2D] = [(float(p[0]), float(p[1])) for p in polygon]
        self.threshold_sec = float(threshold_sec)
        self.enabled = enabled
        self.exit_grace_sec = exit_grace_sec

        self._enter_time: dict[int, float] = {}
        self._last_inside_time: dict[int, float] = {}
        self._episode_num: dict[int, int] = {}
        self._alerted_ids: set[int] = set()
        self.total_loitering_alerts = 0

    @property
    def active_alerted_ids(self) -> set[int]:
        return set(self._alerted_ids)

    def get_dwell_times(self, now: float | None = None) -> dict[int, float]:
        if now is None:
            now = time.monotonic()
        return {
            tid: max(0.0, now - enter_t)
            for tid, enter_t in self._enter_time.items()
        }

    def configure(
        self,
        *,
        polygon: Sequence[Point2D] | None = None,
        threshold_sec: float | None = None,
        enabled: bool | None = None,
    ) -> None:
        if polygon is not None:
            self.polygon = [(float(p[0]), float(p[1])) for p in polygon]
        if threshold_sec is not None:
            self.threshold_sec = max(3.0, float(threshold_sec))
        if enabled is not None:
            self.enabled = bool(enabled)
            if not self.enabled:
                self._enter_time.clear()
                self._last_inside_time.clear()
                self._alerted_ids.clear()

    def reset(self) -> None:
        self._enter_time.clear()
        self._last_inside_time.clear()
        self._episode_num.clear()
        self._alerted_ids.clear()
        self.total_loitering_alerts = 0

    def update(
        self,
        tracked_persons: Sequence[dict[str, Any]],
        now: float | None = None,
    ) -> list[LoiteringAlert]:
        """Update per-ID dwell times and emit at most one alert per continuous dwell episode."""
        if now is None:
            now = time.monotonic()

        if not self.enabled or len(self.polygon) < 3:
            return []

        alerts: list[LoiteringAlert] = []
        currently_inside: set[int] = set()

        for person in tracked_persons:
            track_id = person.get("track_id")
            if track_id is None:
                continue
            tid = int(track_id)
            foot_pt = bbox_foot_point(tuple(person["bbox"]))
            if point_in_polygon(foot_pt, self.polygon):
                currently_inside.add(tid)
                self._last_inside_time[tid] = now
                if tid not in self._enter_time:
                    self._enter_time[tid] = now
                    ep = self._episode_num.get(tid, 0) + 1
                    self._episode_num[tid] = ep

                dwell = now - self._enter_time[tid]
                if dwell >= self.threshold_sec and tid not in self._alerted_ids:
                    self._alerted_ids.add(tid)
                    self.total_loitering_alerts += 1
                    ep = self._episode_num[tid]
                    alerts.append(
                        LoiteringAlert(
                            track_id=tid,
                            episode_id=ep,
                            dwell_seconds=dwell,
                            threshold_seconds=self.threshold_sec,
                            timestamp=now,
                            dedupe_key=f"LOITERING:{tid}:ep{ep}:{int(now)}",
                        )
                    )

        # Expire dwell episode once person leaves region past grace period
        expired = [
            tid
            for tid in list(self._enter_time.keys())
            if tid not in currently_inside and (now - self._last_inside_time.get(tid, 0.0)) >= self.exit_grace_sec
        ]
        for tid in expired:
            self._enter_time.pop(tid, None)
            self._last_inside_time.pop(tid, None)
            self._alerted_ids.discard(tid)

        return alerts
