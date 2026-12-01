# ER diagram and schema

> **Status:** NOT STARTED. No schema is implemented. This file records the planned design so it can be reviewed before Phase 2.

## Table count

The planned design has **7 tables** before forecast storage is settled:

1. `locations`
2. `weather_sources`
3. `weather_readings` (historical and modeled data)
4. `heat_stress_results`
5. `hajj_seasons`
6. `hajj_statistics`
7. `ingestion_runs`

Option A adds `forecast_readings` as an eighth table, with `weather_readings` limited to historical data. Final count is pending the decision in `docs/forecast_issue_time.md`.

## Planned relationships

- `weather_readings.location_id` → `locations.location_id`
- `weather_readings.source_id` → `weather_sources.source_id`
- `heat_stress_results.weather_id` → `weather_readings.weather_id`
- `hajj_statistics.season_id` → `hajj_seasons.season_id`
- `ingestion_runs.source_id` → `weather_sources.source_id`
- (Option A) `forecast_readings.location_id` → `locations.location_id`, `forecast_readings.source_id` → `weather_sources.source_id`

The diagram itself (Mermaid or image) will be added in Phase 2.
