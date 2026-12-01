"""Offline tests for src/processing/cross_source_comparison.py (synthetic records only)."""

import math
from datetime import datetime, timedelta, timezone

import pytest

from src.processing import cross_source_comparison as cmp

UTC = timezone.utc
T0 = datetime(2025, 6, 3, 21, tzinfo=UTC)


def recs(source, values, site="mina", start=T0, cell=("21.5", "40.0"), valid=None):
    out = []
    for i, (t, h) in enumerate(values):
        out.append({"location_key": site, "source": source, "model": "m", "timestamp_utc": start + timedelta(hours=i),
                    "temperature_c": t, "relative_humidity_pct": h,
                    "is_valid": True if valid is None else valid[i], "grid_cell": cell})
    return out


def test_error_stats_definitions():
    s = cmp.error_stats([1.0, -3.0])
    assert s == {"n": 2, "mean_bias": -1.0, "mae": 2.0, "rmse": round(math.sqrt(5.0), 2), "max_abs": 3.0}
    assert cmp.error_stats([])["mae"] is None


def test_differences_are_power_minus_era5_and_not_averaged():
    power = recs("nasa-power", [(30.0, 40.0), (32.0, 30.0)])
    era5 = recs("open-meteo-historical", [(29.0, 44.0), (31.0, 36.0)], cell=("21.4", "39.9"))
    res = cmp.compare_site(power, era5, "mina")
    t, h = res["temperature_c"], res["relative_humidity_pct"]
    assert (t["mean_nasa_power"], t["mean_era5_land"]) == (31.0, 30.0)
    assert (t["mean_bias"], t["mae"], t["rmse"]) == (1.0, 1.0, 1.0)
    assert (h["mean_bias"], h["max_abs"]) == (-5.0, 6.0)
    assert "mean_combined" not in t  # the two products are never merged into one series


def test_matching_and_unmatched_hours():
    power = recs("nasa-power", [(30.0, 40.0)] * 3)
    era5 = recs("open-meteo-historical", [(30.0, 40.0)] * 3, start=T0 + timedelta(hours=1))
    res = cmp.compare_site(power, era5, "mina")
    assert res["matched_hours"] == 2
    assert res["unmatched_hours_utc"]["only_nasa-power"] == [T0.isoformat()]
    assert res["unmatched_hours_utc"]["only_open-meteo-historical"] == [(T0 + timedelta(hours=3)).isoformat()]


def test_invalid_records_are_excluded_from_statistics():
    power = recs("nasa-power", [(30.0, 40.0), (None, 40.0)], valid=[True, False])
    era5 = recs("open-meteo-historical", [(28.0, 40.0), (28.0, 40.0)])
    res = cmp.compare_site(power, era5, "mina")
    assert res["valid_pairs"] == 1 and res["pairs_excluded_as_invalid"] == 1
    assert res["temperature_c"]["mean_bias"] == 2.0


def test_reference_rmse_is_context_only():
    power = recs("nasa-power", [(30.0, 40.0), (35.0, 40.0)])
    era5 = recs("open-meteo-historical", [(30.0, 40.0), (31.0, 40.0)], cell=("21.4", "39.9"))
    out = cmp.compare_season(power, era5)
    t = out["sites"]["mina"]["temperature_c"]
    assert t["hours_abs_diff_above_reference_rmse"] == 1 and t["max_abs"] == 4.0
    assert t["max_abs_at_utc"] == (T0 + timedelta(hours=1)).isoformat()
    flag = next(f for f in out["flags"] if "3.32" in f)
    assert "context only" in flag and "not a record-level limit" in flag
    # the record is not marked invalid because of the difference
    assert out["sites"]["mina"]["valid_pairs"] == 2


def test_shift_definition_and_direction():
    base = [(20.0 + i, 40.0) for i in range(6)]
    power = recs("nasa-power", base)
    era5 = recs("open-meteo-historical", base, start=T0 - timedelta(hours=1))  # ERA5(t) == POWER(t + 1 h)
    shifts = cmp.compare_site(power, era5, "mina")["temperature_c"]["shift_sensitivity"]
    assert set(shifts) == {"-1h", "+0h", "+1h"}
    assert shifts["+1h"]["mae"] == 0.0 and shifts["+1h"]["rmse"] == 0.0
    assert shifts["+0h"]["mae"] == 1.0 and shifts["+0h"]["mean_bias"] == -1.0
    assert shifts["-1h"]["mae"] == 2.0
    # the main statistics always use the published hours (shift 0)
    main = cmp.compare_site(power, era5, "mina")["temperature_c"]
    assert main["mae"] == shifts["+0h"]["mae"] and main["n"] == shifts["+0h"]["n"]


def test_shift_counts_only_existing_pairs():
    power = recs("nasa-power", [(30.0, 40.0)] * 4)
    era5 = recs("open-meteo-historical", [(30.0, 40.0)] * 4)
    shifts = cmp.compare_site(power, era5, "mina")["relative_humidity_pct"]["shift_sensitivity"]
    assert (shifts["-1h"]["n"], shifts["+0h"]["n"], shifts["+1h"]["n"]) == (3, 4, 3)


def test_shared_grid_cells_are_flagged_as_one_series():
    power = recs("nasa-power", [(30.0, 40.0)]) + recs("nasa-power", [(30.0, 40.0)], site="arafat")
    era5 = recs("open-meteo-historical", [(29.0, 40.0)], cell=("21.4", "39.9")) + \
        recs("open-meteo-historical", [(29.5, 40.0)], site="arafat", cell=("21.4", "40.0"))
    flags = cmp.compare_season(power, era5)["flags"]
    assert any("ONE series" in f and "not independent values per site" in f for f in flags)
    assert not any(f.startswith("ERA5-Land") for f in flags)


def test_non_utc_or_duplicate_input_is_rejected():
    local = recs("nasa-power", [(30.0, 40.0)], start=datetime(2025, 6, 4, tzinfo=timezone(timedelta(hours=3))))
    with pytest.raises(ValueError, match="not UTC"):
        cmp.compare_site(local, recs("open-meteo-historical", [(30.0, 40.0)]), "mina")
    dup = recs("nasa-power", [(30.0, 40.0)]) * 2
    with pytest.raises(ValueError, match="duplicate"):
        cmp.compare_site(dup, recs("open-meteo-historical", [(30.0, 40.0)]), "mina")


def test_percentile():
    assert cmp._percentile([1.0, 2.0, 3.0, 4.0, 5.0], 0.95) == 4.8
    assert cmp._percentile([], 0.95) is None
