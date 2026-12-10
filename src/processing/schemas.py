"""Pandera validation schemas for the processing stage (Member 3, Stage 3).

Status: WRITTEN. Tested by tests/test_schemas.py and, through validation.py and
calculate_thi.add_thi_column, by tests/test_transformations.py.

The rules in cleaning.py and validation.py decide what happens to each row (flag, keep or
reject). These schemas are the CONTRACT that the result must meet before it is loaded into
PostgreSQL. They do not change any value. If a later code change breaks a rule, the pipeline
stops with a report of every failing row and column instead of writing wrong data.

Schemas:
    VALIDATED_WEATHER_SCHEMA  output of validation.validate_weather_frame
    THI_SCHEMA                output of calculate_thi.add_thi_column

Rules checked:
    Columns        site, source, model and data type from the documented lists; UTC timestamps;
                   float64 measurements; boolean is_valid; list quality_issues.
    Uniqueness     one row per (location_key, source, model, timestamp_utc).
    Valid rows     temperature inside the WMO world record range, RH 0-100 %, no missing value.
    Flagged rows   every row with is_valid = False carries at least one quality issue.
    Hijri dates    hajj_season is a documented season; dhu_al_hijjah_day is 8-13; Riyadh time is
                   the same instant as UTC.
    THI            present exactly for valid rows, never for invalid ones.
"""

from __future__ import annotations

import pandas as pd

try:  # pandera >= 0.24 exposes the pandas API under pandera.pandas
    import pandera.pandas as pa
except ImportError:  # older pandera
    import pandera as pa

from src.ingestion import hajj_seasons
from src.ingestion.locations import LOCATIONS

NATURAL_KEY = ["location_key", "source", "model", "timestamp_utc"]
SITES = sorted(LOCATIONS)
HISTORICAL_SOURCES = {
    "open-meteo-historical": ["era5_land", "ecmwf_ifs"],
    "nasa-power": ["merra2"],
}
TEMPERATURE_RANGE_C = (-89.2, 56.7)  # WMO world records, see validation.py
HUMIDITY_RANGE_PCT = (0.0, 100.0)
SEASON_KEYS = sorted(hajj_seasons.SEASONS)
HAJJ_DAYS = range(8, 14)  # 8 to 13 Dhu al-Hijjah (hajj_seasons.py)


def _is_text(series: pd.Series) -> pd.Series:
    return series.map(lambda v: isinstance(v, str))


def _is_utc(series: pd.Series) -> bool:
    return isinstance(series.dtype, pd.DatetimeTZDtype) and str(series.dt.tz) == "UTC"


def _known_model(df: pd.DataFrame) -> pd.Series:
    return pd.Series(
        [m in HISTORICAL_SOURCES.get(s, []) for s, m in zip(df["source"], df["model"])],
        index=df.index,
    )


def _valid_rows_have_plausible_values(df: pd.DataFrame) -> pd.Series:
    lo_t, hi_t = TEMPERATURE_RANGE_C
    lo_h, hi_h = HUMIDITY_RANGE_PCT
    plausible = df["temperature_c"].between(lo_t, hi_t) & df["relative_humidity_pct"].between(lo_h, hi_h)
    return ~df["is_valid"] | plausible  # NaN is never "between", so a valid row cannot be missing


def _flagged_rows_say_why(df: pd.DataFrame) -> pd.Series:
    return df["is_valid"] | df["quality_issues"].map(len).gt(0)


def _riyadh_equals_utc(df: pd.DataFrame) -> pd.Series:
    return df["timestamp_riyadh"] == df["timestamp_utc"]


VALIDATED_WEATHER_SCHEMA = pa.DataFrameSchema(
    name="validated_weather",
    columns={
        "location_key": pa.Column(checks=[pa.Check(_is_text), pa.Check.isin(SITES)]),
        "source": pa.Column(checks=[pa.Check(_is_text), pa.Check.isin(sorted(HISTORICAL_SOURCES))]),
        "model": pa.Column(checks=pa.Check(_is_text)),
        "data_type": pa.Column(checks=pa.Check.isin(["historical"])),
        "timestamp_utc": pa.Column(checks=pa.Check(_is_utc, error="timestamp_utc must be timezone-aware UTC")),
        "timestamp_riyadh": pa.Column(),
        "retrieved_at_utc": pa.Column(checks=pa.Check(_is_utc, error="retrieved_at_utc must be timezone-aware UTC")),
        "temperature_c": pa.Column("float64", nullable=True),
        "relative_humidity_pct": pa.Column("float64", nullable=True),
        "is_valid": pa.Column(bool),
        "quality_issues": pa.Column(checks=pa.Check(lambda v: isinstance(v, list), element_wise=True)),
        "hajj_season": pa.Column(nullable=True, checks=pa.Check.isin(SEASON_KEYS)),
        "dhu_al_hijjah_day": pa.Column(nullable=True, checks=pa.Check(lambda d: d in HAJJ_DAYS, element_wise=True)),
    },
    checks=[
        pa.Check(_known_model, name="model_documented_for_source", error="model is not documented for this source"),
        pa.Check(_valid_rows_have_plausible_values, name="valid_rows_have_plausible_values",
                 error="a row marked valid has a missing or implausible temperature or humidity"),
        pa.Check(_flagged_rows_say_why, name="invalid_rows_have_a_quality_issue", error="a row marked invalid has no quality issue"),
        pa.Check(_riyadh_equals_utc, name="riyadh_time_equals_utc", error="timestamp_riyadh is not the same instant as timestamp_utc"),
    ],
    unique=NATURAL_KEY,
    strict=False,  # extra columns (grid cell, elevation) are allowed
    coerce=False,  # the schema checks; it never converts
)


THI_SCHEMA = pa.DataFrameSchema(
    name="weather_with_thi",
    columns={
        **VALIDATED_WEATHER_SCHEMA.columns,
        # THI = Ta - 0.55 (1 - 0.01 RH)(Ta - 14.5) lies between Ta and 14.5, so it stays
        # inside the same physical range as the temperature itself.
        "thi_c": pa.Column("float64", nullable=True, checks=pa.Check.in_range(*TEMPERATURE_RANGE_C)),
    },
    checks=[
        *VALIDATED_WEATHER_SCHEMA.checks,
        pa.Check(lambda df: df["thi_c"].notna() == df["is_valid"], name="thi_exactly_for_valid_rows",
                 error="THI must exist for every valid row and for no invalid row"),
    ],
    unique=NATURAL_KEY,
    strict=False,
    coerce=False,
)


def check_validated_weather(df: pd.DataFrame) -> pd.DataFrame:
    """Raise pandera.errors.SchemaErrors listing every failure; return df unchanged if it passes."""
    return VALIDATED_WEATHER_SCHEMA.validate(df, lazy=True)


def check_thi(df: pd.DataFrame) -> pd.DataFrame:
    return THI_SCHEMA.validate(df, lazy=True)
