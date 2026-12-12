"""Chart rules that protect the meaning of the data (no Streamlit needed)."""

import pandas as pd

from dashboard import charts


def _series(hours):
    base = pd.Timestamp("2026-06-01 00:00", tz="Asia/Riyadh")
    times = [base + pd.Timedelta(hours=h) for h in hours]
    return pd.DataFrame({
        "site": "Mina",
        "time": times,
        "thi_value": [30.0 + i for i, _ in enumerate(times)],
    })


def test_break_gaps_inserts_empty_point_for_missing_hour():
    frame = _series([0, 1, 2, 6, 7])  # hours 3 to 5 are missing
    broken = charts.break_gaps(frame)
    assert len(broken) == 6
    assert broken["thi_value"].isna().sum() == 1
    empty = broken[broken["thi_value"].isna()].iloc[0]
    assert empty["time"] == pd.Timestamp("2026-06-01 03:00", tz="Asia/Riyadh")


def test_break_gaps_leaves_continuous_series_unchanged():
    frame = _series([0, 1, 2, 3])
    broken = charts.break_gaps(frame)
    assert len(broken) == 4
    assert broken["thi_value"].notna().all()


def test_thi_trend_has_no_straight_line_across_missing_hours():
    frame = _series([0, 1, 2, 10, 11])  # hours 3 to 9 are missing: one gap
    fig = charts.thi_trend(frame, "test")
    trace = fig.data[0]
    assert trace.connectgaps is False
    y = list(trace.y)
    x = list(trace.x)
    assert len(y) == 6  # five readings plus one empty break point
    breaks = [i for i, v in enumerate(y) if pd.isna(v)]
    assert breaks == [3]
    assert pd.Timestamp(x[3]) == pd.Timestamp("2026-06-01 03:00")  # Plotly keeps the Saudi wall-clock time
