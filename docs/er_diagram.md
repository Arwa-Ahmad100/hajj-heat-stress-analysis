# ER diagram and schema

> **Status:** NOT STARTED. No schema is implemented and no SQL has been written. This file records the planned design so it can be reviewed before Phase 2. Column types and keys are in `docs/data_contract.md`, section 11. The open decisions are in section 12 of the same file.

## Table count

The planned design has **7 tables** before forecast storage is settled:

1. `locations`
2. `weather_sources`
3. `weather_readings` (historical hourly values: ERA5-Land and NASA POWER)
4. `heat_stress_results` (Member 3; columns not yet defined)
5. `hajj_seasons`
6. `hajj_statistics` (GASTAT seasonal values)
7. `ingestion_runs`

Under option A (decision 12.1 in `docs/data_contract.md`), two forecast tables are added:

8. `forecast_readings`: forecast records, with `weather_readings` limited to historical data.
9. `forecast_revisions`: the revision history from `data/state/forecast_revisions.jsonl` (proposed in `docs/data_contract.md`, section 8c).

Final count is pending decision 12.1. Option A gives 9 tables.

## Planned relationships

Names follow `docs/data_contract.md`, section 11.

- `weather_readings.location_id` → `locations.location_id`
- `weather_readings.source_id` → `weather_sources.source_id`
- `heat_stress_results.reading_id` → `weather_readings.reading_id` (proposal for Member 3; not defined yet)
- `hajj_statistics.season_key` → `hajj_seasons.season_key`
- `ingestion_runs.source_id` → `weather_sources.source_id` (empty for GASTAT runs)
- Option A only:
  - `forecast_readings.location_id` → `locations.location_id`
  - `forecast_readings.source_id` → `weather_sources.source_id`
  - `forecast_revisions.location_id` → `locations.location_id`
  - `forecast_revisions.source_id` → `weather_sources.source_id`

**Rules that the design must keep:**
- Historical and forecast rows are never stored in the same table without `data_type`.
- GASTAT rows are linked to seasons only, never to sites or hours.
- Each `(location, source, model)` value is kept separately. Nothing is merged across sources.

The diagram itself (Mermaid or image) will be added in Phase 2.
