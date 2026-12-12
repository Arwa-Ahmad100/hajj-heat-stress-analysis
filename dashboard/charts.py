"""Plotly figures for the dashboard pages. Each function returns a figure; no Streamlit calls here."""

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from dashboard.theme import ORANGE, PRIMARY_GREEN, SITE_COLORS, YELLOW, chart_layout, MUTED_TEXT
from dashboard import analysis

HEAT_SCALE = [[0.0, "#F6F8F5"], [0.5, YELLOW], [1.0, ORANGE]]


def _site_color(site: str) -> str:
    return SITE_COLORS.get(site, MUTED_TEXT)


def break_gaps(group, time_col: str = "time", value_col: str = "thi_value", step=pd.Timedelta(hours=1)):
    """Insert an empty point wherever consecutive rows are more than one step apart.

    Plotly joins neighbouring points with a straight line. An empty value at the start of a gap
    makes the line stop there, so a missing hour is shown as a visible break, not as a trend.
    """
    group = group.sort_values(time_col).reset_index(drop=True)
    if len(group) < 2:
        return group
    gap_before = group[time_col].diff() > step
    if not gap_before.any():
        return group
    rows = []
    for idx in range(len(group)):
        row = group.iloc[idx].to_dict()
        if idx > 0 and gap_before.iloc[idx]:
            previous = group.iloc[idx - 1].to_dict()
            rows.append(dict(previous, **{time_col: previous[time_col] + step, value_col: None}))
        rows.append(row)
    return pd.DataFrame(rows)


def thi_trend(df, title: str) -> go.Figure:
    """Hourly THI for each site over time (Saudi time). Missing hours are shown as breaks in the line."""
    fig = go.Figure()
    for site in analysis.ordered_sites(df):
        group = break_gaps(df[df["site"] == site])
        fig.add_trace(go.Scatter(
            x=group["time"], y=group["thi_value"], mode="lines", name=site,
            line=dict(color=_site_color(site), width=2),
            connectgaps=False,
            hovertemplate="%{x|%d %b %Y %H:%M}<br>THI %{y:.2f} °C<extra>" + site + "</extra>",
        ))
    fig.update_layout(**chart_layout(title, "Time (Saudi Arabia time)", "THI (°C)"))
    return fig


def hour_profile(profile, title: str) -> go.Figure:
    """Mean THI by hour of day for each site."""
    fig = go.Figure()
    for site in [s for s in analysis.SITE_ORDER if s in set(profile["site"])]:
        group = profile[profile["site"] == site].sort_values("hour")
        fig.add_trace(go.Scatter(
            x=group["hour"], y=group["mean_thi"], mode="lines+markers", name=site,
            line=dict(color=_site_color(site), width=2), marker=dict(size=5),
            hovertemplate="%{x:02d}:00<br>Mean THI %{y:.2f} °C<extra>" + site + "</extra>",
        ))
    layout = chart_layout(title, "Hour of day (Saudi time)", "Mean THI (°C)")
    layout["xaxis"]["tickmode"] = "array"
    layout["xaxis"]["tickvals"] = list(range(0, 24, 2))
    layout["xaxis"]["ticktext"] = [f"{hour:02d}:00" for hour in range(0, 24, 2)]
    fig.update_layout(**layout)
    return fig


def thi_heatmap(matrix, site: str) -> go.Figure:
    """Mean THI by date and hour of day for one site."""
    fig = go.Figure(go.Heatmap(
        z=matrix.values,
        x=list(range(24)),
        y=[str(day) for day in matrix.index],
        colorscale=HEAT_SCALE,
        colorbar=dict(title=dict(text="THI (°C)")),
        hovertemplate="%{y} %{x:02d}:00<br>THI %{z:.2f} °C<extra></extra>",
    ))
    layout = chart_layout(f"THI by date and hour of day: {site}", "Hour of day (Saudi time)", "Date")
    layout["legend"] = dict()
    layout["xaxis"]["tickmode"] = "array"
    layout["xaxis"]["tickvals"] = list(range(0, 24, 2))
    layout["xaxis"]["ticktext"] = [f"{hour:02d}:00" for hour in range(0, 24, 2)]
    layout["yaxis"]["autorange"] = "reversed"
    layout["xaxis"]["gridcolor"] = "#FFFFFF"
    layout["yaxis"]["gridcolor"] = "#FFFFFF"
    fig.update_layout(**layout)
    return fig


def temperature_humidity(df, site: str) -> go.Figure:
    """Temperature and relative humidity for one site, in two stacked panels with shared time."""
    group = df.sort_values("time")
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.12)
    fig.add_trace(go.Scatter(
        x=group["time"], y=group["temperature_c"], mode="lines", name="Temperature (°C)",
        line=dict(color=PRIMARY_GREEN, width=2),
        hovertemplate="%{x|%d %b %H:%M}<br>%{y:.1f} °C<extra>Temperature</extra>",
    ), row=1, col=1)
    fig.add_trace(go.Scatter(
        x=group["time"], y=group["relative_humidity_pct"], mode="lines", name="Relative humidity (%)",
        line=dict(color=ORANGE, width=2),
        hovertemplate="%{x|%d %b %H:%M}<br>%{y:.0f} %<extra>Humidity</extra>",
    ), row=2, col=1)
    layout = chart_layout(f"Temperature and relative humidity: {site}", "Time (Saudi Arabia time)", "")
    layout["yaxis"]["title"] = "Temperature (°C)"
    layout["yaxis2"] = dict(title="Relative humidity (%)", gridcolor="#EEF2EE", zeroline=False)
    layout["xaxis2"] = dict(title="Time (Saudi Arabia time)", gridcolor="#EEF2EE")
    fig.update_layout(**layout)
    return fig


def site_map(sites, selected: str) -> go.Figure:
    """Requested representative points on an open street map. The selected site is drawn larger."""
    colors = [_site_color(name) for name in sites["location_name"]]
    sizes = [22 if name == selected else 14 for name in sites["location_name"]]
    fig = go.Figure(go.Scattermap(
        lat=[float(value) for value in sites["latitude"]],
        lon=[float(value) for value in sites["longitude"]],
        mode="markers+text",
        text=sites["location_name"], textposition="top center",
        marker=dict(size=sizes, color=colors),
        hovertemplate="%{text}<br>%{lat:.5f}, %{lon:.5f}<extra></extra>",
    ))
    fig.update_layout(
        map=dict(style="open-street-map", center=dict(lat=21.37, lon=39.93), zoom=11.2),
        margin=dict(l=0, r=0, t=0, b=0),
        height=320,
        showlegend=False,
    )
    return fig


def forecast_trajectory(df, title: str) -> go.Figure:
    """Forecast THI for each site over the stored valid hours (Saudi time). Missing hours stay disconnected."""
    return thi_trend(df, title)


def peak_bars(peaks, title: str, y_title: str = "Peak THI (°C)") -> go.Figure:
    """Highest THI per site."""
    fig = go.Figure(go.Bar(
        x=peaks["site"], y=peaks["peak_thi"],
        marker=dict(color=[_site_color(site) for site in peaks["site"]]),
        text=[f"{value:.2f}" for value in peaks["peak_thi"]], textposition="outside",
        hovertemplate="%{x}<br>Peak THI %{y:.2f} °C<extra></extra>",
        name="Peak THI",
    ))
    layout = chart_layout(title, "Site", y_title)
    layout["showlegend"] = False
    layout["legend"] = dict()
    fig.update_layout(**layout)
    return fig


def threshold_bars(table, threshold: float) -> go.Figure:
    """Share of hours at or above a user-set analytical threshold, per site."""
    fig = go.Figure(go.Bar(
        x=table["site"], y=table["share_of_hours"] * 100,
        marker=dict(color=[_site_color(site) for site in table["site"]]),
        text=[f"{value:.0f}%" if value is not None else "" for value in table["share_of_hours"] * 100],
        textposition="outside",
        hovertemplate="%{x}<br>%{y:.1f}% of hours with THI"
                      f" at or above {threshold:.1f} °C<extra></extra>",
    ))
    layout = chart_layout(
        f"Hours at or above the analytical threshold of {threshold:.1f} °C",
        "Site", "Share of hours with THI (%)",
    )
    layout["showlegend"] = False
    layout["legend"] = dict()
    fig.update_layout(**layout)
    return fig
