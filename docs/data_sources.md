# Data sources

> **Status:** Source A (Open-Meteo Historical) was checked against live responses on 2026-12-01: a technical smoke test (Task 1.1), a model comparison (Task 1.2, `docs/model_selection.md`), and the collection of Hajj seasons 1444–1446 with ERA5-Land (Task 1.3, `docs/hajj_season_collection.md`). All other sources are **not verified yet**.
>
> History: an earlier sandbox could not reach `api.open-meteo.com` (HTTP 403 at CONNECT). The first live calls were made from a team member's machine on 2026-12-01.

A source becomes operational only after a real response has been saved in `data/samples/` and its fields and units have been recorded below.

## Source status

| ID | Source | Purpose | Documentation | Verified response | Status |
|---|---|---|---|---|---|
| A | Open-Meteo Historical Weather API | Past Hajj seasons, backfill | https://open-meteo.com/en/docs/historical-weather-api | `data/samples/open_meteo_historical_*_2024-06-01_2024-06-02.json` (2026-12-01) | VERIFIED AGAINST SOURCE for `temperature_2m` and `relative_humidity_2m`, hourly, 3 sites, 2-day smoke test |
| B | Open-Meteo Forecast API | Hourly updates (main recurring source) | https://open-meteo.com/en/docs | `data/samples/open_meteo_forecast_ecmwf_ifs_*_sample.json` (2026-12-01) | VERIFIED AGAINST SOURCE for `temperature_2m` and `relative_humidity_2m` with `models=ecmwf_ifs`, 3 sites, 72 hours; see `docs/forecast_collection.md` |
| B2 | Open-Meteo Single Runs API | Forecast issue (model run) time, if needed | https://open-meteo.com/en/docs/single-runs-api | none | NOT STARTED |
| B3 | Open-Meteo Previous Runs API | Lead-time comparison only (not issue time) | https://open-meteo.com/en/docs/previous-runs-api | none | NOT STARTED |
| C | NASA POWER hourly API | Comparison of T2M and RH2M | https://power.larc.nasa.gov/docs/services/api/temporal/hourly/ | `data/samples/nasa_power_mina_20250603_20250609_utc_sample.json` (2026-12-01) | VERIFIED AGAINST SOURCE for `T2M` and `RH2M` with `time-standard=UTC`, 3 sites, Hajj seasons 1444–1446; see `docs/nasa_power.md` |
| D | GASTAT Hajj statistics | Seasonal official totals | https://www.stats.gov.sa/ | `data/samples/gastat_hajj_statistics.csv` (2026-12-01) | VERIFIED AGAINST SOURCE: 5 metrics × 3 seasons, all `metric_context_verified` against 6 official releases and PDFs (no XLSX/CSV or API exists); see `docs/gastat_hajj_statistics.md` |
| E | Saudi Open Data Portal | Optional, only if an endpoint works | https://open.data.gov.sa/ | not tested | NOT STARTED |

## Coordinates

**Status: VERIFIED AGAINST SOURCE (GeoNames and OpenStreetMap Nominatim, accessed 2026-12-01).** Code: `src/ingestion/locations.py`.

### Three kinds of coordinate

| Kind | Meaning | Example |
|---|---|---|
| **Landmark point** | One feature inside a site | Al-Khayf Mosque in Mina; Jabal al-Rahmah in Arafat |
| **Area or place point** | The single point a gazetteer stores for a named place. It is **not** a computed centroid or a boundary. | GeoNames or OSM place node for "Muzdalifah" |
| **Representative point** | The point **we chose** to request weather for | The values in the table below |

Each site is an area. No official boundary polygon has been obtained, so no centroid has been computed.

### Representative points (used in requests)

| Site | Latitude | Longitude | Source of the point |
|---|---|---|---|
| Mina | 21.413333 | 39.893889 | GeoNames 103915 "Miná", PPL (populated place), N 21°24′48″ E 39°53′38″ |
| Muzdalifah | 21.367778 | 39.942500 | GeoNames 410077 "Muzdalifah", SRLG (religious site), N 21°22′04″ E 39°56′33″ |
| Arafat | 21.353611 | 39.978889 | GeoNames 411337 "‘Arafāt", SRLG (religious site), N 21°21′13″ E 39°58′44″ |

### Reference points compared (distances computed with the haversine formula)

| Site | Reference point | Kind | Lat, Lon | Distance from our point |
|---|---|---|---|---|
| Mina | OSM node 7758270150 "منى" (place=suburb) | place point | 21.4153556, 39.8925058 | 0.27 km |
| Mina | Wikipedia "Mina, Saudi Arabia": Al-Khayf Mosque | landmark | 21.4152722, 39.8777972 | 1.7 km |
| Muzdalifah | OSM node 4543956102 "مزدلفة" (place=suburb) | place point | 21.3863464, 39.9151466 | **3.5 km** |
| Muzdalifah | GeoNames 108992 "Al Muzdalifah" (LAREA, area) | place point | 21.41667, 39.86667 | not used, see below |
| Arafat | OSM way 1377422823 "عرفات" (landuse=religious) | area (bounding box 21.3332–21.3793, 39.9562–39.9971) | — | our point lies **inside** the bounding box |
| Arafat | OSM node 1236463804 "جبل الرحمة" (natural=peak) | landmark | 21.3547998, 39.9841015 | 0.55 km |
| Arafat | Wikipedia "Mount Arafat" | landmark | 21.35472, 39.98389 | 0.53 km |

### Muzdalifah: why the sources differ, and what we decided

- The two gazetteer points for Muzdalifah are 3.5 km apart. GeoNames 410077 sits nearer Arafat, and the OSM place node sits nearer Mina (3.7 km from our Mina point). Neither one is a boundary centroid, so neither is "the centre" of Muzdalifah.
- GeoNames 410077 has a recorded edit dated 2019-10-10, which changed it from a populated place (PPL) to a religious site (RLG) and moved it 5.9 km.
- GeoNames 108992 "Al Muzdalifah" (area) lies north-west of Mina, not between Mina and Arafat, so it was not used. GeoNames 108527 "Jabal ‘Arafāt" (N 21°20′00″ E 40°00′00″) is a rounded value. GeoNames 108528 "Sahl Arafāt" and OSM node 11870275779 "سهل عرفات" lie 7–8 km north of Jabal al-Rahmah.
- **Sensitivity check (2026-12-01).** Both Muzdalifah points were requested from the Historical API with the same parameters, and both returned **the same grid cell** (21.335676, 39.908257) and the same hourly values at 12:00 UTC on 2024-06-01 (41.2–41.3 °C, 21 %). Only the elevation used for downscaling differed: 313 m versus 319 m. With `cell_selection=nearest`, both points also returned one common cell (21.405973, 39.94898).
- **Decision:** keep GeoNames 410077 as the representative point. Its coordinates were not changed. The choice between the two points does not change which grid cell is used with the current settings. Revisit this if an official boundary becomes available.

## Open-Meteo Historical Weather API (source A)

### What the documentation says (read 2026-12-01)

Source: https://open-meteo.com/en/docs/historical-weather-api

- **Data sources:** ECMWF IFS (9 km, 2017 to present, updated every 6 hours with no delay); ERA5 (0.25°, about 25 km, from 1940, 5-day delay); ERA5-Land (0.1°, about 11 km, from 1950, 5-day delay); and others (ERA5-Ensemble, CERRA for Europe, IFS Analysis Long-Window).
- **Default model selection:** "Best Match combines IFS HRES, ERA5 and ERA5-Land seamlessly." The page does not state how the combination is done.
- **`cell_selection`:** the values are `land` (default), `sea`, and `nearest`. The default `land` "finds a suitable grid-cell on land with similar elevation to the requested coordinates using a 90-meter digital elevation model". `nearest` "selects the nearest possible grid-cell".
- **Returned `latitude`/`longitude`:** the centre of the grid cell used, which "might be a few kilometres away from the requested coordinate".
- **Returned `elevation`:** the elevation from a 90 m digital elevation model, used for statistical downscaling. It is **not** the grid cell's own elevation.
- **Variables:** `temperature_2m` (air temperature at 2 m, °C) and `relative_humidity_2m` (%) are both **instant** values at the indicated hour, not means over the previous hour.
- **Timezone:** default GMT. `utc_offset_seconds` is fixed for the whole response, and timestamps are ISO 8601 without an offset.

### What we observed (live, 2026-12-01)

- **Endpoint:** `https://archive-api.open-meteo.com/v1/archive`
- **Accepted parameters:** `models=` and `cell_selection=` are accepted by `/v1/archive` (HTTP 200 for `best_match`, `era5`, `era5_land`, `ecmwf_ifs`).
- **Grid cells:** with the default selection, Mina's request returned the same grid cell and the same 12:00 value as `models=ecmwf_ifs` (21.405973, 39.857143; 40.0 °C for the test point). `era5` returned a different cell (21.5, 40.0) and a different value (41.6 °C). This first check suggested that best_match used IFS. **Task 1.2 confirmed it for 2023–2025** (identical in every hour, at all 3 sites and in all 3 seasons). Before 2017, best_match returns ERA5-Land values but still reports the IFS grid cell. See `docs/model_selection.md`, section 3.5.
- **Explicit defaults:** the collector sends `models=best_match` and `cell_selection=land` explicitly. The Mina response with these explicit parameters is identical to the earlier response without them.

### Grid-cell values are not station measurements

The API returns a **modeled value for a grid cell**, adjusted to the elevation of the requested point. It is not a thermometer reading at Mina, Muzdalifah, or Arafat. It cannot show differences within a site (for example between tents and roads), and it does not include local effects such as crowding, asphalt, or shade. All reports must call these values "modeled grid-cell values".

The cell size depends on the model, so not all Open-Meteo data is 9 km:
- ECMWF IFS: 9 km.
- ERA5-Land: 0.1° grid (native 9 km), about 11 × 10 km at this latitude.
- ERA5: 0.25° grid (native 31 km), about 28 × 26 km.

With `best_match`, the size depends on which model is used for the period. See `docs/model_selection.md`.

### Technical smoke test (not a Hajj-season analysis)

The period 2024-06-01 to 2024-06-02 was used **only** to check that the API, the parser, and the quality checks work. It was **not** chosen as a Hajj date, and its values must not be used as findings about Hajj heat stress.

**Parameters:** `latitude`, `longitude` (representative point), `start_date=2024-06-01`, `end_date=2024-06-02`, `hourly=temperature_2m,relative_humidity_2m`, `timezone=GMT`, `models=best_match`, `cell_selection=land`.

**Response structure:**
- Top-level keys: `latitude`, `longitude`, `generationtime_ms`, `utc_offset_seconds`, `timezone`, `timezone_abbreviation`, `elevation`, `hourly_units`, `hourly`.
- `hourly_units`: `time` = `iso8601`, `temperature_2m` = `°C`, `relative_humidity_2m` = `%`.
- `hourly` has three parallel arrays. Time looks like `2024-06-01T00:00` (UTC, because `utc_offset_seconds` is 0). Humidity is an integer, and temperature has one decimal.

| Site | Requested point | Grid cell centre | Distance | Elevation used for downscaling | Hours | Valid | Missing | Temperature °C | RH % |
|---|---|---|---|---|---|---|---|---|---|
| Mina | 21.413333, 39.893889 | 21.405973, 39.857143 | 3.89 km | 351 m | 48 | 48 | 0 | 27.1 – 41.5 | 19 – 54 |
| Muzdalifah | 21.367778, 39.942500 | 21.335676, 39.908257 | 5.03 km | 313 m | 48 | 48 | 0 | 28.0 – 42.6 | 17 – 57 |
| Arafat | 21.353611, 39.978889 | 21.335676, 40.000000 | 2.96 km | 304 m | 48 | 48 | 0 | 28.2 – 44.0 | 8 – 53 |

The three sites map to three different grid cells. Muzdalifah's cell centre is 5 km from the requested point, because `cell_selection=land` chooses by elevation as well as by distance.

**Error behaviour:** a request with `end_date` before `start_date` returned HTTP 400 with `{"error": true, "reason": "End-date must be larger or equals than start-date"}`.

**Saved files (produced by `src/ingestion/open_meteo_historical.py`, retrieved 2026-12-01 06:37 UTC):**
- `data/samples/open_meteo_historical_{mina,muzdalifah,arafat}_2024-06-01_2024-06-02.json`. The `response` object is the API body unchanged. The `metadata` object records the purpose, endpoint, request URL and parameters, HTTP status, retrieval time, coordinate source, requested point, grid cell, distance, and elevation.
- `data/samples/open_meteo_historical_quality_summary_2024-06-01_2024-06-02.json`. It records 144 received, 144 valid, 0 missing, 0 invalid, 0 duplicate timestamps, the date range, the source, the retrieval times, and the records per site.
- The Mina sample was compared with an independent request made earlier the same day, and the hourly arrays are identical.

### Not yet verified

- Which model best_match uses for each period. Hajj seasons before 2017 cannot use IFS, according to the documentation table. Decide whether to pin one model for consistency across years.
- Behaviour for long date ranges and for Hajj-season dates. Hajj dates must come from a documented calendar source before use.

## Field and unit notes

- Open-Meteo Historical: `temperature_2m` (°C) and `relative_humidity_2m` (%) were confirmed in live responses and in the documentation on 2026-12-01. `apparent_temperature` and `wind_speed_10m` were not requested.
- Open-Meteo Forecast: `temperature_2m` (°C) and `relative_humidity_2m` (%) were confirmed live on 2026-12-01 (`ecmwf_ifs`, `ecmwf_ifs025`, `best_match`). The response has no model-run field. The collector uses `forecast_hours=72` (72 hours from the current UTC hour). Errors observed: `forecast_days=17` and `forecast_hours=385` give HTTP 400 (allowed ranges 0-16 and 0-384), and an unknown model gives HTTP 400. `forecast_hours=0` returns HTTP 200 with no hours.
- NASA POWER: `T2M` (`C`) and `RH2M` (`%`) were confirmed live on 2026-12-01.
  - The API defaults to **LST**; we always request `time-standard=UTC`.
  - Fill value `-999.0`.
  - Grid: MERRA-2 0.5° × 0.625°. All three sites fall in one cell, so their values are identical, and the reported elevation is 592.96 m.
  - No numeric rate limit is published.
  - Whether an hourly value is an instant or a mean is not stated in the docs read (see `docs/nasa_power.md`, section 6.3).
- GASTAT: no machine-readable file was found. The values come from official releases and PDFs, are kept in `data/reference/gastat_hajj_official_values.csv`, and are checked automatically against the retrieved source text. Unit: pilgrims (persons). Seasonal national totals only.

## Limits, licence, and fair use

- **Open-Meteo (all free APIs).** Source: https://open-meteo.com/en/terms, read 2026-12-01.
  - The free tier is for non-commercial use only. Public research at public institutions and educational content are listed as non-commercial.
  - Limits: fewer than 600 calls per minute, 5,000 per hour, 10,000 per day, and 300,000 per month.
  - Licence: CC BY 4.0, so attribution to Open-Meteo is required.
  - Observed response headers matched these limits: `X-RateLimit-Limit: 600.0` and `X-RateLimit-Window: 60`. A 2-day, 2-variable request had `X-RateLimit-Cost: 1.0`.
- **OpenStreetMap / Nominatim** (used for coordinate checks only): data © OpenStreetMap contributors, ODbL 1.0.
- Other sources: not documented yet. Do not assume numbers.
