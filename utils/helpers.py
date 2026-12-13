"""Geometry helpers and bounded thread-safe buffers for SENTINEL AI."""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import Iterable, Sequence

Point2D = tuple[float, float]
BBox = tuple[float, float, float, float]


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def bbox_center(bbox: BBox) -> Point2D:
    x1, y1, x2, y2 = bbox
    return ((x1 + x2) * 0.5, (y1 + y2) * 0.5)


def bbox_foot_point(bbox: BBox) -> Point2D:
    """Bottom-center point of a bounding box, representing the person's foot contact."""
    x1, _, x2, y2 = bbox
    return ((x1 + x2) * 0.5, float(y2))


def denormalize_point(point: Sequence[float], width: int, height: int) -> tuple[int, int]:
    """Convert a normalized [0.0..1.0] (x, y) point into pixel coordinates."""
    px = int(round(clamp(float(point[0]), 0.0, 1.0) * width))
    py = int(round(clamp(float(point[1]), 0.0, 1.0) * height))
    return (px, py)


def denormalize_line(
    line: Sequence[Sequence[float]], width: int, height: int
) -> tuple[tuple[int, int], tuple[int, int]]:
    return (
        denormalize_point(line[0], width, height),
        denormalize_point(line[1], width, height),
    )


def denormalize_polygon(
    polygon: Sequence[Sequence[float]], width: int, height: int
) -> list[tuple[int, int]]:
    return [denormalize_point(pt, width, height) for pt in polygon]


def point_in_polygon(point: Point2D, polygon: Sequence[Point2D]) -> bool:
    """Return True if point (x, y) lies inside or on the boundary of polygon."""
    if len(polygon) < 3:
        return False

    px, py = float(point[0]), float(point[1])
    inside = False
    n = len(polygon)
    for i in range(n):
        x1, y1 = float(polygon[i][0]), float(polygon[i][1])
        x2, y2 = float(polygon[(i + 1) % n][0]), float(polygon[(i + 1) % n][1])

        # Check boundary segment proximity
        if _point_on_segment((px, py), (x1, y1), (x2, y2)):
            return True

        intersects = ((y1 > py) != (y2 > py)) and (
            px < (x2 - x1) * (py - y1) / ((y2 - y1) + 1e-12) + x1
        )
        if intersects:
            inside = not inside
    return inside


def _point_on_segment(p: Point2D, a: Point2D, b: Point2D, eps: float = 1e-6) -> bool:
    px, py = p
    ax, ay = a
    bx, by = b
    cross = (px - ax) * (by - ay) - (py - ay) * (bx - ax)
    if abs(cross) > eps:
        return False
    dot = (px - ax) * (bx - ax) + (py - ay) * (by - ay)
    if dot < -eps:
        return False
    sq_len = (bx - ax) ** 2 + (by - ay) ** 2
    return dot <= sq_len + eps


def signed_line_side(point: Point2D, line_start: Point2D, line_end: Point2D) -> float:
    """Compute signed 2D cross product indicating which side of directed line the point is on."""
    px, py = point
    x1, y1 = line_start
    x2, y2 = line_end
    return (x2 - x1) * (py - y1) - (y2 - y1) * (px - x1)


def segments_intersect(a1: Point2D, a2: Point2D, b1: Point2D, b2: Point2D) -> bool:
    """Return True if line segment a1->a2 intersects line segment b1->b2."""

    def orient(p: Point2D, q: Point2D, r: Point2D) -> float:
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])

    def on_box(p: Point2D, q: Point2D, r: Point2D) -> bool:
        return (
            min(p[0], r[0]) - 1e-6 <= q[0] <= max(p[0], r[0]) + 1e-6
            and min(p[1], r[1]) - 1e-6 <= q[1] <= max(p[1], r[1]) + 1e-6
        )

    o1 = orient(a1, a2, b1)
    o2 = orient(a1, a2, b2)
    o3 = orient(b1, b2, a1)
    o4 = orient(b1, b2, a2)

    if ((o1 > 0 and o2 < 0) or (o1 < 0 and o2 > 0)) and (
        (o3 > 0 and o4 < 0) or (o3 < 0 and o4 > 0)
    ):
        return True

    if abs(o1) <= 1e-6 and on_box(a1, b1, a2):
        return True
    if abs(o2) <= 1e-6 and on_box(a1, b2, a2):
        return True
    if abs(o3) <= 1e-6 and on_box(b1, a1, b2):
        return True
    if abs(o4) <= 1e-6 and on_box(b1, a2, b2):
        return True
    return False


@dataclass
class FramePacket:
    """Container for the latest processed JPEG frame and metadata."""

    jpeg_bytes: bytes
    sequence_id: int
    timestamp: float
    width: int
    height: int


class LatestFrameBuffer:
    """Thread-safe bounded buffer of size 1 retaining only the newest frame."""

    def __init__(self) -> None:
        self._lock = threading.Condition()
        self._packet: FramePacket | None = None
        self._seq = 0

    def put(self, jpeg_bytes: bytes, width: int, height: int) -> int:
        with self._lock:
            self._seq += 1
            self._packet = FramePacket(
                jpeg_bytes=jpeg_bytes,
                sequence_id=self._seq,
                timestamp=time.time(),
                width=width,
                height=height,
            )
            self._lock.notify_all()
            return self._seq

    def get(self, last_seq: int = 0, timeout: float = 0.5) -> FramePacket | None:
        with self._lock:
            if self._packet is None or self._packet.sequence_id <= last_seq:
                self._lock.wait(timeout=timeout)
            if self._packet is None or self._packet.sequence_id <= last_seq:
                return None
            return self._packet

    def get_latest(self) -> FramePacket | None:
        with self._lock:
            return self._packet

    def clear(self) -> None:
        with self._lock:
            self._packet = None
