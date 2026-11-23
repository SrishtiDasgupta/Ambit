from scripts.prepare_cavity_re100_screen import replace_once, sources

import pytest


def test_re100_sources_select_the_correct_physics_and_bound():
    result = sources()
    assert '-lidvelocity 100\n' in result['petsc.options']
    assert 'user.lidvelocity == 100.0' in result['adapter.c']
    assert r'\"lid\":100' in result['adapter.c']
    assert 'LID = 100.0' in result['checker.py']
    assert 'GRIDS = (17, 33, 65, 129)' in result['checker.py']
    assert 'if data[\'scope\'] is not None:' in result['driver.py']


def test_versioned_source_transform_requires_an_exact_single_anchor():
    for value in ('other', 'old old'):
        with pytest.raises(ValueError):
            replace_once(value, 'old', 'new')
