"""Offline tests for scripts/ingestion_smoke_test.py.

Inputs are built in a temporary folder: the historical CSVs are written with the collectors'
own CSV writers from synthetic records, and the forecast/GASTAT inputs reuse the committed
real samples. No network is used.
"""

import csv
import json
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import requests

from scripts import ingestion_smoke_test as smoke
from src.ingestion import hajj_seasons
from src.ingestion import nasa_power
from src.ingestion import open_meteo_historical as om
from src.ingestion.forecast_revisions import RevisionStore
from src.ingestion.locations import LOCATIONS

ROOT = Path(__file__).resolve().parent.parent
SAMPLES = ROOT / "data" / "samples"
UTC = timezone.utc
RETRIEVED = datetime(2026, 12, 1, 8, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def block_network(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("a test tried to use the real network")

    monkeypatch.setattr(requests.Session, "request", refuse)


def season_records(season_key, source, model):
    start, end = hajj_seasons.season_window_utc(hajj_seasons.SEASONS[season_key])
    out = []
    for site in LOCATIONS:
        t = start
        while t < end:
            out.append({"location_key": site, "source": source, "model": model, "data_type": "historical",
                        "timestamp_utc": t, "temperature_c": 30.0, "relative_humidity_pct": 40, "is_valid": True,
                        "quality_issues": [], "grid_cell_latitude": 21.4, "grid_cell_longitude": 39.9,
                        "elevation_used_for_downscaling_m": 300.0, "elevation_reported_m": 593.0,
                        "retrieved_at_utc": RETRIEVED})
            t += timedelta(hours=1)
    return out


@pytest.fixture
def workspace(tmp_path):
    raw = tmp_path / "raw"
    for key, season in hajj_seasons.SEASONS.items():
        om.write_season_csv(raw / f"hajj_{key}_era5_land_hourly.csv",
                            season_records(key, "open-meteo-historical", "era5_land"), season)
        nasa_power.write_season_csv(raw / "nasa_power" / f"hajj_{key}_nasa_power_hourly.csv",
                                    season_records(key, "nasa-power", "merra2"), season)
    forecast = tmp_path / "forecast"
    forecast.mkdir()
    for p in SAMPLES.glob("open_meteo_forecast_ecmwf_ifs_*_sample.json"):
        shutil.copy(p, forecast / p.name.replace("_sample", ""))
    state = tmp_path / "state"
    recs = []
    for p in sorted(forecast.glob("*.json")):
        env = json.loads(p.read_text(encoding="utf-8"))
        from src.ingestion import open_meteo_forecast as fc
        recs += fc.parse_forecast(env["response"], LOCATIONS[env["metadata"]["location_key"]],
                                  datetime.fromisoformat(env["metadata"]["retrieved_at_utc"]), "ecmwf_ifs")
    store = RevisionStore(state)
    store.apply(recs, "run-1", RETRIEVED, {})
    store.apply(recs, "run-2", RETRIEVED + timedelta(minutes=5), {})
    return {"raw": raw, "state": state, "forecast": forecast, "gastat": SAMPLES / "gastat_hajj_statistics.csv"}


def run(ws):
    return smoke.run(ws["raw"], ws["state"], ws["forecast"], ws["gastat"])


def test_all_checks_pass_on_valid_outputs(workspace):
    result = run(workspace)
    assert result["passed"], result["checks_failed"]
    assert result["load_plan_rows"]["weather_readings (historical)"] == 2 * 3 * 3 * 144
    assert result["load_plan_rows"]["hajj_statistics"] == 15
    assert result["load_plan_rows"]["forecast_revisions"] == 216


def test_missing_hour_is_detected(workspace):
    path = workspace["raw"] / "hajj_1445_era5_land_hourly.csv"
    rows = list(csv.DictReader(path.open(encoding="utf-8")))
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows[1:])
    failed = {c["check"] for c in run(workspace)["checks_failed"]}
    assert any("1445" in c and "season hours" in c for c in failed)


def test_duplicate_record_is_detected(workspace):
    path = workspace["raw"] / "nasa_power" / "hajj_1446_nasa_power_hourly.csv"
    lines = path.read_text(encoding="utf-8").splitlines()
    path.write_text("\n".join(lines + [lines[1]]) + "\n", encoding="utf-8")
    failed = {c["check"] for c in run(workspace)["checks_failed"]}
    assert "nasa_power 1446: no duplicate (location, model, timestamp)" in failed
    assert "comparison 1446: inputs accepted" in failed  # reported, not a crash


def test_wrong_model_identity_is_detected(workspace):
    path = workspace["raw"] / "hajj_1444_era5_land_hourly.csv"
    path.write_text(path.read_text(encoding="utf-8").replace(",era5_land,", ",best_match,"), encoding="utf-8")
    failed = {c["check"] for c in run(workspace)["checks_failed"]}
    assert "era5_land 1444: source and model identity" in failed


def test_non_utc_timestamp_is_detected(workspace):
    path = workspace["raw"] / "hajj_1446_era5_land_hourly.csv"
    path.write_text(path.read_text(encoding="utf-8").replace("T21:00:00+00:00", "T21:00:00+03:00", 1), encoding="utf-8")
    failed = {c["check"] for c in run(workspace)["checks_failed"]}
    assert "era5_land 1446: timestamps are UTC (+00:00)" in failed


def test_missing_input_is_reported_not_crashing(workspace):
    (workspace["raw"] / "nasa_power" / "hajj_1444_nasa_power_hourly.csv").unlink()
    result = run(workspace)
    assert not result["passed"]
    assert any(c["check"] == "nasa_power 1444: file present" for c in result["checks_failed"])


def test_identical_forecast_rerun_wrote_no_revisions(workspace):
    checks = {c["check"]: c for c in run(workspace)["checks"]}
    c = checks["revisions: identical reruns wrote no revisions"]
    assert c["passed"] and c["detail"]["identical_runs"] == 1


def test_broken_revision_chain_is_detected(workspace):
    path = workspace["state"] / "forecast_revisions.jsonl"
    first = json.loads(path.read_text(encoding="utf-8").splitlines()[0])
    first["revision"] = 3
    first["change_type"] = "value_changed"
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(first) + "\n")
    failed = {c["check"] for c in run(workspace)["checks_failed"]}
    assert "revisions: numbers are 1..n per key" in failed


def test_gastat_failure_is_detected(workspace, tmp_path):
    bad = tmp_path / "gastat.csv"
    text = (SAMPLES / "gastat_hajj_statistics.csv").read_text(encoding="utf-8")
    bad.write_text(text.replace(",1833164,", ",1833165,"), encoding="utf-8")
    workspace["gastat"] = bad
    failed = {c["check"] for c in run(workspace)["checks_failed"]}
    assert "gastat: quality checks passed" in failed
