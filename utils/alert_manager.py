"""Thread-safe alert notification and optional audible alarm handler."""

from __future__ import annotations

import queue
import sys
import threading
import time
from typing import Callable

from utils.logger import get_logger

logger = get_logger("alert_manager")


class AlertManager:
    """Dispatches non-blocking audible alerts on Windows with per-category cooldown."""

    _BEEP_PROFILES = {
        "CRITICAL": (1400, 320, 2),
        "HIGH": (1050, 220, 1),
        "MEDIUM": (760, 140, 1),
    }

    def __init__(self, sound_enabled: bool = True, cooldown_sec: float = 3.0) -> None:
        self.sound_enabled = sound_enabled
        self.cooldown_sec = cooldown_sec
        self._last_beep: dict[str, float] = {}
        self._lock = threading.Lock()
        self._queue: queue.Queue[str] = queue.Queue(maxsize=16)
        self._stop_event = threading.Event()
        self._worker = threading.Thread(
            target=self._run_worker,
            name="AlertSoundWorker",
            daemon=True,
        )
        self._worker.start()

    def set_sound_enabled(self, enabled: bool) -> None:
        self.sound_enabled = bool(enabled)

    def trigger(self, severity: str, event_type: str) -> None:
        """Schedule an audible alert if sound is enabled and outside cooldown."""
        if not self.sound_enabled:
            return
        sev = severity.upper()
        if sev not in self._BEEP_PROFILES:
            return

        now = time.monotonic()
        with self._lock:
            last = self._last_beep.get(event_type, 0.0)
            if now - last < self.cooldown_sec:
                return
            self._last_beep[event_type] = now

        try:
            self._queue.put_nowait(sev)
        except queue.Full:
            pass

    def _run_worker(self) -> None:
        while not self._stop_event.is_set():
            try:
                sev = self._queue.get(timeout=0.5)
            except queue.Empty:
                continue

            if self._stop_event.is_set():
                break

            freq, duration_ms, repeats = self._BEEP_PROFILES.get(sev, (800, 150, 1))
            self._play_beep(freq, duration_ms, repeats)

    @staticmethod
    def _play_beep(freq: int, duration_ms: int, repeats: int) -> None:
        if sys.platform != "win32":
            return
        try:
            import winsound

            for i in range(repeats):
                winsound.Beep(freq, duration_ms)
                if i + 1 < repeats:
                    time.sleep(0.08)
        except Exception as exc:
            logger.debug("Audio alert skipped: %s", exc)

    def shutdown(self) -> None:
        self._stop_event.set()
        try:
            self._queue.put_nowait("INFO")
        except queue.Full:
            pass
        if self._worker.is_alive():
            self._worker.join(timeout=1.0)
