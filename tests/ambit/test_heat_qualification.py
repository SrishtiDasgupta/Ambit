from array import array
import struct

import pytest

from src.ambit.heat_qualification import exact, forcing, interpolate, project_boundary, read_field, relative_metrics


def test_manufactured_forcing_matches_negative_laplacian():
    x, y, h = 0.34, 0.71, 1e-4
    numerical = (4 * exact(x, y) - exact(x - h, y) - exact(x + h, y)
                 - exact(x, y - h) - exact(x, y + h)) / h**2
    assert forcing(x, y) == pytest.approx(numerical, rel=1e-7)


def test_single_interior_unknown_obeys_five_point_operator():
    values = array('d', [0.0] * 9)
    values[4] = forcing(0.5, 0.5) / 16
    residual, _ = relative_metrics(values, 3)
    assert residual < 1e-15
    values[4] = 0
    assert relative_metrics(values, 3) == (1, 1)


def test_nested_interpolation_includes_boundaries():
    coarse = array('d', [0.0] * 9)
    coarse[4] = 4.0
    assert list(interpolate(coarse, 3, 5)) == [
        0, 0, 0, 0, 0,
        0, 1, 2, 1, 0,
        0, 2, 4, 2, 0,
        0, 1, 2, 1, 0,
        0, 0, 0, 0, 0,
    ]


def test_exact_dirichlet_projection_preserves_interior_bytes_and_raw_field(tmp_path):
    original = tmp_path / 'raw.petsc'
    projected = tmp_path / 'projected.petsc'
    raw = struct.pack('>ii9d', 1211214, 9, 1e-12, 0, 0, 0, 2.5, 0, 0, 0, -1e-12)
    original.write_bytes(raw)
    project_boundary(original, projected, 3)
    assert original.read_bytes() == raw
    assert projected.read_bytes()[40:48] == raw[40:48]
    assert list(read_field(projected, 3)) == [0, 0, 0, 0, 2.5, 0, 0, 0, 0]
