# Data Integration Platform – Bundestag

Eine bewusst einfache, selbstgebaute Data Integration Platform:

```
DIP-API des Bundestags ──► Python-Extractor ──► Data Lake (Parquet, append-only)
        (inkrementell über `aktualisiert`)            data/lake/raw/dip/<stream>/extracted_date=…/
                 │                                            │
                 ▼                                            ▼
        State + Run-Log (SQLite)                 DuckDB-Warehouse via dbt
        data/metadata.sqlite                     staging (dedupliziert) → marts
```

📐 **Ausführliche Doku mit Diagrammen:** [docs/](docs/README.md) –
[Architektur](docs/architektur.md) · [Ablauf eines Laufs](docs/ablauf.md) ·
[Datenmodell](docs/datenmodell.md) · [Betrieb](docs/betrieb.md)

## Bausteine

| Teil | Ort | Aufgabe |
|---|---|---|
| Pipeline-Konfiguration | `pipelines/bundestag.yaml` | Quelle, Streams, Filter, Ziel (Secrets via `${ENV}`) |
| Connector-Schnittstelle | `src/dataplatform/connectors/base.py` | `read(endpoint, cursor, params) -> Batches` |
| DIP-Connector | `src/dataplatform/connectors/dip.py` | Cursor-Paginierung, inkrementell, Retries mit Backoff |
| Data Lake | `src/dataplatform/lake.py` | Rohdaten unverändert als JSON in Parquet, atomare Dateien |
| State & Run-Historie | `src/dataplatform/state.py` | Cursor je Stream, Läufe mit Status/Anzahl/Fehler |
| Runner & CLI | `src/dataplatform/runner.py`, `cli.py` | Orchestrierung, `run / status / transform / query` |
| Betrieb | `pyproject.toml` + `uv.lock`, `Dockerfile`, `compose.yaml` | uv-Projekt, Container, Scheduler |
| Transformation | `transform/` (dbt + DuckDB) | Deduplizieren, typisieren, Marts bauen, Tests |

### Wichtige Designentscheidungen

- **ELT statt ETL:** Rohdaten werden unverändert gespeichert (`payload` als JSON).
  Neue API-Felder brechen nichts; Parsen und Typisieren passiert in dbt.
- **Inkrementell & idempotent:** Abfrage mit `f.aktualisiert.start` ab dem letzten
  gesehenen Zeitstempel. Überschneidungen sind gewollt; dbt behält pro ID die neueste Version.
- **State erst nach Erfolg:** Schlägt ein Lauf fehl, bleibt der Cursor stehen,
  der nächste Lauf holt alles nach. Die DIP-API liefert **nicht** nach `aktualisiert`
  sortiert; ein mit `--max-pages` abgebrochener Lauf endet daher als `partial`
  und schreibt den Cursor ebenfalls nicht fort.
- **API-Key im Header** (`Authorization: ApiKey …`), nicht in der URL.
- **Lake ist append-only:** Historie bleibt erhalten, Warehouse jederzeit neu baubar.

## Setup (uv)

Voraussetzung: [uv](https://docs.astral.sh/uv/).

```bash
uv sync                  # legt .venv an, installiert alles aus uv.lock (inkl. dev)
cp .env.example .env     # DIP_API_KEY eintragen
```

Den aktuellen öffentlichen API-Key gibt es auf der
[DIP-Hilfeseite](https://dip.bundestag.de/über-dip/hilfe/api);
API-Doku: <https://search.dip.bundestag.de/api/v1/openapi.yaml>.

Abhängigkeiten ändern: `uv add <paket>` bzw. `uv add --dev <paket>`, danach `uv.lock` mit committen.

## Benutzung

```bash
# Extract & Load (zum Ausprobieren nur 2 Seiten je Stream -> Status "partial")
uv run dataplatform run pipelines/bundestag.yaml --max-pages 2

# Nur einen Stream, bzw. State zurücksetzen und neu laden
uv run dataplatform run pipelines/bundestag.yaml --stream vorgang
uv run dataplatform run pipelines/bundestag.yaml --stream vorgang --full-refresh

# State, Läufe und Lake-Inhalt
uv run dataplatform status pipelines/bundestag.yaml

# dbt-Modelle bauen + testen (Warehouse: data/warehouse.duckdb)
uv run dataplatform transform pipelines/bundestag.yaml

# Abfragen
uv run dataplatform query "select * from marts.mart_vorgaenge_pro_monat limit 20"
```

## Docker Compose

```bash
cp .env.example .env                       # DIP_API_KEY eintragen
docker compose up --build                  # einmalig: extract, danach transform
docker compose run --rm transform query "select * from marts.mart_drucksachen_pro_typ"

# Dauerbetrieb: alle 6 h laden + transformieren (Intervall per SCHEDULE_INTERVAL_SECONDS)
docker compose --profile scheduler up -d --build
docker compose logs -f scheduler
```

| Service | Aufgabe |
|---|---|
| `extract` | `dataplatform run` – lädt aus der DIP-API in den Lake |
| `transform` | `dataplatform transform` – dbt build; startet erst nach erfolgreichem `extract` |
| `scheduler` | Profil `scheduler`: Schleife aus run + transform (`scripts/scheduler.sh`) |

Alle Daten liegen auf dem Host in `./data` (Lake, `metadata.sqlite`, `warehouse.duckdb`),
sodass man sie auch lokal mit `uv run dataplatform …` oder DuckDB ansehen kann.
Der Container läuft als User mit UID 1000; `./data` muss für diesen beschreibbar sein
(auf Linux ggf. `sudo chown -R 1000:1000 data`).

Hinweise:
- Nicht `scheduler` und `extract`/`transform` gleichzeitig laufen lassen: DuckDB erlaubt
  nur einen Schreiber auf `warehouse.duckdb`.
- Anderes Basis-Image (z. B. mit Firmen-CA): `docker compose build --build-arg PYTHON_IMAGE=…`.

## Tests

```bash
uv run pytest
```

Die Tests laufen offline gegen eine simulierte DIP-API (`tests/fake_dip.py`) und
prüfen Paginierung, inkrementelles Laden, Teil-Läufe, Fehlerverhalten und den
dbt-Build inkl. Deduplizierung.

## Erfahrungswerte (Stand Nov. 2026, 21. Wahlperiode)

Erstbeladung: ~20.800 Vorgänge, ~13.000 Drucksachen, 845 Personen in ca. 4 Minuten;
ein inkrementeller Folgelauf dauert Sekunden.

## Offene Punkte / nächste Schritte

- [ ] Weitere Streams: `plenarprotokoll`, `aktivitaet`, `vorgangsposition`, Volltexte.
- [ ] Zweiter Connector (Datei-basiert): MdB-Stammdaten-XML von bundestag.de/opendata.
- [ ] Alerting bei fehlgeschlagenen Läufen (Slack/E-Mail).
- [ ] Lake auf S3/MinIO, Orchestrierung mit Dagster, sobald es Abhängigkeiten gibt.
