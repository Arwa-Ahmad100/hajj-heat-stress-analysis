-- Status: TESTED. 2026-12-01, `psql -v ON_ERROR_STOP=1 -f sql/hajj_schema.sql` on an empty database:
--         8 tables, 8 foreign keys, 1 view; sql/data_quality_checks.sql all PASS / 0.
--         Environment: temporary PostgreSQL 19.0 (Postgres.app) instance, not the team database.
-- Hajj Heat Stress Analysis: PostgreSQL schema (contract-aligned version)
-- Grounded in docs/data_contract.md (DRAFT v0.5, 2026-12-01), docs/er_diagram.md,
-- docs/forecast_issue_time.md, src/ingestion/locations.py and src/ingestion/hajj_seasons.py.
-- RUN IN A NEW, EMPTY DATABASE. For a database built from the earlier version of this file,
-- run sql/migrations/001_align_with_team_contract.sql instead.
-- PostgreSQL 14+ compatible; contains no DROP or DELETE operations.
--
-- Naming rules followed (from the data contract):
--   historical hour  -> weather_readings.timestamp_utc       (contract section 3)
--   forecast hour    -> forecast_revisions.valid_time_utc    (contract section 8)
--   collection time  -> retrieved_at_utc / first_seen_at_utc (never used as an issue time)
--   model run time   -> model_run_time_utc, always NULL for forecasts (not reported by the API)
--   weather PK / FK  -> weather_id                           (docs/er_diagram.md)
-- Historical and forecast data are kept in separate tables (contract sections 3 and 8).
-- No heat-risk categories are stored (docs/thi_method.md section 8: none adopted).

BEGIN;

-- 1. Requested weather representative points (NOT weather model grid-cell centres).
CREATE TABLE IF NOT EXISTS locations (
    location_id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    location_key VARCHAR(40) NOT NULL UNIQUE,
    location_name VARCHAR(100) NOT NULL UNIQUE,
    latitude NUMERIC(9,6) NOT NULL,
    longitude NUMERIC(9,6) NOT NULL,
    point_role TEXT NOT NULL,
    coordinate_source TEXT NOT NULL,
    coordinate_source_id TEXT NOT NULL,
    source_feature_type TEXT,
    source_accessed DATE,
    CONSTRAINT chk_location_coords CHECK (latitude BETWEEN -90 AND 90 AND longitude BETWEEN -180 AND 180)
);

INSERT INTO locations (
    location_key, location_name, latitude, longitude,
    point_role, coordinate_source, coordinate_source_id, source_feature_type, source_accessed
)
VALUES
 ('mina', 'Mina', 21.413333, 39.893889,
  'representative point for weather requests', 'GeoNames', '103915', 'PPL (populated place)', DATE '2026-12-01'),
 ('muzdalifah', 'Muzdalifah', 21.367778, 39.942500,
  'representative point for weather requests', 'GeoNames', '410077', 'SRLG (religious site)', DATE '2026-12-01'),
 ('arafat', 'Arafat', 21.353611, 39.978889,
  'representative point for weather requests', 'GeoNames', '411337', 'SRLG (religious site)', DATE '2026-12-01')
ON CONFLICT (location_key) DO UPDATE SET
    location_name = EXCLUDED.location_name,
    latitude = EXCLUDED.latitude,
    longitude = EXCLUDED.longitude,
    point_role = EXCLUDED.point_role,
    coordinate_source = EXCLUDED.coordinate_source,
    coordinate_source_id = EXCLUDED.coordinate_source_id,
    source_feature_type = EXCLUDED.source_feature_type,
    source_accessed = EXCLUDED.source_accessed;

-- 2. Source AND model are both part of weather identity.
CREATE TABLE IF NOT EXISTS weather_sources (
    source_id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source_name TEXT NOT NULL,
    model TEXT NOT NULL,
    data_type TEXT NOT NULL CHECK (data_type IN ('historical','forecast')),
    UNIQUE (source_name, model, data_type)
);

INSERT INTO weather_sources (source_name, model, data_type) VALUES
 ('open-meteo-historical', 'era5_land', 'historical'),
 ('open-meteo-historical', 'ecmwf_ifs', 'historical'),
 ('nasa-power', 'merra2', 'historical'),
 ('open-meteo-forecast', 'ecmwf_ifs', 'forecast')
ON CONFLICT (source_name, model, data_type) DO NOTHING;

-- 3. Official Hajj seasons. Real dates are not invented here.
CREATE TABLE IF NOT EXISTS hajj_seasons (
    season_id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    season_key TEXT NOT NULL UNIQUE,
    hijri_year INTEGER NOT NULL UNIQUE,
    gregorian_year INTEGER NOT NULL,
    -- Names follow the hajj_season metadata in the data contract (section 4).
    local_start DATE,            -- 8 Dhu al-Hijjah, Asia/Riyadh, inclusive
    local_end_inclusive DATE,    -- 13 Dhu al-Hijjah, Asia/Riyadh, inclusive
    day_of_arafah DATE,
    date_source TEXT,
    CHECK (local_end_inclusive IS NULL OR local_start IS NULL OR local_end_inclusive >= local_start)
);

-- 4. Provenance, collection job IDs and quality summaries.
CREATE TABLE IF NOT EXISTS ingestion_runs (
    run_id TEXT PRIMARY KEY,
    source_id INTEGER REFERENCES weather_sources(source_id),
    retrieved_at_utc TIMESTAMPTZ NOT NULL,
    status TEXT NOT NULL DEFAULT 'completed',
    raw_files JSONB NOT NULL DEFAULT '[]'::jsonb,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    quality_summary JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 5. Historical (modelled) hourly records only: data_contract.md sections 3 and 9.
-- Forecasts are NOT stored here; they go to forecast_revisions (section 8).
CREATE TABLE IF NOT EXISTS weather_readings (
    weather_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    location_id INTEGER NOT NULL REFERENCES locations(location_id),
    source_id INTEGER NOT NULL REFERENCES weather_sources(source_id),
    season_id INTEGER REFERENCES hajj_seasons(season_id),
    dhu_al_hijjah_day SMALLINT CHECK (dhu_al_hijjah_day BETWEEN 8 AND 13),
    timestamp_utc TIMESTAMPTZ NOT NULL, -- valid hour, UTC
    temperature_c NUMERIC(6,2),
    relative_humidity_pct NUMERIC(6,2),
    is_valid BOOLEAN NOT NULL,
    quality_issues TEXT[] NOT NULL DEFAULT ARRAY[]::TEXT[],
    grid_cell_latitude NUMERIC(10,6),
    grid_cell_longitude NUMERIC(10,6),
    elevation_used_for_downscaling_m NUMERIC(10,2), -- Open-Meteo sources
    elevation_reported_m NUMERIC(10,2),             -- NASA POWER (contract section 9)
    retrieved_at_utc TIMESTAMPTZ NOT NULL,          -- collection time
    -- Only valid records require non-null physical measurements and in-range RH.
    -- Invalid records are retained flagged, per the data contract.
    CONSTRAINT chk_valid_weather_reading CHECK (
        NOT is_valid OR
        (temperature_c IS NOT NULL AND relative_humidity_pct IS NOT NULL
         AND relative_humidity_pct BETWEEN 0 AND 100)
    ),
    CONSTRAINT uq_weather_identity UNIQUE (location_id, source_id, timestamp_utc)
);

-- 6. Forecast revisions: data_contract.md section 8c (Option A2 in docs/forecast_issue_time.md).
-- One row per (site, source/model, valid hour, revision). source_id identifies the model.
CREATE TABLE IF NOT EXISTS forecast_revisions (
    forecast_revision_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    location_id INTEGER NOT NULL REFERENCES locations(location_id),
    source_id INTEGER NOT NULL REFERENCES weather_sources(source_id),
    valid_time_utc TIMESTAMPTZ NOT NULL,
    revision INTEGER NOT NULL CHECK (revision > 0),
    change_type TEXT NOT NULL CHECK (change_type IN ('first_observation','value_changed')),
    changed_fields TEXT[] NOT NULL DEFAULT ARRAY[]::TEXT[],
    temperature_c NUMERIC(6,2),
    relative_humidity_pct NUMERIC(6,2),
    value_fingerprint TEXT,
    previous_value_fingerprint TEXT,
    first_seen_at_utc TIMESTAMPTZ,
    first_seen_run_id TEXT,
    raw_file TEXT,
    model_run_time_utc TIMESTAMPTZ CHECK (model_run_time_utc IS NULL),
    UNIQUE (location_id, source_id, valid_time_utc, revision)
);

-- 7. Official SEASON-LEVEL GASTAT values, never hourly or per location.
CREATE TABLE IF NOT EXISTS hajj_statistics (
    statistic_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    season_id INTEGER NOT NULL REFERENCES hajj_seasons(season_id),
    metric_code TEXT NOT NULL CHECK (metric_code IN (
        'total_pilgrims','internal_pilgrims','external_pilgrims','male_pilgrims','female_pilgrims'
    )),
    metric_value BIGINT NOT NULL CHECK (metric_value >= 0),
    unit TEXT NOT NULL DEFAULT 'pilgrims',
    geographic_scope TEXT NOT NULL DEFAULT 'hajj_season_total_saudi_arabia',
    temporal_scope TEXT NOT NULL DEFAULT 'whole Hajj season (not hourly, not daily)',
    source TEXT NOT NULL DEFAULT 'gastat',
    data_type TEXT NOT NULL DEFAULT 'seasonal_statistic' CHECK (data_type = 'seasonal_statistic'),
    official_source_id TEXT,
    source_url TEXT,
    source_title TEXT,
    source_kind TEXT,
    publication_date DATE,
    data_basis TEXT,
    verification_status TEXT,
    metric_context_sources JSONB NOT NULL DEFAULT '[]'::jsonb,
    numeric_presence_sources JSONB NOT NULL DEFAULT '[]'::jsonb,
    season_context_sources JSONB NOT NULL DEFAULT '[]'::jsonb,
    human_review TEXT,
    retrieved_at_utc TIMESTAMPTZ,
    extraction_method TEXT,
    UNIQUE (season_id, metric_code, geographic_scope)
);

-- 8. THI outputs (src/processing/calculate_thi.py). Compute only from is_valid = TRUE readings.
-- No risk_level column: no human heat-risk thresholds are adopted (docs/thi_method.md section 8).
CREATE TABLE IF NOT EXISTS heat_stress_results (
    result_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    weather_id BIGINT NOT NULL UNIQUE REFERENCES weather_readings(weather_id),
    thi_value NUMERIC(9,3) NOT NULL,
    formula_reference TEXT,
    calculated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

COMMENT ON COLUMN heat_stress_results.thi_value IS
    'THI in degrees Celsius: THI = Ta - 0.55*(1 - 0.01*RH)*(Ta - 14.5) (docs/thi_method.md)';
COMMENT ON COLUMN weather_readings.timestamp_utc IS
    'Valid hour in UTC (data_contract.md timestamp_utc). Historical records only.';
COMMENT ON COLUMN forecast_revisions.valid_time_utc IS
    'Hour the forecast describes, UTC (data_contract.md valid_time_utc).';
COMMENT ON COLUMN forecast_revisions.model_run_time_utc IS
    'Always NULL: not reported by the Forecast API; never filled from retrieval time.';

-- Optional "latest forecast" view suggested in data_contract.md section 8c:
-- the highest revision per (site, source/model, valid hour).
CREATE OR REPLACE VIEW latest_forecast AS
SELECT DISTINCT ON (location_id, source_id, valid_time_utc)
    forecast_revision_id, location_id, source_id, valid_time_utc, revision,
    temperature_c, relative_humidity_pct, first_seen_at_utc, first_seen_run_id,
    model_run_time_utc
FROM forecast_revisions
ORDER BY location_id, source_id, valid_time_utc, revision DESC;

CREATE INDEX IF NOT EXISTS idx_weather_time ON weather_readings (timestamp_utc);
CREATE INDEX IF NOT EXISTS idx_weather_location_time ON weather_readings (location_id, timestamp_utc);
CREATE INDEX IF NOT EXISTS idx_stats_season ON hajj_statistics (season_id);
CREATE INDEX IF NOT EXISTS idx_forecast_location_time ON forecast_revisions (location_id, valid_time_utc);

COMMIT;

-- Expected schema: 8 tables, 8 foreign keys, 1 view (latest_forecast).
-- No weather readings are inserted by this file.
SELECT location_key, location_name, latitude, longitude FROM locations ORDER BY location_id;
