import pytest
from src.ambit.isc_e2_science import noaa_windows, parameters, rectangle_moments, compare_blocks


def test_rectangle_sum_agrees_with_direct_with_missing_ocean_cells():
    np=pytest.importorskip('numpy')
    grid=np.ma.array([[1.,2.,3.],[4.,5.,6.],[7.,8.,9.]], mask=[[0,1,0],[0,0,1],[0,0,0]])
    lat=np.array([30.,45.,60.])
    evaluate=rectangle_moments(lat,grid)
    count,mean=evaluate(1,3,0,3)
    weights=np.broadcast_to(np.cos(np.deg2rad(lat[1:]))[:,None],(2,3))
    valid=~grid.mask[1:]
    assert count==5
    assert mean==pytest.approx(np.average(grid.data[1:][valid],weights=weights[valid]))


def test_deterministic_science_units_and_block_absence():
    assert list(noaa_windows(3,10,120,100))==list(noaa_windows(3,11,120,100))[:10]
    assert parameters((200,1,80,2),0)==(200,1,80,2)
    assert parameters((200,1,80,2),1)!=parameters((200,1,80,2),2)
    assert compare_blocks([1,2],[1,2+1e-10])
    assert not compare_blocks([1,2],[1])
    assert not compare_blocks([float('nan')],[1])
