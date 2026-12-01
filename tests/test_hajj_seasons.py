"""Tests for Hajj season windows, model separation, all-null rejection, and season collection.

No test uses the internet. API responses here are small synthetic bodies built in the test;
they check the code's logic only and are never used as results.
"""

import csv
import json
from datetime import date, datetime, timedelta, timezone

import pytest
import requests

from src.ingestion import hajj_seasons as hs
from src.ingestion import open_meteo_historical as om
from src.ingestion.locations import LOCATIONS

UTC = timezone.utc
RETRIEVED = datetime(2026, 12, 1, 7, 0, tzinfo=UTC)
MINA = LOCATIONS["mina"]


@pytest.fixture(autouse=True)
def block_network(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("a test tried to use the real network")

    monkeypatch.setattr(requests.Session, "request", refuse)


def synthetic_body(start_date, end_date, lat=21.4, lon=39.9, temperature=30.0, humidity=40):
    """API-shaped body with one value per UTC hour for whole UTC dates [start_date, end_date]."""
    times, temps, hums = [], [], []
    t = datetime.combine(start_date, datetime.min.time())
    while t.date() <= end_date:
        times.append(t.strftime("%Y-%m-%dT%H:%M"))
        temps.append(temperature)
        hums.append(humidity)
        t += timedelta(hours=1)
    return {
        "latitude": lat, "longitude": lon, "utc_offset_seconds": 0, "elevation": 350.0,
        "hourly_units": {"time": "iso8601", "temperature_2m": "°C", "relative_humidity_2m": "%"},
        "hourly": {"time": times, "temperature_2m": temps, "relative_humidity_2m": hums},
    }


# ---------- season definitions ----------

@pytest.mark.parametrize(
    "key, start, arafah, end",
    [
        ("1444", date(2023, 6, 26), date(2023, 6, 27), date(2023, 7, 1)),
        ("1445", date(2024, 6, 14), date(2024, 6, 15), date(2024, 6, 19)),
        ("1446", date(2025, 6, 4), date(2025, 6, 5), date(2025, 6, 9)),
    ],
)
def test_seasons_match_documented_dates(key, start, arafah, end):
    season = hs.SEASONS[key]
    assert (season.local_start, season.day_of_arafah, season.local_end) == (start, arafah, end)
    # 8, 9 and 13 Dhu al-Hijjah by day count from the announced first day.
    assert hs.dhu_al_hijjah_day(season, season.local_start) == 8
    assert hs.dhu_al_hijjah_day(season, season.day_of_arafah) == 9
    assert hs.dhu_al_hijjah_day(season, season.local_end) == 13
    assert season.announcement_source.startswith("https://")


# ---------- Asia/Riyadh to UTC ----------

def test_local_midnight_in_riyadh_is_21_utc_previous_day():
    start_utc, end_utc = hs.local_window_utc(date(2025, 6, 4), date(2025, 6, 9))
    assert start_utc == datetime(2025, 6, 3, 21, 0, tzinfo=UTC)
    assert end_utc == datetime(2025, 6, 9, 21, 0, tzinfo=UTC)  # exclusive: local 2025-06-10 00:00


def test_window_bounds_are_timezone_aware_utc():
    start_utc, end_utc = hs.season_window_utc(hs.SEASONS["1444"])
    assert start_utc.tzinfo == UTC and end_utc.tzinfo == UTC
    assert start_utc.astimezone(hs.LOCAL_TZ).isoformat() == "2023-06-26T00:00:00+03:00"
    assert end_utc.astimezone(hs.LOCAL_TZ).isoformat() == "2023-07-02T00:00:00+03:00"


@pytest.mark.parametrize("key", ["1444", "1445", "1446"])
def test_every_season_is_144_hours(key):
    start_utc, end_utc = hs.season_window_utc(hs.SEASONS[key])
    assert hs.expected_hours(start_utc, end_utc) == 144


def test_api_date_range_covers_the_window():
    start_utc, end_utc = hs.season_window_utc(hs.SEASONS["1446"])
    assert hs.api_date_range(start_utc, end_utc) == (date(2025, 6, 3), date(2025, 6, 9))


def test_local_window_rejects_reversed_dates():
    with pytest.raises(ValueError):
        hs.local_window_utc(date(2025, 6, 9), date(2025, 6, 4))


# ---------- filtering and completeness ----------

def season_records(key="1446", model="era5_land", body_kwargs=None):
    season = hs.SEASONS[key]
    start_utc, end_utc = hs.season_window_utc(season)
    api_start, api_end = hs.api_date_range(start_utc, end_utc)
    body = synthetic_body(api_start, api_end, **(body_kwargs or {}))
    return om.parse_hourly(body, MINA, RETRIEVED, model), start_utc, end_utc


def test_filter_keeps_exactly_the_local_season_hours():
    records, start_utc, end_utc = season_records()
    assert len(records) == 168  # 7 UTC days returned by the API
    window = om.filter_window(records, start_utc, end_utc)
    assert len(window) == 144
    assert window[0]["timestamp_utc"] == datetime(2025, 6, 3, 21, 0, tzinfo=UTC)
    assert window[-1]["timestamp_utc"] == datetime(2025, 6, 9, 20, 0, tzinfo=UTC)
    assert om.missing_hours(window, start_utc, end_utc) == []


def test_missing_hours_are_reported_not_filled():
    records, start_utc, end_utc = season_records()
    window = om.filter_window(records, start_utc, end_utc)
    gap = datetime(2025, 6, 5, 9, 0, tzinfo=UTC)
    window = [r for r in window if r["timestamp_utc"] != gap]
    assert len(window) == 143
    assert om.missing_hours(window, start_utc, end_utc) == [gap]


def test_null_values_inside_window_are_kept_and_flagged():
    records, start_utc, end_utc = season_records()
    records[30]["temperature_c"] = None
    records[30]["quality_issues"] = om.check_values(None, records[30]["relative_humidity_pct"])
    records[30]["is_valid"] = False
    summary = om.quality_summary(om.filter_window(records, start_utc, end_utc))
    assert summary["records_received"] == 144
    assert summary["records_valid"] == 143
    assert summary["missing_values"]["temperature_c"] == 1


# ---------- all-null rejection ----------

def test_all_null_variable_is_rejected_even_with_http_200():
    body = synthetic_body(date(2016, 9, 10), date(2016, 9, 10))
    body["hourly"]["temperature_2m"] = [None] * 24
    with pytest.raises(om.OpenMeteoError, match="all 24 values of 'temperature_2m' are null"):
        om.parse_hourly(body, MINA, RETRIEVED, "ecmwf_ifs")


def test_all_null_humidity_is_rejected():
    body = synthetic_body(date(2016, 9, 10), date(2016, 9, 10))
    body["hourly"]["relative_humidity_2m"] = [None] * 24
    with pytest.raises(om.OpenMeteoError, match="relative_humidity_2m"):
        om.parse_hourly(body, MINA, RETRIEVED, "ecmwf_ifs")


def test_empty_response_is_rejected():
    body = synthetic_body(date(2016, 9, 10), date(2016, 9, 10))
    for key in body["hourly"]:
        body["hourly"][key] = []
    with pytest.raises(om.OpenMeteoError, match="no hours"):
        om.parse_hourly(body, MINA, RETRIEVED, "era5_land")


def test_partly_null_variable_is_not_rejected():
    body = synthetic_body(date(2025, 6, 3), date(2025, 6, 3))
    body["hourly"]["temperature_2m"][5] = None
    records = om.parse_hourly(body, MINA, RETRIEVED, "era5_land")
    assert sum(not r["is_valid"] for r in records) == 1


# ---------- model separation ----------

def test_records_carry_their_model():
    land, _, _ = season_records(model="era5_land")
    ifs, _, _ = season_records(model="ecmwf_ifs")
    assert {r["model"] for r in land} == {"era5_land"}
    assert {r["model"] for r in ifs} == {"ecmwf_ifs"}


def test_same_hour_from_two_models_is_not_a_duplicate():
    land, start_utc, end_utc = season_records(model="era5_land")
    ifs, _, _ = season_records(model="ecmwf_ifs")
    summary = om.quality_summary(om.filter_window(land + ifs, start_utc, end_utc))
    assert summary["models"] == ["ecmwf_ifs", "era5_land"]
    assert summary["duplicate_timestamps"] == 0
    assert summary["records_per_model_and_location"] == {
        "ecmwf_ifs": {"mina": {"received": 144, "valid": 144}},
        "era5_land": {"mina": {"received": 144, "valid": 144}},
    }


def test_raw_file_names_differ_by_model():
    a = om.raw_file_name("era5_land", "mina", "2025-06-03", "2025-06-09")
    b = om.raw_file_name("ecmwf_ifs", "mina", "2025-06-03", "2025-06-09")
    assert a != b and "era5_land" in a and "ecmwf_ifs" in b


# ---------- collect_season end to end (fake session) ----------

class FakeResponse:
    def __init__(self, body, url):
        self.status_code = 200
        self._body = body
        self.url = url
        self.text = json.dumps(body)

    def json(self):
        return self._body


class SeasonSession:
    """Returns a different synthetic grid cell per site; records every request."""

    def __init__(self, null_for=None):
        self.requests = []
        self.null_for = null_for

    def get(self, url, params=None, timeout=None):
        self.requests.append(dict(params))
        start = date.fromisoformat(params["start_date"])
        end = date.fromisoformat(params["end_date"])
        body = synthetic_body(start, end, lat=round(params["latitude"], 1), lon=round(params["longitude"], 1))
        if self.null_for and abs(params["latitude"] - LOCATIONS[self.null_for].latitude) < 1e-9:
            body["hourly"]["temperature_2m"] = [None] * len(body["hourly"]["time"])
        return FakeResponse(body, url + "?fake")


def test_collect_season_requests_the_right_range_and_keeps_144_hours(tmp_path):
    session = SeasonSession()
    run = om.collect_season(hs.SEASONS["1446"], ["mina", "muzdalifah", "arafat"], "era5_land", tmp_path, session=session)
    assert run["failures"] == {}
    assert {(p["start_date"], p["end_date"], p["models"], p["timezone"]) for p in session.requests} == {
        ("2025-06-03", "2025-06-09", "era5_land", "GMT")
    }
    for key in ("mina", "muzdalifah", "arafat"):
        site = run["sites"][key]
        assert site["hours_returned_by_api"] == 168
        assert site["hours_in_season_window"] == 144
        assert site["complete"] is True
        assert site["grid_cell"]["model"] == "era5_land"
    assert len(run["records"]) == 432
    assert run["season"]["window_start_utc"] == "2025-06-03T21:00:00+00:00"
    assert run["season"]["window_end_utc_exclusive"] == "2025-06-09T21:00:00+00:00"


def test_collect_season_saves_provenance(tmp_path):
    run = om.collect_season(hs.SEASONS["1445"], ["mina"], "era5_land", tmp_path, session=SeasonSession())
    saved = json.loads(open(run["sites"]["mina"]["raw_file"], encoding="utf-8").read())
    meta = saved["metadata"]
    assert meta["model"] == "era5_land"
    assert meta["request_params"]["models"] == "era5_land"
    assert meta["hajj_season"]["key"] == "1445"
    assert meta["hajj_season"]["local_timezone"] == "Asia/Riyadh"
    assert meta["hajj_season"]["date_source"] == "https://saudigazette.com.sa/article/643395"
    assert meta["hajj_season"]["expected_hours"] == 144
    assert meta["retrieved_at_utc"].endswith("+00:00")
    assert "grid_cell" in meta and meta["grid_cell"]["requested_latitude"] == MINA.latitude


def test_collect_season_reports_all_null_site_as_failure(tmp_path):
    run = om.collect_season(hs.SEASONS["1446"], ["mina", "arafat"], "ecmwf_ifs", tmp_path,
                            session=SeasonSession(null_for="arafat"))
    assert "arafat" in run["failures"] and "null" in run["failures"]["arafat"]
    assert "mina" in run["sites"]
    assert {r["location_key"] for r in run["records"]} == {"mina"}


def test_shared_grid_cells_are_detected():
    sites = {
        "mina": {"grid_cell": {"grid_cell_latitude": 21.4, "grid_cell_longitude": 39.9}},
        "muzdalifah": {"grid_cell": {"grid_cell_latitude": 21.4, "grid_cell_longitude": 39.9}},
        "arafat": {"grid_cell": {"grid_cell_latitude": 21.4, "grid_cell_longitude": 40.0}},
    }
    assert om.shared_grid_cells(sites) == [["mina", "muzdalifah"]]


def test_season_csv_has_explicit_utc_and_riyadh_timestamps(tmp_path):
    season = hs.SEASONS["1446"]
    run = om.collect_season(season, ["mina"], "era5_land", tmp_path, session=SeasonSession())
    path = om.write_season_csv(tmp_path / "out.csv", run["records"], season)
    rows = list(csv.DictReader(path.open(encoding="utf-8")))
    assert len(rows) == 144
    assert rows[0]["timestamp_utc"] == "2025-06-03T21:00:00+00:00"
    assert rows[0]["timestamp_riyadh"] == "2025-06-04T00:00:00+03:00"
    assert rows[0]["dhu_al_hijjah_day"] == "8"
    assert rows[-1]["timestamp_riyadh"] == "2025-06-09T23:00:00+03:00"
    assert rows[-1]["dhu_al_hijjah_day"] == "13"
    assert {r["model"] for r in rows} == {"era5_land"}
