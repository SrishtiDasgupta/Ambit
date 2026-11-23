from array import array
import math
import struct
import sys

import pytest

from src.ambit.cavity_qualification import (bilinear, centerline, first_pair, read_vector,
                                             residual_l2, verify_guess)


def test_petsc_vector_rejects_truncation_and_nonfinite_values(tmp_path):
    path = tmp_path / 'field.petsc'
    field = array('d', range(36))
    if sys.byteorder == 'little':
        field.byteswap()
    data = struct.pack('>ii', 1211214, 36) + field.tobytes()
    path.write_bytes(data)
    assert list(read_vector(path, 3)) == list(range(36))
    path.write_bytes(data[:-1])
    with pytest.raises(ValueError, match='length'):
        read_vector(path, 3)
    path.write_bytes(data[:-8] + struct.pack('>d', math.inf))
    with pytest.raises(ValueError, match='finite'):
        read_vector(path, 3)


def test_natural_grid_components_and_bilinear_order():
    coarse = array('d', (100 * k + 3 * i + 7 * j for j in range(3) for i in range(3) for k in range(4)))
    fine = bilinear(coarse, 3, 5)
    assert fine[4 * (2 * 5 + 1) + 3] == 308.5
    assert centerline(fine, 5, 0.375, 400) == pytest.approx(8.25 / 400)
    assert verify_guess(fine, 5, coarse, 3) == 0
    fine[-1] += 0.25
    assert verify_guess(fine, 5, coarse, 3) == 0.25


def test_residual_satisfies_isothermal_zero_solution_and_detects_lid():
    zeros = array('d', [0] * 36)
    assert residual_l2(zeros, 3, 0) == 0
    # ex19 applies the side-wall equations after the moving-lid equations.
    assert residual_l2(zeros, 3, 400) == 400


def test_pair_requires_adjacent_converged_fail_then_pass():
    def trial(grid, converged, accurate):
        return {'grid': grid, 'converged': converged, 'accurate': accurate}

    assert first_pair([trial(17, False, False), trial(33, True, True)]) is None
    assert first_pair([trial(17, True, False), trial(65, True, True)]) is None
    assert first_pair([trial(17, True, False), trial(33, True, True), trial(65, True, True)]) == (17, 33)
