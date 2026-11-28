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

## Bausteine

| Teil | Ort | Aufgabe |
|---|---|---|
| Pipeline-Konfiguration | `pipelines/bundestag.yaml` | Quelle, Streams, Filter, Ziel (Secrets via `${ENV}`) |
| Connector-Schnittstelle | `src/dataplatform/connectors/base.py` | `read(endpoint, cursor, params) -> Batches` |
| DIP-Connector | `src/dataplatform/connectors/dip.py` | Cursor-Paginierung, inkrementell, Retries mit Backoff |
| Data Lake | `src/dataplatform/lake.py` | Rohdaten unverändert als JSON in Parquet, atomare Dateien |
| State & Run-Historie | `src/dataplatform/state.py` | Cursor je Stream, Läufe mit Status/Anzahl/Fehler |
| Runner & CLI | `src/dataplatform/runner.py`, `cli.py` | Orchestrierung, `run / status / transform / query` |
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

## Setup

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev,transform]"
cp .env.example .env   # DIP_API_KEY eintragen
```

Den aktuellen öffentlichen API-Key gibt es auf der
[DIP-Hilfeseite](https://dip.bundestag.de/über-dip/hilfe/api);
API-Doku: <https://search.dip.bundestag.de/api/v1/openapi.yaml>.

## Benutzung

```bash
# Extract & Load (zum Ausprobieren nur 2 Seiten je Stream -> Status "partial")
dataplatform run pipelines/bundestag.yaml --max-pages 2

# Nur einen Stream, bzw. State zurücksetzen und neu laden
dataplatform run pipelines/bundestag.yaml --stream vorgang
dataplatform run pipelines/bundestag.yaml --stream vorgang --full-refresh

# State, Läufe und Lake-Inhalt
dataplatform status pipelines/bundestag.yaml

# dbt-Modelle bauen + testen (Warehouse: data/warehouse.duckdb)
dataplatform transform pipelines/bundestag.yaml

# Abfragen
dataplatform query "select * from marts.mart_vorgaenge_pro_monat limit 20"
```

Regelmäßig ausführen, z. B. per Cron:

```cron
15 6 * * * cd /pfad/zum/repo && .venv/bin/dataplatform run pipelines/bundestag.yaml && .venv/bin/dataplatform transform pipelines/bundestag.yaml
```

## Tests

```bash
pytest
```

Die Tests laufen offline gegen eine simulierte DIP-API (`tests/fake_dip.py`) und
prüfen Paginierung, inkrementelles Laden, Fehlerverhalten und den dbt-Build inkl.
Deduplizierung.

## Erfahrungswerte (Stand Nov. 2026, 21. Wahlperiode)

Erstbeladung: ~20.800 Vorgänge, ~13.000 Drucksachen, 845 Personen in ca. 4 Minuten;
ein inkrementeller Folgelauf dauert Sekunden.

## Offene Punkte / nächste Schritte

- [ ] Weitere Streams: `plenarprotokoll`, `aktivitaet`, `vorgangsposition`, Volltexte.
- [ ] Zweiter Connector (Datei-basiert): MdB-Stammdaten-XML von bundestag.de/opendata.
- [ ] Alerting bei fehlgeschlagenen Läufen (Slack/E-Mail).
- [ ] Lake auf S3/MinIO, Orchestrierung mit Dagster, sobald es Abhängigkeiten gibt.
