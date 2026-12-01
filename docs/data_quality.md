# Data quality rules

> **Status:** NOT STARTED. Rules are listed as planned. Each rule is implemented and tested in Phase 3.

| Check | Planned handling | Status |
|---|---|---|
| Missing values | Store as NULL, count per run. Do not fill silently. Any fill method must be documented here first. | NOT STARTED |
| Duplicate records | UNIQUE constraints and UPSERT. Test: running twice keeps the same row count. | NOT STARTED |
| Wrong types | Explicit conversion. Reject rows that cannot be converted. | NOT STARTED |
| Humidity outside 0–100 | Reject and log. Database CHECK constraint as a second guard. | NOT STARTED |
| Temperature outside plausible range | Flag for review. The range and its reason must be documented before use. | NOT STARTED |
| Invalid location | Foreign key to `locations`. | NOT STARTED |
| Timestamps | Parse to UTC. Reject ambiguous or missing timestamps. | NOT STARTED |
| Timezone differences | Request UTC from APIs where possible, and verify the response. | NOT STARTED |
| Historical vs forecast | `data_type` value and separate table (see `forecast_issue_time.md`). | NOT STARTED |
| Open-Meteo vs NASA POWER | Comparison report with stated differences. | NOT STARTED |
| Inconsistent formats across years | Document per-year schema differences from real files. | NOT STARTED |
| Hijri–Gregorian alignment | Season dates from a documented calendar only. | NOT STARTED |
| Foreign-key integrity | Tests that insert invalid references and expect failure. | NOT STARTED |
| Source freshness | Record `retrieved_at_utc` and latest valid time per source. | NOT STARTED |
