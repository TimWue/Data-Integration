# Architektur

## Gesamtbild

Die Plattform folgt dem **ELT-Muster**: Daten werden unverändert in einen Data Lake
geladen und erst im Warehouse mit SQL (dbt) bereinigt und ausgewertet.

```mermaid
flowchart LR
    subgraph Quellen["Quellen"]
        DIP["DIP-API des Bundestags<br/>search.dip.bundestag.de"]
        XML["Open Data bundestag.de<br/>(MdB-Stammdaten XML, geplant)"]
    end

    subgraph Plattform["dataplatform (Python)"]
        CFG[/"pipelines/bundestag.yaml"/]
        RUN["Runner"]
        CON["DIP-Connector"]
        LW["Lake-Writer"]
        ST[("metadata.sqlite<br/>Cursor + Läufe")]
    end

    subgraph Lake["Data Lake: data/lake"]
        RAW[("raw/dip/&lt;stream&gt;/<br/>Parquet, nur anhängend")]
    end

    subgraph WH["Warehouse: data/warehouse.duckdb"]
        STG["staging<br/>dedupliziert, typisiert"]
        MRT["marts<br/>Auswertungen"]
    end

    NUTZER(["Analyse:<br/>dataplatform query, DuckDB, BI-Tools"])

    DIP -- "HTTPS, JSON" --> CON
    XML -. geplant .-> CON
    CON -- "Batches" --> RUN
    CFG --> RUN
    RUN --> LW --> RAW
    RUN <--> ST
    RAW -- "dbt + read_parquet" --> STG --> MRT --> NUTZER

    classDef geplant stroke-dasharray: 5 5
    class XML geplant
```

| Schicht | Technik | Warum |
|---|---|---|
| Extract & Load | Python, `httpx` | Volle Kontrolle über Paginierung, Retries und inkrementelles Laden |
| Data Lake | Parquet-Dateien (`pyarrow`) | Günstig, spaltenorientiert, von jedem Tool lesbar, später auf S3 übertragbar |
| State | SQLite | Kein Server nötig, transaktional |
| Warehouse | DuckDB | Liest Parquet direkt, schnell, läuft ohne Server |
| Transformation | dbt | SQL mit Versionierung, Tests und Lineage |

## Die drei Datenschichten

Jede Schicht hat genau eine Aufgabe. Fehler in einer späteren Schicht lassen sich
beheben, indem man sie aus der vorherigen neu baut. Die Rohdaten gehen nie verloren.

```mermaid
flowchart LR
    A["<b>raw</b> (Data Lake)<br/>───────────<br/>• JSON-Antwort unverändert<br/>• jede Version eines Datensatzes<br/>• nur anhängen, nie ändern"]
    B["<b>staging</b> (Views)<br/>───────────<br/>• eine Zeile pro ID (neueste Version)<br/>• Felder aus JSON extrahiert<br/>• Datentypen gesetzt, getestet"]
    C["<b>marts</b> (Tabellen)<br/>───────────<br/>• fachliche Auswertungen<br/>• aggregiert<br/>• für Abfragen optimiert"]
    A -- "raw_dip()-Makro:<br/>Deduplizierung" --> B -- "SQL-Modelle" --> C
```

## Code-Module

```mermaid
classDiagram
    direction LR

    class Source {
        <<abstract>>
        +name: str
        +read(endpoint, cursor, params) Iterator~Batch~
        +close()
    }
    class DipSource {
        +api_key: str
        +page_delay: float
        +max_retries: int
        +max_pages: int
        -_get(endpoint, params) dict
    }
    class Batch {
        +records: list~dict~
        +cursor: str
        +truncated: bool
    }
    class PipelineConfig {
        +name: str
        +source_type: str
        +streams: list~StreamConfig~
        +lake_path: Path
        +state_path: Path
    }
    class StreamConfig {
        +name: str
        +endpoint: str
        +params: dict
        +initial_start: str
    }
    class StateStore {
        +get_cursor(pipeline, stream)
        +set_cursor(pipeline, stream, value)
        +start_run(...)
        +finish_run(run_id, status, records)
    }
    class LakeWriter {
        +write_batch(records) int
    }
    class runner {
        <<module>>
        +run_pipeline(cfg) list~StreamResult~
    }
    class cli {
        <<module>>
        run / status / transform / query
    }

    Source <|-- DipSource
    Source ..> Batch : liefert
    PipelineConfig *-- StreamConfig
    cli --> runner
    runner --> PipelineConfig
    runner --> Source
    runner --> StateStore
    runner --> LakeWriter
```

| Datei | Verantwortung |
|---|---|
| `src/dataplatform/config.py` | YAML laden, `${ENV}`-Variablen einsetzen |
| `src/dataplatform/connectors/base.py` | Schnittstelle `Source` und `Batch` |
| `src/dataplatform/connectors/dip.py` | DIP-API: Auth-Header, Cursor-Paginierung, Retries |
| `src/dataplatform/connectors/__init__.py` | Registry: `type: dip` → `DipSource` |
| `src/dataplatform/lake.py` | Parquet schreiben, atomar über Umbenennen der Datei |
| `src/dataplatform/state.py` | Cursor je Stream, Lauf-Historie |
| `src/dataplatform/runner.py` | Ablauf eines Laufs, Entscheidung über den Cursor |
| `src/dataplatform/cli.py` | Kommandozeile, Aufruf von dbt |

**Neue Quelle anbinden:** eine Klasse von `Source` ableiten, sie in
`connectors/__init__.py` unter `SOURCES` eintragen und eine Pipeline-YAML mit dem
neuen `type` anlegen.
