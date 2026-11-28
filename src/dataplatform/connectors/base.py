"""Schnittstelle für Source-Connectoren."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Iterator


@dataclass
class Batch:
    """Eine Seite Datensätze plus der Cursor-Wert, bis zu dem sicher gelesen wurde."""

    records: list[dict]
    cursor: str | None
    # True, wenn der Lauf vorzeitig endete (z. B. max_pages). Der Runner darf den
    # Cursor dann NICHT fortschreiben, weil die API nicht nach `aktualisiert` sortiert.
    truncated: bool = False


class Source(ABC):
    name: str

    @abstractmethod
    def read(
        self, endpoint: str, cursor: str | None, params: dict | None = None
    ) -> Iterator[Batch]:
        """Liefert Batches ab dem gegebenen Cursor (None = initialer Lauf)."""

    def close(self) -> None:  # pragma: no cover - optional
        pass
