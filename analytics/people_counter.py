"""Virtual-line people counting with directional tracking and duplicate prevention."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any, Sequence

from utils.helpers import Point2D, bbox_center, segments_intersect, signed_line_side


@dataclass
class CrossingEvent:
    track_id: int
    direction: str  # "ENTRY" or "EXIT"
    timestamp: float
    point: Point2D


class PeopleCounter:
    """Counts entries and exits across a configurable virtual line using persistent track IDs."""

    def __init__(
        self,
        line: tuple[Point2D, Point2D] = ((320.0, 48.0), (320.0, 432.0)),
        *,
        enabled: bool = True,
        invert_direction: bool = False,
        cooldown_sec: float = 1.5,
        min_side_margin: float = 150.0,
    ) -> None:
        self.line = (tuple(line[0]), tuple(line[1]))
        self.enabled = enabled
        self.invert_direction = invert_direction
        self.cooldown_sec = cooldown_sec
        self.min_side_margin = min_side_margin

        self.entries = 0
        self.exits = 0
        self._prev_points: dict[int, Point2D] = {}
        self._prev_sides: dict[int, int] = {}
        self._last_seen: dict[int, float] = {}
        self._last_cross_time: dict[int, float] = {}
        self._last_cross_direction: dict[int, str] = {}
        self._crossed_episodes: set[tuple[int, int]] = set()

    @property
    def occupancy(self) -> int:
        return max(0, self.entries - self.exits)

    def configure(
        self,
        *,
        line: tuple[Point2D, Point2D] | None = None,
        enabled: bool | None = None,
        invert_direction: bool | None = None,
    ) -> None:
        if line is not None:
            new_line = (
                (float(line[0][0]), float(line[0][1])),
                (float(line[1][0]), float(line[1][1])),
            )
            if new_line != self.line:
                self.line = new_line
                self._prev_points.clear()
                self._prev_sides.clear()
        if enabled is not None:
            self.enabled = bool(enabled)
        if invert_direction is not None:
            self.invert_direction = bool(invert_direction)

    def reset(self) -> None:
        self.entries = 0
        self.exits = 0
        self._prev_points.clear()
        self._prev_sides.clear()
        self._last_cross_time.clear()
        self._last_cross_direction.clear()
        self._crossed_episodes.clear()

    def update(
        self,
        tracked_persons: Sequence[dict[str, Any]],
        now: float | None = None,
    ) -> list[CrossingEvent]:
        """Update line-crossing state for tracked persons and return new CrossingEvents."""
        if now is None:
            now = time.monotonic()

        events: list[CrossingEvent] = []
        active_ids: set[int] = set()
        line_start, line_end = self.line

        for person in tracked_persons:
            track_id = person.get("track_id")
            if track_id is None:
                continue
            tid = int(track_id)
            active_ids.add(tid)
            curr_pt = bbox_center(tuple(person["bbox"]))
            curr_val = signed_line_side(curr_pt, line_start, line_end)
            curr_side = self._classify_side(curr_val)

            if self.enabled and tid in self._prev_points and curr_side != 0:
                prev_pt = self._prev_points[tid]
                prev_side = self._prev_sides.get(tid, 0)

                if prev_side != 0 and curr_side != prev_side:
                    # Ensure trajectory actually crosses near/through the configured line segment
                    if segments_intersect(prev_pt, curr_pt, line_start, line_end) or self._near_segment(
                        curr_pt, line_start, line_end
                    ):
                        direction = self._direction_from_sides(prev_side, curr_side)
                        last_t = self._last_cross_time.get(tid, -1e9)
                        last_dir = self._last_cross_direction.get(tid)

                        # Prevent duplicate counting of the same ID on boundary jitter
                        if (now - last_t) >= self.cooldown_sec or last_dir != direction:
                            if (now - last_t) >= self.cooldown_sec:
                                if direction == "ENTRY":
                                    self.entries += 1
                                else:
                                    self.exits += 1
                                self._last_cross_time[tid] = now
                                self._last_cross_direction[tid] = direction
                                events.append(
                                    CrossingEvent(
                                        track_id=tid,
                                        direction=direction,
                                        timestamp=now,
                                        point=curr_pt,
                                    )
                                )
                                self._prev_sides[tid] = curr_side
                elif prev_side == 0:
                    self._prev_sides[tid] = curr_side
            elif curr_side != 0:
                self._prev_sides[tid] = curr_side

            self._prev_points[tid] = curr_pt
            self._last_seen[tid] = now

        # Clean up stale tracks after 30 seconds of absence
        stale_ids = [tid for tid, ts in self._last_seen.items() if tid not in active_ids and (now - ts) > 30.0]
        for tid in stale_ids:
            self._prev_points.pop(tid, None)
            self._prev_sides.pop(tid, None)
            self._last_seen.pop(tid, None)
            self._last_cross_time.pop(tid, None)
            self._last_cross_direction.pop(tid, None)

        return events

    def _classify_side(self, signed_val: float) -> int:
        if abs(signed_val) < self.min_side_margin:
            return 0
        return 1 if signed_val > 0 else -1

    def _direction_from_sides(self, prev_side: int, curr_side: int) -> str:
        is_entry = prev_side < 0 and curr_side > 0
        if self.invert_direction:
            is_entry = not is_entry
        return "ENTRY" if is_entry else "EXIT"

    @staticmethod
    def _near_segment(pt: Point2D, a: Point2D, b: Point2D, margin: float = 40.0) -> bool:
        min_x = min(a[0], b[0]) - margin
        max_x = max(a[0], b[0]) + margin
        min_y = min(a[1], b[1]) - margin
        max_y = max(a[1], b[1]) + margin
        return min_x <= pt[0] <= max_x and min_y <= pt[1] <= max_y
