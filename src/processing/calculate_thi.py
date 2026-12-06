"""Temperature-Humidity Index (THI), discomfort-index form.

Formula (Giles et al., 1990, the form of Thom's 1959 discomfort index that uses
air temperature and relative humidity only):

    THI = Ta - 0.55 * (1 - 0.01 * RH) * (Ta - 14.5)

Units:
    Ta  air temperature, degrees Celsius
    RH  relative humidity, percent, 0 to 100 inclusive
    THI output in degrees Celsius

Limits (also in docs/thi_method.md):
    - Does not include sunlight, wind, clothing, physical activity, or individual health.
    - Output is an environmental indicator, not a medical diagnosis.
    - Do not use livestock THI formulas or thresholds for humans.

Status: WRITTEN, tested by tests/test_thi.py (formula) and tests/test_transformations.py
(add_thi_column on the committed ERA5-Land sample). Pipeline integration with PostgreSQL: NOT STARTED.
"""

import math


def calculate_thi(temperature_c: float, relative_humidity_pct: float) -> float:
    """Return THI in degrees Celsius for one observation.

    Raises ValueError for non-finite temperature, or humidity outside 0-100.
    """
    if not math.isfinite(temperature_c):
        raise ValueError(f"temperature_c must be finite, got {temperature_c!r}")
    if not math.isfinite(relative_humidity_pct):
        raise ValueError(f"relative_humidity_pct must be finite, got {relative_humidity_pct!r}")
    if not 0.0 <= relative_humidity_pct <= 100.0:
        raise ValueError(f"relative_humidity_pct must be within 0-100, got {relative_humidity_pct!r}")

    return temperature_c - 0.55 * (1.0 - 0.01 * relative_humidity_pct) * (temperature_c - 14.5)


# ---------------------------------------------------------------- whole tables (Member 3, Stage 3)

FORMULA_REFERENCE = "THI = Ta - 0.55*(1 - 0.01*RH)*(Ta - 14.5); Giles et al. (1990) form of Thom (1959); docs/thi_method.md"


def add_thi_column(df):
    """Return a copy of a validated DataFrame with a new column `thi_c` (degrees Celsius).

    THI is calculated only where is_valid is True (docs/data_contract.md section 3).
    Rows that are not valid get NaN: no THI is made up for a missing or flagged value.
    The input must come from src.processing.validation.validate_weather_frame.
    """
    import pandas as pd

    out = df.copy()
    valid = out["is_valid"].astype(bool)
    out["thi_c"] = float("nan")
    out.loc[valid, "thi_c"] = [
        calculate_thi(float(t), float(rh))
        for t, rh in zip(out.loc[valid, "temperature_c"], out.loc[valid, "relative_humidity_pct"])
    ]
    out["thi_c"] = pd.to_numeric(out["thi_c"]).astype("float64")

    from src.processing.schemas import check_thi  # Pandera contract (src/processing/schemas.py)

    check_thi(out)
    return out
