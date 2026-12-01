# THI method

> **Status:** Formula implemented in `src/processing/calculate_thi.py` and tested in `tests/test_thi.py`. Validation against real collected data: NOT STARTED.

## 1. Formula used

    THI = Ta - 0.55 × (1 - 0.01 × RH) × (Ta - 14.5)

| Symbol | Meaning | Unit | Valid range |
|---|---|---|---|
| Ta | Air temperature | °C | finite number |
| RH | Relative humidity | % | 0 to 100 inclusive |
| THI | Temperature-Humidity Index (discomfort form) | °C | output |

## 2. Why this formula

- The project proposal and the instructor's Idea #15 both name THI. Replacing it with another index is outside the approved scope.
- Thom (1959) introduced the discomfort index, which combined dry-bulb and wet-bulb temperatures. Our data does not include wet-bulb temperature.
- The Giles et al. (1990) form uses only air temperature and relative humidity. This matches the variables we collect (`temperature_2m`, `relative_humidity_2m`).

## 3. Sources

1. **Origin:** Thom, E. C. (1959). The Discomfort Index. *Weatherwise*, 12(2), 57–61. DOI: 10.1080/00431672.1959.9926960. Checked as a bibliographic record in Scilit. The full text has not been read yet.
2. **Form used:** Giles, B. D., Balafoutis, C., & Maheras, P. (1990). Bibliographic details (title, journal, pages) **not yet verified**. This entry must be completed from the original publication before the final report.
3. **Use in a software package** (supporting only, not a primary source): the `thermofeel` documentation describes the same Giles form, in Kelvin, and cites Thom (1959) as the origin.

## 4. Excluded formulas

- **Livestock THI** (`Tdb - [0.55 - 0.55·RH/100]·(Tdb - 58)`, with Tdb in °F). Designed for cattle. It must not be used for humans, and its thresholds must not be used either.

## 5. Validation rules

- Humidity outside 0–100, or non-finite temperature or humidity, raises an error. Such records must be rejected or flagged in the pipeline (Phase 3).
- Output is in °C. Keep the unit in the database column name or metadata.

## 6. Test cases

Hand-calculated in `tests/test_thi.py`:

| Ta (°C) | RH (%) | Arithmetic | THI (°C) |
|---|---|---|---|
| 40 | 50 | 40 − 0.55 × 0.50 × 25.5 | 32.9875 |
| 30 | 0 | 30 − 0.55 × 1.00 × 15.5 | 21.475 |
| 35 | 80 | 35 − 0.55 × 0.20 × 20.5 | 32.745 |
| 30 | 100 | 30 − 0.55 × 0.00 × 15.5 | 30 |
| 14.5 | any | correction term is zero | 14.5 |

A second implementation using exact fractions is compared across a grid of values.

## 7. Limits (must appear in the report)

- Does not include solar radiation, wind, clothing, physical activity, or body characteristics.
- Does not represent an individual's medical risk.
- It is an environmental indicator for comparison and planning.

## 8. Risk categories

**None are adopted.** The proposal stated that risk thresholds would come from a published source. No verified human-use threshold has been adopted yet. Until a source is read and cited, the system reports THI values and comparisons only. A candidate source (Epstein & Moran, 2006, a review that includes discomfort categories) has been identified but **not yet read or verified**.
