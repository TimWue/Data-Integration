"""Hilfsfunktionen rund um das DuckDB-Warehouse."""

from __future__ import annotations

from pathlib import Path

import duckdb


def query(db_path: str | Path, sql: str):
    con = duckdb.connect(str(db_path), read_only=True)
    try:
        cur = con.execute(sql)
        cols = [d[0] for d in cur.description]
        return cols, cur.fetchall()
    finally:
        con.close()


def raw_counts(lake_path: str | Path) -> list[tuple]:
    """Zählt Rohdatensätze je Stream direkt auf dem Parquet-Lake."""
    raw = Path(lake_path) / "raw"
    out = []
    if not raw.exists():
        return out
    con = duckdb.connect()
    try:
        for stream_dir in sorted(p for p in raw.glob("*/*") if p.is_dir()):
            files = list(stream_dir.rglob("*.parquet"))
            if not files:
                continue
            glob = str(stream_dir / "**" / "*.parquet")
            n, distinct = con.execute(
                "SELECT count(*), count(DISTINCT id) FROM read_parquet(?)", [glob]
            ).fetchone()
            out.append((stream_dir.parent.name, stream_dir.name, n, distinct, len(files)))
    finally:
        con.close()
    return out
