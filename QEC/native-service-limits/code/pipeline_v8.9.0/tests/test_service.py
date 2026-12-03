from fractions import Fraction

import pytest

from i1v890.canon import SpecError
from i1v890.service import _sqrt_bounds, assess


def test_service_counts_and_vacuous_finite_certificate():
    report = assess(24, "5", "3", "2", "1e-6", "2e-6",
                    certificate={"n": 35757, "L_iota": 93636, "M": 48638})
    counts = report["dimensions"]
    assert (counts["data_qubits"], counts["logical_qubits"], counts["x_checks"],
            counts["grid_side"], counts["physical_carriers"]) == (35757, 225, 17766, 190, 218880)
    assert report["energy_cap"] == Fraction(2 * 35757, 1636125)
    assert report["construction"]["status"] == "OUTSIDE_SIZE_DOMAIN"
    assert report["uniform_converse"]["status"] == "OUTSIDE_CAPACITY_TAIL"
    fixed = report["placement_converse"]
    assert fixed["D_star"] == {"lower": 0, "upper": 0}
    assert fixed["gap"]["upper"] == -Fraction(48638, 13)
    assert fixed["horizon_upper_bound"] is None


def test_large_scale_examples_take_opposite_branches():
    common = (10**9, "5", "3", "2")
    weak = assess(*common, "1e-40", "2e-40")
    strong = assess(*common, "1/10", "1/5")
    assert weak["construction"]["status"] == "SUFFICIENT_ENERGY_BOUND_MET"
    assert weak["construction"]["r_cyc"]["upper"] <= weak["energy_cap"] / 4
    assert weak["uniform_converse"]["status"] == "NONPOSITIVE_GAP"
    assert strong["construction"]["status"] == "SUFFICIENT_ENERGY_BOUND_NOT_MET"
    assert strong["uniform_converse"]["gap"]["lower"] > 0
    assert strong["uniform_converse"]["horizon_upper_bound"] > 0

    arbitrary = assess(*common, "1e-40", "2e-40", initial="arbitrary")
    assert arbitrary["initial_stock_upper_bound"] == arbitrary["dimensions"]["physical_carriers"]
    assert arbitrary["construction"]["status"] == "REQUIRES_ENCODED_INPUT"


def test_rejects_mismatched_certificate_and_nonpositive_rate():
    with pytest.raises(SpecError, match="different n"):
        assess(24, "5", "3", "2", "1e-6", "2e-6", certificate={"n": 15892})
    with pytest.raises(SpecError, match="must be positive"):
        assess(24, "5", "3", "2", "0", "2e-6")


def test_square_root_endpoints():
    assert _sqrt_bounds(36) == (6, 6)
    lower, upper = _sqrt_bounds(2)
    assert lower**2 < 2 < upper**2
