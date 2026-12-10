-- Status: TESTED. 2026-12-01, after sql/hajj_schema.sql: 72 rows (24 per site), all valid;
--         second run: still 72 rows (idempotent). Values match the source CSV (72 of 72).
--         Environment: temporary PostgreSQL 19.0 (Postgres.app) instance, not the team database.
-- REAL MODEL-DERIVED historical weather SAMPLE from Member 1 CSV (not station observations).
-- SOURCE: data/samples/hajj_1446_era5_land_arafah_day_sample.csv, 72 hourly rows, 24 per site.
-- RUN ONLY AFTER sql/hajj_schema.sql, in the database hajj_heat_stress_v2.
-- Idempotent: running it again updates the same source/model/hour rows, not duplicates.
-- The date below identifies the season's Gregorian year only; boundaries are intentionally unknown.
BEGIN;
INSERT INTO hajj_seasons (season_key, hijri_year, gregorian_year)
VALUES ('1446', 1446, 2025)
ON CONFLICT (season_key) DO NOTHING;

INSERT INTO weather_sources (source_name, model, data_type)
VALUES ('open-meteo-historical', 'era5_land', 'historical')
ON CONFLICT (source_name, model, data_type) DO NOTHING;

WITH input (
    location_key, hajj_season, dhu_al_hijjah_day,
    source_name, model, data_type, timestamp_utc,
    temperature_c, relative_humidity_pct, is_valid,
    quality_issues, grid_cell_latitude, grid_cell_longitude,
    elevation_used_for_downscaling_m, retrieved_at_utc
) AS (
VALUES
  ('arafat', 1446, 9, 'open-meteo-historical', 'era5_land', 'historical', '2025-06-04T21:00:00+00:00', 31.2, 41.0, TRUE, NULL, 21.400002, 40.0, 304.0, '2026-12-01T06:57:12.361151+00:00'),
  ('arafat', 1446, 9, 'open-meteo-historical', 'era5_land', 'historical', '2025-06-04T22:00:00+00:00', 31.3, 40.0, TRUE, NULL, 21.400002, 40.0, 304.0, '2026-12-01T06:57:12.361151+00:00'),
  ('arafat', 1446, 9, 'open-meteo-historical', 'era5_land', 'historical', '2025-06-04T23:00:00+00:00', 30.9, 38.0, TRUE, NULL, 21.400002, 40.0, 304.0, '2026-12-01T06:57:12.361151+00:00'),
  ('arafat', 1446, 9, 'open-meteo-historical', 'era5_land', 'historical', '2025-06-05T00:00:00+00:00', 30.6, 36.0, TRUE, NULL, 21.400002, 40.0, 304.0, '2026-12-01T06:57:12.361151+00:00'),
  ('arafat', 1446, 9, 'open-meteo-historical', 'era5_land', 'historical', '2025-06-05T01:00:00+00:00', 30.6, 33.0, TRUE, NULL, 21.400002, 40.0, 304.0, '2026-12-01T06:57:12.361151+00:00'),
  ('arafat', 1446, 9, 'open-meteo-historical', 'era5_land', 'historical', '2025-06-05T02:00:00+00:00', 30.4, 30.0, TRUE, NULL, 21.400002, 40.0, 304.0, '2026-12-01T06:57:12.361151+00:00'),
  ('arafat', 1446, 9, 'open-meteo-historical', 'era5_land', 'historical', '2025-06-05T03:00:00+00:00', 30.2, 26.0, TRUE, NULL, 21.400002, 40.0, 304.0, '2026-12-01T06:57:12.361151+00:00'),
  ('arafat', 1446, 9, 'open-meteo-historical', 'era5_land', 'historical', '2025-06-05T04:00:00+00:00', 30.7, 22.0, TRUE, NULL, 21.400002, 40.0, 304.0, '2026-12-01T06:57:12.361151+00:00'),
  ('arafat', 1446, 9, 'open-meteo-historical', 'era5_land', 'historical', '2025-06-05T05:00:00+00:00', 32.8, 18.0, TRUE, NULL, 21.400002, 40.0, 304.0, '2026-12-01T06:57:12.361151+00:00'),
  ('arafat', 1446, 9, 'open-meteo-historical', 'era5_land', 'historical', '2025-06-05T06:00:00+00:00', 34.6, 14.0, TRUE, NULL, 21.400002, 40.0, 304.0, '2026-12-01T06:57:12.361151+00:00'),
  ('arafat', 1446, 9, 'open-meteo-historical', 'era5_land', 'historical', '2025-06-05T07:00:00+00:00', 37.1, 10.0, TRUE, NULL, 21.400002, 40.0, 304.0, '2026-12-01T06:57:12.361151+00:00'),
  ('arafat', 1446, 9, 'open-meteo-historical', 'era5_land', 'historical', '2025-06-05T08:00:00+00:00', 38.9, 9.0, TRUE, NULL, 21.400002, 40.0, 304.0, '2026-12-01T06:57:12.361151+00:00'),
  ('arafat', 1446, 9, 'open-meteo-historical', 'era5_land', 'historical', '2025-06-05T09:00:00+00:00', 40.3, 9.0, TRUE, NULL, 21.400002, 40.0, 304.0, '2026-12-01T06:57:12.361151+00:00'),
  ('arafat', 1446, 9, 'open-meteo-historical', 'era5_land', 'historical', '2025-06-05T10:00:00+00:00', 41.4, 9.0, TRUE, NULL, 21.400002, 40.0, 304.0, '2026-12-01T06:57:12.361151+00:00'),
  ('arafat', 1446, 9, 'open-meteo-historical', 'era5_land', 'historical', '2025-06-05T11:00:00+00:00', 41.9, 10.0, TRUE, NULL, 21.400002, 40.0, 304.0, '2026-12-01T06:57:12.361151+00:00'),
  ('arafat', 1446, 9, 'open-meteo-historical', 'era5_land', 'historical', '2025-06-05T12:00:00+00:00', 41.9, 11.0, TRUE, NULL, 21.400002, 40.0, 304.0, '2026-12-01T06:57:12.361151+00:00'),
  ('arafat', 1446, 9, 'open-meteo-historical', 'era5_land', 'historical', '2025-06-05T13:00:00+00:00', 41.3, 13.0, TRUE, NULL, 21.400002, 40.0, 304.0, '2026-12-01T06:57:12.361151+00:00'),
  ('arafat', 1446, 9, 'open-meteo-historical', 'era5_land', 'historical', '2025-06-05T14:00:00+00:00', 40.3, 16.0, TRUE, NULL, 21.400002, 40.0, 304.0, '2026-12-01T06:57:12.361151+00:00'),
  ('arafat', 1446, 9, 'open-meteo-historical', 'era5_land', 'historical', '2025-06-05T15:00:00+00:00', 38.7, 19.0, TRUE, NULL, 21.400002, 40.0, 304.0, '2026-12-01T06:57:12.361151+00:00'),
  ('arafat', 1446, 9, 'open-meteo-historical', 'era5_land', 'historical', '2025-06-05T16:00:00+00:00', 36.8, 24.0, TRUE, NULL, 21.400002, 40.0, 304.0, '2026-12-01T06:57:12.361151+00:00'),
  ('arafat', 1446, 9, 'open-meteo-historical', 'era5_land', 'historical', '2025-06-05T17:00:00+00:00', 35.4, 28.0, TRUE, NULL, 21.400002, 40.0, 304.0, '2026-12-01T06:57:12.361151+00:00'),
  ('arafat', 1446, 9, 'open-meteo-historical', 'era5_land', 'historical', '2025-06-05T18:00:00+00:00', 34.3, 31.0, TRUE, NULL, 21.400002, 40.0, 304.0, '2026-12-01T06:57:12.361151+00:00'),
  ('arafat', 1446, 9, 'open-meteo-historical', 'era5_land', 'historical', '2025-06-05T19:00:00+00:00', 33.3, 34.0, TRUE, NULL, 21.400002, 40.0, 304.0, '2026-12-01T06:57:12.361151+00:00'),
  ('arafat', 1446, 9, 'open-meteo-historical', 'era5_land', 'historical', '2025-06-05T20:00:00+00:00', 33.8, 32.0, TRUE, NULL, 21.400002, 40.0, 304.0, '2026-12-01T06:57:12.361151+00:00'),
  ('mina', 1446, 9, 'open-meteo-historical', 'era5_land', 'historical', '2025-06-04T21:00:00+00:00', 28.6, 49.0, TRUE, NULL, 21.400002, 39.90001, 351.0, '2026-12-01T06:57:13.686690+00:00'),
  ('mina', 1446, 9, 'open-meteo-historical', 'era5_land', 'historical', '2025-06-04T22:00:00+00:00', 28.5, 48.0, TRUE, NULL, 21.400002, 39.90001, 351.0, '2026-12-01T06:57:13.686690+00:00'),
  ('mina', 1446, 9, 'open-meteo-historical', 'era5_land', 'historical', '2025-06-04T23:00:00+00:00', 28.2, 48.0, TRUE, NULL, 21.400002, 39.90001, 351.0, '2026-12-01T06:57:13.686690+00:00'),
  ('mina', 1446, 9, 'open-meteo-historical', 'era5_land', 'historical', '2025-06-05T00:00:00+00:00', 28.0, 46.0, TRUE, NULL, 21.400002, 39.90001, 351.0, '2026-12-01T06:57:13.686690+00:00'),
  ('mina', 1446, 9, 'open-meteo-historical', 'era5_land', 'historical', '2025-06-05T01:00:00+00:00', 28.0, 43.0, TRUE, NULL, 21.400002, 39.90001, 351.0, '2026-12-01T06:57:13.686690+00:00'),
  ('mina', 1446, 9, 'open-meteo-historical', 'era5_land', 'historical', '2025-06-05T02:00:00+00:00', 28.0, 40.0, TRUE, NULL, 21.400002, 39.90001, 351.0, '2026-12-01T06:57:13.686690+00:00'),
  ('mina', 1446, 9, 'open-meteo-historical', 'era5_land', 'historical', '2025-06-05T03:00:00+00:00', 27.7, 38.0, TRUE, NULL, 21.400002, 39.90001, 351.0, '2026-12-01T06:57:13.686690+00:00'),
  ('mina', 1446, 9, 'open-meteo-historical', 'era5_land', 'historical', '2025-06-05T04:00:00+00:00', 28.3, 34.0, TRUE, NULL, 21.400002, 39.90001, 351.0, '2026-12-01T06:57:13.686690+00:00'),
  ('mina', 1446, 9, 'open-meteo-historical', 'era5_land', 'historical', '2025-06-05T05:00:00+00:00', 30.0, 30.0, TRUE, NULL, 21.400002, 39.90001, 351.0, '2026-12-01T06:57:13.686690+00:00'),
  ('mina', 1446, 9, 'open-meteo-historical', 'era5_land', 'historical', '2025-06-05T06:00:00+00:00', 32.9, 21.0, TRUE, NULL, 21.400002, 39.90001, 351.0, '2026-12-01T06:57:13.686690+00:00'),
  ('mina', 1446, 9, 'open-meteo-historical', 'era5_land', 'historical', '2025-06-05T07:00:00+00:00', 35.7, 14.0, TRUE, NULL, 21.400002, 39.90001, 351.0, '2026-12-01T06:57:13.686690+00:00'),
  ('mina', 1446, 9, 'open-meteo-historical', 'era5_land', 'historical', '2025-06-05T08:00:00+00:00', 37.5, 11.0, TRUE, NULL, 21.400002, 39.90001, 351.0, '2026-12-01T06:57:13.686690+00:00'),
  ('mina', 1446, 9, 'open-meteo-historical', 'era5_land', 'historical', '2025-06-05T09:00:00+00:00', 39.1, 10.0, TRUE, NULL, 21.400002, 39.90001, 351.0, '2026-12-01T06:57:13.686690+00:00'),
  ('mina', 1446, 9, 'open-meteo-historical', 'era5_land', 'historical', '2025-06-05T10:00:00+00:00', 40.2, 10.0, TRUE, NULL, 21.400002, 39.90001, 351.0, '2026-12-01T06:57:13.686690+00:00'),
  ('mina', 1446, 9, 'open-meteo-historical', 'era5_land', 'historical', '2025-06-05T11:00:00+00:00', 40.8, 11.0, TRUE, NULL, 21.400002, 39.90001, 351.0, '2026-12-01T06:57:13.686690+00:00'),
  ('mina', 1446, 9, 'open-meteo-historical', 'era5_land', 'historical', '2025-06-05T12:00:00+00:00', 40.7, 12.0, TRUE, NULL, 21.400002, 39.90001, 351.0, '2026-12-01T06:57:13.686690+00:00'),
  ('mina', 1446, 9, 'open-meteo-historical', 'era5_land', 'historical', '2025-06-05T13:00:00+00:00', 40.1, 15.0, TRUE, NULL, 21.400002, 39.90001, 351.0, '2026-12-01T06:57:13.686690+00:00'),
  ('mina', 1446, 9, 'open-meteo-historical', 'era5_land', 'historical', '2025-06-05T14:00:00+00:00', 39.0, 17.0, TRUE, NULL, 21.400002, 39.90001, 351.0, '2026-12-01T06:57:13.686690+00:00'),
  ('mina', 1446, 9, 'open-meteo-historical', 'era5_land', 'historical', '2025-06-05T15:00:00+00:00', 37.4, 21.0, TRUE, NULL, 21.400002, 39.90001, 351.0, '2026-12-01T06:57:13.686690+00:00'),
  ('mina', 1446, 9, 'open-meteo-historical', 'era5_land', 'historical', '2025-06-05T16:00:00+00:00', 35.3, 27.0, TRUE, NULL, 21.400002, 39.90001, 351.0, '2026-12-01T06:57:13.686690+00:00'),
  ('mina', 1446, 9, 'open-meteo-historical', 'era5_land', 'historical', '2025-06-05T17:00:00+00:00', 33.8, 31.0, TRUE, NULL, 21.400002, 39.90001, 351.0, '2026-12-01T06:57:13.686690+00:00'),
  ('mina', 1446, 9, 'open-meteo-historical', 'era5_land', 'historical', '2025-06-05T18:00:00+00:00', 32.7, 34.0, TRUE, NULL, 21.400002, 39.90001, 351.0, '2026-12-01T06:57:13.686690+00:00'),
  ('mina', 1446, 9, 'open-meteo-historical', 'era5_land', 'historical', '2025-06-05T19:00:00+00:00', 31.6, 38.0, TRUE, NULL, 21.400002, 39.90001, 351.0, '2026-12-01T06:57:13.686690+00:00'),
  ('mina', 1446, 9, 'open-meteo-historical', 'era5_land', 'historical', '2025-06-05T20:00:00+00:00', 31.2, 38.0, TRUE, NULL, 21.400002, 39.90001, 351.0, '2026-12-01T06:57:13.686690+00:00'),
  ('muzdalifah', 1446, 9, 'open-meteo-historical', 'era5_land', 'historical', '2025-06-04T21:00:00+00:00', 28.8, 49.0, TRUE, NULL, 21.400002, 39.90001, 313.0, '2026-12-01T06:57:13.776258+00:00'),
  ('muzdalifah', 1446, 9, 'open-meteo-historical', 'era5_land', 'historical', '2025-06-04T22:00:00+00:00', 28.8, 48.0, TRUE, NULL, 21.400002, 39.90001, 313.0, '2026-12-01T06:57:13.776258+00:00'),
  ('muzdalifah', 1446, 9, 'open-meteo-historical', 'era5_land', 'historical', '2025-06-04T23:00:00+00:00', 28.4, 48.0, TRUE, NULL, 21.400002, 39.90001, 313.0, '2026-12-01T06:57:13.776258+00:00'),
  ('muzdalifah', 1446, 9, 'open-meteo-historical', 'era5_land', 'historical', '2025-06-05T00:00:00+00:00', 28.3, 46.0, TRUE, NULL, 21.400002, 39.90001, 313.0, '2026-12-01T06:57:13.776258+00:00'),
  ('muzdalifah', 1446, 9, 'open-meteo-historical', 'era5_land', 'historical', '2025-06-05T01:00:00+00:00', 28.2, 43.0, TRUE, NULL, 21.400002, 39.90001, 313.0, '2026-12-01T06:57:13.776258+00:00'),
  ('muzdalifah', 1446, 9, 'open-meteo-historical', 'era5_land', 'historical', '2025-06-05T02:00:00+00:00', 28.2, 40.0, TRUE, NULL, 21.400002, 39.90001, 313.0, '2026-12-01T06:57:13.776258+00:00'),
  ('muzdalifah', 1446, 9, 'open-meteo-historical', 'era5_land', 'historical', '2025-06-05T03:00:00+00:00', 28.0, 38.0, TRUE, NULL, 21.400002, 39.90001, 313.0, '2026-12-01T06:57:13.776258+00:00'),
  ('muzdalifah', 1446, 9, 'open-meteo-historical', 'era5_land', 'historical', '2025-06-05T04:00:00+00:00', 28.6, 34.0, TRUE, NULL, 21.400002, 39.90001, 313.0, '2026-12-01T06:57:13.776258+00:00'),
  ('muzdalifah', 1446, 9, 'open-meteo-historical', 'era5_land', 'historical', '2025-06-05T05:00:00+00:00', 30.3, 30.0, TRUE, NULL, 21.400002, 39.90001, 313.0, '2026-12-01T06:57:13.776258+00:00'),
  ('muzdalifah', 1446, 9, 'open-meteo-historical', 'era5_land', 'historical', '2025-06-05T06:00:00+00:00', 33.1, 21.0, TRUE, NULL, 21.400002, 39.90001, 313.0, '2026-12-01T06:57:13.776258+00:00'),
  ('muzdalifah', 1446, 9, 'open-meteo-historical', 'era5_land', 'historical', '2025-06-05T07:00:00+00:00', 35.9, 14.0, TRUE, NULL, 21.400002, 39.90001, 313.0, '2026-12-01T06:57:13.776258+00:00'),
  ('muzdalifah', 1446, 9, 'open-meteo-historical', 'era5_land', 'historical', '2025-06-05T08:00:00+00:00', 37.8, 11.0, TRUE, NULL, 21.400002, 39.90001, 313.0, '2026-12-01T06:57:13.776258+00:00'),
  ('muzdalifah', 1446, 9, 'open-meteo-historical', 'era5_land', 'historical', '2025-06-05T09:00:00+00:00', 39.3, 10.0, TRUE, NULL, 21.400002, 39.90001, 313.0, '2026-12-01T06:57:13.776258+00:00'),
  ('muzdalifah', 1446, 9, 'open-meteo-historical', 'era5_land', 'historical', '2025-06-05T10:00:00+00:00', 40.5, 10.0, TRUE, NULL, 21.400002, 39.90001, 313.0, '2026-12-01T06:57:13.776258+00:00'),
  ('muzdalifah', 1446, 9, 'open-meteo-historical', 'era5_land', 'historical', '2025-06-05T11:00:00+00:00', 41.0, 11.0, TRUE, NULL, 21.400002, 39.90001, 313.0, '2026-12-01T06:57:13.776258+00:00'),
  ('muzdalifah', 1446, 9, 'open-meteo-historical', 'era5_land', 'historical', '2025-06-05T12:00:00+00:00', 41.0, 12.0, TRUE, NULL, 21.400002, 39.90001, 313.0, '2026-12-01T06:57:13.776258+00:00'),
  ('muzdalifah', 1446, 9, 'open-meteo-historical', 'era5_land', 'historical', '2025-06-05T13:00:00+00:00', 40.4, 15.0, TRUE, NULL, 21.400002, 39.90001, 313.0, '2026-12-01T06:57:13.776258+00:00'),
  ('muzdalifah', 1446, 9, 'open-meteo-historical', 'era5_land', 'historical', '2025-06-05T14:00:00+00:00', 39.3, 17.0, TRUE, NULL, 21.400002, 39.90001, 313.0, '2026-12-01T06:57:13.776258+00:00'),
  ('muzdalifah', 1446, 9, 'open-meteo-historical', 'era5_land', 'historical', '2025-06-05T15:00:00+00:00', 37.6, 22.0, TRUE, NULL, 21.400002, 39.90001, 313.0, '2026-12-01T06:57:13.776258+00:00'),
  ('muzdalifah', 1446, 9, 'open-meteo-historical', 'era5_land', 'historical', '2025-06-05T16:00:00+00:00', 35.6, 27.0, TRUE, NULL, 21.400002, 39.90001, 313.0, '2026-12-01T06:57:13.776258+00:00'),
  ('muzdalifah', 1446, 9, 'open-meteo-historical', 'era5_land', 'historical', '2025-06-05T17:00:00+00:00', 34.0, 32.0, TRUE, NULL, 21.400002, 39.90001, 313.0, '2026-12-01T06:57:13.776258+00:00'),
  ('muzdalifah', 1446, 9, 'open-meteo-historical', 'era5_land', 'historical', '2025-06-05T18:00:00+00:00', 33.0, 34.0, TRUE, NULL, 21.400002, 39.90001, 313.0, '2026-12-01T06:57:13.776258+00:00'),
  ('muzdalifah', 1446, 9, 'open-meteo-historical', 'era5_land', 'historical', '2025-06-05T19:00:00+00:00', 31.9, 38.0, TRUE, NULL, 21.400002, 39.90001, 313.0, '2026-12-01T06:57:13.776258+00:00'),
  ('muzdalifah', 1446, 9, 'open-meteo-historical', 'era5_land', 'historical', '2025-06-05T20:00:00+00:00', 31.5, 38.0, TRUE, NULL, 21.400002, 39.90001, 313.0, '2026-12-01T06:57:13.776258+00:00')
)
INSERT INTO weather_readings (
    location_id, source_id, season_id, dhu_al_hijjah_day,
    timestamp_utc, temperature_c, relative_humidity_pct, is_valid, quality_issues,
    grid_cell_latitude, grid_cell_longitude, elevation_used_for_downscaling_m,
    retrieved_at_utc
)
SELECT
    l.location_id, ws.source_id, hs.season_id, i.dhu_al_hijjah_day,
    i.timestamp_utc::timestamptz, i.temperature_c, i.relative_humidity_pct,
    i.is_valid,
    COALESCE(string_to_array(NULLIF(i.quality_issues, ''), '; '), ARRAY[]::TEXT[]),
    i.grid_cell_latitude, i.grid_cell_longitude, i.elevation_used_for_downscaling_m,
    i.retrieved_at_utc::timestamptz
FROM input i
JOIN locations l ON l.location_key = i.location_key
JOIN weather_sources ws
  ON ws.source_name = i.source_name AND ws.model = i.model AND ws.data_type = i.data_type
JOIN hajj_seasons hs ON hs.hijri_year = i.hajj_season
ON CONFLICT (location_id, source_id, timestamp_utc) DO UPDATE SET
    season_id = EXCLUDED.season_id,
    dhu_al_hijjah_day = EXCLUDED.dhu_al_hijjah_day,
    temperature_c = EXCLUDED.temperature_c,
    relative_humidity_pct = EXCLUDED.relative_humidity_pct,
    is_valid = EXCLUDED.is_valid,
    quality_issues = EXCLUDED.quality_issues,
    grid_cell_latitude = EXCLUDED.grid_cell_latitude,
    grid_cell_longitude = EXCLUDED.grid_cell_longitude,
    elevation_used_for_downscaling_m = EXCLUDED.elevation_used_for_downscaling_m,
    retrieved_at_utc = EXCLUDED.retrieved_at_utc;
COMMIT;

-- Verify exactly 72 hours for THIS sample and check its model/source.
SELECT l.location_name, ws.source_name, ws.model, COUNT(*) AS hourly_records,
       COUNT(*) FILTER (WHERE w.is_valid) AS valid_records
FROM weather_readings w
JOIN locations l ON l.location_id = w.location_id
JOIN weather_sources ws ON ws.source_id = w.source_id
WHERE ws.source_name = 'open-meteo-historical' AND ws.model = 'era5_land'
  AND w.timestamp_utc >= TIMESTAMPTZ '2025-06-04 21:00:00+00'
  AND w.timestamp_utc < TIMESTAMPTZ '2025-06-05 21:00:00+00'
GROUP BY l.location_name, ws.source_name, ws.model
ORDER BY l.location_name;
