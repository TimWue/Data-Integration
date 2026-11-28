# Datenmodell

## Ablage im Data Lake

```
data/
├── metadata.sqlite                 ← Cursor je Stream und Lauf-Historie
├── warehouse.duckdb                ← dbt-Ergebnis (staging, marts)
└── lake/
    └── raw/
        └── dip/                    ← Quelle
            ├── vorgang/            ← Stream
            │   ├── extracted_date=2026-11-28/        ← Hive-Partition (Ladetag)
            │   │   ├── vorgang-1a2b3c4d5e6f-00000.parquet   ← run_id + Batchnummer
            │   │   ├── vorgang-1a2b3c4d5e6f-00001.parquet
            │   │   └── …
            │   └── extracted_date=2026-11-29/
            ├── drucksache/
            └── person/
```

Jede Parquet-Datei im Raw-Bereich hat dasselbe, bewusst schmale Schema:

```mermaid
erDiagram
    RAW_PARQUET {
        string id "ID aus der API"
        string aktualisiert "Zeitstempel der letzten Änderung (ISO 8601)"
        string payload "kompletter Datensatz als JSON"
        string _run_id "welcher Lauf hat ihn geladen"
        timestamp _extracted_at "wann geladen (UTC)"
    }
```

Weil der Datensatz als JSON-Text gespeichert wird, bricht nichts, wenn die API neue
Felder einführt. Welche Felder genutzt werden, entscheidet erst dbt.

## dbt-Lineage

```mermaid
flowchart LR
    subgraph raw["Data Lake (raw)"]
        RV[("raw/dip/vorgang")]
        RD[("raw/dip/drucksache")]
        RP[("raw/dip/person")]
    end
    subgraph staging["Schema staging (Views)"]
        SV["stg_dip__vorgang"]
        SD["stg_dip__drucksache"]
        SP["stg_dip__person"]
    end
    subgraph marts["Schema marts (Tabellen)"]
        MV["mart_vorgaenge_pro_monat"]
        MD["mart_drucksachen_pro_typ"]
    end
    T{{"Tests:<br/>unique, not_null"}}

    RV -- "raw_dip('vorgang')" --> SV --> MV
    RD -- "raw_dip('drucksache')" --> SD --> MD
    RP -- "raw_dip('person')" --> SP
    SV & SD & SP -.-> T
```

Die Lineage lässt sich auch interaktiv anzeigen:
`cd transform && uv run dbt docs generate && uv run dbt docs serve`.

## Tabellen im Warehouse

```mermaid
erDiagram
    stg_dip__vorgang {
        bigint vorgang_id PK
        varchar titel
        varchar vorgangstyp "z. B. Gesetzgebung, Kleine Anfrage"
        varchar typ
        int wahlperiode
        varchar beratungsstand
        date datum
        varchar_list initiative "z. B. Bundesregierung, Fraktion der SPD"
        varchar_list sachgebiet
        varchar abstract
        timestamptz aktualisiert
    }
    stg_dip__drucksache {
        bigint drucksache_id PK
        varchar dokumentnummer "z. B. 21/9475"
        varchar drucksachetyp "z. B. Antrag, Antwort"
        varchar titel
        varchar herausgeber "BT oder BR"
        int wahlperiode
        date datum
        varchar pdf_url
        timestamptz aktualisiert
    }
    stg_dip__person {
        bigint person_id PK
        varchar vorname
        varchar nachname
        varchar anzeigename "z. B. Dr. Max Muster, MdB, SPD"
        varchar namenszusatz
        varchar typ
        varchar_list fraktionen
        varchar fraktion "erste Fraktion"
        varchar_list funktionen "z. B. MdB"
        int_list wahlperioden
        timestamptz aktualisiert
    }
    mart_vorgaenge_pro_monat {
        date monat
        int wahlperiode
        varchar vorgangstyp
        varchar initiative "eine Zeile je Initiator"
        bigint anzahl_vorgaenge
    }
    mart_drucksachen_pro_typ {
        int wahlperiode
        varchar drucksachetyp
        bigint anzahl
        date erste
        date letzte
    }

    stg_dip__vorgang ||--o{ mart_vorgaenge_pro_monat : "aggregiert"
    stg_dip__drucksache ||--o{ mart_drucksachen_pro_typ : "aggregiert"
```

`varchar_list` bzw. `int_list` stehen für DuckDB-Listen (`VARCHAR[]`, `INT[]`).

## Fachliche Zusammenhänge in der DIP-API (noch nicht modelliert)

Die API kennt weitere Beziehungen. Sie sind die naheliegenden nächsten Streams:

```mermaid
erDiagram
    VORGANG ||--o{ VORGANGSPOSITION : "besteht aus Schritten"
    VORGANGSPOSITION }o--o| DRUCKSACHE : "verweist auf"
    VORGANGSPOSITION }o--o| PLENARPROTOKOLL : "verweist auf"
    PLENARPROTOKOLL ||--o{ AKTIVITAET : "enthält (Reden, Fragen)"
    DRUCKSACHE ||--o{ AKTIVITAET : "enthält"
    PERSON ||--o{ AKTIVITAET : "ist Urheber von"
    DRUCKSACHE ||--o| DRUCKSACHE_TEXT : "Volltext"
    PLENARPROTOKOLL ||--o| PLENARPROTOKOLL_TEXT : "Volltext"
```

| Stream | Status |
|---|---|
| `vorgang`, `drucksache`, `person` | ✅ geladen |
| `vorgangsposition`, `aktivitaet`, `plenarprotokoll` | ⏳ geplant, Endpunkte vorhanden |
| `drucksache-text`, `plenarprotokoll-text` | ⏳ geplant (große Volltexte) |
