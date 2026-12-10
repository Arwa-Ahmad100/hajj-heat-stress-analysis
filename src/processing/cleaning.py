"""Clean historical hourly weather records with pandas (Member 3, Stage 3).

Status: WRITTEN, tested by tests/test_transformations.py (offline).

Input:  season CSVs written by src.ingestion.open_meteo_historical and src.ingestion.nasa_power
        (columns in docs/data_contract.md sections 3b and 9). The collectors already flatten the
        nested API JSON into one row per site, model and hour; this module turns those rows into
        one typed pandas table.
Output: a cleaned DataFrame and a CleaningReport with every count, so nothing changes silently.

What cleaning does:
    1. Reads one or more CSVs into one DataFrame (all text first, so no value is guessed).
    2. Normalises text keys (strip spaces, lower case) for location_key, source, model, data_type.
    3. Parses timestamp_utc and retrieved_at_utc to timezone-aware UTC.
       A timestamp without an explicit offset, or one that cannot be parsed, is REJECTED
       (removed and counted): its hour is ambiguous (docs/data_quality.md, "Timestamps").
    4. Converts temperature_c and relative_humidity_pct to numbers.
       - Empty cell  -> missing (NaN). Kept, never filled.
       - Non-numeric -> missing, and the row is flagged "wrong type".
    5. Flags every row with a missing value: is_valid = False and a quality issue.
       Missing values are NOT filled (CLAUDE.md section 5). THI is later calculated only where
       is_valid is True, so a missing value simply produces no THI for that hour.
    6. Removes duplicates on the natural key (location_key, source, model, timestamp_utc):
       - identical rows: one copy is kept;
       - rows with different values: the most recently collected one (latest retrieved_at_utc)
         is kept, and the conflict is counted in the report.

What cleaning does NOT do (by design):
    - No value range checks (humidity 0-100, plausible temperature): see validation.py.
    - No database access: src/database (Member 2) loads the result with UPSERT.
    - No forecast records: they have valid_time_utc and go to forecast_revisions.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List

import pandas as pd

NATURAL_KEY = ["location_key", "source", "model", "timestamp_utc"]
TEXT_KEYS = ["location_key", "source", "model", "data_type"]
NUMERIC_VALUES = ["temperature_c", "relative_humidity_pct"]
OPTIONAL_NUMERIC = [
    "grid_cell_latitude",
    "grid_cell_longitude",
    "elevation_used_for_downscaling_m",
    "elevation_reported_m",
]
REQUIRED_COLUMNS = [
    "location_key", "source", "model", "data_type", "timestamp_utc",
    "temperature_c", "relative_humidity_pct", "is_valid", "quality_issues", "retrieved_at_utc",
]

# ISO 8601 ending in Z or +HH:MM / -HH:MM. Anything else has no explicit time zone.
_HAS_OFFSET = re.compile(r"(?:Z|[+-]\d{2}:\d{2})$")


class CleaningError(ValueError):
    """The input cannot be cleaned at all (for example, a required column is missing)."""


@dataclass
class CleaningReport:
    rows_in: int = 0
    rows_out: int = 0
    rejected_bad_timestamp: int = 0
    wrong_type_values: Dict[str, int] = field(default_factory=dict)
    missing_values: Dict[str, int] = field(default_factory=dict)
    exact_duplicates_removed: int = 0
    conflicting_duplicates_removed: int = 0
    rejected_examples: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


# ---------------------------------------------------------------- reading


def read_weather_csvs(paths: Iterable[Path]) -> pd.DataFrame:
    """Read season CSVs as text and stack them into one DataFrame.

    Everything is read as str (dtype=str, keep_default_na=False) so that pandas does not guess
    types; cleaning converts each column explicitly and counts what it could not convert.
    """
    frames = [pd.read_csv(Path(p), dtype=str, keep_default_na=False) for p in paths]
    if not frames:
        raise CleaningError("no input files given")
    return pd.concat(frames, ignore_index=True)


# ---------------------------------------------------------------- helpers


def _parse_utc(values: pd.Series) -> pd.Series:
    """Parse ISO 8601 strings that carry an offset; return UTC datetimes, NaT where not possible."""
    text = values.astype(str).str.strip()
    has_offset = text.str.contains(_HAS_OFFSET)
    parsed = pd.to_datetime(text.where(has_offset), format="ISO8601", utc=True, errors="coerce")
    return parsed


def _issues_to_list(value: Any) -> List[str]:
    """CSV cell 'a; b' -> ['a', 'b']; a list stays a list; empty -> []."""
    if isinstance(value, list):
        return list(value)
    if value is None or (isinstance(value, float) and pd.isna(value)) or str(value).strip() == "":
        return []
    return [part.strip() for part in str(value).split(";") if part.strip()]


def _to_bool(value: Any) -> bool:
    text = str(value).strip().lower()
    if text in ("true", "1"):
        return True
    if text in ("false", "0"):
        return False
    raise CleaningError(f"is_valid must be True or False, got {value!r}")


def _add_issue(issues: List[str], issue: str) -> List[str]:
    return issues if issue in issues else issues + [issue]


# ---------------------------------------------------------------- cleaning


def clean_weather_frame(raw: pd.DataFrame) -> tuple[pd.DataFrame, CleaningReport]:
    """Return (cleaned DataFrame, report). The input DataFrame is not modified."""
    missing_cols = [c for c in REQUIRED_COLUMNS if c not in raw.columns]
    if missing_cols:
        raise CleaningError(f"input is missing required columns: {missing_cols}")

    report = CleaningReport(rows_in=len(raw))
    df = raw.copy()

    # 2. Text keys
    for col in TEXT_KEYS:
        df[col] = df[col].astype(str).str.strip().str.lower()

    # 3. Timestamps: reject rows whose valid hour is unknown or ambiguous
    df["timestamp_utc"] = _parse_utc(df["timestamp_utc"])
    df["retrieved_at_utc"] = _parse_utc(df["retrieved_at_utc"])
    bad_time = df["timestamp_utc"].isna() | df["retrieved_at_utc"].isna()
    if bad_time.any():
        report.rejected_bad_timestamp = int(bad_time.sum())
        examples = raw.loc[bad_time, ["location_key", "timestamp_utc", "retrieved_at_utc"]].head(3)
        report.rejected_examples = [
            f"{r.location_key} timestamp_utc={r.timestamp_utc!r} retrieved_at_utc={r.retrieved_at_utc!r}"
            for r in examples.itertuples()
        ]
        df = df.loc[~bad_time].copy()

    # Flags from ingestion
    df["is_valid"] = df["is_valid"].map(_to_bool)
    df["quality_issues"] = df["quality_issues"].map(_issues_to_list)

    # 4 and 5. Measured values: convert, flag wrong types and missing values, never fill
    for col in NUMERIC_VALUES:
        text = df[col].astype(str).str.strip()
        empty = text.eq("") | text.str.lower().isin(["none", "nan", "null"])
        numbers = pd.to_numeric(text.where(~empty), errors="coerce")
        wrong_type = ~empty & numbers.isna()
        df[col] = numbers.astype("float64")

        report.wrong_type_values[col] = int(wrong_type.sum())
        report.missing_values[col] = int(df[col].isna().sum())

        for idx in df.index[wrong_type]:
            df.at[idx, "quality_issues"] = _add_issue(df.at[idx, "quality_issues"], f"{col}: wrong type")
        for idx in df.index[df[col].isna()]:
            df.at[idx, "quality_issues"] = _add_issue(df.at[idx, "quality_issues"], f"{col}: missing")
        df.loc[df[col].isna(), "is_valid"] = False

    for col in OPTIONAL_NUMERIC:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col].astype(str).str.strip(), errors="coerce")

    # 6. Duplicates on the natural key
    before = len(df)
    value_cols = [c for c in df.columns if c not in ("retrieved_at_utc", "quality_issues")]
    comparable = df[value_cols].astype(str).assign(_issues=df["quality_issues"].map("; ".join))
    exact = comparable.duplicated(keep="first")
    df = df.loc[~exact]
    report.exact_duplicates_removed = int(exact.sum())

    df = df.sort_values(NATURAL_KEY + ["retrieved_at_utc"])
    conflicting = df.duplicated(subset=NATURAL_KEY, keep="last")
    df = df.loc[~conflicting]
    report.conflicting_duplicates_removed = int(conflicting.sum())
    assert len(df) == before - report.exact_duplicates_removed - report.conflicting_duplicates_removed

    df = df.reset_index(drop=True)
    report.rows_out = len(df)
    return df, report


# ---------------------------------------------------------------- hand-over to the database loader


def to_records(df: pd.DataFrame) -> List[Dict[str, Any]]:
    """DataFrame -> list of dicts in the data-contract shape, for src/database (Member 2).

    NaN becomes None, so missing values are stored as SQL NULL and never as 'NaN'.
    Timestamps stay timezone-aware Python datetimes in UTC.
    """
    records = []
    for row in df.to_dict(orient="records"):
        clean: Dict[str, Any] = {}
        for key, value in row.items():
            if isinstance(value, pd.Timestamp):
                clean[key] = value.to_pydatetime()
            elif isinstance(value, float) and pd.isna(value):
                clean[key] = None
            elif value is pd.NaT:
                clean[key] = None
            else:
                clean[key] = value
        records.append(clean)
    return records
