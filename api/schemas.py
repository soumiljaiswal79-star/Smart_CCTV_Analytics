"""Pydantic validation schemas for SENTINEL AI API."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator


class SettingsUpdateSchema(BaseModel):
    camera_index: int | None = Field(default=None, ge=0, le=16)
    frame_width: int | None = Field(default=None, ge=160, le=3840)
    frame_height: int | None = Field(default=None, ge=120, le=2160)
    camera_fps: int | None = Field(default=None, ge=1, le=120)

    model_name: Literal["yolov8n.pt", "yolov8s.pt"] | None = None
    pose_model_name: Literal["yolov8n-pose.pt", "yolov8s-pose.pt"] | None = None
    device: Literal["auto", "cpu", "cuda"] | None = None
    confidence_threshold: float | None = Field(default=None, ge=0.10, le=0.95)
    iou_threshold: float | None = Field(default=None, ge=0.10, le=0.95)
    inference_size: int | None = Field(default=None, ge=160, le=1280)
    frame_skip: int | None = Field(default=None, ge=1, le=15)
    target_fps: float | None = Field(default=None, ge=1.0, le=60.0)
    detection_enabled: bool | None = None
    enabled_classes: list[str] | None = None

    tracking_enabled: bool | None = None
    track_high_thresh: float | None = Field(default=None, ge=0.10, le=0.95)
    track_low_thresh: float | None = Field(default=None, ge=0.01, le=0.80)
    new_track_thresh: float | None = Field(default=None, ge=0.10, le=0.95)
    track_buffer: int | None = Field(default=None, ge=5, le=300)
    match_thresh: float | None = Field(default=None, ge=0.10, le=0.99)

    counting_enabled: bool | None = None
    counting_line: list[list[float]] | None = None
    counting_invert_direction: bool | None = None

    intrusion_enabled: bool | None = None
    intrusion_zone: list[list[float]] | None = None

    loitering_enabled: bool | None = None
    loitering_zone: list[list[float]] | None = None
    loitering_threshold_sec: float | None = Field(default=None, ge=3.0, le=3600.0)

    fall_detection_enabled: bool | None = None
    fall_confirmation_sec: float | None = Field(default=None, ge=0.4, le=10.0)
    fall_torso_angle_threshold: float | None = Field(default=None, ge=25.0, le=85.0)
    fall_aspect_ratio_threshold: float | None = Field(default=None, ge=0.6, le=3.0)

    alerts_enabled: bool | None = None
    sound_alerts_enabled: bool | None = None
    save_snapshots: bool | None = None
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] | None = None

    @field_validator("counting_line")
    @classmethod
    def validate_line(cls, value: list[list[float]] | None) -> list[list[float]] | None:
        if value is None:
            return None
        if len(value) != 2:
            raise ValueError("counting_line must contain exactly 2 points")
        for pt in value:
            if len(pt) != 2 or not (0.0 <= float(pt[0]) <= 1.0 and 0.0 <= float(pt[1]) <= 1.0):
                raise ValueError("counting_line coordinates must be normalized in [0.0, 1.0]")
        return [[float(pt[0]), float(pt[1])] for pt in value]

    @field_validator("intrusion_zone", "loitering_zone")
    @classmethod
    def validate_polygon(cls, value: list[list[float]] | None) -> list[list[float]] | None:
        if value is None:
            return None
        if len(value) < 3:
            raise ValueError("Zone polygon must contain at least 3 vertices")
        for pt in value:
            if len(pt) != 2 or not (0.0 <= float(pt[0]) <= 1.0 and 0.0 <= float(pt[1]) <= 1.0):
                raise ValueError("Zone polygon coordinates must be normalized in [0.0, 1.0]")
        return [[float(pt[0]), float(pt[1])] for pt in value]


class TogglesUpdateSchema(BaseModel):
    detection_enabled: bool | None = None
    tracking_enabled: bool | None = None
    alerts_enabled: bool | None = None
    counting_enabled: bool | None = None
    intrusion_enabled: bool | None = None
    loitering_enabled: bool | None = None
    fall_detection_enabled: bool | None = None
    sound_alerts_enabled: bool | None = None
    save_snapshots: bool | None = None


class AcknowledgeSchema(BaseModel):
    acknowledged: bool = True
