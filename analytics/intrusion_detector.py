"""Restricted-zone intrusion detection using bottom-center foot points."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any, Sequence

from utils.helpers import Point2D, bbox_foot_point, point_in_polygon


@dataclass
class IntrusionAlert:
    track_id: int
    episode_id: int
    foot_point: Point2D
    timestamp: float
    dedupe_key: str


class IntrusionDetector:
    """Detects persons whose foot point enters a configurable polygon zone."""

    def __init__(
        self,
        polygon: Sequence[Point2D] = (),
        *,
        enabled: bool = True,
        exit_grace_sec: float = 1.5,
    ) -> None:
        self.polygon: list[Point2D] = [(float(p[0]), float(p[1])) for p in polygon]
        self.enabled = enabled
        self.exit_grace_sec = exit_grace_sec

        self._inside_since: dict[int, float] = {}
        self._last_inside_at: dict[int, float] = {}
        self._episode_num: dict[int, int] = {}
        self._active_alerted: set[int] = set()
        self.total_intrusions = 0

    @property
    def active_ids(self) -> set[int]:
        return set(self._active_alerted)

    def configure(
        self,
        *,
        polygon: Sequence[Point2D] | None = None,
        enabled: bool | None = None,
    ) -> None:
        if polygon is not None:
            self.polygon = [(float(p[0]), float(p[1])) for p in polygon]
        if enabled is not None:
            self.enabled = bool(enabled)
            if not self.enabled:
                self._inside_since.clear()
                self._last_inside_at.clear()
                self._active_alerted.clear()

    def reset(self) -> None:
        self._inside_since.clear()
        self._last_inside_at.clear()
        self._episode_num.clear()
        self._active_alerted.clear()
        self.total_intrusions = 0

    def update(
        self,
        tracked_persons: Sequence[dict[str, Any]],
        now: float | None = None,
    ) -> list[IntrusionAlert]:
        """Check all tracked persons' foot points against the restricted polygon."""
        if now is None:
            now = time.monotonic()

        if not self.enabled or len(self.polygon) < 3:
            self._active_alerted.clear()
            return []

        alerts: list[IntrusionAlert] = []
        currently_inside: set[int] = set()

        for person in tracked_persons:
            track_id = person.get("track_id")
            if track_id is None:
                continue
            tid = int(track_id)
            foot_pt = bbox_foot_point(tuple(person["bbox"]))
            if point_in_polygon(foot_pt, self.polygon):
                currently_inside.add(tid)
                self._last_inside_at[tid] = now
                if tid not in self._inside_since:
                    self._inside_since[tid] = now

                if tid not in self._active_alerted:
                    ep = self._episode_num.get(tid, 0) + 1
                    self._episode_num[tid] = ep
                    self._active_alerted.add(tid)
                    self.total_intrusions += 1
                    alerts.append(
                        IntrusionAlert(
                            track_id=tid,
                            episode_id=ep,
                            foot_point=foot_pt,
                            timestamp=now,
                            dedupe_key=f"INTRUSION:{tid}:ep{ep}:{int(now)}",
                        )
                    )

        # End episodes only after person has been outside for exit_grace_sec
        ended_ids = [
            tid
            for tid in list(self._active_alerted)
            if tid not in currently_inside and (now - self._last_inside_at.get(tid, 0.0)) >= self.exit_grace_sec
        ]
        for tid in ended_ids:
            self._active_alerted.discard(tid)
            self._inside_since.pop(tid, None)
            self._last_inside_at.pop(tid, None)

        return alerts
