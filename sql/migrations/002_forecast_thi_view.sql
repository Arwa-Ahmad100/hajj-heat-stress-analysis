-- Status: TESTED. 2026-12-02 by Member 3, on a temporary PostgreSQL instance built from
--         sql/hajj_schema.sql: run once and twice; THI from the view equals
--         src.processing.calculate_thi.calculate_thi rounded half up to 3 decimals for every row.
--
-- Migration 002: THI for forecasts, as a VIEW (Member 3).
--
-- Why a view: heat_stress_results references weather_readings (historical hours) only, and
-- forecast values are replaced by new revisions every few hours. A view always shows THI of the
-- LATEST revision per site and hour, with no stored copy that could fall behind.
-- No table is created, changed or filled. No row is inserted, updated or deleted.
-- Safe to run twice (CREATE OR REPLACE VIEW). Works on a new database after sql/hajj_schema.sql.
--
-- Formula (docs/thi_method.md, same as src/processing/calculate_thi.py):
--     THI = Ta - 0.55 * (1 - 0.01 * RH) * (Ta - 14.5)     Ta in C, RH in %
-- Giles et al. (1990) form of Thom (1959). No heat-risk categories (thi_method.md section 8).
--
-- THI is shown only for physically possible values, the same checks as
-- src/processing/validation.py: RH 0-100 % and Ta inside the WMO world record range
-- (-89.2 C to 56.7 C). Other rows keep thi_value NULL and is_valid FALSE; they are not hidden.

BEGIN;

CREATE OR REPLACE VIEW latest_forecast_thi AS
SELECT
    f.forecast_revision_id,
    l.location_key,
    f.location_id,
    s.source_name,
    s.model,
    f.source_id,
    f.valid_time_utc,
    f.valid_time_utc AT TIME ZONE 'Asia/Riyadh' AS valid_time_riyadh,
    f.revision,
    f.temperature_c,
    f.relative_humidity_pct,
    (f.temperature_c IS NOT NULL AND f.relative_humidity_pct IS NOT NULL
     AND f.relative_humidity_pct BETWEEN 0 AND 100
     AND f.temperature_c BETWEEN -89.2 AND 56.7) AS is_valid,
    CASE
        WHEN f.temperature_c IS NOT NULL AND f.relative_humidity_pct IS NOT NULL
         AND f.relative_humidity_pct BETWEEN 0 AND 100
         AND f.temperature_c BETWEEN -89.2 AND 56.7
        THEN ROUND(f.temperature_c - 0.55 * (1 - 0.01 * f.relative_humidity_pct) * (f.temperature_c - 14.5), 3)
    END AS thi_value,
    'THI = Ta - 0.55*(1 - 0.01*RH)*(Ta - 14.5); Giles et al. (1990) form of Thom (1959); docs/thi_method.md'
        AS formula_reference,
    f.first_seen_at_utc AS forecast_retrieved_at_utc,
    f.first_seen_run_id
FROM latest_forecast f
JOIN locations l ON l.location_id = f.location_id
JOIN weather_sources s ON s.source_id = f.source_id;

COMMENT ON VIEW latest_forecast_thi IS
    'THI of the latest forecast revision per site, source and hour (Member 3, migration 002). '
    'Derived on read; nothing stored.';

COMMIT;

-- Check: one row per (site, source, hour), same as latest_forecast.
SELECT COUNT(*) AS rows_in_view,
       (SELECT COUNT(*) FROM latest_forecast) AS rows_in_latest_forecast
FROM latest_forecast_thi;
