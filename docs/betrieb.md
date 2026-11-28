# Betrieb

## Docker Compose

```mermaid
flowchart TB
    subgraph Host["Host-Rechner"]
        ENV[/".env<br/>DIP_API_KEY"/]
        subgraph DATA["./data (Bind-Mount)"]
            LAKE[("lake/")]
            META[("metadata.sqlite")]
            WHF[("warehouse.duckdb")]
        end

        subgraph Compose["docker compose (Image: bundestag-dataplatform)"]
            EX["<b>extract</b><br/>dataplatform run"]
            TR["<b>transform</b><br/>dataplatform transform"]
            SC["<b>scheduler</b> (Profil)<br/>scripts/scheduler.sh<br/>run + transform, Schleife"]
        end
    end
    API["DIP-API"]

    ENV -.-> EX & TR & SC
    EX -- "service_completed_successfully" --> TR
    EX -- HTTPS --> API
    SC -- HTTPS --> API
    EX --> LAKE & META
    TR -- liest --> LAKE
    TR -- schreibt --> WHF
    SC --> LAKE & META & WHF

    classDef optional stroke-dasharray: 5 5
    class SC optional
```

| Befehl | Was passiert |
|---|---|
| `docker compose up --build` | `extract` läuft, danach `transform`, dann beenden sich beide |
| `docker compose --profile scheduler up -d` | Dauerbetrieb, standardmäßig alle 6 h (`SCHEDULE_INTERVAL_SECONDS`) |
| `docker compose run --rm transform query "…"` | SQL-Abfrage gegen das Warehouse |
| `docker compose run --rm extract status pipelines/bundestag.yaml` | Cursor, Läufe, Inhalt des Lakes |

⚠️ `scheduler` nicht gleichzeitig mit `extract`/`transform` starten. DuckDB erlaubt
nur einen Prozess, der in `warehouse.duckdb` schreibt.

## Ablauf des Schedulers

```mermaid
flowchart LR
    S([Container-Start]) --> R["dataplatform run"]
    R -- ok --> T["dataplatform transform"]
    R -- Fehler --> LOGF["Log: Lauf fehlgeschlagen"]
    T -- ok --> LOGS["Log: Lauf erfolgreich"]
    T -- Fehler --> LOGF
    LOGS & LOGF --> W["sleep SCHEDULE_INTERVAL_SECONDS"] --> R
```

`restart: unless-stopped` sorgt dafür, dass der Scheduler nach einem Neustart des Rechners
oder einem Absturz wieder anläuft.

## Image-Aufbau

```mermaid
flowchart TB
    B["python:3.13-slim-bookworm<br/>(per Build-Arg PYTHON_IMAGE austauschbar)"]
    B --> U["pip install uv"]
    U --> D["uv sync --no-install-project<br/>nur Abhängigkeiten aus uv.lock<br/><i>wird gecacht</i>"]
    D --> C["COPY src, pipelines, transform, scripts"]
    C --> P["uv sync<br/>Projekt selbst installieren"]
    P --> N["User app (UID 1000)<br/>ENTRYPOINT dataplatform"]
```

Weil die Abhängigkeiten in einer eigenen Schicht vor dem Code liegen, baut ein Image
nach einer reinen Codeänderung in wenigen Sekunden.

## Lokale Entwicklung (ohne Docker)

```mermaid
flowchart LR
    A["uv sync"] --> B["Code ändern"]
    B --> C["uv run pytest<br/>offline gegen simulierte API"]
    C --> D["uv run dataplatform run …<br/>--max-pages 2"]
    D --> E["uv run dataplatform transform …"]
    E --> F["uv run dataplatform query …"]
    F --> B
```
