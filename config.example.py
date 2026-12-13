"""Example configuration template for SENTINEL AI.

Copy or adjust values in data/settings.json (or via the Dashboard Settings UI).
All coordinates for counting_line, intrusion_zone, and loitering_zone are
normalized in [0.0, 1.0] relative to frame width and height.
"""

EXAMPLE_SETTINGS = {
    "camera_index": 0,
    "frame_width": 640,
    "frame_height": 480,
    "camera_fps": 30,
    "model_name": "yolov8n.pt",
    "pose_model_name": "yolov8n-pose.pt",
    "device": "auto",
    "confidence_threshold": 0.45,
    "iou_threshold": 0.45,
    "inference_size": 480,
    "frame_skip": 1,
    "target_fps": 15.0,
    "detection_enabled": True,
    "enabled_classes": ["person", "backpack", "handbag", "cell phone", "laptop"],
    "tracking_enabled": True,
    "track_high_thresh": 0.45,
    "track_low_thresh": 0.10,
    "new_track_thresh": 0.55,
    "track_buffer": 30,
    "match_thresh": 0.80,
    "counting_enabled": True,
    "counting_line": [[0.50, 0.10], [0.50, 0.90]],
    "counting_invert_direction": False,
    "intrusion_enabled": True,
    "intrusion_zone": [[0.62, 0.25], [0.95, 0.25], [0.95, 0.90], [0.62, 0.90]],
    "loitering_enabled": True,
    "loitering_zone": [[0.05, 0.20], [0.42, 0.20], [0.42, 0.90], [0.05, 0.90]],
    "loitering_threshold_sec": 30.0,
    "fall_detection_enabled": True,
    "fall_confirmation_sec": 1.5,
    "fall_torso_angle_threshold": 50.0,
    "fall_aspect_ratio_threshold": 1.10,
    "alerts_enabled": True,
    "sound_alerts_enabled": True,
    "save_snapshots": False,
    "log_level": "INFO",
    "api_host": "127.0.0.1",
    "api_port": 8000,
}
