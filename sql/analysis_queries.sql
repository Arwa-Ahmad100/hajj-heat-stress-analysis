-- Status: TESTED. 2026-12-01, on the 72-row ERA5-Land sample: Query 1 returned 72 rows;
--         Query 2 returned 3 rows (24 readings per site). Query 1 also ran in pgAdmin (72 rows).
--         Environment: temporary PostgreSQL 19.0 (Postgres.app) instance, not the team database.

-- Query 1: 6-Hour Moving Average
-- ERA5-Land historical weather

SELECT
    l.location_name,
    w.timestamp_utc,
    w.temperature_c,
    ROUND(
        AVG(w.temperature_c) OVER (
            PARTITION BY w.location_id, w.source_id
            ORDER BY w.timestamp_utc
            RANGE BETWEEN INTERVAL '5 hours' PRECEDING
            AND CURRENT ROW
        ), 2
    ) AS moving_avg_6h
FROM weather_readings w
JOIN locations l
    ON w.location_id = l.location_id
JOIN weather_sources s
    ON w.source_id = s.source_id
WHERE w.is_valid = TRUE
  AND s.model = 'era5_land'
  AND s.data_type = 'historical'
ORDER BY l.location_name, w.timestamp_utc;

-- Query 2: Temperature Summary by Location
-- Historical ERA5-Land Data

SELECT
    l.location_name,
    COUNT(*) AS total_readings,
    ROUND(AVG(w.temperature_c), 2) AS avg_temperature,
    MAX(w.temperature_c) AS max_temperature,
    MIN(w.temperature_c) AS min_temperature
FROM weather_readings w
JOIN locations l
    ON w.location_id = l.location_id
JOIN weather_sources s
    ON w.source_id = s.source_id
WHERE w.is_valid = TRUE
  AND s.model = 'era5_land'
  AND s.data_type = 'historical'
GROUP BY l.location_name
ORDER BY avg_temperature DESC;
