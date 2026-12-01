# Data quality rules

> **Status:** Partly started. Some checks run at ingestion for the Open-Meteo historical collector (they flag records and do not reject them). Rejection, database constraints, and the other rules are implemented in Phase 2–3.

| Check | Planned handling | Status |
|---|---|---|
| Missing values | Store as NULL, count per run. Do not fill silently. Any fill method must be documented here first. | TESTED at ingestion (Open-Meteo historical, `tests/test_open_meteo_historical.py`): kept as None, counted in the quality summary. Database: NOT STARTED |
| Duplicate records | UNIQUE constraints and UPSERT. Test: running twice keeps the same row count. | NOT STARTED |
| Wrong types | Explicit conversion. Reject rows that cannot be converted. | TESTED at ingestion (Open-Meteo historical, `tests/test_open_meteo_historical.py`): non-numeric or non-finite values are flagged. Rejection: NOT STARTED |
| Humidity outside 0–100 | Reject and log. Database CHECK constraint as a second guard. | TESTED at ingestion (Open-Meteo historical, `tests/test_open_meteo_historical.py`): flagged and counted. Rejection and CHECK constraint: NOT STARTED |
| Temperature outside plausible range | Flag for review. The range and its reason must be documented before use. | NOT STARTED |
| Invalid location | Foreign key to `locations`. | NOT STARTED |
| Timestamps | Parse to UTC. Reject ambiguous or missing timestamps. | TESTED at ingestion (Open-Meteo historical, `tests/test_open_meteo_historical.py`): the response must have `utc_offset_seconds` 0, and an unparseable timestamp fails the run. Duplicate timestamps are counted. |
| Timezone differences | Request UTC from APIs where possible, and verify the response. | TESTED at ingestion (Open-Meteo historical, `tests/test_open_meteo_historical.py`): `timezone=GMT` is requested and the offset is verified |
| Historical vs forecast | `data_type` value and separate table (see `forecast_issue_time.md`). | NOT STARTED |
| Open-Meteo vs NASA POWER | Comparison report with stated differences. | NOT STARTED |
| Inconsistent formats across years | Document per-year schema differences from real files. | NOT STARTED |
| Hijri–Gregorian alignment | Season dates from a documented calendar only. | NOT STARTED |
| Foreign-key integrity | Tests that insert invalid references and expect failure. | NOT STARTED |
| Source freshness | Record `retrieved_at_utc` and latest valid time per source. | NOT STARTED |
