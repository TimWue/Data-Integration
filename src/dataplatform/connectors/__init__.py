"""Connector-Registry."""

from __future__ import annotations

from .base import Source
from .dip import DipSource

SOURCES: dict[str, type[Source]] = {
    "dip": DipSource,
}


def get_source(source_type: str, options: dict) -> Source:
    try:
        cls = SOURCES[source_type]
    except KeyError:
        raise ValueError(
            f"Unbekannter Source-Typ '{source_type}'. Verfügbar: {', '.join(SOURCES)}"
        ) from None
    return cls(**options)
