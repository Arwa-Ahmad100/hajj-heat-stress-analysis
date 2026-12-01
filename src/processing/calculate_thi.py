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

Status: WRITTEN, tested by tests/test_thi.py. Live-data validation: NOT STARTED.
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
