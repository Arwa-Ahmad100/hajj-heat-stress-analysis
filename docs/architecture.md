# Architecture

> **Status:** The ingestion layer is implemented and tested (Phase 1). Storage, processing beyond the THI formula and the cross-source comparison, automation, and serving are not implemented yet. History: `docs/progress_log.md`.

## Data flow (planned)

```
Open-Meteo Historical API ─┐
Open-Meteo Forecast API  ──┼─► ingestion/ ─► data/raw/ (full JSON, not committed)
NASA POWER hourly API   ───┤        │
GASTAT releases / PDFs  ───┘        ▼
                              processing/ ─► flatten, clean, validate, UTC, THI
                                    │
                                    ▼
                              database/ ─► PostgreSQL (UPSERT, foreign keys)
                                    │            └─► ingestion_runs (log of each run)
                                    ▼
                              dashboard/ (Streamlit, SQL reads only)
```

| Layer | Folder | Owner | Status |
|---|---|---|---|
| Ingestion | `src/ingestion/` | Member 1 | `open_meteo_historical.py` + `hajj_seasons.py` TESTED (offline tests); live ERA5-Land collection of Hajj seasons 1444–1446 on 2026-12-01 (`docs/hajj_season_collection.md`); data contract draft v0.2 in `docs/data_contract.md`; `open_meteo_forecast.py` + `forecast_revisions.py` + `http_client.py` TESTED (offline) with two live runs on 2026-12-01 (`docs/forecast_collection.md`); `nasa_power.py` TESTED (offline) with live collection of seasons 1444–1446 on 2026-12-01 (`docs/nasa_power.md`); `gastat_hajj.py` TESTED (offline) with a live run of seasons 1444–1446 on 2026-12-01 (`docs/gastat_hajj_statistics.md`) |
| Processing | `src/processing/` | Member 3 | `calculate_thi.py` WRITTEN and tested; `cross_source_comparison.py` TESTED and run on real data (Task 1.5); rest NOT STARTED |
| Storage | `sql/`, `src/database/` | Member 2 | NOT STARTED |
| Serving | `dashboard/` | Member 4 | NOT STARTED |
| Automation | `Dockerfile`, `docker-compose.yml`, scheduler | Member 3 | NOT STARTED |

## Design rules

1. **Historical, modeled current, and forecast data are separate.** Each record carries a `data_type` value and its source.
2. **Collection time is not forecast issue time.** `retrieved_at_utc` records when we fetched data. The forecast issue or model run time is recorded only when a source provides it. See `docs/forecast_issue_time.md`.
3. **Idempotent loading.** Running the same load twice must not create duplicate logical records.
4. **Dashboard reads stored data only.** No hard-coded numbers.
5. **Raw responses are kept locally** in `data/raw/` so that processing can be re-run without calling APIs again.

## Open decisions

- Forecast storage: the probe is done. Snapshots are tracked as revisions with `model_run_time_utc` = null (option A2, `docs/forecast_collection.md`). The table layout (separate `forecast_readings` table or a shared table with `data_type`) is Member 2's decision; keys are proposed in `docs/data_contract.md`.
- Table count: see `docs/er_diagram.md` for the current count.
