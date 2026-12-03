-- Status: TESTED. 2026-12-01, on a copy built from the earlier schema and loaders (72 + 15 rows):
--         run once and twice; row counts unchanged; pg_dump --schema-only identical to a new build
--         from sql/hajj_schema.sql; with a non-NULL risk_level it stopped and changed nothing.
--         Environment: temporary PostgreSQL 19.0 (Postgres.app) instance, not the team database.
--         Also run on the real database hajj_heat_stress_v2 in pgAdmin by Member 2 on 2026-12-01:
--         COMMIT; still 72 weather readings and 15 statistics; updated quality checks passed.
-- Migration 001: align a database built from the EARLIER sql/hajj_schema.sql with the current
-- sql/hajj_schema.sql (docs/data_contract.md v0.5, docs/er_diagram.md, docs/thi_method.md).
--
-- For an EXISTING database only. A new database should run sql/hajj_schema.sql instead.
-- Take a backup first (pgAdmin: right-click the database > Backup...).
--
-- Safety:
--   * One transaction: if any step fails, nothing is changed.
--   * No row is deleted or updated. Row counts of every table are compared before and after,
--     and the migration stops if any count changed.
--   * A column is removed only if it holds no values at all (every row NULL); otherwise the
--     migration stops with an error and changes nothing.
--   * Safe to run twice: each step checks whether it has already been applied.
--
-- Changes:
--   1. weather_readings.reading_id     -> weather_id   (docs/er_diagram.md)
--      heat_stress_results.reading_id  -> weather_id   (FK keeps pointing to the same rows)
--   2. heat_stress_results.risk_level removed          (docs/thi_method.md section 8: none adopted)
--   3. weather_readings: forecast-only columns removed (model_run_time_utc, time_relation,
--      hours_after_retrieval). Forecasts live in forecast_revisions (data_contract.md section 8).
--      Stops if weather_readings holds any row from a forecast source.
--   4. hajj_seasons.start_date -> local_start, end_date -> local_end_inclusive, new day_of_arafah
--      (data_contract.md section 4, hajj_season metadata)
--   5. Column comments, the latest_forecast view and one index, as in sql/hajj_schema.sql.

BEGIN;

-- Row counts before the migration.
CREATE TEMP TABLE migration_001_counts ON COMMIT DROP AS
SELECT 'locations' AS table_name, COUNT(*) AS n FROM locations
UNION ALL SELECT 'weather_sources', COUNT(*) FROM weather_sources
UNION ALL SELECT 'hajj_seasons', COUNT(*) FROM hajj_seasons
UNION ALL SELECT 'ingestion_runs', COUNT(*) FROM ingestion_runs
UNION ALL SELECT 'weather_readings', COUNT(*) FROM weather_readings
UNION ALL SELECT 'forecast_revisions', COUNT(*) FROM forecast_revisions
UNION ALL SELECT 'hajj_statistics', COUNT(*) FROM hajj_statistics
UNION ALL SELECT 'heat_stress_results', COUNT(*) FROM heat_stress_results;

-- Guard: weather_readings must hold historical records only.
DO $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM weather_readings w
        JOIN weather_sources s ON s.source_id = w.source_id
        WHERE s.data_type <> 'historical'
    ) THEN
        RAISE EXCEPTION 'Migration 001 stopped: weather_readings contains forecast rows. Move them to forecast_revisions first.';
    END IF;
END $$;

-- 1. reading_id -> weather_id
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM information_schema.columns
               WHERE table_schema = 'public' AND table_name = 'weather_readings'
                 AND column_name = 'reading_id') THEN
        ALTER TABLE weather_readings RENAME COLUMN reading_id TO weather_id;
    END IF;
    IF EXISTS (SELECT 1 FROM information_schema.columns
               WHERE table_schema = 'public' AND table_name = 'heat_stress_results'
                 AND column_name = 'reading_id') THEN
        ALTER TABLE heat_stress_results RENAME COLUMN reading_id TO weather_id;
    END IF;
    -- Constraint names to match what sql/hajj_schema.sql creates in a new database.
    IF EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'heat_stress_results_reading_id_fkey') THEN
        ALTER TABLE heat_stress_results
            RENAME CONSTRAINT heat_stress_results_reading_id_fkey TO heat_stress_results_weather_id_fkey;
    END IF;
    IF EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'heat_stress_results_reading_id_key') THEN
        ALTER TABLE heat_stress_results
            RENAME CONSTRAINT heat_stress_results_reading_id_key TO heat_stress_results_weather_id_key;
    END IF;
    -- PostgreSQL 18+ also names NOT NULL constraints after the column.
    IF EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'weather_readings_reading_id_not_null') THEN
        ALTER TABLE weather_readings
            RENAME CONSTRAINT weather_readings_reading_id_not_null TO weather_readings_weather_id_not_null;
    END IF;
    IF EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'heat_stress_results_reading_id_not_null') THEN
        ALTER TABLE heat_stress_results
            RENAME CONSTRAINT heat_stress_results_reading_id_not_null TO heat_stress_results_weather_id_not_null;
    END IF;
    IF EXISTS (SELECT 1 FROM pg_class WHERE relname = 'weather_readings_reading_id_seq' AND relkind = 'S') THEN
        ALTER SEQUENCE weather_readings_reading_id_seq RENAME TO weather_readings_weather_id_seq;
    END IF;
END $$;

-- 2 and 3. Remove columns only when they are empty.
DO $$
DECLARE
    target RECORD;
    non_null BIGINT;
BEGIN
    FOR target IN
        SELECT * FROM (VALUES
            ('heat_stress_results', 'risk_level'),
            ('weather_readings', 'model_run_time_utc'),
            ('weather_readings', 'time_relation'),
            ('weather_readings', 'hours_after_retrieval')
        ) AS t(table_name, column_name)
    LOOP
        IF EXISTS (SELECT 1 FROM information_schema.columns
                   WHERE table_schema = 'public'
                     AND table_name = target.table_name
                     AND column_name = target.column_name) THEN
            EXECUTE format('SELECT COUNT(*) FROM %I WHERE %I IS NOT NULL',
                           target.table_name, target.column_name)
                INTO non_null;
            IF non_null > 0 THEN
                RAISE EXCEPTION 'Migration 001 stopped: %.% has % non-NULL values. Nothing was changed.',
                    target.table_name, target.column_name, non_null;
            END IF;
            EXECUTE format('ALTER TABLE %I DROP COLUMN %I', target.table_name, target.column_name);
        END IF;
    END LOOP;
END $$;

-- 4. hajj_seasons column names
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM information_schema.columns
               WHERE table_schema = 'public' AND table_name = 'hajj_seasons'
                 AND column_name = 'start_date') THEN
        ALTER TABLE hajj_seasons RENAME COLUMN start_date TO local_start;
    END IF;
    IF EXISTS (SELECT 1 FROM information_schema.columns
               WHERE table_schema = 'public' AND table_name = 'hajj_seasons'
                 AND column_name = 'end_date') THEN
        ALTER TABLE hajj_seasons RENAME COLUMN end_date TO local_end_inclusive;
    END IF;
END $$;
ALTER TABLE hajj_seasons ADD COLUMN IF NOT EXISTS day_of_arafah DATE;

-- 5. Comments, view and index (same text as sql/hajj_schema.sql)
COMMENT ON COLUMN heat_stress_results.thi_value IS
    'THI in degrees Celsius: THI = Ta - 0.55*(1 - 0.01*RH)*(Ta - 14.5) (docs/thi_method.md)';
COMMENT ON COLUMN weather_readings.timestamp_utc IS
    'Valid hour in UTC (data_contract.md timestamp_utc). Historical records only.';
COMMENT ON COLUMN forecast_revisions.valid_time_utc IS
    'Hour the forecast describes, UTC (data_contract.md valid_time_utc).';
COMMENT ON COLUMN forecast_revisions.model_run_time_utc IS
    'Always NULL: not reported by the Forecast API; never filled from retrieval time.';

CREATE OR REPLACE VIEW latest_forecast AS
SELECT DISTINCT ON (location_id, source_id, valid_time_utc)
    forecast_revision_id, location_id, source_id, valid_time_utc, revision,
    temperature_c, relative_humidity_pct, first_seen_at_utc, first_seen_run_id,
    model_run_time_utc
FROM forecast_revisions
ORDER BY location_id, source_id, valid_time_utc, revision DESC;

CREATE INDEX IF NOT EXISTS idx_forecast_location_time ON forecast_revisions (location_id, valid_time_utc);

-- Row counts after: stop (and roll back everything) if any count changed.
DO $$
DECLARE
    changed TEXT;
BEGIN
    SELECT string_agg(b.table_name || ' ' || b.n || ' -> ' || a.n, ', ')
    INTO changed
    FROM migration_001_counts b
    JOIN (
        SELECT 'locations' AS table_name, COUNT(*) AS n FROM locations
        UNION ALL SELECT 'weather_sources', COUNT(*) FROM weather_sources
        UNION ALL SELECT 'hajj_seasons', COUNT(*) FROM hajj_seasons
        UNION ALL SELECT 'ingestion_runs', COUNT(*) FROM ingestion_runs
        UNION ALL SELECT 'weather_readings', COUNT(*) FROM weather_readings
        UNION ALL SELECT 'forecast_revisions', COUNT(*) FROM forecast_revisions
        UNION ALL SELECT 'hajj_statistics', COUNT(*) FROM hajj_statistics
        UNION ALL SELECT 'heat_stress_results', COUNT(*) FROM heat_stress_results
    ) a ON a.table_name = b.table_name
    WHERE a.n <> b.n;
    IF changed IS NOT NULL THEN
        RAISE EXCEPTION 'Migration 001 stopped: row counts changed (%). Rolled back.', changed;
    END IF;
END $$;

SELECT table_name, n AS rows_unchanged FROM migration_001_counts ORDER BY table_name;

COMMIT;
