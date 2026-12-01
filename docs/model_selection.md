# Task 1.2: Historical model selection and Hajj season dates

> **Status:** Research and live experiments done on 2026-12-01.
>
> **Team decision (after review):** ERA5-Land (`era5_land`) is the primary source for historical Hajj-season analysis. ECMWF IFS (`ecmwf_ifs`) is used only as an additional comparison. The decision is applied in Task 1.3.

## 1. Hajj season dates (Gregorian)

### Sources

| Hijri year | 1 Dhu al-Hijjah | Day of Arafah (9 Dhu al-Hijjah) | Official announcement (Saudi Supreme Court, reported by Saudi Gazette citing the Saudi Press Agency) | Umm al-Qura calendar (van Gent table: 10 Dhu al-Hijjah) |
|---|---|---|---|---|
| 1443 | Thu 30 Jun 2022 | **Fri 8 Jul 2022** | https://saudigazette.com.sa/article/622394 "Arafat Day on Friday, July 8; Eid Al-Adha on Saturday" | 9 Jul 2022 (consistent) |
| 1444 | Mon 19 Jun 2023 | **Tue 27 Jun 2023** | https://saudigazette.com.sa/article/633482 "Supreme Court: Arafat Day falls on June 27; Eid Al-Adha on June 28" | 28 Jun 2023 (consistent) |
| 1445 | Fri 7 Jun 2024 | **Sat 15 Jun 2024** | https://saudigazette.com.sa/article/643395 "Supreme Court: Standing at Arafat is on June 15 and Eid Al-Adha on June 16" | 16 Jun 2024 (consistent) |
| 1446 | Wed 28 May 2025 | **Thu 5 Jun 2025** | https://saudigazette.com.sa/article/652200 "Supreme Court announces Arafat Day on June 5, first day of Eid Al-Adha on June 6" | 6 Jun 2025 (consistent) |
| 1447 | — | Tue 26 May 2026 | https://saudigazette.com.sa/article/661414 (headline only, not read in full) | 27 May 2026 (consistent) |

Notes:
- The religious dates for Dhu al-Hijjah are set by the Saudi Supreme Court after crescent sighting. The Umm al-Qura calendar is calculated, and van Gent notes that Dhu al-Hijjah dates "are often adjusted by the religious authorities ... after reported sightings". For 1443–1447 the two agree. **The Supreme Court announcement is the primary source.**
- Umm al-Qura reference: R. H. van Gent, "The Principal Islamic Days of Observance according to the Umm al-Qura Calendar", https://webspace.science.uu.nl/~gent0113/islam/ummalqura_principal.htm (read 2026-12-01).
- The Wikipedia "Hajj" article lists the same Arafah dates, citing van Gent. It is a secondary source only.
- 8 Dhu al-Hijjah (Tarwiyah) and 13 Dhu al-Hijjah (the last day at Mina) are **derived** by day count from 1 Dhu al-Hijjah. They are not quoted from an announcement.
- Official SPA, GASTAT, Umm al-Qura, and Ministry of Hajj pages could not be read by automated fetch (pages rendered by JavaScript, or HTTP 502). Before the final report, a team member should open one SPA announcement per season in a browser and record its URL.

### Proposed comparison seasons (Hajj days 8–13 Dhu al-Hijjah)

| Season | Hajj days (local dates) | Why |
|---|---|---|
| 1444 AH | 26 Jun – 1 Jul 2023 | recent; after 2017 (every model available); announcement verified |
| 1445 AH | 14 – 19 Jun 2024 | same |
| 1446 AH | 4 – 9 Jun 2025 | same |

1447 AH (around 25–30 May 2026) is also in the archive and could replace or extend one of them. Hajj moves about 11 days earlier each Gregorian year, so the seasons fall at different points in early summer. This is a real limit on comparing seasons.

**Time zone:** Hajj days are local days (`Asia/Riyadh`, UTC+3). The experiment below requested whole **UTC** days, which run from 03:00 local time to 02:59 the next day. A real season collection must convert local dates to UTC, starting at 21:00 UTC on the previous day (section 6).

## 2. What the documentation says about the models

| | ECMWF IFS (`ecmwf_ifs`) | ERA5 (`era5`) | ERA5-Land (`era5_land`) | Best match (`best_match`) |
|---|---|---|---|---|
| **What it is** | Operational weather-forecast model output, archived by Open-Meteo [OM-H] | Reanalysis: "combines model data with observations ... into a globally complete and consistent dataset" [CDS-ERA5] | "Replaying the land component of the ECMWF ERA5 climate reanalysis". Observations are "not directly used" [CDS-L] | A combination: "combines IFS HRES, ERA5 and ERA5-Land seamlessly" [OM-H]. The method is not stated. |
| **Spatial resolution** | 9 km [OM-H] | 0.25° grid on the Copernicus Climate Data Store (CDS) [CDS-ERA5]. Native 31 km (TL639) [ECMWF-ERA5] | 0.1° grid; "Native resolution is 9 km" [CDS-L] | depends on the source model used |
| **Temporal resolution** | hourly [OM-H] | hourly [CDS-ERA5] | hourly [CDS-L] | hourly |
| **Availability** | 2017 to present [OM-H] | 1940 to present, about 5 days behind [CDS-ERA5] | 1950 to present, about 5 days behind [OM-H, CDS-L] | 1940 to present |
| **Model version over time** | Operational models are upgraded. Open-Meteo's historical-forecast page says such archives are "not suitable for long time series due to model version changes over time" [OM-HF] | Produced with one IFS cycle (CY41R2), and reanalysis uses "a fixed NWP system" [ECMWF-ERA5] | Forced by ERA5, with a lapse-rate elevation correction of temperature and humidity [CDS-L, MS2021] | changes source by period (section 3) |
| **T2m / RH2m** | both returned (tested) | both returned (tested) | both returned (tested). Whether RH is derived from dewpoint is **not stated** on the pages read. | both returned |

Size of the regular grids at latitude 21.4°: 0.1° is about 11.1 km × 10.4 km; 0.25° is about 27.8 km × 25.9 km. **Not all Open-Meteo data is 9 km**, and the resolution differs by model:
- IFS: 9 km [OM-H].
- ERA5-Land: native 9 km, but delivered on a 0.1° grid (about 11 × 10 km here).
- ERA5: native 31 km, delivered on a 0.25° grid (about 28 × 26 km here).

With best_match, the resolution depends on which model it uses for the period.

References:
- [OM-H] https://open-meteo.com/en/docs/historical-weather-api
- [OM-HF] https://open-meteo.com/en/docs/historical-forecast-api
- [CDS-ERA5] https://cds.climate.copernicus.eu/datasets/reanalysis-era5-single-levels
- [CDS-L] https://cds.climate.copernicus.eu/datasets/reanalysis-era5-land
- [ECMWF-ERA5] https://confluence.ecmwf.int/display/CKB/ERA5%3A+data+documentation (all read 2026-12-01)
- [MS2021] Muñoz-Sabater, J. et al. (2021). ERA5-Land: a state-of-the-art global reanalysis dataset for land applications. *Earth Syst. Sci. Data*, 13, 4349–4383. https://doi.org/10.5194/essd-13-4349-2021
- [H2020] Hersbach, H., Bell, B., Berrisford, P., et al. (43 authors) (2020). The ERA5 global reanalysis. *Q. J. R. Meteorol. Soc.*, 146(730), 1999–2049. https://doi.org/10.1002/qj.3803. The publisher page returned HTTP 403, so the details were verified from the Crossref record (https://api.crossref.org/works/10.1002/qj.3803) on 2026-12-01.

## 3. Live experiments (2026-12-01)

Code: `scripts/compare_historical_models.py`. It reuses the Task 1.1 collector and changes only `models`.
- Results: `data/samples/model_comparison_summary.json`.
- Raw responses: `data/raw/model_comparison/` (not committed).
- Common parameters: `hourly=temperature_2m,relative_humidity_2m`, `timezone=GMT`, `cell_selection=land`.
- Period: 6 UTC days per season (section 1). Requests: 3 seasons × 3 sites × 5 models = 45.

### 3.1 Completeness

All 45 responses: HTTP 200, 144 hourly records each, 0 missing, 0 invalid.

### 3.2 Grid cell returned per model (the same in all three seasons)

| Site | best_match | ecmwf_ifs | era5 | era5_land (= era5_seamless) |
|---|---|---|---|---|
| Mina | 21.405973, 39.857143 (3.9 km) | same as best_match | 21.50, 40.00 (14.6 km) | 21.40, 39.90 (1.6 km) |
| Muzdalifah | 21.335676, 39.908257 (5.0 km) | same | **21.25, 40.00** (14.4 km) | **21.40, 39.90** (5.7 km) |
| Arafat | 21.335676, 40.000000 (3.0 km) | same | **21.25, 40.00** (11.7 km) | 21.40, 40.00 (5.6 km) |
| Distinct cells for the 3 sites | 3 | 3 | **2** | **2** |

- Under ERA5, Muzdalifah and Arafat share one cell.
- Under ERA5-Land, Mina and Muzdalifah share one cell.
- When two sites share a cell, their values still differ slightly, because Open-Meteo adjusts each one to the 90 m elevation of the requested point. **That difference comes only from the elevation adjustment, not from separate model data.**

### 3.3 Values versus best_match (mean absolute difference over 144 hours)

| Season | Site | ecmwf_ifs ΔT / ΔRH | era5 ΔT / ΔRH | era5_land ΔT / ΔRH |
|---|---|---|---|---|
| 1444 | Mina | 0 / 0 | 1.86 °C / 3.3 % | 1.02 °C / 3.8 % |
| 1444 | Muzdalifah | 0 / 0 | 1.56 / 3.7 | 1.42 / 4.4 |
| 1444 | Arafat | 0 / 0 | 1.64 / 4.1 | 1.25 / 3.3 |
| 1445 | Mina | 0 / 0 | 2.35 / 8.1 | 0.90 / 6.1 |
| 1445 | Muzdalifah | 0 / 0 | 1.93 / 7.8 | 1.02 / 6.7 |
| 1445 | Arafat | 0 / 0 | 1.81 / 7.8 | 1.13 / 7.5 |
| 1446 | Mina | 0 / 0 | 2.09 / 7.3 | 1.27 / 5.1 |
| 1446 | Muzdalifah | 0 / 0 | 1.74 / 6.8 | 1.32 / 4.8 |
| 1446 | Arafat | 0 / 0 | 1.77 / 6.2 | 1.30 / 4.7 |

- **best_match was identical to ecmwf_ifs** (100 % of hours, every season and site). **era5_seamless was identical to era5_land** for T and RH, which matches the documentation ("merging temperature and humidity from ERA5-Land").
- ERA5 shows higher mean temperatures (about +1.5 to +2.3 °C) and smaller hourly extremes of humidity. This fits a coarser grid that smooths the terrain.
- **A difference between models does not show that one is wrong.** They are different products at different resolutions, centred on different cells, and nothing here was compared against a station observation.

### 3.4 Effect on comparing the three sites (mean temperature over the 6 days)

| Season | best_match / IFS | era5 | era5_land |
|---|---|---|---|
| 1444 | Arafat 36.77 > Muzdalifah 36.42 > Mina 35.55 | Arafat 37.80 > Muzdalifah 37.75 > Mina 37.36 | Arafat 36.37 > Muzdalifah 35.06 > Mina 34.81 |
| 1445 | Arafat 36.17 > Muzdalifah 35.91 > Mina 35.66 | **Mina 37.90** > Arafat 37.73 > Muzdalifah 37.68 | Arafat 36.67 > Muzdalifah 35.59 > Mina 35.34 |
| 1446 | Arafat 35.56 > Muzdalifah 35.45 > Mina 35.07 | Arafat 37.00 > Muzdalifah 36.96 > Mina 36.74 | Arafat 36.05 > Muzdalifah 34.45 > Mina 34.20 |

The model changes the grid cells, the size of the differences between sites, and in one case (ERA5, 1445) the order of the sites. Differences between sites smaller than the differences between models (about 1–2 °C) should not be presented as robust findings.

### 3.5 Behaviour before 2017 (Mina, single days)

| Request | Result |
|---|---|
| `ecmwf_ifs`, 2016-09-10 | HTTP 200, but **all 24 values null** |
| `ecmwf_ifs`, 2017-01-01 | HTTP 200, 24 values |
| `best_match`, 2016-09-10 | values **equal to era5_land** (40.3 °C at 12 UTC), but the response reports the **IFS grid cell** (21.405973, 39.857143) |
| `best_match`, 2010-11-15 | same: values equal era5_land, and the IFS coordinates are reported |
| `ecmwf_ifs_analysis_long_window`, `era5_ensemble` | accepted (HTTP 200) |
| `models=not_a_model` | HTTP 400 `Invalid value ...` |

So best_match **silently changes its source model** between periods, and its returned coordinates do not show which model produced the values. With best_match, our grid-cell metadata may be misleading for seasons before 2017.

## 4. Recommendation (for team decision, not applied)

**Use `era5_land` as the main model for comparing Hajj seasons.** Keep `ecmwf_ifs` (2017 onwards) as a sensitivity check.

Reasons:
1. **Consistency across seasons.** One product with one production method for every year (a replay of the land component of ERA5, which itself uses a fixed IFS cycle). best_match changes its source by period, and operational IFS changes model versions over time.
2. **Transparent provenance.** With an explicit `models=era5_land`, the stored grid cell and values come from the named model. With best_match they may not (section 3.5).
3. **Finest consistent grid.** 0.1° (native 9 km), hourly, with an elevation correction. ERA5 at 0.25° puts Muzdalifah and Arafat in one cell and smooths extremes.
4. **Coverage.** 1950 to present, so any Hajj season can be added later with the same method.

Limits to state in the report:
- Mina and Muzdalifah fall in **the same ERA5-Land cell**. Differences between those two sites come only from the elevation adjustment. Present site comparisons as indicative, and report the shared cell.
- ERA5-Land does not assimilate observations directly. It is still modeled data for a grid cell, not a measurement on site.
- About 5 days of latency. This does not matter for past seasons.
- The best_match collection from Task 1.1 (2024-06-01 to 2024-06-02) stays valid as a smoke test, but it is IFS-based and must not be mixed with ERA5-Land records in one analysis.

Alternative if the team prefers 3 separate cells: `ecmwf_ifs` for seasons from 2017 onwards only, accepting changes in model version.

## 5. What would change in the collector if `era5_land` is adopted (not done yet)

1. `MODEL_SELECTION = "era5_land"` in `src/ingestion/open_meteo_historical.py`, or better, a `--model` option with `era5_land` as the default.
2. Add a `model` field to every record and to the data contract (`docs/data_contract.md`). Add it to the UPSERT key as well, so values from different models are never overwritten by each other: `(location_id, source_id, model, timestamp_utc)`.
3. Treat a response in which **all** values are null as a failed request, not as a valid empty result (section 3.5).
4. Add a season option that converts local Hajj dates (`Asia/Riyadh`) to a UTC request range (from 21:00 UTC on the previous day).
5. Update the tests (`build_params`, record fields) and regenerate the smoke-test samples with the chosen model.
6. Add a `hajj_seasons` reference file or table with the dates and source URLs from section 1.
