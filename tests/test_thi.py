"""Tests for the THI formula.

Expected values are worked out by hand in the comments. A second, independent
implementation using exact fractions is also compared against the code.
"""

import math
from fractions import Fraction

import pytest

from src.processing.calculate_thi import calculate_thi


# Hand-calculated cases: THI = Ta - 0.55 * (1 - RH/100) * (Ta - 14.5)
@pytest.mark.parametrize(
    "ta, rh, expected",
    [
        # 40 - 0.55 * 0.50 * 25.5 = 40 - 7.0125
        (40.0, 50.0, 32.9875),
        # 30 - 0.55 * 1.00 * 15.5 = 30 - 8.525
        (30.0, 0.0, 21.475),
        # 35 - 0.55 * 0.20 * 20.5 = 35 - 2.255
        (35.0, 80.0, 32.745),
        # 30 - 0.55 * 0.00 * 15.5 = 30
        (30.0, 100.0, 30.0),
    ],
)
def test_hand_calculated_values(ta, rh, expected):
    assert calculate_thi(ta, rh) == pytest.approx(expected, abs=1e-9)


@pytest.mark.parametrize("rh", [0.0, 50.0, 100.0])
def test_at_14_5_celsius_thi_equals_temperature(rh):
    # The correction term is zero when Ta = 14.5, so THI = Ta for every humidity.
    assert calculate_thi(14.5, rh) == pytest.approx(14.5, abs=1e-12)


def _exact_thi(ta: float, rh: float) -> Fraction:
    ta_f = Fraction(str(ta))
    rh_f = Fraction(str(rh))
    return ta_f - Fraction(55, 100) * (1 - rh_f / 100) * (ta_f - Fraction(145, 10))


@pytest.mark.parametrize("ta", [-5.0, 0.0, 14.5, 25.3, 38.0, 45.0, 52.0])
@pytest.mark.parametrize("rh", [0.0, 12.5, 33.3, 60.0, 87.5, 100.0])
def test_matches_independent_exact_calculation(ta, rh):
    assert math.isclose(calculate_thi(ta, rh), float(_exact_thi(ta, rh)), abs_tol=1e-9)


@pytest.mark.parametrize("rh", [-0.1, 100.1, 101.0, float("nan"), float("inf")])
def test_rejects_humidity_outside_0_to_100(rh):
    with pytest.raises(ValueError):
        calculate_thi(30.0, rh)


@pytest.mark.parametrize("ta", [float("nan"), float("inf"), float("-inf")])
def test_rejects_non_finite_temperature(ta):
    with pytest.raises(ValueError):
        calculate_thi(ta, 50.0)
