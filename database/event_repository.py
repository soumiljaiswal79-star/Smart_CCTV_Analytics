"""Repository for storing, querying, deduplicating, and exporting surveillance events."""

from __future__ import annotations

import io
import sqlite3
from datetime import datetime, timedelta
from typing import Any, Sequence

import pandas as pd

from database.db import DatabaseManager
from database.models import SurveillanceEvent
from utils.logger import get_logger

logger = get_logger("event_repository")


class EventRepository:
    """Handles CRUD operations, analytics aggregations, and CSV export on SQLite."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def insert_event(self, event: SurveillanceEvent, dedupe_window_sec: float = 2.0) -> int | None:
        """Insert a single event while preventing duplicates via dedupe_key or recent window."""
        return self.insert_events_batch([event], dedupe_window_sec=dedupe_window_sec)[0]

    def insert_events_batch(
        self, events: Sequence[SurveillanceEvent], dedupe_window_sec: float = 2.0
    ) -> list[int | None]:
        """Batch-insert events inside a single transaction, skipping duplicates."""
        if not events:
            return []

        inserted_ids: list[int | None] = []
        with self.db.connection() as conn:
            for event in events:
                if event.dedupe_key:
                    existing = conn.execute(
                        "SELECT id FROM events WHERE dedupe_key = ? LIMIT 1",
                        (event.dedupe_key,),
                    ).fetchone()
                    if existing is not None:
                        inserted_ids.append(None)
                        continue

                if dedupe_window_sec > 0 and event.tracking_id is not None:
                    try:
                        evt_dt = datetime.fromisoformat(event.timestamp)
                        cutoff = (evt_dt - timedelta(seconds=dedupe_window_sec)).strftime(
                            "%Y-%m-%dT%H:%M:%S"
                        )
                    except ValueError:
                        cutoff = event.timestamp
                    dup = conn.execute(
                        """
                        SELECT id FROM events
                        WHERE event_type = ?
                          AND tracking_id = ?
                          AND description = ?
                          AND timestamp >= ?
                        LIMIT 1
                        """,
                        (event.event_type, event.tracking_id, event.description, cutoff),
                    ).fetchone()
                    if dup is not None:
                        inserted_ids.append(None)
                        continue

                try:
                    cur = conn.execute(
                        """
                        INSERT INTO events (
                            timestamp, event_type, tracking_id, description,
                            severity, acknowledged, snapshot_path, dedupe_key
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            event.timestamp,
                            event.event_type,
                            event.tracking_id,
                            event.description,
                            event.severity,
                            1 if event.acknowledged else 0,
                            event.snapshot_path,
                            event.dedupe_key,
                        ),
                    )
                    inserted_ids.append(int(cur.lastrowid))
                except sqlite3.IntegrityError:
                    inserted_ids.append(None)
        return inserted_ids

    def query_events(
        self,
        *,
        event_type: str | None = None,
        severity: str | None = None,
        tracking_id: int | None = None,
        search: str | None = None,
        start_date: str | None = None,
        end_date: str | None = None,
        acknowledged: bool | None = None,
        limit: int = 200,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        """Query events with optional filters sorted newest first."""
        clauses: list[str] = []
        params: list[Any] = []

        if event_type and event_type.upper() != "ALL":
            clauses.append("event_type = ?")
            params.append(event_type.upper())
        if severity and severity.upper() != "ALL":
            clauses.append("severity = ?")
            params.append(severity.upper())
        if tracking_id is not None:
            clauses.append("tracking_id = ?")
            params.append(int(tracking_id))
        if acknowledged is not None:
            clauses.append("acknowledged = ?")
            params.append(1 if acknowledged else 0)
        if start_date:
            clauses.append("timestamp >= ?")
            params.append(start_date)
        if end_date:
            # Include entire day when YYYY-MM-DD is provided
            bound = f"{end_date}T23:59:59" if len(end_date) == 10 else end_date
            clauses.append("timestamp <= ?")
            params.append(bound)
        if search:
            q = search.strip()
            if q.isdigit():
                clauses.append("(description LIKE ? OR event_type LIKE ? OR tracking_id = ?)")
                params.extend([f"%{q}%", f"%{q}%", int(q)])
            else:
                clauses.append("(description LIKE ? OR event_type LIKE ? OR severity LIKE ?)")
                params.extend([f"%{q}%", f"%{q}%", f"%{q}%"])

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"""
            SELECT id, timestamp, event_type, tracking_id, description,
                   severity, acknowledged, snapshot_path
            FROM events
            {where_sql}
            ORDER BY timestamp DESC, id DESC
            LIMIT ? OFFSET ?
        """
        params.extend([max(1, min(int(limit), 2000)), max(0, int(offset))])

        with self.db.connection() as conn:
            rows = conn.execute(sql, params).fetchall()
            return [
                {
                    "id": row["id"],
                    "timestamp": row["timestamp"],
                    "event_type": row["event_type"],
                    "tracking_id": row["tracking_id"],
                    "description": row["description"],
                    "severity": row["severity"],
                    "acknowledged": bool(row["acknowledged"]),
                    "snapshot_path": row["snapshot_path"],
                }
                for row in rows
            ]

    def count_events(self) -> dict[str, int]:
        """Return total and per-type counts from persisted events."""
        with self.db.connection() as conn:
            rows = conn.execute(
                "SELECT event_type, COUNT(*) AS cnt FROM events GROUP BY event_type"
            ).fetchall()
            by_type = {row["event_type"]: int(row["cnt"]) for row in rows}
            total = sum(by_type.values())
            unack = conn.execute(
                "SELECT COUNT(*) AS cnt FROM events WHERE acknowledged = 0"
            ).fetchone()["cnt"]
            return {
                "total": int(total),
                "unacknowledged": int(unack),
                **by_type,
            }

    def acknowledge_event(self, event_id: int, acknowledged: bool = True) -> bool:
        with self.db.connection() as conn:
            cur = conn.execute(
                "UPDATE events SET acknowledged = ? WHERE id = ?",
                (1 if acknowledged else 0, int(event_id)),
            )
            return cur.rowcount > 0

    def acknowledge_all(self) -> int:
        with self.db.connection() as conn:
            cur = conn.execute("UPDATE events SET acknowledged = 1 WHERE acknowledged = 0")
            return int(cur.rowcount)

    def clear_events(self) -> int:
        with self.db.connection() as conn:
            cur = conn.execute("DELETE FROM events")
            conn.execute("DELETE FROM activity_metrics")
            return int(cur.rowcount)

    def export_csv(
        self,
        *,
        event_type: str | None = None,
        severity: str | None = None,
        tracking_id: int | None = None,
        search: str | None = None,
        start_date: str | None = None,
        end_date: str | None = None,
    ) -> str:
        """Export matching events as a UTF-8 CSV string using pandas."""
        rows = self.query_events(
            event_type=event_type,
            severity=severity,
            tracking_id=tracking_id,
            search=search,
            start_date=start_date,
            end_date=end_date,
            limit=2000,
            offset=0,
        )
        columns = [
            "id",
            "timestamp",
            "event_type",
            "tracking_id",
            "description",
            "severity",
            "acknowledged",
            "snapshot_path",
        ]
        df = pd.DataFrame(rows, columns=columns)
        buf = io.StringIO()
        df.to_csv(buf, index=False)
        return buf.getvalue()

    def record_metric_sample(
        self,
        *,
        detected_people: int,
        occupancy: int,
        entries: int,
        exits: int,
        avg_fps: float,
        avg_confidence: float,
        timestamp: str | None = None,
    ) -> None:
        """Persist a periodic telemetry sample for historical dashboard charts."""
        ts = timestamp or datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
        with self.db.connection() as conn:
            conn.execute(
                """
                INSERT INTO activity_metrics (
                    timestamp, detected_people, occupancy, entries, exits, avg_fps, avg_confidence
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    ts,
                    int(detected_people),
                    int(occupancy),
                    int(entries),
                    int(exits),
                    float(avg_fps),
                    float(avg_confidence),
                ),
            )

    def get_chart_series(self, limit_points: int = 120) -> dict[str, Any]:
        """Compute time-series, hourly activity, and event-trend series from SQLite."""
        with self.db.connection() as conn:
            metric_rows = conn.execute(
                """
                SELECT timestamp, detected_people, occupancy, entries, exits, avg_fps, avg_confidence
                FROM activity_metrics
                ORDER BY id DESC
                LIMIT ?
                """,
                (int(limit_points),),
            ).fetchall()
            metric_rows = list(reversed(metric_rows))

            people_timeline = [
                {
                    "timestamp": r["timestamp"],
                    "detected_people": int(r["detected_people"]),
                    "occupancy": int(r["occupancy"]),
                    "entries": int(r["entries"]),
                    "exits": int(r["exits"]),
                    "avg_fps": round(float(r["avg_fps"]), 2),
                }
                for r in metric_rows
            ]

            hourly_rows = conn.execute(
                """
                SELECT substr(timestamp, 12, 2) AS hour,
                       COUNT(*) AS total_events,
                       SUM(CASE WHEN event_type IN ('INTRUSION', 'LOITERING', 'POSSIBLE_FALL') THEN 1 ELSE 0 END) AS alerts
                FROM events
                GROUP BY substr(timestamp, 12, 2)
                ORDER BY hour ASC
                """
            ).fetchall()

            hourly_map = {
                r["hour"]: {"total": int(r["total_events"]), "alerts": int(r["alerts"] or 0)}
                for r in hourly_rows
                if r["hour"]
            }
            hourly_activity = [
                {
                    "hour": f"{h:02d}:00",
                    "events": hourly_map.get(f"{h:02d}", {}).get("total", 0),
                    "alerts": hourly_map.get(f"{h:02d}", {}).get("alerts", 0),
                }
                for h in range(24)
            ]

            trend_rows = conn.execute(
                """
                SELECT substr(timestamp, 1, 16) AS bucket,
                       event_type,
                       COUNT(*) AS cnt
                FROM events
                GROUP BY bucket, event_type
                ORDER BY bucket DESC
                LIMIT 200
                """
            ).fetchall()
            trend_rows = list(reversed(trend_rows))
            event_trends = [
                {
                    "bucket": r["bucket"],
                    "event_type": r["event_type"],
                    "count": int(r["cnt"]),
                }
                for r in trend_rows
            ]

            cat_rows = conn.execute(
                """
                SELECT event_type, COUNT(*) AS cnt
                FROM events
                GROUP BY event_type
                ORDER BY cnt DESC
                """
            ).fetchall()
            alerts_by_category = [
                {"category": r["event_type"], "count": int(r["cnt"])} for r in cat_rows
            ]

        return {
            "people_timeline": people_timeline,
            "hourly_activity": hourly_activity,
            "event_trends": event_trends,
            "alerts_by_category": alerts_by_category,
        }
