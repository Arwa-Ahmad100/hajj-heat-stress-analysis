"""Offline tests for the NASA POWER collector.

Bodies here are synthetic, shaped like the live response of 2026-12-01 (header, parameters,
properties.parameter with "YYYYMMDDHH" keys). The real samples in data/samples/ are parsed
in a separate test. No test uses the network.
"""

import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest
import requests

from src.ingestion import hajj_seasons as hs
from src.ingestion import nasa_power as np_
from src.ingestion.http_client import fetch_json
from src.ingestion.locations import LOCATIONS

UTC = timezone.utc
RETRIEVED = datetime(2026, 12, 1, 7, 30, tzinfo=UTC)
MINA = LOCATIONS["mina"]
SAMPLES = Path(__file__).resolve().parent.parent / "data" / "samples"


@pytest.fixture(autouse=True)
def block_network(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("a test tried to use the real network")

    monkeypatch.setattr(requests.Session, "request", refuse)


def body(start="2025060321", hours=4, temps=None, hums=None, time_standard="UTC", fill=-999.0):
    t0 = datetime.strptime(start, "%Y%m%d%H")
    keys = [(t0 + timedelta(hours=i)).strftime("%Y%m%d%H") for i in range(hours)]
    temps = temps if temps is not None else [25.0 + i for i in range(hours)]
    hums = hums if hums is not None else [40.0 - i for i in range(hours)]
    return {
        "type": "Feature",
        "geometry": {"type": "Point", "coordinates": [39.894, 21.413, 592.96]},
        "properties": {"parameter": {"T2M": dict(zip(keys, temps)), "RH2M": dict(zip(keys, hums))}},
        "header": {"title": "NASA/POWER Source Native Resolution Hourly Data",
                   "api": {"version": "v2.10.5", "name": "POWER Hourly API"},
                   "sources": ["MERRA2", "POWER"], "fill_value": fill, "time_standard": time_standard},
        "messages": [],
        "parameters": {"T2M": {"units": "C", "longname": "Temperature at 2 Meters"},
                       "RH2M": {"units": "%", "longname": "Relative Humidity at 2 Meters"}},
        "times": {},
    }


# ---------- request ----------

def test_build_params_always_requests_utc():
    params = np_.build_params(MINA, date(2025, 6, 3), date(2025, 6, 9))
    assert params == {"parameters": "T2M,RH2M", "community": "RE", "latitude": 21.413333, "longitude": 39.893889,
                      "start": "20250603", "end": "20250609", "format": "JSON", "time-standard": "UTC"}


def test_build_params_rejects_reversed_dates():
    with pytest.raises(ValueError):
        np_.build_params(MINA, date(2025, 6, 9), date(2025, 6, 3))


# ---------- parsing ----------

def test_parse_valid_body():
    records = np_.parse_power(body(), MINA, RETRIEVED)
    assert len(records) == 4
    r = records[0]
    assert r["timestamp_utc"] == datetime(2025, 6, 3, 21, tzinfo=UTC)
    assert (r["source"], r["model"], r["data_type"]) == ("nasa-power", "merra2", "historical")
    assert r["temperature_c"] == 25.0 and r["relative_humidity_pct"] == 40.0 and r["is_valid"]
    assert r["elevation_reported_m"] == 592.96
    assert (r["grid_cell_latitude"], r["grid_cell_longitude"]) == (21.5, 40.0)


def test_lst_response_is_rejected():
    with pytest.raises(np_.PowerError, match="time_standard is 'LST'"):
        np_.parse_power(body(time_standard="LST"), MINA, RETRIEVED)


def test_error_response_is_rejected():
    error = {"header": "The POWER Hourly API failed", "messages": ["One of your parameters is incorrect: T2MXX."]}
    with pytest.raises(np_.PowerError, match="no data"):
        np_.parse_power(error, MINA, RETRIEVED)


def test_wrong_unit_is_rejected():
    b = body()
    b["parameters"]["T2M"]["units"] = "K"
    with pytest.raises(np_.PowerError, match="unit for T2M"):
        np_.parse_power(b, MINA, RETRIEVED)


def test_missing_parameter_is_rejected():
    b = body()
    del b["properties"]["parameter"]["RH2M"]
    with pytest.raises(np_.PowerError, match="RH2M missing"):
        np_.parse_power(b, MINA, RETRIEVED)


def test_fill_values_become_none_and_are_flagged():
    records = np_.parse_power(body(temps=[25.0, -999.0, 27.0, 28.0], hums=[40.0, 39.0, -999.0, 37.0]), MINA, RETRIEVED)
    assert records[1]["temperature_c"] is None and records[1]["quality_issues"] == ["temperature_c: fill value -999.0"]
    assert records[2]["relative_humidity_pct"] is None
    assert [r["is_valid"] for r in records] == [True, False, False, True]
    s = np_.quality_summary(records)
    assert s["fill_values"] == {"temperature_c": 1, "relative_humidity_pct": 1}
    assert s["missing_values"] == {"temperature_c": 1, "relative_humidity_pct": 1}


def test_all_fill_values_are_rejected():
    # live: dates newer than the data latency return -999 for every hour
    with pytest.raises(np_.PowerError, match="all 4 values of T2M are the fill value"):
        np_.parse_power(body(temps=[-999.0] * 4), MINA, RETRIEVED)


def test_invalid_humidity_is_flagged():
    records = np_.parse_power(body(hums=[40.0, 100.4, -0.5, 50.0]), MINA, RETRIEVED)
    assert [r["is_valid"] for r in records] == [True, False, False, True]
    assert np_.quality_summary(records)["invalid_values"]["relative_humidity_pct"] == 2


def test_bad_timestamp_key_is_rejected():
    b = body()
    b["properties"]["parameter"]["T2M"]["2025060399"] = b["properties"]["parameter"]["T2M"].pop("2025060321")
    b["properties"]["parameter"]["RH2M"]["2025060399"] = b["properties"]["parameter"]["RH2M"].pop("2025060321")
    with pytest.raises(np_.PowerError, match="not a valid date and hour"):
        np_.parse_power(b, MINA, RETRIEVED)


def test_gap_in_hours_is_rejected():
    b = body(hours=4)
    for code in ("T2M", "RH2M"):
        b["properties"]["parameter"][code].pop("2025060322")
    with pytest.raises(np_.PowerError, match="consecutive"):
        np_.parse_power(b, MINA, RETRIEVED)


def test_different_timestamps_per_parameter_are_rejected():
    b = body()
    b["properties"]["parameter"]["RH2M"].pop("2025060400")
    with pytest.raises(np_.PowerError, match="different timestamps"):
        np_.parse_power(b, MINA, RETRIEVED)


def test_duplicate_timestamps_are_detected_from_raw_json():
    text = ('{"header":{"time_standard":"UTC","fill_value":-999},"parameters":{"T2M":{"units":"C"},'
            '"RH2M":{"units":"%"}},"properties":{"parameter":{"T2M":{"2025060321":25.0,"2025060321":26.0},'
            '"RH2M":{"2025060321":40.0}}}}')
    decoded = json.loads(text, object_pairs_hook=np_.detect_duplicate_keys)
    assert decoded["properties"]["parameter"]["T2M"]["__duplicate_keys__"] == ["2025060321"]
    with pytest.raises(np_.PowerError, match="duplicate timestamps in T2M"):
        np_.parse_power(decoded, MINA, RETRIEVED)


def test_naive_retrieval_time_is_rejected():
    with pytest.raises(ValueError):
        np_.parse_power(body(), MINA, datetime(2026, 12, 1))


# ---------- grid ----------

@pytest.mark.parametrize("site", ["mina", "muzdalifah", "arafat"])
def test_all_three_sites_map_to_one_merra2_cell(site):
    loc = LOCATIONS[site]
    assert np_.merra2_cell(loc.latitude, loc.longitude) == (21.5, 40.0)


@pytest.mark.parametrize("lat, lon, cell", [(21.2, 39.95, (21.0, 40.0)), (21.45, 39.6, (21.5, 39.375))])
def test_points_outside_the_cell_map_elsewhere(lat, lon, cell):
    # live: these points returned values different from the three sites
    assert np_.merra2_cell(lat, lon) == cell


# ---------- quality helpers ----------

def test_identical_series_detects_shared_cell():
    a = np_.parse_power(body(), MINA, RETRIEVED)
    b = np_.parse_power(body(), LOCATIONS["arafat"], RETRIEVED)
    c = np_.parse_power(body(temps=[30.0, 31.0, 32.0, 33.0]), LOCATIONS["muzdalifah"], RETRIEVED)
    assert np_.identical_series({"mina": a, "arafat": b, "muzdalifah": c}) == [["arafat", "mina"]]


# ---------- season collection with a fake session ----------

class FakeResponse:
    def __init__(self, payload, url):
        self.status_code, self._payload, self.url = 200, payload, url
        self.text = json.dumps(payload)

    def json(self):
        return self._payload


class FakeSession:
    def __init__(self, fill_site=None):
        self.calls = []
        self.fill_site = fill_site

    def get(self, url, params=None, timeout=None):
        self.calls.append(dict(params))
        start = datetime.strptime(params["start"] + "00", "%Y%m%d%H")
        end = datetime.strptime(params["end"] + "23", "%Y%m%d%H")
        hours = int((end - start).total_seconds() // 3600) + 1
        temps = [-999.0] * hours if params["latitude"] == LOCATIONS.get(self.fill_site, MINA).latitude \
            and self.fill_site else [30.0] * hours
        return FakeResponse(body(start=start.strftime("%Y%m%d%H"), hours=hours, temps=temps,
                                 hums=[35.0] * hours), url + "?fake")

    def close(self):
        pass


def test_collect_season_window_and_requests(tmp_path):
    session = FakeSession()
    run = np_.collect_season(hs.SEASONS["1446"], ["mina", "arafat"], tmp_path, session=session, sleep=lambda s: None)
    assert {(c["start"], c["end"], c["time-standard"]) for c in session.calls} == {("20250603", "20250609", "UTC")}
    for site in ("mina", "arafat"):
        info = run["sites"][site]
        assert info["hours_returned_by_api"] == 168 and info["hours_in_season_window"] == 144 and info["complete"]
    assert min(r["timestamp_utc"] for r in run["records"]) == datetime(2025, 6, 3, 21, tzinfo=UTC)
    assert max(r["timestamp_utc"] for r in run["records"]) == datetime(2025, 6, 9, 20, tzinfo=UTC)
    assert run["sites_with_identical_series"] == [["arafat", "mina"]]


def test_collect_season_saves_provenance(tmp_path):
    run = np_.collect_season(hs.SEASONS["1445"], ["mina"], tmp_path, session=FakeSession(), sleep=lambda s: None)
    saved = json.loads(Path(run["sites"]["mina"]["raw_file"]).read_text(encoding="utf-8"))
    meta = saved["metadata"]
    assert meta["time_standard"] == "UTC" and meta["fill_value"] == -999.0
    assert meta["request_params"]["time-standard"] == "UTC"
    assert meta["api_version"] == "v2.10.5" and meta["header_sources"] == ["MERRA2", "POWER"]
    assert meta["grid"]["grid_cell_inferred"] is True
    assert "POWER" in meta["attribution"] and "v2.10.5" in meta["data_reference"]
    assert meta["hajj_season"]["window_start_utc"] == "2024-06-13T21:00:00+00:00"


def test_collect_season_reports_all_fill_site_as_failure(tmp_path):
    run = np_.collect_season(hs.SEASONS["1446"], ["mina", "arafat"], tmp_path, session=FakeSession(fill_site="arafat"),
                             sleep=lambda s: None)
    assert "arafat" in run["failures"] and "fill value" in run["failures"]["arafat"]
    assert set(run["sites"]) == {"mina"}


def test_fetch_json_hook_is_used():
    class S:
        def get(self, url, params=None, timeout=None):
            r = FakeResponse({}, url)
            r.text = '{"a": 1, "a": 2}'
            return r

    assert fetch_json("u", {}, session=S(), object_pairs_hook=np_.detect_duplicate_keys)["body"] == {
        "a": 1, "__duplicate_keys__": ["a"]}


# ---------- real samples (collected live 2026-12-01) ----------

def real_samples():
    return sorted(SAMPLES.glob("nasa_power_*_utc_sample.json"))


@pytest.mark.skipif(not real_samples(), reason="real NASA POWER sample not collected yet")
def test_real_samples_parse():
    for path in real_samples():
        saved = json.loads(path.read_text(encoding="utf-8"))
        meta = saved["metadata"]
        records = np_.parse_power(saved["response"], LOCATIONS[meta["location_key"]],
                                  datetime.fromisoformat(meta["retrieved_at_utc"]))
        assert meta["time_standard"] == "UTC" and meta["http_status"] == 200
        assert len(records) == 168 and all(r["is_valid"] for r in records)
