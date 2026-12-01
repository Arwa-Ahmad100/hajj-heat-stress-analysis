"""Tests for the Open-Meteo Historical collector.

No test uses the internet:
    - parsing is tested on the real samples saved in data/samples/ (retrieved 2026-12-01)
      and on small hand-made responses;
    - HTTP behaviour is tested with a fake session;
    - a guard fixture makes any real HTTP call fail the test.
"""

import copy
import json
from datetime import date, datetime, timezone
from pathlib import Path

import pytest
import requests

from src.ingestion import open_meteo_historical as om
from src.ingestion.locations import LOCATIONS

SAMPLES = Path(__file__).resolve().parent.parent / "data" / "samples"
RETRIEVED = datetime(2026, 12, 1, 6, 30, tzinfo=timezone.utc)
MINA = LOCATIONS["mina"]
# The Task 1.1 smoke-test samples were collected with models=best_match (see their metadata).
SAMPLE_MODEL = "best_match"


@pytest.fixture(autouse=True)
def block_network(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("a test tried to use the real network")

    monkeypatch.setattr(requests.Session, "request", refuse)


def load_sample(site):
    path = SAMPLES / f"open_meteo_historical_{site}_2024-06-01_2024-06-02.json"
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.fixture
def sample_body():
    return load_sample("mina")["response"]


def small_body(**overrides):
    body = {
        "latitude": 21.4,
        "longitude": 39.9,
        "utc_offset_seconds": 0,
        "elevation": 350.0,
        "hourly_units": {"time": "iso8601", "temperature_2m": "°C", "relative_humidity_2m": "%"},
        "hourly": {
            "time": ["2024-06-01T00:00", "2024-06-01T01:00"],
            "temperature_2m": [27.8, None],
            "relative_humidity_2m": [42, 41],
        },
    }
    body.update(overrides)
    return body


# ---------- request building ----------

def test_build_params_default_model_is_era5_land():
    params = om.build_params(MINA, date(2024, 6, 1), date(2024, 6, 2))
    assert params == {
        "latitude": 21.413333,
        "longitude": 39.893889,
        "start_date": "2024-06-01",
        "end_date": "2024-06-02",
        "hourly": "temperature_2m,relative_humidity_2m",
        "timezone": "GMT",
        "models": "era5_land",
        "cell_selection": "land",
    }


@pytest.mark.parametrize("model", ["era5_land", "ecmwf_ifs", "era5", "era5_seamless", "best_match"])
def test_build_params_accepts_supported_models(model):
    assert om.build_params(MINA, date(2024, 6, 1), date(2024, 6, 1), model)["models"] == model


def test_build_params_rejects_unknown_model():
    with pytest.raises(ValueError, match="not one of"):
        om.build_params(MINA, date(2024, 6, 1), date(2024, 6, 1), "era5land")


def test_build_params_rejects_reversed_dates():
    with pytest.raises(ValueError):
        om.build_params(MINA, date(2024, 6, 5), date(2024, 6, 1))


# ---------- the saved samples ----------

@pytest.mark.parametrize("site", ["mina", "muzdalifah", "arafat"])
def test_samples_are_real_responses_with_provenance(site):
    saved = load_sample(site)
    meta = saved["metadata"]
    assert meta["http_status"] == 200
    assert meta["endpoint"] == om.BASE_URL
    assert meta["request_url"].startswith(om.BASE_URL + "?")
    assert "smoke test" in meta["purpose"]
    assert meta["grid_cell"]["requested_latitude"] == LOCATIONS[site].latitude
    assert meta["grid_cell"]["grid_cell_latitude"] == saved["response"]["latitude"]
    assert meta["grid_cell"]["distance_requested_to_grid_cell_km"] > 0


def test_samples_contain_no_secrets():
    text = " ".join(p.read_text(encoding="utf-8").lower() for p in SAMPLES.glob("*.json"))
    for word in ("apikey", "api_key", "token", "password", "secret", "authorization"):
        assert word not in text


@pytest.mark.parametrize("site", ["mina", "muzdalifah", "arafat"])
def test_each_sample_parses_to_48_valid_hours(site):
    body = load_sample(site)["response"]
    records = om.parse_hourly(body, LOCATIONS[site], RETRIEVED, SAMPLE_MODEL)
    assert len(records) == 48
    assert all(r["is_valid"] for r in records)


def test_sample_first_and_last_values(sample_body):
    records = om.parse_hourly(sample_body, MINA, RETRIEVED, SAMPLE_MODEL)
    first, last = records[0], records[-1]
    assert first["timestamp_utc"] == datetime(2024, 6, 1, 0, 0, tzinfo=timezone.utc)
    assert first["temperature_c"] == 27.8
    assert first["relative_humidity_pct"] == 42
    assert last["timestamp_utc"] == datetime(2024, 6, 2, 23, 0, tzinfo=timezone.utc)


def test_sample_timestamps_are_consecutive_utc_hours(sample_body):
    records = om.parse_hourly(sample_body, MINA, RETRIEVED, SAMPLE_MODEL)
    for prev, cur in zip(records, records[1:]):
        assert (cur["timestamp_utc"] - prev["timestamp_utc"]).total_seconds() == 3600
        assert cur["timestamp_utc"].tzinfo == timezone.utc


def test_records_keep_provenance_and_grid_cell(sample_body):
    record = om.parse_hourly(sample_body, MINA, RETRIEVED, SAMPLE_MODEL)[0]
    assert record["source"] == "open-meteo-historical"
    assert record["data_type"] == "historical"
    assert record["model"] == SAMPLE_MODEL
    assert record["retrieved_at_utc"] == RETRIEVED
    assert record["grid_cell_latitude"] == sample_body["latitude"]
    assert record["grid_cell_longitude"] == sample_body["longitude"]
    assert record["elevation_used_for_downscaling_m"] == sample_body["elevation"]


# ---------- grid cell and distance ----------

def test_distance_km_known_value():
    # One degree of latitude is about 111.2 km on a sphere of radius 6371 km.
    assert om.distance_km(21.0, 39.9, 22.0, 39.9) == pytest.approx(111.2, abs=0.1)
    assert om.distance_km(21.4, 39.9, 21.4, 39.9) == 0


def test_grid_cell_info_for_mina_sample(sample_body):
    info = om.grid_cell_info(MINA, sample_body, SAMPLE_MODEL)
    assert info["grid_cell_latitude"] == 21.405973
    assert info["grid_cell_longitude"] == 39.857143
    assert info["distance_requested_to_grid_cell_km"] == pytest.approx(3.89, abs=0.01)
    assert info["model"] == "best_match"
    assert info["cell_selection"] == "land"


# ---------- value checks ----------

def test_missing_value_is_kept_and_flagged():
    records = om.parse_hourly(small_body(), MINA, RETRIEVED, "era5_land")
    assert records[1]["temperature_c"] is None
    assert records[1]["is_valid"] is False
    assert records[1]["quality_issues"] == ["temperature_c: missing"]


@pytest.mark.parametrize(
    "temperature, humidity, expected",
    [
        (30.0, 50, []),
        (30.0, 0, []),
        (30.0, 100, []),
        (30.0, 101, ["relative_humidity_pct: outside 0-100 (101)"]),
        (30.0, -1, ["relative_humidity_pct: outside 0-100 (-1)"]),
        ("30", 50, ["temperature_c: not a finite number ('30')"]),
        (float("nan"), 50, ["temperature_c: not a finite number (nan)"]),
        (True, 50, ["temperature_c: not a finite number (True)"]),
        (None, None, ["temperature_c: missing", "relative_humidity_pct: missing"]),
    ],
)
def test_check_values(temperature, humidity, expected):
    assert om.check_values(temperature, humidity) == expected


# ---------- structural errors ----------

def test_rejects_api_error_body():
    with pytest.raises(om.OpenMeteoError, match="End-date"):
        om.parse_hourly({"error": True, "reason": "End-date must be larger"}, MINA, RETRIEVED, "era5_land")


def test_rejects_non_utc_offset():
    with pytest.raises(om.OpenMeteoError, match="utc_offset_seconds"):
        om.parse_hourly(small_body(utc_offset_seconds=10800), MINA, RETRIEVED, "era5_land")


def test_rejects_unexpected_unit():
    body = small_body()
    body["hourly_units"]["temperature_2m"] = "°F"
    with pytest.raises(om.OpenMeteoError, match="unit"):
        om.parse_hourly(body, MINA, RETRIEVED, "era5_land")


def test_rejects_missing_variable():
    body = small_body()
    del body["hourly"]["relative_humidity_2m"]
    with pytest.raises(om.OpenMeteoError, match="relative_humidity_2m"):
        om.parse_hourly(body, MINA, RETRIEVED, "era5_land")


def test_rejects_arrays_of_different_length():
    body = small_body()
    body["hourly"]["temperature_2m"] = [27.8]
    with pytest.raises(om.OpenMeteoError, match="different lengths"):
        om.parse_hourly(body, MINA, RETRIEVED, "era5_land")


def test_rejects_missing_hourly_block():
    body = small_body()
    del body["hourly"]
    with pytest.raises(om.OpenMeteoError, match="hourly"):
        om.parse_hourly(body, MINA, RETRIEVED, "era5_land")


def test_rejects_bad_timestamp():
    body = small_body()
    body["hourly"]["time"][0] = "not-a-time"
    with pytest.raises(om.OpenMeteoError, match="timestamp"):
        om.parse_hourly(body, MINA, RETRIEVED, "era5_land")


# ---------- quality summary ----------

def test_quality_summary_on_all_samples():
    records = []
    for site in ("mina", "muzdalifah", "arafat"):
        records += om.parse_hourly(load_sample(site)["response"], LOCATIONS[site], RETRIEVED, SAMPLE_MODEL)
    summary = om.quality_summary(records)
    assert summary["sources"] == ["open-meteo-historical"]
    assert summary["records_received"] == 144
    assert summary["records_valid"] == 144
    assert summary["missing_values"] == {"temperature_c": 0, "relative_humidity_pct": 0}
    assert summary["invalid_values"] == {"temperature_c": 0, "relative_humidity_pct": 0}
    assert summary["duplicate_timestamps"] == 0
    assert summary["first_timestamp_utc"] == "2024-06-01T00:00:00+00:00"
    assert summary["last_timestamp_utc"] == "2024-06-02T23:00:00+00:00"
    assert summary["retrieved_at_utc"] == [RETRIEVED.isoformat()]
    assert summary["records_per_location"] == {
        "mina": {"received": 48, "valid": 48},
        "muzdalifah": {"received": 48, "valid": 48},
        "arafat": {"received": 48, "valid": 48},
    }


def test_quality_summary_counts_missing_invalid_and_duplicates():
    body = small_body()
    body["hourly"]["time"] = ["2024-06-01T00:00", "2024-06-01T01:00", "2024-06-01T01:00"]
    body["hourly"]["temperature_2m"] = [27.8, None, 30.0]
    body["hourly"]["relative_humidity_2m"] = [42, 41, 120]
    summary = om.quality_summary(om.parse_hourly(body, MINA, RETRIEVED, "era5_land"))
    assert summary["records_received"] == 3
    assert summary["records_valid"] == 1
    assert summary["records_with_issues"] == 2
    assert summary["missing_values"] == {"temperature_c": 1, "relative_humidity_pct": 0}
    assert summary["invalid_values"] == {"temperature_c": 0, "relative_humidity_pct": 1}
    assert summary["duplicate_timestamps"] == 1
    assert summary["records_per_location"] == {"mina": {"received": 3, "valid": 1}}


# ---------- HTTP behaviour (fake session, no network) ----------

class FakeResponse:
    def __init__(self, status_code, body):
        self.status_code = status_code
        self._body = body
        self.url = "https://archive-api.open-meteo.com/v1/archive?fake"
        self.text = json.dumps(body)

    def json(self):
        return self._body


class FakeSession:
    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.calls = 0

    def get(self, url, params=None, timeout=None):
        self.calls += 1
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def no_sleep(_seconds):
    pass


def test_fetch_returns_body_on_success():
    session = FakeSession([FakeResponse(200, small_body())])
    result = om.fetch({}, session=session, sleep=no_sleep)
    assert result["status_code"] == 200
    assert result["body"]["hourly"]["time"][0] == "2024-06-01T00:00"
    assert session.calls == 1


def test_fetch_does_not_retry_client_error():
    session = FakeSession([FakeResponse(400, {"error": True, "reason": "bad request"})])
    with pytest.raises(om.OpenMeteoError, match="HTTP 400: bad request"):
        om.fetch({}, session=session, sleep=no_sleep)
    assert session.calls == 1


def test_fetch_retries_rate_limit_then_succeeds():
    session = FakeSession([FakeResponse(429, {"reason": "too many"}), FakeResponse(200, small_body())])
    assert om.fetch({}, session=session, sleep=no_sleep)["status_code"] == 200
    assert session.calls == 2


def test_fetch_retries_server_error_then_succeeds():
    session = FakeSession([FakeResponse(503, {"reason": "busy"}), FakeResponse(200, small_body())])
    assert om.fetch({}, session=session, sleep=no_sleep)["status_code"] == 200
    assert session.calls == 2


def test_fetch_retries_network_error_and_gives_up():
    waits = []
    session = FakeSession([requests.ConnectionError("down")] * 3)
    with pytest.raises(om.OpenMeteoError, match="failed after 3 attempts"):
        om.fetch({}, session=session, sleep=waits.append, max_attempts=3, backoff_seconds=2.0)
    assert session.calls == 3
    assert waits == [2.0, 4.0]


def test_fetch_rejects_invalid_json():
    class BadJson(FakeResponse):
        def json(self):
            raise ValueError("no json")

    session = FakeSession([BadJson(200, {})])
    with pytest.raises(om.OpenMeteoError, match="not valid JSON"):
        om.fetch({}, session=session, sleep=no_sleep)


def test_network_guard_blocks_real_calls():
    with pytest.raises(AssertionError, match="real network"):
        requests.get("https://archive-api.open-meteo.com/v1/archive")


# ---------- saving ----------

def test_save_raw_keeps_response_unchanged(tmp_path, sample_body):
    params = om.build_params(MINA, date(2024, 6, 1), date(2024, 6, 2), SAMPLE_MODEL)
    result = {"url": "https://example.invalid", "status_code": 200, "body": copy.deepcopy(sample_body)}
    path = om.save_raw(tmp_path, MINA, params, result, RETRIEVED, purpose="unit test")
    assert path.name == "open_meteo_historical_best_match_mina_2024-06-01_2024-06-02.json"
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["response"] == sample_body
    assert saved["metadata"]["purpose"] == "unit test"
    assert saved["metadata"]["model"] == "best_match"
    assert saved["metadata"]["grid_cell"]["model"] == "best_match"
    assert saved["metadata"]["retrieved_at_utc"] == RETRIEVED.isoformat()
    assert saved["metadata"]["request_params"] == params
    assert saved["metadata"]["grid_cell"]["distance_requested_to_grid_cell_km"] == pytest.approx(3.89, abs=0.01)
