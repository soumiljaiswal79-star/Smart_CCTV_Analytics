"""OpenCV drawing, JPEG encoding, and snapshot helpers for SENTINEL AI."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any, Iterable, Sequence

import cv2
import numpy as np

from utils.helpers import bbox_foot_point

# BGR palette
COLOR_PERSON = (130, 220, 80)
COLOR_OBJECT = (210, 165, 90)
COLOR_INTRUSION = (60, 60, 245)
COLOR_LOITERING = (40, 180, 250)
COLOR_FALL = (40, 40, 255)
COLOR_LINE = (240, 210, 50)
COLOR_TEXT_DARK = (18, 20, 24)
COLOR_TEXT_LIGHT = (242, 245, 248)

SKELETON_EDGES = (
    (5, 6),
    (5, 7),
    (7, 9),
    (6, 8),
    (8, 10),
    (5, 11),
    (6, 12),
    (11, 12),
    (11, 13),
    (13, 15),
    (12, 14),
    (14, 16),
)


def encode_jpeg(frame: np.ndarray, quality: int = 80) -> bytes:
    """Encode a BGR OpenCV frame into JPEG bytes."""
    ok, buf = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), int(quality)])
    if not ok:
        raise RuntimeError("Failed to encode frame as JPEG")
    return buf.tobytes()


def save_snapshot(frame: np.ndarray, snapshots_dir: Path | str, prefix: str = "event") -> str:
    """Persist an evidence JPEG snapshot and return its filename."""
    out_dir = Path(snapshots_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:-3]
    safe_prefix = "".join(c if c.isalnum() or c in ("_", "-") else "_" for c in prefix)
    filename = f"{safe_prefix}_{ts}.jpg"
    full_path = out_dir / filename
    cv2.imwrite(str(full_path), frame, [int(cv2.IMWRITE_JPEG_QUALITY), 88])
    return filename


def create_status_frame(
    title: str,
    subtitle: str,
    width: int = 640,
    height: int = 480,
    is_error: bool = False,
) -> np.ndarray:
    """Generate a clean diagnostic status frame when the camera is stopped or offline."""
    canvas = np.full((height, width, 3), (18, 20, 24), dtype=np.uint8)
    border_color = (60, 60, 220) if is_error else (70, 78, 90)
    cv2.rectangle(canvas, (12, 12), (width - 13, height - 13), border_color, 1)

    accent = (70, 70, 245) if is_error else (180, 190, 205)
    cv2.putText(
        canvas,
        title,
        (36, height // 2 - 14),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.78,
        accent,
        2,
        cv2.LINE_AA,
    )
    cv2.putText(
        canvas,
        subtitle[:72],
        (36, height // 2 + 22),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.52,
        (175, 182, 192),
        1,
        cv2.LINE_AA,
    )
    return canvas


def draw_surveillance_overlay(
    frame: np.ndarray,
    detections: Sequence[dict[str, Any]],
    *,
    counting_enabled: bool = False,
    counting_line: tuple[tuple[int, int], tuple[int, int]] | None = None,
    entries: int = 0,
    exits: int = 0,
    intrusion_enabled: bool = False,
    intrusion_polygon: Sequence[tuple[int, int]] | None = None,
    intrusion_active: bool = False,
    loitering_enabled: bool = False,
    loitering_polygon: Sequence[tuple[int, int]] | None = None,
    loitering_dwells: dict[int, float] | None = None,
    loitering_active_ids: set[int] | None = None,
    intrusion_active_ids: set[int] | None = None,
    fall_active_ids: set[int] | None = None,
    fall_postures: dict[int, str] | None = None,
    pose_keypoints: dict[int, np.ndarray] | None = None,
    fps: float = 0.0,
    inference_ms: float = 0.0,
    device: str = "cpu",
    occupancy: int = 0,
) -> np.ndarray:
    """Render analytics zones, bounding boxes, IDs, keypoints, and telemetry onto a frame copy."""
    canvas = frame.copy()
    h, w = canvas.shape[:2]
    loitering_dwells = loitering_dwells or {}
    loitering_active_ids = loitering_active_ids or set()
    intrusion_active_ids = intrusion_active_ids or set()
    fall_active_ids = fall_active_ids or set()
    fall_postures = fall_postures or {}
    pose_keypoints = pose_keypoints or {}

    # 1. Loitering zone polygon
    if loitering_enabled and loitering_polygon and len(loitering_polygon) >= 3:
        pts = np.array(loitering_polygon, dtype=np.int32)
        overlay = canvas.copy()
        cv2.fillPoly(overlay, [pts], COLOR_LOITERING)
        alpha = 0.14 if loitering_active_ids else 0.06
        cv2.addWeighted(overlay, alpha, canvas, 1.0 - alpha, 0, canvas)
        cv2.polylines(canvas, [pts], True, COLOR_LOITERING, 2, cv2.LINE_AA)
        lx, ly = int(pts[0][0]), max(22, int(pts[0][1]) - 8)
        cv2.putText(canvas, "LOITERING ZONE", (lx, ly), cv2.FONT_HERSHEY_SIMPLEX, 0.48, COLOR_LOITERING, 1, cv2.LINE_AA)

    # 2. Restricted intrusion zone polygon
    if intrusion_enabled and intrusion_polygon and len(intrusion_polygon) >= 3:
        pts = np.array(intrusion_polygon, dtype=np.int32)
        overlay = canvas.copy()
        cv2.fillPoly(overlay, [pts], COLOR_INTRUSION)
        alpha = 0.28 if intrusion_active else 0.09
        cv2.addWeighted(overlay, alpha, canvas, 1.0 - alpha, 0, canvas)
        thickness = 3 if intrusion_active else 2
        cv2.polylines(canvas, [pts], True, COLOR_INTRUSION, thickness, cv2.LINE_AA)
        rx, ry = int(pts[0][0]), max(22, int(pts[0][1]) - 8)
        label = "RESTRICTED ZONE - INTRUSION" if intrusion_active else "RESTRICTED ZONE"
        cv2.putText(canvas, label, (rx, ry), cv2.FONT_HERSHEY_SIMPLEX, 0.50, COLOR_INTRUSION, 2 if intrusion_active else 1, cv2.LINE_AA)

    # 3. Counting line
    if counting_enabled and counting_line is not None:
        p1, p2 = counting_line
        cv2.line(canvas, p1, p2, COLOR_LINE, 2, cv2.LINE_AA)
        cv2.circle(canvas, p1, 4, COLOR_LINE, -1)
        cv2.circle(canvas, p2, 4, COLOR_LINE, -1)
        mid_x = int((p1[0] + p2[0]) * 0.5)
        mid_y = max(24, int((p1[1] + p2[1]) * 0.5) - 10)
        cv2.putText(
            canvas,
            f"COUNT LINE | IN:{entries} OUT:{exits}",
            (max(8, mid_x - 95), mid_y),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.48,
            COLOR_LINE,
            1,
            cv2.LINE_AA,
        )

    # 4. Detections & tracking IDs
    for det in detections:
        x1, y1, x2, y2 = [int(round(v)) for v in det["bbox"]]
        cls_name = str(det["class_name"])
        conf = float(det["confidence"])
        track_id = det.get("track_id")

        is_person = cls_name == "person"
        color = COLOR_PERSON if is_person else COLOR_OBJECT

        if track_id is not None:
            if track_id in fall_active_ids:
                color = COLOR_FALL
            elif track_id in intrusion_active_ids:
                color = COLOR_INTRUSION
            elif track_id in loitering_active_ids:
                color = COLOR_LOITERING

        cv2.rectangle(canvas, (x1, y1), (x2, y2), color, 2)

        # Foot-point marker for persons
        if is_person:
            fx, fy = bbox_foot_point((x1, y1, x2, y2))
            cv2.circle(canvas, (int(fx), int(fy)), 4, color, -1)

        # Draw skeleton if pose keypoints exist for this track
        if track_id is not None and track_id in pose_keypoints:
            _draw_pose(canvas, pose_keypoints[track_id], color)

        # Label above box with ID first for immediate visibility
        parts = []
        if track_id is not None:
            parts.append(f"ID #{track_id}")
        parts.append(cls_name)
        parts.append(f"{conf:.2f}")
        if track_id is not None and track_id in loitering_dwells and loitering_dwells[track_id] > 0.5:
            parts.append(f"{loitering_dwells[track_id]:.0f}s")
        if track_id is not None and track_id in fall_postures and fall_postures[track_id] not in ("standing", "unknown"):
            parts.append(fall_postures[track_id].upper())

        header_text = " | ".join(parts)
        _draw_label(canvas, header_text, x1, max(20, y1 - 6), color)

        if track_id is not None and track_id in fall_active_ids:
            _draw_label(canvas, "POSSIBLE FALL DETECTED", x1, min(h - 10, y2 + 18), COLOR_FALL)

    # 5. Top telemetry HUD
    cv2.rectangle(canvas, (0, 0), (w, 28), (16, 18, 22), -1)
    hud = (
        f"SENTINEL AI  |  FPS: {fps:.1f}  |  INF: {inference_ms:.1f} ms  |  "
        f"DEV: {device.upper()}  |  OCC: {occupancy}"
    )
    cv2.putText(canvas, hud, (10, 19), cv2.FONT_HERSHEY_SIMPLEX, 0.48, COLOR_TEXT_LIGHT, 1, cv2.LINE_AA)

    if fall_active_ids:
        cv2.putText(canvas, "POSSIBLE FALL DETECTED", (w - 235, 19), cv2.FONT_HERSHEY_SIMPLEX, 0.52, COLOR_FALL, 2, cv2.LINE_AA)
    elif intrusion_active:
        cv2.putText(canvas, "INTRUSION ALERT", (w - 165, 19), cv2.FONT_HERSHEY_SIMPLEX, 0.52, COLOR_INTRUSION, 2, cv2.LINE_AA)

    return canvas


def _draw_label(canvas: np.ndarray, text: str, x: int, y: int, bg_color: tuple[int, int, int]) -> None:
    (tw, th), baseline = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 0.46, 1)
    top = max(0, y - th - 6)
    cv2.rectangle(canvas, (x, top), (x + tw + 8, top + th + baseline + 5), bg_color, -1)
    cv2.putText(canvas, text, (x + 4, top + th + 2), cv2.FONT_HERSHEY_SIMPLEX, 0.46, COLOR_TEXT_DARK, 1, cv2.LINE_AA)


def _draw_pose(canvas: np.ndarray, keypoints: np.ndarray, color: tuple[int, int, int]) -> None:
    if keypoints is None or len(keypoints) < 17:
        return
    for i, j in SKELETON_EDGES:
        x1, y1, c1 = keypoints[i]
        x2, y2, c2 = keypoints[j]
        if c1 > 0.3 and c2 > 0.3:
            cv2.line(canvas, (int(x1), int(y1)), (int(x2), int(y2)), color, 2, cv2.LINE_AA)
    for x, y, c in keypoints:
        if c > 0.3:
            cv2.circle(canvas, (int(x), int(y)), 3, (240, 240, 240), -1)
