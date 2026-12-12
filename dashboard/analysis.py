"""Calculations for the dashboard pages.

Pure pandas: no Streamlit and no database access. Inputs are the DataFrames from dashboard/queries.py.
THI is read from the database (heat_stress_results, latest_forecast_thi) and is never recalculated here.
Times are shown in Saudi Arabia time (DISPLAY_TIMEZONE).
"""

from typing import List, Optional, Tuple

import pandas as pd

from src.config import DISPLAY_TIMEZONE

SITE_ORDER = ("Mina", "Muzdalifah", "Arafat")
PEAK_COLUMNS = ["site", "peak_thi", "peak_time", "mean_thi", "hours_with_thi"]


def _to_riyadh(values: pd.Series) -> pd.Series:
    return pd.to_datetime(values, utc=True).dt.tz_convert(DISPLAY_TIMEZONE)


def _numeric(frame: pd.DataFrame, columns) -> pd.DataFrame:
    for column in columns:
        frame[column] = pd.to_numeric(frame[column], errors="coerce")
    return frame


def prepare_history(df: pd.DataFrame) -> pd.DataFrame:
    """Historical readings with Riyadh time, date, hour of day and numeric columns."""
    out = df.copy()
    out["site"] = out["location_name"]
    out["time"] = _to_riyadh(out["timestamp_utc"])
    out["date"] = out["time"].dt.date
    out["hour"] = out["time"].dt.hour
    out = _numeric(out, ["temperature_c", "relative_humidity_pct", "thi_value"])
    return out.sort_values(["site", "time"]).reset_index(drop=True)


def prepare_forecast(df: pd.DataFrame) -> pd.DataFrame:
    """Latest forecast revisions with Riyadh valid time, date and hour of day."""
    out = df.copy()
    out["site"] = out["location_name"]
    out["time"] = _to_riyadh(out["valid_time_utc"])
    out["date"] = out["time"].dt.date
    out["hour"] = out["time"].dt.hour
    out = _numeric(out, ["temperature_c", "relative_humidity_pct", "thi_value", "revision"])
    return out.sort_values(["site", "time"]).reset_index(drop=True)


def filter_dates(df: pd.DataFrame, start, end) -> pd.DataFrame:
    """Rows whose Riyadh date lies between start and end, both inclusive."""
    return df[(df["date"] >= start) & (df["date"] <= end)].copy()


def ordered_sites(df: pd.DataFrame) -> List[str]:
    """Sites present in df, in the project's site order."""
    present = set(df["site"].dropna().unique())
    return [site for site in SITE_ORDER if site in present]


def site_peaks(df: pd.DataFrame) -> pd.DataFrame:
    """Peak THI per site with the Riyadh time of its first occurrence. Rows without THI are ignored.

    Sorted by peak THI, highest first. Ties keep the order of SITE_ORDER.
    """
    valid = df.dropna(subset=["thi_value"])
    if valid.empty:
        return pd.DataFrame(columns=PEAK_COLUMNS)
    rows = []
    for site in ordered_sites(valid):
        group = valid[valid["site"] == site]
        peak = group.loc[group["thi_value"].idxmax()]
        rows.append({
            "site": site,
            "peak_thi": float(peak["thi_value"]),
            "peak_time": peak["time"],
            "mean_thi": float(group["thi_value"].mean()),
            "hours_with_thi": int(len(group)),
        })
    peaks = pd.DataFrame(rows, columns=PEAK_COLUMNS)
    order = {site: index for index, site in enumerate(SITE_ORDER)}
    peaks["_order"] = peaks["site"].map(order)
    return peaks.sort_values(["peak_thi", "_order"], ascending=[False, True]).drop(columns="_order").reset_index(drop=True)


def top_sites(peaks: pd.DataFrame) -> List[str]:
    """Sites that share the highest peak THI (rounded to 3 decimals). One name unless there is a tie."""
    if peaks.empty:
        return []
    top_value = round(float(peaks.iloc[0]["peak_thi"]), 3)
    return peaks[peaks["peak_thi"].round(3) == top_value]["site"].tolist()


def hour_profile(df: pd.DataFrame) -> pd.DataFrame:
    """Mean THI for each site and hour of day (Saudi time)."""
    valid = df.dropna(subset=["thi_value"])
    if valid.empty:
        return pd.DataFrame(columns=["site", "hour", "mean_thi"])
    profile = valid.groupby(["site", "hour"], as_index=False)["thi_value"].mean()
    return profile.rename(columns={"thi_value": "mean_thi"})


def thi_heatmap(df: pd.DataFrame) -> pd.DataFrame:
    """Mean THI by date (rows) and hour of day (columns 0 to 23) for one site."""
    valid = df.dropna(subset=["thi_value"])
    matrix = valid.pivot_table(index="date", columns="hour", values="thi_value", aggfunc="mean")
    return matrix.reindex(columns=range(24))


def peak_hour_of_day(profile: pd.DataFrame) -> Optional[Tuple[int, float, int]]:
    """Hour of day with the highest mean THI across the sites in profile: (hour, mean THI, sites counted)."""
    if profile.empty:
        return None
    hourly = profile.groupby("hour")["mean_thi"].mean()
    hour = int(hourly.idxmax())
    return hour, float(hourly.max()), int(profile["site"].nunique())


def temperature_humidity_range(df: pd.DataFrame) -> dict:
    """Minimum and maximum temperature and humidity for context. Empty values are None."""
    def bounds(column):
        series = df[column].dropna()
        if series.empty:
            return None, None
        return float(series.min()), float(series.max())

    t_min, t_max = bounds("temperature_c")
    h_min, h_max = bounds("relative_humidity_pct")
    return {"temperature_min": t_min, "temperature_max": t_max, "humidity_min": h_min, "humidity_max": h_max}


def identical_series_pairs(df: pd.DataFrame) -> List[Tuple[str, str]]:
    """Pairs of sites whose hourly temperature and humidity are identical (they share one model grid cell)."""
    pairs = []
    sites = ordered_sites(df)
    series = {}
    for site in sites:
        group = df[df["site"] == site].sort_values("time")
        series[site] = list(zip(group["time"], group["temperature_c"], group["relative_humidity_pct"]))
    for index, first in enumerate(sites):
        for second in sites[index + 1:]:
            if series[first] and series[first] == series[second]:
                pairs.append((first, second))
    return pairs


def threshold_hours(df: pd.DataFrame, threshold: float) -> pd.DataFrame:
    """Hours at or above a user-set analytical threshold, per site. Not a validated warning level."""
    valid = df.dropna(subset=["thi_value"])
    rows = []
    for site in ordered_sites(valid):
        group = valid[valid["site"] == site]
        at_or_above = int((group["thi_value"] >= threshold).sum())
        rows.append({
            "site": site,
            "hours_at_or_above": at_or_above,
            "hours_with_thi": int(len(group)),
            "share_of_hours": at_or_above / len(group) if len(group) else None,
        })
    return pd.DataFrame(rows, columns=["site", "hours_at_or_above", "hours_with_thi", "share_of_hours"])


def insight_lines(peaks: pd.DataFrame, profile: pd.DataFrame) -> List[str]:
    """Plain-language findings computed from the same numbers the page shows."""
    if peaks.empty:
        return ["No THI values are stored for the selected period."]
    lines = []
    top = peaks.iloc[0]
    tied = top_sites(peaks)
    if len(tied) > 1:
        lines.append(f"{' and '.join(tied)} share the highest peak THI of {top['peak_thi']:.2f} °C.")
    else:
        lines.append(
            f"{top['site']} has the highest peak THI in the period: {top['peak_thi']:.2f} °C "
            f"at {top['peak_time']:%d %b %Y, %H:%M} (Saudi time)."
        )
    if len(peaks) > 1:
        spread = float(peaks["peak_thi"].max() - peaks["peak_thi"].min())
        lines.append(f"The gap between the highest and lowest site peak is {spread:.2f} °C.")
    peak_hour = peak_hour_of_day(profile)
    if peak_hour is not None:
        hour, value, count = peak_hour
        scope = "the three sites" if count == 3 else f"the {count} sites shown"
        lines.append(
            f"Averaged across {scope}, THI is highest around {hour:02d}:00 Saudi time (mean {value:.2f} °C)."
        )
    return lines


def history_coverage(df: pd.DataFrame) -> dict:
    """Stored readings and the time span they cover, for the source notes."""
    if df.empty:
        return {"readings": 0, "with_thi": 0, "first": None, "last": None}
    return {
        "readings": int(len(df)),
        "with_thi": int(df["thi_value"].notna().sum()),
        "first": df["time"].min(),
        "last": df["time"].max(),
    }


def forecast_site_coverage(summary: pd.DataFrame) -> pd.DataFrame:
    """Per-site forecast coverage from stored revisions. Span is the stored range, not a promised horizon."""
    if summary.empty:
        return pd.DataFrame()
    out = summary.copy()
    first = _to_riyadh(out["first_valid_time_utc"])
    last = _to_riyadh(out["last_valid_time_utc"])
    out["span_hours"] = ((last - first).dt.total_seconds() // 3600 + 1).astype(int)
    out["continuous"] = out["span_hours"] == out["valid_hours"].astype(int)
    out["first_valid_riyadh"] = first
    out["last_valid_riyadh"] = last
    out["last_collected_riyadh"] = _to_riyadh(out["last_collected_at_utc"])
    out["site"] = out["location_name"]
    return out


def top_forecast_hours(df: pd.DataFrame, count: int = 10) -> pd.DataFrame:
    """The forecast hours with the highest THI across sites."""
    valid = df.dropna(subset=["thi_value"])
    columns = ["site", "time", "thi_value", "temperature_c", "relative_humidity_pct", "revision"]
    return valid.nlargest(count, "thi_value")[columns].reset_index(drop=True)


def hours_since(timestamp, now) -> Optional[float]:
    """Hours between a stored timestamp and now (both timezone-aware). None when no timestamp is stored."""
    if timestamp is None or pd.isna(timestamp):
        return None
    return (pd.Timestamp(now) - pd.Timestamp(timestamp)).total_seconds() / 3600
