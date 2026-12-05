from src.ambit.isc_e2_prediction import HEADROOM, P3B, predict
from src.ambit.isc_e_writer_review import load


def test_only_mpi_forecast_scales_with_the_number_of_steps():
    observed, costs = load(HEADROOM), load(P3B)
    base = predict(observed, costs, 0)
    extended = predict(observed, costs, 2000)
    for route in ('NOAA','GR4J'):
        assert base[route] == extended[route]
    for mode in ('default','full'):
        value = extended['LAMMPS'][mode]
        assert value['expected_extra_seconds'] > base['LAMMPS'][mode]['expected_extra_seconds']
        assert value['no_rank_overlap_seconds'] == 2 * value['expected_extra_seconds']
