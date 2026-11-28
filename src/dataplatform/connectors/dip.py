"""Connector für die DIP-API des Deutschen Bundestags.

Doku: https://search.dip.bundestag.de/api/v1/openapi.yaml
API-Key: https://dip.bundestag.de/über-dip/hilfe/api

Inkrementell über das Feld `aktualisiert`: Wir fragen mit `f.aktualisiert.start`
ab dem zuletzt gesehenen Zeitstempel ab. Überschneidungen sind gewollt
(lieber doppelt als verloren) und werden im Warehouse dedupliziert.
Paginierung: Die API liefert einen `cursor`; ändert er sich nicht mehr,
ist das Ende erreicht.
"""

from __future__ import annotations

import logging
import time
from datetime import datetime, timezone
from typing import Iterator

import httpx

from .base import Batch, Source

log = logging.getLogger(__name__)

DEFAULT_BASE_URL = "https://search.dip.bundestag.de/api/v1"
RETRY_STATUS = {429, 500, 502, 503, 504}


def _parse_ts(value: str) -> datetime:
    dt = datetime.fromisoformat(value)
    # Zeitstempel ohne Zone (z. B. initial_start) als UTC interpretieren
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _later(a: str, b: str) -> bool:
    """Vergleicht ISO-Zeitstempel inkl. Zeitzone (+01:00 vs. +02:00)."""
    try:
        return _parse_ts(a) > _parse_ts(b)
    except ValueError:
        return a > b


class DipSource(Source):
    name = "dip"

    def __init__(
        self,
        api_key: str,
        base_url: str = DEFAULT_BASE_URL,
        page_delay: float = 0.5,
        max_retries: int = 5,
        timeout: float = 30.0,
        max_pages: int | None = None,
        transport: httpx.BaseTransport | None = None,
    ):
        if not api_key:
            raise ValueError(
                "Kein DIP-API-Key gesetzt (Umgebungsvariable DIP_API_KEY). "
                "Aktuellen Key siehe https://dip.bundestag.de/über-dip/hilfe/api"
            )
        self.api_key = api_key
        self.page_delay = page_delay
        self.max_retries = max_retries
        self.max_pages = max_pages
        # Key im Header statt als Query-Parameter: taucht so nicht in URLs/Logs auf.
        self._client = httpx.Client(
            base_url=base_url,
            timeout=timeout,
            transport=transport,
            headers={"Authorization": f"ApiKey {api_key}"},
        )

    def _get(self, endpoint: str, params: dict) -> dict:
        for attempt in range(self.max_retries + 1):
            try:
                resp = self._client.get(
                    f"/{endpoint}",
                    params={**params, "format": "json"},
                )
            except httpx.TransportError as exc:
                if attempt == self.max_retries:
                    raise
                log.warning("Netzwerkfehler (%s), neuer Versuch", exc)
            else:
                if resp.status_code not in RETRY_STATUS:
                    resp.raise_for_status()
                    return resp.json()
                if attempt == self.max_retries:
                    resp.raise_for_status()
                log.warning("HTTP %s, neuer Versuch", resp.status_code)
            time.sleep(min(2**attempt, 60))
        raise RuntimeError("unreachable")

    def read(
        self, endpoint: str, cursor: str | None, params: dict | None = None
    ) -> Iterator[Batch]:
        query = dict(params or {})
        if cursor:
            query["f.aktualisiert.start"] = cursor

        max_seen = cursor
        page_cursor: str | None = None
        pages = 0
        while True:
            if page_cursor:
                query["cursor"] = page_cursor
            data = self._get(endpoint, query)
            docs = data.get("documents", [])
            for d in docs:
                ts = d.get("aktualisiert")
                if ts and (max_seen is None or _later(ts, max_seen)):
                    max_seen = ts
            pages += 1
            log.info(
                "%s: Seite %d, %d Datensätze (gesamt laut API: %s)",
                endpoint, pages, len(docs), data.get("numFound"),
            )
            next_cursor = data.get("cursor")
            done = not docs or not next_cursor or next_cursor == page_cursor
            truncated = not done and bool(self.max_pages) and pages >= self.max_pages
            yield Batch(records=docs, cursor=max_seen, truncated=truncated)

            if done:
                break
            if truncated:
                log.info("%s: max_pages=%d erreicht", endpoint, self.max_pages)
                break
            page_cursor = next_cursor
            time.sleep(self.page_delay)

    def close(self) -> None:
        self._client.close()
