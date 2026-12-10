# Data Collection Handoff samples

Small, **real** samples for the Database, Processing, and Dashboard owners. They are built by `scripts/build_handoff_samples.py` (2026-12-01) from the collected data; nothing is synthetic. All timestamps are UTC (`+00:00`). Riyadh time (`+03:00`) columns are for display only.

| File | Content | Rows | Origin |
|---|---|---|---|
| `reference_locations.csv` | The 3 sites: representative point and coordinate source | 3 | `src/ingestion/locations.py` |
| `reference_hajj_seasons.csv` | Seasons 1444–1446: local days, UTC window `[start, end)`, expected hours, date source | 3 | `src/ingestion/hajj_seasons.py` |
| `reference_sources.csv` | Source and model registry: product, grid, time convention, licence, and a `usage` column. `best_match` is labelled `TEST_ONLY / MODEL_COMPARISON_ONLY`. | 5 | `scripts/build_handoff_samples.py` (`SOURCES` list), checked against the project documentation |
| `historical_readings_1446_arafah_day.csv` | Day of Arafah 1446 (24 local hours), 3 sites, **ERA5-Land and NASA POWER side by side** | 144 | `data/raw/hajj_1446_*_hourly.csv`, collected 2026-12-01 |
| `forecast_records_sample.csv` | First 12 forecast hours per site (ECMWF IFS). `valid_time_utc`, `retrieved_at_utc`, empty `model_run_time_utc`, `time_relation` | 36 | committed forecast samples, collected 2026-12-01 07:25 UTC |
| `forecast_revisions_sample.jsonl` | Real revision lines (`first_observation`) written by the final store | 21 | `data/state/forecast_revisions.jsonl` |
| `forecast_runs_sample.jsonl` | The 3 real run-log lines: first collection, identical rerun, moved window | 3 | `data/state/forecast_runs.jsonl` |

GASTAT seasonal statistics are not copied here. Use `data/samples/gastat_hajj_statistics.csv` (15 rows).

Units: `temperature_c` is °C. `relative_humidity_pct` is %. GASTAT `metric_value` is a count of pilgrims.

Notes:
- **Historical vs forecast:** historical rows use `timestamp_utc`, and forecast rows use `valid_time_utc` plus `retrieved_at_utc`. Never mix them without `data_type`.
- **NASA POWER:** its 72 rows have identical values for the 3 sites, because they share one MERRA-2 grid cell. **ERA5-Land:** Mina and Muzdalifah share one cell.
- **Older run-log lines:** the first two lines of `forecast_runs_sample.jsonl` were written before the field was renamed. They use `new_valid_times`, where the final format uses `first_observations`.
- **Path separators:** `raw_file` paths collected before 2026-12-01 08:30 UTC use Windows backslashes. The collector now writes forward slashes, so a loader should normalise both.
- **Changed values:** no real `value_changed` revision exists yet, because all live forecasts came from the same model run. Changed revisions are covered by the offline tests only.
- **`best_match` is not a season source:** it appears only in `reference_sources.csv`, labelled `TEST_ONLY / MODEL_COMPARISON_ONLY`. ERA5-Land is the primary historical source (`docs/data_contract.md`, sections 0 and 12).
- **GASTAT** is a seasonal context table. It is never joined to hourly rows (`docs/data_contract.md`, section 10).

Full description of these files, their columns and reproduction steps: `docs/data_collection_handoff.md`.
