# Ablauf eines Pipeline-Laufs

## Sequenz: `dataplatform run pipelines/bundestag.yaml`

Der Ablauf wiederholt sich für jeden Stream (`vorgang`, `drucksache`, `person`).

```mermaid
sequenceDiagram
    autonumber
    actor U as Nutzer / Scheduler
    participant CLI as cli
    participant R as runner
    participant S as StateStore (SQLite)
    participant D as DipSource
    participant API as DIP-API
    participant L as LakeWriter

    U->>CLI: run pipelines/bundestag.yaml
    CLI->>R: run_pipeline(cfg)
    R->>S: get_cursor(stream)
    S-->>R: letzter Cursor oder leer (dann initial_start)
    R->>S: start_run(run_id) mit Status "running"

    R->>D: read(endpoint, cursor, params)
    loop jede Seite (100 Datensätze)
        D->>API: GET /vorgang?f.aktualisiert.start=…&cursor=…<br/>Authorization: ApiKey …
        alt 429 oder 5xx
            API-->>D: Fehler
            D->>D: warten (1, 2, 4 … s), neuer Versuch
        end
        API-->>D: documents[], cursor
        D-->>R: Batch(records, max(aktualisiert), truncated)
        R->>L: write_batch(records)
        L->>L: .tmp schreiben, dann umbenennen
    end

    alt alle Seiten gelesen
        R->>S: set_cursor(neuester Zeitstempel)
        R->>S: finish_run("success")
    else vorzeitig beendet (--max-pages)
        R->>S: finish_run("partial"), Cursor bleibt stehen
    else Fehler
        R->>S: finish_run("failed"), Cursor bleibt stehen
    end
    R-->>CLI: StreamResult
    CLI-->>U: Tabelle mit Status, Anzahl, Cursor
```

## Inkrementelles Laden über die Zeit

Der Cursor ist der **größte `aktualisiert`-Zeitstempel**, der in einem vollständigen
Lauf gesehen wurde. Der nächste Lauf fragt nur Datensätze ab diesem Zeitpunkt ab.

```mermaid
flowchart TB
    subgraph L1["Lauf 1: Erstbeladung"]
        direction LR
        A1["Cursor leer<br/>→ initial_start<br/>2025-01-01"] --> B1["API: alles seit<br/>2025-01-01<br/>≈ 20.800 Vorgänge"] --> C1["Cursor :=<br/>2026-11-28 07:59"]
    end
    subgraph L2["Lauf 2: Stunden später"]
        direction LR
        A2["Cursor<br/>2026-11-28 07:59"] --> B2["API: nur Änderungen<br/>seit 07:59<br/>z. B. 12 Vorgänge"] --> C2["Cursor :=<br/>2026-11-28 14:30"]
    end
    subgraph DBT["dbt: staging"]
        direction LR
        D1["Vorgang 42, Version 1 (Lauf 1)<br/>Vorgang 42, Version 2 (Lauf 2)"] --> D2["qualify row_number() … = 1<br/>→ nur Version 2"]
    end
    L1 --> L2 --> DBT
```

**Warum Überschneidungen gewollt sind:** `f.aktualisiert.start` schließt den
Startzeitpunkt mit ein. Der Datensatz mit genau dem Cursor-Zeitstempel kommt deshalb
im nächsten Lauf noch einmal. Das ist die „1 Datensatz“-Meldung bei einem Lauf ohne
Änderungen. Doppelte Datensätze sind harmlos, weil `staging` dedupliziert.
Verlorene Datensätze wären nicht harmlos.

## Status eines Laufs und Auswirkung auf den Cursor

```mermaid
stateDiagram-v2
    [*] --> running : start_run()

    running --> success : alle Seiten gelesen
    running --> partial : max_pages erreicht
    running --> failed : Exception (HTTP 4xx, Netzwerk, …)

    success --> [*] : Cursor wird fortgeschrieben
    partial --> [*] : Cursor bleibt stehen
    failed --> [*] : Cursor bleibt stehen

    note right of partial
        Die DIP-API liefert nicht nach
        "aktualisiert" sortiert. Würde der
        Cursor hier fortgeschrieben, gingen
        die ungelesenen Datensätze verloren.
    end note
    note right of failed
        Bereits geschriebene Parquet-Dateien
        bleiben im Lake. Der nächste Lauf lädt
        sie erneut, dbt dedupliziert.
    end note
```

## Paginierung der DIP-API

```mermaid
flowchart TD
    S([Start]) --> Q["GET mit Filtern<br/>(ohne cursor)"]
    Q --> R{"Antwort"}
    R --> W["Batch an Runner<br/>(documents)"]
    W --> E{"documents leer<br/>ODER cursor unverändert?"}
    E -- ja --> F([Ende: vollständig])
    E -- nein --> M{"max_pages<br/>erreicht?"}
    M -- ja --> P([Ende: partial])
    M -- nein --> N["0,5 s warten<br/>GET mit neuem cursor"] --> R
```
