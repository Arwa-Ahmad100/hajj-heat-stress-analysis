"""Offline tests for the read-only database check script (fake cursor, no database)."""

from scripts import dashboard_database_check as check
from src.processing.calculate_thi import calculate_thi


class FakeCursor:
    def __init__(self, rows):
        self.rows = rows
        self.calls = []

    def execute(self, sql, params=None):
        self.calls.append((sql, params))

    def fetchall(self):
        return self.rows


def test_thi_recalculation_accepts_values_within_rounding():
    stored = round(calculate_thi(35.0, 40.0), 3)
    cursor = FakeCursor([(35.0, 40.0, stored)])
    result = check.thi_recalculation(cursor)
    assert result == {"checked": 1, "mismatches": 0, "largest_difference": result["largest_difference"]}
    assert result["largest_difference"] <= 0.0005


def test_thi_recalculation_flags_a_wrong_stored_value():
    cursor = FakeCursor([(35.0, 40.0, 99.0)])
    result = check.thi_recalculation(cursor)
    assert result["mismatches"] == 1


def test_season_coverage_marks_incomplete_sites_and_only_uses_read_queries():
    # One site with 24 distinct hours in the first season window; everything else is absent.
    cursor = FakeCursor([("mina", 24, 24, 24)])
    result = check.season_coverage(cursor, check.HISTORICAL, "test")
    first_key = next(iter(result["seasons"]))
    mina = result["seasons"][first_key]["mina"]
    assert mina["readings"] == 24 and mina["complete"] is False
    assert result["seasons"][first_key]["arafat"]["readings"] == 0
    assert all(sql.lstrip().upper().startswith("SELECT") for sql, _ in cursor.calls)
