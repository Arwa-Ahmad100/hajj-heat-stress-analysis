"""Season comparison on the Executive page: uses the documented season windows, and reports seasons with no data."""

import pandas as pd

from dashboard import analysis
from dashboard.views import executive
from src.ingestion.hajj_seasons import SEASONS
from tests.test_dashboard_app import historical_frame


def test_season_comparison_counts_readings_inside_the_season_window_only():
    readings = analysis.prepare_history(historical_frame(hours=48))  # 5 and 6 June 2025 (Saudi time)
    table = executive._season_comparison(readings)

    assert len(table) == len(SEASONS)
    by_season = table.set_index("Season")

    season_1446 = by_season.loc["1446 AH / 2025"]
    assert season_1446["Stored hourly readings"] == 144  # 2 days x 24 hours x 3 sites
    for site in ("Mina", "Muzdalifah", "Arafat"):
        assert not pd.isna(season_1446[f"{site} peak THI (°C)"])

    for season in ("1444 AH / 2023", "1445 AH / 2024"):
        assert by_season.loc[season]["Stored hourly readings"] == 0
        assert pd.isna(by_season.loc[season]["Mina peak THI (°C)"])


def test_season_comparison_empty_readings_gives_zero_counts():
    empty = analysis.prepare_history(historical_frame(hours=1)).iloc[0:0]
    table = executive._season_comparison(empty)
    assert (table["Stored hourly readings"] == 0).all()
