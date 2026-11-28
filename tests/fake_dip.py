"""Simulierte DIP-API für Offline-Tests (httpx.MockTransport)."""

from __future__ import annotations

from datetime import datetime, timezone

import httpx

PAGE_SIZE = 2


def _ts(value: str) -> datetime:
    dt = datetime.fromisoformat(value)
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


class FakeDip:
    def __init__(self, data: dict[str, list[dict]], fail_endpoints: set[str] | None = None):
        self.data = data
        self.fail_endpoints = fail_endpoints or set()
        self.requests: list[httpx.Request] = []

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handle)

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        endpoint = request.url.path.rsplit("/", 1)[-1]
        if request.headers.get("Authorization") != "ApiKey test-key":
            return httpx.Response(401, json={"message": "unauthorized"})
        if endpoint in self.fail_endpoints:
            return httpx.Response(400, json={"message": "bad request"})

        docs = sorted(self.data.get(endpoint, []), key=lambda d: d["id"])
        start = request.url.params.get("f.aktualisiert.start")
        if start:
            s = _ts(start)
            docs = [d for d in docs if _ts(d["aktualisiert"]) >= s]
        wp = request.url.params.get("f.wahlperiode")
        if wp:
            def in_wp(d):
                v = d.get("wahlperiode")
                return wp in ([str(x) for x in v] if isinstance(v, list) else [str(v)])
            docs = [d for d in docs if in_wp(d)]

        offset = int(request.url.params.get("cursor", "0"))
        page = docs[offset : offset + PAGE_SIZE]
        # wie die echte API: am Ende kommt eine leere Seite und der Cursor bleibt gleich
        next_cursor = str(min(offset + PAGE_SIZE, len(docs)))
        return httpx.Response(
            200, json={"numFound": len(docs), "documents": page, "cursor": next_cursor}
        )


def vorgang(id_, aktualisiert, **kw):
    return {
        "id": str(id_),
        "typ": "Vorgang",
        "vorgangstyp": kw.get("vorgangstyp", "Gesetzgebung"),
        "titel": kw.get("titel", f"Vorgang {id_}"),
        "wahlperiode": kw.get("wahlperiode", 21),
        "datum": kw.get("datum", "2025-06-01"),
        "initiative": kw.get("initiative", ["Bundesregierung"]),
        "aktualisiert": aktualisiert,
    }
