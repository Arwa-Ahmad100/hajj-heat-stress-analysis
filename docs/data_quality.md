# Data quality rules

> **Status:** Partly started. Ingestion-level checks run in all three collectors (Open-Meteo historical, Open-Meteo forecast, NASA POWER). They flag records and do not reject them, except for structural errors, which fail the request. Rejection, database constraints, and the other rules are implemented in Phase 2–3. Updated 2026-12-09 (Task 1.7).

| Check | Planned handling | Status |
|---|---|---|
| Missing values | Store as NULL, count per run. Do not fill silently. Any fill method must be documented here first. | TESTED at ingestion (Open-Meteo historical, `tests/test_open_meteo_historical.py`): kept as None, counted in the quality summary. Database: NOT STARTED |
| Duplicate records | UNIQUE constraints and UPSERT. Test: running twice keeps the same row count. | TESTED at ingestion: duplicate timestamps are counted (historical) or rejected (forecast, NASA POWER, including duplicate JSON keys); forecast reruns write no duplicate revisions. Database: NOT STARTED |
| Wrong types | Explicit conversion. Reject rows that cannot be converted. | TESTED at ingestion (Open-Meteo historical, `tests/test_open_meteo_historical.py`): non-numeric or non-finite values are flagged. Rejection: NOT STARTED |
| Humidity outside 0–100 | Reject and log. Database CHECK constraint as a second guard. | TESTED at ingestion (Open-Meteo historical, `tests/test_open_meteo_historical.py`): flagged and counted. Rejection and CHECK constraint: NOT STARTED |
| Temperature outside plausible range | Flag for review. The range and its reason must be documented before use. | NOT STARTED |
| Invalid location | Foreign key to `locations`. | NOT STARTED |
| Timestamps | Parse to UTC. Reject ambiguous or missing timestamps. | TESTED at ingestion (Open-Meteo historical, `tests/test_open_meteo_historical.py`): the response must have `utc_offset_seconds` 0, and an unparseable timestamp fails the run. Duplicate timestamps are counted. |
| Timezone differences | Request UTC from APIs where possible, and verify the response. | TESTED at ingestion (Open-Meteo historical, `tests/test_open_meteo_historical.py`): `timezone=GMT` is requested and the offset is verified |
| Historical vs forecast | `data_type` value and separate table (see `forecast_issue_time.md`). | TESTED at ingestion: every record has `data_type` and `model`; forecast records use `valid_time_utc` and `retrieved_at_utc` (`docs/data_contract.md`). Database table: NOT STARTED |
| Open-Meteo vs NASA POWER | Comparison report with stated differences. | TESTED and run on real data: `docs/nasa_power.md` section 6, `src/processing/cross_source_comparison.py` |
| Inconsistent formats across years | Document per-year schema differences from real files. | NOT STARTED |
| Hijri–Gregorian alignment | Season dates from a documented calendar only. | VERIFIED AGAINST SOURCE for 1444–1446 (Supreme Court announcements and the Umm al-Qura calendar, `docs/model_selection.md`); TESTED (`tests/test_hajj_seasons.py`) |
| Foreign-key integrity | Tests that insert invalid references and expect failure. | NOT STARTED |
| Source freshness | Record `retrieved_at_utc` and latest valid time per source. | `retrieved_at_utc` is on every record and in the quality reports. NASA POWER returns fill values for the latest ~2 days, and these are rejected. Per-source freshness view: NOT STARTED |
| Fill values (NASA POWER −999) | Convert to null and flag; never interpolate. | TESTED (`tests/test_nasa_power.py`) |
| All-null responses (HTTP 200) | Treat as a failed request. | TESTED in all three collectors |
| `best_match` in season analysis or database loads | Never loaded automatically. It is labelled `TEST_ONLY / MODEL_COMPARISON_ONLY` in `data/samples/handoff/reference_sources.csv`. ERA5-Land is the primary historical source (`docs/data_contract.md`, section 0). | Labelled in the registry: TESTED. Enforcement in the loader: NOT STARTED |
| Mixing models in one analysis | Filter on `model`. Each model is its own series. | TESTED at ingestion (every record has `model`). Enforcement in the database: NOT STARTED |
| Shared grid cells (identical values for different sites) | Keep one row per site and flag shared cells. Do not treat them as independent measurements. | TESTED: NASA POWER report flag `sites_with_identical_series`; ERA5-Land Mina and Muzdalifah noted in `docs/nasa_power.md` and `docs/hajj_season_collection.md` |
| Model-derived values are not station measurements | Describe every historical and forecast value as a grid-cell model value (`value_meaning` in the raw metadata). | Documented in `docs/data_contract.md` (section 0); stored in raw metadata |
| `model_run_time_utc` | Stays NULL unless a reliable source provides it. Never filled from `retrieved_at_utc`. | TESTED: the collector writes NULL, and `retrieved_at_utc` is kept separately. Source for a real value: NOT FOUND (Single Runs probe pending, `docs/forecast_issue_time.md`) |
| Seasonal statistics vs hourly data | GASTAT totals are joined by `season_key` only, never by hour or site. | Documented (`docs/data_contract.md`, section 10). Enforcement in the database: NOT STARTED |
| Smoke-check load plan counts | Counts are checks for the loader. The `weather_sources` count (4) includes a GASTAT entry. | TESTED: 96/96 offline checks (`scripts/ingestion_smoke_test.py`). Count naming: open (`docs/data_contract.md`, decision 12.11) |
