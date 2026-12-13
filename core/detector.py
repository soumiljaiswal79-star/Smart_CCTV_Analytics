"""YOLOv8 object detection, ByteTrack tracking, and YOLOv8-Pose keypoint extraction."""

from __future__ import annotations

import os
import threading
import time
from pathlib import Path
from typing import Any, Sequence

import numpy as np

from config import MODELS_DIR, select_compute_device
from core.tracker import write_bytetrack_yaml
from utils.logger import get_logger

logger = get_logger("detector")


class YOLODetector:
    """Wraps Ultralytics YOLOv8 and YOLOv8-Pose models with runtime CPU/CUDA selection."""

    def __init__(
        self,
        model_name: str = "yolov8n.pt",
        pose_model_name: str = "yolov8n-pose.pt",
        device: str = "auto",
        models_dir: Path | str = MODELS_DIR,
    ) -> None:
        self.models_dir = Path(models_dir)
        self.models_dir.mkdir(parents=True, exist_ok=True)
        self.model_name = model_name
        self.pose_model_name = pose_model_name
        self.device = select_compute_device(device)

        self._lock = threading.RLock()
        self._det_model = None
        self._pose_model = None
        self._class_name_to_id: dict[str, int] = {}
        self._tracker_yaml_path = write_bytetrack_yaml()

    def load_detection_model(self, model_name: str | None = None) -> None:
        from ultralytics import YOLO

        with self._lock:
            target = model_name or self.model_name
            if self._det_model is not None and target == self.model_name:
                return
            model_path = self._resolve_model_path(target)
            logger.info("Loading detection model %s on device=%s", model_path, self.device)
            model = YOLO(str(model_path))
            # Force fuse/warm names lookup
            names = model.names or {}
            self._class_name_to_id = {str(v).lower(): int(k) for k, v in names.items()}
            self._det_model = model
            self.model_name = target

    def load_pose_model(self, pose_model_name: str | None = None) -> None:
        from ultralytics import YOLO

        with self._lock:
            target = pose_model_name or self.pose_model_name
            if self._pose_model is not None and target == self.pose_model_name:
                return
            model_path = self._resolve_model_path(target)
            logger.info("Loading pose model %s on device=%s", model_path, self.device)
            self._pose_model = YOLO(str(model_path))
            self.pose_model_name = target

    def _resolve_model_path(self, filename: str) -> Path:
        local_candidate = self.models_dir / filename
        if local_candidate.exists():
            return local_candidate
        # Ultralytics downloads into CWD by default; point YOLO directly to models/<name>
        # or move after download by passing str(local_candidate)
        return local_candidate

    def update_tracker_params(
        self,
        *,
        track_high_thresh: float,
        track_low_thresh: float,
        new_track_thresh: float,
        track_buffer: int,
        match_thresh: float,
    ) -> None:
        with self._lock:
            self._tracker_yaml_path = write_bytetrack_yaml(
                track_high_thresh=track_high_thresh,
                track_low_thresh=track_low_thresh,
                new_track_thresh=new_track_thresh,
                track_buffer=track_buffer,
                match_thresh=match_thresh,
            )

    def reset_tracker(self) -> None:
        """Reset internal ByteTrack state (e.g. when camera restarts)."""
        with self._lock:
            if self._det_model is not None and hasattr(self._det_model, "predictor"):
                self._det_model.predictor = None

    def set_device(self, preferred_device: str) -> str:
        with self._lock:
            self.device = select_compute_device(preferred_device)
            return self.device

    def detect(
        self,
        frame: np.ndarray,
        *,
        confidence: float = 0.45,
        iou: float = 0.45,
        imgsz: int = 480,
        enabled_classes: Sequence[str] | None = None,
        use_tracking: bool = True,
    ) -> tuple[list[dict[str, Any]], float]:
        """Run YOLOv8 detection (and optional ByteTrack tracking) on a BGR frame.

        Returns (detections_list, inference_time_ms).
        """
        with self._lock:
            self.load_detection_model()
            assert self._det_model is not None

            class_ids = self._resolve_class_ids(enabled_classes)
            t0 = time.perf_counter()

            kwargs: dict[str, Any] = {
                "source": frame,
                "conf": float(confidence),
                "iou": float(iou),
                "imgsz": int(imgsz),
                "device": self.device,
                "verbose": False,
            }
            if class_ids is not None:
                kwargs["classes"] = class_ids

            if use_tracking:
                results = self._det_model.track(
                    persist=True,
                    tracker=str(self._tracker_yaml_path),
                    **kwargs,
                )
            else:
                results = self._det_model.predict(**kwargs)

            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            detections = self._parse_detections(results, self._det_model.names or {})
            return detections, elapsed_ms

    def estimate_poses(
        self,
        frame: np.ndarray,
        person_detections: Sequence[dict[str, Any]],
        *,
        confidence: float = 0.40,
        imgsz: int = 480,
    ) -> tuple[dict[int, np.ndarray], float]:
        """Run YOLOv8-Pose when persons are present and match keypoints to tracked IDs by IoU."""
        if not person_detections:
            return {}, 0.0

        with self._lock:
            self.load_pose_model()
            assert self._pose_model is not None

            t0 = time.perf_counter()
            results = self._pose_model.predict(
                source=frame,
                conf=float(confidence),
                imgsz=int(imgsz),
                device=self.device,
                verbose=False,
            )
            elapsed_ms = (time.perf_counter() - t0) * 1000.0

            pose_candidates: list[tuple[tuple[float, float, float, float], np.ndarray]] = []
            if results:
                res = results[0]
                if res.boxes is not None and res.keypoints is not None:
                    boxes_xyxy = res.boxes.xyxy.cpu().numpy()
                    kps_data = res.keypoints.data.cpu().numpy()
                    for idx in range(len(boxes_xyxy)):
                        bbox = tuple(float(v) for v in boxes_xyxy[idx])
                        pose_candidates.append((bbox, kps_data[idx]))

            matched: dict[int, np.ndarray] = {}
            used_pose_indices: set[int] = set()
            for det in person_detections:
                tid = det.get("track_id")
                if tid is None:
                    continue
                det_box = tuple(float(v) for v in det["bbox"])
                best_iou = 0.25
                best_idx = -1
                for idx, (pose_box, _) in enumerate(pose_candidates):
                    if idx in used_pose_indices:
                        continue
                    score = _bbox_iou(det_box, pose_box)
                    if score > best_iou:
                        best_iou = score
                        best_idx = idx
                if best_idx >= 0:
                    used_pose_indices.add(best_idx)
                    matched[int(tid)] = pose_candidates[best_idx][1]

            return matched, elapsed_ms

    def _resolve_class_ids(self, enabled_classes: Sequence[str] | None) -> list[int] | None:
        if not enabled_classes:
            return None
        ids = [
            self._class_name_to_id[c.strip().lower()]
            for c in enabled_classes
            if c.strip().lower() in self._class_name_to_id
        ]
        # Always keep person class (0) prioritized if requested list yields nothing valid
        return sorted(set(ids)) if ids else [0]

    @staticmethod
    def _parse_detections(results: Any, names_map: dict[int, str]) -> list[dict[str, Any]]:
        if not results:
            return []
        res = results[0]
        if res.boxes is None or len(res.boxes) == 0:
            return []

        xyxy = res.boxes.xyxy.cpu().numpy()
        confs = res.boxes.conf.cpu().numpy()
        clss = res.boxes.cls.cpu().numpy().astype(int)
        ids = res.boxes.id.cpu().numpy().astype(int) if res.boxes.id is not None else None

        parsed: list[dict[str, Any]] = []
        for i in range(len(xyxy)):
            cls_id = int(clss[i])
            cls_name = str(names_map.get(cls_id, f"class_{cls_id}"))
            parsed.append(
                {
                    "bbox": [float(xyxy[i][0]), float(xyxy[i][1]), float(xyxy[i][2]), float(xyxy[i][3])],
                    "confidence": float(confs[i]),
                    "class_id": cls_id,
                    "class_name": cls_name,
                    "track_id": int(ids[i]) if ids is not None else None,
                }
            )
        # Prioritize person detections first
        parsed.sort(key=lambda d: (0 if d["class_name"] == "person" else 1, -d["confidence"]))
        return parsed


def _bbox_iou(box_a: tuple[float, float, float, float], box_b: tuple[float, float, float, float]) -> float:
    ax1, ay1, ax2, ay2 = box_a
    bx1, by1, bx2, by2 = box_b
    ix1 = max(ax1, bx1)
    iy1 = max(ay1, by1)
    ix2 = min(ax2, bx2)
    iy2 = min(ay2, by2)
    iw = max(0.0, ix2 - ix1)
    ih = max(0.0, iy2 - iy1)
    inter = iw * ih
    if inter <= 0.0:
        return 0.0
    area_a = max(1.0, (ax2 - ax1) * (ay2 - ay1))
    area_b = max(1.0, (bx2 - bx1) * (by2 - by1))
    return inter / (area_a + area_b - inter)
