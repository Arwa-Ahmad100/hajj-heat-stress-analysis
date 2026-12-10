"""Validate cleaned historical weather records (Member 3, Stage 3).

Status: WRITTEN, tested by tests/test_transformations.py (offline).

Input:  the DataFrame returned by src.processing.cleaning.clean_weather_frame.
Output: a validated DataFrame and a ValidationReport. The DataFrame is checked against the
        Pandera schema VALIDATED_WEATHER_SCHEMA (src/processing/schemas.py) before it is returned.

Two kinds of problems, handled differently (docs/data_quality.md):

1. Value problems -> the row is KEPT, flagged (is_valid = False) and the reason is added to
   quality_issues. THI is not calculated for it. Nothing is changed or filled.
     - relative_humidity_pct outside 0-100 %.
     - temperature_c outside the observed world range (see TEMPERATURE_RANGE_C below).

2. Structural problems -> the row is REJECTED (removed and counted), because it cannot be
   stored correctly. src/database/loaders.py (Member 2) would refuse these rows too.
     - data_type is not "historical" (forecasts go to forecast_revisions).
     - location_key is not one of the three documented sites.
     - hajj_season or dhu_al_hijjah_day disagrees with the date of timestamp_utc.
     - timestamp_riyadh is not the same instant as timestamp_utc.

Hijri / Gregorian alignment:
    The Hajj season and the Dhu al-Hijjah day of every hour are recomputed from timestamp_utc
    with src/ingestion/hajj_seasons.py (dates verified against Supreme Court announcements and
    the Umm al-Qura calendar, docs/model_selection.md). The local day is taken in Asia/Riyadh.
    Hours outside a documented season get no season (empty), never a guessed one.

Temperature range source:
    World Meteorological Organization, World Weather and Climate Extremes Archive,
    "Records of Weather and Climate Extremes" table (as of 31 July 2025):
        highest temperature  56.7 C, Furnace Creek (Greenland Ranch), USA, 10 July 1913
        lowest temperature  -89.2 C, Vostok, Antarctica, 21 July 1983
    https://public.wmo.int/sites/default/files/2025-07/Table_Records_25Jul2025.pdf
    A value outside this range has never been observed anywhere on Earth, so it is treated as
    an error. This is a plausibility check only. It is NOT a heat-risk threshold.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

from src.ingestion import hajj_seasons
from src.ingestion.locations import LOCATIONS

HUMIDITY_RANGE_PCT = (0.0, 100.0)
TEMPERATURE_RANGE_C = (-89.2, 56.7)  # WMO world records, see module docstring
TEMPERATURE_RANGE_SOURCE = "https://public.wmo.int/sites/default/files/2025-07/Table_Records_25Jul2025.pdf"

HISTORICAL = "historical"


class ValidationError(ValueError):
    """The input cannot be validated at all (for example, a required column is missing)."""


@dataclass
class ValidationReport:
    rows_in: int = 0
    rows_out: int = 0
    rows_valid: int = 0
    flagged_humidity_out_of_range: int = 0
    flagged_temperature_out_of_range: int = 0
    rejected: Dict[str, int] = field(default_factory=dict)
    rejected_examples: List[str] = field(default_factory=list)
    temperature_range_c: Tuple[float, float] = TEMPERATURE_RANGE_C
    temperature_range_source: str = TEMPERATURE_RANGE_SOURCE

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


# ---------------------------------------------------------------- Hijri / Gregorian


def season_for(timestamp_utc: pd.Timestamp) -> Tuple[Optional[str], Optional[int]]:
    """(season key, Dhu al-Hijjah day) for an hour inside a documented season, else (None, None)."""
    moment = timestamp_utc.to_pydatetime()
    for season in hajj_seasons.SEASONS.values():
        start, end = hajj_seasons.season_window_utc(season)
        if start <= moment < end:
            local_day = moment.astimezone(hajj_seasons.LOCAL_TZ).date()
            return season.key, hajj_seasons.dhu_al_hijjah_day(season, local_day)
    return None, None


def _given(value: Any) -> Optional[str]:
    """Text of a CSV cell, or None when it is empty."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    text = str(value).strip()
    return text or None


# ---------------------------------------------------------------- validation


def validate_weather_frame(cleaned: pd.DataFrame) -> tuple[pd.DataFrame, ValidationReport]:
    """Return (validated DataFrame, report). The input DataFrame is not modified."""
    needed = ["location_key", "data_type", "timestamp_utc", "temperature_c",
              "relative_humidity_pct", "is_valid", "quality_issues"]
    missing = [c for c in needed if c not in cleaned.columns]
    if missing:
        raise ValidationError(f"input is missing columns: {missing} (run cleaning first)")

    report = ValidationReport(rows_in=len(cleaned))
    df = cleaned.copy()
    df["quality_issues"] = df["quality_issues"].map(list)  # own copy of every list
    reasons = pd.Series([None] * len(df), index=df.index, dtype=object)

    def reject(mask: pd.Series, reason: str) -> None:
        new = mask & reasons.isna()
        reasons[new] = reason

    # Structural checks
    reject(df["data_type"] != HISTORICAL, "data_type is not historical")
    reject(~df["location_key"].isin(LOCATIONS.keys()), "unknown location_key")

    computed = df["timestamp_utc"].map(season_for)
    computed_season = computed.map(lambda t: t[0])
    computed_day = computed.map(lambda t: t[1])

    if "hajj_season" in df.columns:
        given = df["hajj_season"].map(_given)
        bad = given.notna() & (given != computed_season)
        reject(bad, "hajj_season does not match timestamp_utc")
    if "dhu_al_hijjah_day" in df.columns:
        given = df["dhu_al_hijjah_day"].map(_given)
        bad = given.notna() & (given != computed_day.map(lambda d: None if d is None else str(int(d))))
        reject(bad, "dhu_al_hijjah_day does not match timestamp_utc")
    if "timestamp_riyadh" in df.columns:
        riyadh = pd.to_datetime(df["timestamp_riyadh"].map(_given), format="ISO8601", utc=True, errors="coerce")
        has_value = df["timestamp_riyadh"].map(_given).notna()
        reject(has_value & (riyadh != df["timestamp_utc"]), "timestamp_riyadh is not the same instant as timestamp_utc")

    rejected = reasons.notna()
    for reason, count in reasons[rejected].value_counts().items():
        report.rejected[reason] = int(count)
    report.rejected_examples = [
        f"{df.at[i, 'location_key']} {df.at[i, 'timestamp_utc']}: {reasons[i]}" for i in df.index[rejected][:3]
    ]
    df = df.loc[~rejected].copy()
    computed_season = computed_season[~rejected]
    computed_day = computed_day[~rejected]

    # Hijri / Gregorian columns, derived from timestamp_utc (consistent for every row now)
    df["hajj_season"] = computed_season.astype(object)
    df["dhu_al_hijjah_day"] = computed_day.map(lambda d: None if d is None else int(d)).astype(object)
    df["timestamp_riyadh"] = df["timestamp_utc"].dt.tz_convert(hajj_seasons.LOCAL_TIMEZONE_NAME)

    # Value checks: flag, keep, never change the value
    low, high = HUMIDITY_RANGE_PCT
    rh = df["relative_humidity_pct"]
    bad_rh = rh.notna() & ((rh < low) | (rh > high))
    for idx in df.index[bad_rh]:
        issue = f"relative_humidity_pct: outside 0-100 ({rh[idx]:g})"
        if not any(i.startswith("relative_humidity_pct: outside") for i in df.at[idx, "quality_issues"]):
            df.at[idx, "quality_issues"] = df.at[idx, "quality_issues"] + [issue]
    report.flagged_humidity_out_of_range = int(bad_rh.sum())

    low, high = TEMPERATURE_RANGE_C
    ta = df["temperature_c"]
    bad_ta = ta.notna() & ((ta < low) | (ta > high))
    for idx in df.index[bad_ta]:
        issue = f"temperature_c: outside WMO world record range ({ta[idx]:g})"
        if issue not in df.at[idx, "quality_issues"]:
            df.at[idx, "quality_issues"] = df.at[idx, "quality_issues"] + [issue]
    report.flagged_temperature_out_of_range = int(bad_ta.sum())

    df.loc[bad_rh | bad_ta, "is_valid"] = False
    df["is_valid"] = df["is_valid"].astype(bool)

    df = df.reset_index(drop=True)
    report.rows_out = len(df)
    report.rows_valid = int(df["is_valid"].sum())

    # Contract check before anything is loaded (src/processing/schemas.py, Pandera).
    from src.processing.schemas import check_validated_weather

    check_validated_weather(df)
    return df, report
