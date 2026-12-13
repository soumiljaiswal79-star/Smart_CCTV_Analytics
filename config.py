"""Central configuration and runtime validation for SENTINEL AI."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent
MODELS_DIR = BASE_DIR / "models"
DATA_DIR = BASE_DIR / "data"
LOGS_DIR = BASE_DIR / "logs"
SNAPSHOTS_DIR = BASE_DIR / "snapshots"
SETTINGS_OVERRIDE_PATH = DATA_DIR / "settings.json"

AVAILABLE_DETECTION_MODELS = ("yolov8n.pt", "yolov8s.pt")
AVAILABLE_POSE_MODELS = ("yolov8n-pose.pt", "yolov8s-pose.pt")
VALID_LOG_LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR")
DEFAULT_MONITORED_CLASSES = [
    "person",
    "bicycle",
    "car",
    "motorcycle",
    "bus",
    "truck",
    "backpack",
    "handbag",
    "suitcase",
    "cell phone",
    "laptop",
]


def select_compute_device(preferred: str = "auto") -> str:
    """Select 'cuda' or 'cpu' at runtime without assuming an NVIDIA GPU."""
    pref = (preferred or "auto").strip().lower()
    if pref == "cpu":
        return "cpu"
    try:
        import torch

        if torch.cuda.is_available():
            return "cuda"
    except Exception:
        pass
    return "cpu"


def get_device_info() -> dict[str, Any]:
    """Return runtime compute device details for diagnostics and UI."""
    device = select_compute_device("auto")
    cuda_available = False
    device_name = "CPU"
    torch_version = "unavailable"
    try:
        import torch

        torch_version = torch.__version__
        cuda_available = bool(torch.cuda.is_available())
        if cuda_available:
            device_name = torch.cuda.get_device_name(0)
        else:
            import platform

            device_name = platform.processor() or "x86_64 CPU"
    except Exception:
        pass
    return {
        "active_device": device,
        "cuda_available": cuda_available,
        "device_name": device_name,
        "torch_version": torch_version,
    }


@dataclass
class SentinelConfig:
    """Validated runtime configuration for SENTINEL AI."""

    # Camera settings
    camera_index: int = 0
    frame_width: int = 640
    frame_height: int = 480
    camera_fps: int = 30

    # Detection & inference settings
    model_name: str = "yolov8n.pt"
    pose_model_name: str = "yolov8n-pose.pt"
    device: str = "auto"
    confidence_threshold: float = 0.45
    iou_threshold: float = 0.45
    inference_size: int = 480
    frame_skip: int = 1
    target_fps: float = 15.0
    detection_enabled: bool = True
    enabled_classes: list[str] = field(default_factory=lambda: ["person", "backpack", "handbag", "cell phone", "laptop"])

    # ByteTrack settings
    tracking_enabled: bool = True
    track_high_thresh: float = 0.45
    track_low_thresh: float = 0.10
    new_track_thresh: float = 0.55
    track_buffer: int = 30
    match_thresh: float = 0.80

    # People counting (normalized 0.0-1.0 coordinates)
    counting_enabled: bool = True
    counting_line: list[list[float]] = field(default_factory=lambda: [[0.50, 0.10], [0.50, 0.90]])
    counting_invert_direction: bool = False

    # Restricted zone intrusion (normalized 0.0-1.0 polygon vertices)
    intrusion_enabled: bool = True
    intrusion_zone: list[list[float]] = field(
        default_factory=lambda: [[0.62, 0.25], [0.95, 0.25], [0.95, 0.90], [0.62, 0.90]]
    )

    # Loitering detection (normalized 0.0-1.0 polygon vertices)
    loitering_enabled: bool = True
    loitering_zone: list[list[float]] = field(
        default_factory=lambda: [[0.05, 0.20], [0.42, 0.20], [0.42, 0.90], [0.05, 0.90]]
    )
    loitering_threshold_sec: float = 30.0

    # Fall detection (YOLOv8-Pose)
    fall_detection_enabled: bool = True
    fall_confirmation_sec: float = 1.5
    fall_torso_angle_threshold: float = 50.0
    fall_aspect_ratio_threshold: float = 1.10

    # System & alerts
    alerts_enabled: bool = True
    sound_alerts_enabled: bool = True
    save_snapshots: bool = False
    log_level: str = "INFO"

    # Server & storage
    api_host: str = "127.0.0.1"
    api_port: int = 8000
    db_path: str = str(DATA_DIR / "sentinel.db")
    snapshots_dir: str = str(SNAPSHOTS_DIR)
    logs_dir: str = str(LOGS_DIR)
    models_dir: str = str(MODELS_DIR)

    def validate(self) -> None:
        """Validate all configuration values and raise ValueError on invalid inputs."""
        if not (0 <= int(self.camera_index) <= 16):
            raise ValueError("camera_index must be between 0 and 16")
        if not (160 <= int(self.frame_width) <= 3840) or not (120 <= int(self.frame_height) <= 2160):
            raise ValueError("frame resolution must be between 160x120 and 3840x2160")
        if not (1 <= int(self.camera_fps) <= 120):
            raise ValueError("camera_fps must be between 1 and 120")
        if self.model_name not in AVAILABLE_DETECTION_MODELS:
            raise ValueError(f"model_name must be one of {AVAILABLE_DETECTION_MODELS}")
        if self.pose_model_name not in AVAILABLE_POSE_MODELS:
            raise ValueError(f"pose_model_name must be one of {AVAILABLE_POSE_MODELS}")
        if self.device not in ("auto", "cpu", "cuda"):
            raise ValueError("device must be 'auto', 'cpu', or 'cuda'")
        if not (0.10 <= float(self.confidence_threshold) <= 0.95):
            raise ValueError("confidence_threshold must be between 0.10 and 0.95")
        if not (0.10 <= float(self.iou_threshold) <= 0.95):
            raise ValueError("iou_threshold must be between 0.10 and 0.95")
        if not (160 <= int(self.inference_size) <= 1280):
            raise ValueError("inference_size must be between 160 and 1280")
        if not (1 <= int(self.frame_skip) <= 15):
            raise ValueError("frame_skip must be between 1 and 15")
        if not (1.0 <= float(self.target_fps) <= 60.0):
            raise ValueError("target_fps must be between 1.0 and 60.0")
        if not (0.1 <= float(self.track_high_thresh) <= 0.95):
            raise ValueError("track_high_thresh must be between 0.1 and 0.95")
        if not (0.01 <= float(self.track_low_thresh) <= 0.8):
            raise ValueError("track_low_thresh must be between 0.01 and 0.8")
        if not (0.1 <= float(self.new_track_thresh) <= 0.95):
            raise ValueError("new_track_thresh must be between 0.1 and 0.95")
        if not (5 <= int(self.track_buffer) <= 300):
            raise ValueError("track_buffer must be between 5 and 300")
        if not (0.1 <= float(self.match_thresh) <= 0.99):
            raise ValueError("match_thresh must be between 0.1 and 0.99")
        _validate_line(self.counting_line, "counting_line")
        _validate_polygon(self.intrusion_zone, "intrusion_zone")
        _validate_polygon(self.loitering_zone, "loitering_zone")
        if not (3.0 <= float(self.loitering_threshold_sec) <= 3600.0):
            raise ValueError("loitering_threshold_sec must be between 3 and 3600 seconds")
        if not (0.4 <= float(self.fall_confirmation_sec) <= 10.0):
            raise ValueError("fall_confirmation_sec must be between 0.4 and 10.0 seconds")
        if not (25.0 <= float(self.fall_torso_angle_threshold) <= 85.0):
            raise ValueError("fall_torso_angle_threshold must be between 25 and 85 degrees")
        if not (0.6 <= float(self.fall_aspect_ratio_threshold) <= 3.0):
            raise ValueError("fall_aspect_ratio_threshold must be between 0.6 and 3.0")
        if self.log_level not in VALID_LOG_LEVELS:
            raise ValueError(f"log_level must be one of {VALID_LOG_LEVELS}")
        if "person" not in self.enabled_classes:
            self.enabled_classes = ["person", *[c for c in self.enabled_classes if c != "person"]]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def save(self, path: Path = SETTINGS_OVERRIDE_PATH) -> None:
        self.validate()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.to_dict(), indent=2), encoding="utf-8")

    @classmethod
    def load(cls, path: Path = SETTINGS_OVERRIDE_PATH) -> "SentinelConfig":
        cfg = cls()
        if path.exists():
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
                valid_fields = {f for f in cfg.__dataclass_fields__}
                for key, value in raw.items():
                    if key in valid_fields:
                        setattr(cfg, key, value)
                cfg.validate()
            except Exception:
                # Fall back to safe defaults if persisted settings file is corrupted
                cfg = cls()
        for folder in (MODELS_DIR, DATA_DIR, LOGS_DIR, SNAPSHOTS_DIR):
            folder.mkdir(parents=True, exist_ok=True)
        return cfg


def _validate_line(points: list[list[float]], name: str) -> None:
    if not isinstance(points, list) or len(points) != 2:
        raise ValueError(f"{name} must contain exactly 2 points")
    for pt in points:
        if not isinstance(pt, (list, tuple)) or len(pt) != 2:
            raise ValueError(f"{name} points must have [x, y] coordinates")
        x, y = float(pt[0]), float(pt[1])
        if not (0.0 <= x <= 1.0 and 0.0 <= y <= 1.0):
            raise ValueError(f"{name} coordinates must be normalized in [0.0, 1.0]")


def _validate_polygon(points: list[list[float]], name: str) -> None:
    if not isinstance(points, list) or len(points) < 3:
        raise ValueError(f"{name} must contain at least 3 polygon vertices")
    for pt in points:
        if not isinstance(pt, (list, tuple)) or len(pt) != 2:
            raise ValueError(f"{name} vertices must have [x, y] coordinates")
        x, y = float(pt[0]), float(pt[1])
        if not (0.0 <= x <= 1.0 and 0.0 <= y <= 1.0):
            raise ValueError(f"{name} coordinates must be normalized in [0.0, 1.0]")


def ensure_directories() -> None:
    """Create required runtime directories if missing."""
    for directory in (
        MODELS_DIR,
        DATA_DIR,
        LOGS_DIR,
        SNAPSHOTS_DIR,
    ):
        os.makedirs(directory, exist_ok=True)
