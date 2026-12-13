"""Thread-safe SQLite database connection and schema initialization."""

from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from config import DATA_DIR


class DatabaseManager:
    """Manages SQLite connections, WAL mode, and schema migrations."""

    def __init__(self, db_path: str | Path = DATA_DIR / "sentinel.db") -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._init_schema()

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        """Provide a thread-safe SQLite connection with row_factory enabled."""
        with self._lock:
            conn = sqlite3.connect(str(self.db_path), timeout=15.0, check_same_thread=False)
            conn.row_factory = sqlite3.Row
            try:
                conn.execute("PRAGMA journal_mode=WAL;")
                conn.execute("PRAGMA synchronous=NORMAL;")
                conn.execute("PRAGMA foreign_keys=ON;")
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()

    def _init_schema(self) -> None:
        with self.connection() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    tracking_id INTEGER,
                    description TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    acknowledged INTEGER NOT NULL DEFAULT 0,
                    snapshot_path TEXT,
                    dedupe_key TEXT UNIQUE
                );

                CREATE INDEX IF NOT EXISTS idx_events_timestamp
                    ON events(timestamp DESC);

                CREATE INDEX IF NOT EXISTS idx_events_type
                    ON events(event_type);

                CREATE INDEX IF NOT EXISTS idx_events_tracking_id
                    ON events(tracking_id);

                CREATE TABLE IF NOT EXISTS activity_metrics (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    detected_people INTEGER NOT NULL DEFAULT 0,
                    occupancy INTEGER NOT NULL DEFAULT 0,
                    entries INTEGER NOT NULL DEFAULT 0,
                    exits INTEGER NOT NULL DEFAULT 0,
                    avg_fps REAL NOT NULL DEFAULT 0.0,
                    avg_confidence REAL NOT NULL DEFAULT 0.0
                );

                CREATE INDEX IF NOT EXISTS idx_metrics_timestamp
                    ON activity_metrics(timestamp DESC);
                """
            )
