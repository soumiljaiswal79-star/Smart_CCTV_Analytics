"""Thread-safe Windows 11 webcam capture with error surfacing and recovery."""

from __future__ import annotations

import sys
import threading
import time
from typing import Any

import cv2
import numpy as np

from utils.logger import get_logger

logger = get_logger("camera")


class WebcamCapture:
    """Manages OpenCV VideoCapture lifecycle, reconnection, and health reporting."""

    def __init__(
        self,
        camera_index: int = 0,
        width: int = 640,
        height: int = 480,
        fps: int = 30,
        max_consecutive_failures: int = 10,
    ) -> None:
        self.camera_index = int(camera_index)
        self.width = int(width)
        self.height = int(height)
        self.fps = int(fps)
        self.max_consecutive_failures = max_consecutive_failures

        self._lock = threading.Lock()
        self._cap: cv2.VideoCapture | None = None
        self._status = "STOPPED"
        self._last_error: str | None = None
        self._consecutive_failures = 0
        self._actual_width = self.width
        self._actual_height = self.height
        self._actual_fps = float(self.fps)
        self._last_reconnect_attempt = 0.0
        self._reconnect_backoff = 1.5

    def open(self) -> bool:
        """Open the configured webcam device, returning True on success."""
        with self._lock:
            self._release_locked()
            self._status = "STARTING"
            self._last_error = None
            self._consecutive_failures = 0

            backends = [cv2.CAP_DSHOW, cv2.CAP_ANY] if sys.platform == "win32" else [cv2.CAP_ANY]
            cap: cv2.VideoCapture | None = None
            last_err = f"Unable to open camera index {self.camera_index}"

            for backend in backends:
                candidate = cv2.VideoCapture(self.camera_index, backend)
                if candidate is not None and candidate.isOpened():
                    candidate.set(cv2.CAP_PROP_BUFFERSIZE, 1)
                    candidate.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
                    candidate.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
                    candidate.set(cv2.CAP_PROP_FPS, self.fps)

                    # Warm up and verify at least one valid non-empty frame
                    ok, frame = False, None
                    for _ in range(5):
                        ok, frame = candidate.read()
                        if ok and frame is not None and frame.size > 0:
                            break
                        time.sleep(0.04)

                    if ok and frame is not None and frame.size > 0:
                        cap = candidate
                        self._actual_height, self._actual_width = frame.shape[:2]
                        reported_fps = candidate.get(cv2.CAP_PROP_FPS)
                        self._actual_fps = float(reported_fps) if reported_fps and reported_fps > 0 else float(self.fps)
                        break

                    last_err = (
                        f"Camera index {self.camera_index} opened (backend={backend}) "
                        "but failed to deliver valid frames"
                    )
                    candidate.release()
                elif candidate is not None:
                    candidate.release()

            if cap is None:
                self._status = "ERROR"
                self._last_error = last_err
                logger.error("Webcam open failed: %s", last_err)
                return False

            self._cap = cap
            self._status = "RUNNING"
            self._last_error = None
            self._reconnect_backoff = 1.5
            logger.info(
                "Webcam %d opened (%dx%d @ %.1f FPS)",
                self.camera_index,
                self._actual_width,
                self._actual_height,
                self._actual_fps,
            )
            return True

    def read(self) -> tuple[bool, np.ndarray | None]:
        """Read a frame from the webcam; attempt recovery if disconnected."""
        with self._lock:
            if self._cap is None or not self._cap.isOpened():
                return self._attempt_reconnect_locked()

            ok, frame = self._cap.read()
            if ok and frame is not None and frame.size > 0:
                self._consecutive_failures = 0
                if self._status != "RUNNING":
                    self._status = "RUNNING"
                    self._last_error = None
                return True, frame

            self._consecutive_failures += 1
            if self._consecutive_failures >= self.max_consecutive_failures:
                self._status = "DISCONNECTED"
                self._last_error = (
                    f"Camera index {self.camera_index} stopped delivering frames "
                    f"({self._consecutive_failures} consecutive read failures)"
                )
                logger.warning(self._last_error)
                self._release_locked()
                return self._attempt_reconnect_locked()

            return False, None

    def _attempt_reconnect_locked(self) -> tuple[bool, np.ndarray | None]:
        now = time.monotonic()
        if now - self._last_reconnect_attempt < self._reconnect_backoff:
            return False, None

        self._last_reconnect_attempt = now
        self._status = "RECONNECTING"
        logger.info("Attempting webcam %d reconnection...", self.camera_index)
        self._release_locked()

        backends = [cv2.CAP_DSHOW, cv2.CAP_ANY] if sys.platform == "win32" else [cv2.CAP_ANY]
        for backend in backends:
            candidate = cv2.VideoCapture(self.camera_index, backend)
            if candidate is not None and candidate.isOpened():
                candidate.set(cv2.CAP_PROP_BUFFERSIZE, 1)
                candidate.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
                candidate.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
                candidate.set(cv2.CAP_PROP_FPS, self.fps)
                ok, frame = candidate.read()
                if ok and frame is not None and frame.size > 0:
                    self._cap = candidate
                    self._status = "RUNNING"
                    self._last_error = None
                    self._consecutive_failures = 0
                    self._reconnect_backoff = 1.5
                    self._actual_height, self._actual_width = frame.shape[:2]
                    logger.info("Webcam %d reconnected successfully", self.camera_index)
                    return True, frame
                candidate.release()

        self._status = "DISCONNECTED"
        self._last_error = f"Camera index {self.camera_index} disconnected; retrying..."
        self._reconnect_backoff = min(8.0, self._reconnect_backoff * 1.5)
        return False, None

    def reconfigure(self, camera_index: int, width: int, height: int, fps: int) -> bool:
        """Apply new camera device or resolution settings."""
        was_active = self._status in ("RUNNING", "RECONNECTING", "DISCONNECTED", "ERROR")
        self.camera_index = int(camera_index)
        self.width = int(width)
        self.height = int(height)
        self.fps = int(fps)
        if was_active:
            return self.open()
        return True

    def release(self) -> None:
        """Release the webcam handle cleanly."""
        with self._lock:
            self._release_locked()
            self._status = "STOPPED"
            self._last_error = None

    def _release_locked(self) -> None:
        if self._cap is not None:
            try:
                self._cap.release()
            except Exception:
                pass
            self._cap = None

    def get_health(self) -> dict[str, Any]:
        with self._lock:
            return {
                "camera_index": self.camera_index,
                "status": self._status,
                "last_error": self._last_error,
                "width": self._actual_width,
                "height": self._actual_height,
                "reported_fps": self._actual_fps,
                "consecutive_failures": self._consecutive_failures,
            }


def probe_available_cameras(max_index: int = 4) -> list[int]:
    """Return a list of camera device indices that open cleanly."""
    available: list[int] = []
    backend = cv2.CAP_DSHOW if sys.platform == "win32" else cv2.CAP_ANY
    for idx in range(max_index):
        cap = cv2.VideoCapture(idx, backend)
        if cap is not None and cap.isOpened():
            ok, frame = cap.read()
            if ok and frame is not None and frame.size > 0:
                available.append(idx)
        if cap is not None:
            cap.release()
    return available
