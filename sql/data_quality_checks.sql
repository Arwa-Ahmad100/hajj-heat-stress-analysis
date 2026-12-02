-- Status: TESTED. 2026-12-01, on a new build and on a migrated copy: 72 weather records,
--         15 statistics, 0 invalid humidity, 0 duplicates, 8 foreign keys PASS, 8 tables, 1 view,
--         6 of 6 contract columns, 0 old columns, 0 on every contract rule.
--         Environment: temporary PostgreSQL 19.0 (Postgres.app) instance, not the team database.
--         Also run on hajj_heat_stress_v2 in pgAdmin by Member 2 after migration 001 (2026-12-01): passed.

-- Database Quality Checks

SELECT
    (SELECT COUNT(*) FROM weather_readings)
        AS weather_records,

    (SELECT COUNT(*) FROM hajj_statistics)
        AS hajj_statistics_records,

    (SELECT COUNT(*)
     FROM weather_readings
     WHERE relative_humidity_pct NOT BETWEEN 0 AND 100)
        AS invalid_humidity,

    (SELECT COUNT(*)
     FROM (
         SELECT location_id, source_id, timestamp_utc
         FROM weather_readings
         GROUP BY location_id, source_id, timestamp_utc
         HAVING COUNT(*) > 1
     ) duplicates)
        AS duplicate_readings;

-- Foreign Key Relationships Test
-- sql/hajj_schema.sql defines exactly 8 foreign keys:
--   weather_readings (3): location_id, source_id, season_id
--   forecast_revisions (2): location_id, source_id
--   ingestion_runs (1): source_id
--   hajj_statistics (1): season_id
--   heat_stress_results (1): weather_id
-- Only the 8 project tables are counted, so unrelated tables in public do not change the result.

SELECT
    COUNT(*) AS total_foreign_keys,
    CASE
        WHEN COUNT(*) = 8 THEN 'PASS'
        ELSE 'FAIL'
    END AS fk_test_result
FROM information_schema.table_constraints
WHERE table_schema = 'public'
  AND constraint_type = 'FOREIGN KEY'
  AND table_name IN (
      'locations', 'weather_sources', 'hajj_seasons', 'ingestion_runs',
      'weather_readings', 'forecast_revisions', 'hajj_statistics', 'heat_stress_results'
  );

-- Schema Structure Test: 8 tables, the latest_forecast view, and the team's column names.

SELECT
    (SELECT COUNT(*) FROM information_schema.tables
     WHERE table_schema = 'public' AND table_type = 'BASE TABLE'
       AND table_name IN (
           'locations', 'weather_sources', 'hajj_seasons', 'ingestion_runs',
           'weather_readings', 'forecast_revisions', 'hajj_statistics', 'heat_stress_results'))
        AS project_tables,
    (SELECT COUNT(*) FROM information_schema.views
     WHERE table_schema = 'public' AND table_name = 'latest_forecast')
        AS latest_forecast_view,
    (SELECT COUNT(*) FROM information_schema.columns
     WHERE table_schema = 'public'
       AND ((table_name = 'weather_readings'    AND column_name = 'weather_id')
         OR (table_name = 'heat_stress_results' AND column_name = 'weather_id')
         OR (table_name = 'weather_readings'    AND column_name = 'timestamp_utc')
         OR (table_name = 'forecast_revisions'  AND column_name = 'valid_time_utc')
         OR (table_name = 'hajj_seasons'        AND column_name = 'local_start')
         OR (table_name = 'hajj_seasons'        AND column_name = 'local_end_inclusive')))
        AS contract_columns_found,          -- expected 6
    (SELECT COUNT(*) FROM information_schema.columns
     WHERE table_schema = 'public'
       AND ((table_name IN ('weather_readings', 'heat_stress_results') AND column_name = 'reading_id')
         OR (table_name = 'heat_stress_results' AND column_name = 'risk_level')
         OR (table_name = 'weather_readings'
             AND column_name IN ('model_run_time_utc', 'time_relation', 'hours_after_retrieval'))))
        AS old_columns_left;               -- expected 0

-- Data Contract Rules Test: every count below is expected to be 0.

SELECT
    -- Historical and forecast data must not be mixed (data_contract.md sections 3 and 8).
    (SELECT COUNT(*) FROM weather_readings w
     JOIN weather_sources s ON s.source_id = w.source_id
     WHERE s.data_type <> 'historical')
        AS forecast_rows_in_weather_readings,
    (SELECT COUNT(*) FROM forecast_revisions f
     JOIN weather_sources s ON s.source_id = f.source_id
     WHERE s.data_type <> 'forecast')
        AS historical_rows_in_forecast_revisions,
    -- THI only from valid readings (data_contract.md section 3).
    (SELECT COUNT(*) FROM heat_stress_results h
     JOIN weather_readings w ON w.weather_id = h.weather_id
     WHERE NOT w.is_valid)
        AS thi_from_invalid_readings,
    -- Forecast issue time is never filled from collection time (CLAUDE.md section 5).
    (SELECT COUNT(*) FROM forecast_revisions WHERE model_run_time_utc IS NOT NULL)
        AS forecast_run_time_filled;
