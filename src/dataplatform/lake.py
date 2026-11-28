"""Schreiben der Rohdaten als Parquet in den Data Lake.

Layout (Hive-Partitionierung, append-only):
    <lake>/raw/<source>/<stream>/extracted_date=YYYY-MM-DD/<run_id>-<batch>.parquet

Jeder Datensatz wird unverändert als JSON-String gespeichert (Spalte `payload`).
Damit bricht nichts, wenn die API neue Felder liefert; das Parsen passiert in dbt.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

import pyarrow as pa
import pyarrow.parquet as pq

RAW_SCHEMA = pa.schema(
    [
        ("id", pa.string()),
        ("aktualisiert", pa.string()),
        ("payload", pa.string()),
        ("_run_id", pa.string()),
        ("_extracted_at", pa.timestamp("us", tz="UTC")),
    ]
)


class LakeWriter:
    def __init__(self, lake_path: str | Path, source: str, stream: str, run_id: str):
        self.extracted_at = datetime.now(timezone.utc)
        self.dir = (
            Path(lake_path)
            / "raw"
            / source
            / stream
            / f"extracted_date={self.extracted_at.date().isoformat()}"
        )
        self.run_id = run_id
        self._batch = 0

    def write_batch(self, records: Iterable[dict]) -> int:
        records = list(records)
        if not records:
            return 0
        table = pa.Table.from_pylist(
            [
                {
                    "id": str(r.get("id")),
                    "aktualisiert": r.get("aktualisiert"),
                    "payload": json.dumps(r, ensure_ascii=False),
                    "_run_id": self.run_id,
                    "_extracted_at": self.extracted_at,
                }
                for r in records
            ],
            schema=RAW_SCHEMA,
        )
        self.dir.mkdir(parents=True, exist_ok=True)
        file = self.dir / f"{self.run_id}-{self._batch:05d}.parquet"
        tmp = file.with_suffix(".parquet.tmp")
        pq.write_table(table, tmp, compression="zstd")
        tmp.rename(file)  # atomar: nie halbe Dateien im Lake
        self._batch += 1
        return len(records)
