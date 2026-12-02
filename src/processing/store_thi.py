"""Calculate THI for stored historical readings and save it in heat_stress_results (Member 3).

Status: WRITTEN, tested by tests/test_transformations.py (offline, fake connection) and
tests/test_store_thi_integration.py (needs TEST_DATABASE_URL).

Where it sits in the pipeline:
    ingestion (Member 1) -> cleaning.py + validation.py (Member 3)
    -> src/database upsert_weather_readings (Member 2) -> weather_readings
    -> THIS MODULE -> heat_stress_results -> dashboard (Member 4)

What it does, in one transaction:
    1. Reads every valid row of weather_readings (is_valid = TRUE).
    2. Calculates THI with src.processing.calculate_thi.calculate_thi (docs/thi_method.md),
       rounded half up to 3 decimals (as PostgreSQL rounds NUMERIC), the precision of
       heat_stress_results.thi_value NUMERIC(9,3). A Decimal is sent, so the stored value is
       exactly the one compared on the next run.
    3. UPSERTs one row per weather_id (UNIQUE in sql/hajj_schema.sql):
         - new reading           -> inserted
         - THI or formula changed -> updated, calculated_at set to NOW()
         - same THI              -> left untouched (calculated_at keeps its first value)
       Running it twice in a row therefore changes nothing the second time (idempotent).
    4. Removes THI rows whose reading is no longer valid. THI is derived data: if a reading was
       later corrected to invalid (for example a re-collection returned a missing value), its old
       THI would be wrong. The check thi_from_invalid_readings in sql/data_quality_checks.sql
       must stay 0. Readings themselves are never deleted or changed here.

Not done here (by design):
    - Forecasts: heat_stress_results references weather_readings only. THI for
      forecast_revisions is waiting for a team decision (column or view).
    - No risk categories (docs/thi_method.md section 8).

Command line (DATABASE_URL from the environment, see src/database/connection.py):
    python -m src.processing.store_thi
Prints one JSON summary. Exit code 0 on success, 1 on any error.
"""

from __future__ import annotations

import json
import sys
from dataclasses import asdict, dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Iterable, List, Optional, Tuple

from src.processing.calculate_thi import FORMULA_REFERENCE, calculate_thi

THI_STEP = Decimal("0.001")  # heat_stress_results.thi_value is NUMERIC(9,3)

SELECT_VALID_READINGS_SQL = """
SELECT weather_id, temperature_c, relative_humidity_pct
FROM weather_readings
WHERE is_valid
ORDER BY weather_id
"""

UPSERT_THI_SQL = """
INSERT INTO heat_stress_results (weather_id, thi_value, formula_reference)
VALUES (%s, %s, %s)
ON CONFLICT (weather_id) DO UPDATE SET
    thi_value = EXCLUDED.thi_value,
    formula_reference = EXCLUDED.formula_reference,
    calculated_at = NOW()
WHERE (heat_stress_results.thi_value, heat_stress_results.formula_reference)
      IS DISTINCT FROM (EXCLUDED.thi_value, EXCLUDED.formula_reference)
RETURNING (xmax = 0) AS inserted
"""

DELETE_THI_OF_INVALID_READINGS_SQL = """
DELETE FROM heat_stress_results h
USING weather_readings w
WHERE h.weather_id = w.weather_id
  AND NOT w.is_valid
RETURNING h.weather_id
"""


@dataclass(frozen=True)
class ThiResult:
    readings: int = 0
    inserted: int = 0
    updated: int = 0
    unchanged: int = 0
    removed_for_invalid_readings: int = 0


def thi_rows(readings: Iterable[Tuple]) -> List[Tuple[int, Decimal, str]]:
    """(weather_id, temperature_c, relative_humidity_pct) -> (weather_id, thi_value, formula_reference).

    Values may arrive as Decimal from PostgreSQL NUMERIC columns; they are converted to float.
    A valid reading always has both values (CHECK chk_valid_weather_reading), so a None here
    means the database broke its own rule, and calculate_thi raises instead of guessing.
    """
    rows = []
    for weather_id, temperature, humidity in readings:
        if temperature is None or humidity is None:
            raise ValueError(f"weather_id {weather_id} is marked valid but has a missing value")
        thi = calculate_thi(float(temperature), float(humidity))
        # Inputs have 2 decimals (NUMERIC(6,2)), so the exact THI has at most 6. Cutting float noise
        # at 9 decimals first makes halves like 21.4625 round up, exactly as PostgreSQL ROUND does
        # in the forecast view (sql/migrations/002_forecast_thi_view.sql).
        thi = Decimal(f"{thi:.9f}").quantize(THI_STEP, rounding=ROUND_HALF_UP)
        rows.append((weather_id, thi, FORMULA_REFERENCE))
    return rows


def store_thi(conn) -> ThiResult:
    """Calculate and UPSERT THI for every valid stored reading. One transaction."""
    inserted = updated = 0
    with conn.transaction(), conn.cursor() as cur:
        cur.execute(SELECT_VALID_READINGS_SQL)
        rows = thi_rows(cur.fetchall())
        for row in rows:
            cur.execute(UPSERT_THI_SQL, row)
            result = cur.fetchone()
            if result is not None:
                inserted += bool(result[0])
                updated += not result[0]
        cur.execute(DELETE_THI_OF_INVALID_READINGS_SQL)
        removed = len(cur.fetchall())
    return ThiResult(
        readings=len(rows),
        inserted=inserted,
        updated=updated,
        unchanged=len(rows) - inserted - updated,
        removed_for_invalid_readings=removed,
    )


def main(argv: Optional[List[str]] = None) -> int:
    from src.database.connection import connect, database_url, redact_url

    summary = {}
    try:
        url = database_url()
        summary["database"] = redact_url(url)
        with connect(url) as conn:
            summary["heat_stress_results"] = asdict(store_thi(conn))
    except Exception as exc:  # report and exit non-zero; the transaction was rolled back
        summary["error"] = f"{type(exc).__name__}: {exc}"
        print(json.dumps(summary, indent=2))
        return 1
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
