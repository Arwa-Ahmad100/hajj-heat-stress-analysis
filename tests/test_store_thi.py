"""Tests for src/processing/store_thi.py (Member 3). Offline: a fake connection replays the
answers PostgreSQL would give, so no database is needed.
"""

from contextlib import contextmanager
from decimal import Decimal

import pytest

from src.processing import store_thi as st
from src.processing.calculate_thi import FORMULA_REFERENCE, calculate_thi


class FakeCursor:
    def __init__(self, readings, existing, invalid_with_thi):
        self.readings = readings                  # rows for SELECT_VALID_READINGS_SQL
        self.existing = existing                  # {weather_id: thi already stored}
        self.invalid_with_thi = invalid_with_thi  # weather_ids the DELETE would remove
        self.executed = []
        self._result = None

    def execute(self, sql, params=None):
        self.executed.append((sql, params))
        if sql is st.SELECT_VALID_READINGS_SQL:
            self._result = list(self.readings)
        elif sql is st.UPSERT_THI_SQL:
            weather_id, thi, _ = params
            if weather_id not in self.existing:
                self.existing[weather_id] = thi
                self._result = [(True,)]           # inserted (xmax = 0)
            elif self.existing[weather_id] != thi:
                self.existing[weather_id] = thi
                self._result = [(False,)]          # updated
            else:
                self._result = []                  # WHERE ... IS DISTINCT FROM: no row returned
        elif sql is st.DELETE_THI_OF_INVALID_READINGS_SQL:
            self._result = [(w,) for w in self.invalid_with_thi]
        else:
            raise AssertionError(f"unexpected SQL: {sql}")

    def fetchall(self):
        return self._result

    def fetchone(self):
        return self._result[0] if self._result else None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeConn:
    def __init__(self, readings, existing=None, invalid_with_thi=()):
        self.cur = FakeCursor(readings, dict(existing or {}), list(invalid_with_thi))
        self.transactions = 0

    @contextmanager
    def transaction(self):
        self.transactions += 1
        yield

    def cursor(self):
        return self.cur


# Values as PostgreSQL NUMERIC columns return them
READINGS = [(1, Decimal("40.00"), Decimal("50.00")), (2, Decimal("30.00"), Decimal("0.00"))]


def test_thi_rows_use_the_formula_rounded_to_numeric_9_3():
    rows = st.thi_rows(READINGS)
    # 40 - 0.55*0.50*25.5 = 32.9875 -> 32.988 ; 30 - 0.55*1.00*15.5 = 21.475
    assert rows == [(1, Decimal("32.988"), FORMULA_REFERENCE), (2, Decimal("21.475"), FORMULA_REFERENCE)]


def test_valid_reading_with_missing_value_raises_instead_of_guessing():
    with pytest.raises(ValueError):
        st.thi_rows([(3, None, Decimal("10"))])


def test_first_run_inserts_every_valid_reading():
    conn = FakeConn(READINGS)
    result = st.store_thi(conn)
    assert result == st.ThiResult(readings=2, inserted=2, updated=0, unchanged=0, removed_for_invalid_readings=0)
    assert conn.transactions == 1


def test_second_run_changes_nothing():
    conn = FakeConn(READINGS)
    st.store_thi(conn)
    again = st.store_thi(conn)
    assert again == st.ThiResult(readings=2, inserted=0, updated=0, unchanged=2, removed_for_invalid_readings=0)


def test_changed_reading_updates_its_thi():
    conn = FakeConn(READINGS, existing={1: Decimal("32.988"), 2: Decimal("99.000")})
    result = st.store_thi(conn)
    assert (result.inserted, result.updated, result.unchanged) == (0, 1, 1)
    assert float(conn.cur.existing[2]) == pytest.approx(calculate_thi(30.0, 0.0))


def test_thi_of_readings_that_became_invalid_is_removed_and_counted():
    conn = FakeConn(READINGS, invalid_with_thi=[7])
    assert st.store_thi(conn).removed_for_invalid_readings == 1


def test_only_valid_readings_are_selected():
    assert "WHERE is_valid" in st.SELECT_VALID_READINGS_SQL
    assert "ON CONFLICT (weather_id)" in st.UPSERT_THI_SQL
