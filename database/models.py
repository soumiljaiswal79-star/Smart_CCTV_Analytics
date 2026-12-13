"""Data models and event type definitions for SENTINEL AI persistence."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Any


class EventType:
    DETECTION = "DETECTION"
    ENTRY = "ENTRY"
    EXIT = "EXIT"
    INTRUSION = "INTRUSION"
    LOITERING = "LOITERING"
    POSSIBLE_FALL = "POSSIBLE_FALL"
    SYSTEM = "SYSTEM"


class Severity:
    INFO = "INFO"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


@dataclass
class SurveillanceEvent:
    """Represents a persisted surveillance or analytics event."""

    event_type: str
    description: str
    severity: str = Severity.INFO
    tracking_id: int | None = None
    timestamp: str = ""
    acknowledged: bool = False
    snapshot_path: str | None = None
    dedupe_key: str | None = None
    id: int | None = None

    def __post_init__(self) -> None:
        if not self.timestamp:
            self.timestamp = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
        self.event_type = self.event_type.upper()
        self.severity = self.severity.upper()

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
