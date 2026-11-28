"""Kommandozeile: dataplatform run|status|transform|query."""

from __future__ import annotations

import argparse
import logging
import os
import subprocess
import sys
from pathlib import Path

from .config import load_pipeline
from .runner import run_pipeline
from .state import StateStore
from .warehouse import query, raw_counts

ROOT = Path(__file__).resolve().parents[2]
TRANSFORM_DIR = Path(os.environ.get("DATAPLATFORM_TRANSFORM_DIR", ROOT / "transform"))


def _load_dotenv(path: Path = Path(".env")) -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip())


def cmd_run(args) -> int:
    cfg = load_pipeline(args.pipeline)
    overrides = {"max_pages": args.max_pages} if args.max_pages else None
    results = run_pipeline(
        cfg, only_streams=args.stream, full_refresh=args.full_refresh,
        source_overrides=overrides,
    )
    for r in results:
        print(f"{r.stream:<20} {r.status:<8} {r.records:>8} Datensätze  Cursor: {r.cursor}")
        if r.error:
            print(f"    Fehler: {r.error}")
    return 0 if all(r.status in ("success", "partial") for r in results) else 1


def cmd_status(args) -> int:
    cfg = load_pipeline(args.pipeline)
    state = StateStore(cfg.state_path)
    print("== Cursor je Stream ==")
    for row in state.all_cursors():
        print("  ", *row)
    print("\n== Letzte Läufe ==")
    for run_id, _, stream, started, _, status, records, error in state.recent_runs():
        print(f"   {started}  {stream:<15} {status:<8} {records:>8}  {error or ''}")
    state.close()
    print("\n== Data Lake (raw) ==")
    for source, stream, n, distinct, files in raw_counts(cfg.lake_path):
        print(f"   {source}/{stream:<15} {n:>8} Zeilen  {distinct:>8} eindeutige IDs  {files} Dateien")
    return 0


def cmd_transform(args) -> int:
    cfg = load_pipeline(args.pipeline)
    env = {
        **os.environ,
        "DATAPLATFORM_LAKE_PATH": str(cfg.lake_path.resolve()),
        "DATAPLATFORM_WAREHOUSE_PATH": str(Path(args.warehouse).resolve()),
    }
    cmd = ["dbt", args.dbt_command, "--project-dir", str(TRANSFORM_DIR),
           "--profiles-dir", str(TRANSFORM_DIR)]
    print("$", " ".join(cmd))
    return subprocess.call(cmd, env=env)


def cmd_query(args) -> int:
    cols, rows = query(args.warehouse, args.sql)
    print(" | ".join(cols))
    for row in rows:
        print(" | ".join("" if v is None else str(v) for v in row))
    return 0


def main(argv: list[str] | None = None) -> int:
    _load_dotenv()
    p = argparse.ArgumentParser(prog="dataplatform")
    p.add_argument("-v", "--verbose", action="store_true")
    sub = p.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("run", help="Pipeline ausführen (Extract & Load in den Lake)")
    r.add_argument("pipeline", help="Pfad zur Pipeline-YAML")
    r.add_argument("--stream", action="append", help="Nur diesen Stream (mehrfach möglich)")
    r.add_argument("--full-refresh", action="store_true", help="State zurücksetzen")
    r.add_argument("--max-pages", type=int, help="Seiten je Stream begrenzen (zum Testen)")
    r.set_defaults(func=cmd_run)

    s = sub.add_parser("status", help="State, Run-Historie und Lake-Inhalt anzeigen")
    s.add_argument("pipeline")
    s.set_defaults(func=cmd_status)

    t = sub.add_parser("transform", help="dbt-Modelle im DuckDB-Warehouse bauen")
    t.add_argument("pipeline")
    t.add_argument("--warehouse", default="data/warehouse.duckdb")
    t.add_argument("--dbt-command", default="build", choices=["build", "run", "test"])
    t.set_defaults(func=cmd_transform)

    q = sub.add_parser("query", help="SQL gegen das Warehouse ausführen")
    q.add_argument("sql")
    q.add_argument("--warehouse", default="data/warehouse.duckdb")
    q.set_defaults(func=cmd_query)

    args = p.parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
