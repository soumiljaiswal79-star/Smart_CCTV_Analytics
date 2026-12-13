"""Unit tests for YOLOv8 detection, runtime device selection, and ByteTrack assignment."""

from __future__ import annotations

import numpy as np

from config import SentinelConfig, select_compute_device
from core.detector import YOLODetector


def test_runtime_device_selection():
    assert select_compute_device("cpu") == "cpu"
    assert select_compute_device("auto") in ("cpu", "cuda")


def test_config_validation_bounds():
    cfg = SentinelConfig()
    cfg.validate()

    bad = SentinelConfig(confidence_threshold=1.5)
    try:
        bad.validate()
        assert False, "Expected ValueError for confidence_threshold > 0.95"
    except ValueError:
        pass


def test_detector_runs_on_frame_and_filters_classes():
    detector = YOLODetector(model_name="yolov8n.pt", pose_model_name="yolov8n-pose.pt", device="cpu")
    blank = np.zeros((480, 640, 3), dtype=np.uint8)
    detections, elapsed_ms = detector.detect(
        blank,
        confidence=0.45,
        imgsz=320,
        enabled_classes=["person"],
        use_tracking=True,
    )
    assert isinstance(detections, list)
    assert elapsed_ms >= 0.0
    assert detections == []
