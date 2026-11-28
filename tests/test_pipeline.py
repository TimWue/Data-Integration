import shutil
import subprocess
from pathlib import Path

import duckdb
import pytest

from dataplatform.config import load_pipeline
from dataplatform.runner import run_pipeline
from dataplatform.state import StateStore

from fake_dip import FakeDip, vorgang

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def pipeline_file(tmp_path, monkeypatch):
    monkeypatch.setenv("DIP_API_KEY", "test-key")
    cfg = tmp_path / "pipeline.yaml"
    cfg.write_text(
        f"""
name: test_dip
source:
  type: dip
  api_key: ${{DIP_API_KEY}}
  page_delay: 0
destination:
  lake_path: {tmp_path / 'lake'}
  state_path: {tmp_path / 'meta.sqlite'}
streams:
  - name: vorgang
    initial_start: "2025-01-01T00:00:00+01:00"
    params:
      f.wahlperiode: 21
""",
        encoding="utf-8",
    )
    return cfg


def _run(cfg_path, fake, **kw):
    cfg = load_pipeline(cfg_path)
    return run_pipeline(cfg, source_overrides={"transport": fake.transport()}, **kw)


def _lake_rows(tmp_path):
    return duckdb.connect().execute(
        f"select id, aktualisiert from read_parquet('{tmp_path}/lake/raw/dip/vorgang/**/*.parquet') order by id"
    ).fetchall()


def test_initial_load_paginates_and_sets_cursor(pipeline_file, tmp_path):
    fake = FakeDip({"vorgang": [
        vorgang(1, "2025-02-01T10:00:00+01:00"),
        vorgang(2, "2025-03-01T10:00:00+01:00"),
        vorgang(3, "2025-07-01T10:00:00+02:00"),
        vorgang(4, "2024-12-01T10:00:00+01:00"),            # vor initial_start
        vorgang(5, "2025-04-01T10:00:00+02:00", wahlperiode=20),  # andere WP
    ]})
    [res] = _run(pipeline_file, fake)

    assert res.status == "success"
    assert res.records == 3
    assert res.cursor == "2025-07-01T10:00:00+02:00"
    assert len(fake.requests) == 3  # 2 Seiten à 2 + leere Endseite
    assert [r[0] for r in _lake_rows(tmp_path)] == ["1", "2", "3"]


def test_incremental_run_only_fetches_changes(pipeline_file, tmp_path):
    data = {"vorgang": [
        vorgang(1, "2025-02-01T10:00:00+01:00"),
        vorgang(2, "2025-03-01T10:00:00+01:00"),
    ]}
    fake = FakeDip(data)
    _run(pipeline_file, fake)

    # Vorgang 2 wird aktualisiert, Vorgang 3 kommt neu dazu
    data["vorgang"][1] = vorgang(2, "2025-08-01T10:00:00+02:00", titel="geändert")
    data["vorgang"].append(vorgang(3, "2025-08-02T10:00:00+02:00"))
    fake2 = FakeDip(data)
    [res] = _run(pipeline_file, fake2)

    assert fake2.requests[0].url.params["f.aktualisiert.start"] == "2025-03-01T10:00:00+01:00"
    assert res.records == 2
    assert res.cursor == "2025-08-02T10:00:00+02:00"
    # Lake ist append-only: alte Version von 2 bleibt erhalten
    assert [r[0] for r in _lake_rows(tmp_path)] == ["1", "2", "2", "3"]


def test_truncated_run_does_not_advance_cursor(pipeline_file, tmp_path):
    # API liefert unsortiert: der neueste Datensatz kommt zuerst
    fake = FakeDip({"vorgang": [
        vorgang(1, "2025-09-01T10:00:00+02:00"),
        vorgang(2, "2025-02-01T10:00:00+01:00"),
        vorgang(3, "2025-03-01T10:00:00+01:00"),
    ]})
    cfg = load_pipeline(pipeline_file)
    [res] = run_pipeline(cfg, source_overrides={"transport": fake.transport(), "max_pages": 1})

    assert res.status == "partial"
    assert res.records == 2
    store = StateStore(tmp_path / "meta.sqlite")
    assert store.get_cursor("test_dip", "vorgang") is None  # Vorgang 3 noch nicht geladen


def test_failed_run_does_not_advance_state(pipeline_file, tmp_path):
    fake = FakeDip({"vorgang": [vorgang(1, "2025-02-01T10:00:00+01:00")]}, fail_endpoints={"vorgang"})
    [res] = _run(pipeline_file, fake)

    assert res.status == "failed"
    store = StateStore(tmp_path / "meta.sqlite")
    assert store.get_cursor("test_dip", "vorgang") is None
    assert store.recent_runs()[0][5] == "failed"


def test_naive_initial_start_mixed_with_aware_timestamps(pipeline_file, tmp_path):
    text = pipeline_file.read_text().replace("2025-01-01T00:00:00+01:00", "2025-01-01T00:00:00")
    pipeline_file.write_text(text)
    fake = FakeDip({"vorgang": [vorgang(1, "2025-02-01T10:00:00+01:00")]})
    [res] = _run(pipeline_file, fake)
    assert res.status == "success"
    assert res.cursor == "2025-02-01T10:00:00+01:00"


def test_missing_api_key_gives_clear_error(pipeline_file, monkeypatch):
    monkeypatch.setenv("DIP_API_KEY", "")
    with pytest.raises(ValueError, match="DIP_API_KEY"):
        _run(pipeline_file, FakeDip({}))


@pytest.mark.skipif(shutil.which("dbt") is None, reason="dbt-duckdb nicht installiert")
def test_dbt_build_deduplicates(pipeline_file, tmp_path, monkeypatch):
    data = {"vorgang": [vorgang(1, "2025-02-01T10:00:00+01:00"), vorgang(2, "2025-03-01T10:00:00+01:00")]}
    _run(pipeline_file, FakeDip(data))
    data["vorgang"][1] = vorgang(2, "2025-08-01T10:00:00+02:00", titel="geändert")
    _run(pipeline_file, FakeDip(data))

    wh = tmp_path / "wh.duckdb"
    env = {"DATAPLATFORM_LAKE_PATH": str(tmp_path / "lake"), "DATAPLATFORM_WAREHOUSE_PATH": str(wh)}
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    proc = subprocess.run(
        ["dbt", "build", "--select", "stg_dip__vorgang+", "--project-dir", str(ROOT / "transform"),
         "--profiles-dir", str(ROOT / "transform")],
        capture_output=True, text=True,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr

    con = duckdb.connect(str(wh), read_only=True)
    rows = con.execute("select vorgang_id, titel from staging.stg_dip__vorgang order by 1").fetchall()
    assert rows == [(1, "Vorgang 1"), (2, "geändert")]
    assert con.execute("select sum(anzahl_vorgaenge) from marts.mart_vorgaenge_pro_monat").fetchone()[0] == 2
