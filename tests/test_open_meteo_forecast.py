"""Offline tests for the Open-Meteo forecast collector.

Responses here are synthetic (shape copied from the live response of 2026-12-01) or the
small real sample in data/samples/. No test uses the network.
"""

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import requests

from src.ingestion import open_meteo_forecast as fc
from src.ingestion.locations import LOCATIONS

UTC = timezone.utc
RETRIEVED = datetime(2026, 12, 1, 7, 11, tzinfo=UTC)
MINA = LOCATIONS["mina"]
SAMPLES = Path(__file__).resolve().parent.parent / "data" / "samples"


@pytest.fixture(autouse=True)
def block_network(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("a test tried to use the real network")

    monkeypatch.setattr(requests.Session, "request", refuse)


def body(hours=4, start="2026-12-01T00:00", lat=21.405973, lon=39.857143, temps=None, hums=None):
    t0 = datetime.fromisoformat(start)
    return {
        "latitude": lat, "longitude": lon, "generationtime_ms": 0.1, "utc_offset_seconds": 0,
        "timezone": "GMT", "timezone_abbreviation": "GMT", "elevation": 351.0,
        "hourly_units": {"time": "iso8601", "temperature_2m": "°C", "relative_humidity_2m": "%"},
        "hourly": {
            "time": [(t0 + timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M") for i in range(hours)],
            "temperature_2m": temps if temps is not None else [27.5 - 0.5 * i for i in range(hours)],
            "relative_humidity_2m": hums if hums is not None else [42 + i for i in range(hours)],
        },
    }


# ---------- request ----------

def test_build_params_defaults():
    assert fc.build_params(MINA) == {
        "latitude": 21.413333, "longitude": 39.893889, "hourly": "temperature_2m,relative_humidity_2m",
        "timezone": "GMT", "models": "ecmwf_ifs", "cell_selection": "land", "forecast_hours": 72,
    }
    assert "forecast_days" not in fc.build_params(MINA) and "past_hours" not in fc.build_params(MINA)


@pytest.mark.parametrize("kwargs", [{"model": "gfs"}, {"forecast_hours": 0}, {"forecast_hours": 385},
                                    {"forecast_hours": 72.0}, {"forecast_hours": True}])
def test_build_params_rejects_invalid_values(kwargs):
    with pytest.raises(ValueError):
        fc.build_params(MINA, **kwargs)


# ---------- valid response parsing ----------

def test_parse_valid_response():
    records = fc.parse_forecast(body(), MINA, RETRIEVED, "ecmwf_ifs")
    assert len(records) == 4
    r = records[0]
    assert r["data_type"] == "forecast" and r["source"] == "open-meteo-forecast" and r["model"] == "ecmwf_ifs"
    assert r["valid_time_utc"] == datetime(2026, 12, 1, 0, 0, tzinfo=UTC)
    assert r["retrieved_at_utc"] == RETRIEVED
    assert r["model_run_time_utc"] is None
    assert r["temperature_c"] == 27.5 and r["relative_humidity_pct"] == 42 and r["is_valid"]


def test_valid_time_and_retrieval_time_are_separate_fields():
    records = fc.parse_forecast(body(hours=10), MINA, RETRIEVED, "ecmwf_ifs")
    assert {r["retrieved_at_utc"] for r in records} == {RETRIEVED}
    assert len({r["valid_time_utc"] for r in records}) == 10
    # 07:11 retrieval: the 00:00 value is 7.18 h in the past, the 09:00 value 1.82 h ahead
    assert records[0]["hours_after_retrieval"] == -7.18
    assert records[9]["hours_after_retrieval"] == 1.82


@pytest.mark.parametrize(
    "valid, expected",
    [
        (datetime(2026, 12, 1, 6, 0, tzinfo=UTC), "past"),      # slot 06:00-07:00 ended before 07:11
        (datetime(2026, 12, 1, 7, 0, tzinfo=UTC), "current"),   # slot 07:00-08:00 contains 07:11
        (datetime(2026, 12, 1, 8, 0, tzinfo=UTC), "future"),
    ],
)
def test_time_relation_boundaries(valid, expected):
    assert fc.time_relation(valid, RETRIEVED) == expected


def test_time_relation_exactly_on_the_hour():
    on_hour = datetime(2026, 12, 1, 7, 0, tzinfo=UTC)
    assert fc.time_relation(on_hour, on_hour) == "current"
    assert fc.time_relation(on_hour, on_hour + timedelta(hours=1)) == "past"
    assert fc.time_relation(on_hour + timedelta(hours=1), on_hour) == "future"


def test_72_hour_window_from_the_current_hour_is_1_current_and_71_future():
    records = fc.parse_forecast(body(hours=72, start="2026-12-01T07:00"), MINA, RETRIEVED, "ecmwf_ifs")
    summary = fc.quality_summary(records)
    assert summary["time_relation_counts"] == {"past": 0, "current": 1, "future": 71}
    assert summary["first_valid_time_utc"] == "2026-12-01T07:00:00+00:00"
    assert summary["last_valid_time_utc"] == "2026-12-04T06:00:00+00:00"
    assert summary["records_per_location"]["mina"]["future"] == 71


def test_calendar_day_window_contains_past_hours():
    # forecast_days-style window from 00:00: at 07:11, hours 00:00-06:00 are already past
    records = fc.parse_forecast(body(hours=72, start="2026-12-01T00:00"), MINA, RETRIEVED, "ecmwf_ifs")
    assert fc.quality_summary(records)["time_relation_counts"] == {"past": 7, "current": 1, "future": 64}


def test_timestamps_are_utc_aware():
    records = fc.parse_forecast(body(), MINA, RETRIEVED, "ecmwf_ifs")
    assert all(r["valid_time_utc"].tzinfo == UTC for r in records)


def test_naive_retrieval_time_is_rejected():
    with pytest.raises(ValueError):
        fc.parse_forecast(body(), MINA, datetime(2026, 12, 1, 7), "ecmwf_ifs")


# ---------- missing fields / structure ----------

@pytest.mark.parametrize("field", ["temperature_2m", "relative_humidity_2m", "time"])
def test_missing_field_is_rejected(field):
    b = body()
    del b["hourly"][field]
    with pytest.raises(fc.ForecastError, match=field):
        fc.parse_forecast(b, MINA, RETRIEVED, "ecmwf_ifs")


def test_missing_hourly_block_is_rejected():
    b = body()
    del b["hourly_units"]
    with pytest.raises(fc.ForecastError, match="hourly"):
        fc.parse_forecast(b, MINA, RETRIEVED, "ecmwf_ifs")


def test_wrong_unit_is_rejected():
    b = body()
    b["hourly_units"]["temperature_2m"] = "°F"
    with pytest.raises(fc.ForecastError, match="unit"):
        fc.parse_forecast(b, MINA, RETRIEVED, "ecmwf_ifs")


def test_non_utc_offset_is_rejected():
    b = body()
    b["utc_offset_seconds"] = 10800
    with pytest.raises(fc.ForecastError, match="utc_offset_seconds"):
        fc.parse_forecast(b, MINA, RETRIEVED, "ecmwf_ifs")


def test_different_array_lengths_are_rejected():
    with pytest.raises(fc.ForecastError, match="different lengths"):
        fc.parse_forecast(body(temps=[27.0, 26.0]), MINA, RETRIEVED, "ecmwf_ifs")


def test_api_error_body_is_rejected():
    with pytest.raises(fc.ForecastError, match="Forecast days is invalid"):
        fc.parse_forecast({"error": True, "reason": "Forecast days is invalid."}, MINA, RETRIEVED, "ecmwf_ifs")


# ---------- timestamps ----------

def test_duplicate_timestamps_are_rejected():
    b = body()
    b["hourly"]["time"][2] = b["hourly"]["time"][1]
    with pytest.raises(fc.ForecastError, match="duplicate"):
        fc.parse_forecast(b, MINA, RETRIEVED, "ecmwf_ifs")


def test_gap_in_timestamps_is_rejected():
    b = body()
    b["hourly"]["time"][3] = "2026-12-01T05:00"
    with pytest.raises(fc.ForecastError, match="consecutive"):
        fc.parse_forecast(b, MINA, RETRIEVED, "ecmwf_ifs")


def test_unparseable_timestamp_is_rejected():
    b = body()
    b["hourly"]["time"][0] = "tomorrow"
    with pytest.raises(fc.ForecastError, match="timestamp"):
        fc.parse_forecast(b, MINA, RETRIEVED, "ecmwf_ifs")


# ---------- missing and invalid values ----------

def test_tail_of_nulls_is_kept_and_flagged():
    # Live: with forecast_days=16, ecmwf_ifs returned null for the last 23 hours.
    records = fc.parse_forecast(body(temps=[27.5, 27.0, None, None], hums=[42, 43, None, None]), MINA, RETRIEVED,
                                "ecmwf_ifs")
    assert [r["is_valid"] for r in records] == [True, True, False, False]
    summary = fc.quality_summary(records)
    assert summary["missing_values"] == {"temperature_c": 2, "relative_humidity_pct": 2}
    assert summary["records_per_location"]["mina"]["missing_temperature"] == 2


def test_all_null_variable_is_rejected():
    with pytest.raises(fc.ForecastError, match="all 4 values of 'temperature_2m' are null"):
        fc.parse_forecast(body(temps=[None] * 4), MINA, RETRIEVED, "ecmwf_ifs")


def test_invalid_humidity_is_flagged_not_dropped():
    records = fc.parse_forecast(body(hums=[42, 101, -1, 50]), MINA, RETRIEVED, "ecmwf_ifs")
    assert [r["is_valid"] for r in records] == [True, False, False, True]
    assert records[1]["quality_issues"] == ["relative_humidity_pct: outside 0-100 (101)"]
    assert fc.quality_summary(records)["invalid_values"]["relative_humidity_pct"] == 2


# ---------- grid cell ----------

def test_grid_cell_distance_is_recorded():
    info = fc.check_grid_cell(MINA, body())
    assert info["distance_requested_to_grid_cell_km"] == pytest.approx(3.89, abs=0.01)


@pytest.mark.parametrize("lat, lon", [(None, 39.9), (21.4, "x"), (95.0, 39.9), (float("nan"), 39.9)])
def test_invalid_grid_cell_is_rejected(lat, lon):
    with pytest.raises(fc.ForecastError, match="grid-cell"):
        fc.parse_forecast(body(lat=lat, lon=lon), MINA, RETRIEVED, "ecmwf_ifs")


def test_far_grid_cell_is_rejected():
    with pytest.raises(fc.ForecastError, match="km from the requested point"):
        fc.parse_forecast(body(lat=24.0, lon=39.9), MINA, RETRIEVED, "ecmwf_ifs")


# ---------- quality summary ----------

def test_quality_summary_fields():
    records = fc.parse_forecast(body(), MINA, RETRIEVED, "ecmwf_ifs") + \
        fc.parse_forecast(body(lat=21.335676, lon=40.0), LOCATIONS["arafat"], RETRIEVED, "ecmwf_ifs")
    s = fc.quality_summary(records)
    assert s["data_types"] == ["forecast"] and s["models"] == ["ecmwf_ifs"]
    assert s["records_received"] == 8 and s["records_valid"] == 8 and s["duplicate_keys"] == 0
    assert s["first_valid_time_utc"] == "2026-12-01T00:00:00+00:00"
    assert s["retrieved_at_utc"] == [RETRIEVED.isoformat()]
    assert s["model_run_time_utc_known"] is False
    assert set(s["records_per_location"]) == {"mina", "arafat"}


# ---------- full run with a fake session ----------

class FakeResponse:
    def __init__(self, status, payload, url):
        self.status_code, self._payload, self.url, self.text = status, payload, url, json.dumps(payload)

    def json(self):
        return self._payload


class FakeSession:
    """Serves meta.json and forecast responses; `temps_by_call` changes values between runs."""

    def __init__(self, temp_shift=0.0, fail_site=None, start="2026-12-01T07:00", short=False):
        self.temp_shift = temp_shift
        self.fail_site = fail_site
        self.start = start
        self.short = short
        self.forecast_calls = []

    def get(self, url, params=None, timeout=None):
        if url.endswith("meta.json"):
            return FakeResponse(200, {"last_run_initialisation_time": 1796083200,
                                      "last_run_availability_time": 1796108508,
                                      "update_interval_seconds": 21600}, url)
        self.forecast_calls.append(dict(params))
        site = next(k for k, loc in LOCATIONS.items() if loc.latitude == params["latitude"])
        if site == self.fail_site:
            return FakeResponse(400, {"error": True, "reason": "Invalid request"}, url)
        n = params["forecast_hours"]
        b = body(hours=n, start=self.start, lat=round(params["latitude"], 2), lon=round(params["longitude"], 2),
                 temps=[30.0 + self.temp_shift + 0.1 * i for i in range(n)], hums=[40] * n)
        if self.short:
            for k in b["hourly"]:
                b["hourly"][k] = b["hourly"][k][:-1]
        return FakeResponse(200, b, url + "?fake")

    def close(self):
        pass


def run(tmp_path, session, now, hours=6):
    return fc.collect(["arafat", "mina", "muzdalifah"], forecast_hours=hours, raw_dir=tmp_path / "raw",
                      state_dir=tmp_path / "state", session=session, now=now)


def test_collect_writes_raw_files_with_provenance(tmp_path):
    report = run(tmp_path, FakeSession(), RETRIEVED)
    assert report["failures"] == {}
    assert report["quality_summary"]["records_received"] == 18
    saved = json.loads(Path(report["sites"]["mina"]["raw_file"]).read_text(encoding="utf-8"))
    meta = saved["metadata"]
    assert meta["data_type"] == "forecast" and meta["model"] == "ecmwf_ifs"
    assert meta["retrieved_at_utc"] == RETRIEVED.isoformat()
    assert meta["model_run_time_utc"] is None
    assert meta["model_metadata"]["after_request"]["last_run_initialisation_time_utc"] == "2026-12-01T00:00:00+00:00"
    assert meta["request_params"]["models"] == "ecmwf_ifs"
    assert meta["grid_cell"]["requested_latitude"] == MINA.latitude
    assert saved["response"]["hourly"]["time"][0] == "2026-12-01T07:00"
    assert meta["request_params"]["forecast_hours"] == 6
    assert report["sites"]["mina"]["window_starts_at_retrieval_hour"] is True
    assert report["quality_summary"]["time_relation_counts"] == {"past": 0, "current": 3, "future": 15}
    assert Path(report["sites"]["mina"]["raw_file"]).name == "open_meteo_forecast_ecmwf_ifs_mina_20261201T071100Z.json"
    assert "\\" not in report["sites"]["mina"]["raw_file"]  # portable path in reports and revisions
    store_line = (tmp_path / "state" / "forecast_revisions.jsonl").read_text(encoding="utf-8").splitlines()[0]
    assert "\\\\" not in store_line and json.loads(store_line)["raw_file"].endswith(".json")


def test_two_identical_collections_give_no_new_revisions(tmp_path):
    first = run(tmp_path, FakeSession(), RETRIEVED)
    second = run(tmp_path, FakeSession(), RETRIEVED + timedelta(minutes=30))
    assert first["change_tracking"]["revisions_written"] == 18
    assert first["change_tracking"]["first_observations"] == 18
    assert second["change_tracking"]["revisions_written"] == 0
    assert second["change_tracking"]["identical_to_previous_run"] is True
    assert first["snapshot_fingerprint"] == second["snapshot_fingerprint"]


def test_changed_values_give_new_revisions(tmp_path):
    run(tmp_path, FakeSession(), RETRIEVED)
    second = run(tmp_path, FakeSession(temp_shift=0.3), RETRIEVED + timedelta(hours=6))
    assert second["change_tracking"]["changed"] == 18
    assert second["change_tracking"]["identical_to_previous_run"] is False


def test_72_hour_collection(tmp_path):
    report = run(tmp_path, FakeSession(), RETRIEVED, hours=72)
    assert report["quality_summary"]["records_received"] == 216
    assert report["quality_summary"]["time_relation_counts"] == {"past": 0, "current": 3, "future": 213}
    assert report["sites"]["arafat"]["last_valid_time_utc"] == "2026-12-04T06:00:00+00:00"


def test_wrong_number_of_hours_is_a_failure(tmp_path):
    report = run(tmp_path, FakeSession(short=True), RETRIEVED, hours=72)
    assert set(report["failures"]) == {"arafat", "mina", "muzdalifah"}
    assert "expected 72 hours, received 71" in report["failures"]["mina"]


def test_failed_site_is_reported_and_others_continue(tmp_path):
    report = run(tmp_path, FakeSession(fail_site="arafat"), RETRIEVED)
    assert "arafat" in report["failures"] and "HTTP 400" in report["failures"]["arafat"]
    assert set(report["sites"]) == {"mina", "muzdalifah"}


def test_no_tracking_when_state_dir_is_none(tmp_path):
    report = fc.collect(["mina"], forecast_hours=6, raw_dir=tmp_path, state_dir=None, session=FakeSession(),
                        now=RETRIEVED)
    assert "change_tracking" not in report


def test_meta_failure_does_not_stop_collection(tmp_path):
    class NoMeta(FakeSession):
        def get(self, url, params=None, timeout=None):
            if url.endswith("meta.json"):
                return FakeResponse(404, {"error": True, "reason": "Not Found"}, url)
            return super().get(url, params, timeout)

    report = fc.collect(["mina"], forecast_hours=6, raw_dir=tmp_path, state_dir=None, session=NoMeta(),
                        now=RETRIEVED)
    saved = json.loads(Path(report["sites"]["mina"]["raw_file"]).read_text(encoding="utf-8"))
    assert saved["metadata"]["model_metadata"]["after_request"]["available"] is False
    assert report["failures"] == {}


def test_report_file_excludes_internal_records(tmp_path):
    report = run(tmp_path, FakeSession(), RETRIEVED)
    path = fc.save_report(report, tmp_path)
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert "_records" not in saved and saved["run_id"] == report["run_id"]


# ---------- the real sample (collected live 2026-12-01) ----------

def real_samples():
    return sorted(SAMPLES.glob("open_meteo_forecast_ecmwf_ifs_*_sample.json"))


@pytest.mark.skipif(not real_samples(), reason="real forecast sample not collected yet")
def test_real_samples_parse_and_keep_provenance():
    for path in real_samples():
        saved = json.loads(path.read_text(encoding="utf-8"))
        meta = saved["metadata"]
        location = LOCATIONS[meta["location_key"]]
        retrieved = datetime.fromisoformat(meta["retrieved_at_utc"])
        records = fc.parse_forecast(saved["response"], location, retrieved, meta["model"])
        assert meta["data_type"] == "forecast" and meta["model_run_time_utc"] is None
        assert meta["http_status"] == 200 and meta["request_url"].startswith(fc.BASE_URL + "?")
        assert meta["request_params"]["forecast_hours"] == 72
        assert len(records) == 72 and all(r["is_valid"] for r in records)
        # the window starts at the UTC hour of retrieval
        assert records[0]["valid_time_utc"] == retrieved.replace(minute=0, second=0, microsecond=0)
        assert fc.quality_summary(records)["time_relation_counts"] == {"past": 0, "current": 1, "future": 71}
