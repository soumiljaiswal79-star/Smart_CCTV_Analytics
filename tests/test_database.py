"""Unit tests for SQLite persistence, deduplication, indexing, CSV export, and API routes."""

from __future__ import annotations

import csv
import io
from pathlib import Path

from fastapi.testclient import TestClient

from app import create_app
from config import SentinelConfig
from database.db import DatabaseManager
from database.event_repository import EventRepository
from database.models import EventType, Severity, SurveillanceEvent


def test_sqlite_indexes_dedup_persistence_and_csv(tmp_path: Path):
    db_file = tmp_path / "test_sentinel.db"
    db = DatabaseManager(db_file)
    repo = EventRepository(db)

    # Verify indexes exist
    with db.connection() as conn:
        indexes = {
            row["name"]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' OR type='index'"
            ).fetchall()
        }
    assert "idx_events_timestamp" in indexes
    assert "idx_events_type" in indexes

    # Insert and deduplicate by dedupe_key
    ev1 = SurveillanceEvent(
        event_type=EventType.INTRUSION,
        tracking_id=12,
        description="Restricted zone intrusion by Tracking ID #12",
        severity=Severity.HIGH,
        timestamp="2026-12-13T10:15:00",
        dedupe_key="INTRUSION:12:ep1",
    )
    ev1_dup = SurveillanceEvent(
        event_type=EventType.INTRUSION,
        tracking_id=12,
        description="Restricted zone intrusion by Tracking ID #12",
        severity=Severity.HIGH,
        timestamp="2026-12-13T10:15:01",
        dedupe_key="INTRUSION:12:ep1",
    )
    ev2 = SurveillanceEvent(
        event_type=EventType.POSSIBLE_FALL,
        tracking_id=14,
        description="POSSIBLE FALL DETECTED for Tracking ID #14",
        severity=Severity.CRITICAL,
        timestamp="2026-12-13T10:16:00",
        dedupe_key="POSSIBLE_FALL:14:ep1",
    )

    id1 = repo.insert_event(ev1)
    id1_dup = repo.insert_event(ev1_dup)
    id2 = repo.insert_event(ev2)
    assert id1 is not None
    assert id1_dup is None
    assert id2 is not None

    # Simulate restart by opening a fresh DatabaseManager and EventRepository on the same SQLite file
    db_restarted = DatabaseManager(db_file)
    repo_restarted = EventRepository(db_restarted)
    rows = repo_restarted.query_events(event_type="INTRUSION")
    assert len(rows) == 1
    assert rows[0]["tracking_id"] == 12

    # Acknowledge event
    assert repo_restarted.acknowledge_event(id1, True)
    rows_ack = repo_restarted.query_events(acknowledged=True)
    assert len(rows_ack) == 1

    # CSV export verification
    csv_data = repo_restarted.export_csv()
    parsed = list(csv.DictReader(io.StringIO(csv_data)))
    assert len(parsed) == 2
    assert {r["event_type"] for r in parsed} == {"INTRUSION", "POSSIBLE_FALL"}


def test_fastapi_events_settings_and_clear_confirmation(tmp_path: Path):
    cfg = SentinelConfig(
        db_path=str(tmp_path / "api_test.db"),
        snapshots_dir=str(tmp_path / "snaps"),
        logs_dir=str(tmp_path / "logs"),
    )
    app = create_app(config=cfg)
    with TestClient(app) as client:
        # Insert an event via pipeline repository
        repo: EventRepository = app.state.pipeline.repository
        repo.insert_event(
            SurveillanceEvent(
                event_type=EventType.LOITERING,
                tracking_id=5,
                description="Tracking ID #5 dwelled for 32.0s",
                severity=Severity.MEDIUM,
            )
        )

        r_health = client.get("/api/health")
        assert r_health.status_code == 200
        assert r_health.json()["ok"] is True

        r_events = client.get("/api/events?search=5")
        assert r_events.status_code == 200
        assert len(r_events.json()["events"]) == 1

        r_export = client.get("/api/events/export")
        assert r_export.status_code == 200
        assert "LOITERING" in r_export.text

        # Validation rejects invalid loitering threshold
        r_bad_cfg = client.put("/api/settings", json={"loitering_threshold_sec": 0.5})
        assert r_bad_cfg.status_code == 422

        # Clear without confirmation fails
        r_no_confirm = client.delete("/api/events")
        assert r_no_confirm.status_code == 400

        # Clear with confirmation succeeds
        r_clear = client.delete("/api/events?confirm=true")
        assert r_clear.status_code == 200
        assert client.get("/api/events").json()["counts"]["total"] == 0
