"""API collectors (Phase 1, Member 1).

Status:
    locations.py              VERIFIED AGAINST SOURCE (GeoNames and OpenStreetMap, 2026-12-01)
    open_meteo_historical.py  TESTED (tests/test_open_meteo_historical.py, tests/test_hajj_seasons.py, offline);
                              live Hajj-season collection 1444-1446 with era5_land, 2026-12-01
    hajj_seasons.py           TESTED; dates from Supreme Court announcements (docs/model_selection.md)
    open_meteo_forecast.py    TESTED (tests/test_open_meteo_forecast.py, offline); two live runs 2026-12-01
    forecast_revisions.py     TESTED (tests/test_forecast_revisions.py, offline)
    http_client.py            TESTED (tests/test_http_client.py, offline)
    nasa_power.py             TESTED (tests/test_nasa_power.py, offline); live seasons 1444-1446, 2026-12-01
    gastat_hajj.py            TESTED (tests/test_gastat_hajj.py, offline); live run 2026-12-01
"""
