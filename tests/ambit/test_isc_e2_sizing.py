import pytest

from src.ambit.isc_e2_sizing import interpolate, qualified


def pilot(units, seconds, passed=True):
    return {'units': units, 'science': {'body_ns': int(seconds * 1e9), 'passed': passed}}


def test_interpolation_removes_fixed_startup_cost():
    assert interpolate(pilot(100, 11), pilot(1000, 20), 100) == 23000
    assert qualified(pilot(100, 180)) and qualified(pilot(100, 300))
    assert not qualified(pilot(100, 240, False))
    with pytest.raises(ValueError):
        interpolate(pilot(100, 20), pilot(1000, 20), 100)
