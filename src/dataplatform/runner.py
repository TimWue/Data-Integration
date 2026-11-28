"""Führt eine Pipeline aus: Source -> Data Lake, mit State und Run-Log."""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass

from .config import PipelineConfig
from .connectors import get_source
from .lake import LakeWriter
from .state import StateStore

log = logging.getLogger(__name__)


@dataclass
class StreamResult:
    stream: str
    status: str
    records: int
    cursor: str | None
    error: str | None = None


def run_pipeline(
    cfg: PipelineConfig,
    only_streams: list[str] | None = None,
    full_refresh: bool = False,
    source_overrides: dict | None = None,
) -> list[StreamResult]:
    state = StateStore(cfg.state_path)
    source = get_source(cfg.source_type, {**cfg.source, **(source_overrides or {})})
    results: list[StreamResult] = []
    try:
        for stream in cfg.streams:
            if only_streams and stream.name not in only_streams:
                continue
            results.append(_run_stream(cfg, stream, source, state, full_refresh))
    finally:
        source.close()
        state.close()
    return results


def _run_stream(cfg, stream, source, state, full_refresh) -> StreamResult:
    run_id = f"{stream.name}-{uuid.uuid4().hex[:12]}"
    if full_refresh:
        state.reset(cfg.name, stream.name)
    cursor = state.get_cursor(cfg.name, stream.name) or stream.initial_start
    log.info("Starte %s/%s ab Cursor %s (run %s)", cfg.name, stream.name, cursor, run_id)

    state.start_run(run_id, cfg.name, stream.name)
    writer = LakeWriter(cfg.lake_path, source.name, stream.name, run_id)
    total = 0
    new_cursor = cursor
    truncated = False
    try:
        for batch in source.read(stream.endpoint, cursor, stream.params):
            total += writer.write_batch(batch.records)
            new_cursor = batch.cursor
            truncated = truncated or batch.truncated
    except Exception as exc:  # Run als fehlgeschlagen markieren, State NICHT fortschreiben
        log.exception("Stream %s fehlgeschlagen", stream.name)
        state.finish_run(run_id, "failed", total, repr(exc))
        return StreamResult(stream.name, "failed", total, cursor, repr(exc))

    if truncated:
        # Teil-Lauf: Daten liegen im Lake, aber der Cursor bleibt stehen.
        state.finish_run(run_id, "partial", total)
        log.warning("%s: unvollständig geladen, Cursor bleibt bei %s", stream.name, cursor)
        return StreamResult(stream.name, "partial", total, cursor)

    # State erst nach vollständig erfolgreichem Lauf fortschreiben.
    if new_cursor and new_cursor != cursor:
        state.set_cursor(cfg.name, stream.name, new_cursor)
    state.finish_run(run_id, "success", total)
    log.info("Fertig %s: %d Datensätze, neuer Cursor %s", stream.name, total, new_cursor)
    return StreamResult(stream.name, "success", total, new_cursor)
