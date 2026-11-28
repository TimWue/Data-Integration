"""State (Cursor je Stream) und Run-Historie in SQLite."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

_SCHEMA = """
CREATE TABLE IF NOT EXISTS stream_state (
    pipeline     TEXT NOT NULL,
    stream       TEXT NOT NULL,
    cursor_value TEXT,
    updated_at   TEXT NOT NULL,
    PRIMARY KEY (pipeline, stream)
);
CREATE TABLE IF NOT EXISTS runs (
    run_id      TEXT PRIMARY KEY,
    pipeline    TEXT NOT NULL,
    stream      TEXT NOT NULL,
    started_at  TEXT NOT NULL,
    finished_at TEXT,
    status      TEXT NOT NULL,
    records     INTEGER DEFAULT 0,
    error       TEXT
);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class StateStore:
    def __init__(self, path: str | Path):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(path)
        self._conn.executescript(_SCHEMA)

    def get_cursor(self, pipeline: str, stream: str) -> str | None:
        row = self._conn.execute(
            "SELECT cursor_value FROM stream_state WHERE pipeline=? AND stream=?",
            (pipeline, stream),
        ).fetchone()
        return row[0] if row else None

    def set_cursor(self, pipeline: str, stream: str, value: str) -> None:
        self._conn.execute(
            """INSERT INTO stream_state (pipeline, stream, cursor_value, updated_at)
               VALUES (?, ?, ?, ?)
               ON CONFLICT(pipeline, stream) DO UPDATE
               SET cursor_value=excluded.cursor_value, updated_at=excluded.updated_at""",
            (pipeline, stream, value, _now()),
        )
        self._conn.commit()

    def reset(self, pipeline: str, stream: str) -> None:
        self._conn.execute(
            "DELETE FROM stream_state WHERE pipeline=? AND stream=?", (pipeline, stream)
        )
        self._conn.commit()

    def start_run(self, run_id: str, pipeline: str, stream: str) -> None:
        self._conn.execute(
            "INSERT INTO runs (run_id, pipeline, stream, started_at, status) VALUES (?, ?, ?, ?, 'running')",
            (run_id, pipeline, stream, _now()),
        )
        self._conn.commit()

    def finish_run(self, run_id: str, status: str, records: int, error: str | None = None) -> None:
        self._conn.execute(
            "UPDATE runs SET finished_at=?, status=?, records=?, error=? WHERE run_id=?",
            (_now(), status, records, error, run_id),
        )
        self._conn.commit()

    def recent_runs(self, limit: int = 20) -> list[tuple]:
        return self._conn.execute(
            """SELECT run_id, pipeline, stream, started_at, finished_at, status, records, error
               FROM runs ORDER BY started_at DESC LIMIT ?""",
            (limit,),
        ).fetchall()

    def all_cursors(self) -> list[tuple]:
        return self._conn.execute(
            "SELECT pipeline, stream, cursor_value, updated_at FROM stream_state ORDER BY 1, 2"
        ).fetchall()

    def close(self) -> None:
        self._conn.close()
