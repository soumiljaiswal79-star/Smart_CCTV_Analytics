"""ByteTrack configuration management and per-ID trajectory history."""

from __future__ import annotations

from collections import deque
from pathlib import Path
from typing import Any

import yaml

from config import DATA_DIR
from utils.helpers import Point2D, bbox_center


class TrackHistoryManager:
    """Maintains bounded trajectory history and metadata for active ByteTrack IDs."""

    def __init__(self, max_points_per_track: int = 64) -> None:
        self.max_points_per_track = max_points_per_track
        self._trajectories: dict[int, deque[Point2D]] = {}
        self._first_seen: dict[int, float] = {}
        self._last_seen: dict[int, float] = {}
        self._class_names: dict[int, str] = {}

    def update(self, detections: list[dict[str, Any]], timestamp: float) -> None:
        active_ids: set[int] = set()
        for det in detections:
            tid = det.get("track_id")
            if tid is None:
                continue
            tid = int(tid)
            active_ids.add(tid)
            center = bbox_center(tuple(det["bbox"]))
            traj = self._trajectories.setdefault(tid, deque(maxlen=self.max_points_per_track))
            traj.append(center)
            self._first_seen.setdefault(tid, timestamp)
            self._last_seen[tid] = timestamp
            self._class_names[tid] = str(det["class_name"])

        # Prune stale history older than 60s
        stale = [tid for tid, ts in self._last_seen.items() if tid not in active_ids and (timestamp - ts) > 60.0]
        for tid in stale:
            self._trajectories.pop(tid, None)
            self._first_seen.pop(tid, None)
            self._last_seen.pop(tid, None)
            self._class_names.pop(tid, None)

    def get_trajectory(self, track_id: int) -> list[Point2D]:
        return list(self._trajectories.get(int(track_id), ()))

    def get_active_summary(self, now: float) -> list[dict[str, Any]]:
        return [
            {
                "track_id": tid,
                "class_name": self._class_names.get(tid, "person"),
                "points": len(pts),
                "age_sec": round(max(0.0, now - self._first_seen.get(tid, now)), 1),
            }
            for tid, pts in self._trajectories.items()
            if (now - self._last_seen.get(tid, 0.0)) <= 2.0
        ]

    def clear(self) -> None:
        self._trajectories.clear()
        self._first_seen.clear()
        self._last_seen.clear()
        self._class_names.clear()


def write_bytetrack_yaml(
    *,
    track_high_thresh: float = 0.45,
    track_low_thresh: float = 0.10,
    new_track_thresh: float = 0.55,
    track_buffer: int = 30,
    match_thresh: float = 0.80,
    output_path: Path | str = DATA_DIR / "bytetrack_sentinel.yaml",
) -> Path:
    """Write a ByteTrack YAML configuration consumed by Ultralytics tracking."""
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "tracker_type": "bytetrack",
        "track_high_thresh": float(track_high_thresh),
        "track_low_thresh": float(track_low_thresh),
        "new_track_thresh": float(new_track_thresh),
        "track_buffer": int(track_buffer),
        "match_thresh": float(match_thresh),
        "fuse_score": True,
    }
    out.write_text(yaml.safe_dump(payload, sort_keys=False), encoding="utf-8")
    return out
