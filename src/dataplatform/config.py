"""Laden und Validieren der Pipeline-Konfiguration (YAML)."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

_ENV_PATTERN = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")


def _expand_env(value: Any) -> Any:
    """Ersetzt ${VAR} rekursiv durch Umgebungsvariablen (Secrets nie in YAML)."""
    if isinstance(value, str):
        return _ENV_PATTERN.sub(lambda m: os.environ.get(m.group(1), ""), value)
    if isinstance(value, dict):
        return {k: _expand_env(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_expand_env(v) for v in value]
    return value


@dataclass
class StreamConfig:
    name: str
    endpoint: str
    params: dict[str, Any] = field(default_factory=dict)
    initial_start: str | None = None


@dataclass
class PipelineConfig:
    name: str
    source_type: str
    source: dict[str, Any]
    streams: list[StreamConfig]
    lake_path: Path
    state_path: Path


def load_pipeline(path: str | Path) -> PipelineConfig:
    path = Path(path)
    raw = _expand_env(yaml.safe_load(path.read_text(encoding="utf-8")))

    source = dict(raw["source"])
    source_type = source.pop("type")
    streams = [
        StreamConfig(
            name=s["name"],
            endpoint=s.get("endpoint", s["name"]),
            params=s.get("params", {}) or {},
            initial_start=s.get("initial_start"),
        )
        for s in raw["streams"]
    ]
    dest = raw.get("destination", {})
    return PipelineConfig(
        name=raw["name"],
        source_type=source_type,
        source=source,
        streams=streams,
        lake_path=Path(dest.get("lake_path", "data/lake")),
        state_path=Path(dest.get("state_path", "data/metadata.sqlite")),
    )
