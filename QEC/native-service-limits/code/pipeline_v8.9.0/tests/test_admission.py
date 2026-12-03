from fractions import Fraction

import numpy as np
import pytest

from i1v890 import admission
from i1v890.canon import SpecError
from i1v890.constants import N_CONSTRUCTION


def test_exact_congruence_handles_valid_and_invalid_integer_witness():
    matrix = np.array([[2, 1], [1, 2]], dtype=np.int64)
    assert admission.diagonal_margin(matrix, [[1, 0], [0, 1]]) == 1
    assert admission.diagonal_margin(matrix, [[1, 0], [1, 0]]) == 0
    with pytest.raises(SpecError, match="overflow"):
        admission.diagonal_margin(matrix, [[1 << 60, 0], [0, 1]])


def test_admission_example_reverifies_a_concrete_seed(tmp_path):
    l0 = admission.first_admitted_length()
    units = l0 // 8
    assert 3973 * (units - 1)**2 < N_CONSTRUCTION <= 3973 * units**2
    source = tmp_path / "example"
    result = admission.run(source)
    reread = admission.run(tmp_path / "verified", witness=source / "seed.json.gz")
    assert result == reread
    assert result["good_seed"]["gf2_rank"] == result["good_seed"]["h0"]
    assert result["gadget"]["rank"] == result["gadget"]["h"]
    construction = result["theorem_evaluation"]["construction"]
    assert construction["status"] == "SUFFICIENT_ENERGY_BOUND_MET"
    cycle = result["symbolic_cycle"]
    assert Fraction(cycle["exact_duration"]) <= Fraction(construction["Tbar"]["lower"])
    assert Fraction(cycle["perturbation_bound_at_exact_duration"]) < Fraction(construction["cycle_end_budget"])

