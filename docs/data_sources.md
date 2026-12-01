# Data sources

> **Status:** Documentation only. **No source has been verified against a live response yet.** The sandbox used to prepare this file could not reach `api.open-meteo.com` (HTTP 403 at CONNECT), so no API call was executed there.

A source becomes operational only after a real response has been saved in `data/samples/` and its fields and units have been recorded below.

## Source status

| ID | Source | Purpose | Documentation | Verified response | Status |
|---|---|---|---|---|---|
| A | Open-Meteo Historical Weather API | Past Hajj seasons, backfill | https://open-meteo.com/en/docs/historical-weather-api | none | NOT STARTED |
| B | Open-Meteo Forecast API | Hourly updates (main recurring source) | https://open-meteo.com/en/docs | none | NOT STARTED |
| B2 | Open-Meteo Single Runs API | Forecast issue (model run) time, if needed | https://open-meteo.com/en/docs/single-runs-api | none | NOT STARTED |
| B3 | Open-Meteo Previous Runs API | Lead-time comparison only (not issue time) | https://open-meteo.com/en/docs/previous-runs-api | none | NOT STARTED |
| C | NASA POWER hourly API | Comparison of T2M and RH2M | https://power.larc.nasa.gov/docs/services/api/temporal/hourly/ | none | NOT STARTED |
| D | GASTAT Hajj statistics | Seasonal official totals | https://www.stats.gov.sa/ | no file downloaded | NOT STARTED |
| E | Saudi Open Data Portal | Optional, only if an endpoint works | https://open.data.gov.sa/ | not tested | NOT STARTED |

## Field and unit notes

Fields to check against the official documentation and a real response before use:

- Open-Meteo: `temperature_2m` (°C by default), `relative_humidity_2m` (%), `apparent_temperature`, `wind_speed_10m`. Confirm unit parameters and the `timezone` behaviour.
- NASA POWER: `T2M`, `RH2M`. Confirm units, timestamp convention, spatial resolution, and request limits.
- GASTAT: column names unknown until a real file is downloaded.

## Coordinates

**Not verified.** The coordinates of Mina, Muzdalifah, and Arafat must come from a reliable source, recorded here with the source name and access date. No coordinate has been assumed.

| Location | Latitude | Longitude | Source | Date checked |
|---|---|---|---|---|
| Mina | pending | pending | pending | pending |
| Muzdalifah | pending | pending | pending | pending |
| Arafat | pending | pending | pending | pending |

## Limits and fair use

Not documented yet. Record the per-source limits here after reading the official pages. Do not assume numbers.
